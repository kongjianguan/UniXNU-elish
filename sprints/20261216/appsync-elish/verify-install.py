import argparse
from datetime import datetime
from hashlib import file_digest
import json
from pathlib import Path
import plistlib
import re
import zipfile

ROOT = Path(__file__).resolve().parents[3]
RUNS = ROOT / '.local/gfx-hil'
BUILD = ROOT / '.local/images/ipa-service01'
REPORT = Path(__file__).with_name('installation.json')


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def receipt(name, checksum, image):
    run = RUNS / name
    data = read(run / 'result.json')
    gate = read(BUILD / name / 'pregate.json')
    require(data['source_sha256'] == checksum and data['image']['sha256'] == image, name)
    require(gate['artifacts']['candidate'] == image and gate['status'] == gate['stage3_status'] == 'PASS', name)
    require(gate['verified_patch_count'] == gate['closed_inventory_count'] == 95, name)
    for filename, expected in data['files'].items():
        require(Path(filename).name == filename and sha(run / filename) == expected, filename)
    serial = (run / 'boot.log').read_text()
    console = (run / 'console.log').read_bytes()
    deadline = b'[c3-gui] watchdog deadline reached' in console
    require(data['returned'] and data['watchdog'] == deadline, name)
    if name == 'ipa34':
        require(not deadline and 'CDC response timed out' in data['problem'], name)
    else:
        require(deadline, name)
    require(serial.count('product: elish') >= 2 and serial.count('18d1:d00d') >= 2 and 'returned boot_ok_ns' in serial, name)
    timing = read(run / 'timing.json')
    duration = (timing['returned_ns'] - timing['boot_ok_ns']) / 1e9
    return dict(result=sha(run / 'result.json'), gate=sha(BUILD / name / 'pregate.json'),
                files=len(data['files']), watchdog=deadline, returned=data['returned'], return_s=round(duration, 3))


def crash(name, pid, kernel, app):
    ips = RUNS / 'ipa33' / name
    header, body = ips.read_bytes().split(b'\n', 1)
    incident = json.loads(body)
    require(json.loads(header)['bundleID'] == app['identifier'], name)
    require(incident['pid'] == pid and incident['exception']['signal'] == 'SIGABRT' and
            incident['faultingThread'] == 0 and incident['procName'] == app['executable'], name)
    libraries = incident['usedImages']
    binary, = [row for row in libraries if row.get('name') == app['executable']]
    require(binary['uuid'] == '2a90763f-bd0e-3a09-954d-931a5815a5b2', name)
    require({'NativeAdrenoMetal', 'libvulkan_freedreno.dylib'} <= {row.get('name') for row in libraries}, name)
    frames = [row['imageOffset'] for row in incident['lastExceptionBacktrace']
              if libraries[row['imageIndex']]['name'] == app['executable']]
    require(frames[:3] == [49420, 97716, 281364372], frames)
    require(f'IOUC AGXDeviceUserClient failed MACF in process pid {pid}, {app["executable"]}' in
            kernel.read_text(errors='replace'), kernel)
    seconds = (datetime.fromisoformat(incident['captureTime'].replace(' +', '+')) -
               datetime.fromisoformat(incident['procLaunch'].replace(' +', '+'))).total_seconds()
    return dict(pid=pid, seconds=seconds, signal=incident['exception']['signal'], uuid=binary['uuid'],
                image_offsets=frames[:3], incident=sha(ips), log=sha(kernel))


def verify(ipa):
    checksum = sha(ipa)
    with zipfile.ZipFile(ipa) as archive:
        main, = [item for item in (zipfile.Path(archive) / 'Payload').iterdir()
                 if item.is_dir() and item.name.endswith('.app')]
        info = plistlib.loads((main / 'Info.plist').read_bytes())
        require(archive.testzip() is None, 'ZIP CRC')
        members = len(archive.infolist())
    image = read(BUILD / 'ipa-service01.manifest.json')
    require(sha(BUILD / image['image']) == image['image_sha256'], 'image')
    receipts = {name: receipt(name, checksum, image['image_sha256']) for name in ('ipa32', 'ipa33', 'ipa34', 'ipa35')}
    first, second, repeated = [RUNS / name for name in ('ipa32', 'ipa33', 'ipa35')]
    measured = read(first / 'package-digest.json')
    require(measured['sha256'] == checksum and f" size={ipa.stat().st_size} " in measured['stat'], 'package')
    require((first / '008.txt').read_text().strip() == checksum, 'device digest')
    require(read(first / 'install-state.json')['application'] is None, 'pre-install')
    result = read(first / 'install-reply.json')
    installed = result['status'] == 'OK' and result['detail'] == 'installed=1'
    require(installed, result)
    app = read(first / 'application.json')
    expected = {key: info['CFBundle' + field] for key, field in (
        ('identifier', 'Identifier'), ('version', 'ShortVersionString'), ('build', 'Version'), ('executable', 'Executable'))}
    require(all(app[k] == v for k, v in expected.items()) and app['container'] and app['path'], 'bundle')
    retained = app == read(second / 'application.json') == read(repeated / 'registered-before.json') == read(repeated / 'registered-after.json')
    require(retained, 'registration')
    success = 'Install Successful for (Developer:' + app['identifier'] + ')'
    line, = [line for line in (first / '039.txt').read_text(errors='replace').splitlines() if success in line]
    elapsed = float(re.search(r'Overall: ([0-9.]+)s', line)[1])
    icon, = read(second / '020.json')['nodes']
    action = read(second / 'icon-launch.json')
    require(icon['label'] == '原神' and icon['visible'] and icon['enabled'] and action['ref'] == icon['ref'] and
            action['bundle'] == 'com.apple.springboard' and action['action'] == 'press' and action['dispatched'], 'icon')
    incidents = []
    for directory, kernel, report in ((first, '049.txt', 'Yuanshen-2026-12-16-064744.ips'),
                                      (second, '028.txt', 'Yuanshen-2026-12-16-065615.ips')):
        launch = read(directory / 'launch.json')
        pid, = launch[0]['pids']
        require(not launch[-1]['pids'] and all(sha(directory / s['file']) == s['sha256'] for s in launch), directory)
        incidents.append(crash(report, int(pid), directory / kernel, app))
    rows = [json.loads(line) for line in (repeated / 'install-client.jsonl').read_bytes().splitlines()]
    require([row['event'] for row in rows] == ['ready', 'application', 'already-installed'], 'install client')
    require(all(rows[1][k] == v for k, v in app.items()), 'client identity')
    require(all(rows[2][k] == expected[k] for k in ('identifier', 'version', 'build')), 'client version')
    check = read(repeated / 'checked.json')
    require(check['timeout'] > result['seconds'] and check['sha256'] == checksum, 'timeout')
    control = read(repeated / 'launch-control.json')
    require(control['app'] == 'com.apple.Preferences' and
            f"{control['pid']} /Applications/Preferences.app/Preferences" in (repeated / '019.txt').read_text().splitlines(), 'control')
    return dict(application=expected, archive=dict(bytes=ipa.stat().st_size, members=members, sha256=checksum),
                image=image['image_sha256'], commit=image['commit'], installed=installed, elapsed_s=elapsed,
                reply_s=result['seconds'], timeout_s=check['timeout'], retained=retained, duplicate=rows[-1]['event'],
                client_sha256=check['client'], control=control, launch_verified=not incidents, crashes=incidents, runs=receipts,
                portrait=sha(repeated / 'desktop-page2/after.png'), landscape=sha(second / 'desktop/after-wide.png'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('ipa', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    results = verify(args.ipa)
    if args.write:
        REPORT.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
    else:
        require(results == read(REPORT), 'evidence changed')
    print('安装与跨启动登记核验通过，游戏启动失败', [item['seconds'] for item in results['crashes']])


if __name__ == '__main__':
    main()

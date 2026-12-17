import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
RUNS = ROOT / '.local/gfx-hil'
WORK = ROOT / '.local/gfx-work'
sys.path.insert(0, str(ROOT / 'scripts/elish-hotupdate'))
import common


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_bytes())


def run_receipt(name, files):
    folder = RUNS / name
    result = read(folder / 'result.json')
    job = result['job']
    require(job['name'] == name, name)
    hashes = {file: common.sha256_file(folder / file) for file in files}
    for file, digest in hashes.items():
        require(result['files'][file] == digest, file)
    return {key: job[key] for key in ('name', 'commit', 'tag', 'sha256', 'state', 'watchdog', 'recovery')} | {'files': hashes}


def installation(ipa):
    name = 'queue13-system-install'
    job = run_receipt(name, ['install.log', 'console.log', 'boot.log'])
    log = (RUNS / name / 'install.log').read_text()
    rows = [json.loads(line) for line in log.splitlines() if line.startswith('{')]
    transfer, = [row for row in rows if row['event'] == 'transfer']
    request, = [row for row in rows if row['event'] == 'installing']
    sample, = [row for row in rows if row['event'] == 'sampled' and row['size'] == transfer['size']]
    require(ipa.stat().st_size == request['size'] == transfer['size'], 'IPA size')
    task = read(RUNS / name / 'result.json')['job']
    job['installer_sha256'] = task['scripts']['scripts/elish-install.py']
    require(common.sha256_file(ipa) == transfer['sha256'] == task['ipa_sha256'], 'IPA SHA-256')
    segments = [row for row in rows if row['event'] == 'acknowledged']
    offset = transfer['offset']
    with ipa.open('rb') as stream:
        stream.seek(offset)
        for row in segments:
            require(offset == row['start'] < row['end'] == row['stat']['size'] <= transfer['size'], 'transfer offset')
            require(row['stat']['inode'] == segments[0]['stat']['inode'], 'file identity')
            require(hashlib.sha256(stream.read(row['end'] - offset)).hexdigest() == row['sha256'], 'segment digest')
            offset = row['end']
    require(offset == transfer['size'] and len(segments) == 47, 'end of transfer')
    with zipfile.ZipFile(ipa) as archive:
        require(archive.testzip() is None, 'IPA CRC')
        main, = [path for path in (zipfile.Path(archive) / 'Payload').iterdir() if path.name.endswith('.app') and path.is_dir()]
        info = plistlib.loads((main / 'Info.plist').read_bytes())
        require(info['CFBundleIdentifier'] == request['identifier'], 'application identity')
        frameworks = read(WORK / 'yuanshen/framework-verification.json')
        require({row['name'] for row in frameworks} == {path.name for path in (main / 'Frameworks').iterdir() if path.name.endswith('.framework')}, 'frameworks')
        for row in frameworks:
            directory = main / 'Frameworks' / row['name']
            executable = plistlib.loads((directory / 'Info.plist').read_bytes())['CFBundleExecutable']
            require(hashlib.sha256((directory / executable).read_bytes()).hexdigest() == row['sha256'], executable)
            require(row['code'] and 'invalid signature' in row['message'], row['name'])
        entries = len(archive.infolist())
    error = ['installed=0', 'MIInstallerErrorDomain Code=13', '0xe8008019', 'ApplicationVerificationFailed']
    require(any(all(field in line for field in error) for line in log.splitlines()), 'installer response')
    return dict(job=job, version=info['CFBundleShortVersionString'], build=info['CFBundleVersion'],
                ipa_bytes=transfer['size'], ipa_sha256=transfer['sha256'], crc_entries=entries,
                resume_offset=transfer['offset'], verified_segments=len(segments), device_sample_bytes=sample['bytes'],
                device_sample_blocks=sample['blocks'], frameworks=frameworks, response=error, launch_verified=False)


def reload_attempt():
    name = 'queue24-component-verify'
    directory = RUNS / name
    job = run_receipt(name, ['transfer-initial.json', 'transfer-final.json', 'hotupdate-status.json',
                             'monitor-prepare.json', 'console.log', 'boot.log'])
    usb = read(directory / 'hotupdate-status.json')['components']
    tcp = read(directory / 'transfer-initial.json')['components']
    final = read(directory / 'transfer-final.json')
    require(usb == tcp, 'USB and TCP component inventory')
    signing = read(directory / 'metadata/signing.json')
    sidecar = directory / 'metadata/metal-sidecar.bin'
    local = read(WORK / 'check-metal-schema.json')
    require(common.sha256_file(sidecar) == signing['sha256'] == local['sidecar_sha256'], 'resource metadata')
    require(local['original']['code'] == 0 and local['on_device_inventory']['code'] != 0, 'sealed resources')
    require(signing['before'] == usb['metal-bundle'] and '-67054' in signing['before']['error'], 'initial resource check')
    require(signing['after'] == final['components']['metal-bundle'], 'updated resource check')
    require(read(directory / 'metadata/hotupdate-inventory.json')['ok'], 'device inventory')
    require(len(final['components']) == 5 and all('-66996' in item['error'] for item in final['components'].values()), 'signer trust')
    attempt = read(directory / 'monitor-prepare.json')
    package = ROOT / '.local/elish-hotupdate/monitor-release-03'
    verified = read(WORK / 'monitor-release03-check.json')
    require(verified['transaction'] == attempt['transaction'] and verified['component'] == attempt['component'], 'transaction identity')
    require(len(verified['checks']) == 9 and set(verified['checks'].values()) == {'PASS'}, 'package checks')
    hashes = {}
    for entry in attempt['uploads']:
        filename = Path(entry['path']).name
        require(filename in ('manifest.json', 'manifest.sig', 'payload.tar.gz') and filename not in hashes, 'upload inventory')
        require(entry['bytes'] == (package / filename).stat().st_size, filename)
        hashes[filename] = common.sha256_file(package / filename)
        require(hashes[filename] == entry['sha256'], filename)
    require(hashes == {'manifest.json': verified['manifest_sha256'], 'manifest.sig': verified['signature_sha256'],
                       'payload.tar.gz': verified['archive_sha256']}, 'uploaded package')
    require(attempt['begin'] == 'begun' and not attempt['verified'] and '-66996' in attempt['error'], 'prepare error')
    require(attempt['before'] == attempt['after'] and attempt['cleanup']['state'] == 'cleaned', 'cleanup')
    recovery = common.plan_recovery(final, 'metal-bundle')
    require(recovery['state'] == 'identity_unavailable' and not recovery['actions'], 'recovery plan')
    return dict(job=job, component=attempt['component'], duration_s=attempt['duration_s'], uploads=hashes,
                signer_errors=len(final['components']), metal_before=signing['before']['error'], metal_after=signing['after']['error'],
                sidecar_bytes=sidecar.stat().st_size, sidecar_sha256=signing['sha256'], prepare=attempt['error'],
                cleanup=attempt['cleanup']['state'], activated=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('ipa', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    report = {'install': installation(args.ipa), 'reload': reload_attempt()}
    target = Path(__file__).with_name('evidence.json')
    if args.write:
        target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    require(read(target) == report, 'evidence.json')
    print('已核实安装拒绝与组件准备失败记录')

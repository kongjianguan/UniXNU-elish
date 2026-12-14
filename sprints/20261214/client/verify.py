import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import plistlib
import re
import runpy
import subprocess
from uuid import UUID


report = Path(__file__).resolve().parent
root = report.parents[2]
network = runpy.run_path(str(root / 'scripts/bangdream-network.py'))
bundle = 'com.bilibili.star'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def requests(archive, boot, pid, image_id, decoder):
    query = f'processID == {pid} AND subsystem == "com.apple.CFNetwork" AND category == "Summary"'
    lines = subprocess.check_output(['/usr/bin/log', 'show', '--no-pager', '--archive', archive,
                                     '--style', 'ndjson', '--info', '--debug', '--predicate', query], text=True)
    index = {}
    for line in lines.splitlines():
        if not line.startswith('{'):
            continue
        row = json.loads(line)
        if row.get('bootUUID') != boot:
            continue
        require(row['processID'] == pid and row['processImageUUID'] == image_id and
                row['senderImageUUID'] == network['cache_id'], 'CFNetwork origin')
        key = row['threadID'], row['machTimestamp']
        require(key not in index, 'Duplicate summary')
        index[key] = row['senderProgramCounter'], row['timestamp']
    records = []
    files = sorted(archive.glob('*/*.tracev3'))
    require(files and index, 'Missing network trace')
    decoded = subprocess.check_output([decoder, *files], text=True)
    for line in decoded.splitlines():
        row = json.loads(line)
        if row['pid'] != pid or UUID(row['boot']) != UUID(boot):
            continue
        key = row['thread'], row['timestamp']
        if key not in index:
            continue
        pc, time = index.pop(key)
        require(row['pc'] == pc and row['format'] in network['formats'][pc], 'CFNetwork format')
        records.append(dict(time=datetime.fromisoformat(time).isoformat(), ticks=key[1], thread=key[0], **row['fields']))
    require(not index, 'Unmatched CFNetwork summaries')
    return sorted(records, key=lambda item: (item['ticks'], item['thread']))


def verify(scene, reference, decoder):
    folder = root / reference['folder']
    tag = 'gfx-' + scene.split('-')[0]
    build = root / '.local/images' / tag
    manifest = read(build / (tag + '.manifest.json'))
    gate = read(build / scene / 'pregate.json')
    require(gate['pregate_status'] == gate['stage3_status'] == 'PASS' and
            gate['closed_inventory_count'] == gate['verified_patch_count'] > 0, 'HIL gate')
    require(reference['sha256'] == digest(build / manifest['image']) == gate['artifacts']['candidate'] == manifest['image_sha256'] and
            'elish-gui-probe-seconds=480' in manifest['args'], 'Watchdog image')
    game = manifest['game']
    executable = root / '.local/elish-ipa' / game['source_sha256'] / 'native-executable'
    require(digest(executable) == game['native']['sha256'], 'Client binary')
    image_id = subprocess.check_output(['dwarfdump', '--uuid', executable], text=True).split()[1]
    later = (folder / 'capture-later.jsonl').exists()
    capture = 'capture-later.jsonl' if later else 'capture.jsonl'
    archive = (folder / 'city' if later else folder) / 'weather.logarchive'
    boot_id = plistlib.loads((archive / 'Info.plist').read_bytes())['EndTimeRef']['UUID']
    hashes = {}
    for key in ('console.log', 'boot.log', 'requests.jsonl', capture):
        hashes[key] = digest(folder / key)
        require(reference['files'][key] == hashes[key], key)
    log = (folder / 'boot.log').read_text()
    require(log.count('fastboot 551038f4 product: elish') == log.count("['18d1:d00d']") == 2 and
            ' returned ' in log and '[c3-gui] watchdog deadline reached' in (folder / 'console.log').read_text(), scene)
    sources = [json.loads(line) for line in (folder / capture).read_text().splitlines()]
    verified = set()
    for row in sources[1:-1]:
        source = archive / row['file']
        require(source.stat().st_size == row['before']['size'] and digest(source) == row['sha256'], row['file'])
        if source.suffix == '.tracev3':
            verified.add(source)
    require(set(archive.glob('*/*.tracev3')) == verified, 'Trace inventory')
    actions = [json.loads(line) for line in (folder / 'requests.jsonl').read_text().splitlines()]
    launch, = [op for op in actions if op['argv'] == ['open-app', bundle]]
    metadata, = [op for op in actions if op['argv'] == ['ls-info', bundle]]
    info = read(folder / metadata['file'])
    require((info['identifier'], info['version'], info['build']) == (bundle, '10.1.3', '32') and
            info['version'] == game['version'] and info['build'] == game['build'], 'Release identity')
    first, last = [next(x for x in actions if x['file'] == k) for k in reference['login_trees']]
    interval = [op for op in actions if launch['seq'] <= op['seq'] <= last['seq']]
    tap, = [op for op in interval if op['argv'][0] in ('tap', 'swipe', 'open-url') or
            (op['argv'][0] == 'ax' and op['argv'][1] not in ('tree', 'close'))]
    require(tap['argv'] == ['tap', '340', '1280', '85'] and tap['seq'] < first['seq'], 'Unexpected input')
    start, = [op for op in interval if op['argv'] == ['window-start', 'login']]
    end, = [op for op in interval if op['argv'] == ['window-end', 'login']]
    require(first['seq'] < start['seq'] < end['seq'] < last['seq'], 'Login interval')
    for op in [metadata, *interval]:
        hashes[op['file']] = digest(folder / op['file'])
        require(op['status'] == 'OK' and hashes[op['file']] == op['sha256'], op['file'])
    trees = [read(folder / op['file']) for op in (first, last)]
    pid = trees[0]['pid']
    for tree in trees:
        visible = [node['label'] or '' for node in tree['nodes'] if node['visible']]
        require(tree['bundle'] == bundle and tree['pid'] == pid and '下一步' in visible and
                any('手机号' in label for label in visible) and not any('维护' in label for label in visible), 'Login UI')
    events = requests(archive, boot_id, pid, image_id, decoder)
    counts = Counter(e['response_status'] for e in events)
    times = {int(seq): time for time, seq in re.findall(r'^(\d\d:\d\d:\d\d) (\d+) (?:tcp|usb) ', log, re.M)}
    after_tap = [e for e in events if times[tap['seq']] < e['time'][11:19] < times[first['seq']] and
                 e['response_status'] == 200 and e['outcome'] == 'task success' and not e['cache_hit']]
    require(after_tap and not counts[426], 'Version or network failure')
    return dict(boot=boot_id, pid=pid, version=info['version'], build=info['build'], uuid=image_id, commit=gate['git_head'],
                source_sha256=game['source_sha256'], image=reference['image'], image_sha256=reference['sha256'],
                folder=reference['folder'], archive=str(archive.relative_to(folder)), files=hashes,
                launch=times[launch['seq']], tap=times[tap['seq']], login=times[first['seq']], end=times[end['seq']],
                controls=[t['count'] for t in trees], login_trees=reference['login_trees'],
                uncached_success_after_tap=len(after_tap), http_426=counts[426], status=dict(sorted(counts.items())),
                reached_login=True, events=events)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--decoder', required=True, type=Path)
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    network['check_cache'](args.cache)
    runs = read(report.parent / 'elish-weather-display/forecast.json')
    names = ('perf42-forecast-resume', 'perf43-forecast-resume-wide', 'perf44-forecast-resume-wide-tap')
    accepted = {name: verify(name, runs[name], args.decoder) for name in names}
    require(len({item['boot'] for item in accepted.values()}) == 3, 'Boot UUID reused')
    require(len({item['source_sha256'] for item in accepted.values()}) == 1, 'Different release')
    result = dict(starts=len(accepted), summaries=sum(len(item['events']) for item in accepted.values()),
                  reached_login=sum(item['reached_login'] for item in accepted.values()),
                  http_426=sum(item['http_426'] for item in accepted.values()), runs=accepted)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print('CLIENT PASS', result['starts'], result['summaries'], result['http_426'])


if __name__ == '__main__':
    main()

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

from door_inputs import DONOR, LIVE, ROOT, check, digest, read, reserve


INPUTS = {
    'scripts/bangdream-trace/Cargo.lock': '30967efc7be25ec8a2c1438edb36eeb92f88acac847073f504b483c4f194d5a1',
    'scripts/bangdream-trace/Cargo.toml': '30e5c9d478573e3a4e5c5631d9effa5661db00bfd87cbe32fac1007f853c016b',
    '.local/gfx-work/weather-trace/src/main.rs': '110827c361cb9a979c735cf358bd1e10e37dab7cb4e4887d2ee4b4e6c5f93721',
}
HISTORY = {
    'door73aq': '70a5f9cfa6581a658e97406cf55cc206cbb3201f36fe4951a4aae4ba017573d9',
    'door73ar': '31148f119e2dcf9df5b9ec1fe7f59c41c3cadbb8c7c5a42355e6acf6a2dc51f8',
    'door73at': '413b2262cc02d1c8f99adecd70d9c42bfdb1a2109da49a371993287db9681575',
}
GRAPHICS = re.compile(r'pixels |render seq=|attachment cb=|detail |frames seq=|pacing time=|surface target=|'
                      r'api native-metal|sample ms=|start$|proc=Yuanshen')
PRIVATE = re.compile(r'password|auth|deviceid|account|session|cookie|token|email|https?://|user.?id|phone|@', re.I)
REDACT = re.compile(r'(/private)?/var/\S+|[a-fA-F0-9-]{25,}')


def boot_uuid(data):
    offset = 0
    latest = None
    scale = None
    while offset < len(data):
        check(offset + 4 <= len(data), 'truncated clock tag')
        signature, size = struct.unpack_from('<HH', data, offset)
        check(offset + size <= len(data), 'truncated clock entry')
        if (signature, size) == (0xBBB0, 48):
            latest = data[offset + 8:offset + 24]
            scale = struct.unpack_from('<II', data, offset + 24)
        else:
            check((signature, size) == (0x7354, 32) and latest, 'invalid clock record')
        offset += size
    check(latest and any(latest) and scale == (625, 12), 'missing boot or unexpected clock rate')
    return latest.hex().upper()


def graphics(lines, pid):
    rows = []
    for line in lines:
        item = json.loads(line)
        check(item['pid'] == pid and item['ticks'] > 0 and isinstance(item['public'], list), 'invalid trace owner')
        for text in item['public']:
            if GRAPHICS.match(text) and not PRIVATE.search(text):
                rows.append(dict(ticks=item['ticks'], pid=pid, pc=item['pc'], detail=REDACT.sub('[本机路径]', text[:1250])))
    rows.sort(key=lambda row: row['ticks'])
    check(rows and any(row['detail'].startswith('render seq=') for row in rows), 'no render events')
    return rows


def decode(binary, clock, pid, traces):
    check(type(pid) is int and pid > 0 and traces, 'missing PID or traces')
    command = [binary, boot_uuid(clock.read_bytes()), str(pid), *sorted(traces)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            rows = graphics(process.stdout, pid)
        finally:
            process.stdout.close()
        check(process.wait() == 0, 'trace decoder failed')
    return rows


def replay(binary, name, stage=None):
    historical = stage is None
    check(LIVE['RUN_ID'].fullmatch(name), 'invalid run name')
    folder = (DONOR if historical else ROOT) / '.local/gfx-hil' / name
    result = LIVE['checked_path'](folder, 'result.json')
    receipt = read(result)
    if historical:
        check(digest(result) == HISTORY[name], 'historical receipt changed')
    else:
        job = receipt['job']
        check(job['name'] == name and job['tasks'] == ['yuanshen-door'] and job['door_trace']
              and job['seconds'] == job['watchdog'] == 900 and job['recovery'] == 'watchdog'
              and job['state'] in ('captured', 'failed') and not job['early']
              and job == read(ROOT / '.local/hil-queue' / (name + '.json')), 'invalid trace job')
    files = receipt['files']

    def verified(path):
        source = LIVE['checked_path'](folder, path)
        check(digest(source) == files[path], 'trace input changed: ' + path)
        return source

    check(read(verified('door-application.json')) == dict(identifier='com.miHoYo.Yuanshen', version='7.3.0',
                                                          build='1277', executable='Yuanshen'), 'application mismatch')
    window = read(verified('door-window.json'))
    pid = window['pid']
    check(len(window['samples']) == 21 and all(row['pid'] == pid for row in window['samples']), 'process changed')
    clock, = [verified(key) for key in files if re.fullmatch(r'door-state/timesync/[a-f0-9]+\.timesync', key)]
    traces = [verified(key) for key in files if re.fullmatch(r'door-state/(Persist|Special)/[a-f0-9]+\.tracev3', key)]
    if not historical:
        source = read(verified('door-state/source.json'))
        records = source['files']
        check(source['pid'] == pid and len(records) == len(traces) + 1 and source['new_reports'] ==
              len(read(verified('door-state/new-reports.json'))), 'capture metadata mismatch')
        check({row['file']: (row['sha256'], row['size']) for row in records} ==
              {str(path.relative_to(folder / 'door-state')): (files[str(path.relative_to(folder))], path.stat().st_size)
               for path in [clock, *traces]}, 'capture inventory mismatch')
    rows = decode(binary, clock, pid, traces)
    raw = (json.dumps(rows, indent=2, ensure_ascii=False) + '\n').encode()
    sha = hashlib.sha256(raw).hexdigest()
    if historical:
        check(sha == files['door-state/profile.json'], f'{name}: profile mismatch ({len(rows)} events, {sha})')
    else:
        destination = stage / (name + '-profile.json')
        check(destination.resolve() == destination, 'profile path changed')
        if not destination.exists():
            with destination.open('xb') as stream:
                stream.write(raw)
        check(digest(destination) == sha, 'saved profile mismatch')
    counts = Counter(row['detail'].split()[0] for row in rows)
    return dict(run=name, pid=pid, files=len(traces), events=len(rows), render=counts['render'],
                attachment=counts['attachment'], detail=counts['detail'], profile_sha256=sha)


def build(stage, fetch):
    package = stage / 'decoder'
    package.mkdir(exist_ok=True)
    for name, expected in INPUTS.items():
        source = LIVE['checked_path'](ROOT, name)
        check(digest(source) == expected, 'decoder source changed: ' + name)
        dest = package / ('src/main.rs' if name.endswith('.rs') else source.name)
        dest.parent.mkdir(exist_ok=True)
        check(dest.resolve() == dest, 'decoder path changed')
        if not dest.exists():
            with dest.open('xb') as stream:
                stream.write(source.read_bytes())
        check(digest(dest) == expected, 'staged decoder source changed')
    env = dict(os.environ, CARGO_HOME=str(stage / 'cargo'), CARGO_TARGET_DIR=str(stage / 'target'))
    cargo = ['rustup', 'run', '1.100.0', 'cargo']
    if fetch:
        subprocess.run([*cargo, 'fetch', '--locked', '--target', 'x86_64-unknown-linux-gnu'], cwd=package, env=env, check=True)
    subprocess.run([*cargo, 'build', '--frozen'], cwd=package, env=env, check=True)
    return stage / 'target/debug/bangdream-trace'


def main():
    parser = argparse.ArgumentParser(description='仅在 C 盘编译并从固定原始日志重放原神图形样本')
    parser.add_argument('label')
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--run', help='已归还设备并生成采集回执的新场次')
    args = parser.parse_args()
    check(re.fullmatch(r'trace73-[a-z0-9-]{1,24}', args.label), 'invalid stage label')
    with reserve():
        stage = Path(os.environ['TMPDIR']) / args.label
        stage.mkdir(exist_ok=True)
        check(stage.resolve() == stage and all((stage / part).resolve() == stage / part
              for part in ('decoder', 'target', 'cargo')), 'stage path changed')
        binary = build(stage, args.fetch)
        results = [replay(binary, name) for name in HISTORY]
        if args.run:
            results.append(replay(binary, args.run, stage))
        print(json.dumps(dict(decoder=digest(binary), results=results), indent=2))


if __name__ == '__main__':
    main()

import argparse
from collections import Counter, defaultdict
import datetime
import json
from pathlib import Path
import re
import subprocess


cache_id = '590D839A-82D2-30F1-A17D-0CC053420F73'
app_id = 'DEDDA704-8969-3E97-949B-5BE57ECFF4E4'
formats = {0x8f723ec: (0x929279a,), 0x8f72788: (0x9292936, 0x9292a86, 0x9292bb9)}


def check_cache(cache):
    header = subprocess.check_output(['ipsw', 'dyld', 'info', cache], text=True)
    if f'Cache UUID: {cache_id}' not in header or 'address: 0x180000000 ->' not in header:
        raise ValueError('Unexpected shared cache')
    for addresses in formats.values():
        for address in addresses:
            raw = subprocess.check_output(['ipsw', 'dyld', 'dump', cache, hex(0x180000000 + address), '-s', '680', '-b'])
            if not raw.startswith(b'Task <%{public,uuid_t}.16P>.<%lu> summary for %{public}s '):
                raise ValueError(f'Unexpected CFNetwork summary at {address:#x}')


def summaries(index, archive):
    events = defaultdict(list)
    counts = defaultdict(Counter)
    for line in index.read_text().splitlines():
        row = json.loads(line)
        if row.get('processImageUUID') != app_id or row.get('subsystem') != 'com.apple.CFNetwork' or row['category'] != 'Summary':
            continue
        pc = row['senderProgramCounter']
        if pc not in formats or row['senderImageUUID'] != cache_id:
            raise ValueError('Unknown CFNetwork origin')
        key = (int(datetime.datetime.fromisoformat(row['timestamp']).timestamp()), row['threadID'], pc)
        events[key].append((row['bootUUID'], row['processID']))
    if not events:
        raise ValueError('No game events')
    grouped = defaultdict(list)
    with subprocess.Popen(['/usr/bin/log', 'raw-dump', '--no-pager', '--hexdump', '--archive', archive],
                          stdout=subprocess.PIPE) as dump:
        filtered = subprocess.check_output(['rg', '-a', '-B', '25', '-A', '2',
                                            'pc:0x8f72(3ec|788) |^ +Chunks:'], stdin=dump.stdout)
        status = dump.wait()
    if status not in (0, 1) or not re.search(rb'^ +Chunks: +[0-9,]+$', filtered, re.M):
        raise ValueError(f'Incomplete raw-dump output, exit {status}')
    for record in filtered.decode(errors='replace').split('pubdata:')[1:]:
        location = re.search(r'thread:\s+([0-9a-f]+)\s+time:.*?walltime:\s+(\d+).*?location:\s+pc:(0x\w+) fmt:(0x\w+)\s+image uuid:\s+([A-F0-9-]+)', record, re.S)
        if not location:
            continue
        thread, stamp, pc, fmt, uuid = location.groups()
        key = (int(stamp), int(thread, 16), int(pc, 16))
        if key not in events:
            continue
        if uuid != cache_id or int(fmt, 16) not in formats[key[2]]:
            raise ValueError(f'Unverified format {fmt} for {key}')
        public = '\n'.join(line[10:57] for line in record[:location.start()].splitlines() if re.match(r'^0[0-9a-f]+:', line))
        decoded = subprocess.check_output(['xxd', '-r', '-p'], input=public.encode())
        messages = re.findall(rb'task (success|failure)\x00', decoded)
        if len(messages) != 1:
            raise ValueError(f'Unexpected summary for {key}')
        grouped[key].append(messages[0].decode())
    for key, owners in events.items():
        if len(set(owners)) != 1 or len(owners) != len(grouped[key]):
            raise ValueError(f'Ambiguous event group {key}: {len(owners)} indexed, {len(grouped[key])} found')
        counts[owners[0]].update(grouped[key])
    return dict(app_uuid=app_id, cache_uuid=cache_id, groups=len(events), raw_dump_exit=status,
                processes=[dict(boot_uuid=boot, pid=pid, summaries=sum(n.values()), success=n['success'], failure=n['failure'])
                           for (boot, pid), n in sorted(counts.items(), key=lambda item: item[0][1])])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('index', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('cache', type=Path)
    args = parser.parse_args()
    check_cache(args.cache)
    print(json.dumps(summaries(args.index, args.archive), indent=2))

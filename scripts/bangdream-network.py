import argparse
from collections import Counter, defaultdict
import datetime
import json
from pathlib import Path
import re
import subprocess
from uuid import UUID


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
            pattern = raw.split(b'\x00', 1)[0]
            if (not pattern.startswith(b'Task <%{public,uuid_t}.16P>.<%lu> summary for %{public}s '
                                       b'{transaction_duration_ms=%u, response_status=%ld, ')
                    or not pattern.endswith(b'cache_hit=%{bool}d}')
                    or (address != 0x9292bb9 and b'response_bytes=%lld, cache_hit=' not in pattern)):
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


system_formats = {
    791355088: (792788270, b'%s'),
    792698208: (792789470, b'unable to close due to unfinalized statements or unfinished backups'),
    2079694064: (2080564681, b'%25s:%-5d AUIOClient_StartIO failed (%d)'),
    2079726260: (2080565228, b'%25s:%-5d AURemoteIO@%p: IOThread exiting with error 0x%x'),
}
unity_id = '0BB40E9A-E8B3-3534-91ED-FD1ADA749B25'
metal_id = '4C4C4441-5555-3144-A105-951F35DDDD21'
readback_id = '7C864CA7-6152-391F-A50C-1CFAFBA8A669'
store_id = '1DF1F008-40FE-3A24-B82C-CC40D6837FC1'
drawable_id = 'C59BCC03-6EA9-380B-820C-9F1944175793'
metal_sites = {(metal_id, 0x7f4c): ('metal', 0x1514fd4),
               (drawable_id, 0x7920): ('metal', 0x1758000),
               (store_id, 0x7920): ('metal', 0x175c000),
               (store_id, 0x48714): ('dump', 0x175c251),
               (readback_id, 0x7920): ('metal', 0x1758000),
               (readback_id, 0x48420): ('dump', 0x1758251)}


def readbacks(group):
    entries = defaultdict(list)
    for ticks, time, kind, fields in group:
        if kind == 'dump':
            entries[fields['entry']].append((ticks, time, fields))
    result = []
    for number, chunks in sorted(entries.items()):
        chunks.sort(key=lambda c: c[2]['part'])
        ticks, time, first = chunks[0]
        if number != len(result) + 1 or any(f['part'] != i or f['parts'] != len(chunks)
                                            for i, (_, _, f) in enumerate(chunks, 1)):
            raise ValueError(f'Incomplete Metal entry {number}')
        line = ''.join(f['line'] for _, _, f in chunks).rstrip()
        match = re.fullmatch(r'native-metal dump (?:cb (\d+): |pipeline )(.*)', line)
        if not match:
            raise ValueError(f'Unexpected Metal entry {number}')
        result.append(dict(entry=number, mach=ticks, timestamp=time, thread=first['thread'],
                           cb=int(match[1]) if match[1] else None, detail=match[2]))
    return result


def timeline(index, archive, decoder, cache):
    for address, expected in system_formats.values():
        data = subprocess.check_output(['ipsw', 'dyld', 'dump', cache, hex(0x180000000 + address), '-s', '128', '-b'])
        if data.split(bytes(1), 1)[0] != expected:
            raise ValueError(f'Unexpected system format at {address:#x}')
    events = {}
    for line in index.read_text().splitlines():
        row = json.loads(line)
        if row.get('processImageUUID') != app_id:
            continue
        pc = row['senderProgramCounter']
        site = metal_sites.get((row['senderImageUUID'], pc))
        if row['senderImageUUID'] == unity_id and pc == 0x11978:
            kind = 'unity'
        elif site:
            kind = site[0]
        elif row['subsystem'] == 'com.apple.CFNetwork' and row['category'] == 'Summary':
            if row['senderImageUUID'] != cache_id or pc not in formats:
                raise ValueError('Unknown summary origin')
            kind = 'network'
        elif row['senderImageUUID'] == cache_id and pc in system_formats:
            kind = 'system'
        else:
            continue
        key = (UUID(row['bootUUID']), row['processID'], row['threadID'], row['machTimestamp'])
        if key in events:
            raise ValueError(f'Duplicate archive index entry {key}')
        events[key] = (kind, pc, row['timestamp'], site)
    if not events:
        raise ValueError('Missing game index')
    files = sorted(archive.glob('*/*.tracev3'))
    decoded = subprocess.check_output([decoder, *files], text=True)
    grouped = defaultdict(list)
    seen = set()
    for line in decoded.splitlines():
        row = json.loads(line)
        key = (UUID(row['boot']), row['pid'], row['thread'], row['timestamp'])
        if key not in events:
            continue
        if key in seen:
            raise ValueError(f'Duplicate trace event {key}')
        seen.add(key)
        kind, pc, time, site = events[key]
        if kind == 'network':
            if row['pc'] != pc or row['format'] not in formats[pc]:
                raise ValueError(f'Mismatched CFNetwork event {key}')
        elif site:
            if row['format'] != site[1] or (row['pc'] - pc) % 4096 or (kind == 'metal' and not row['fields']['game']):
                raise ValueError(f'Mismatched Metal state {key}')
            row['fields']['thread'] = key[2]
        elif kind == 'system':
            if row['pc'] != pc or row['format'] != system_formats[pc][0]:
                raise ValueError(f'Mismatched system event {key}')
            row['fields']['pc'] = pc
        elif row['format'] != (0x80000000 | pc) or row['fields']['items'] != 1:
            raise ValueError(f'Mismatched Unity event {key}')
        grouped[key[:2]].append((key[3], time, kind, row['fields']))
    if events.keys() != seen:
        raise ValueError(f'Unmatched events: {len(events.keys() - seen)}')
    results = []
    for (boot, pid), group in sorted(grouped.items(), key=lambda x: x[0][1]):
        group.sort()
        requests = [(t, time, f) for t, time, kind, f in group if kind == 'network']
        errors = [(t, time) for t, time, kind, f in group if kind == 'unity' and f['master_error']]
        if not requests:
            raise ValueError(f'No summaries for {pid}')
        unity = [f for _, _, kind, f in group if kind == 'unity']
        markers = {key: sum(f[key] for f in unity) for key in
                   ('metal', 'null_device', 'shader_error', 'shader_unsupported', 'game_start')}
        system = [(time, f) for _, time, kind, f in group if kind == 'system']
        audio = [dict(timestamp=time, status=f['audio'], operation='StartIO' if f['pc'] == 2079694064 else 'IOThread')
                 for time, f in system if 'audio' in f]
        sqlite = dict(unfinalized=sum(f.get('unfinalized', False) for _, f in system),
                      close_faults=sum(f.get('close_failed', False) for _, f in system))
        other = []
        for ticks, time, fields in requests:
            if fields['response_status'] == 200:
                continue
            event = dict(timestamp=time, mach=ticks, **fields)
            if errors:
                delta = datetime.datetime.fromisoformat(time) - datetime.datetime.fromisoformat(errors[-1][1])
                event['ms_since_last_master_error'] = round(delta.total_seconds() * 1000, 3)
            other.append(event)
        devices = [dict(mach=t, timestamp=time, **fields) for t, time, kind, fields in group if kind == 'metal']
        results.append(dict(boot_uuid=str(boot).upper(), pid=pid, unity_messages=len(unity), markers=markers,
                            metal_states=devices, readbacks=readbacks(group),
                            audio_errors=audio, sqlite=sqlite,
                            master_errors=[dict(mach=t, timestamp=time) for t, time in errors],
                            summaries=len(requests), outcomes=dict(Counter(f['outcome'] for _, _, f in requests)),
                            http_status=dict(sorted(Counter(f['response_status'] for _, _, f in requests).items())),
                            non_200=other,
                            statuses_before_first_error=dict(Counter(f['response_status'] for t, _, f in requests
                                                                     if t < errors[0][0])) if errors else None))
    return dict(indexed=len(events), matched=len(seen), trace_files=[str(f) for f in files], processes=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('index', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--decoder', type=Path)
    args = parser.parse_args()
    check_cache(args.cache)
    result = (timeline(args.index, args.archive, args.decoder, args.cache) if args.decoder
              else summaries(args.index, args.archive))
    print(json.dumps(result, indent=2))

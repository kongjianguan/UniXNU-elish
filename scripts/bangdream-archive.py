import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import uuid

folder = Path(sys.argv[1])
raw = folder / 'diagnostics'
archive = folder / 'boot.logarchive'
records = [json.loads(line) for line in (folder / 'capture.jsonl').read_text().splitlines()]
if not records[0]['processes'] or records[0]['processes'] != records[-1]['processes']:
    raise ValueError('Game process changed during capture')
process, = records[0]['processes']
pid = int(process.split()[0])
end_ms = int(re.search(r'uptime_ms=(\d+)', records[-1]['end'])[1])
for item in records[1:-1]:
    data = (raw / item['file']).read_bytes()
    if len(data) != item['before']['size'] or hashlib.sha256(data).hexdigest() != item['sha256']:
        raise ValueError(item['file'])
clock = subprocess.check_output(['/usr/bin/log', 'raw-dump', '--no-pager', '--timesync', raw / 'timesync'], text=True)
boot = clock.rsplit('== boot', 1)[1]
identifier = str(uuid.UUID(re.search(r'uuid:\s+(\S+)', boot)[1])).upper()
num, den = map(int, re.search(r'timebase:\s+(\d+) / (\d+)', boot).groups())
points = re.findall(r'cont:\s+(\d+)\s+wall:\s+(\d+)', boot)
tick, wall = map(int, points[-1])
end = end_ms * 1000000 * den // num
if tick >= end or abs(wall + (end - tick) * num // den - records[-2]['ended_ns']) > 10**10:
    raise ValueError('Capture clock mismatch')
start_ref = dict(UUID=identifier, ContinuousTime=0, WallTime=int(re.search(r'wallclock:\s+(\d+)', boot)[1]))
end_ref = dict(UUID=identifier, ContinuousTime=end, WallTime=wall + (end - tick) * num // den)
source = plistlib.loads((raw / 'version.plist').read_bytes())
info = dict(OSArchiveVersion=6, ArchiveIdentifier=str(uuid.uuid4()).upper(), SourceIdentifier=source['Identifier'], EndTimeRef=end_ref)
archive.mkdir(exist_ok=True)
for sub in ['Persist', 'HighVolume', 'Special', 'Signpost', 'Live']:
    info[sub+'Metadata'] = dict(OldestTimeRef=start_ref)
    if sub != 'Live':
        info[sub+'SizeLimit'] = 2**64 - 1
        (archive / sub).mkdir(exist_ok=True)
(archive / 'timesync').mkdir(exist_ok=True)
for item in records[1:-1]:
    src, dest = raw / item['file'], archive / item['file']
    if not dest.exists():
        os.link(src, dest)
    if not src.samefile(dest):
        raise ValueError(dest)
(archive / 'Info.plist').write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
rows = subprocess.check_output(['/usr/bin/log', 'show', '--no-pager', '--archive', archive, '--style', 'ndjson',
                                '--info', '--debug', '--predicate', f'processID == {pid}'], text=True).splitlines()
selected = [line for line in rows if json.loads(line).get('bootUUID') == identifier]
if not selected:
    raise ValueError('No process logs from this boot')
(folder / 'pid.jsonl').write_text('\n'.join(selected) + '\n')
print(identifier, pid, end_ms, len(selected))

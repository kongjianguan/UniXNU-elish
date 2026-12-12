import hashlib
import json
from pathlib import Path
import re
import runpy
import sys
import time

api = runpy.run_path(str(Path(__file__).with_name('bangdream-hil.py')))
command = api['command']
client = api['client']
root = '/private/var/db/diagnostics/'
out = Path(sys.argv[1]) / 'diagnostics'
out.mkdir(parents=True)


def stat(name):
    raw = command('stat', root + name)
    return {field: int(re.search(field.encode() + rb'=(\d+)', raw)[1]) for field in ('size', 'mtime')}


def capture(name):
    started = time.time_ns()
    before = stat(name)
    size = before['size']
    if not 0 < size <= 24000000:
        raise ValueError((name, before))
    data = bytearray()
    while len(data) < size:
        block = command('cat', root + name, str(len(data)), str(min(65536, size - len(data))))
        if not block:
            raise EOFError(name)
        data.extend(block)
        if len(data) % 524288 == 0:
            client.close()
    after = stat(name)
    if after['size'] < size or len(data) != size:
        raise ValueError((name, before, after))
    (out / name).write_bytes(data)
    print(json.dumps(dict(file=name, before=before, after=after, started_ns=started, ended_ns=time.time_ns(),
                          sha256=hashlib.sha256(data).hexdigest())), flush=True)
    client.close()


with client:
    print(json.dumps(dict(start=command('ping').decode(), processes=api['processes']())), flush=True)
    capture('version.plist')
    for sub, ext, count in [('timesync', '.timesync', 2), ('Persist', '.tracev3', 3),
                            ('Special', '.tracev3', 3), ('HighVolume', '.tracev3', 3)]:
        (out / sub).mkdir()
        files = sorted(f for f in command('ls', root + sub).decode().splitlines() if f.endswith(ext))
        for file in reversed(files[-count:]):
            capture(sub + '/' + file)
    print(json.dumps(dict(end=command('ping').decode(), processes=api['processes']())), flush=True)

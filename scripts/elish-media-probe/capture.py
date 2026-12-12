import argparse
import base64
import hashlib
import itertools
import json
from pathlib import Path
import sys
import tarfile
import time
import uuid

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'sprints/20261130/hil-run27-hotdebug-gfx'))
import elish_dbg

parser = argparse.ArgumentParser()
parser.add_argument('directory', type=Path)
parser.add_argument('actions', nargs='+')
parser.add_argument('--tcp', default='192.168.1.92:4822')
parser.add_argument('--token', type=Path, default=root / '.local/elish-display/debug-token.txt')
args = parser.parse_args()
args.directory.mkdir(parents=True, exist_ok=True)
elish_dbg.MAX_RESPONSE = 1048576
sequence = itertools.count(1)


def command(*words):
    start = time.monotonic_ns()
    data = bytearray()
    for status, chunk in client.responses(next(sequence), list(words)):
        data.extend(chunk)
        if status == b'ERR':
            raise RuntimeError(data.decode('utf-8', errors='replace'))
        if status == b'OK':
            return start, time.monotonic_ns(), bytes(data)
    raise OSError('Missing EDB2 reply')


def install():
    tag = args.directory.name
    manifest = json.loads((root / '.local/images' / tag / (tag + '.manifest.json')).read_text())
    archive = root / '.local/elish-media-probe/ElishMediaProbe.tar.gz'
    with tarfile.open(archive) as package:
        executable = package.extractfile('ElishMediaProbe.app/ElishMediaProbe').read()
    if hashlib.sha256(executable).hexdigest() != manifest['media_probe']['sha256']:
        raise ValueError('Application does not match the image')
    uid = str(uuid.uuid4()).upper()
    dest = f'/private/var/containers/Bundle/Application/{uid}'
    remote = f'/private/var/ngpu/{uid}.tar.gz'
    app = dest + '/ElishMediaProbe.app'
    bundle = 'local.elish.MediaProbe'
    data = archive.read_bytes()
    print('upload', len(data), dest, flush=True)
    try:
        for offset in range(0, len(data), 2700):
            block = base64.b64encode(data[offset:offset + 2700]).decode('ascii')
            command('put-chunk', remote, str(offset), block, *(['trunc'] if not offset else []))
        print(command('untar-gz', remote, dest, '33', '33')[2].decode(), flush=True)
    finally:
        command('rm-rf', remote)
    actual = b''.join(command('cat', app + '/ElishMediaProbe', str(i), '32768')[2]
                      for i in range(0, len(executable), 32768))
    if actual != executable:
        raise ValueError('Installed executable readback')
    print(command('register-dict', bundle, app, dest, 'User')[2].decode(), flush=True)
    time.sleep(1)
    print(command('open-app', bundle)[2].decode(), flush=True)


def capture(prefix, seconds, tap):
    dest = args.directory / prefix
    dest.mkdir(exist_ok=False)
    end = time.monotonic() + seconds
    trigger = end - seconds + 0.5
    with (dest / 'frames.jsonl').open('x') as timestamps:
        for i in itertools.count():
            start, stop, data = command('screenshot', '4')
            w, h, scale, png = elish_dbg.decode_escr_to_png(data)
            frame = dest / f'{i:05}.png'
            frame.write_bytes(png)
            print(json.dumps(dict(file=frame.name, start_ns=start, end_ns=stop, width=w, height=h, scale=scale)),
                  file=timestamps, flush=True)
            if tap and time.monotonic() >= trigger:
                print('tap', *tap, command('tap', *tap)[2].decode(), flush=True)
                tap = []
            if time.monotonic() >= end:
                print(prefix, i + 1, 'frames', flush=True)
                return


with elish_dbg.EncryptedTcpClient(args.tcp, args.token) as client:
    for action in args.actions:
        words = action.split()
        print(time.strftime('%H:%M:%S'), action, flush=True)
        if words == ['install']:
            install()
        elif words[0] == 'wait':
            time.sleep(float(words[1]))
        elif words[0] == 'record':
            if len(words) not in (3, 5):
                parser.error('record PREFIX SECONDS [X Y]')
            capture(words[1], float(words[2]), words[3:])
        elif words[0] == 'still':
            _, _, data = command('screenshot', words[2] if len(words) == 3 else '4')
            (args.directory / (words[1] + '.png')).write_bytes(elish_dbg.decode_escr_to_png(data)[3])
        else:
            _, _, data = command(*words)
            print(data.decode('utf-8', errors='replace'), flush=True)

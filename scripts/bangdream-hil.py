import base64
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import sys
import time

root = Path.cwd()
sys.path.insert(0, str(root / 'sprints/20261130/hil-run27-hotdebug-gfx'))
import elish_dbg as edb

edb.MAX_RESPONSE = 1048576
folder = Path(sys.argv[1])
archive = root / '.local/dag-bangdream/staging/bangdream-bundle.tar.gz'
package = 'com.bilibili.star'
container = '/private/var/containers/Bundle/Application/FE2A8098-4129-57FD-A19C-7096C2991C8F'
app = container + '/BanGDream.app'
remote = '/private/var/ngpu/bd-0b22cb0dc5e8419a.tar.gz'
ids = itertools.count(1)
client = edb.EncryptedTcpClient(os.environ['ELISH_EDB_ADDR'], root / '.local/elish-display/debug-token.txt')


def log(*values):
    print(time.strftime('%H:%M:%S'), *values, flush=True)


def command(*words):
    data = bytearray()
    for status, block in client.responses(next(ids), list(words), time.monotonic()+38):
        data.extend(block)
        if status == b'ERR':
            raise RuntimeError(words[0], data.decode(errors='replace'))
        if status == b'OK':
            return bytes(data)
    raise OSError('missing response')


def upload():
    data = archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != '0b22cb0dc5e8419a501039cac71b9c84661374e4b05bc9b519978c4894e85a9d':
        raise ValueError('bundle identity')
    offset = 0
    try:
        stat = command('stat', remote)
        offset = int(re.search(rb'\bsize=(\d+)', stat)[1])
    except RuntimeError as error:
        if 'No such file' not in str(error):
            raise
    log('transfer', offset, len(data))
    for start in range(offset, len(data), 2700*24):
        pending = []
        deadline = time.monotonic() + 25
        for i in range(start, min(start+2700*24,len(data)), 2700):
            seq = next(ids)
            args = ['put-chunk', remote, str(i), base64.b64encode(data[i:i+2700]).decode()]
            if not i:
                args.append('trunc')
            client.send_record(edb.request_bytes(seq,args), deadline)
            pending.append(seq)
        for seq in pending:
            actual, status, payload = edb.decode_response(client.recv_record(deadline))
            if actual != seq or status != b'OK':
                raise RuntimeError(actual, seq, status, payload[:100])
        if (start-offset) % (2700*24*96) == 0:
            log('upload',min(start+2700*24,len(data)))
    log('uploaded',command('stat',remote))
    log('extract',command('untar-gz',remote,container,'33','33'))
    command('rm-rf',remote)


def setup():
    apps = command('ls-apps').decode().splitlines()
    match = [line for line in apps if line.split('\t')[0] == package]
    log('ls-apps',match)
    if not match:
        try:
            log('executable',command('stat',app+'/BanGDream'))
        except RuntimeError as error:
            if 'No such file' not in str(error):
                raise
            upload()
    elif len(match) != 1 or match[0].split('\t')[-1] != app:
        raise ValueError('Unexpected installed bundle path')
    executable = app + '/BanGDream'
    info = command('stat', executable)
    if b'size=67808 ' not in info:
        raise ValueError('Unexpected executable size')
    raw = b''.join(command('cat', executable, str(i), '32768') for i in range(0, 67808, 32768))
    digest = hashlib.sha256(raw).hexdigest()
    log('executable', digest)
    if digest != 'd1017c4f7a88dbf64a7f0915d27536141c9f3d9fb6fc232e8efde59bb65d6b0b':
        raise ValueError('installed executable identity')
    if not match:
        registration = command('register-dict', package, app, container, 'User')
        log('register', registration)
        if b'registerApplicationDictionary=1' not in registration:
            raise RuntimeError('Registration failed')
        time.sleep(1)
    log('open', command('open-app',package))


def processes():
    return [line for line in command('ps').decode().splitlines() if line.endswith('/BanGDream.app/BanGDream')]


def snapshot(path, stream):
    start = time.monotonic_ns()
    raw = command('screenshot','4')
    end = time.monotonic_ns()
    w, h, scale, png = edb.decode_escr_to_png(raw)
    path.write_bytes(png)
    print(json.dumps(dict(file=path.name, start_ns=start, end_ns=end, width=w, height=h, scale=scale)), file=stream, flush=True)


def measure():
    series = folder / time.strftime('game-%H%M%S')
    series.mkdir()
    deadline = time.monotonic() + 10
    pid = processes()
    while not pid and time.monotonic() < deadline:
        time.sleep(0.2)
        pid = processes()
    log('initial-pid', pid)
    if len(pid) != 1:
        raise RuntimeError('Missing or ambiguous BanGDream PID')
    log('window-start', command('window-start', 'bangdream'))
    start = time.monotonic()
    try:
        with (series / 'frames.jsonl').open('x') as times:
            for i in itertools.count():
                alive = processes()
                elapsed = time.monotonic() - start
                log('pid', round(elapsed, 3), alive)
                snapshot(series / f'{i:05}.png', times)
                if alive != pid or elapsed >= 300:
                    break
                client.close()
                time.sleep(min(0.35 if elapsed < 15 else 2, 300 - elapsed))
    finally:
        log('window-end', command('window-end', 'bangdream'))
    final = processes()
    log('final-pid', final)
    for n in (0,1):
        if n:
            time.sleep(4)
        (series/f'klog{n}.log').write_bytes(command('klog','65536'))
        names = command('ls','/private/var/mobile/Library/Logs/CrashReporter').decode().splitlines()
        log('crash', [line for line in names if 'BanGDream' in line][-6:])


    if alive != pid or final != pid or elapsed < 300:
        raise RuntimeError('BanGDream exited or restarted before the measurement completed')


if __name__ == '__main__':
    with client:
        log('ping',command('ping'))
        setup()
        measure()

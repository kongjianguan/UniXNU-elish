import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time

api = runpy.run_path(str(Path(__file__).with_name('bangdream-hil.py')))
command = api['command']
log = api['log']
folder = api['folder']
client = api['client']
processes = api['processes']
directory = folder / sys.argv[2]
directory.mkdir()


def frame(name, *args):
    begin = time.monotonic_ns()
    raw = command(*args)
    end = time.monotonic_ns()
    w, h, scale, png = api['edb'].decode_escr_to_png(raw)
    path = directory / f'{name}.png'
    path.write_bytes(png)
    path.with_suffix('.escr').write_bytes(raw)
    rgb = subprocess.check_output(['magick', path, '-depth', '8', 'rgb:-'])
    if len(rgb) != w*h*3:
        raise ValueError('decoded size')
    rgb_pixels = sum(bool(r | g | b) for r, g, b in zip(rgb[::3], rgb[1::3], rgb[2::3], strict=True))
    entry = dict(file=path.name, start_ns=begin, end_ns=end, width=w, height=h, scale=scale,
                 nonblack=rgb_pixels, payload_sha256=hashlib.sha256(raw).hexdigest(),
                 sha256=hashlib.sha256(png).hexdigest())
    with (directory / 'frames.jsonl').open('a') as out:
        print(json.dumps(entry), file=out)
    log('frame', name, scale, rgb_pixels, processes())


def window(name, seconds):
    log(command('window-start', name))
    try:
        time.sleep(seconds)
    finally:
        log(command('window-end', name))


def capture(name):
    frame(name, 'screenshot', '4')
    frame(name+'2', 'screenshot', '2')
    frame(name+'Crop', 'screenshot-crop', '544', '1024', '512', '512')


def motion_control():
    bundle = 'local.elish.MediaProbe'
    apps = command('ls-apps').decode().splitlines()
    paths = [line.split('\t')[-1] for line in apps if line.split('\t')[0] == bundle]
    executable = Path('.local/elish-media-probe/ElishMediaProbe.app/ElishMediaProbe').read_bytes()
    manifest = json.loads(Path(f'.local/images/{folder.name}/{folder.name}.manifest.json').read_text())
    digest = hashlib.sha256(executable).hexdigest()
    if digest != manifest['media_probe']['sha256']:
        raise ValueError('control executable mismatch')
    installed = None
    if len(paths) == 1:
        remote = paths[0] + '/ElishMediaProbe'
        try:
            info = command('stat', remote)
        except RuntimeError as error:
            if 'No such file or directory' not in str(error):
                raise
        else:
            if f'size={len(executable)} '.encode() in info:
                installed = b''.join(command('cat', remote, str(i), '32768') for i in range(0, len(executable), 32768))
    if installed != executable:
        client.close()
        subprocess.run([sys.executable, '-u', 'scripts/elish-media-probe/capture.py', str(folder), 'install'], check=True)
    else:
        log(command('open-app', bundle))
    log('control-executable', digest)
    time.sleep(4)
    matches = [line for line in command('ps').decode().splitlines() if line.endswith('/ElishMediaProbe.app/ElishMediaProbe')]
    if len(matches) != 1:
        raise RuntimeError('missing control process')
    log('control-pid', matches)


with client:
    log(command('ping'))
    log(command('display-info'))
    log(command('flush-get'), command('tu-get'))
    if sys.argv[2] == 'control':
        capture('settings')
        motion_control()
        window('motion', 5)
        frame('motion', 'screenshot', '4')
        log(command('tap', '300', '206'))
        time.sleep(4)
        window('wide', 6)
        capture('wide')
        log(command('open-app', 'com.apple.Preferences'))
        time.sleep(4)
        frame('before', 'screenshot', '4')
    api['setup']()
    time.sleep(3)
    frame('start', 'screenshot', '4')
    (directory / 'early.log').write_bytes(command('klog', '65536'))
    time.sleep(8)
    capture('game')
    window('isolated', 15)
    capture('after')
    (directory / 'later.log').write_bytes(command('klog', '65536'))
    log('after-game', processes())
    log(command('open-app', 'com.apple.Preferences'))
    time.sleep(5)
    capture('recovered')
    (directory / 'return.log').write_bytes(command('klog', '65536'))
    log('complete', processes())

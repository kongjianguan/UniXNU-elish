import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'wsl'))
import elish_watchdog

work = Path('.local/p2-work')
work.mkdir(exist_ok=True, parents=True)
parser = argparse.ArgumentParser()
parser.add_argument('folder', type=Path)
parser.add_argument('manifest', type=Path)
parser.add_argument('--bangdream', action='store_true')
args = parser.parse_args()
folder, manifest_path = args.folder, args.manifest
m = json.loads(manifest_path.read_text())
image = Path('.local/images') / m['tag'] / Path(m['image']).name
serial = '551038f4'
base = Path('sprints/20261212/p2-v3-fling')
client = [sys.executable, str(base/'dbg.py'), '--tcp', '192.168.1.92:4822']
lock = (work/'board.lock').open('a')
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
folder.mkdir(exist_ok=False, parents=True)

def fastboot():
    devices = subprocess.check_output(['fastboot', 'devices'], text=True, timeout=5)
    return any(line.split() == [serial, 'fastboot'] for line in devices.splitlines())

def record(*args, timeout=7):
    print(time.strftime('%H:%M:%S'), *args, flush=True)
    try:
        result = subprocess.run(client + list(args), timeout=timeout)
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0

elish_watchdog.check_args(m['args'])
required = {'elish-hil=normal', 'elish-hil-run=' + m['kernel_sha256'][:16]}
if (image.name != m['tag'] + '-debug-hil.img' or not m['watchdog_image_suffix'] or
        not required.issubset(m['args']) or len(' '.join(m['args'])) > 1023 or
        m['payload']['EFI/UniXNU/Payloads/kernel.macho'] != m['kernel_sha256'] or
        m['loader']['preserved_modules'] != 111):
    sys.exit('watchdog mismatch')
raw = image.read_bytes()
elish_watchdog.check_kernel(raw)
if (hashlib.sha256(raw).hexdigest() != m['image_sha256'] or b'[elish-boot] wdt early arm' not in raw or
        ' '.join(m['args']).encode() not in raw):
    sys.exit('image mismatch')
del raw
if not fastboot() or 'product: elish' not in subprocess.check_output(['fastboot','-s',serial,'getvar','product'], text=True, stderr=subprocess.STDOUT, timeout=5):
    sys.exit('device mismatch')
print(image, m['image_sha256'], time.strftime('%H:%M:%S'), flush=True)
logger = subprocess.Popen([sys.executable, str(base/'termios_logger.py'), str(folder/'console.log')])
try:
    subprocess.run(['fastboot','-s',serial,'boot',str(image)], check=True, timeout=45)
    start = time.monotonic()
    time.sleep(13)
    while time.monotonic() - start < 145:
        if fastboot():
            sys.exit('returned before ping')
        if record('ping',timeout=3):
            break
        time.sleep(1)
    else:
        sys.exit('TCP timeout')
    if args.bangdream:
        with (folder / 'game.log').open('x') as log:
            subprocess.run([sys.executable, '-u', 'scripts/bangdream-hil.py', str(folder)],
                           check=True, timeout=elish_watchdog.SECONDS-5-(time.monotonic()-start),
                           stdout=log, stderr=subprocess.STDOUT)
    else:
        record('open-app','com.apple.Preferences',timeout=30)
        time.sleep(8)
        record('screenshot','--scale','4','-o',str(folder/'settings.png'))
        while time.monotonic() - start < elish_watchdog.SECONDS-30 and not (folder/'finish').exists() and not fastboot():
            time.sleep(2)
finally:
    if not fastboot():
        for _ in range((elish_watchdog.SECONDS+160)//2):
            time.sleep(2)
            if fastboot():
                break
    logger.terminate()
    logger.wait(timeout=5)
    subprocess.run(['fastboot','devices'],check=True)
    if not fastboot():
        sys.exit('fastboot return not confirmed')
    product = subprocess.check_output(['fastboot', '-s', serial, 'getvar', 'product'],
                                      text=True, stderr=subprocess.STDOUT, timeout=5)
    if 'product: elish' not in product:
        sys.exit('fastboot identity mismatch')
    print('recovered', time.strftime('%H:%M:%S'), flush=True)

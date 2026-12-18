import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import elish_disk as disk


def require(valid, label):
    if not valid:
        raise ValueError(label)


def measure(peak):
    values = json.loads(subprocess.check_output(['bash', 'scripts/elish-status.sh', '--disk-json']))
    donor = int(disk.local_du('-sk', '/mnt/d/workspace/git_repo/UniXNU-elish').split()[0]) * 1024
    require(min(values['mac'], donor, values['wsl_build'], values['vhdx']) > 0, 'missing disk measurement')
    free = min(shutil.disk_usage(ROOT).free, values['host_free'])
    budgets = [disk.budget('mac', values['mac'] + donor, peak, free),
               disk.budget('wsl_build', values['wsl_build'], 0, values['wsl_free']),
               disk.budget('vhdx', values['vhdx'], disk.VHDX_PEAK, min(free, values['wsl_free']))]
    require(all(row['allowed'] and not row['pressure'] for row in budgets)
            and free >= peak + disk.VHDX_PEAK, budgets)
    print('repository, WSL read-only, VHDX, free, Windows reservation:',
          *(row['used'] for row in budgets), free, peak, flush=True)
    return budgets[0]['used'], values['wsl_build']


def main():
    parser = argparse.ArgumentParser(description='只在 Windows 本机运行静态库构建，WSL 仅持锁、计量及提供只读输入')
    parser.add_argument('label')
    parser.add_argument('action', choices=['tools', 'inputs', 'offset', 'slotmask', 'verify'])
    args = parser.parse_args()
    require(re.fullmatch(r'sm[0-9]{2}', args.label), 'stage name')
    require(Path.cwd() == ROOT and ROOT.is_relative_to('/mnt/c') and os.getenv('WSL_DISTRO_NAME') == 'Ubuntu'
            and not os.getenv('ELISH_WIN_HOST') and Path(os.environ['TMPDIR']) == ROOT / '.local/win-draw-work', 'host')
    donor = Path('/mnt/d/workspace/git_repo/UniXNU-elish/scripts/elish_disk.py')
    python = Path('/mnt/c/Users/he/AppData/Local/Programs/Python/Python313/python.exe')
    with donor.open('rb') as source, (ROOT / 'scripts/elish_disk.py').open('rb') as local:
        for guard in (source, local):
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        peak = 12 * disk.GIB
        before, wsl = measure(peak)
        script = subprocess.check_output(['wslpath', '-w', HERE / 'native.py'], text=True).strip()
        result = subprocess.run([python, '-I', '-B', '-u', script, args.label, args.action], cwd=ROOT,
                                input=b'windows-reserved\n')
        after, current = measure(0)
        require(after <= before + peak and current == wsl, 'unexpected build volume delta')
        sys.exit(result.returncode)


if __name__ == '__main__':
    main()

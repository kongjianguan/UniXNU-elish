import argparse
import fcntl
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / '.local/win-draw-work'
STAGE = WORK / 'fp16-01'
sys.path[:0] = [str(ROOT / 'scripts/upstream'), str(ROOT / 'scripts')]
import sources
import elish_disk as disk

profile = runpy.run_path(str(ROOT / 'scripts/upstream/verify-profile.py'))
measure = runpy.run_path(str(ROOT / 'sprints/20261218/door-slotmask/reserve.py'))['measure']


def check(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('actions', nargs='+', choices=['tools', 'mesa', 'offset', 'fp16', 'spirv', 'compare'])
    args = parser.parse_args()
    check(ROOT == Path.cwd() and ROOT.is_relative_to('/mnt/c') and STAGE.resolve() == STAGE
          and Path(os.environ['TMPDIR']) == WORK and os.getenv('WSL_DISTRO_NAME') == 'Ubuntu', 'host')
    donor = Path('/mnt/d/workspace/git_repo/UniXNU-elish/scripts/elish_disk.py')
    with donor.open('rb') as source, (ROOT / 'scripts/elish_disk.py').open('rb') as local:
        for guard in source, local:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        peak = 8 * disk.GIB
        before, wsl = measure(peak)
        sequence = sources.build_entries(profile['configuration']('offset')[0])['turnip']
        check(len(sequence) == 49, 'Turnip patches')
        python = '/mnt/c/Users/he/AppData/Local/Programs/Python/Python313/python.exe'
        script = subprocess.check_output(['wslpath', '-w', HERE / 'windows.py'], text=True).strip()
        try:
            subprocess.run([python, '-I', '-B', '-u', script, *args.actions], check=True,
                           input=json.dumps(sequence).encode())
        finally:
            after, current = measure(0)
            check(after <= before + peak and current == wsl, 'volume delta')


if __name__ == '__main__':
    main()

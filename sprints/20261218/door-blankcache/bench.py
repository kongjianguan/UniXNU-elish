import fcntl
import json
import os
from pathlib import Path
import runpy
from statistics import median
import subprocess
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PAIR = runpy.run_path(str(HERE.parent / 'door-draw/local-pair.py'))
ROOT = PAIR['ROOT']
TOOLS = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
check = PAIR['check']


def build(folder, mode, label):
    work = folder / mode
    work.mkdir()
    reference = json.loads((PAIR['WORK'] / 'profile73reuse/readback/build.json').read_bytes())
    receipt = json.loads((PAIR['WORK'] / label / 'build.json').read_bytes())
    rust = TOOLS['door_profile'].rust_bridge
    with patch.object(rust, 'patches', rust.patches.copy()):
        TOOLS['prepare_sources'](work, mode, reference)
    source = work / 'NativeBridgeMetalFrontend.mm'
    header = work / 'bridge/NativeMetalObjects.h'
    check(receipt['mode'] == mode and PAIR['digest'](source) == receipt['sources'][source.name] and
          PAIR['digest'](header) == receipt['sources']['bridge/NativeMetalObjects.h'], '组件来源变化')
    text = source.read_text()
    snapshot = text[text.index('template<unsigned Count> struct NBPassPrefix {'):text.index('struct NBRenderBindings {')]
    program = (HERE / 'restore.cc').read_text().replace('#include "snapshot.inc"', snapshot)
    target = work / 'bench'
    subprocess.run(['clang++-20', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-I', work,
                    '-DCACHED=' + str(int(mode == 'blankcache')), '-x', 'c++', '-', '-o', target],
                   input=program, text=True, check=True, env=dict(os.environ, TMPDIR=str(work)))
    return target


def run(folder):
    binaries = [build(folder, 'mrt', 'win-blank-mrt-01'), build(folder, 'blankcache', 'win-blank-cache-02')]
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    print('CPU', cpu, 'ns per 26 restores, alternating order')
    for pattern in ('stable', 'changing'):
        rows = [[], []]
        for index in range(10):
            for group in (index % 2, 1 - index % 2):
                result = subprocess.check_output([binaries[group], pattern], text=True)
                rows[group].append(float(result))
        print(pattern, rows, 'medians', [median(values) for values in rows])


if __name__ == '__main__':
    scratch = (ROOT / '.local/win-draw-work').resolve(strict=True)
    check(ROOT.is_relative_to('/mnt/c') and scratch.is_relative_to(ROOT) and Path.cwd() == ROOT, 'C: workspace only')
    with (PAIR['DONOR'] / 'scripts/elish_disk.py').open('rb') as donor:
        fcntl.flock(donor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        PAIR['check_space']()
        with TOOLS['door_profile'].reserve(16), tempfile.TemporaryDirectory(dir=scratch) as temporary:
            run(Path(temporary))

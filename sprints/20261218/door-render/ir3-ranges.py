import argparse
import fcntl
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

from ubo import PAIR, ROOT, measure, mesa_sources, require

PATCH = 'drivers/AdrenoMetal/bridge/turnip-guarded-descriptors.patch'
RANGES = 'ir3/ir3_nir_analyze_ubo_ranges.c'


def function(source, name):
    start = source.index('\n' + name + '(')
    start = source.rindex('\n', 0, start) + 1
    return source[start:source.index('\n}', start) + 2] + '\n'


def exercise(folder, files):
    header = files['ir3/ir3_compiler.h']
    start = header.index('enum ir3_shader_debug {')
    declarations = header[start:header.index('};', start) + 2] + '\n'
    declarations += 'enum ir3_shader_debug ir3_shader_debug;\n'
    declarations += function(header, 'ir3_shader_debug_hash_key')
    relative = 'src/freedreno/' + RANGES
    target = folder / relative
    target.parent.mkdir(parents=True)
    target.write_text(files[RANGES])
    patch = (ROOT / PATCH).read_text()
    start = patch.index('--- a/' + relative + '\n')
    excerpt = patch[start:patch.index('\n--- a/', start) + 1]
    subprocess.run(['git', 'apply', '--directory=' + str(folder.relative_to(ROOT)), '-'],
                   input=excerpt, cwd=ROOT, check=True, text=True)
    patched = target.read_text()
    for name in ('get_existing_range', 'merge_neighbors', 'gather_ubo_ranges', 'assign_offsets', 'ir3_nir_analyze_ubo_ranges'):
        declarations += function(patched, name)
    (folder / 'ranges.inc').write_text(declarations)
    environment = dict(os.environ, TMPDIR=str(folder))
    executable = folder / 'ranges'
    subprocess.run(['clang-20', '-std=c11', '-O2', '-Wall', '-Werror', '-I', folder,
                    Path(__file__).with_suffix('.c'), '-o', executable], check=True, env=environment)
    subprocess.run([executable], cwd=folder, check=True, env=environment)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    donor = args.root.resolve(strict=True)
    temporary = Path(os.environ['TMPDIR']).resolve(strict=True)
    require(ROOT.is_relative_to('/mnt/c') and donor == PAIR['DONOR'] and temporary.is_relative_to(ROOT / '.local'),
            '仅允许 C 盘离线测试')
    reserve = runpy.run_path(str(ROOT / 'scripts/elish-hotupdate/common.py'))['disk_reservation']
    with (donor / 'scripts/elish_disk.py').open('rb') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with reserve(16), tempfile.TemporaryDirectory(dir=temporary) as work:
            PAIR['check_space']()
            manifest = measure.read(donor / '.local/images/door-73reuse/door-73reuse.manifest.json')
            source, files = mesa_sources(donor)
            require(manifest['inputs'][PATCH] == measure.digest(ROOT / PATCH) and
                    manifest['inputs'][source['archive']] == source['archive_sha256'], '保护补丁或原始码不匹配')
            exercise(Path(work), files)

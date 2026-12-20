import argparse
import fcntl
import os
from pathlib import Path
import sys

from native import FP16_STAGE, PATCH_FILES, ROOT, STAGE, TARGET, digest

sys.path[:0] = [str(ROOT / 'scripts/wsl'), str(ROOT / 'scripts'), str(ROOT / 'scripts/upstream')]
from door_inputs import DONOR, PAIR, REPLAY, SCRIPTS, check, read
from door_cpuv2 import LABELS, METAL_PATCH, PINS, RUST_PATCHES, compare


def compare_specs(control, trial):
    check(control['target'] == trial['target'] == TARGET, 'target')
    check(control['tools'] == trial['tools'] and control['env'] == trial['env'], 'tool environment')
    check(control['sources'] == trial['sources'], 'source origins')
    check(set(control['compiled_sources']) == set(trial['compiled_sources']), 'source inventory')
    changed = {name for name, sha in control['compiled_sources'].items()
               if trial['compiled_sources'][name] != sha}
    check(changed == set(PATCH_FILES), 'compiled source delta')


def verify(mode, folder):
    record, metadata = PAIR['verify'](folder, mode)
    stage, cache, sources_sha, result_sha = PINS[mode]
    spec, result = (read(stage / mode / name) for name in ('sources.json', 'result.json'))
    profile = REPLAY['PROFILE']
    order, turnip, driver = profile['configuration']('offset')
    if mode == 'cpuv2':
        order['metal'].append(ROOT / METAL_PATCH)
        for rp in RUST_PATCHES:
            order['translator'].append(ROOT / rp)
    profile['verify_order'](order, record, spec)
    original = read(DONOR / turnip.relative_to(ROOT) / 'turnip.json')
    check(driver == original['inputs'] and driver.items() <= record['inputs'].items(), 'Turnip inputs')
    check(spec['inputs'].items() <= record['inputs'].items(), 'Rust inputs')
    gpu = read(folder / 'NativeAdrenoMetal.bundle/gpu-build.json')
    check(gpu['bridge_component'] == gpu['component'] and result['arm64_objects'] == 523, 'runtime binding')
    check(len(spec['compiled_sources']) == 6073, 'source count')
    profile['verify_cache'](gpu, spec, dict(result, files=len(spec['compiled_sources'])), original, record)
    print(mode, 'build', digest(folder / 'build.json'), flush=True)
    return record, {key: value for key, value in metadata.items() if key not in
                    ('runtime', 'component', 'bridge_component', 'cache_build', 'rust_bridge_sha256',
                     'metal_source_sha256')}


def main():
    parser = argparse.ArgumentParser(description='对 cpuv2 静态库签名、打包并与已验证 offset 对照组核对')
    parser.add_argument('--build', choices=('cpuv2',))
    parser.add_argument('--key', type=Path)
    args = parser.parse_args()
    check(bool(args.build) == bool(args.key), 'key only for signing')
    check(ROOT.is_relative_to('/mnt/c') and Path.cwd() == ROOT and sys.version_info[:2] == (3, 12)
          and os.getenv('WSL_DISTRO_NAME') == 'Ubuntu' and not os.getenv('ELISH_WIN_HOST')
          and Path(os.environ['TMPDIR']).resolve(strict=True) == STAGE.parent, 'C: local only')
    pairs = dict(zip(('offset', 'cpuv2'), (PAIR['WORK'] / label for label in LABELS), strict=True))
    with (DONOR / 'scripts/elish_disk.py').open('rb') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        compare_specs(read(FP16_STAGE / 'offset/sources.json'), read(STAGE / 'cpuv2/sources.json'))
        if args.build:
            folder = pairs[args.build]
            check(folder.resolve() == folder and not folder.exists(), 'new label required')
            PAIR['run'](SCRIPTS / 'wsl/verify-metal.py', args.build, folder.name, '--cpuv2-pair')
            PAIR['run'](PAIR['CLIENT'], 'pack', '--component', 'metal-bundle', '--version', '7.3.0', '--key', args.key,
                        '--artifact', folder / 'NativeAdrenoMetal.bundle', '--output-package', folder / 'offline-package')
            verify(args.build, folder)
        else:
            (control, first), (trial, second) = [verify(mode, folder) for mode, folder in pairs.items()]
            check(first == second, 'GPU metadata')
            compare(control, trial)
            print('PASS: verified signed offset / cpuv2 pair')


if __name__ == '__main__':
    main()

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
DONOR = Path('/mnt/d/workspace/git_repo/UniXNU-elish')
WORK = ROOT / '.local/gfx-work/yuanshen'
SCRIPTS = ROOT / 'scripts'
CLIENT = SCRIPTS / 'elish-hotupdate/client.py'
EXPERIMENT = 'drivers/AdrenoMetal/bridge/metal-render-nohoist.patch'
EXPERIMENTS = {'nohoist': EXPERIMENT, 'indexfast': 'drivers/AdrenoMetal/bridge/metal-render-indexfast.patch'}
ORDER = 'drivers/AdrenoMetal/bridge/render-hot.order'
EXPERIMENTS.update(noubo='drivers/AdrenoMetal/bridge/metal-render-noubo.patch', hotorder=ORDER,
                   passpack='drivers/AdrenoMetal/bridge/metal-render-passpack.patch',
                   sparse='drivers/AdrenoMetal/bridge/metal-render-sparse.patch',
                   tablecell='drivers/AdrenoMetal/bridge/metal-render-tablecell.patch',
                   emplace='drivers/AdrenoMetal/bridge/metal-render-emplace.patch',
                   mrt='drivers/AdrenoMetal/bridge/metal-render-mrt.patch',
                   blankcache='drivers/AdrenoMetal/bridge/metal-render-blankcache.patch')
BASELINES = {'emplace': 'passpack', 'mrt': 'emplace', 'blankcache': 'mrt', 'tablecell': 'sparse'}
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / 'wsl')]
import elish_disk
from macho_sign import SIGNER, SIGNER_SHA256, verify_metal


def check(condition, message):
    if not condition:
        raise ValueError(message)


def check_space():
    local = elish_disk.local_usage()
    donor = int(elish_disk.local_du('-sk', DONOR).split()[0]) * 1024
    check(min(local, donor) > 0, 'missing usage')
    used = local + donor
    free = shutil.disk_usage(ROOT).free
    peak = 2 * elish_disk.GIB
    budget = elish_disk.budget('mac', used, peak, free)
    check(budget['allowed'] and free >= peak + elish_disk.VHDX_PEAK, budget)
    print('combined bytes', used, 'free', free, flush=True)


def run(*args):
    check_space()
    return subprocess.check_output([sys.executable, '-B', *args], cwd=ROOT)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stage(name, expected):
    target = ROOT / name
    check(target.resolve() == target and target.is_relative_to(ROOT), name)
    if not target.exists():
        source = DONOR / name
        check(target.is_relative_to(ROOT / '.local') and source.resolve() == source and
              source.is_file() and digest(source) == expected, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with source.open('rb') as original, target.open('xb') as output:
            shutil.copyfileobj(original, output)
        if target in (SIGNER, ROOT / '.local/wsl-tools/zstd'):
            target.chmod(0o755)
    check(target.is_file() and digest(target) == expected, name)
    return target


def prepare():
    check_space()
    reference = Path('.local/gfx-work/yuanshen/profile73reuse/readback')
    receipt = stage(reference / 'build.json', 'bdcbe3660add00c8df6aa5183efd9a3dc4089b243000982678eb8fcbd677b432')
    baseline = json.loads(receipt.read_bytes())
    for name, expected in baseline['inputs'].items():
        stage(name, expected)
    delta = baseline['delta']
    for name, expected in delta['base_files'].items():
        stage(Path(delta['base']) / 'readback/NativeAdrenoMetal.bundle' / name, expected)
    for name, expected in delta['patches'].items():
        stage(reference / (name + '.zst'), expected)
    stage(SIGNER.relative_to(ROOT), SIGNER_SHA256)
    stage('.local/wsl-tools/zstd', '5e7c73ad12dd7bac38a3aed9d803bf2c8be332e5b660bd394c855b830b30a902')
    sdk = Path('.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk')
    check((ROOT / sdk).resolve() == ROOT / sdk and (DONOR / sdk).resolve(strict=True) == DONOR / sdk, sdk)
    if not (ROOT / sdk).exists():
        check(sum(path.lstat().st_size for path in (DONOR / sdk).rglob('*')) < elish_disk.GIB, 'SDK size')
        shutil.copytree(DONOR / sdk, ROOT / sdk, symlinks=True, copy_function=shutil.copyfile)
    subprocess.run(['diff', '-qr', '--no-dereference', DONOR / sdk, ROOT / sdk], check=True)
    print('PASS: reuse inputs, base, deltas, tools and SDK')


def verify(folder, mode):
    receipt = json.loads((folder / 'build.json').read_bytes())
    bundle = folder / 'NativeAdrenoMetal.bundle'
    check(receipt['mode'] == mode and verify_metal(bundle) == (receipt['main'], receipt['driver']), 'bundle identity')
    for key, base in [('files', bundle), ('inputs', ROOT)]:
        for name, expected in receipt[key].items():
            path = base / name
            check(path.resolve() == path and path.is_relative_to(base), name)
            check(digest(path) == expected, name)
    metadata = json.loads((bundle / 'gpu-build.json').read_bytes())
    identity = json.dumps([receipt['sources'], receipt['inputs']], sort_keys=True).encode()
    check(metadata.pop('metal_source_sha256') == hashlib.sha256(identity).hexdigest(), 'build identity')
    check(metadata['rust_bridge_sha256'] == receipt['rust'], 'Rust library')
    check(receipt['patches'].items() <= receipt['inputs'].items(), 'patch inventory')
    package = json.loads(run(CLIENT, 'verify', folder / 'offline-package'))
    check(package['component'] == 'metal-bundle' and package['version'] == '7.3.0' and package['receipt'] == 'PASS',
          'unsigned or unexpected package')
    check(package['file_hashes'] == {bundle.name + '/' + name: value for name, value in receipt['files'].items()},
          'package is not this build')
    print(mode, receipt['main']['cdhash'], package['archive_sha256'])
    return receipt, metadata


def compare(control, experiment, patch=EXPERIMENT):
    for key in ('rust', 'compiler', 'driver', 'reference'):
        check(control[key] == experiment[key], key)
    for key in ('inputs', 'patches'):
        if patch == ORDER and key == 'patches':
            check(control[key] == experiment[key], key)
            continue
        check(control[key].items() < experiment[key].items() and
              experiment[key].keys() - control[key].keys() == {patch}, key)
    if patch == ORDER:
        names = (ROOT / ORDER).read_text().splitlines()
        first, second = control['layout'], experiment['layout']
        check(first.keys() == second.keys() == set(names) and first != second, 'render layout unchanged')
        check(all(first[name][1] == second[name][1] > 0 for name in names), 'render function size')
        check(all(sum(second[left]) == second[right][0] for left, right in zip(names, names[1:])), 'render order')
    for key, changes in [('sources', set() if patch == ORDER else {'NativeBridgeMetalFrontend.mm'}),
                         ('files', {'NativeAdrenoMetal', 'gpu-build.json', '_CodeSignature/CodeResources'})]:
        check(control[key].keys() == experiment[key].keys() and
              {name for name in control[key] if control[key][name] != experiment[key][name]} == changes, key)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('labels', nargs='*', metavar='LABEL')
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--experiment', choices=(*EXPERIMENTS, 'render'), default='nohoist')
    parser.add_argument('--key', type=Path)
    args = parser.parse_args()
    check(args.build == bool(args.key), '--build requires --key; omit both for verification')
    check(ROOT.is_relative_to('/mnt/c') and Path.cwd() == ROOT and sys.version_info[:2] == (3, 12), 'C: WSL workspace')
    check(os.environ.get('WSL_DISTRO_NAME') == 'Ubuntu' and not os.environ.get('ELISH_WIN_HOST'), 'local WSL only')
    check((ROOT / '.local').resolve() == ROOT / '.local', 'unsafe .local')
    check(Path(os.environ['TMPDIR']).resolve(strict=True).is_relative_to(ROOT / '.local'), 'TMPDIR')
    if args.prepare:
        check(not args.labels and not args.build, '--prepare is a separate operation')
        with (DONOR / 'scripts/elish_disk.py').open('rb') as donor, (SCRIPTS / 'elish_disk.py').open('rb') as local:
            for guard in (donor, local):
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            prepare()
        return
    baseline = BASELINES.get(args.experiment, 'offset')
    modes = ('offset', 'hotorder', 'noubo') if args.experiment == 'render' else (baseline, args.experiment)
    check(len(args.labels) == len(set(args.labels)) == len(modes), f'distinct labels required: {modes}')
    targets = dict(zip(modes, (WORK / name for name in args.labels)))
    for folder in targets.values():
        check(folder.parent == WORK and folder.resolve() == folder and (not args.build or not folder.exists()), folder)
    with (DONOR / 'scripts/elish_disk.py').open('rb') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.build:
            for mode, folder in targets.items():
                run(SCRIPTS / 'wsl/verify-metal.py', mode, folder.name)
                run(CLIENT, 'pack', '--component', 'metal-bundle', '--version', '7.3.0', '--key', args.key,
                    '--artifact', folder / 'NativeAdrenoMetal.bundle', '--output-package', folder / 'offline-package')
        control, first = verify(targets[baseline], baseline)
        for mode in modes[1:]:
            experiment, second = verify(targets[mode], mode)
            check(first == second, 'GPU metadata')
            compare(control, experiment, EXPERIMENTS[mode])
            print(f'PASS: {baseline} / {mode} offline pair')


if __name__ == '__main__':
    main()

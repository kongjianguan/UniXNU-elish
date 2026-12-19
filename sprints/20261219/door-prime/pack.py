import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import tomllib

import tomli_w


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = ROOT / 'scripts'
DONOR = Path('/mnt/d/workspace/git_repo/UniXNU-elish')
for extra in (ROOT / '.local/python-wsl', DONOR / '.local/python-wsl'):
    if extra.is_dir():
        sys.path.append(str(extra))
sys.path[:0] = [str(SCRIPTS / 'upstream'), str(SCRIPTS / 'wsl'), str(SCRIPTS),
                str(ROOT / 'tools/adrenoprobed'), str(ROOT / 'drivers/AdrenoMetal/bridge')]

import door_image as IMG
import performance_payload as perf


LIVE = IMG.LIVE
INVARIANTS = IMG.PACK['INVARIANTS']
IMAGES = IMG.IMAGES
BASE_TAG = 'p2-v11'
BASE_SHA = IMG.PINS[IMG.BASE]['p2-v11-debug-hil.img']
OFFSET_TAG = 'gfx-win73-offset-03'
OFFSET_SHA = '4bb86d2cc4a96f23dc77c664870cc5fabef3f313f75208e4d865b06eeef8f318'
OFFSET_KERNEL_SHA = 'ff0b763720ef74a78d2a89486247c85e113d6fc7bf1efd865f6660c7f172edbe'
OFFSET_ADDON_SHA = 'a37979eabb1c30c616a215e09b199aeeb319b78fde985318865738d7c88f9eae'
OFFSET_TRUST_SHA = '63afd299f2259241161ff6fbc2e924f2f53afcfb0e83bacbb5a6ab33b9fe095a'
PROFILES = {
    'prime': {
        'kernel_tag': 'p0prime1219b',
        'prefix': 'gfx-win73-prime',
        'allow_stale': {'scripts/wsl/verify-elish-source.sh'},
    },
    'tail': {
        'kernel_tag': 'p0tail1219b',
        'prefix': 'gfx-win73-tail',
        'allow_stale': {
            'scripts/wsl/verify-elish-source.sh',
            'scripts/wsl/patches/elish-performance.patch',
            'scripts/wsl/elish_watchdog.py',
        },
    },
}
KERNEL = IMG.KERNEL
ADDON = IMG.ADDON
TRUST = IMG.TRUST
CONFIG = IMG.CONFIG
SUFFIX = '-debug-hil.img'
SERIES = re.compile(r'[0-9]{2,4}')


require = LIVE['require']
digest = LIVE['digest']
read = LIVE['read_json']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hashes(files):
    return {name: sha(data) for name, data in files.items()}


def donor(tag, expected_sha):
    folder = IMAGES / tag
    manifest = read(folder / (tag + '.manifest.json'))
    image = folder / (tag + SUFFIX)
    raw = image.read_bytes()
    require(manifest['tag'] == tag and Path(manifest.get('image', image.name)).name == image.name and
            manifest['image_sha256'] == expected_sha and sha(raw) == expected_sha and
            manifest['image_bytes'] == len(raw), tag + ' image')
    _, files = IMG.image_data(image, raw)
    require(set(files) == set(IMG.ORIGINAL) and hashes(files) == manifest['payload'] and
            sha(files[KERNEL]) == manifest['kernel_sha256'] and
            tomllib.loads(files[CONFIG].decode())['entry'][0]['args'].split() == manifest['args'], tag + ' payload')
    return manifest, files


def add_input(inputs, name, expected=None):
    path = LIVE['checked_path'](ROOT, name)
    actual = digest(path)
    if expected is not None:
        require(actual == expected, 'input digest ' + name)
    if name in inputs:
        require(inputs[name]['sha256'] == actual, 'input changed ' + name)
    inputs[name] = dict(path=name, sha256=actual)
    return actual


def kernel_recipe_inputs(old_recipe, kernel_record, profile):
    inputs = {}
    kernel_tag = profile['kernel_tag']
    for name, entry in old_recipe['input'].items():
        path = LIVE['checked_path'](ROOT, entry.get('path', name))
        actual = digest(path)
        if actual != entry['sha256']:
            require(name in profile['allow_stale'], 'stale recipe input ' + name)
        inputs[name] = dict(path=entry.get('path', name), sha256=actual)
    for name, value in kernel_record.items():
        add_input(inputs, name, value)
    for name in ('scripts/wsl/patches/elish-encode-prime.patch',
                 'scripts/wsl/patches/elish-fairplay.patch'):
        add_input(inputs, name)
    for name in (f'.local/images/{OFFSET_TAG}/{OFFSET_TAG}{SUFFIX}',
                 f'.local/images/{OFFSET_TAG}/{OFFSET_TAG}.manifest.json',
                 f'.local/images/{OFFSET_TAG}/release-recipe.toml',
                 f'.local/images/{OFFSET_TAG}/report.json',
                 f'.local/images/{OFFSET_TAG}/build-receipt.json',
                 f'.local/images/{OFFSET_TAG}/invariants-receipt.json',
                 f'.local/images/{kernel_tag}/{kernel_tag}{SUFFIX}',
                 str(Path(__file__).resolve().relative_to(ROOT)),
                 'drivers/AdrenoMetal/bridge/performance_payload.py',
                 'scripts/elish_disk.py', 'scripts/elish_status_gate.py',
                 'scripts/elish-cache-pack.py', 'scripts/elish-live-test.py',
                 'scripts/verify-release-invariants.py',
                 'scripts/wsl/door_image.py', 'scripts/wsl/door_inputs.py'):
        add_input(inputs, name)
    return inputs


def patch_key(inputs, row):
    name = row['id'] + '.patch'
    keys = sorted(key for key, entry in inputs.items()
                  if entry['sha256'] == row['sha256'] and Path(entry.get('path', key)).name == name)
    if not keys:
        keys = sorted(key for key, entry in inputs.items() if entry['sha256'] == row['sha256'])
    require(keys, 'missing local XNU patch ' + row['id'])
    return keys[0]


def build_recipe(old_recipe, inputs, kernel_record, kernel_proof, profile):
    kernel_tag = profile['kernel_tag']
    front = sorted(key for key in kernel_record if key.endswith('.patch'))
    proof = sorted({patch_key(inputs, row) for row in kernel_proof['patches']})
    kernel_patches = sorted(set(front) | set(proof))
    special = {
        str(Path(__file__).resolve().relative_to(ROOT)),
        f'.local/images/{BASE_TAG}/{BASE_TAG}{SUFFIX}',
        f'.local/images/{BASE_TAG}/{BASE_TAG}.manifest.json',
        f'.local/images/{kernel_tag}/{kernel_tag}{SUFFIX}',
        f'.local/images/{OFFSET_TAG}/{OFFSET_TAG}{SUFFIX}',
        f'.local/images/{OFFSET_TAG}/{OFFSET_TAG}.manifest.json',
        'scripts/elish-cache-pack.py', 'scripts/elish-live-test.py',
        'scripts/verify-release-invariants.py', 'scripts/wsl/door_image.py', 'scripts/wsl/door_inputs.py',
    }
    kernel_scripts = sorted(({key for key in kernel_record if not key.endswith('.patch')} | special))
    old_components = old_recipe['component']
    components = {
        KERNEL: dict(path=KERNEL, scripts=kernel_scripts, patches=kernel_patches),
        CONFIG: dict(path=CONFIG, scripts=kernel_scripts, patches=front),
        ADDON: deepcopy(old_components[ADDON]),
        TRUST: deepcopy(old_components[TRUST]),
    }
    component_scripts = set()
    component_patches = set()
    for component in components.values():
        component_scripts.update(component['scripts'])
        component_patches.update(component['patches'])
    require(not component_scripts & component_patches, 'script and patch overlap')
    require(component_scripts <= set(inputs) and component_patches <= set(inputs), 'component references')
    patch_inputs = {key for key, entry in inputs.items()
                    if INVARIANTS['_is_patch_input'](key, entry, component_scripts)}
    require(patch_inputs <= component_patches, 'unreferenced patch inputs: ' +
            ', '.join(sorted(patch_inputs - component_patches)[:5]))
    recipe = {key: deepcopy(old_recipe[key]) for key in ('schema_version', 'safety', 'payload', 'boot_args')}
    recipe['component'] = components
    recipe['input'] = inputs
    recipe['patches'] = dict(closed_inventory=sorted(component_patches))
    return recipe


def markers(kernel, config, args):
    watchdog = perf.watchdog
    result = {marker: marker.encode() in kernel or marker.encode() in config
              for marker in (*watchdog.MARKERS, '[elish-game-frame] pid=', '[c3-fence]',
                             '[elish-ram] watchdog=', '[appsync-runtime]', '[appsync-trust]',
                             '[elish-encode-prime]', '[elish-fairplay] registered',
                             'com_apple_driver_FairPlayIOKit', 'AvpFairPlayDriver',
                             '[elish-gpu-app] verified Yuanshen 1277', '[elish-gpu-app] rejected identity')}
    for flag in watchdog.variant().values():
        result[flag] = flag.encode() in config
    result['elish-debug=1'] = b'elish-debug=1' in config
    result['elish-game-frames=1'] = b'elish-game-frames=1' in config
    return result


def components_receipt(recipe, after):
    records = {}
    for name, component in recipe['component'].items():
        records[name] = {field: [dict(id=item, sha256=recipe['input'][item]['sha256'])
                                 for item in component.get(field, [])]
                         for field in ('scripts', 'patches')}
        records[name]['sha256'] = after[name]
    return records


def write_image(folder, tag, raw, files, recipe, base_hashes, kernel_bytes, kernel_identity,
                delta, boot, commit, base_path, profile):
    kernel_tag = profile['kernel_tag']
    folder.mkdir(parents=True, exist_ok=False)
    image = folder / (tag + SUFFIX)
    with image.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    image_sha = digest(image)
    require(image_sha == sha(raw) and image.stat().st_size == len(raw), 'image readback')
    _, actual = IMG.image_data(image, raw)
    require(actual == files, 'FAT readback')
    after = hashes(actual)
    config = actual[CONFIG]
    markers_seen = markers(actual[KERNEL], config, boot['entry'][0]['args'].split())
    require(all(markers_seen.values()), 'missing binary markers: ' +
            ', '.join(key for key, value in markers_seen.items() if not value))
    changes = sorted(key for key in after if after[key] != base_hashes[key])
    recipe_file = folder / 'release-recipe.toml'
    recipe_file.write_bytes(tomli_w.dumps(recipe).encode())
    recipe_sha = digest(recipe_file)
    receipt_file = folder / 'build-receipt.json'
    receipt = dict(commit=commit, components=components_receipt(recipe, after),
                   image_sha256=image_sha, recipe_sha256=recipe_sha,
                   kernel_sha256=sha(kernel_bytes), baseline_sha256=BASE_SHA)
    receipt_file.write_text(json.dumps(receipt, indent=2) + '\n')
    manifest = dict(commit=commit, tag=tag, image=image.name, image_bytes=len(raw),
                    image_sha256=image_sha, baseline=BASE_TAG + SUFFIX, baseline_sha256=BASE_SHA,
                    before=base_hashes, payload=after, boot_configuration=boot,
                    args=boot['entry'][0]['args'].split(), args_delta=list(delta),
                    watchdog_image_suffix=True, kernel_tag=kernel_tag,
                    kernel_sha256=sha(kernel_bytes), kernel_bytes=len(kernel_bytes),
                    graphics_mode='offset', graphics_donor=OFFSET_TAG,
                    service=read(IMAGES / OFFSET_TAG / (OFFSET_TAG + '.manifest.json'))['service'],
                    cdhash=read(IMAGES / OFFSET_TAG / (OFFSET_TAG + '.manifest.json'))['cdhash'],
                    metal=read(IMAGES / OFFSET_TAG / (OFFSET_TAG + '.manifest.json'))['metal'],
                    turnip=read(IMAGES / OFFSET_TAG / (OFFSET_TAG + '.manifest.json'))['turnip'],
                    inputs={name: entry['sha256'] for name, entry in recipe['input'].items()})
    if delta:
        perf.verify_kernel_args(manifest, kernel_identity)
    else:
        require(manifest['args_delta'] == [] and
                not any(arg.partition('=')[0] == 'elish-encode-prime' for arg in manifest['args']),
                'control args')
    manifest_file = folder / (tag + '.manifest.json')
    manifest_file.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    checks = [dict(rule='input ' + name, verdict='PASS', sha256=value)
              for name, value in manifest['inputs'].items()]
    checks.extend(dict(rule='FAT readback ' + name, verdict='PASS', sha256=value)
                  for name, value in after.items())
    report = dict(
        target=dict(image=image.name, image_sha256=image_sha,
                    boot_configuration=boot, artifacts=after,
                    binary_markers=markers_seen, image_bytes=len(raw)),
        baseline=dict(image=BASE_TAG + SUFFIX, image_sha256=BASE_SHA, artifacts=base_hashes),
        changes=changes, checks=checks, recipe_sha256=recipe_sha,
        touch_surface='kernel_and_userspace', verdict='PASS', blocks=0, summary='PASS (0 blocks)')
    report_file = folder / 'report.json'
    report_file.write_text(json.dumps(report, indent=2) + '\n')
    result = INVARIANTS['verify_release_invariants'](
        recipe_file, candidate_path=image, baseline_path=base_path,
        provenance_path=receipt_file, stage1_report_path=report_file, patch_roots=[ROOT])
    require(not result['blocks'], 'release invariants: ' +
            '; '.join(str(row[:160]) for row in result['block_details'][:3]))
    (folder / 'invariants-receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    info = LIVE['inspect_image'](ROOT, str(image.relative_to(ROOT)), False)
    require(info['sha256'] == image_sha and info['watchdog_seconds'] == perf.watchdog.SECONDS and
            info['manifest_sha256'] == digest(manifest_file) and
            info['report_sha256'] == digest(report_file), 'Stage 1 live inspection')
    return manifest, report, result


def verify_stored(profile, series):
    tags = (f'{profile["prefix"]}-ctl-{series}', f'{profile["prefix"]}-exp-{series}')
    p2_manifest, p2_files = donor(BASE_TAG, BASE_SHA)
    off_manifest, off_files = donor(OFFSET_TAG, OFFSET_SHA)
    require(sha(off_files[KERNEL]) == OFFSET_KERNEL_SHA and
            sha(off_files[ADDON]) == OFFSET_ADDON_SHA and
            sha(off_files[TRUST]) == OFFSET_TRUST_SHA, 'offset graphics and kernel')
    base_path = IMAGES / BASE_TAG / (BASE_TAG + SUFFIX)
    results = []
    for tag in tags:
        folder = IMAGES / tag
        manifest = read(folder / (tag + '.manifest.json'))
        image = folder / (tag + SUFFIX)
        info = LIVE['inspect_image'](ROOT, str(image.relative_to(ROOT)), False)
        require(info['watchdog_seconds'] == perf.watchdog.SECONDS and
                manifest['image_sha256'] == info['sha256'] and
                manifest['kernel_tag'] == profile['kernel_tag'] and
                manifest['baseline'] == BASE_TAG + SUFFIX and
                manifest['baseline_sha256'] == BASE_SHA, tag + ' manifest')
        for name, value in manifest['inputs'].items():
            require(digest(LIVE['checked_path'](ROOT, name)) == value, 'input ' + name)
        for name, value in manifest['payload'].items():
            require(manifest['before'][name] == p2_manifest['payload'][name], tag + ' baseline ' + name)
        result = INVARIANTS['verify_release_invariants'](
            folder / 'release-recipe.toml', candidate_path=image, baseline_path=base_path,
            provenance_path=folder / 'build-receipt.json', stage1_report_path=folder / 'report.json',
            patch_roots=[ROOT])
        require(not result['blocks'], tag + ' recipe invariants')
        results.append((manifest, info))
    control, experiment = results
    ctl_manifest, exp_manifest = control[0], experiment[0]
    require(ctl_manifest['before'] == exp_manifest['before'] == p2_manifest['payload'] and
            set(ctl_manifest['payload']) == set(exp_manifest['payload']) and
            {name for name in ctl_manifest['payload']
             if ctl_manifest['payload'][name] != exp_manifest['payload'][name]} == {CONFIG} and
            ctl_manifest['kernel_sha256'] == exp_manifest['kernel_sha256'] and
            ctl_manifest['args_delta'] == [] and
            exp_manifest['args_delta'] == ['elish-encode-prime=1'] and
            exp_manifest['args'] == [*ctl_manifest['args'], 'elish-encode-prime=1'], 'pair delta')
    require(ctl_manifest['payload'][ADDON] == exp_manifest['payload'][ADDON] == OFFSET_ADDON_SHA and
            ctl_manifest['payload'][TRUST] == exp_manifest['payload'][TRUST] == OFFSET_TRUST_SHA and
            ctl_manifest['payload'][KERNEL] == exp_manifest['payload'][KERNEL], 'pair payload')
    print('PASS pair', tags[0], ctl_manifest['image_sha256'], tags[1], exp_manifest['image_sha256'], flush=True)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--verify', action='store_true')
    parser.add_argument('--profile', choices=sorted(PROFILES), default='prime')
    parser.add_argument('--series', required=True)
    args = parser.parse_args()
    require(SERIES.fullmatch(args.series), 'series')
    require(ROOT.is_relative_to('/mnt/c') and Path.cwd() == ROOT and sys.version_info[:2] == (3, 12) and
            os.getenv('WSL_DISTRO_NAME') == 'Ubuntu' and not os.getenv('ELISH_WIN_HOST'),
            'C: WSL workspace')
    require(Path(os.environ['TMPDIR']).resolve(strict=True) == ROOT / '.local/win-draw-work', 'TMPDIR')
    profile = PROFILES[args.profile]
    with IMG.reserve():
        if args.verify:
            verify_stored(profile, args.series)
            return
        tags = (f'{profile["prefix"]}-ctl-{args.series}', f'{profile["prefix"]}-exp-{args.series}')
        if args.write:
            for tag in tags:
                require(not (IMAGES / tag).exists(), 'tag exists ' + tag)
        commit = LIVE['commit'](ROOT)
        p2_manifest, p2_files = donor(BASE_TAG, BASE_SHA)
        off_manifest, off_files = donor(OFFSET_TAG, OFFSET_SHA)
        require(sha(off_files[KERNEL]) == OFFSET_KERNEL_SHA and
                sha(off_files[ADDON]) == OFFSET_ADDON_SHA and
                sha(off_files[TRUST]) == OFFSET_TRUST_SHA, 'offset graphics and kernel')
        info = LIVE['inspect_image'](ROOT, str((IMAGES / OFFSET_TAG / (OFFSET_TAG + SUFFIX)).relative_to(ROOT)), False)
        require(info['sha256'] == OFFSET_SHA and info['watchdog_seconds'] == perf.watchdog.SECONDS, 'offset Stage 1')
        base_path = IMAGES / BASE_TAG / (BASE_TAG + SUFFIX)
        old_recipe = tomllib.loads((IMAGES / OFFSET_TAG / 'release-recipe.toml').read_text())
        with tempfile.TemporaryDirectory(dir=ROOT / '.local/win-draw-work', prefix='prime-pack-') as folder:
            work = Path(folder)
            kernel_tag = profile['kernel_tag']
            binary, kernel_record, extra = perf.kernel_inputs(kernel_tag, work)
            kernel_identity = read(IMAGES / kernel_tag / (kernel_tag + '.manifest.json'))
            kernel_proof = read(IMAGES / kernel_tag / (kernel_tag + '.xnu.json'))
            require(perf.kernel_args_delta(kernel_identity) == extra == ['elish-encode-prime=1'], 'kernel delta')
            kernel_bytes = binary.read_bytes()
            kernel_sha = sha(kernel_bytes)
            require(kernel_sha == kernel_identity['kernel_sha256'] == kernel_proof['kernel_sha256'], 'kernel sha')
            off_config = off_files[CONFIG]
            off_boot = tomllib.loads(off_config.decode())
            off_entry, = [row for row in off_boot['entry'] if row['id'] == 'xnu']
            off_args = off_entry['args'].split()
            require(off_args == off_manifest['args'], 'offset args')
            perf.watchdog.check_args(off_args)
            require(not set(extra) & set(off_args), 'kernel delta already enabled')
            exp_args = perf.merge_kernel_args(off_args, extra)
            text = off_config.decode('ascii')
            require(text.count(off_entry['args']) == 1, 'config args unique')
            exp_boot = deepcopy(off_boot)
            exp_entry = next(row for row in exp_boot['entry'] if row['id'] == 'xnu')
            exp_entry['args'] = ' '.join(exp_args)
            exp_config = text.replace(off_entry['args'], exp_entry['args']).encode('ascii')
            require(tomllib.loads(exp_config.decode()) == exp_boot, 'experiment config')
            perf.watchdog.check_args(exp_args)
            perf.verify_kernel_args(dict(args=exp_args, args_delta=extra), kernel_identity)
            require(all(arg in exp_args for arg in extra) and
                    all(exp_args.count(arg) == 1 for arg in extra), 'experiment args')
            inputs = kernel_recipe_inputs(old_recipe, kernel_record, profile)
            require(all(entry['sha256'] == digest(ROOT / entry['path']) for entry in inputs.values()),
                    'recipe inputs')
            recipe = build_recipe(old_recipe, inputs, kernel_record, kernel_proof, profile)
            base_hashes = hashes(p2_files)
            control_files = dict(off_files)
            control_files[KERNEL] = kernel_bytes
            experiment_files = dict(control_files)
            experiment_files[CONFIG] = exp_config
            require(sorted(key for key in control_files if hashes(control_files)[key] != base_hashes[key]) ==
                    sorted([KERNEL, CONFIG, ADDON, TRUST]), 'control changes')
            require(sorted(key for key in experiment_files
                           if hashes(experiment_files)[key] != hashes(control_files)[key]) == [CONFIG],
                    'experiment delta')
            control_raw = bytes(IMG.seal(base_path, control_files))
            experiment_raw = bytes(IMG.seal(base_path, experiment_files))
            require(len(control_raw) == len(experiment_raw) == len((IMAGES / BASE_TAG / (BASE_TAG + SUFFIX)).read_bytes()) and
                    control_raw != experiment_raw, 'sealed pair')
            outputs = []
            for tag, raw, files, delta, boot in (
                    (tags[0], control_raw, control_files, [], off_boot),
                    (tags[1], experiment_raw, experiment_files, extra, exp_boot)):
                if args.dry_run:
                    stage = work / 'images' / tag
                else:
                    stage = IMAGES / tag
                outputs.append(write_image(stage, tag, raw, files, recipe, base_hashes, kernel_bytes,
                                           kernel_identity, delta, boot, commit, base_path, profile))
            control, experiment = outputs
            require(control[0]['args_delta'] == [] and experiment[0]['args_delta'] == extra and
                    experiment[0]['args'] == [*control[0]['args'], 'elish-encode-prime=1'] and
                    control[0]['payload'][KERNEL] == experiment[0]['payload'][KERNEL] and
                    control[0]['payload'][ADDON] == experiment[0]['payload'][ADDON] == OFFSET_ADDON_SHA and
                    control[0]['payload'][TRUST] == experiment[0]['payload'][TRUST] == OFFSET_TRUST_SHA and
                    {key for key in control[0]['payload']
                     if control[0]['payload'][key] != experiment[0]['payload'][key]} == {CONFIG}, 'pair output')
            for tag, (manifest, _, result) in zip(tags, outputs):
                print(tag, manifest['image_sha256'], manifest['image_bytes'],
                      len(recipe['input']), 'inputs', result['summary'], flush=True)


if __name__ == '__main__':
    main()

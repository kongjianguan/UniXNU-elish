import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import sys
import tomllib

import tomli_w


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = ROOT / 'scripts'
DONOR = Path('/mnt/d/workspace/git_repo/UniXNU-elish')
for extra in (ROOT / '.local/python-wsl', DONOR / '.local/python-wsl'):
    if extra.is_dir():
        sys.path.append(str(extra))
sys.path[:0] = [str(SCRIPTS / 'wsl'), str(SCRIPTS / 'upstream'), str(SCRIPTS),
                str(ROOT / 'tools/adrenoprobed'), str(ROOT / 'drivers/AdrenoMetal/bridge')]

import door_image as IMG
import door_gpuv4


BASE_TAG = 'p2-v11'
BASE_SHA = 'ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42'
TAIL_TAG = 'gfx-win73-tail-exp-02'
TAIL_SHA = '86bbc0467e947d4d0804165989a221029eb2d303f8c3f565d2c8bc8aa7ad6eab'
TAIL_CONFIG_SHA = 'bccc7bd4071ec1edeb2c619153fd9122ed6b6b190c6305a1a74f9da73383eb36'
P0TAIL_TAG = 'p0tail1219b'
P0TAIL_IMAGE_SHA = '1ca00366265e8cb1855b8953f2f813c7fab3985e074e7ad0208f585b770f2d50'
P0TAIL_KERNEL_SHA = '5e289123ed8e476b30653b7f6f335283cf509ea15024f624de9d6082a49abc01'
SUFFIX = '-debug-hil.img'
SERIES = re.compile(r'[0-9]{2,4}')
TAG_PREFIX = 'gfx-win73-gpuv4'
WORK = ROOT / '.local/gfx-work/yuanshen'
INVARIANTS = IMG.PACK['INVARIANTS']
check = IMG.check
read = IMG.read
sha = IMG.sha
_DIGESTS = {}


def digest(path):
    path = Path(path)
    key = str(path)
    if key not in _DIGESTS:
        _DIGESTS[key] = IMG.digest(path)
    return _DIGESTS[key]


PACK_TOOLS = (
    'drivers/AdrenoMetal/bridge/door_profile.py',
    'scripts/wsl/door_gpuv4.py',
    'scripts/wsl/verify-metal.py',
    'scripts/wsl/door_image.py',
    'scripts/wsl/door_inputs.py',
    'scripts/wsl/macho_sign.py',
    'scripts/wsl/pack-appsync.py',
    'scripts/elish-cache-pack.py',
    'scripts/elish-live-test.py',
    'scripts/verify-release-invariants.py',
    'scripts/upstream/verify-profile.py',
    'sprints/20261218/upstream-sync/replay.py',
    'sprints/20261218/door-draw/local-pair.py',
    'sprints/20261221/door-gpuv4/pack.py',
    'sprints/20261221/door-gpuv4/pair.py',
    'sprints/20261221/door-gpuv4/native.py',
    'sprints/20261221/door-gpuv4/reserve.py',
)
REFRESH_INPUTS = {
    'drivers/AdrenoMetal/bridge/door_profile.py',
    'scripts/wsl/verify-metal.py',
    'scripts/wsl/door_image.py',
    'scripts/wsl/door_inputs.py',
}
ALLOW_STALE = {
    'scripts/wsl/verify-elish-source.sh',
    'scripts/wsl/patches/elish-performance.patch',
    'scripts/wsl/elish_watchdog.py',
}
BASE_FILES = tuple(f'.local/images/{BASE_TAG}/{name}' for name in (
    f'{BASE_TAG}{SUFFIX}', f'{BASE_TAG}.manifest.json'))
P0TAIL_FILES = tuple(f'.local/images/{P0TAIL_TAG}/{name}' for name in (
    'inputs.sha256', 'kernel.macho', f'{P0TAIL_TAG}{SUFFIX}', f'{P0TAIL_TAG}.build.log',
    f'{P0TAIL_TAG}.manifest.json', f'{P0TAIL_TAG}.xnu.json'))
TAIL_FILES = tuple(f'.local/images/{TAIL_TAG}/{name}' for name in (
    f'{TAIL_TAG}{SUFFIX}', f'{TAIL_TAG}.manifest.json', 'release-recipe.toml',
    'report.json', 'build-receipt.json', 'invariants-receipt.json'))


def image_files(tag, expected_sha):
    folder = IMG.IMAGES / tag
    manifest = read(folder / (tag + '.manifest.json'))
    image = folder / (tag + SUFFIX)
    raw = image.read_bytes()
    check(manifest['tag'] == tag and Path(manifest['image']).name == image.name and
          manifest['image_sha256'] == expected_sha == sha(raw) and
          manifest['image_bytes'] == len(raw), tag + ' image')
    header, files = IMG.image_data(image, raw)
    check(manifest['payload'] == IMG.hashes(files), tag + ' payload')
    check(sha(files[IMG.KERNEL]) == manifest['kernel_sha256'] and
          tomllib.loads(files[IMG.CONFIG].decode())['entry'][0]['args'].split() == manifest['args'],
          tag + ' kernel and args')
    return manifest, header, files, raw


def load_control():
    base_doc, _, base_files, base_raw = image_files(BASE_TAG, BASE_SHA)
    base_path = IMG.IMAGES / BASE_TAG / base_doc['image']
    p0_doc = read(IMG.IMAGES / P0TAIL_TAG / (P0TAIL_TAG + '.manifest.json'))
    p0_kernel_path = IMG.IMAGES / P0TAIL_TAG / 'kernel.macho'
    p0_image_path = IMG.IMAGES / P0TAIL_TAG / (P0TAIL_TAG + SUFFIX)
    p0_kernel = p0_kernel_path.read_bytes()
    p0_raw = p0_image_path.read_bytes()
    check(p0_doc['tag'] == P0TAIL_TAG and p0_doc['kernel_sha256'] == P0TAIL_KERNEL_SHA == sha(p0_kernel) and
          p0_doc['image_sha256'] == P0TAIL_IMAGE_SHA == sha(p0_raw) and
          p0_doc['image_bytes'] == len(p0_raw) and p0_doc['watchdog_image_suffix'], 'p0tail image')
    _, p0_files = IMG.image_data(p0_image_path, p0_raw)
    check(p0_files[IMG.KERNEL] == p0_kernel, 'p0tail kernel readback')
    tail_doc, _, tail_files, tail_raw = image_files(TAIL_TAG, TAIL_SHA)
    check(tail_doc['kernel_sha256'] == P0TAIL_KERNEL_SHA == sha(tail_files[IMG.KERNEL]) and
          sha(tail_files[IMG.CONFIG]) == TAIL_CONFIG_SHA and
          tail_doc['baseline_sha256'] == BASE_SHA, 'tail control identity')
    changed = {name for name in base_files if base_files[name] != tail_files[name]}
    check(changed == {IMG.KERNEL, IMG.CONFIG, IMG.ADDON, IMG.TRUST}, 'tail baseline delta')
    p0_boot = tomllib.loads(p0_files[IMG.CONFIG].decode())
    tail_boot = tomllib.loads(tail_files[IMG.CONFIG].decode())
    p0_args = next(row for row in p0_boot['entry'] if row['id'] == 'xnu')['args'].split()
    tail_args = next(row for row in tail_boot['entry'] if row['id'] == 'xnu')['args'].split()
    check(p0_args.count('elish-encode-prime=1') == 1 and
          p0_args.count('memory-outside-floor=0xb1400000') == 1 and
          p0_args.count('elish-r45-watchdog=1') == 1, 'p0tail source flags')
    expected_args = []
    for flag in p0_args:
        if flag == 'elish-encode-prime=1':
            continue
        if flag == 'memory-outside-floor=0xb1400000':
            flag = 'memory-outside-floor=0x85e00000'
        if flag == 'elish-r45-watchdog=1':
            expected_args.append('appsync=1')
        expected_args.append(flag)
    expected_args.extend(('elish-game-frames=1', 'elish-encode-prime=1'))
    expected = deepcopy(p0_boot)
    next(row for row in expected['entry'] if row['id'] == 'xnu')['args'] = ' '.join(expected_args)
    check(expected == tail_boot and tail_doc['args'] == tail_args, 'tail config derivation')
    IMG.watchdog.check_args(tail_args)
    tail_recipe_path = IMG.IMAGES / TAIL_TAG / 'release-recipe.toml'
    tail_recipe = tomllib.loads(tail_recipe_path.read_text())
    tail_recipe_sha = digest(tail_recipe_path)
    tail_report = read(IMG.IMAGES / TAIL_TAG / 'report.json')
    tail_proof = read(IMG.IMAGES / TAIL_TAG / 'invariants-receipt.json')
    check(tail_report.get('verdict') == 'PASS' and tail_report.get('blocks') == 0 and
          tail_report.get('summary') == 'PASS (0 blocks)' and
          tail_report.get('recipe_sha256') == tail_recipe_sha and
          tail_report['target']['image_sha256'] == TAIL_SHA and
          tail_report['baseline']['image_sha256'] == BASE_SHA, 'tail Stage 1 evidence')
    check(tail_proof.get('blocks') == 0 and tail_proof.get('candidate_sha256') == TAIL_SHA and
          tail_proof.get('recipe_sha256') == tail_recipe_sha and
          tail_proof.get('verified_patch_count') == tail_proof.get('closed_inventory_count'),
          'tail invariants evidence')
    check(tail_recipe.get('schema_version') == 1 and
          set(tail_recipe.get('component', {})) == {IMG.KERNEL, IMG.CONFIG, IMG.ADDON, IMG.TRUST},
          'tail recipe structure')
    return {
        'base_doc': base_doc, 'base_files': base_files, 'base_raw': base_raw, 'base_path': base_path,
        'p0_files': p0_files, 'p0_kernel': p0_kernel, 'p0_kernel_sha': sha(p0_kernel),
        'tail_files': tail_files, 'tail_doc': tail_doc, 'tail_raw': tail_raw,
        'tail_boot': tail_boot, 'tail_args': tail_args, 'tail_recipe': tail_recipe,
    }


def load_service():
    service_doc, _, service_files = IMG.donor(IMG.IMAGES / IMG.SERVICE, IMG.SERVICE)
    inventory = IMG.Inventory(False)
    entries, trust = IMG.service(service_files, service_doc, inventory)
    check(not inventory.pending, 'service inventory')
    check(len(IMG.TOOLS['parse_addon'](service_files[IMG.ADDON])) == 135 and
          len(IMG.TOOLS['parse_trust'](trust)) == 9, 'service inventory')
    refs = {}
    commit = service_doc['commit']
    for name, expected in service_doc['inputs'].items():
        current = ROOT / name
        historical = ROOT / '.local/images/door-inputs' / commit / name
        if current.is_file() and digest(current) == expected:
            key, value = name, expected
        elif historical.is_file() and digest(historical) == expected:
            key, value = str(historical.relative_to(ROOT)), expected
        elif name in ALLOW_STALE and current.is_file():
            key, value = name, digest(current)
        else:
            raise ValueError('unresolved service input ' + name)
        IMG.LIVE['checked_path'](ROOT, key)
        check(digest(ROOT / key) == value and refs.setdefault(key, value) == value,
              'service input ' + name)
    for name, expected in IMG.PINS[IMG.SERVICE].items():
        path = IMG.IMAGES / IMG.SERVICE / name
        check(digest(path) == expected, 'service pin ' + name)
        refs[str(path.relative_to(ROOT))] = expected
    return service_doc, service_files, entries, trust, refs


def load_graphics(label, mode, build_sha):
    folder = WORK / label
    bundle = folder / 'NativeAdrenoMetal.bundle'
    package = folder / 'offline-package'
    build_path = folder / 'build.json'
    check(digest(build_path) == build_sha, label + ' build receipt')
    record = read(build_path)
    check(record.get('mode') == mode and set(record.get('files', {})) == {
        'Info.plist', 'NativeAdrenoMetal', '_CodeSignature/CodeResources',
        'gpu-build.json', 'libvulkan_freedreno.dylib'}, label + ' record identity')
    for name, expected in record['inputs'].items():
        path = IMG.LIVE['checked_path'](ROOT, name)
        check(digest(path) == expected, label + ' input ' + name)
    for name, expected in record['files'].items():
        path = bundle / name
        check(path.is_file() and not path.is_symlink() and digest(path) == expected,
              label + ' bundle ' + name)
    check(IMG.PAIR['verify_metal'](bundle) == (record['main'], record['driver']),
          label + ' signatures')
    for name in ('manifest.json', 'manifest.sig', 'payload.tar.gz', 'receipt.json'):
        path = package / name
        check(path.is_file() and not path.is_symlink(), label + ' package ' + name)
    policy = read(ROOT / 'tools/adrenoprobed/hotupdate-policy.json')
    archive = IMG.REPLAY['package'](package, record, policy)
    order, turnip, driver = IMG.REPLAY['PROFILE']['configuration']('offset')
    if mode == 'gpuv4':
        order['metal'].append(ROOT / door_gpuv4.METAL_PATCH)
        for rp in door_gpuv4.RUST_PATCHES:
            order['translator'].append(ROOT / rp)
    rust, = [name for name in record['inputs'] if name.endswith('/sources.json')]
    IMG.REPLAY['PROFILE']['verify_order'](order, record, read(ROOT / rust))
    check(driver.items() <= record['inputs'].items() and
          all((rp not in record['inputs']) == (mode == 'offset') for rp in door_gpuv4.RUST_PATCHES) and
          (door_gpuv4.METAL_PATCH not in record['inputs']) == (mode == 'offset'), label + ' order')
    return {'label': label, 'mode': mode, 'folder': folder, 'record': record, 'bundle': bundle,
            'package': package, 'order': order, 'archive_sha256': archive}


def is_patch(name):
    return name.endswith('.patch') or name.startswith('patches/') or '/patches/' in name


def add_recipe_input(recipe, name, expected=None):
    path = IMG.LIVE['checked_path'](ROOT, name)
    actual = digest(path)
    if expected is not None:
        check(actual == expected, 'input digest ' + name)
    entry = recipe['input'].get(name)
    if entry is None:
        recipe['input'][name] = {'path': name, 'sha256': actual}
    elif name in REFRESH_INPUTS:
        recipe['input'][name] = {'path': name, 'sha256': actual}
    else:
        check(entry.get('path') == name and entry.get('sha256') == actual, 'stale input ' + name)
    return actual


def build_recipe(control, service_doc, service_refs_map, info, order):
    source = deepcopy(control['tail_recipe'])
    components = {}
    for name in (IMG.KERNEL, IMG.CONFIG):
        comp = deepcopy(source['component'][name])
        extra = [*PACK_TOOLS, *TAIL_FILES, *P0TAIL_FILES, *BASE_FILES,
                 'drivers/AdrenoMetal/bridge/door_profile.py', 'scripts/wsl/verify-metal.py',
                 'scripts/wsl/door_gpuv4.py']
        comp['scripts'] = sorted(set(comp['scripts']) | {item for item in extra if not is_patch(item)})
        comp['patches'] = sorted(set(comp['patches']) | {item for item in extra if is_patch(item)})
        components[name] = comp

    label = info['label']
    record = info['record']
    service_refs = set(service_refs_map)
    base_refs = set(BASE_FILES)
    gfx_refs = set(record['inputs'])
    gfx_refs.update(f'.local/gfx-work/yuanshen/{label}/NativeAdrenoMetal.bundle/{name}'
                    for name in record['files'])
    gfx_refs.update(f'.local/gfx-work/yuanshen/{label}/offline-package/{name}'
                    for name in ('manifest.json', 'manifest.sig', 'payload.tar.gz', 'receipt.json'))
    gfx_refs.add(f'.local/gfx-work/yuanshen/{label}/build.json')
    ordered = [str(path.relative_to(ROOT)) for group in order.values() for path in group]
    refs = service_refs | base_refs | gfx_refs | set(PACK_TOOLS) | set(ordered)
    scripts = sorted(item for item in refs if not is_patch(item))
    patches = sorted(item for item in refs if is_patch(item))
    for name in (IMG.ADDON, IMG.TRUST):
        components[name] = {'path': name, 'scripts': scripts, 'patches': patches}

    for name in (*BASE_FILES, *TAIL_FILES, *P0TAIL_FILES, *PACK_TOOLS, *service_refs, *gfx_refs, *ordered):
        add_recipe_input(source, name, service_refs_map.get(name))
    for name in (IMG.KERNEL, IMG.CONFIG):
        for item in (*components[name]['scripts'], *components[name]['patches']):
            add_recipe_input(source, item)
    for name in (IMG.ADDON, IMG.TRUST):
        for item in (*components[name]['scripts'], *components[name]['patches']):
            add_recipe_input(source, item)

    used = set()
    for comp in components.values():
        used.update(comp['scripts'])
        used.update(comp['patches'])
        check(not (set(comp['scripts']) & set(comp['patches'])), 'script/patch overlap')
    source['input'] = {key: value for key, value in source['input'].items() if key in used}
    check(set(source['input']) == used, 'recipe input closure')
    source['component'] = components
    source['patches'] = {'closed_inventory': sorted({
        item for comp in components.values() for item in comp['patches']})}
    check(isinstance(source.get('payload'), dict) and source.get('safety') and source.get('boot_args'),
          'recipe template sections')
    encoded = tomli_w.dumps(source).encode()
    recipe_sha = sha(encoded)
    summary = INVARIANTS['verify_recipe_data'](
        source, recipe_sha256=recipe_sha, patch_roots=[ROOT], allow_partial_patches=False)
    blocked = [item for item in summary['checks'] if item['verdict'] != 'PASS']
    check(not blocked, 'recipe checks: ' + '; '.join(
        f"{item['rule']}: {item['detail']}" for item in blocked[:4]))
    return source, encoded, recipe_sha, summary


def assemble(control, service_entries, service_trust, info, label, mode):
    record = info['record']
    bundle = {name: (info['bundle'] / name).read_bytes() for name in record['files']}
    check(IMG.hashes(bundle) == record['files'], label + ' bundle readback')
    added = IMG.replace(service_entries, service_trust, bundle)
    files = dict(control['base_files'])
    files[IMG.KERNEL] = control['p0_kernel']
    files[IMG.CONFIG] = control['tail_files'][IMG.CONFIG]
    files[IMG.ADDON] = added[IMG.ADDON]
    files[IMG.TRUST] = added[IMG.TRUST]
    check(files[IMG.KERNEL] == control['p0_kernel'] and
          sha(files[IMG.KERNEL]) == P0TAIL_KERNEL_SHA and
          sha(files[IMG.CONFIG]) == TAIL_CONFIG_SHA, label + ' kernel/config')
    modules = IMG.TOOLS['parse_trust'](files[IMG.TRUST])
    base_modules = IMG.TOOLS['parse_trust'](service_trust)
    check(modules[:-1] == base_modules and len(modules) == len(base_modules) + 1,
          label + ' trust prefix')
    expected = IMG.TOOLS['expected_trust_module'](
        sorted((record['main']['cdhash'], record['driver']['cdhash'])), 'org.unixnu.owner')
    check(modules[-1] == expected, label + ' trust module')
    check(IMG.hashes(files) == {name: sha(data) for name, data in files.items()},
          label + ' file hashes')
    parsed = IMG.TOOLS['parse_addon'](files[IMG.ADDON])
    recovered = {row['name'].removeprefix(IMG.PREFIX): row['body'] for row in parsed
                 if row['name'].startswith(IMG.PREFIX)}
    check(recovered == bundle and len(parsed) == 135, label + ' signed addon readback')
    boot = tomllib.loads(files[IMG.CONFIG].decode())
    args = next(row for row in boot['entry'] if row['id'] == 'xnu')['args'].split()
    IMG.watchdog.check_args(args)
    IMG.watchdog.check_kernel(files[IMG.KERNEL])
    markers = (*IMG.watchdog.MARKERS, *IMG.watchdog.variant().values(), 'elish-debug=1',
               'elish-game-frames=1', 'elish-encode-prime=1', '[elish-game-frame] pid=', '[c3-fence]',
               '[elish-gpu-app] verified Yuanshen 1277', '[elish-gpu-app] rejected identity')
    found = {marker: (marker.encode() in files[IMG.KERNEL] or marker.encode() in files[IMG.CONFIG])
             for marker in markers}
    check(all(found.values()), label + ' binary markers: ' +
          ', '.join(key for key, value in found.items() if not value))
    return files, boot, found


def make_documents(tag, label, mode, control, service_doc, info, files, raw, recipe,
                   recipe_bytes, recipe_sha, commit):
    before = IMG.hashes(control['base_files'])
    after = IMG.hashes(files)
    changes = sorted(name for name in after if after[name] != before[name])
    check(changes == sorted((IMG.KERNEL, IMG.CONFIG, IMG.ADDON, IMG.TRUST)), 'payload change set')
    boot = tomllib.loads(files[IMG.CONFIG].decode())
    args = next(row for row in boot['entry'] if row['id'] == 'xnu')['args'].split()
    markers = (*IMG.watchdog.MARKERS, *IMG.watchdog.variant().values(), 'elish-debug=1',
               'elish-game-frames=1', 'elish-encode-prime=1', '[elish-game-frame] pid=', '[c3-fence]',
               '[elish-gpu-app] verified Yuanshen 1277', '[elish-gpu-app] rejected identity')
    found = {marker: (marker.encode() in files[IMG.KERNEL] or marker.encode() in files[IMG.CONFIG])
             for marker in markers}
    image_name = tag + SUFFIX
    image_sha = sha(raw)
    manifest_inputs = {name: entry['sha256'] for name, entry in recipe['input'].items()}
    manifest = {
        'tag': tag, 'image': image_name, 'image_bytes': len(raw), 'image_sha256': image_sha,
        'commit': commit, 'baseline': control['base_doc']['image'], 'baseline_sha256': BASE_SHA,
        'before': before, 'payload': after, 'boot_configuration': boot, 'args': args,
        'args_delta': ['elish-encode-prime=1'], 'watchdog_image_suffix': True, 'kernel_tag': P0TAIL_TAG,
        'kernel_sha256': after[IMG.KERNEL], 'kernel_bytes': len(files[IMG.KERNEL]),
        'graphics_mode': mode, 'graphics_donor': label, 'service': service_doc['service'],
        'cdhash': service_doc['cdhash'], 'metal': info['record']['main'],
        'turnip': info['record']['driver'], 'inputs': manifest_inputs,
    }
    components = {}
    for name, comp in recipe['component'].items():
        components[name] = {
            field: [{'id': item, 'sha256': recipe['input'][item]['sha256']} for item in comp[field]]
            for field in ('scripts', 'patches')
        }
        components[name]['sha256'] = after[name]
    receipt = {
        'commit': commit, 'image_sha256': image_sha, 'recipe_sha256': recipe_sha,
        'kernel_sha256': after[IMG.KERNEL], 'baseline_sha256': BASE_SHA,
        'components': components,
    }
    checks = [{'rule': 'input ' + name, 'verdict': 'PASS', 'sha256': value}
              for name, value in manifest_inputs.items()]
    checks.extend({'rule': 'FAT readback ' + name, 'verdict': 'PASS', 'sha256': value}
                  for name, value in after.items())
    report = {
        'target': {
            'image': image_name, 'image_sha256': image_sha, 'boot_configuration': boot,
            'artifacts': after, 'binary_markers': found, 'image_bytes': len(raw),
        },
        'baseline': {
            'image': control['base_doc']['image'], 'image_sha256': BASE_SHA, 'artifacts': before,
        },
        'changes': changes, 'checks': checks, 'recipe_sha256': recipe_sha,
        'touch_surface': 'kernel_and_userspace', 'verdict': 'PASS', 'blocks': 0,
        'summary': 'PASS (0 blocks)',
    }
    return manifest, receipt, report


def write_pair(tag, control, service_doc, texts, pair):
    check(not (IMG.IMAGES / tag).exists(), 'tag exists ' + tag)
    result = []
    for (mode, info, files, raw, recipe, recipe_bytes, recipe_sha, manifest, receipt, report,
         summary) in pair:
        folder = IMG.IMAGES / tag
        check(not folder.exists(), 'tag exists ' + tag)
        folder.mkdir(parents=True, exist_ok=False)
        image = folder / (tag + SUFFIX)
        with image.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        image_sha = digest(image)
        check(image_sha == sha(raw) == manifest['image_sha256'] and
              image.stat().st_size == manifest['image_bytes'] == len(raw), 'image write')
        _, actual = IMG.image_data(image, raw)
        check(actual == files and IMG.hashes(actual) == report['target']['artifacts'],
              'FAT readback')
        recipe_path = folder / 'release-recipe.toml'
        recipe_path.write_bytes(recipe_bytes)
        check(digest(recipe_path) == recipe_sha == report['recipe_sha256'], 'recipe write')
        report_path = folder / 'report.json'
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
        receipt_path = folder / 'build-receipt.json'
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
        manifest_path = folder / (tag + '.manifest.json')
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
        check(digest(report_path) == sha(json.dumps(
            report, ensure_ascii=False, indent=2, sort_keys=True).encode() + b'\n'), 'report digest')
        check(digest(receipt_path) == sha(json.dumps(
            receipt, ensure_ascii=False, indent=2, sort_keys=True).encode() + b'\n'), 'receipt digest')
        check(digest(manifest_path) == sha(json.dumps(
            manifest, ensure_ascii=False, indent=2, sort_keys=True).encode() + b'\n'), 'manifest digest')
        proof = INVARIANTS['verify_release_invariants'](
            recipe_path, candidate_path=image, baseline_path=control['base_path'],
            provenance_path=receipt_path, stage1_report_path=report_path, patch_roots=[ROOT])
        check(not proof['blocks'], tag + ' invariants: ' + '; '.join(
            f"{row['rule']}: {row['detail']}" for row in proof['block_details'][:4]))
        check(proof['verified_patch_count'] == proof['closed_inventory_count'] ==
              len(recipe['patches']['closed_inventory']), tag + ' patch coverage')
        (folder / 'invariants-receipt.json').write_text(
            json.dumps(proof, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
        live = IMG.LIVE['inspect_image'](ROOT, str(image.relative_to(ROOT)), False)
        check(live['sha256'] == image_sha and live['watchdog_seconds'] == IMG.watchdog.SECONDS and
              live['manifest_sha256'] == digest(manifest_path) and
              live['report_sha256'] == digest(report_path), tag + ' live image inspection')
        result.append((manifest, proof, live))
        print(tag, image_sha, len(raw), len(recipe['input']), proof['verified_patch_count'],
              'patches', proof['summary'], flush=True)
    return result


def verify_existing(tags, control):
    maybe_manifests, payloads = [], []
    recipes = []
    for tag in tags:
        folder = IMG.IMAGES / tag
        image = folder / (tag + SUFFIX)
        manifest_path = folder / (tag + '.manifest.json')
        report_path = folder / 'report.json'
        receipt_path = folder / 'build-receipt.json'
        recipe_path = folder / 'release-recipe.toml'
        manifest = read(manifest_path)
        report = read(report_path)
        recipe = tomllib.loads(recipe_path.read_text())
        image_sha = digest(image)
        check(manifest['tag'] == tag and manifest['image'] == image.name and
              manifest['image_sha256'] == report['target']['image_sha256'] == image_sha and
              manifest['image_bytes'] == report['target']['image_bytes'] == image.stat().st_size and
              report['recipe_sha256'] == digest(recipe_path) and
              report['verdict'] == 'PASS' and report['blocks'] == 0 and
              report['summary'] == 'PASS (0 blocks)', tag + ' documents')
        for name, expected in manifest['inputs'].items():
            path = IMG.LIVE['checked_path'](ROOT, name)
            check(digest(path) == expected, tag + ' input ' + name)
        check(manifest['inputs'] == {name: entry['sha256'] for name, entry in recipe['input'].items()},
              tag + ' manifest/recipe inputs')
        proof = INVARIANTS['verify_release_invariants'](
            recipe_path, candidate_path=image, baseline_path=control['base_path'],
            provenance_path=receipt_path, stage1_report_path=report_path, patch_roots=[ROOT])
        check(not proof['blocks'] and proof['verified_patch_count'] == proof['closed_inventory_count'] ==
              len(recipe['patches']['closed_inventory']), tag + ' invariants')
        saved = read(folder / 'invariants-receipt.json')
        check(saved.get('blocks') == 0 and saved.get('candidate_sha256') == image_sha and
              saved.get('recipe_sha256') == report['recipe_sha256'] and
              saved.get('summary') == 'PASS (0 blocks)', tag + ' saved invariants')
        raw = image.read_bytes()
        _, files = IMG.image_data(image, raw)
        check(IMG.hashes(files) == manifest['payload'] == report['target']['artifacts'] and
              sha(files[IMG.KERNEL]) == manifest['kernel_sha256'] == P0TAIL_KERNEL_SHA,
              tag + ' image payload')
        live = IMG.LIVE['inspect_image'](ROOT, str(image.relative_to(ROOT)), False)
        check(live['sha256'] == image_sha and live['watchdog_seconds'] == IMG.watchdog.SECONDS and
              live['manifest_sha256'] == digest(manifest_path) and
              live['report_sha256'] == digest(report_path), tag + ' live inspection')
        maybe_manifests.append(manifest)
        payloads.append(files)
        recipes.append(recipe)
    IMG.check_pair(payloads[0], payloads[1])
    first, second = maybe_manifests
    check(first['payload'][IMG.KERNEL] == second['payload'][IMG.KERNEL] and
          first['payload'][IMG.CONFIG] == second['payload'][IMG.CONFIG] and
          first['payload'][IMG.ADDON] != second['payload'][IMG.ADDON] and
          first['payload'][IMG.TRUST] != second['payload'][IMG.TRUST], 'pair kernel/config')
    control_record, = [read(WORK / door_gpuv4.LABELS[0] / 'build.json')]
    trial_record, = [read(WORK / door_gpuv4.LABELS[1] / 'build.json')]
    door_gpuv4.compare(control_record, trial_record)
    print('PASS pair', tags[0], first['image_sha256'], len(first['inputs']), 'inputs',
          recipes[0]['patches'].get('closed_inventory', []).__len__(), 'patches', flush=True)
    print('PASS pair', tags[1], second['image_sha256'], len(second['inputs']), 'inputs',
          recipes[1]['patches'].get('closed_inventory', []).__len__(), 'patches', flush=True)


def main():
    parser = argparse.ArgumentParser(description='封装并校验 win-gpuv4 offset/gpuv4 整机镜像对（同开 elish-encode-prime=1）')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--dry-run', action='store_true')
    action.add_argument('--write', action='store_true')
    action.add_argument('--verify', action='store_true')
    parser.add_argument('--series', required=True)
    args = parser.parse_args()
    check(SERIES.fullmatch(args.series), 'series')
    check(ROOT.is_relative_to('/mnt/c') and Path.cwd() == ROOT and
          sys.version_info[:2] == (3, 12) and os.getenv('WSL_DISTRO_NAME') == 'Ubuntu' and
          not os.getenv('ELISH_WIN_HOST') and
          Path(os.environ['TMPDIR']).resolve(strict=True) == ROOT / '.local/win-draw-work',
          'C: workspace only')
    tags = (f'{TAG_PREFIX}-ctl-{args.series}', f'{TAG_PREFIX}-exp-{args.series}')
    with IMG.reserve():
        control = load_control()
        if args.verify:
            verify_existing(tags, control)
            return
        commit = IMG.LIVE['commit'](ROOT)
        service_doc, service_files, service_entries, service_trust, service_refs_map = load_service()
        graphics = [
            load_graphics(door_gpuv4.LABELS[0], 'offset', IMG.BUILDS['gpuv4'][0]),
            load_graphics(door_gpuv4.LABELS[1], 'gpuv4', IMG.BUILDS['gpuv4'][1]),
        ]
        door_gpuv4.compare(graphics[0]['record'], graphics[1]['record'])
        pair = []
        files_pair = []
        for index, info in enumerate(graphics):
            files, boot, found = assemble(
                control, service_entries, service_trust, info, info['label'], info['mode'])
            files_pair.append(files)
            recipe, recipe_bytes, recipe_sha, summary = build_recipe(
                control, service_doc, service_refs_map, info, info['order'])
            raw = IMG.seal(control['base_path'], files)
            check(len(raw) > 0, 'sealed image')
            manifest, receipt, report = make_documents(
                tags[index], info['label'], info['mode'], control, service_doc, info, files, raw,
                recipe, recipe_bytes, recipe_sha, commit)
            pair.append((info['mode'], info, files, raw, recipe, recipe_bytes, recipe_sha,
                         manifest, receipt, report, summary))
        IMG.check_pair(*files_pair)
        if args.dry_run:
            for index, item in enumerate(pair):
                mode, info, files, raw, recipe, _, recipe_sha, manifest, _, report, summary = item
                print('DRY', tags[index], mode, sha(raw), len(raw), len(recipe['input']),
                      'inputs', len(recipe['patches']['closed_inventory']), 'patches',
                      recipe_sha, flush=True)
            print('PASS dry-run pair (no image written)', flush=True)
            return
        for tag in tags:
            check(not (IMG.IMAGES / tag).exists(), 'tag exists ' + tag)
        results = []
        for index, item in enumerate(pair):
            mode, info, files, raw, recipe, recipe_bytes, recipe_sha, manifest, receipt, report, summary = item
            results.append(write_pair(tags[index], control, service_doc, None, [item]))
            check(IMG.LIVE['commit'](ROOT) == commit, 'source changed during packing')
        verify_existing(tags, control)
        print('PASS write pair', tags[0], tags[1], flush=True)


if __name__ == '__main__':
    main()

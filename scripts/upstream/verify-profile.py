import argparse
from collections import Counter
from contextlib import contextmanager
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

import sources
import watch
from sources import ROOT, graphics, read_json, sha, sha_bytes
import door_profile
import memory_source

sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'scripts/wsl')]
import elish_disk
from macho_sign import verify_metal

HISTORY = 'd029805e2514b4a6ab2dbb177c950bf4c670fd36'
LOCK_SHA = '8200f7a2f78e7037bb64d4cd419d4cc6edf030913f76b2d44aee4e6e961bbaaa'
METAL = graphics.metal
WORK = ROOT / '.local/gfx-work'
identity = door_profile.remote_rust.identity


def check(valid, message):
    if not valid:
        raise ValueError(message)


def checked(base, name, checksum):
    path = base.joinpath(*sources.safe_parts(name))
    check(path.resolve() == path and path.is_file() and sha(path) == checksum, name)
    return path


def configuration(mode):
    check(mode in ('tablecell', 'sparse', 'offset', 'reuse'), 'unsupported profile')
    original = graphics.rust.patches
    graphics.rust.patches = original.copy()
    try:
        stages, changes = door_profile.configure(mode)
        translator = graphics.rust.patches
    finally:
        graphics.rust.patches = original
    folder, turnip, inputs = graphics.turnip.build_inputs(door_profile.aspect_inputs(stages)[0])
    metal = [METAL.cache_patch, METAL.drawable_patch, door_profile.bridge / 'metal-adreno-upstream.patch', *changes]
    return dict(metal=metal, translator=translator, turnip=turnip), folder, inputs


def verify_order(order, receipt, rust):
    names = {key: [str(path.relative_to(ROOT)) for path in paths] for key, paths in order.items()}
    flat = sum(names.values(), [])
    check(len(set(flat)) == len(flat), 'duplicate patch')
    inputs = receipt['inputs']
    check(set(flat) == {path for path in inputs if path.endswith('.patch')}, 'patch inventory')
    check(len({inputs[name] for name in flat}) == len(flat), 'duplicate patch content')
    check(receipt['patches'] == {name: inputs[name] for name in names['metal']}, 'Metal patches')
    check(names['translator'] == rust['patches'], 'translator order')
    sequences = sources.build_entries(order)
    for entries in sequences.values():
        for row in entries:
            check(row['sha256'] == inputs[row['path']] and row['targets'], row['path'])
    return sequences


def historical(stage, lock):
    sequences = lock['build']['sequences']
    recovered = []
    for entries in sequences.values():
        for row in entries:
            name = row['path']
            if sha(ROOT / name) == row['sha256']:
                continue
            raw = subprocess.check_output(['git', '--no-replace-objects', 'show', HISTORY + ':' + name], cwd=ROOT)
            check(sha_bytes(raw) == row['sha256'], 'unresolved historical patch: ' + name)
            copy = stage / 'historical' / Path(name).name
            copy.parent.mkdir(exist_ok=True)
            with copy.open('xb') as output:
                output.write(raw)
            check(sources.patch_targets(copy) == row['targets'], name)
            row['path'] = str(copy.relative_to(ROOT))
            recovered.append(name)
    return recovered


def restore(stage, donor, component, wanted):
    archive = checked(donor, component['archive'], component['archive_sha256'])
    expected = component['files']
    patches = component['patches']
    targets = {entry['target'] for entry in patches}
    check(len(targets) == len(patches) and targets | wanted <= expected.keys(), 'restore inventory')
    hashes, data = sources.scan_archive(archive, expected, keep=targets | wanted)
    for entry in patches:
        target = entry['target']
        check(hashes.get(target) == entry['before_sha256'] and expected[target] == entry['after_sha256'], target)
    sources.write_tree(stage, {name: data[name] for name in targets if name in data})
    sources.apply_entries(stage, patches)
    for target in targets:
        data[target] = (stage / target).read_bytes()
        hashes[target] = sha_bytes(data[target])
    check(hashes == expected, 'restored files: ' + component['repository'])
    return {name: data[name] for name in wanted}


def rust_inventory(lock, rust):
    files = {'translator/' + name: value for name, value in lock['sources']['translator']['files'].items()}
    files.update({'drivers/AdrenoMetal/' + name: value for name, value in lock['sources']['adrenometal']['files'].items()
                  if name.startswith('bridge/')})
    for row in lock['external']:
        checked(ROOT, row['snapshot'], row['sha256'])
        if row['logical'].startswith('rust-'):
            files[str((ROOT / row['source']).relative_to(METAL.bridge))] = row['sha256']
    raw = {}
    for name, value in rust['sources'].items():
        base = next(root for root in (METAL.bridge, graphics.rust.translator.parent) if (ROOT / name).is_relative_to(root))
        raw[str((ROOT / name).relative_to(base))] = value
    check(len(raw) == len(rust['sources']) and raw == files, 'Rust source inventory')
    return files


def replay(stage, donor, lock, current, rust, receipt):
    old = lock['build']['sequences']
    components = lock['sources']
    rust_files = rust_inventory(lock, rust)
    metal_keys = set(lock['build']['metal_sources'])
    targets = {name: set(sources.union_targets(old[name] + current[name])) for name in current}
    translator = {name.removeprefix('translator/') for name in targets['translator'] if name.startswith('translator/')}
    bridge = {name.removeprefix('drivers/AdrenoMetal/') for name in targets['translator'] if name.startswith('drivers/')}
    translated = restore(stage / 'translator', donor, components['translator'], translator)
    adreno = restore(stage / 'adrenometal', donor, components['adrenometal'], metal_keys | bridge)
    rust_base = {'translator/' + name: data for name, data in translated.items()}
    rust_base.update({'drivers/AdrenoMetal/' + name: adreno[name] for name in bridge})
    check(rust_base.keys() == targets['translator'], 'unmapped Rust patch')
    metal_base = {name: adreno[name] for name in metal_keys}
    mesa = components['mesa']
    archive = checked(ROOT, mesa['archive'], mesa['archive_sha256'])
    _, turnip_base = sources.scan_archive(archive, targets['turnip'], keep=targets['turnip'])
    recovered = historical(stage, lock)
    baseline = sources.run_builds(stage / 'locked', old, rust_base, turnip_base, metal_base)
    check(baseline['metal'] == lock['build']['metal_sources'], 'historical Metal')
    check(baseline['translator'] == components['translator']['build_result_sha256'], 'historical translator')
    check(baseline['turnip'] == mesa['result_sha256'], 'historical Turnip')
    result = sources.run_builds(stage / 'current', current, rust_base, turnip_base, metal_base)
    check(result['translator'].keys() <= rust_files.keys() and rust_files | result['translator'] == rust['compiled_sources'],
          'Rust compiled sources')
    memory_source.check(memory_source.cache)
    prefix = 'mimalloc-' + memory_source.revision + '/'
    headers = {name.removeprefix(prefix) for name in receipt['sources'] if name.startswith(prefix)}
    check(headers and all(name.endswith('.h') for name in headers), 'allocator headers')
    hashes, _ = sources.scan_archive(memory_source.cache, headers)
    check(result['metal'] | {prefix + name: value for name, value in hashes.items()} == receipt['sources'],
          'Metal compiled sources')
    return dict(recovered=recovered, historical={key: len(value) for key, value in baseline.items()},
                current={key: len(value) for key, value in result.items()}, turnip_targets=identity(result['turnip']),
                rust_files=len(rust_files), metal_files=len(receipt['sources']), external=len(lock['external']))


def inventory(inputs, lock, products):
    tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT, text=True).split('\0'))
    monitored = watch.dependencies()
    known = {row['source']: row['sha256'] for row in lock['external']}
    adreno = lock['sources']['adrenometal']
    for name, value in adreno['files'].items():
        base = METAL.bridge if name.startswith('bridge/') else METAL.base
        path = str((base / 'drivers/AdrenoMetal' / name).relative_to(ROOT))
        known[adreno['external_overrides'].get(name, path)] = value
    mesa = lock['sources']['mesa']
    archives = {mesa['archive']: mesa['archive_sha256'], str(memory_source.cache.relative_to(ROOT)): memory_source.expected}
    classes = {}
    for name, expected in inputs.items():
        checked(ROOT, name, expected)
        if name in known:
            check(known[name] == expected, name)
        if name in tracked:
            check(monitored.get(name) == expected, 'not monitored: ' + name)
            classes[name] = 'tracked'
        elif name in known:
            classes[name] = 'locked'
        elif archives.get(name) == expected:
            classes[name] = 'archive'
        else:
            check(name in products, 'unknown input: ' + name)
            classes[name] = 'receipt' if name.endswith('.json') else 'binary'
    check(products | archives.keys() <= inputs.keys(), 'missing cache or archive')
    return classes


def verify_cache(gpu, rust, result, turnip, receipt):
    key = identity(rust)
    check(key == result['key'] and gpu['runtime'] == key[:32] and gpu['component'] == key[:40], 'Rust key')
    check(result['files'] == len(rust['compiled_sources']) and result['sha256'] == receipt['rust'] == gpu['rust_bridge_sha256'],
          'Rust archive identity')
    check(gpu['turnip_uuid'] == turnip['binary']['uuid'] and
          receipt['files'][graphics.turnip.name] == turnip['binary']['sha256'], 'Turnip binary')
    check(gpu['cache_build'] == gpu['runtime'] + '-' + gpu['turnip_uuid'], 'GPU cache')
    check(gpu['metal_source_sha256'] == identity([receipt['sources'], receipt['inputs']]), 'Metal source identity')


def audit(stage, donor, folder):
    lock = read_json(checked(ROOT, 'scripts/upstream/graphics.lock.json', LOCK_SHA))
    receipt = read_json(folder / 'build.json')
    inputs = receipt['inputs']
    bundle = folder / 'NativeAdrenoMetal.bundle'
    check(verify_metal(bundle) == (receipt['main'], receipt['driver']), 'signature')
    check(receipt['files'] == {str(path.relative_to(bundle)): sha(path) for path in bundle.rglob('*') if path.is_file()},
          'bundle hashes')
    gpu = read_json(bundle / 'gpu-build.json')
    headers = subprocess.check_output(['llvm-objdump-20', '--macho', '--private-headers', bundle / graphics.turnip.name], text=True)
    driver_uuid, = re.findall(r'^\s*uuid ([0-9A-Fa-f-]+)$', headers, re.MULTILINE)
    check(uuid.UUID(driver_uuid).hex == gpu['turnip_uuid'], 'LC_UUID')
    order, turnip_dir, driver_inputs = configuration(receipt['mode'])
    driver = str((turnip_dir / graphics.turnip.name).relative_to(ROOT))
    rust_dir = WORK / ('rust-' + gpu['runtime'][:16])
    products = {driver, *(str((rust_dir / name).relative_to(ROOT)) for name in ('sources.json', 'result.json'))}
    classes = inventory(inputs, lock, products)
    rust = read_json(rust_dir / 'sources.json')
    result = read_json(rust_dir / 'result.json')
    meta = donor / turnip_dir.relative_to(ROOT) / 'turnip.json'
    check(meta.resolve() == meta, 'Turnip receipt path')
    turnip = read_json(meta)
    check(driver_inputs == turnip['inputs'] and driver_inputs.items() <= inputs.items() and
          turnip['binary']['sha256'] == inputs[driver], 'Turnip inputs')
    check(rust['inputs'].items() <= inputs.items(), 'Rust inputs')
    verify_cache(gpu, rust, result, turnip, receipt)
    remote = door_profile.remote_rust
    archive = checked(remote.remote, 'elish-' + rust_dir.name + '/' + remote.library + '.gz', result['gzip_sha256'])
    with gzip.open(archive) as stream:
        check(hashlib.file_digest(stream, 'sha256').hexdigest() == receipt['rust'], 'Rust library')
    current = verify_order(order, receipt, rust)
    summary = replay(stage, donor, lock, current, rust, receipt)
    summary.update(mode=receipt['mode'], inputs=dict(Counter(classes.values())), patches={key: len(rows) for key, rows in current.items()},
                   metal=gpu['metal_source_sha256'], rust=result['key'], turnip=identity(driver_inputs),
                   cdhash=receipt['main']['cdhash'], receipt=sha(folder / 'build.json'), turnip_receipt=sha(meta))
    return dict(summary=summary, sequences=current, classes=classes, inputs=inputs)


@contextmanager
def reservation(donor):
    temp = Path(os.environ['TMPDIR'])
    check(ROOT.is_relative_to('/mnt/c') and temp == ROOT / '.local/win-draw-work' and temp.resolve(strict=True) == temp,
          'use C: scratch workspace')
    disk = 'scripts/elish_disk.py'
    with (donor / disk).open('rb') as source, (ROOT / disk).open('rb') as local:
        for guard in (source, local):
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        local_used = elish_disk.local_usage()
        donor_used = int(elish_disk.local_du('-sk', donor).split()[0]) * 1024
        check(min(local_used, donor_used) > 0, 'missing disk usage')
        used = local_used + donor_used
        free = os.statvfs(ROOT)
        budget = elish_disk.budget('mac', used, 128 * elish_disk.MIB, free.f_bavail * free.f_frsize)
        check(budget['allowed'] and budget['free'] >= budget['peak'] + elish_disk.VHDX_PEAK, budget)
        stage = Path(tempfile.mkdtemp(prefix='upstream-', dir=temp))
        print('audit:', stage.relative_to(ROOT), 'combined bytes:', used, flush=True)
        yield stage, budget


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('label')
    parser.add_argument('--donor', type=Path, required=True)
    args = parser.parse_args()
    donor = args.donor.resolve(strict=True)
    folder = WORK / 'yuanshen' / args.label
    check(folder.parent == WORK / 'yuanshen' and folder.resolve() == folder, 'profile path')
    with reservation(donor) as (stage, budget):
        report = audit(stage, donor, folder)
        report['budget'] = budget
        with (stage / 'verification.json').open('x') as output:
            json.dump(report, output, sort_keys=True, indent=2)
        print(json.dumps(report['summary'], indent=2))


if __name__ == '__main__':
    main()

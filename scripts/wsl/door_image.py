import argparse
from copy import deepcopy
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import plistlib
import re
import runpy
import subprocess
import tomllib

import tomli_w

from door_inputs import (ADDON, BASE, BUILDS, CONFIG, IMAGES, Inventory, KERNEL, LEDGER, LIVE, PACK, PAIR,
                         PINS, REPLAY, ROOT, SCRIPTS, SERVICE, TRUST, check, collect, digest, graphics, read,
                         reserve, sha, watchdog)
import macho_sign
import door_slotmask
import door_trusted
import door_fp16
import door_batch1
import door_gpu_v1
import door_cpuv2
import door_gpuv2
import door_gpuv3
import door_gpuv4
import door_cpuv3


TOOLS = runpy.run_path(str(SCRIPTS / 'wsl/pack-appsync.py'))
PREFIX = 'addons/NativeAdrenoMetal.bundle/'
SUFFIX = '-debug-hil.img'
BOOT_KERNEL = 'a01387f3a61c150696b2ae7d410dea80e27ddff76720c9df3e994cfc7d050bab'
ORIGINAL = {
    KERNEL: PINS[LEDGER]['kernel.macho'],
    KERNEL + '.adt': '2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b',
    ADDON: '5a07fe1579fd9a7a36b188e2b47d840ff9896320cea3858d71a5cd1050b8f659',
    TRUST: '33611d61a50f47f8dc2d0cffaa8377aa866f469ddbe99c7702de04c0a12355ab',
    'EFI/UniXNU/Payloads/scratch-data.img': '5b220d2a15a1b21a945b00fc2513ed4e01f3386e6b58007457548d8d98298bb6',
    CONFIG: 'f5a4be8e35e2072ecc69333386d63a774a15bbd74721c5a91039be41565c9e3a',
}


def hashes(files):
    return {name: sha(data) for name, data in files.items()}


def image_data(path, raw):
    header = PACK['boot'](path, raw)
    sections = header['sections']
    check(header['version'] == 1 and set(sections) == {'kernel', 'ramdisk'}, 'Android sections')
    span = sections['ramdisk']
    check(span['bytes'] == 197132288 and span['offset'] + span['bytes'] <= len(raw), 'ESP bounds')
    with PACK['PyFatBytesIOFS'](io.BytesIO(raw), offset=span['offset']) as volume:
        files = {name.lstrip('/'): volume.readbytes(name) for name in volume.walk.files()}
    check(files.keys() == ORIGINAL.keys(), 'FAT inventory')
    return header, files


def donor(folder, tag):
    doc = read(folder / (tag + '.manifest.json'))
    path = folder / (tag + SUFFIX)
    raw = path.read_bytes()
    check(doc['tag'] == tag and doc['image_bytes'] == len(raw) and Path(doc['image']).name == path.name
          and sha(raw) == doc['image_sha256'] == PINS[tag][path.name], tag + ' image')
    header, files = image_data(path, raw)
    if tag != LEDGER:
        check(hashes(files) == doc['payload'], tag + ' payload')
    check(sha(files[KERNEL]) == doc['kernel_sha256'] and
          tomllib.loads(files[CONFIG].decode())['entry'][0]['args'].split() == doc['args'], tag + ' kernel and args')
    return doc, header, files


def configuration(data):
    text = data.decode('ascii')
    boot = tomllib.loads(text)
    entry, = [row for row in boot['entry'] if row['id'] == 'xnu']
    original = entry['args']
    flags = original.split()
    watchdog.check_args(flags)
    old = 'memory-outside-floor=0xb1400000'
    check(flags.count(old) == 1 and flags[-1] == 'elish-r45-watchdog=1' and text.count(original) == 1, 'ledger args')
    flags[flags.index(old)] = 'memory-outside-floor=0x85e00000'
    flags.insert(-1, 'appsync=1')
    flags.append('elish-game-frames=1')
    watchdog.check_args(flags)
    entry['args'] = ' '.join(flags)
    result = text.replace(original, entry['args']).encode('ascii')
    check(len(entry['args']) <= 1000 and {'vsync=120', 'dpu-scanout=2', 'elish-debug=1'} <= set(flags)
          and sha(result) == ORIGINAL[CONFIG] and tomllib.loads(result.decode()) == boot, 'door configuration')
    return result


def service(files, doc, inventory):
    entries = TOOLS['parse_addon'](files[ADDON])
    daemon, = [item for item in entries if item['name'] == 'bin/adrenoprobed']
    identity, grants = macho_sign.signature(daemon['body'])
    name = '.local/dag-bangdream/adrenoprobed-entitlements.plist'
    template = inventory.source(name, doc['inputs'][name], (ADDON, TRUST))
    expected = plistlib.loads(template.read_bytes())
    expected['com.apple.accessibility.api'] = True
    expected['com.apple.private.mobileinstall.allowedSPI'].append('InstallForLaunchServices')
    check(daemon['mode'] == 0o755 and daemon['sha256'] == doc['service']['sha256'] and grants == expected
          and identity == dict(identifier='org.blu-sharky.adrenoprobed', cdhash=doc['cdhash']), 'service identity')
    modules = TOOLS['parse_trust'](files[TRUST])
    check(len(entries) == 135 and len(modules) == 9 and modules[-1] ==
          TOOLS['expected_trust_module']([identity['cdhash']], 'org.unixnu.owner'), 'service trust')
    return entries, files[TRUST]


def replace(entries, trust, bundle):
    files = {item['name'].removeprefix(PREFIX): item for item in entries if item['name'].startswith(PREFIX)}
    check(files.keys() == bundle.keys() and files['Info.plist']['body'] == bundle['Info.plist'], 'Metal inventory')
    resources = {1: bundle['Info.plist'], 3: bundle['_CodeSignature/CodeResources']}
    main, _ = macho_sign.signature(bundle['NativeAdrenoMetal'], kind=8, resources=resources)
    driver, _ = macho_sign.signature(bundle['libvulkan_freedreno.dylib'], kind=6)
    pair = sorted({main['cdhash'], driver['cdhash']})
    check(len(pair) == 2 and not any(bytes.fromhex(value) in trust for value in pair), 'duplicate trusted code')
    records = []
    for row in entries:
        key = row['name'].removeprefix(PREFIX)
        if row['name'].startswith(PREFIX) and row['body'] != bundle[key]:
            records.append(TOOLS['addon_entry'](row['name'], row['mode'], bundle[key]))
        else:
            records.append(row['raw'])
    addon = TOOLS['encode_addon'](records)
    parsed = TOOLS['parse_addon'](addon)
    check([item['raw'] for item in parsed] == records and
          {item['name'].removeprefix(PREFIX): item['body'] for item in parsed if item['name'].startswith(PREFIX)} == bundle,
          'Metal readback')
    signed, modules, module, added = TOOLS['build_trust'](trust, pair, 'org.unixnu.owner')
    check(added and TOOLS['parse_trust'](signed) == modules + [module], 'trust readback')
    return {ADDON: addon, TRUST: signed}


def reference(inventory):
    folder = REPLAY['WORK'] / 'profile73reuse/readback'
    record = read(inventory.bind(folder / 'build.json', (ADDON, TRUST), REPLAY['REFERENCE']))
    delta = record['delta']
    tool = inventory.bind(ROOT / '.local/wsl-tools/zstd', (ADDON, TRUST),
                          '5e7c73ad12dd7bac38a3aed9d803bf2c8be332e5b660bd394c855b830b30a902')
    bundle = {}
    for name, value in delta['base_files'].items():
        base = inventory.bind(ROOT / delta['base'] / 'readback/NativeAdrenoMetal.bundle' / name, (ADDON, TRUST), value)
        if name in delta['patches']:
            patch = inventory.bind(folder / (name + '.zst'), (ADDON, TRUST), delta['patches'][name])
            bundle[name] = subprocess.check_output([tool, '-qdc', '--patch-from=' + str(base), patch])
        else:
            bundle[name] = base.read_bytes()
    check(hashes(bundle) == record['files'], 'reuse graphics')
    return bundle


def prepare(inventory):
    folders, recipe = collect(inventory)
    base, head, before = donor(folders[BASE], BASE)
    check(base['loader']['preserved_modules'] == 111 and head['sections']['kernel']['sha256'] == BOOT_KERNEL, 'P2 loader')
    _, _, ledger = donor(folders[LEDGER], LEDGER)
    watchdog.check_kernel(ledger[KERNEL])
    check(ledger[KERNEL] == (folders[LEDGER] / 'kernel.macho').read_bytes(), 'ledger readback')
    service_doc, _, source = donor(folders[SERVICE], SERVICE)
    entries, trust = service(source, service_doc, inventory)
    original = before | {KERNEL: ledger[KERNEL], CONFIG: configuration(ledger[CONFIG])}
    original.update(replace(entries, trust, reference(inventory)))
    check(hashes(original) == ORIGINAL, 'historical six-file control')
    print('door73at: independent FAT replay 6/6, services 135, R45 900 s', flush=True)
    return recipe, base, service_doc, original, entries, trust


@contextmanager
def memory_file(name, data):
    with os.fdopen(os.memfd_create(name), 'w+b') as stream:
        stream.write(data)
        stream.flush()
        yield stream, '/proc/self/fd/' + str(stream.fileno())


def seal(path, files):
    raw = bytearray(path.read_bytes())
    check(sha(raw) == PINS[BASE][path.name], 'P2 digest')
    head = PACK['boot'](path, raw)
    parts = head['sections']
    start = parts['ramdisk']['offset']
    check(start + parts['ramdisk']['bytes'] == len(raw), 'ramdisk end')
    with memory_file('esp', raw[start:]) as (volume, esp):
        for name in (KERNEL, CONFIG, ADDON, TRUST):
            with memory_file('payload', files[name]) as (source, filename):
                os.utime(source.fileno(), (TOOLS['FIXED_MTIME'],) * 2)
                subprocess.run(['mcopy', '-i', esp, '-m', '-o', filename, '::/' + name], check=True,
                               pass_fds=(source.fileno(), volume.fileno()), env=dict(os.environ, TZ='UTC'))
        subprocess.run(['fsck.fat', '-n', esp], pass_fds=(volume.fileno(),), check=True)
        volume.seek(0)
        data = volume.read()
        check(len(data) == parts['ramdisk']['bytes'], 'ESP size')
        raw[start:] = data
    update = PACK['parser']('mkbootimg.py')['update_sha']
    update.__globals__['filesize'] = lambda stream: stream.getbuffer().nbytes
    identity = hashlib.sha1()
    for key in ('kernel', 'ramdisk', 'second', 'recovery_dtbo'):
        part = parts.get(key)
        update(identity, io.BytesIO(raw[part['offset']:part['offset'] + part['bytes']]) if part else None)
    offset = head['id_offset']
    raw[offset:offset + identity.digest_size] = identity.digest()
    after, actual = image_data(path, raw)
    check(after['sections']['kernel'] == parts['kernel'] and actual == files, 'loader and payload readback')
    return raw


def save(path, data):
    with path.open('xb') as output:
        output.write(LIVE['encode'](data))


def recipe_for(template, inventory):
    recipe = {key: deepcopy(template[key]) for key in ('schema_version', 'safety', 'payload', 'boot_args')}
    recipe['boot_args']['variant'][SUFFIX] = watchdog.variant()
    recipe['component'] = inventory.components
    recipe['input'] = {name: dict(path=name, sha256=value) for name, value in inventory.inputs.items()}
    closed = {name for name in inventory.inputs if name.endswith('.patch')}
    check(closed == {name for comp in inventory.components.values() for name in comp['patches']}, 'patch coverage')
    recipe['patches'] = dict(closed_inventory=sorted(closed))
    return recipe


def materialize(tag, inventory, template, base, service_doc, files, raw, commit, record):
    stage = IMAGES / tag
    stage.mkdir()
    candidate = stage / (tag + SUFFIX)
    baseline = IMAGES / BASE / base['image']
    with candidate.open('xb') as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())
    image_hash = digest(candidate)
    check(image_hash == sha(raw) and candidate.stat().st_size == base['image_bytes'] <= TOOLS['IMAGE_LIMIT'], 'image readback')
    header, actual = image_data(candidate, candidate.read_bytes())
    check(actual == files and header['sections']['kernel']['sha256'] == BOOT_KERNEL, 'FAT readback')
    after = hashes(actual)
    boot = tomllib.loads(actual[CONFIG].decode())
    flags, kernel = PACK['watchdog_image'](candidate)
    check(kernel == after[KERNEL] and flags == boot['entry'][0]['args'].split(), 'R45 readback')
    markers = (*watchdog.MARKERS, *watchdog.variant().values(), 'elish-debug=1', 'elish-game-frames=1',
               '[elish-game-frame] pid=', '[c3-fence]', '[elish-gpu-app] verified Yuanshen 1277', '[elish-gpu-app] rejected identity')
    found = {marker: marker.encode() in actual[KERNEL] or marker.encode() in actual[CONFIG] for marker in markers}
    check(all(found.values()), 'missing binary markers')
    changes = sorted(key for key in after if after[key] != base['payload'][key])
    check(changes == sorted(inventory.components), 'unexpected component changes')
    inventory.verify()
    check(LIVE['commit'](ROOT) == commit, 'source changed during packing')
    recipe = recipe_for(template, inventory)
    path = stage / 'release-recipe.toml'
    with path.open('xb') as output:
        output.write(tomli_w.dumps(recipe).encode())
    recipe_sha = digest(path)
    components = {}
    for key, component in inventory.components.items():
        components[key] = {field: [dict(id=name, sha256=inventory.inputs[name]) for name in component[field]]
                           for field in ('scripts', 'patches')}
        components[key]['sha256'] = after[key]
    build = dict(commit=commit, image_sha256=image_hash, kernel_sha256=kernel, baseline_sha256=base['image_sha256'])
    receipt = stage / 'build-receipt.json'
    save(receipt, dict(**build, recipe_sha256=recipe_sha, components=components))
    save(stage / (tag + '.manifest.json'), dict(**build, tag=tag, image=candidate.name, image_bytes=len(raw),
         baseline=baseline.name, before=base['payload'], payload=after, boot_configuration=boot, args=flags,
         watchdog_image_suffix=True, kernel_tag=LEDGER, service=service_doc['service'], cdhash=service_doc['cdhash'],
         inputs=inventory.inputs, graphics_mode=record['mode'], metal=record['main'], turnip=record['driver']))
    report = stage / 'report.json'
    checks = [dict(rule='input ' + name, verdict='PASS', sha256=value) for name, value in inventory.inputs.items()]
    checks.extend(dict(rule='FAT readback ' + name, verdict='PASS', sha256=value) for name, value in after.items())
    save(report, dict(target=dict(image=candidate.name, image_sha256=image_hash, boot_configuration=boot,
         artifacts=after, binary_markers=found, image_bytes=len(raw)), baseline=dict(image=baseline.name,
         image_sha256=base['image_sha256'], artifacts=base['payload']), changes=changes, checks=checks,
         recipe_sha256=recipe_sha, touch_surface='kernel_and_userspace', verdict='PASS', blocks=0, summary='PASS (0 blocks)'))
    result = PACK['INVARIANTS']['verify_release_invariants'](path, candidate_path=candidate, baseline_path=baseline,
                 patch_roots=[ROOT], stage1_report_path=report, provenance_path=receipt)
    save(stage / 'invariants-receipt.json', result)
    check(not result['blocks'] and result['verified_patch_count'] == result['closed_inventory_count'], result['block_details'][:3])
    info = LIVE['inspect_image'](ROOT, candidate, False)
    check(info['sha256'] == image_hash and info['watchdog_seconds'] == 900, 'live image identity')
    print(tag, image_hash, len(inventory.inputs), 'inputs', result['verified_patch_count'], 'patches', result['summary'], flush=True)


def check_pair(first, second):
    check(first.keys() == second.keys() and {name for name in first if first[name] != second[name]} == {ADDON, TRUST},
          'non-graphics change')
    left, right = (TOOLS['parse_addon'](files[ADDON]) for files in (first, second))
    check([(row['name'], row['mode']) for row in left] == [(row['name'], row['mode']) for row in right], 'addon inventory')
    changed = {row['name'] for row, other in zip(left, right) if row['raw'] != other['raw']}
    check(changed == {PREFIX + name for name in ('NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json')},
          'unexpected signed bundle delta')
    old, new = (TOOLS['parse_trust'](files[TRUST]) for files in (first, second))
    check(old[:-1] == new[:-1] and old[-1] != new[-1], 'unexpected trust delta')


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--stage', action='store_true')
    action.add_argument('--pair', metavar='SERIES')
    parser.add_argument('--experiment', choices=tuple(BUILDS), default='nohoist')
    args = parser.parse_args()
    modes = ('offset', args.experiment)
    with reserve():
        common = Inventory(False)
        if args.stage:
            collect(common)
            check(sum(common.pending.values()) < 1200 << 20, 'staging budget')
            common = Inventory(True)
            collect(common)
            common.verify()
            print('staged', len(common.inputs), 'inputs')
            return
        template, base, service_doc, original, entries, trust = prepare(common)
        if args.pair is not None:
            check(re.fullmatch('[0-9]{2,4}', args.pair), 'series')
            common.verify()
            check(not subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no']), 'dirty source tree')
            tags = [f'gfx-win73-{mode}-{args.pair}' for mode in modes]
            for tag in tags:
                folder = LIVE['checked_path'](ROOT, IMAGES / tag, file=False)
                check(not folder.exists(), 'use a new series')
        commit = LIVE['commit'](ROOT)
        extra = {
            'slotmask': ('scripts/wsl/door_slotmask.py', 'scripts/wsl/verify-metal.py',
                         'drivers/AdrenoMetal/bridge/door_profile.py', 'drivers/AdrenoMetal/bridge/render-hot.order',
                         'sprints/20261218/door-slotmask/native.py', 'sprints/20261218/door-slotmask/reserve.py',
                         'sprints/20261218/door-slotmask/pair.py', 'sprints/20261218/door-slotmask/arm64.py'),
            'unsafeoff': ('scripts/wsl/door_trusted.py', 'scripts/wsl/verify-metal.py',
                          'drivers/AdrenoMetal/bridge/door_profile.py', 'drivers/AdrenoMetal/bridge/render-hot.order',
                          'sprints/20261219/door-trusted/native.py', 'sprints/20261219/door-trusted/reserve.py',
                          'sprints/20261219/door-trusted/pair.py', 'sprints/20261219/door-trusted/arm64.py'),
            'fp16': ('scripts/wsl/door_fp16.py', 'scripts/wsl/verify-metal.py',
                     'drivers/AdrenoMetal/bridge/door_profile.py', 'drivers/AdrenoMetal/bridge/render-hot.order',
                     'sprints/20261219/door-fp16/native.py', 'sprints/20261219/door-fp16/reserve.py',
                     'sprints/20261219/door-fp16/pair.py'),
            'batch1': ('scripts/wsl/door_batch1.py', 'scripts/wsl/verify-metal.py',
                       'drivers/AdrenoMetal/bridge/door_profile.py', 'drivers/AdrenoMetal/bridge/render-hot.order',
                       'sprints/20261220/door-batch1/native.py', 'sprints/20261220/door-batch1/reserve.py',
                       'sprints/20261220/door-batch1/pair.py'),
        }.get(args.experiment, ())
        for name in (*extra, 'scripts/wsl/door_image.py', 'scripts/wsl/door_inputs.py', 'scripts/wsl/macho_sign.py',
                     'scripts/wsl/pack-appsync.py', 'scripts/elish-cache-pack.py', 'scripts/elish-live-test.py',
                     'scripts/verify-release-invariants.py', 'scripts/upstream/verify-profile.py',
                     'sprints/20261218/upstream-sync/replay.py', 'sprints/20261218/door-draw/local-pair.py'):
            common.bind(ROOT / name, common.components)
            if args.pair is not None:
                check(sha(subprocess.check_output(['git', 'show', commit + ':' + name])) == common.inputs[name], name)
        results = []
        for mode in modes:
            inventory = deepcopy(common)
            record, folder = graphics(inventory, mode, args.experiment)
            bundle = {name: (folder / name).read_bytes() for name in record['files']}
            check(hashes(bundle) == record['files'], 'signed files changed')
            files = original | replace(entries, trust, bundle)
            results.append((inventory, record, files))
        if args.experiment == 'slotmask':
            door_slotmask.compare(results[0][1], results[1][1])
        elif args.experiment == 'unsafeoff':
            door_trusted.compare(results[0][1], results[1][1])
        elif args.experiment == 'fp16':
            door_fp16.compare(results[0][1], results[1][1])
        elif args.experiment == 'batch1':
            door_batch1.compare(results[0][1], results[1][1])
        else:
            PAIR['compare'](results[0][1], results[1][1], PAIR['EXPERIMENTS'][args.experiment])
        check_pair(results[0][2], results[1][2])
        print(f'offset/{args.experiment}: graphics-only pair; unstaged bytes', sum(common.pending.values()), flush=True)
        for index, (inventory, record, files) in enumerate(results):
            baseline = IMAGES / BASE / base['image']
            if not baseline.exists():
                baseline = PAIR['DONOR'] / baseline.relative_to(ROOT)
            raw = seal(baseline, files)
            print(record['mode'], sha(raw), len(raw), flush=True)
            if args.pair is not None:
                materialize(tags[index], inventory, template, base, service_doc, files, raw, commit, record)


if __name__ == '__main__':
    main()

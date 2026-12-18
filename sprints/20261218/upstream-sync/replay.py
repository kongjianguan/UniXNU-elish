import argparse
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path[:0] = [str(SCRIPTS / 'upstream'), str(SCRIPTS / 'wsl')]
import macho_sign
import watch
from sources import read_json, sha, sha_bytes

PROFILE = runpy.run_path(str(SCRIPTS / 'upstream/verify-profile.py'))
COMMON = runpy.run_path(str(SCRIPTS / 'elish-hotupdate/common.py'))
METAL = runpy.run_path(str(SCRIPTS / 'wsl/verify-metal.py'))
PAIR = runpy.run_path(str(HERE.parent / 'door-draw/local-pair.py'))
WORK = PAIR['WORK']
checked, check, identity = PROFILE['checked'], PROFILE['check'], PROFILE['identity']
REFERENCE = 'bdcbe3660add00c8df6aa5183efd9a3dc4089b243000982678eb8fcbd677b432'
DIAGNOSTIC = 'win-blank-cache-01'
OLD_BLANK = '4f9af2a20ac5268a086abd48135205d575c7cf36644f2f2a0022af830917c16e'
PAIRS = {
    'nohoist': ('win-draw-offset-03', 'win-draw-nohoist-03'),
    'indexfast': ('win-index-offset-01', 'win-index-fast-01'),
    'noubo': ('win-render-offset-01', 'win-render-noubo-01'),
    'hotorder': ('win-render-offset-01', 'win-render-hotorder-01'),
    'passpack': ('win-pass-offset-01', 'win-pass-pack-02'),
    'sparse': ('win-sparse-offset-01', 'win-sparse-slots-01'),
    'emplace': ('win-place-pack-01', 'win-place-direct-01'),
    'mrt': ('win-mrt-place-01', 'win-mrt-wide-01'),
    'blankcache': ('win-blank-mrt-01', 'win-blank-cache-02'),
    'tablecell': ('win-cell-sparse-01', 'win-cell-table-01'),
}


def reference():
    folder = WORK / 'profile73reuse/readback'
    receipt = read_json(checked(folder, 'build.json', REFERENCE))
    delta = receipt['delta']
    zstd = checked(ROOT, '.local/wsl-tools/zstd', '5e7c73ad12dd7bac38a3aed9d803bf2c8be332e5b660bd394c855b830b30a902')
    files = {}
    for name, digest in receipt['files'].items():
        base = checked(ROOT / delta['base'] / 'readback/NativeAdrenoMetal.bundle', name, delta['base_files'][name])
        if name in delta['patches']:
            patch = checked(folder, name + '.zst', delta['patches'][name])
            files[name] = subprocess.check_output([zstd, '-qdc', '--patch-from=' + str(base), patch])
        else:
            files[name] = base.read_bytes()
        check(sha_bytes(files[name]) == digest, name)
    resources = {1: files['Info.plist'], 3: files['_CodeSignature/CodeResources']}
    main, _ = macho_sign.signature(files['NativeAdrenoMetal'], kind=8, resources=resources)
    driver, _ = macho_sign.signature(files['libvulkan_freedreno.dylib'], kind=6)
    print('reuse', main['cdhash'], driver['cdhash'], flush=True)
    return receipt


def package(folder, receipt, policy):
    check(folder.resolve(strict=True) == folder and all((folder / name).is_file() and not (folder / name).is_symlink()
          for name in ('manifest.json', 'manifest.sig', 'payload.tar.gz')), 'package path')
    component = COMMON['component_policy'](policy, 'metal-bundle')
    root = component['artifact_root']
    modes = {row['path']: row['mode'] for row in component['files']}
    raw = (folder / 'manifest.json').read_bytes()
    signature = (folder / 'manifest.sig').read_bytes()
    owner = policy['owner_key']
    Ed25519PublicKey.from_public_bytes(base64.b64decode(owner['public_key'], validate=True)).verify(signature, raw)
    doc = json.loads(raw)
    check(doc['format'] == 'elish-hotupdate/1' and doc['key_id'] == owner['key_id'] and not doc.get('dependencies') and
          doc['component'] == 'metal-bundle' and doc['version'] == '7.3.0' and doc['artifact_root'] == root,
          'manifest identity')
    expected = [dict(path=root, kind='bundle', **receipt['main']),
                dict(path=root + '/libvulkan_freedreno.dylib', kind='file', **receipt['driver'])]
    check(doc['code_objects'] == expected and doc['identity_sha256'] == COMMON['canonical_identity'](expected),
          'code objects')
    archive = checked(folder, 'payload.tar.gz', doc['archive']['sha256'])
    check(doc['archive']['file'] == archive.name and archive.stat().st_size == doc['archive']['bytes']
          and archive.stat().st_size <= COMMON['MAX_ARCHIVE_BYTES'], 'archive')
    members = {row['path']: row for row in doc['files']}
    check(len(members) == len(doc['files']) and members.keys() == modes.keys() and
          sum(row['bytes'] for row in members.values()) <= COMMON['MAX_ARCHIVE_BYTES'], 'payload inventory')
    with tarfile.open(archive, 'r|gz') as stream:
        for member in stream:
            row = members.pop(member.name, None)
            check(row and member.isreg() and member.size == row['bytes'] and
                  member.mode & 0o7777 == row['mode'] == modes[member.name], 'payload metadata ' + member.name)
            with stream.extractfile(member) as content:
                digest = hashlib.file_digest(content, 'sha256').hexdigest()
            check(digest == row['sha256'] == receipt['files'][member.name.removeprefix(root + '/')], member.name)
    check(not members, 'missing payload files')
    binding = dict(doc, manifest_sha256=sha_bytes(raw), signature_sha256=sha_bytes(signature),
                   archive_sha256=doc['archive']['sha256'], archive_bytes=archive.stat().st_size,
                   files=len(doc['files']), build=doc.get('build'), dependencies=doc.get('dependencies', []))
    check(COMMON['_verify_receipt'](folder, binding) == 'PASS', 'package receipt')
    return binding['archive_sha256']


def receipts():
    labels = {DIAGNOSTIC}
    for control, experiment in PAIRS.values():
        labels.update((control, experiment))
    result = {}
    for label in sorted(labels):
        folder = WORK / label
        check(folder.resolve(strict=True) == folder, label)
        result[label] = read_json(folder / 'build.json')
    for mode, (control, experiment) in PAIRS.items():
        check(result[control]['mode'] == PAIR['BASELINES'].get(mode, 'offset') and result[experiment]['mode'] == mode, mode)
        PAIR['compare'](result[control], result[experiment], PAIR['EXPERIMENTS'][mode])
    return result


def reject_mismatch(records, policy):
    control, experiment = PAIRS['tablecell']
    folder = WORK / experiment / 'offline-package'
    try:
        package(folder, records[control], policy)
    except ValueError as error:
        if str(error) != 'code objects':
            raise
    else:
        raise ValueError('accepted a different build receipt')


def inputs_for(mode, base, patches):
    extra = []
    while mode != 'offset':
        extra.append(PAIR['EXPERIMENTS'][mode])
        mode = PAIR['BASELINES'].get(mode, 'offset')
    return base | {name: sha(ROOT / name) for name in [*patches, *reversed(extra)]}


def verify_inputs(records, ref):
    lock = read_json(checked(ROOT, 'scripts/upstream/graphics.lock.json', PROFILE['LOCK_SHA']))
    base = ref['inputs'] | METAL['indirect_headers']()
    order, turnip, driver_inputs = PROFILE['configuration']('offset')
    patches = [str(path.relative_to(ROOT)) for path in order['metal']]
    products = {name for name in base if name.endswith(('/sources.json', '/result.json'))}
    products.add(str((turnip / PROFILE['graphics'].turnip.name).relative_to(ROOT)))
    check(driver_inputs.items() <= base.items() and len(products) == 3, 'shared products')
    union = {}
    paths = {}
    for label, record in records.items():
        expected = inputs_for(record['mode'], base, patches)
        if label == DIAGNOSTIC:
            name = PAIR['EXPERIMENTS']['blankcache']
            check(record['mode'] == 'blankcache' and record['inputs'][name] == OLD_BLANK, 'diagnostic version')
            current = (ROOT / name).read_bytes()
            before = current.replace(b'__attribute__((visibility("hidden"))) static Workspace &workspace()',
                                     b'static Workspace &workspace()')
            check(sha_bytes(before) == OLD_BLANK and before != current, 'diagnostic delta')
            expected[name] = OLD_BLANK
        else:
            check(all(union.get(name, digest) == digest for name, digest in expected.items()), label)
            union.update(expected)
        check(record['reference'] == ref['files'] and record['inputs'] == expected, label + ' inputs')
        metal = {name: digest for name, digest in expected.items() if name in patches or
                 (name in PAIR['EXPERIMENTS'].values() and name != PAIR['ORDER'])}
        check(metal == record['patches'] and len(set(metal.values())) == len(metal), label + ' patches')
        check(record['sources'].keys() == ref['sources'].keys() and
              {key for key, value in record['sources'].items() if value != ref['sources'][key]} == {'NativeBridgeMetalFrontend.mm'},
              label + ' source delta')
        for path, digest in expected.items():
            paths.setdefault(path, {}).setdefault(digest, []).append(label)
    classes = PROFILE['inventory'](union, lock, products)
    graph = {path: dict(source=classes[path], consumers=versions) for path, versions in paths.items()}
    graph[PAIR['EXPERIMENTS']['blankcache']]['historical'] = {OLD_BLANK: 'diagnostic-only'}
    print('inputs', len(union), dict(Counter(classes.values())), 'versions', sum(map(len, paths.values())),
          'edges', sum(len(labels) for versions in paths.values() for labels in versions.values()),
          'graph', identity(graph), flush=True)
    return union, graph


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--graph', action='store_true', help='在验证成功后向标准输出追加依赖清单和场次指纹')
    args = parser.parse_args()
    records = receipts()
    inputs, graph = verify_inputs(records, reference())
    policy = COMMON['load_policy']()
    reject_mismatch(records, policy)
    rust = read_json(next(ROOT / name for name in inputs if name.endswith('/sources.json')))
    rust_result = read_json(next(ROOT / name for name in inputs if name.endswith('/result.json')))
    turnip_dir, = [(ROOT / name).parent for name in inputs if name.endswith('/libvulkan_freedreno.dylib')]
    driver = read_json(checked(PAIR['DONOR'] / turnip_dir.relative_to(ROOT), 'turnip.json',
                               '9cd582b7da90d84dd37840f1d47c5d1722936565a60dc98a4feb5fa2d2fad3fb'))
    check(driver['inputs'].items() <= inputs.items() and rust['inputs'].items() <= inputs.items(), 'shared inputs')
    hashes = {}
    caches = set()
    sources_by_mode = {}
    for label, record in records.items():
        folder = WORK / label
        bundle = folder / 'NativeAdrenoMetal.bundle'
        check(macho_sign.verify_metal(bundle) == (record['main'], record['driver']), label + ' signature')
        check(record['files'] == {str(path.relative_to(bundle)): sha(path) for path in bundle.rglob('*') if path.is_file()},
              label + ' files')
        gpu = read_json(bundle / 'gpu-build.json')
        PROFILE['verify_cache'](gpu, rust, rust_result, driver, record)
        caches.add(gpu['cache_build'])
        mode = label if label == DIAGNOSTIC else record['mode']
        source = gpu['metal_source_sha256']
        check(sources_by_mode.setdefault(mode, source) == source, mode + ' inconsistent repeat')
        payload = package(folder / 'offline-package', record, policy)
        hashes[label] = [sha(folder / 'build.json'), record['main']['cdhash'], source, payload]
        print(label, len(record['inputs']), len(record['patches']), *hashes[label], flush=True)
    check(len(caches) == 1 and len(set(sources_by_mode.values())) == len(PAIRS) + 2, 'cache isolation')
    inventory = watch.patch_inventory(watch.dependencies(), watch.build_sources())
    check(len(inventory['drift']) == 2 and not inventory['duplicates'], 'historical patch differences')
    subprocess.run(['git', '--no-replace-objects', 'merge-base', '--is-ancestor', PROFILE['HISTORY'], 'HEAD'],
                   cwd=ROOT, check=True)
    for row in inventory['drift']:
        original = subprocess.check_output(['git', '--no-replace-objects', 'show', PROFILE['HISTORY'] + ':' + row['path']], cwd=ROOT)
        check(sha_bytes(original) == row['locked'] and row['current'] == inputs[row['path']], row['path'])
    tracked = {path for path, row in graph.items() if row['source'] == 'tracked'}
    for path in tracked:
        raw = subprocess.check_output(['git', '--no-replace-objects', 'show', 'HEAD:' + path], cwd=ROOT)
        check(sha_bytes(raw) == inputs[path], 'uncommitted input ' + path)
    print('PASS', len(hashes), 'signed packages', len(PAIRS), 'pairs', len(caches), 'shared cache key',
          len(sources_by_mode), 'source identities', identity(hashes))
    if args.graph:
        print(json.dumps(dict(inputs=graph, builds=hashes, pairs=PAIRS, diagnostic=DIAGNOSTIC), sort_keys=True))


if __name__ == '__main__':
    main()

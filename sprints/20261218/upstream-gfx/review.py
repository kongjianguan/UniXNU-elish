import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT / 'sprints/20261215'
sys.path.insert(0, str(ROOT / 'scripts/upstream'))
import sources
from sources import sha, sha_bytes, read_json

PROFILE = runpy.run_path(str(ROOT / 'scripts/upstream/verify-profile.py'))
TOOLS = runpy.run_path(str(HERE.parent / 'door-pass/pass-binary.py'))
disassemble = runpy.run_path(str(HERE.parent / 'door-mrt/mrt-binary.py'))['disassemble']
check, checked = PROFILE['check'], PROFILE['checked']
LABEL = 'win-cell-table-01'
RECEIPT = '1f748336ffa193a159e771ca227f10c81dd3192cbce0a25d15c808de53578505'
HEAD = 'a28c12ee2abee7ad6297c43f54a2629a6c3c33d1'
TRANSLATOR = '2868a1c5a469ece9941a7c93ea940999e08739cd'
TREE = '2ceede4f54707da5afddf7a4af7e460bceabe6a070f31d329724f2b72a1906ef'
PATCHES = {
    87: ('d5aa0a56bd75427da741182ff32c74be81719f02', '8c75b4724787d5aff6b7632480ab82ad5f2841b4903befbfb24847a61521a6c0'),
    88: ('c50c839a17cfb0c6a003210a14772f7d54c27a14', 'bed343d9b754d271d529479ba1d821e4e67220da00cd7c951431e14f694f41b3'),
    89: ('b077ca6e4ea58119f12c3a5ace4075f52132b988', 'a0ba12d65d850318ffeb6a03d119edb357518b06dfdf7745654ff0a2c7bcb2ea'),
    90: ('09429d0bbe306374030c4e6010be85065436d476', 'a21eceb42570c492dc0143c50c3b5ccbb6f6d422b0f7ec0c2ce44ab5cc586ef7'),
}


def fetch(folder, proxy, paths):
    def download(url):
        return subprocess.check_output(['/mnt/c/Windows/System32/curl.exe', '-q', '-fsSL', '--proto', '=https',
                                        '--proxy', proxy, '--max-time', '25', '--max-filesize', '8388608', url])

    for number, (commit, digest) in PATCHES.items():
        metadata = json.loads(download(f'https://api.github.com/repos/UniXNU/AdrenoMetal/pulls/{number}'))
        check(metadata['number'] == number and metadata['head']['sha'] == commit and metadata['base']['sha'] == HEAD,
              f'PR #{number} changed')
        raw = download(f'https://github.com/UniXNU/AdrenoMetal/pull/{number}.diff')
        check(sha_bytes(raw) == digest, f'PR #{number} diff')
        sources.write_tree(folder, {f'{number}.diff': raw})
    tree = json.loads(download(f'https://api.github.com/repos/steelbrain/metal2vulkan/git/trees/{TRANSLATOR}?recursive=1'))
    check(tree['sha'] == TRANSLATOR and not tree['truncated'], 'translator tree')
    blobs = {row['path']: row['sha'] for row in tree['tree'] if row['type'] == 'blob' and row['path'] in paths}
    check_tree(blobs, paths)

    def retrieve(name):
        raw = download(f'https://raw.githubusercontent.com/steelbrain/metal2vulkan/{TRANSLATOR}/{name}')
        check(blob(raw) == blobs[name], name)
        return name, raw

    with ThreadPoolExecutor(max_workers=3) as pool:
        sources.write_tree(folder / 'translator', dict(pool.map(retrieve, paths)))


def blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw, usedforsecurity=False).hexdigest()


def check_tree(blobs, paths):
    rows = sorted(f'{name} {value}' for name, value in blobs.items())
    check(len(rows) == 20 and set(blobs) == set(paths) and sha_bytes('\n'.join(rows).encode()) == TREE, 'translator blobs')


def trial(root, patch, reverse=False):
    args = ['git', 'apply', '--check', '--directory=' + str(root.relative_to(ROOT))]
    if reverse:
        args.append('--reverse')
    result = subprocess.run([*args, patch], cwd=ROOT, text=True, capture_output=True, env={**os.environ, 'LC_ALL': 'C'})
    if not result.returncode:
        return []
    check(result.returncode == 1 and str(root.relative_to(ROOT)) in result.stderr, result.stderr)
    return result.stderr.replace(str(root.relative_to(ROOT)) + '/', '').splitlines()


def compare_sources(stage, inputs, locked, head):
    patches = {number: checked(inputs, f'{number}.diff', digest) for number, (_, digest) in PATCHES.items()}
    targets = {number: sources.patch_targets(path) for number, path in patches.items()}
    paths = set().union(*targets.values())
    for name, archive in [('old', locked), ('head', head)]:
        sources.extract_archive(archive, paths, stage / name)
    reviews = {}
    for number, patch in patches.items():
        check(not trial(stage / 'head', patch), f'upstream drift #{number}')
        reviews[number] = dict(head=PATCHES[number][0], sha256=sha(patch), targets=targets[number],
                               locked_errors=trial(stage / 'old', patch))
    return reviews


def translator_trial(stage, inputs, patch, paths):
    files = {}
    for name in paths:
        path = inputs / 'translator' / name
        check(path.resolve() == path and path.stat().st_size < 1 << 20, name)
        files[name] = path.read_bytes()
    check_tree({name: blob(raw) for name, raw in files.items()}, paths)
    sources.write_tree(stage, files)
    cache = 'crates/metal2vulkan/src/cache/mod.rs'
    version, = re.findall(rb'pub const SEMANTICS_VERSION: u32 = (\d+);', files[cache])
    sources.apply_patch(stage, patch)
    after = sources.collect_hashes(stage, paths)
    check(all(after[name] != sha_bytes(raw) for name, raw in files.items()), 'unchanged translator targets')
    check(b'pub const SEMANTICS_VERSION: u32 = 0x8000_0000 | ' + version + b';' in (stage / cache).read_bytes(),
          'translator cache namespace')
    floor = (stage / 'crates/metal2vulkan-runtime/src/floor.rs').read_text()
    feature = 'feature!(vulkan12.storage_buffer8_bit_access => StorageBuffer8BitAccess)'
    optional = fragment(floor, 'pub(crate) const OPTIONAL:', '\n];')
    check(floor.count(feature) == 1 and feature in optional, 'translator optional storage')
    return dict(commit=TRANSLATOR, files=len(files), semantics=int(version), candidate=int(version) | (1 << 31),
                patched=PROFILE['identity'](after))


def a650_checks(stage):
    root = stage / 'src/freedreno'

    def read(name):
        return ' '.join((root / name).read_text().split())

    devices = fragment(read('common/freedreno_devices.py'), 'GPUId(650),', 'add_gpus([')
    commands = read('vulkan/tu_cmd_buffer.cc')
    depth = ('CHIP == A6XX && cmd->device->physical_device->dev_id.gpu_id == 650 && '
             'zmode == A6XX_EARLY_Z_LATE_Z && depth_format == VK_FORMAT_D32_SFLOAT_S8_UINT && '
             '(stencil_test_enable || fs_kill_fragments)) { zmode = A6XX_LATE_Z;')
    enable = ' = CHIP == A6XX)); tu6_emit_shared_consts_enable<CHIP>(crb, shared_consts_enable);'
    jump = fragment(read('ir3/ir3_legalize.c'), 'unsigned sync = jumps[i]->flags', 'list_delinit(&jumps[i]->node);')
    store = fragment(read('vulkan/tu_clear_blit.cc'), 'store_3d_blit(struct', 'CP_REG_TO_SCRATCH, 1)')
    feedback = fragment(commands, 'tu_CmdBeginTransformFeedbackEXT(VkCommandBuffer', 'CP_REG_RMW, 3)')
    checks = {
        '0002': 'REG_A6XX_TPL1_DBG_ECO_CNTL, 0x01008000]' in devices,
        '0003': 'GRAS_MODE_CNTL(CHIP, (CHIP >= A7XX || phys_dev->dev_id.gpu_id == 650) ? 0x2 : 0)' in commands,
        '0004': depth in commands,
        '0005': depth in commands,
        '0015': '.gfx_shared_const' + enable in read('vulkan/tu_pipeline.cc') and
                '.cs_shared_const' + enable in read('vulkan/tu_shader.cc'),
        '0018': '(IR3_INSTR_SS | IR3_INSTR_SY)' in jump and 'other->flags |= sync;' in jump and
                'ir3_NOP(&build)->flags |= sync;' in jump,
        '0021': 'FD_CACHE_INVALIDATE); tu_cs_emit_wfi(cs);' in store and
                'if (offset) { tu_cs_emit_wfi(cs); tu_cs_emit_pkt7(cs, CP_REG_RMW, 3)' in feedback,
        '0034': ('gras_lrz_cntl.dir_write = cmd->state.lrz.gpu_dir_tracking && '
                 '(cmd->device->physical_device->dev_id.gpu_id != 650 || z_write_enable);') in read('vulkan/tu_lrz.cc'),
    }
    for number, present in checks.items():
        check(present, 'A650 adaptation ' + number)
    return sorted(checks)


def mesa_trial(stage, sequence, component):
    base = OLD / 'upstream-mesa'
    first = read_json(checked(base, 'manifest.json', '9b9f1193b16051e74ede6ea69fb835ffa7d13f48853ca5366840cc7c8fc3f1ec'))
    second = read_json(checked(base, 'a650-focus/manifest.json', '20824b96ea7abcda3fb0967dc82dc76933ee73da1ed1e477d974cce05e38150f'))
    check(first['baseline'] == component['commit'] == second['baseline_commit'], 'Mesa baseline')
    patches = [checked(base, row['file'], row['sha256']) for row in first['patches']]
    patches += [checked(base / 'a650-focus/patches', row['file'], row['sha256']) for row in second['patches']]
    check([path.name[:4] for path in patches] == [f'{index:04d}' for index in range(1, 52)] and len(sequence) == 49,
          'Mesa sequences')
    targets = set(sources.union_targets(sequence))
    candidates = set().union(*(sources.patch_targets(path) for path in patches))
    targets.update(candidates)
    archive = checked(ROOT, component['archive'], component['archive_sha256'])
    _, files = sources.scan_archive(archive, targets, keep=targets)
    control = stage.parent / 'mesa-control'
    sources.write_tree(control, files)
    for patch in patches:
        sources.apply_patch(control, patch)
    baseline = PROFILE['identity'](sources.collect_hashes(control, candidates))
    sources.write_tree(stage, files)
    sources.apply_entries(stage, sequence)
    start = PROFILE['identity'](sources.collect_hashes(stage, sources.union_targets(sequence)))
    check(start == '634fb7e99655a351b581b4b516139bf75aecaf15a80a05ff9e7109ea137634dc', 'Turnip source identity')
    adapted = a650_checks(stage)
    reverse = ['0009', '0020', '0024']
    for patch in patches:
        if patch.name[:4] in reverse:
            check(not trial(stage, patch, reverse=True), 'missing Turnip backport ' + patch.name)
    outcome = {}
    for patch in patches:
        errors = trial(stage, patch)
        if errors:
            number = patch.name[:4]
            check(number in adapted or number in reverse, 'unexpected conflict ' + patch.name)
            status = 'adapted' if number in adapted else 'reverse_matches'
        else:
            sources.apply_patch(stage, patch)
            status = 'applied'
        outcome[patch.name] = dict(status=status, errors=errors, sha256=sha(patch))
    exceptions = [name[:4] for name, row in outcome.items() if row['errors']]
    check(exceptions == sorted(adapted + reverse), 'unexpected Mesa overlap')
    return dict(control=baseline, turnip=start, patched=PROFILE['identity'](sources.collect_hashes(stage, targets)),
                patches=outcome)


def method_table(data, sections, name):
    def pointer(site):
        return struct.unpack_from('<Q', data, site)[0] & ((1 << 36) - 1)

    def string(site):
        return data[site:data.index(b'\0', site)].decode()

    start, end = sections['__objc_classlist']
    owner, = [pointer(site) for site in range(start, end, 8) if string(pointer(pointer(pointer(site) + 32) + 24)) == name]
    table = pointer(pointer(owner + 32) + 32)
    header, count = struct.unpack_from('<II', data, table)
    low, high = sections['__objc_methlist']
    check(header == 0x8000000c and low <= table and table + 8 + count * 12 <= high, name)
    methods = {}
    for site in range(table + 8, table + 8 + 12 * count, 12):
        ref, types, imp = struct.unpack_from('<iii', data, site)
        selector = string(pointer(site + ref))
        check(selector not in methods, selector)
        methods[selector] = (string(site + 4 + types), site + 8 + imp)
    return owner, methods


def abi(constants, device, instructions):
    expected = {'required': 'B16@0:8', 'setRequired:': 'v20@0:8B16', 'supportsPlacementSparse': 'B16@0:8',
                'supportsCounterSampling:': 'B24@0:8Q16', 'newSharedEventWithOptions:': '@24@0:8q16'}
    addresses = {}
    for selector, encoding in expected.items():
        actual, site = (constants if selector in ('required', 'setRequired:') else device)[selector]
        check(encoding == actual, selector)
        addresses[selector] = site
    get = instructions(addresses['required'])
    put = instructions(addresses['setRequired:'])
    check('isRequired' not in constants and get[:2] == put[:2] and get[0].startswith('adrp x8, ') and
          get[1].startswith('ldrsw x8, [x8, ') and get[2:] == ['ldrb w0, [x0, x8]', 'ret'] and
          put[2:] == ['strb w2, [x0, x8]', 'ret'], 'required storage')
    for name in ('supportsPlacementSparse', 'supportsCounterSampling:'):
        check(instructions(addresses[name]) == ['mov w0, #0x0', 'ret'], name)
    return {key: hex(value) for key, value in addresses.items()}


def check_dynamic(code, start, data, stub):
    encoding = data.index(b'B24@0:8q16\0')
    load = f'adrp x3, {encoding & ~4095:#x}'
    offset = f'add x3, x3, #{encoding & 4095:#x}'
    index, = [pos for pos, line in enumerate(code[:-2]) if line == load and code[pos + 1] == offset]
    check(code[index + 2].startswith('b '), 'signed selector jump')
    target = int(code[index + 2][2:], 16)
    jump = (target - start) // 4
    check(4 <= index and target % 4 == 0 and 0 <= jump < len(code) and
          code[index - 4:index - 2] == ['cmp w8, #0x4', f'b.ne {target+8:#x}']
          and code[jump:jump + 2] == ['mov x0, x21', f'bl {stub:#x}'], 'signed selector branch')
    return hex(start + (index - 4) * 4)


def check_forward(code, data, refs, stub):
    page, load, jump = code
    check(page.startswith('adrp x8, ') and load.startswith('ldr x1, [x8, #') and load.endswith(']') and
          jump == f'b {stub:#x}', 'shared event dispatch')
    site = int(page.split()[-1], 16) + int(load.split('#')[-1][:-1], 16)
    check(refs[0] <= site <= refs[1] - 8 and site % 8 == 0, 'shared event selector reference')
    target = struct.unpack_from('<Q', data, site)[0] & ((1 << 36) - 1)
    check(data.startswith(b'newSharedEvent\0', target), 'shared event selector')


def binary_review():
    folder = PROFILE['WORK'] / 'yuanshen' / LABEL
    checked(folder, 'build.json', RECEIPT)
    record, data, ends, stubs, _ = TOOLS['component'](LABEL, 'tablecell')
    binary = folder / 'NativeAdrenoMetal.bundle/NativeAdrenoMetal'

    def dump(option):
        return subprocess.check_output(['llvm-objdump-20', '--macho', option, binary], text=True)

    sections = {name: (int(address, 16), int(address, 16) + int(size, 16)) for name, size, address in
                re.findall(r'\d+ +(__\w+) +([\da-f]+) +([\da-f]+) ', dump('--section-headers'))}
    owner, constants = method_table(data, sections, 'NBFunctionConstant')
    _, device = method_table(data, sections, 'NBDeviceMethods')
    bindings = [line.split() for line in dump('--dyld-info').splitlines() if '__objc_data' in line and ' bind ' in line]
    check(any(int(row[2], 16) == owner + 8 and row[-2:] == ['Metal', '_OBJC_CLASS_$_MTLFunctionConstant']
              for row in bindings), 'MTLFunctionConstant superclass')
    addresses = abi(constants, device, lambda site: disassemble(binary, site, ends[site]))
    event = device['newSharedEventWithOptions:'][1]
    check_forward(disassemble(binary, event, ends[event]), data, sections['__objc_selrefs'], stubs['_objc_msgSend'])
    names = ('_sandbox_check', '_mkdir', '_stat', '_access', '_setenv')
    calls = {stubs[name]: name for name in names}
    matches = []
    for start, end in ends.items():
        if start >= 0x100000:
            continue
        sites = [(site, calls[dest]) for site, dest in TOOLS['calls'](data, start, end).items() if dest in calls]
        if [name for _, name in sites] == [names[0], *names, names[-1]]:
            matches.append((start, sites))
    (cache, sites), = matches
    opening, = [start for start, end in ends.items() if start < cache and cache in TOOLS['calls'](data, start, end).values()
                and stubs['_class_addMethod'] in TOOLS['calls'](data, start, end).values()]
    signed = check_dynamic(disassemble(binary, opening, ends[opening]), opening, data, stubs['_class_addMethod'])
    access = sites[4][0]
    check(disassemble(binary, access - 4, access) == ['mov w1, #0x3'], 'access mask')
    for (site, _), key in zip(sites[-2:], (b'MESA_SHADER_CACHE_DISABLE', b'MESA_SHADER_CACHE_DIR')):
        address = data.index(key + b'\0')
        block = disassemble(binary, site - 20, site)
        check(f'adrp x0, {address & ~4095:#x}' in block and f'add x0, x0, #{address & 4095:#x}' in block and
              block[-1] == 'mov w2, #0x0', 'setenv ' + key.decode())
    return record, dict(methods=addresses, signed=signed, cache=hex(cache), calls=[hex(site) for site, _ in sites])


def fragment(text, start, end):
    first = text.index(start)
    return text[first:text.index(end, first) + len(end)] + '\n'


def host_checks(stage, tree, record, compiled):
    def metal(name):
        return checked(tree / 'metal', name, record['sources'][name]).read_text()

    def rust(name):
        return checked(tree / 'translator', name, compiled[name]).read_text()

    frontend = metal('NativeBridgeMetalFrontend.mm')
    check('configureShaderDiskCache(cache ? cache : "");' in frontend and
          'configureShaderDiskCache(sharedCache);' in metal('NativeTurnipSmoke.h'), 'cache callers')
    check('NMB_ANSWER_FLAG_SIGNED_ARG = 4' in metal('bridge/NativeMetalObjects.h') and
          'static BOOL (*gFamilyAnswer)(id,SEL,NSInteger);' in frontend, 'signed declarations')
    objects = rust('drivers/AdrenoMetal/bridge/NativeMetalObjects.rs')
    for selector in ('supportsFamily:', 'supportsTextureWriteRoundingMode:'):
        check(f'("{selector}", 4)' in objects, selector)
    check(objects.count('constants.get(at as usize)') == 2 and 'constants.iter().nth(at as usize)' not in objects,
          'reflection index')
    library = rust('translator/crates/metal2vulkan-runtime/src/library.rs')
    purge = rust('drivers/AdrenoMetal/bridge/NativeMetalPurge.rs')
    check('constants_dictionary: Arc<OnceLock<Result<Box<[(String, FunctionConstant)]>, Error>>>' in library and
          'object: Option<Arc<T>>' in purge and 'slot.object = Some(Arc::new(made));' in purge, 'placement or cache')
    methods = fragment(purge, 'fn lock<T>', '\n}') + fragment(purge, 'pub enum Live<', '\n}')
    methods += fragment(purge, 'impl<T> std::ops::Deref for Live', '\n}')
    methods += 'impl<T> Cell<T> {\n' + fragment(purge, 'fn live(&self) -> Result<Arc<T>', '\n    }')
    methods += fragment(purge, 'fn peek(&self) -> Option<Arc<T>>', '\n    }') + '}\n'
    methods += 'impl Function {\n' + fragment(library, 'pub fn function_constants_slice(', '\n    }') + '}\n'
    (stage / 'methods.rs').write_text(methods)
    shutil.copyfile(HERE / 'reflection.rs', stage / 'reflection.rs')
    cache = fragment(metal('SharedShaderCache.h'), 'inline void configureShaderDiskCache(', '\n}')
    (stage / 'cache-method.h').write_text(cache)
    rustc = Path.home() / '.rustup/toolchains/1.100.0-x86_64-unknown-linux-gnu/bin/rustc'
    subprocess.run([rustc, '--edition=2024', '-O', '-Dwarnings', 'reflection.rs'], cwd=stage, check=True)
    subprocess.run(['clang++-20', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-I.', HERE / 'cache.cpp',
                    '-o', 'cache'], cwd=stage, check=True)
    return [subprocess.check_output([stage / name], cwd=stage, text=True).strip() for name in ('reflection', 'cache')]


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--donor', required=True, type=Path)
    parser.add_argument('--head-archive', type=Path, required=True)
    parser.add_argument('--audit', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--inputs', type=Path)
    mode.add_argument('--fetch-proxy')
    args = parser.parse_args()
    donor = args.donor.resolve(strict=True)
    lock = read_json(checked(ROOT, 'scripts/upstream/graphics.lock.json', PROFILE['LOCK_SHA']))
    metal = lock['sources']['adrenometal']
    locked = checked(donor, metal['archive'], metal['archive_sha256'])
    head = args.head_archive.resolve(strict=True)
    check(sha(head) == 'd47d7b1f517d0d4d3f5c0204fc8265fcebb51a5cd655d7183654c12a6f5ebe7a', 'head archive')
    patch = checked(OLD, 'upstream-translator/translator-upgrade.patch',
                    '2053df44548e5c586b9782b973d53494164ad2f328f39606278e0e2aee3fb729')
    paths = sources.patch_targets(patch)
    record, binary = binary_review()
    order, _, _ = PROFILE['configuration'](record['mode'])
    manifest, = [name for name in record['inputs'] if name.endswith('/sources.json')]
    rust = read_json(checked(ROOT, manifest, record['inputs'][manifest]))
    sequence = PROFILE['verify_order'](order, record, rust)['turnip']
    with PROFILE['reservation'](donor) as (stage, budget):
        inputs = args.inputs.resolve(strict=True) if args.inputs else stage / 'inputs'
        if not args.inputs:
            fetch(inputs, args.fetch_proxy, paths)
        reviews = compare_sources(stage, inputs, locked, head)
        print('locked conflicts:', [key for key, row in reviews.items() if row['locked_errors']], flush=True)
        host = host_checks(stage, args.audit.resolve(strict=True) / 'current', record, rust['compiled_sources'])
        print(host, flush=True)
        translator = translator_trial(stage / 'translator', inputs, patch, paths)
        print('translator:', translator, flush=True)
        mesa = mesa_trial(stage / 'mesa', sequence, lock['sources']['mesa'])
        print('Mesa exceptions:', {name: row['status'] for name, row in mesa['patches'].items() if row['errors']})
        check(set(reviews) == {87, 88, 89, 90}, 'priority PR count')
        report = dict(prs=reviews, binary=binary, host=host, translator=translator, mesa=mesa, budget=budget,
                      receipt=RECEIPT, priority_pr_reviews=len(reviews), device_measured=False)
        sources.save_json(stage / 'review.json', report)
        print('review:', sha(stage / 'review.json'))


if __name__ == '__main__':
    main()

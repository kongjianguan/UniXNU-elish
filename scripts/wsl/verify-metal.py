import argparse
import gzip
import hashlib
import json
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile

from macho_sign import ROOT, require, sign, verify_metal

BRIDGE = ROOT / 'drivers/AdrenoMetal/bridge'
sys.path.insert(0, str(BRIDGE))
import door_profile
import memory_source
import metal_bundle as metal

BASE_IR3 = b'noearlypreamble'
TEST_IR3 = BASE_IR3 + b',nopreamble'
IR3_FLAGS = {'nohoist': TEST_IR3, 'noubo': BASE_IR3 + b',nouboopt'}
ORDER = BRIDGE / 'render-hot.order'


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def vulkan_headers():
    include = metal.base / 'include'
    paths = [include / 'vulkan/vulkan_core.h', include / 'vulkan/vk_platform.h',
             *(include / 'vk_video').glob('*.h')]
    require(all(path.resolve() == path and path.is_file() for path in paths), 'Vulkan headers')
    headers = {str(path.relative_to(include)): metal.digest(path) for path in paths}
    fingerprint = hashlib.sha256(json.dumps(headers, sort_keys=True).encode()).hexdigest()
    require(fingerprint == 'f9c74da449ce8945365d4a1385328e6bf92e73580fdaed6b6b1216ce8fc99934',
            'KhronosGroup/Vulkan-Headers v1.4.363')
    return {str(include.relative_to(ROOT) / name): digest for name, digest in headers.items()}


def indirect_headers():
    headers = vulkan_headers()
    locked = json.loads((ROOT / 'scripts/upstream/graphics.lock.json').read_bytes())['sources']['adrenometal']['files']
    for name in ('FrontendChecks.h', 'NativeMetalBridge.h'):
        headers[str(metal.header.parent.relative_to(ROOT) / name)] = locked['bridge/' + name]
    gop = metal.base.relative_to(ROOT) / 'drivers/GopFramebuffer'
    headers[str(gop / 'NativeGOPWire.h')] = 'c2dc30e003045211fb6107ad783f750ce41ca1906738a1c899e7dc7b980829d0'
    headers[str(gop / 'NativeHalfCodes.h')] = 'a7271b437deb79b1c5e2fc59e6d06a70ba07edca7155ba408222de978c48dcef'
    for name, expected in headers.items():
        path = ROOT / name
        require(path.resolve() == path and metal.digest(path) == expected, name)
    return headers


def check_dependencies(deps, work, sources, inputs, memory_files):
    paths = shlex.split(deps.read_text().replace('\\\n', ' ').split(':', 1)[1])
    require(paths, 'empty compiler dependencies')
    for name in paths:
        path = Path(name).resolve(strict=True)
        if path in memory_files:
            expected = memory_files[path]
        elif path.is_relative_to(work):
            expected = sources.get(str(path.relative_to(work)))
        else:
            expected = inputs.get(str(path.relative_to(ROOT)))
        require(expected and metal.digest(path) == expected, 'unrecorded compiler input ' + name)


def restore(work):
    reference = ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback'
    raw = (reference / 'build.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == 'bdcbe3660add00c8df6aa5183efd9a3dc4089b243000982678eb8fcbd677b432',
            'reuse receipt')
    receipt = json.loads(raw)
    for name, expected in receipt['inputs'].items():
        path = ROOT / name
        require(path.resolve() == path and path.is_relative_to(ROOT) and metal.digest(path) == expected, name)
    folder = work / 'reference' / metal.original.name
    folder.mkdir(parents=True)
    delta = receipt['delta']
    for name, expected in receipt['files'].items():
        dest = folder / name
        require(dest.resolve() == dest and dest.is_relative_to(folder), name)
        dest.parent.mkdir(exist_ok=True)
        base = ROOT / delta['base'] / 'readback' / folder.name / name
        require(metal.digest(base) == delta['base_files'][name], name)
        if name in delta['patches']:
            patch = reference / (name + '.zst')
            require(metal.digest(patch) == delta['patches'][name], name)
            run('zstd', '-q', '-d', '--patch-from=' + str(base), patch, '-o', dest)
        else:
            shutil.copyfile(base, dest)
        require(metal.digest(dest) == expected, name)
    require(metal.digest(folder / 'NativeAdrenoMetal') == '8a1865132019f66071f9fe91f0b63b414dbd503dfb5eace489deebdbfa4a2589', 'reuse base')
    verify_metal(folder)
    return receipt, folder


def prepare_sources(work, mode, reference):
    _, patches = door_profile.configure('offset' if mode == 'hotorder' else mode)
    source = metal.base / 'drivers/AdrenoMetal'
    (work / 'bridge').mkdir()
    shutil.copyfile(metal.header, work / 'bridge' / metal.header.name)
    for path in [metal.plugin, metal.frontend, *source.glob('*.h')]:
        shutil.copyfile(path, work / path.name)
    changes = [metal.cache_patch, metal.drawable_patch, BRIDGE / 'metal-adreno-upstream.patch', *patches]
    frontend = work / metal.frontend.name
    experiments = {BRIDGE / f'metal-render-{name}.patch': flags for name, flags in IR3_FLAGS.items()}
    require([experiments[path] for path in changes if path in experiments] ==
            ([IR3_FLAGS[mode]] if mode in IR3_FLAGS else []) and
            (changes[-1] in experiments) == (mode in IR3_FLAGS), 'IR3 patch order')
    require((changes[-1].name == 'metal-render-indexfast.patch') == (mode == 'indexfast'), 'index patch order')
    stages = ('passpack', 'emplace', 'mrt', 'blankcache')
    snapshots = [f'metal-render-{stage}.patch' for stage in stages]
    expected = snapshots[:stages.index(mode) + 1] if mode in stages else []
    require([path.name for path in changes if path.name in snapshots] == expected, 'pass snapshot stages')
    if expected:
        require([path.name for path in changes[-len(expected)-1:]] == ['metal-render-offset.patch', *expected],
                'pass snapshot order')
    bindings = ['metal-render-sparse.patch', 'metal-render-tablecell.patch']
    selected = bindings if mode == 'tablecell' else bindings[:1] if mode == 'sparse' else []
    require([path.name for path in changes if path.name in bindings] == selected, 'unexpected binding experiment')
    if selected:
        require([path.name for path in changes[-len(selected)-1:]] == ['metal-render-offset.patch', *selected],
                'sparse binding order')
    for patch in changes:
        if patch.name == 'metal-render-offset.patch':
            require(metal.digest(frontend) == reference['sources'][metal.frontend.name], 'reuse source')
        if patch in experiments:
            control = frontend.read_bytes()
            require(control.count(BASE_IR3) == 1, 'IR3 control')
        run('git', 'apply', '--directory=' + str(work.relative_to(ROOT)), patch, cwd=ROOT)
        if patch in experiments:
            require(frontend.read_bytes() == control.replace(BASE_IR3, experiments[patch]), 'IR3 source delta')
    return changes


def render_layout(binary, ordered, crate=None):
    names = ORDER.read_text().splitlines()
    if crate is not None:
        require(not ordered and metal.digest(ORDER) == '057d626267e87427db2676c3f5ead7c91ce04a93a138677e8d030e5097d08757',
                'unexpected render order reference')
        names = [name.replace('Cs7FVnaARXApz_', crate) for name in names]
    require(len(set(names)) == len(names) == 8, 'render order inventory')
    symbols = subprocess.check_output(['llvm-nm-20', '-n', binary], text=True)
    positions = {}
    for line in symbols.splitlines():
        if line[16:19] in (' t ', ' T ') and line[19:] in names:
            require(line[19:] not in positions, 'ambiguous render symbol')
            positions[line[19:]] = int(line[:16], 16)
    require(positions.keys() == set(names), 'missing render symbol')
    starts = subprocess.check_output(['llvm-objdump-20', '--macho', '--function-starts', binary], text=True)
    boundaries = [int(line, 16) for line in starts.splitlines()[1:]]
    layout = {name: [positions[name], boundaries[boundaries.index(positions[name]) + 1] - positions[name]]
              for name in names}
    if ordered:
        blocks = list(layout.values())
        require(all(start + size == following[0] for (start, size), following in zip(blocks, blocks[1:])),
                'linker did not form a contiguous render cluster')
    return layout


def compile_metal(work, mode, output, slotmask_pair=False, trusted_pair=False, fp16_pair=False, batch1_pair=False, gpuv1_pair=False, cpuv2_pair=False, gpuv2_pair=False, gpuv3_pair=False, gpuv4_pair=False, cpuv3_pair=False):
    require(sum(bool(flag) for flag in (slotmask_pair, trusted_pair, fp16_pair, batch1_pair, gpuv1_pair, cpuv2_pair, gpuv2_pair, gpuv3_pair, gpuv4_pair, cpuv3_pair)) <= 1, 'only one native Rust pair')
    require(mode != 'slotmask' or slotmask_pair, 'slotmask requires native Rust pair')
    require(mode != 'unsafeoff' or trusted_pair, 'unsafeoff requires native Rust pair')
    require(mode != 'fp16' or fp16_pair, 'fp16 requires native Rust pair')
    require(mode != 'batch1' or batch1_pair, 'batch1 requires native Rust pair')
    require(mode != 'gpuv1' or gpuv1_pair, 'gpuv1 requires native Rust pair')
    require(mode != 'cpuv2' or cpuv2_pair, 'cpuv2 requires native Rust pair')
    require(mode != 'gpuv2' or gpuv2_pair, 'gpuv2 requires native Rust pair')
    require(mode != 'gpuv3' or gpuv3_pair, 'gpuv3 requires native Rust pair')
    require(mode != 'gpuv4' or gpuv4_pair, 'gpuv4 requires native Rust pair')
    require(mode != 'cpuv3' or cpuv3_pair, 'cpuv3 requires native Rust pair')
    reference, base = restore(work)
    changes = prepare_sources(work, mode, reference)
    source = metal.base / 'drivers/AdrenoMetal'
    pm4 = metal.base / 'kits/AdrenoPM4'
    memory, memory_options = memory_source.prepare(work)
    sources = {str(path.relative_to(work)): metal.digest(path) for path in work.rglob('*')
               if path.suffix in ('.h', '.mm') and path.is_file()}
    require(sources.keys() == reference['sources'].keys(), 'source inventory')
    changed = {name for name in sources if sources[name] != reference['sources'][name]}
    require(changed == (set() if mode == 'reuse' else {metal.frontend.name}), 'frontend source delta')
    inputs = dict(reference['inputs'])
    inputs.update(indirect_headers())
    inputs.update({str(path.relative_to(ROOT)): metal.digest(path) for path in changes})
    if slotmask_pair:
        from door_slotmask import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif trusted_pair:
        from door_trusted import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif fp16_pair:
        from door_fp16 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif batch1_pair:
        from door_batch1 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif gpuv1_pair:
        from door_gpu_v1 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif cpuv2_pair:
        from door_cpuv2 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif gpuv2_pair:
        from door_gpuv2 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif gpuv3_pair:
        from door_gpuv3 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif gpuv4_pair:
        from door_gpuv4 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    elif cpuv3_pair:
        from door_cpuv3 import CRATES, bind_rust
        native, result = bind_rust(inputs, mode, door_profile.rust_bridge.patches)
    link_options = []
    if mode == 'hotorder':
        inputs[str(ORDER.relative_to(ROOT))] = metal.digest(ORDER)
        link_options = ['-order_file', ORDER]
    identity = hashlib.sha256(json.dumps([sources, inputs], sort_keys=True).encode()).hexdigest()
    flags = ['-target', 'arm64-apple-ios17.0', '-isysroot', metal.sdk, '-O2', '-Wall', '-Wextra', '-Werror',
             '-fstack-protector-strong', f'-ffile-prefix-map={work}=AdrenoMetal']
    include = [metal.header.parents[1], source, source.parent / 'Adreno740', pm4, metal.base / 'include',
               ROOT / 'scripts/wsl/performance', BRIDGE]
    objc = ['-std=c++17', '-fobjc-arc', '-Wno-deprecated-declarations',
            '-DMTLMathModeSafe=0', '-DMTLMathModeRelaxed=1', '-DMTLMathModeFast=2',
            '-DMTLMathFloatingPointFunctionsFast=0', '-DMTLMathFloatingPointFunctionsPrecise=1',
            f'-DNATIVE_METAL_BUILD_ID="{identity}"', *['-I' + str(path) for path in include]]
    objects = []
    memory_files = {path: metal.digest(path) for path in memory.parent.rglob('*') if path.is_file()}
    units = [(work / metal.frontend.name, 'clang++-20', objc), (work / metal.plugin.name, 'clang++-20', objc),
             (pm4 / 'AdrenoPM4.c', 'clang-20', []), (memory, 'clang-20', memory_options)]
    for unit, compiler, options in units:
        obj = work / (unit.stem + '.o')
        deps = obj.with_suffix('.d')
        run(compiler, *flags, *options, '-MMD', '-MF', deps, '-c', unit, '-o', obj)
        check_dependencies(deps, work, sources, inputs, memory_files)
        if unit.suffix == '.mm':
            require(b'_objc_msgSend$' not in subprocess.check_output(['llvm-nm-20', '-u', obj]), 'selector stubs')
        objects.append(obj)
    metadata = json.loads((base / 'gpu-build.json').read_bytes())
    require(metadata['metal_patch_sha256'] == metal.digest(metal.drawable_patch), 'drawable patch')
    archive = work / 'libadreno_metal_bridge.a'
    if slotmask_pair or trusted_pair or fp16_pair or batch1_pair or gpuv1_pair or cpuv2_pair or gpuv2_pair or gpuv3_pair or gpuv4_pair or cpuv3_pair:
        archive = native
        key = result['key']
        metadata.update(runtime=key[:32], component=key[:40], bridge_component=key[:40],
                        cache_build=key[:32] + '-' + metadata['turnip_uuid'], rust_bridge_sha256=result['sha256'])
    else:
        compressed = door_profile.remote_rust.remote / 'elish-rust-3f789dc633b279cc' / (archive.name + '.gz')
        require(metal.digest(compressed) == '1dc3a1bf5c21c2803de04a5b61e054aacf29c6a731b65fb1425fec0b38e6afe6', 'Rust archive')
        with gzip.open(compressed) as stream, archive.open('xb') as dest:
            shutil.copyfileobj(stream, dest)
    require(metal.digest(archive) == metadata['rust_bridge_sha256'], 'Rust library')
    bundle = work / base.name
    bundle.mkdir()
    for name in ('Info.plist', 'libvulkan_freedreno.dylib'):
        shutil.copy2(base / name, bundle / name)
    metadata['metal_source_sha256'] = identity
    (bundle / 'gpu-build.json').write_text(json.dumps(metadata, indent=2) + '\n')
    binary = bundle / 'NativeAdrenoMetal'
    frameworks = ['Foundation', 'Metal', 'IOSurface', 'CoreGraphics']
    run('ld64.lld-20', '-arch', 'arm64', '-platform_version', 'ios', '17.0', '17.5', '-syslibroot', metal.sdk,
        '-bundle', '-no_adhoc_codesign', '-dead_strip', *link_options, '-o', binary, *objects, archive,
        *[arg for name in frameworks for arg in ('-framework', name)], '-lc++', '-lSystem', '-lobjc')
    if slotmask_pair or trusted_pair or fp16_pair or batch1_pair or gpuv1_pair or cpuv2_pair or gpuv2_pair or gpuv3_pair or gpuv4_pair or cpuv3_pair:
        layout = render_layout(binary, False, CRATES[mode])
    else:
        layout = render_layout(binary, mode == 'hotorder') if mode in ('offset', 'hotorder', 'noubo') else None
    run('llvm-strip-20', '-x', binary)
    raw = binary.read_bytes()
    for marker in (b'tu_darwin_turn_plane_region', metadata['runtime'].encode(), b'BanGDream', b'NativeAdrenoMetal CB dump'):
        require(marker in raw, str(marker))
    require(b'rgb_nonzero' not in raw and (b'detail offset moves=' in raw) == (mode != 'reuse'), 'instrumentation')
    require((b'detail indexed compact=' in raw) == (mode == 'indexfast'), 'index instrumentation')
    require((b'detail passPack packed=' in raw) == (mode in ('passpack', 'emplace', 'mrt', 'blankcache')), 'pass snapshot instrumentation')
    require((b'fallback=%llu inplace=1' in raw) == (mode in ('emplace', 'mrt', 'blankcache')), 'in-place pass instrumentation')
    require((b'inplace=1 dual=%llu triple=%llu' in raw) == (mode in ('mrt', 'blankcache')), 'MRT instrumentation')
    require((b'triple=%llu filled=%llu kept=%llu' in raw) == (mode == 'blankcache'), 'blank slot instrumentation')
    if mode in ('blankcache', 'tablecell'):
        exports = subprocess.check_output(['llvm-objdump-20', '--macho', '--exports-trie', binary])
        private = b'NBPassPrefix' if mode == 'blankcache' else b'NBRenderBindings'
        require(private not in exports, 'workspace must stay private to the bundle')
    require((b'detail sparse tables=' in raw) == (mode in ('sparse', 'tablecell')), 'sparse binding instrumentation')
    require((b'slots=%llu cell=%llu' in raw) == (mode == 'tablecell'), 'binding cell instrumentation')
    expected = IR3_FLAGS.get(mode, BASE_IR3)
    require(raw.count(BASE_IR3) == raw.count(expected + b'\0') == 1, 'IR3 frontend flags')
    driver_bytes = (bundle / 'libvulkan_freedreno.dylib').read_bytes()
    for option in [b'IR3_SHADER_DEBUG', *expected.split(b',')]:
        require(b'\0' + option + b'\0' in driver_bytes, 'IR3 option ' + option.decode())
    resources = bundle / '_CodeSignature/CodeResources'
    resources.parent.mkdir()
    sealed = plistlib.loads((base / '_CodeSignature/CodeResources').read_bytes())
    for name in sealed['files']:
        sealed['files'][name] = hashlib.sha1((bundle / name).read_bytes()).digest()
    for name in sealed['files2']:
        sealed['files2'][name] = {'hash2': hashlib.sha256((bundle / name).read_bytes()).digest()}
    resources.write_bytes(plistlib.dumps(sealed))
    sign(binary, 'org.blu-sharky.NativeAdrenoMetal', '--info-plist-file', bundle / 'Info.plist',
         '--code-resources-file', resources)
    main, driver = verify_metal(bundle)
    require(metal.digest(archive) == metadata['rust_bridge_sha256'], 'Rust library changed during linking')
    report = dict(mode=mode, main=main, driver=driver, sources=sources, inputs=inputs, files={name: metal.digest(bundle / name)
                  for name in reference['files']}, patches={str(path.relative_to(ROOT)): metal.digest(path) for path in changes},
                  rust=metal.digest(archive), reference=reference['files'],
                  compiler=subprocess.check_output(['clang++-20', '--version'], text=True).splitlines()[0])
    if layout:
        report['layout'] = layout
    output.mkdir()
    bundle.rename(output / bundle.name)
    require(verify_metal(output / bundle.name) == (main, driver), 'Metal readback')
    (output / 'build.json').write_text(json.dumps(report, sort_keys=True, indent=2) + '\n')
    print(mode, len(changes), 'patches', report['files']['NativeAdrenoMetal'], main, driver)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('reuse', 'offset', 'nohoist', 'indexfast', 'noubo', 'hotorder',
                                         'passpack', 'sparse', 'emplace', 'mrt', 'blankcache', 'tablecell', 'slotmask',
                                         'unsafeoff', 'fp16', 'batch1', 'gpuv1', 'cpuv2', 'gpuv2', 'gpuv3', 'gpuv4', 'cpuv3'))
    parser.add_argument('label')
    parser.add_argument('--slotmask-pair', action='store_true')
    parser.add_argument('--trusted-pair', action='store_true')
    parser.add_argument('--fp16-pair', action='store_true')
    parser.add_argument('--batch1-pair', action='store_true')
    parser.add_argument('--gpuv1-pair', action='store_true')
    parser.add_argument('--cpuv2-pair', action='store_true')
    parser.add_argument('--gpuv2-pair', action='store_true')
    parser.add_argument('--gpuv3-pair', action='store_true')
    parser.add_argument('--gpuv4-pair', action='store_true')
    parser.add_argument('--cpuv3-pair', action='store_true')
    args = parser.parse_args()
    folder = ROOT / '.local/gfx-work/yuanshen'
    target = folder / args.label
    require(target.resolve() == target and target.parent == folder and not target.exists(), 'fresh output')
    with door_profile.reserve(512), tempfile.TemporaryDirectory(dir=folder) as temp:
        compile_metal(Path(temp), args.mode, target, args.slotmask_pair, args.trusted_pair, args.fp16_pair, args.batch1_pair, args.gpuv1_pair, args.cpuv2_pair, args.gpuv2_pair, args.gpuv3_pair, args.gpuv4_pair, args.cpuv3_pair)

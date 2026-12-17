import argparse
import gzip
import hashlib
import json
from pathlib import Path
import plistlib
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


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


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
    _, patches = door_profile.configure(mode)
    source = metal.base / 'drivers/AdrenoMetal'
    (work / 'bridge').mkdir()
    shutil.copyfile(metal.header, work / 'bridge' / metal.header.name)
    for path in [metal.plugin, metal.frontend, *source.glob('*.h')]:
        shutil.copyfile(path, work / path.name)
    changes = [metal.cache_patch, metal.drawable_patch, BRIDGE / 'metal-adreno-upstream.patch', *patches]
    for patch in changes:
        if patch.name == 'metal-render-offset.patch':
            require(metal.digest(work / metal.frontend.name) == reference['sources'][metal.frontend.name], 'reuse source')
        run('git', 'apply', '--directory=' + str(work.relative_to(ROOT)), patch, cwd=ROOT)
    return changes


def compile_metal(work, mode, output):
    reference, base = restore(work)
    changes = prepare_sources(work, mode, reference)
    source = metal.base / 'drivers/AdrenoMetal'
    pm4 = metal.base / 'kits/AdrenoPM4'
    memory, options = memory_source.prepare(work)
    sources = {str(path.relative_to(work)): metal.digest(path) for path in work.rglob('*')
               if path.suffix in ('.h', '.mm') and path.is_file()}
    require(sources.keys() == reference['sources'].keys(), 'source inventory')
    changed = {name for name in sources if sources[name] != reference['sources'][name]}
    require(changed == ({metal.frontend.name} if mode == 'offset' else set()), 'frontend source delta')
    inputs = dict(reference['inputs'])
    inputs.update({str(path.relative_to(ROOT)): metal.digest(path) for path in changes})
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
    for unit in [metal.frontend, metal.plugin]:
        obj = work / (unit.stem + '.o')
        run('clang++-20', *flags, *objc, '-c', work / unit.name, '-o', obj)
        require(b'_objc_msgSend$' not in subprocess.check_output(['llvm-nm-20', '-u', obj]), 'selector stubs')
        objects.append(obj)
    for unit, extra in [(pm4 / 'AdrenoPM4.c', []), (memory, options)]:
        obj = work / (unit.stem + '.o')
        run('clang-20', *flags, *extra, '-c', unit, '-o', obj)
        objects.append(obj)
    metadata = json.loads((base / 'gpu-build.json').read_bytes())
    require(metadata['metal_patch_sha256'] == metal.digest(metal.drawable_patch), 'drawable patch')
    archive = work / 'libadreno_metal_bridge.a'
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
        '-bundle', '-no_adhoc_codesign', '-dead_strip', '-o', binary, *objects, archive,
        *[arg for name in frameworks for arg in ('-framework', name)], '-lc++', '-lSystem', '-lobjc')
    run('llvm-strip-20', '-x', binary)
    raw = binary.read_bytes()
    for marker in (b'tu_darwin_turn_plane_region', metadata['runtime'].encode(), b'BanGDream', b'NativeAdrenoMetal CB dump'):
        require(marker in raw, str(marker))
    require(b'rgb_nonzero' not in raw and (b'detail offset moves=' in raw) == (mode == 'offset'), 'instrumentation')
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
    report = dict(mode=mode, main=main, driver=driver, sources=sources, inputs=inputs, files={name: metal.digest(bundle / name)
                  for name in reference['files']}, patches={str(path.relative_to(ROOT)): metal.digest(path) for path in changes},
                  rust=metal.digest(archive), reference=reference['files'],
                  compiler=subprocess.check_output(['clang++-20', '--version'], text=True).splitlines()[0])
    output.mkdir()
    bundle.rename(output / bundle.name)
    require(verify_metal(output / bundle.name) == (main, driver), 'Metal readback')
    (output / 'build.json').write_text(json.dumps(report, sort_keys=True, indent=2) + '\n')
    print(mode, len(changes), 'patches', report['files']['NativeAdrenoMetal'], main, driver)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('reuse', 'offset'))
    parser.add_argument('label')
    args = parser.parse_args()
    folder = ROOT / '.local/gfx-work/yuanshen'
    target = folder / args.label
    require(target.resolve() == target and target.parent == folder and not target.exists(), 'fresh output')
    with door_profile.reserve(512), tempfile.TemporaryDirectory(dir=folder) as temp:
        compile_metal(Path(temp), args.mode, target)

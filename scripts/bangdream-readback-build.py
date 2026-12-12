import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
local = root / '.local'
display = local / 'elish-display'
cache = display / 'mac-night-cache'
sprint = display / 'sprint-20261130'
base = sprint / 'hil-run8/metal-input'
bridge = cache / 'run43-bridge-work'
archive = bridge / 'target/aarch64-apple-ios/release/libadreno_metal_bridge.a'
header = bridge / 'drivers/AdrenoMetal/bridge/NativeMetalObjects.h'
frontend = cache / 'run34-safari-single-sync/sources/NativeBridgeMetalFrontend.mm'
plugin = sprint / 'hil-run26-gfx-wifi/work/metal/drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm'
patch = root / 'scripts/wsl/patches/elish-metal-readback.patch'
cache_patch = root / 'sprints/20261130/hil-run44-os-stability-perf/patches/metal-sandbox-shader-cache.patch'
original = local / 'run45-work/signed/NativeAdrenoMetal.bundle'
sdk, = (display / 'mac-gpu-addon/sdks').glob('*.sdk')
parser = argparse.ArgumentParser()
parser.add_argument('output', type=Path)
mode = parser.add_mutually_exclusive_group()
mode.add_argument('--surface-store', action='store_true')
mode.add_argument('--drawable-store', action='store_true')
args = parser.parse_args()
if args.drawable_store:
    patch = root / 'scripts/wsl/patches/elish-metal-drawable-store.patch'
store_patch = root / 'scripts/wsl/patches/elish-metal-surface-store.patch'
out = args.output.resolve() / 'readback'
out.mkdir(parents=True, exist_ok=True)
os.environ['TMPDIR'] = str(out)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    subprocess.run(args, check=True)


for path, sha in [(frontend, 'a444fe76c57a1cbbdb97d94cf4494226a71a23e34157829563e36b505c0eb8b4'),
                  (plugin, '79481253f8be73a0cd6f1441fd2fee5027de1fe0eae72d0bb3866000cc622624'),
                  (cache_patch, '5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9'),
                  (archive, 'ee8d4e3a73ff5cb231b182debeb80540a618b111f4aeb0cd5fd095703f861b91'),
                  (header, '93e6c6ff329edb2084cd1943955fdfbe9a3045d9b7b30933db5d7e448e927e83'),
                  (original / 'gpu-build.json', '0919b8d8b6dd4a27852ab29f03a239923cbbee99fb1da54e763ad1f3859a0baa')]:
    if digest(path) != sha:
        raise ValueError(path)
run('codesign', '--verify', '--strict', original)
with tempfile.TemporaryDirectory(dir=out) as folder:
    work = Path(folder)
    bundle = work / original.name
    bundle.mkdir()
    for name in ('Info.plist', 'libvulkan_freedreno.dylib'):
        shutil.copyfile(original / name, bundle / name)
    for source, change in [(plugin, cache_patch), (frontend, patch)]:
        shutil.copyfile(source, work / source.name)
        run('patch', '-f', '-p1', '-F0', '-d', work, '-i', change)
    if args.surface_store:
        run('patch', '-f', '-p1', '-F0', '-d', work, '-i', store_patch)
    pm4 = base / 'kits/AdrenoPM4'
    includes = [header.parents[1], base / 'drivers/AdrenoMetal', base / 'drivers/Adreno740', pm4, base / 'include']
    inputs = [Path(__file__).resolve(), frontend, plugin, cache_patch, patch, archive, header, pm4 / 'AdrenoPM4.c']
    if args.surface_store:
        inputs.append(store_patch)
    for directory in includes[1:]:
        inputs.extend(sorted(directory.glob('*.h')))
    hashes = {str(p.relative_to(root)): digest(p) for p in inputs}
    sources = {p.name: digest(p) for p in work.glob('*.mm')}
    metadata = json.loads((original / 'gpu-build.json').read_text())
    metadata['metal_source_sha256'] = hashlib.sha256(json.dumps([sources, hashes], sort_keys=True).encode()).hexdigest()
    metadata['metal_patch_sha256'] = digest(store_patch if args.surface_store else patch)
    (bundle / 'gpu-build.json').write_text(json.dumps(metadata, indent=2) + '\n')
    flags = ['-target', 'arm64-apple-ios17.0', '-isysroot', sdk, '-O2', '-Wall', '-Wextra', '-Werror',
             '-fstack-protector-strong']
    obj = work / 'pm4.o'
    run('clang', *flags, '-c', pm4 / 'AdrenoPM4.c', '-o', obj)
    executable = bundle / 'NativeAdrenoMetal'
    run('clang++', *flags, f'-ffile-prefix-map={work}=AdrenoMetal', '-std=c++17', '-fobjc-arc', '-Wno-deprecated-declarations', '-bundle',
        '-DMTLMathModeSafe=0', '-DMTLMathModeRelaxed=1', '-DMTLMathModeFast=2',
        '-DMTLMathFloatingPointFunctionsFast=0', '-DMTLMathFloatingPointFunctionsPrecise=1',
        f'-DNATIVE_METAL_BUILD_ID="{metadata["metal_source_sha256"]}"', *['-I' + str(p) for p in includes],
        work / plugin.name, work / frontend.name, obj, archive, '-framework', 'Foundation', '-framework', 'Metal',
        '-framework', 'IOSurface', '-Wl,-dead_strip', '-o', executable)
    run('strip', '-x', executable)
    run('codesign', '--force', '-s', '-', '--identifier', 'org.blu-sharky.NativeAdrenoMetal', '--pagesize', '4096', bundle)
    run('codesign', '--verify', '--strict', bundle)
    data = executable.read_bytes()
    if b'BanGDream' not in data or b'NativeAdrenoMetal CB dump' not in data:
        raise ValueError('Missing Metal markers')
    if (b'rgb_nonzero' in data) == args.drawable_store:
        raise ValueError('Unexpected capture mode')
    files = {str(p.relative_to(bundle)): digest(p) for p in bundle.rglob('*') if p.is_file()}
    receipt = dict(inputs=hashes, sources=sources, files=files, capture=not args.drawable_store,
                   compiler=subprocess.check_output(['clang', '--version'], text=True).splitlines()[0])
    shutil.copytree(bundle, out / bundle.name, dirs_exist_ok=True)
    (out / 'build.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(files[executable.name])

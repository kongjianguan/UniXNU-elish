import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / '.local/win-draw-work'
BASE = WORK / 'sm01'
FP16_STAGE = WORK / 'fp16-02'
STAGE = WORK / 'gpuv3-01'
TOOLCHAIN = BASE / 'toolchain'
VENDOR = BASE / 'vendor'
GIT = Path(r'C:\Program Files\Git\cmd\git.exe') if os.name == 'nt' else Path(shutil.which('git') or 'git')
LLVM = Path('D:/tools/mingw64/bin')
MSVC = Path('C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.52.37025')
KITS = Path('C:/Program Files (x86)/Windows Kits/10/Lib/10.0.26100.0')
LINK = MSVC / 'bin/Hostx64/x64/link.exe'
HOST = 'x86_64-pc-windows-msvc'
TARGET = 'aarch64-apple-ios'
LIBRARY = 'libadreno_metal_bridge.a'
TOOLS = '086649dd54dfbd907a2c203488765773889c56c3519b518a7b92a3aa82373e62'
VENDOR_DIGEST = '40fb6771929178c4375e82fb8cfd7e3cda4d4783157ef89ca9d7fd82be829c25'
OFFSET_SPEC = '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732'
OFFSET_KEY = 'f71a1bc9f48448b0fe9fa01b99959f21e2752e19a6c18ff449c9460b5f8dcb0b'
OFFSET_ARCHIVE = '1954d7634a8ac75af99a7150a820491e63bbef19e5da189ec6926d8caa9a2b2b'
OFFSET_RESULT = '4668f7526551a13f656188d210c844339878a3c88a619de7f62fb70e87b81a26'
PATCH_NAMES = (
    'drivers/AdrenoMetal/bridge/translator-gpu-v1.patch',
    'drivers/AdrenoMetal/bridge/translator-cpuv2.patch',
    'drivers/AdrenoMetal/bridge/translator-gpu-v3.patch',
)
PATCH_SHA = (
    '8e7b9e45ee82907dd14945ba769612c25c89b83f0ef3a84ffbca454350d524f3',
    '3c158f8f80fc2c73f1ce7dbdf888628452e322e73d42dd52754e013711e49cca',
    '1ac5903285e3c8d33633203cbe86af2133027212641f34e1ae8c987d75e83c98',
)
PATCHES = tuple(ROOT / name for name in PATCH_NAMES)
PATCH_FILES = (
    'drivers/AdrenoMetal/bridge/NativeMetalBridge.rs',
    'drivers/AdrenoMetal/bridge/NativeMetalObjects.rs',
    'translator/crates/metal2vulkan/src/device/policy.rs',
    'translator/crates/metal2vulkan/src/device/profile.rs',
    'translator/crates/metal2vulkan/src/device/derive.rs',
    'translator/crates/metal2vulkan/src/spirv/mod.rs',
    'translator/crates/metal2vulkan/src/spirv/builder/module.rs',
    'translator/crates/metal2vulkan/src/spirv/serialize/mod.rs',
    'translator/crates/metal2vulkan/src/lower/emit.rs',
    'translator/crates/metal2vulkan/src/lower/arith/mod.rs',
    'translator/crates/metal2vulkan/src/lower/arith/chunk.rs',
    'translator/crates/metal2vulkan/src/lower/arith/narrow.rs',
    'translator/crates/metal2vulkan/src/lower/arith/fma.rs',
    'translator/crates/metal2vulkan/src/lower/arith/math.rs',
    'translator/crates/metal2vulkan-runtime/src/texture.rs',
    'translator/crates/metal2vulkan-runtime/src/live_bind.rs',
    'translator/crates/metal2vulkan-runtime/src/queue.rs',
    'translator/crates/metal2vulkan-runtime/src/render/carried.rs',
    'translator/crates/metal2vulkan-runtime/src/command_buffer/mod.rs',
    'translator/crates/metal2vulkan-runtime/src/render_pass.rs',
    'translator/crates/metal2vulkan-runtime/src/render/color_groups.rs',
    'translator/crates/metal2vulkan-runtime/src/depth_stencil_scratch.rs',
    'translator/crates/metal2vulkan-runtime/src/render_state.rs',
    'translator/crates/metal2vulkan-runtime/src/render.rs',
    'translator/crates/metal2vulkan-runtime/src/render/executions.rs',
)
NEW_FILES = (
    'translator/crates/metal2vulkan/src/spirv/relax_frag.rs',
)


def require(valid, label):
    if not valid:
        raise ValueError(label)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked(path, expected):
    require(not path.is_symlink() and path.is_file() and digest(path) == expected, path.name)
    return path


def safe(base, name):
    parts = PurePosixPath(name).parts
    require(parts and not name.startswith('/') and not any(part in ('..', '.git') or ':' in part or '\\' in part
            for part in parts), 'unexpected relative path')
    path = base.joinpath(*parts)
    require(path.resolve() == path and path.is_relative_to(base), path)
    return path


def save(path, data):
    if path.exists():
        require(json.loads(path.read_bytes()) == data, 'receipt mismatch: ' + path.name)
    else:
        with path.open('x', encoding='utf8', newline='\n') as output:
            json.dump(data, output, indent=2, sort_keys=True, allow_nan=False)
            output.write('\n')


def identity(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def verify_tree(root, files):
    inventory = {path.relative_to(root).as_posix() for path in root.rglob('*') if not path.is_dir()}
    require(inventory == files.keys(), 'inventory mismatch: ' + root.name)
    for name, sha in files.items():
        checked(safe(root, name), sha)


def verify_toolchain():
    manifest = json.loads(checked(BASE / 'toolchain.json', TOOLS).read_bytes())
    require(len(manifest) > 100, 'toolchain inventory')
    for name, sha in manifest.items():
        checked(safe(TOOLCHAIN, name), sha)
    for tool in ('rustc', 'cargo'):
        version = subprocess.check_output([TOOLCHAIN / 'bin' / (tool + '.exe'), '-Vv'], text=True)
        require('1.100.0' in version, tool + ' version')
        if tool == 'rustc':
            require('0ef1bc386059596dada8fb65b50425aab2ea637a' in version, 'rustc commit')


def verify_vendor():
    seen = {}
    crates = sorted(VENDOR.iterdir())
    require(len(crates) == 35 and all(crate.is_dir() and not crate.is_symlink() for crate in crates), 'vendor crates')
    for crate in crates:
        checksum_path = crate / '.cargo-checksum.json'
        record = json.loads(checked(checksum_path, digest(checksum_path)).read_bytes())
        expected = record.get('files')
        require(isinstance(expected, dict) and expected, 'vendor checksums')
        actual = {path.relative_to(crate).as_posix() for path in crate.rglob('*')
                  if path.is_file() and path != checksum_path}
        require(actual == set(expected), 'vendor inventory: ' + crate.name)
        for name, sha in expected.items():
            path = safe(crate, name)
            checked(path, sha)
            seen[crate.name + '/' + name] = sha
    require(len(seen) == 1721 and identity(seen) == VENDOR_DIGEST, 'vendor digest')


def base_spec():
    spec = json.loads(checked(FP16_STAGE / 'offset/sources.json', OFFSET_SPEC).read_bytes())
    require(identity(spec) == OFFSET_KEY and spec['target'] == TARGET, 'offset key')
    require(len(spec['compiled_sources']) == 6073 and len(spec['patches']) == 17, 'offset inventory')
    require(all(name not in spec['inputs'] for name in PATCH_NAMES), 'gpuv3 patch already in base')
    for name, sha in spec['inputs'].items():
        checked(safe(ROOT, name), sha)
    for path, sha in zip(PATCHES, PATCH_SHA, strict=True):
        checked(path, sha)
    return spec


def gpuv3_spec():
    spec = copy.deepcopy(base_spec())
    for name, sha in zip(PATCH_NAMES, PATCH_SHA, strict=True):
        spec['inputs'][name] = sha
        spec['patches'].append(name)
    candidate = STAGE / 'candidate'
    for name in PATCH_FILES:
        source = safe(candidate, name)
        require(source.is_file(), name)
        value = digest(source)
        require(value != spec['compiled_sources'][name], 'unchanged patch target: ' + name)
        spec['compiled_sources'][name] = value
    for name in NEW_FILES:
        source = safe(candidate, name)
        require(source.is_file() and name not in spec['compiled_sources'], name)
        spec['compiled_sources'][name] = digest(source)
    return spec


def apply_patch(directory, patch):
    subprocess.run([GIT, '-c', 'core.autocrlf=false', 'apply', '--directory=' + directory.relative_to(ROOT).as_posix(),
                    str(patch)], cwd=ROOT, check=True)


def reverse_check(directory):
    subprocess.run([GIT, '-c', 'core.autocrlf=false', 'apply', '--check', '--reverse',
                    '--directory=' + directory.relative_to(ROOT).as_posix(), str(PATCHES[2])], cwd=ROOT, check=True)


def prepare():
    control = base_spec()
    STAGE.mkdir(exist_ok=True)
    candidate = STAGE / 'candidate'
    if not candidate.exists():
        shutil.copytree(BASE / 'src', candidate)
        for patch in PATCHES:
            apply_patch(candidate, patch)
    reverse_check(candidate)
    trial = gpuv3_spec()
    verify_tree(candidate, trial['compiled_sources'])
    print('prepared', len(control['compiled_sources']), 'baseline,', len(PATCH_FILES), 'patched,',
          len(NEW_FILES), 'new sources', flush=True)


def environment(work, target, spec):
    binary = TOOLCHAIN / 'bin'
    air = work / 'build/adreno-metal-bridge'
    sdk = safe(ROOT, '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk')
    require(sdk.is_dir(), 'missing SDK')
    key = identity(spec)
    temp = STAGE / 'temp'
    temp.mkdir(exist_ok=True)
    cargo_home = STAGE / 'cargo-home'
    cargo_home.mkdir(exist_ok=True)
    env = {name: os.environ[name] for name in ('SystemRoot', 'ComSpec', 'PATHEXT', 'USERPROFILE') if name in os.environ}
    env.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp), **spec['env'])
    env.update(PATH=os.pathsep.join(map(str, [binary, LINK.parent, LLVM, 'C:/Windows/System32', 'C:/Windows'])),
               LIB=os.pathsep.join(map(str, [MSVC / 'lib/x64', KITS / 'ucrt/x64', KITS / 'um/x64'])),
               CARGO_HOME=str(cargo_home), CARGO_NET_OFFLINE='true', CARGO_INCREMENTAL='0',
               CARGO_TARGET_DIR=str(target), CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER=str(LINK),
               RUSTC=str(binary / 'rustc.exe'), SDKROOT=str(sdk), NMB_COMPONENT_ID=key[:40],
               NMB_RUNTIME_ID=key[:32], NMB_FIXTURE_AIR=str(air / 'runtime_examples.air'),
               NMB_SCANOUT_AIR=str(air / 'scanout_convert.air'), NMB_FC_AIR=str(air / 'function_constant.air'))
    return env


def inspect(archive, key):
    data = checked(archive, digest(archive)).read_bytes()
    require(data.startswith(b'!<arch>\n') and key[:32].encode() in data, 'runtime identity')
    symbols = subprocess.check_output([LLVM / 'llvm-nm.exe', '--no-llvm-bc', '-g', str(archive)], text=True)
    require(re.search(r'\bU _nmb_turn_plane_region$', symbols, re.M), 'rotation')
    exports = sorted(re.findall(r'\b[A-TV-Z] (_nmb_\w+)$', symbols, re.M))
    require(exports and len(exports) == len(set(exports)), 'nmb exports')
    headers = subprocess.check_output([LLVM / 'llvm-objdump.exe', '--macho', '--private-header', str(archive)], text=True)
    objects = [line.split()[1] for line in headers.splitlines() if line.startswith('MH_MAGIC')]
    require(set(objects) == {'ARM64'}, 'architecture')
    return dict(key=key, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), arm64_objects=len(objects),
                nmb_exports=len(exports), exports_sha256=identity(exports))


def build(work, target, mode, spec):
    prefix = safe(STAGE, mode)
    prefix.mkdir(exist_ok=True)
    verify_tree(work, spec['compiled_sources'])
    save(prefix / 'sources.json', spec)
    receipt = prefix / 'result.json'
    if not receipt.exists():
        env = environment(work, target, spec)
        args = [TOOLCHAIN / 'bin/cargo.exe', '--config', 'source.crates-io.replace-with="vendor"',
                '--config', 'source.vendor.directory="' + VENDOR.as_posix() + '"',
                'build', '--release', '--frozen', '--target', TARGET, '--jobs', '4']
        print('building', mode, identity(spec), flush=True)
        subprocess.run(args, cwd=work / 'probe', env=env, check=True)
        verify_tree(work, spec['compiled_sources'])
    result = inspect(target / TARGET / 'release' / LIBRARY, identity(spec))
    save(receipt, result)
    print(mode, json.dumps(result), flush=True)
    print(mode, 'sources_sha', digest(prefix / 'sources.json'), 'result_sha', digest(receipt), flush=True)
    return result


def verify():
    verify_toolchain()
    verify_vendor()
    control = base_spec()
    trial = gpuv3_spec()
    require((STAGE / 'candidate').is_dir(), 'run prepare first')
    verify_tree(STAGE / 'candidate', trial['compiled_sources'])
    reverse_check(STAGE / 'candidate')
    base_receipt = json.loads(checked(FP16_STAGE / 'offset/result.json', OFFSET_RESULT).read_bytes())
    require(identity(control) == base_receipt['key'] == OFFSET_KEY and base_receipt['sha256'] == OFFSET_ARCHIVE,
            'base receipt')
    stage_trial = json.loads(safe(STAGE, 'gpuv3/result.json').read_bytes())
    require(identity(trial) == stage_trial['key'], 'stage key')
    require(json.loads(safe(STAGE, 'gpuv3/sources.json').read_bytes()) == trial, 'gpuv3 spec')
    require(inspect(STAGE / 'c' / TARGET / 'release' / LIBRARY, stage_trial['key']) == stage_trial, 'gpuv3 inspect')
    require(trial['patches'] == [*control['patches'], *PATCH_NAMES], 'patch order')
    require(trial['inputs'] == control['inputs'] | dict(zip(PATCH_NAMES, PATCH_SHA, strict=True)), 'input delta')
    changed = {name for name in control['compiled_sources']
               if control['compiled_sources'][name] != trial['compiled_sources'][name]}
    added = set(trial['compiled_sources']) - set(control['compiled_sources'])
    require(changed == set(PATCH_FILES) and added == set(NEW_FILES), 'source delta')
    print('PASS: gpuv3 source and archive checks', flush=True)


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ''
    require(sys.stdin.buffer.readline() == b'windows-reserved\n', 'run through reserve.py')
    require(os.name == 'nt' and Path.cwd() == ROOT and ROOT.drive.upper() == 'C:', 'Windows C: only')
    require(action in ('prepare', 'gpuv3', 'verify'), 'unknown action')
    STAGE.mkdir(exist_ok=True)
    temp = STAGE / 'temp'
    temp.mkdir(exist_ok=True)
    os.environ.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
    if action == 'prepare':
        prepare()
        return
    verify_toolchain()
    verify_vendor()
    if action == 'gpuv3':
        trial = gpuv3_spec()
        require((STAGE / 'candidate').is_dir(), 'run prepare first')
        build(STAGE / 'candidate', STAGE / 'c', 'gpuv3', trial)
    else:
        verify()


if __name__ == '__main__':
    main()

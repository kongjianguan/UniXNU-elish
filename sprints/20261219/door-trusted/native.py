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
STAGE = WORK / 'sm02'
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
SOURCE = 'drivers/AdrenoMetal/bridge/NativeMetalObjects.rs'
PATCH = ROOT / 'drivers/AdrenoMetal/bridge/translator-unsafeoff.patch'
PATCH_SHA = 'bb2fa3c6a94d64c3d94be6dd260ae6de34907285b798ddc1421dd17be0bc0e84'
OLD_SOURCE_SHA = 'cbda662674e0b9387af2daa0674d37ae491863a4ff2eebe0a3ada1e3b62f159d'
NEW_SOURCE_SHA = '5ec6412dcba86358ed05bfd7e2e360e8bfd41440929d0b09fc23d8d019a4df94'
TOOLS = '086649dd54dfbd907a2c203488765773889c56c3519b518a7b92a3aa82373e62'
OFFSET_SPEC = '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732'
OFFSET_KEY = 'f71a1bc9f48448b0fe9fa01b99959f21e2752e19a6c18ff449c9460b5f8dcb0b'
OFFSET_ARCHIVE = 'b252bc7ef0c76834649c6fa2d50b91dc32d52df0665f0031adddd2154687427b'
OFFSET_RESULT = '131437168c6f016a6658d91ecc19b1f02392fd1d7584e6a72fad6da76b496872'
VENDOR_DIGEST = '40fb6771929178c4375e82fb8cfd7e3cda4d4783157ef89ca9d7fd82be829c25'
EXTERNAL = {
    LINK: '5aaf9365fabd86eb2a7f3fccd85c835e1453c462a93d44270058ba583414c276',
    LLVM / 'clang.exe': '8f78be330aec0b7415470087f83900f963c0b28fb05a5767f33ed2308bdbb59f',
    LLVM / 'llvm-ar.exe': '771882a15f844bb24f50bb005913b9fd12d6724858096bb8bd891ed30a3b11a0',
    LLVM / 'llvm-nm.exe': '55431f1b79f473ed2a0ad5b30290722de6b0d66c6ffd0e772ab6890ab5f8e4b6',
    LLVM / 'llvm-objdump.exe': '664445b9c472f214e3a58c5d52112a531895acba11d9cccde6ec5cd89f00d78e',
}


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
    spec = json.loads(checked(BASE / 'offset/sources.json', OFFSET_SPEC).read_bytes())
    require(identity(spec) == OFFSET_KEY and spec['target'] == TARGET, 'offset key')
    require(len(spec['compiled_sources']) == 6073 and len(spec['patches']) == 17, 'offset inventory')
    baseline = json.loads((BASE / 'baseline.json').read_bytes())
    require(all(baseline[key] == spec[key] for key in ('compiled_sources', 'sources', 'inputs', 'patches', 'target')),
            'baseline mismatch')
    for name, sha in spec['inputs'].items():
        checked(safe(ROOT, name), sha)
    checked(PATCH, PATCH_SHA)
    apply_scope()
    return spec


def trial_spec(control):
    spec = copy.deepcopy(control)
    name = PATCH.relative_to(ROOT).as_posix()
    require(name == 'drivers/AdrenoMetal/bridge/translator-unsafeoff.patch', 'patch path')
    require(name not in spec['inputs'] and name not in spec['patches'], 'duplicate patch')
    require(spec['compiled_sources'][SOURCE] == OLD_SOURCE_SHA, 'source baseline')
    spec['inputs'][name] = PATCH_SHA
    spec['patches'].append(name)
    spec['compiled_sources'][SOURCE] = NEW_SOURCE_SHA
    return spec


def apply_scope():
    output = subprocess.check_output([GIT, 'apply', '--numstat', '--', str(PATCH)], cwd=ROOT, text=True)
    rows = [line for line in output.splitlines() if line.strip()]
    require(len(rows) == 1 and rows[0].endswith('\t' + SOURCE), 'patch scope')


def compare_specs(control, trial):
    require(control['target'] == trial['target'] == TARGET, 'target')
    require(control['tools'] == trial['tools'] and control['env'] == trial['env'], 'tool environment')
    require(control['sources'] == trial['sources'], 'source origins')
    require(set(control['compiled_sources']) == set(trial['compiled_sources']), 'source inventory')
    changed = {name for name, sha in control['compiled_sources'].items()
               if trial['compiled_sources'][name] != sha}
    require(changed == {SOURCE}, 'compiled source delta')
    require(trial['patches'] == [*control['patches'], PATCH.relative_to(ROOT).as_posix()], 'patch order')
    require(trial['inputs'] == control['inputs'] | {PATCH.relative_to(ROOT).as_posix(): PATCH_SHA}, 'input delta')


def verify_candidate():
    control = base_spec()
    trial = trial_spec(control)
    require(control['compiled_sources'][SOURCE] == OLD_SOURCE_SHA, 'control source')
    verify_tree(STAGE / 'candidate', trial['compiled_sources'])
    return control, trial


def prepare():
    control, trial = base_spec(), trial_spec(base_spec())
    require(STAGE.resolve() == STAGE and STAGE.is_relative_to(WORK), 'stage path')
    STAGE.mkdir(exist_ok=True)
    if not (STAGE / 'src').exists():
        shutil.copytree(BASE / 'src', STAGE / 'src')
    verify_tree(STAGE / 'src', control['compiled_sources'])
    destination = STAGE / 'candidate'
    if not destination.exists():
        subprocess.run([GIT, '-c', 'core.autocrlf=false', 'apply', '--check',
                        '--directory=' + (STAGE / 'src').relative_to(ROOT).as_posix(), str(PATCH)],
                       cwd=ROOT, check=True)
        shutil.copytree(STAGE / 'src', destination)
        subprocess.run([GIT, '-c', 'core.autocrlf=false', 'apply',
                        '--directory=' + destination.relative_to(ROOT).as_posix(), str(PATCH)],
                       cwd=ROOT, check=True)
    elif digest(destination / SOURCE) == OLD_SOURCE_SHA:
        verify_tree(destination, control['compiled_sources'])
        subprocess.run([GIT, '-c', 'core.autocrlf=false', 'apply', '--check',
                        '--directory=' + destination.relative_to(ROOT).as_posix(), str(PATCH)],
                       cwd=ROOT, check=True)
        subprocess.run([GIT, '-c', 'core.autocrlf=false', 'apply',
                        '--directory=' + destination.relative_to(ROOT).as_posix(), str(PATCH)],
                       cwd=ROOT, check=True)
    verify_tree(destination, trial['compiled_sources'])
    print('prepared', len(control['compiled_sources']), 'baseline and candidate sources', flush=True)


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
    return result


def verify():
    verify_toolchain()
    verify_vendor()
    control = base_spec()
    trial = trial_spec(control)
    verify_tree(BASE / 'src', control['compiled_sources'])
    verify_tree(STAGE / 'src', control['compiled_sources'])
    verify_tree(STAGE / 'candidate', trial['compiled_sources'])
    require(checked(BASE / 'offset/result.json', OFFSET_RESULT).is_file(), 'retained control receipt')
    control_receipt = json.loads((BASE / 'offset/result.json').read_bytes())
    require(identity(control) == control_receipt['key'] == OFFSET_KEY, 'control key')
    require(control_receipt['sha256'] == OFFSET_ARCHIVE, 'control archive')
    require(inspect(BASE / 'o' / TARGET / 'release' / LIBRARY, OFFSET_KEY) == control_receipt, 'control inspect')
    stage_control = json.loads(safe(STAGE, 'offset/result.json').read_bytes())
    require(stage_control == inspect(STAGE / 'o' / TARGET / 'release' / LIBRARY, OFFSET_KEY), 'stage control')
    stage_trial = json.loads(safe(STAGE, 'unsafeoff/result.json').read_bytes())
    require(stage_trial == inspect(STAGE / 'u' / TARGET / 'release' / LIBRARY, identity(trial)), 'unsafeoff')
    require(json.loads(safe(STAGE, 'offset/sources.json').read_bytes()) == control, 'stage control spec')
    require(json.loads(safe(STAGE, 'unsafeoff/sources.json').read_bytes()) == trial, 'stage trial spec')
    require(stage_control['exports_sha256'] == stage_trial['exports_sha256'], 'exports')
    require(stage_control['sha256'] != stage_trial['sha256'], 'archive change')
    compare_specs(control, trial)
    patch = checked(PATCH, PATCH_SHA).read_text()
    require(SOURCE in patch and 'getprogname' in patch and 'c"Yuanshen"' in patch, 'patch markers')
    require('ContainmentPolicy::UnsafeOff' in patch and 'GuestIsolation::Off' in patch, 'policy markers')
    candidate = (STAGE / 'candidate' / SOURCE).read_text()
    baseline = (STAGE / 'src' / SOURCE).read_text()
    require('getprogname' not in baseline and 'UnsafeOff' not in baseline, 'baseline policy')
    require(candidate.count('getprogname') == 2 and candidate.count('c"Yuanshen"') == 1, 'process gate')
    require(candidate.count('ContainmentPolicy::UnsafeOff') == 1 and candidate.count('GuestIsolation::Off') == 1,
            'policy assignment')
    print('PASS: paired source, archive and policy checks', flush=True)


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ''
    require(sys.stdin.buffer.readline() == b'windows-reserved\n', 'run through reserve.py')
    require(os.name == 'nt' and Path.cwd() == ROOT and ROOT.drive.upper() == 'C:', 'Windows C: only')
    require(action in ('prepare', 'offset', 'unsafeoff', 'verify'), 'unknown action')
    STAGE.mkdir(exist_ok=True)
    temp = STAGE / 'temp'
    temp.mkdir(exist_ok=True)
    os.environ.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
    if action == 'prepare':
        prepare()
        return
    verify_toolchain()
    verify_vendor()
    control = base_spec()
    trial = trial_spec(control)
    require((STAGE / 'src').is_dir() and (STAGE / 'candidate').is_dir(), 'run prepare first')
    verify_tree(STAGE / 'src', control['compiled_sources'])
    verify_tree(STAGE / 'candidate', trial['compiled_sources'])
    if action == 'offset':
        build(STAGE / 'src', STAGE / 'o', 'offset', control)
    elif action == 'unsafeoff':
        build(STAGE / 'candidate', STAGE / 'u', 'unsafeoff', trial)
    else:
        verify()


if __name__ == '__main__':
    main()

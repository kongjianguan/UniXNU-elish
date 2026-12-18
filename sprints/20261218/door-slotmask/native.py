import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib


ROOT = Path(__file__).resolve().parents[3]
HOME = Path(r'\\wsl.localhost\Ubuntu\home\misaka')
BUILD = HOME / 'workspace/unixnu-elish-build/build'
SEED = BUILD / 'elish-metal-eca43ba46477c8f7'
BASE = BUILD / 'elish-rust-3f789dc633b279cc'
HOST = 'x86_64-pc-windows-msvc'
TARGET = 'aarch64-apple-ios'
SOURCE = 'translator/crates/metal2vulkan-runtime/src/render/draw_again/rebound.rs'
PATCH = ROOT / 'drivers/AdrenoMetal/bridge/translator-slotmask.patch'
PATCH_SHA = 'e8c784d84394d196c12d3124e4267662c20a662956b94fa1c1137bdaa1758433'
UPDATED = '694895dca88963ff4ccc52529bb8dd9562632d32b200e106dd733966e00f5667'
MANIFEST = '71fa0227b8964b88a5e1db8f38a543a85f9d1399835f797cf54eff8bc150a1d9'
SOURCES = '78aa849ffd5d85f5b24d3f8a9efbc0120306112081216b976069efb999838dd3'
TOOLS = '086649dd54dfbd907a2c203488765773889c56c3519b518a7b92a3aa82373e62'
LLVM = Path('D:/tools/mingw64/bin')
MSVC = Path('C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.52.37025')
KITS = Path('C:/Program Files (x86)/Windows Kits/10/Lib/10.0.26100.0')
LINK = MSVC / 'bin/Hostx64/x64/link.exe'
LIBRARY = 'libadreno_metal_bridge.a'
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


def unpack(archive, base, prefix):
    files = {}
    with tarfile.open(archive, 'r|*') as package:
        for entry in package:
            if entry.isdir() or not entry.name.startswith(prefix):
                continue
            require(entry.isfile() and 0 <= entry.size < 512 << 20, 'unexpected archive member')
            name = entry.name[len(prefix):]
            if base.name == 'toolchain' and name == 'manifest.in':
                continue
            path = safe(base, name)
            require(name not in files, 'duplicate member')
            raw = package.extractfile(entry).read()
            require(len(raw) == entry.size, 'short read')
            files[name] = hashlib.sha256(raw).hexdigest()
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as stream:
                    stream.write(raw)
            checked(path, files[name])
    require(files, 'empty archive')
    return files


def tools(stage):
    manifest = HOME / '.rustup/toolchains/1.100.0-x86_64-unknown-linux-gnu/lib/rustlib/multirust-channel-manifest.toml'
    packages = tomllib.loads(checked(manifest, MANIFEST).read_text(encoding='utf8'))['pkg']
    checksums = {}
    for name, target in [('rustc', HOST), ('cargo', HOST), ('rust-std', HOST), ('rust-std', TARGET)]:
        record = packages[name]['target'][target]
        stem = f'{name}-1.100.0-{target}'
        archive = stage / (stem + '.tar.xz')
        url = 'https://static.rust-lang.org/dist/2026-11-12/' + archive.name
        require(record['xz_url'] == url, 'distribution URL')
        if not archive.exists():
            print('fetch', archive.name, flush=True)
            subprocess.run([r'C:\Windows\System32\curl.exe', '--disable', '--proxy', 'http://127.0.0.1:7890',
                            '--proto', '=https', '--fail', '--silent', '--show-error', '--max-time', '600',
                            '--retry', '2', '--output', archive, url], check=True)
        checked(archive, record['xz_hash'])
        component = name if name != 'rust-std' else name + '-' + target
        files = unpack(archive, stage / 'toolchain', stem + '/' + component + '/')
        for key, value in files.items():
            require(checksums.setdefault(key, value) == value, 'conflicting tool files')
        print(archive.name, archive.stat().st_size, record['xz_hash'], len(files), flush=True)
    save(stage / 'toolchain.json', checksums)
    for tool in ('rustc', 'cargo'):
        subprocess.run([stage / 'toolchain/bin' / (tool + '.exe'), '-Vv'], check=True)


def inputs(stage):
    spec = json.loads(checked(BASE / 'sources.json', SOURCES).read_bytes())
    checked(SEED / 'build.json', '8b7d2b4703cf118714599f3903749120b0f042c0f68121d20e65c905f0433288')
    for key, value in spec['inputs'].items():
        checked(safe(ROOT, key), value)
    checked(PATCH, PATCH_SHA)
    files = spec['compiled_sources']
    require(len(files) == 6073 and len(set(key.lower() for key in files)) == len(files), 'source inventory')
    for index, (name, sha) in enumerate(sorted(files.items()), 1):
        source = BASE / 'delta' / name
        if not source.exists():
            source = SEED / name
        data = source.read_bytes()
        require(hashlib.sha256(data).hexdigest() == sha, name)
        dest = safe(stage / 'src', name)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as stream:
                stream.write(data)
        checked(dest, sha)
        if index % 1000 == 0:
            print('verified sources', index, flush=True)
    lock = tomllib.loads((stage / 'src/probe/Cargo.lock').read_text())
    cache = HOME / '.cargo/registry/cache/rsproxy.cn-e3de039b2554c837'
    packages = [row for row in lock['package'] if 'source' in row]
    require(len(packages) == 35, 'Cargo.lock registry packages')
    for package in packages:
        name = package['name'] + '-' + package['version']
        archive = checked(cache / (name + '.crate'), package['checksum'])
        dest = stage / 'vendor' / name
        files_in_package = unpack(archive, dest, name + '/')
        save(dest / '.cargo-checksum.json', dict(files=files_in_package, package=package['checksum']))
    save(stage / 'baseline.json', spec)
    print('verified', len(files), 'files and', len(packages), 'registry packages', flush=True)


def identity(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def verify_tree(root, files):
    inventory = {path.relative_to(root).as_posix() for path in root.rglob('*') if not path.is_dir()}
    require(inventory == files.keys(), 'inventory mismatch: ' + root.name)
    for name, sha in files.items():
        checked(safe(root, name), sha)


def specification(stage, mode):
    require(mode in ('offset', 'slotmask'), 'unknown profile')
    spec = json.loads(checked(BASE / 'sources.json', SOURCES).read_bytes())
    require(spec == json.loads((stage / 'baseline.json').read_bytes()) and spec['target'] == TARGET, 'baseline')
    if mode == 'slotmask':
        name = PATCH.relative_to(ROOT).as_posix()
        spec['inputs'][name] = PATCH_SHA
        spec['patches'].append(name)
        spec['compiled_sources'][SOURCE] = UPDATED
    for name, sha in spec['inputs'].items():
        checked(safe(ROOT, name), sha)
    for path, sha in EXTERNAL.items():
        checked(path, sha)
    spec['tools'] = dict(host=HOST, rust=TOOLS, external={path.as_posix(): sha for path, sha in EXTERNAL.items()})
    spec['env'].update(CC_aarch64_apple_ios=str(LLVM / 'clang.exe'), AR_aarch64_apple_ios=str(LLVM / 'llvm-ar.exe'))
    return spec


def candidate(stage, original):
    dest = safe(stage, 'candidate')
    if not dest.exists():
        shutil.copytree(stage / 'src', dest)
    if digest(dest / SOURCE) != UPDATED:
        verify_tree(dest, original)
        command = [r'C:\Program Files\Git\cmd\git.exe', '-c', 'core.autocrlf=false', 'apply',
                   '--directory=' + dest.relative_to(ROOT).as_posix()]
        subprocess.run([*command, '--check', checked(PATCH, PATCH_SHA)], check=True)
        subprocess.run([*command, PATCH], check=True)
    return dest


def environment(stage, work, target, spec):
    binary = stage / 'toolchain/bin'
    air = work / 'build/adreno-metal-bridge'
    sdk = safe(ROOT, '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk')
    require(sdk.is_dir(), 'missing SDK')
    key = identity(spec)
    env = {name: os.environ[name] for name in ('SystemRoot', 'ComSpec', 'PATHEXT', 'USERPROFILE', 'TMP', 'TEMP', 'TMPDIR')}
    env.update(spec['env'], PATH=os.pathsep.join(map(str, [binary, LINK.parent, LLVM, 'C:/Windows/System32', 'C:/Windows'])),
               LIB=os.pathsep.join(map(str, [MSVC / 'lib/x64', KITS / 'ucrt/x64', KITS / 'um/x64'])),
               CARGO_HOME=str(safe(stage, 'cargo-home')), CARGO_NET_OFFLINE='true', CARGO_INCREMENTAL='0',
               CARGO_TARGET_DIR=str(target), CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER=str(LINK),
               RUSTC=str(binary / 'rustc.exe'), SDKROOT=str(sdk), NMB_COMPONENT_ID=key[:40], NMB_RUNTIME_ID=key[:32],
               NMB_FIXTURE_AIR=str(air / 'runtime_examples.air'), NMB_SCANOUT_AIR=str(air / 'scanout_convert.air'),
               NMB_FC_AIR=str(air / 'function_constant.air'))
    return env


def inspect(archive, key):
    data = archive.read_bytes()
    require(data.startswith(b'!<arch>\n') and key[:32].encode() in data, 'runtime identity')
    symbols = subprocess.check_output([LLVM / 'llvm-nm.exe', '--no-llvm-bc', '-g', archive], text=True)
    require(re.search(r'\bU _nmb_turn_plane_region$', symbols, re.M), 'rotation')
    exports = sorted(re.findall(r'\b[A-TV-Z] (_nmb_\w+)$', symbols, re.M))
    require(exports and len(exports) == len(set(exports)), 'nmb exports')
    headers = subprocess.check_output([LLVM / 'llvm-objdump.exe', '--macho', '--private-header', archive], text=True)
    objects = [line.split()[1] for line in headers.splitlines() if line.startswith('MH_MAGIC')]
    require(set(objects) == {'ARM64'}, 'architecture')
    return dict(key=key, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), arm64_objects=len(objects),
                nmb_exports=len(exports), exports_sha256=identity(exports))


def build(stage, mode, verify_only=False):
    spec = specification(stage, mode)
    prefix = safe(stage, mode)
    prefix.mkdir(exist_ok=True)
    target = safe(stage, 'o' if mode == 'offset' else 's')
    work = stage / 'src'
    if mode == 'slotmask':
        original = json.loads((stage / 'baseline.json').read_bytes())['compiled_sources']
        verify_tree(work, original)
        work = candidate(stage, original) if not verify_only else stage / 'candidate'
    files = spec['compiled_sources']
    verify_tree(work, files)
    save(prefix / 'sources.json', spec)
    receipt = prefix / 'result.json'
    if verify_only:
        require(receipt.is_file(), 'missing receipt')
    if not receipt.exists():
        env = environment(stage, work, target, spec)
        args = [stage / 'toolchain/bin/cargo.exe', '--config', 'source.crates-io.replace-with="vendor"',
                '--config', 'source.vendor.directory="' + safe(stage, 'vendor').as_posix() + '"',
                'build', '--release', '--frozen', '--target', TARGET, '--jobs', '4']
        print('building', mode, identity(spec), flush=True)
        subprocess.run(args, cwd=work / 'probe', env=env, check=True)
        verify_tree(work, files)
    result = inspect(safe(target, TARGET + '/release/' + LIBRARY), identity(spec))
    save(receipt, result)
    print(mode, json.dumps(result), flush=True)
    return result


def main():
    label, action = sys.argv[1:]
    require(sys.stdin.buffer.readline() == b'windows-reserved\n', 'run through reserve.py')
    require(os.name == 'nt' and Path.cwd() == ROOT and ROOT.drive.upper() == 'C:'
            and re.fullmatch(r'sm[0-9]{2}', label), 'Windows C: only')
    stage = safe(ROOT, '.local/win-draw-work/' + label)
    stage.mkdir(exist_ok=True)
    temp = safe(stage, 'temp')
    temp.mkdir(exist_ok=True)
    os.environ.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
    if action == 'tools':
        tools(stage)
    elif action == 'inputs':
        inputs(stage)
    else:
        verify_tree(stage / 'toolchain', json.loads(checked(stage / 'toolchain.json', TOOLS).read_bytes()))
        if action == 'verify':
            control, trial = [build(stage, mode, True) for mode in ('offset', 'slotmask')]
            require(control['exports_sha256'] == trial['exports_sha256'] and control['sha256'] != trial['sha256'],
                    'archive comparison')
        else:
            build(stage, action)


if __name__ == '__main__':
    main()

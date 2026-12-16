import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from metal_bundle import bridge, cache, digest, local, root, run, sdk

here = Path(__file__).resolve().parent
work = local / 'gfx-work'
translator = cache / 'run32-bridge-work/translator'
patches = [here / 'translator-turn-plane.patch', here / 'translator-elish-resources.patch',
           here / 'translator-display-pass.patch', here / 'translator-encoding.patch',
           here / 'translator-adreno-upstream.patch', here / 'translator-metallib-22.patch']
library = 'libadreno_metal_bridge.a'
target = 'aarch64-apple-ios'


def sources():
    result = {}
    for directory in [translator / 'crates', bridge / 'drivers/AdrenoMetal/bridge', bridge / 'build/adreno-metal-bridge']:
        for path in sorted(directory.rglob('*')):
            if path.is_file():
                parent = bridge if path.is_relative_to(bridge) else translator.parent
                result[path.relative_to(parent)] = path
    for name in ('Cargo.toml', 'Cargo.lock'):
        result[Path('translator') / name] = bridge / 'translator' / name
        result[Path('probe') / name] = bridge / 'probe' / name
    runtime, = (bridge / 'translator/crates').glob('*-runtime/src')
    for name in ('creation.rs', 'lib.rs', 'elish_assert.rs'):
        path = runtime / name
        result[path.relative_to(bridge)] = path
    return result


def compile_rust(output, files, identity, manifest):
    with tempfile.TemporaryDirectory(dir=work) as folder:
        src = Path(folder)
        for relative, path in files.items():
            dest = src / relative
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dest)
            if digest(dest) != manifest['sources'][str(path.relative_to(root))]:
                raise ValueError(path)
        subprocess.run(['env', 'DEVELOPER_DIR=/Library/Developer/CommandLineTools', 'git', 'apply',
                        '--directory=' + str(src.relative_to(root)), *patches], cwd=root, check=True)
        air = src / 'build/adreno-metal-bridge'
        linker = src / 'link-macos'
        linker.write_text('#!/bin/sh\nexec env -u SDKROOT /usr/bin/cc "$@"\n')
        linker.chmod(0o700)
        target_dir = work / 'cargo-ios'
        if target_dir.is_symlink():
            raise ValueError(target_dir)
        env = os.environ | dict(TMPDIR=str(src), CARGO_TARGET_DIR=str(target_dir), SDKROOT=str(sdk),
                                CARGO_TARGET_AARCH64_APPLE_DARWIN_LINKER=str(linker),
                                CARGO_PROFILE_RELEASE_CODEGEN_UNITS='8', CARGO_PROFILE_RELEASE_LTO='thin',
                                CARGO_PROFILE_RELEASE_DEBUG='0', IPHONEOS_DEPLOYMENT_TARGET='17.0',
                                NMB_COMPONENT_ID=identity[:40], NMB_RUNTIME_ID=identity[:32],
                                NMB_FIXTURE_AIR=str(air / 'runtime_examples.air'),
                                NMB_SCANOUT_AIR=str(air / 'scanout_convert.air'),
                                NMB_FC_AIR=str(air / 'function_constant.air'))
        subprocess.run(['cargo', '+stable', 'build', '--release', '--frozen', '--target', target],
                       env=env, cwd=src / 'probe', check=True)
        dest = src / 'result'
        dest.mkdir()
        archive = dest / library
        shutil.copyfile(target_dir / target / 'release' / library, archive)
        (dest / 'sources.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
        (dest / 'sha256').write_text(digest(archive) + '\n')
        dest.rename(output)


def build_inputs(files):
    paths = [Path(__file__).resolve(), *patches]
    flags = ('RUSTFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'CARGO_BUILD_RUSTFLAGS', 'CC', 'CFLAGS', 'AR',
             'CARGO_TARGET_AARCH64_APPLE_IOS_RUSTFLAGS', 'CARGO_TARGET_AARCH64_APPLE_IOS_LINKER')
    return dict(sources={str(p.relative_to(root)): digest(p) for p in files.values()},
                inputs={str(p.relative_to(root)): digest(p) for p in paths},
                rustc=subprocess.check_output(['rustc', '+stable', '-Vv'], text=True),
                cargo=subprocess.check_output(['cargo', '+stable', '-Vv'], text=True),
                sdk=digest(sdk / 'SDKSettings.plist'), target=target,
                env={name: os.environ[name] for name in flags if name in os.environ})


def rust_bridge():
    work.mkdir(parents=True, exist_ok=True)
    files = sources()
    manifest = build_inputs(files)
    key = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    dest = work / ('rust-' + key[:16])
    if not dest.exists():
        compile_rust(dest, files, key, manifest)
    receipt = dest / 'sources.json'
    archive = dest / library
    if json.loads(receipt.read_text()) != manifest or digest(archive) != (dest / 'sha256').read_text().strip():
        raise ValueError('Rust bridge build verification')
    symbols = subprocess.check_output(['/opt/homebrew/opt/llvm/bin/llvm-nm', '-u', archive], text=True)
    if '_nmb_turn_plane_region' not in symbols.split():
        raise ValueError('Missing rotation command')
    return archive, key, [Path(__file__).resolve(), *patches, receipt]


if __name__ == '__main__':
    disk = root / 'scripts/elish_disk.py'
    with disk.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(sys.executable, '-B', disk, '--dry-run', '--peak-mib', '1792')
        print(rust_bridge()[0])

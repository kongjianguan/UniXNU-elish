import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

from metal_bundle import digest, local, root, run

here = Path(__file__).resolve().parent
base = local / 'dag-bangdream/turnip-build'
work = local / 'gfx-work'
name = 'libvulkan_freedreno.dylib'
archive = base / 'mesa-85fda3.tar.gz'
profile = base / 'inputs/adreno-compiler-inputs.json'
builder = base / 'build-ios.sh'
abi = base / 'abi/NativeAdrenoABI.h'


def inputs():
    pins = {
        profile: '57e86d3f9adb576d6c83ce61f0b1c6319181e912c6245ca0fd9a37b44f5cfd28',
        archive: '44457ab703f3141ca699095f2f4e0c6e4259f86b005d2ade0b41b14b8e751b0f',
        builder: 'e07b0e2100d1e33094ab0f3f234afd8ef2b9fc31d7eae9c2cfebc06d79e72de3',
        abi: 'd1c8a27d6e61787073c2c56a779ff4d5c43d86f2d23ac0c0fba0368af8dcdeae',
    }
    for path, sha in pins.items():
        if digest(path) != sha:
            raise ValueError(path)
    patches = [base / 'inputs/mesa' / Path(p).name for p in json.loads(profile.read_text())['patches']]
    patches += [here / 'turnip-cs-oom-backport.patch', here / 'turnip-allocator-failure-log.patch']
    patches += [here / 'turnip-turn-plane.patch', here / 'turnip-memory.patch', here / 'turnip-command-reset.patch']
    patches.append(here / 'turnip-pipeline-memory.patch')
    hashes = {str(p.relative_to(root)): digest(p) for p in [Path(__file__).resolve(), *pins, *patches]}
    return patches, hashes


def identity(library):
    run('codesign', '--verify', '--strict', library)
    fields = subprocess.check_output(['dwarfdump', '--uuid', library], text=True).split()
    if fields[0] != 'UUID:' or fields[2] != '(arm64)' or fields.count('UUID:') != 1:
        raise ValueError(fields)
    return dict(uuid=uuid.UUID(fields[1]).hex, sha256=digest(library))


def compile_turnip(dest, patches, hashes):
    with tempfile.TemporaryDirectory(dir=work) as directory:
        scratch = Path(directory)
        src = scratch / 'mesa-source'
        src.mkdir()
        (scratch / 'tmp').mkdir()
        (scratch / 'venv').symlink_to(base / 'venv')
        (scratch / 'abi').symlink_to(abi.parent)
        shutil.copyfile(builder, scratch / builder.name)
        (scratch / 'source-sha256.txt').write_text(json.dumps(hashes, sort_keys=True) + '\n')
        run('tar', '-xf', archive, '--strip-components', '1', '-C', src)
        for patch in patches:
            subprocess.run(['git', 'apply', '--directory=' + str(src.relative_to(root)), patch], check=True, cwd=root)
        env = os.environ | {'NO_CCACHE': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
        subprocess.run(['bash', scratch / builder.name], env=env, check=True)
        dev = scratch / 'ios-build/src/freedreno/vulkan' / name
        exports = subprocess.check_output(['nm', '-gU', dev], text=True)
        for symbol in ('turn_plane_region', 'allocation_error', 'note'):
            if f' T _tu_darwin_{symbol}\n' not in exports:
                raise ValueError(f'Missing Turnip export {symbol}')
        result_dir = dest
        dest = scratch / 'signed'
        dest.mkdir()
        shutil.copyfile(dev, dest / 'turnip-symbols.dylib')
        lib = dest / name
        shutil.copyfile(dev, lib)
        run('strip', '-x', lib)
        if 'LC_DYLD_INFO_ONLY' not in subprocess.check_output(['otool', '-l', lib], text=True):
            raise ValueError('Unexpected Turnip linker format')
        run('codesign', '--force', '-s', '-', '--pagesize', '4096', '--identifier', 'org.blu-sharky.turnip', lib)
        result = dict(inputs=hashes, binary=identity(lib), symbols=digest(dev))
        (dest / 'turnip.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
        dest.rename(result_dir)


def turnip(extra_patches=()):
    work.mkdir(parents=True, exist_ok=True)
    patches, hashes = inputs()
    for patch in extra_patches:
        key = str(patch.relative_to(root))
        if key in hashes:
            raise ValueError(key)
        patches.append(patch)
        hashes[key] = digest(patch)
    key = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    dest = work / ('turnip-' + key[:16])
    if not dest.exists():
        compile_turnip(dest, patches, hashes)
    meta = json.loads((dest / 'turnip.json').read_text())
    if meta['inputs'] != hashes or meta['binary'] != identity(dest / name) or meta['symbols'] != digest(dest / 'turnip-symbols.dylib'):
        raise ValueError('Turnip build verification')
    return dest / name, meta


if __name__ == '__main__':
    disk = root / 'scripts/elish_disk.py'
    with disk.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(sys.executable, '-B', disk, '--dry-run', '--peak-mib', '896')
        work.mkdir(parents=True, exist_ok=True)
        os.environ['TMPDIR'] = str(work)
        print(turnip()[0])

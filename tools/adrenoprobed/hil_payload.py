from datetime import timezone
import hashlib
from pathlib import Path
import runpy
import shlex
import subprocess
import sys

from pyfatfs.PyFatFS import PyFatFS

from build import root

core = root / '.local/dag-bangdream/passlog-pack'
addon = runpy.run_path(str(core / 'addon-add-dir.py'))
daily = runpy.run_path(str(core / 'pack-b2-daily-addon.py'))
kernel = 'EFI/UniXNU/Payloads/kernel.macho'
config = 'EFI/UniXNU/unixnu.toml'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(*args):
    return subprocess.check_output(args, text=True)


def unpack(image, work):
    args = shlex.split(run(sys.executable, core / 'unpack_bootimg.py', '--boot_img', image,
                           '--out', work, '--format=mkbootimg'))
    for name in ('kernel', 'ramdisk'):
        index = args.index('--' + name) + 1
        require(Path(args[index]) == work / name, 'unexpected Android payload path')
        args[index] = name
    fat = work / 'ramdisk'
    check = subprocess.check_output(['/sbin/fsck_msdos', '-n', fat], stderr=subprocess.STDOUT)
    require(b'Fix?' not in check, check.decode())
    files = {}
    with PyFatFS(str(fat), read_only=True) as fs:
        for path in fs.walk.files():
            key = path.removeprefix('/')
            require(key not in files, 'duplicate payload')
            data = fs.readbytes(path)
            files[key] = hashlib.sha256(data).hexdigest()
            if key == kernel:
                require(b'[elish-boot] wdt early arm' in data, 'early watchdog')
            if key in (config, kernel + '.gpuaddon', kernel + '.trustcache'):
                (work / Path(key).name).write_bytes(data)
    return args, files


def seal(work, candidate, args, before, updated, *, kernel_file=None):
    bundle = work / 'kernel.macho.gpuaddon'
    trust = work / 'kernel.macho.trustcache'
    expected = before.copy()
    with PyFatFS(str(work / 'ramdisk'), utc=True) as fs:
        changed = {kernel + '.gpuaddon': bundle, kernel + '.trustcache': trust}
        if kernel_file:
            changed[kernel] = kernel_file
            changed[config] = work / Path(config).name
        for name, path in changed.items():
            # FAT 目录项会参与启动镜像摘要，沿用基准镜像的文件时间。
            entry = fs.fs.root_dir.get_entry(name)
            modified = entry.get_mtime().replace(tzinfo=timezone.utc).timestamp()
            accessed = entry.get_atime().replace(tzinfo=timezone.utc).timestamp()
            fs.create(name, wipe=True)
            fs.writebytes(name, path.read_bytes())
            fs.setinfo(name, {'details': {'modified': modified, 'accessed': accessed}})
            expected[name] = digest(path)
            if path.parent == work:
                path.unlink()
    subprocess.run(['/sbin/fsck_msdos', '-y', work / 'ramdisk'], check=True)
    pending = work / candidate.name
    subprocess.run([sys.executable, core / 'mkbootimg.py', *args, '-o', pending], cwd=work, check=True)
    require(pending.stat().st_size <= 192 * 1024 ** 2, 'boot image size')
    fat_digest = digest(work / 'ramdisk')
    (work / 'ramdisk').unlink()
    check = work / 'check'
    verified_args, after = unpack(pending, check)
    require(verified_args == args and digest(check / 'kernel') == digest(work / 'kernel'), 'firmware and header')
    require(after == expected and digest(check / 'ramdisk') == fat_digest, 'payload readback')
    require(addon['read'](check / bundle.name) == updated, 'signed service readback')
    return pending, check, after

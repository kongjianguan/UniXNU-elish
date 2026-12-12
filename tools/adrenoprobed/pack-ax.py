import hashlib
import json
from pathlib import Path
import runpy
import shlex
import subprocess
import sys
import tempfile
import tomllib

root = Path(sys.argv[1]).resolve()
stage = Path(__file__).resolve().parent
tag = sys.argv[2]
device = root / 'wifi-ajfix/wt'
core = device / 'build/uniXNU-core/scripts'
sys.path.insert(0, str(core))
addon = runpy.run_path(str(core / 'addon-add-dir.py'))
daily = runpy.run_path(str(device / 'scripts/pack-b2-daily-addon.py'))
baseline = root / 'out/p1-all-v7-debug-hil.img'
candidate = stage / f'{tag}-debug-hil.img'
kernel = 'EFI/UniXNU/Payloads/kernel.macho'
config = 'EFI/UniXNU/unixnu.toml'
service = 'bin/adrenoprobed'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(*args):
    return subprocess.check_output(args, text=True)


def unpack(image, work):
    args = shlex.split(run(sys.executable, root / 'wifi-ajfix/unpack_bootimg.py', '--boot_img', image,
                           '--out', work, '--format=mkbootimg'))
    for name in ('kernel', 'ramdisk'):
        index = args.index('--' + name) + 1
        require(Path(args[index]) == work / name, 'unexpected Android payload path')
        args[index] = name
    fat = work / 'ramdisk'
    run('fsck.fat', '-n', fat)
    folder = work / 'files'
    folder.mkdir()
    run('mcopy', '-s', '-i', fat, '::/*', folder)
    files = {p.relative_to(folder).as_posix(): digest(p) for p in folder.rglob('*') if p.is_file()}
    return args, files


def pack(work):
    require(tag == stage.name and not candidate.exists(), 'invalid or reused tag')
    base_sha = digest(baseline)
    require(base_sha == 'bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133', 'P1-v7 identity')
    args, before = unpack(baseline, work)
    files = work / 'files'
    boot = tomllib.loads((files / config).read_text())
    flags = boot['entry'][0]['args'].split()
    require(len(' '.join(flags)) <= 1000 and
            {'elish-debug=1', 'elish-gui-probe-seconds=420',
            'elish-usb-log=1'}.issubset(flags) and 'cs_enforcement_disable=1' not in flags, 'boot arguments')
    require(b'[elish-boot] wdt early arm' in
            (files / kernel).read_bytes(), 'early watchdog')
    bundle = files / (kernel + '.gpuaddon')
    trust = files / (kernel + '.trustcache')
    original = addon['read'](bundle)
    require(len(original) == len({key for key, _, _ in original}), 'duplicate addon files')
    old, = [data for key, mode, data in original if key == service and mode == 0o755]
    build = json.loads((stage / 'service/build.json').read_text())
    executable = stage / 'service/adrenoprobed'
    require(hashlib.sha256(old).hexdigest() == build['original'] and digest(executable) == build['sha256'],
            'debug daemon identity')
    binary = executable.read_bytes()
    cdhash = daily['executable_cdhash'](binary, expected_shift=12)
    modules, hashes = daily['trust_hashes'](trust)
    require(cdhash not in hashes, 'duplicate service')
    updated = [(key, mode, binary if key == service else data) for key, mode, data in original]
    addon['write'](bundle, updated)
    signed = work / 'trust.bundle'
    run(sys.executable, core / 'trust-append-module.py', trust, signed, cdhash)
    signed.replace(trust)
    expected = before.copy()
    for path in (bundle, trust):
        name = path.relative_to(files).as_posix()
        run('mcopy', '-o', '-i', work / 'ramdisk', path, '::/' + name)
        expected[name] = digest(path)
    pending = work / candidate.name
    subprocess.run([sys.executable, root / 'wifi-ajfix/mkbootimg.py', *args, '-o', pending], cwd=work, check=True)
    require(pending.stat().st_size <= 192 * 1024 ** 2, 'boot image size')
    check = work / 'check'
    verified_args, after = unpack(pending, check)
    require(verified_args == args and digest(check / 'kernel') == digest(work / 'kernel'), 'firmware and header')
    require(after == expected and digest(check / 'ramdisk') == digest(work / 'ramdisk'), 'payload readback')
    final = check / 'files'
    require(addon['read'](final / (kernel + '.gpuaddon')) == updated, 'signed service readback')
    new_modules, new_hashes = daily['trust_hashes'](final / (kernel + '.trustcache'))
    require(new_modules[:-1] == modules and new_hashes == hashes | {cdhash} and
            daily['trust_module_hashes'](new_modules[-1]) == {cdhash}, 'service trust inventory')
    manifest = dict(tag=tag, image=candidate.name, image_sha256=digest(pending), image_bytes=pending.stat().st_size,
                    baseline=baseline.name, baseline_sha256=base_sha, boot_configuration=boot,
                    args=flags, watchdog_image_suffix=True, kernel_sha256=after[kernel], before=before, payload=after,
                    service=build, cdhash=cdhash, addon_files=len(updated), packer_sha256=digest(Path(__file__)))
    pending.replace(candidate)
    (stage / f'{tag}.manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(candidate.name, manifest['image_sha256'])


with tempfile.TemporaryDirectory(dir=stage) as folder:
    pack(Path(folder))

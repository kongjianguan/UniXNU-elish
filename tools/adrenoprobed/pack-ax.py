import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

from build import root
from hil_payload import addon, config, core, daily, digest, kernel, require, run, seal, unpack

tools = Path(__file__).resolve().parent
tag = sys.argv[1]
if not re.fullmatch(r'ax-[a-z0-9-]{1,42}', tag):
    raise ValueError('Invalid image tag')
stage = root / '.local/images' / tag
baseline = root / '.local/images/p1-all-v7/p1-all-v7-debug-hil.img'
candidate = stage / f'{tag}-debug-hil.img'
service = 'bin/adrenoprobed'


def pack(work):
    require(tag == stage.name and not candidate.exists(), 'invalid or reused tag')
    base_sha = digest(baseline)
    require(base_sha == 'bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133', 'P1-v7 identity')
    args, before = unpack(baseline, work)
    boot = tomllib.loads((work / Path(config).name).read_text())
    flags = boot['entry'][0]['args'].split()
    require(len(' '.join(flags)) <= 1000 and
            {'elish-debug=1', 'elish-gui-probe-seconds=420',
            'elish-usb-log=1'}.issubset(flags) and 'cs_enforcement_disable=1' not in flags, 'boot arguments')
    bundle = work / 'kernel.macho.gpuaddon'
    trust = work / 'kernel.macho.trustcache'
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
    pending, check, after = seal(work, candidate, args, before, updated)
    new_modules, new_hashes = daily['trust_hashes'](check / trust.name)
    require(new_modules[:-1] == modules and new_hashes == hashes | {cdhash} and
            daily['trust_module_hashes'](new_modules[-1]) == {cdhash}, 'service trust inventory')
    manifest = dict(tag=tag, image=candidate.name, image_sha256=digest(pending), image_bytes=pending.stat().st_size,
                    baseline=baseline.name, baseline_sha256=base_sha, boot_configuration=boot,
                    args=flags, watchdog_image_suffix=True, kernel_sha256=after[kernel], before=before, payload=after,
                    service=build, cdhash=cdhash, addon_files=len(updated), packer_sha256=digest(Path(__file__)),
                    packing_inputs={'tools/adrenoprobed/hil_payload.py': digest(tools / 'hil_payload.py')} |
                    {str((core / name).relative_to(root)): digest(core / name) for name in (
                        'unpack_bootimg.py', 'mkbootimg.py', 'addon-add-dir.py', 'pack-b2-daily-addon.py',
                        'trust-append-module.py')})
    pending.replace(candidate)
    (stage / f'{tag}.manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(candidate.name, manifest['image_sha256'])


disk = root / 'scripts/elish_disk.py'
with disk.open() as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    subprocess.run([sys.executable, '-B', disk, '--dry-run', '--peak-mib', '640'], check=True)
    stage.mkdir()
    os.environ['TMPDIR'] = str(stage)
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    subprocess.run([sys.executable, '-B', tools / 'build.py', stage], check=True)
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        pack(Path(folder))
    subprocess.run([sys.executable, '-B', tools / 'check-ax.py', stage], check=True)

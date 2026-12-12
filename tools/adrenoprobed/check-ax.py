import json
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tomllib

import tomli_w

from build import digest, entitlements, original, permissions, root

tools = Path(__file__).resolve().parent
invariants = runpy.run_path(str(root / 'scripts/verify-release-invariants.py'))
folder = Path(sys.argv[1]).resolve()
tag = folder.name
manifest = json.loads((folder / f'{tag}.manifest.json').read_text())
baseline = root / '.local/images/p1-all-v7/p1-all-v7-debug-hil.img'
candidate = folder / f'{tag}-debug-hil.img'
executable = folder / 'service/adrenoprobed'
service = json.loads((folder / 'service/build.json').read_text())
kernel = 'EFI/UniXNU/Payloads/kernel.macho'
addon = kernel + '.gpuaddon'
trust = kernel + '.trustcache'
before = manifest['before']
after = manifest['payload']
checks = []


def require(rule, condition):
    if not condition:
        raise ValueError(rule)
    checks.append(dict(rule=rule, verdict='PASS'))


require('P1-v7', digest(baseline) == manifest['baseline_sha256'] ==
        'bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133')
require('candidate', manifest['tag'] == tag and manifest['image'] == candidate.name and
        digest(candidate) == manifest['image_sha256'] and
        0 < candidate.stat().st_size == manifest['image_bytes'] <= invariants['MAX_IMAGE_BYTES'])
require('packer', digest(tools / 'pack-ax.py') == manifest['packer_sha256'])
require('service', service == manifest['service'] and digest(executable) == service['sha256'] and
        service['original'] == digest(original))
subprocess.run(['codesign', '--verify', '--strict', executable], check=True)
signature = subprocess.check_output(['codesign', '-dvvv', executable], text=True, stderr=subprocess.STDOUT)
require('service signature', 'CDHash=' + manifest['cdhash'] in signature.splitlines())
grants = plistlib.loads(permissions.read_bytes())
require('accessibility entitlement', entitlements(executable) == grants | {'com.apple.accessibility.api': True})
entries = service['inputs'] | manifest['packing_inputs']
for name, sha in entries.items():
    require(name, digest(root / name) == sha)
template = root / '.local/dag-bangdream/release/evidence/release-recipe.toml'
recipe = tomllib.loads(template.read_text())
require('payload inventory', set(before) == set(after) == set(recipe['payload']['files']))
require('P1-v7 kernel', before[kernel] == after[kernel] == manifest['kernel_sha256'] ==
        '343d5bcafc26ce0d873f5461ea09b49928598e9c9166640db380130584f447a8')
changes = sorted(key for key in before if before[key] != after[key])
require('debug service and trust only', changes == [addon, trust])
require('seed', after['EFI/UniXNU/Payloads/scratch-data.img'] == recipe['payload']['seed_sha256'])
boot = manifest['boot_configuration']
flags = boot['entry'][0]['args']
require('watchdog configuration', flags.split() == manifest['args'] and
        len(flags.encode('ascii')) <= recipe['safety']['boot_args_max'] and
        set(recipe['boot_args']['variant']['-debug-hil.img'].values()).issubset(flags.split()))
binary = candidate.read_bytes()
markers = {key: key.encode() in binary for key in ('[elish-boot] wdt early arm', 'elish-gui-probe-seconds=420',
                                                    'elish-debug=1', 'elish-usb-log=1')}
require('watchdog readback', all(markers.values()) and flags.encode() in binary)
patch = 'tools/adrenoprobed/elish-ax.patch'
entries['tools/adrenoprobed/pack-ax.py'] = manifest['packer_sha256']
inputs = {name: dict(path=name, sha256=sha) for name, sha in entries.items()}
inputs['baseline'] = dict(path=str(baseline.relative_to(root)), sha256=manifest['baseline_sha256'])
inputs['service'] = dict(path=str(executable.relative_to(root)), sha256=service['sha256'])
recipe['input'] = inputs
recipe['patches'] = dict(closed_inventory=[patch])
recipe['component'] = {
    addon: dict(path=addon, scripts=sorted(inputs.keys() - {patch}), patches=[patch]),
    trust: dict(path=trust, scripts=['baseline', 'service', 'tools/adrenoprobed/pack-ax.py']),
}
recipe_file = folder / 'release-recipe.toml'
recipe_file.write_bytes(tomli_w.dumps(recipe).encode())
target = dict(image=candidate.name, image_sha256=manifest['image_sha256'], boot_configuration=boot,
              artifacts=after, binary_markers=markers, image_bytes=len(binary))
report = dict(target=target, baseline=dict(image=baseline.name, image_sha256=manifest['baseline_sha256'],
              artifacts=before), recipe_sha256=digest(recipe_file), changes=changes, checks=checks,
              touch_surface='debug_tooling', verdict='PASS', blocks=0, summary='PASS (0 blocks)')
stage = folder / 'report.json'
stage.write_text(json.dumps(report, indent=2) + '\n')
result = invariants['verify_release_invariants'](recipe_file, candidate_path=candidate, baseline_path=baseline,
                                                patch_roots=[root], stage1_report_path=stage)
(folder / 'invariants-receipt.json').write_text(json.dumps(result, indent=2) + '\n')
if result['blocks']:
    raise ValueError(result['block_details'])
print(candidate, len(checks), 'checks', result['summary'])

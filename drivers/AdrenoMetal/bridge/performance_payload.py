import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

from hil_payload import config, daily, digest, kernel, require
from metal_bundle import root

images = root / '.local/images'
p2 = images / 'p2-v11'
p2_image = p2 / 'p2-v11-debug-hil.img'
p2_sha = 'ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42'
ax = root / 'tools/adrenoprobed'
debug_args = {'elish-gui-probe-seconds': 'elish-gui-probe-seconds=420', 'elish-usb-log': 'elish-usb-log=1'}
game_args = {**debug_args, 'elish-gui-probe-seconds': 'elish-gui-probe-seconds=480'}
nodog_args = {'elish-gui-probe-seconds': 'elish-gui-probe-seconds=0', 'elish-usb-log': 'elish-usb-log=0'}


def record(paths):
    return {str(path.relative_to(root)): digest(path) for path in paths}


def kernel_inputs(tag, work):
    require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{1,47}', tag), 'kernel tag')
    folder = images / tag
    binary = folder / 'kernel.macho'
    manifest = folder / (tag + '.manifest.json')
    xnu = folder / (tag + '.xnu.json')
    source = folder / (tag + '.source.sha256')
    sums = folder / 'inputs.sha256'
    identity = json.loads(manifest.read_text())
    proof = json.loads(xnu.read_text())
    sha = digest(binary)
    require(identity['tag'] == tag and identity['kernel_sha256'] == proof['kernel_sha256'] == sha and
            identity['image_sha256'] == proof['image_sha256'] and identity['watchdog_image_suffix'] and
            identity['kernel_bytes'] == binary.stat().st_size and
            set(debug_args.values()).issubset(identity['args']), 'kernel receipt')
    symbols = subprocess.check_output(['nm', binary], text=True)
    for suffix in ('cpu', 'threads', 'gpu', 'display'):
        require(' _elish_performance_' + suffix + '\n' in symbols, 'kernel sampling symbol ' + suffix)
    scripts = root / 'scripts'
    wsl = scripts / 'wsl'
    listed = [scripts / 'elish_disk.py', scripts / 'elish_status_gate.py',
              wsl / 'debug-hil-build.sh', wsl / 'verify-elish-source.sh', wsl / 'verify-xnu-inputs.py',
              root / 'sprints/20261211/fence-tri-state/fence-tri-state.patch',
              root / 'sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch',
              root / 'sprints/20261212/p0-watchdog-amfi/early-watchdog.patch']
    listed.extend(wsl / 'patches' / (name + '.patch') for name in [
        'elish-c581af2', 'elish-ufs-input', 'elish-sensor-policy', 't970-memory-outside-pages',
        'elish-venus', 'elish-display-pace', 'elish-display-sync', 'elish-performance', 'elish-p1-inputs', 'elish-audio-hal'])
    performance = wsl / 'performance'
    with tempfile.TemporaryDirectory(dir=work) as name:
        staged = Path(name)
        for path in listed:
            (staged / path.name).symlink_to(path)
        (staged / 'performance').symlink_to(performance, target_is_directory=True)
        subprocess.run(['shasum', '-a', '256', '-c', sums], cwd=staged, check=True, stdout=subprocess.DEVNULL)
    files = [*listed, *sorted(p for p in performance.iterdir() if p.is_file()),
             scripts / 'build-performance-kernel.sh', Path(__file__).resolve(),
             binary, manifest, xnu, source, sums, folder / (tag + '.build.log')]
    return binary, record(files)


def prepare(work, tag, before, variant):
    require(variant in (debug_args, game_args, nodog_args), 'P2 boot variant')
    proof = p2 / 'p2-v11.manifest.json'
    identity = json.loads(proof.read_text())
    require(identity['image_sha256'] == p2_sha and identity['payload'] == before and
            identity['kernel_sha256'] == before[kernel] and identity['loader']['preserved_modules'] == 111 and
            before[kernel + '.adt'] == '2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b', 'P2 baseline')
    binary, inputs = kernel_inputs(tag, work)
    cfg = work / Path(config).name
    text = cfg.read_text()
    boot = tomllib.loads(text)
    entry = boot['entry'][0]
    arg = 'elish-hil-run=' + before[kernel][:16]
    require(entry['args'].split() == identity['args'] and text.count(arg) == 1 and
            {'vsync-fixed=1', 'elish-d5500=1', 'elish-hil=normal', arg}.issubset(identity['args']), 'P2 arguments')
    replacements = {arg: 'elish-hil-run=' + digest(binary)[:16]}
    for name, original in debug_args.items():
        require([flag for flag in identity['args'] if flag.startswith(name + '=')] == [original]
                and text.count(original) == 1, 'P2 ' + name)
        replacements[original] = variant[name]
    original_args = entry['args']
    require(text.count(original_args) == 1, 'P2 boot argument block')
    entry['args'] = ' '.join(replacements.get(flag, flag) for flag in identity['args'])
    cfg.write_text(text.replace(original_args, entry['args']))
    require(tomllib.loads(cfg.read_text()) == boot, 'kernel run identity')
    monitor = root / '.local/scene-app/elish-performanced'
    subprocess.run([sys.executable, '-B', ax / 'build.py', work.parent, '--monitor', monitor], check=True)
    service = work.parent / 'service/adrenoprobed'
    receipt = service.with_name('build.json')
    details = json.loads(receipt.read_text())
    subprocess.run(['codesign', '--verify', '--strict', service], check=True)
    data = service.read_bytes()
    cdhash = daily['executable_cdhash'](data, expected_shift=12)
    require(digest(service) == details['sha256'] and b' worst_us=' in data and
            b'AXRuntime.framework' in data and b'AX activate' in data, 'AX executable')
    inputs.update(record([proof, receipt, service]))
    inputs.update(details['inputs'])
    return binary, boot, inputs, cdhash, service.read_bytes()


def check_addon(content, identity):
    for key, sha in identity['venus'].items():
        require(hashlib.sha256(content[key]).hexdigest() == sha, 'Venus ' + key)
    require('bin/adrenoprobed' in content and 'xpc/launchd.plist' in content, 'P2 services')

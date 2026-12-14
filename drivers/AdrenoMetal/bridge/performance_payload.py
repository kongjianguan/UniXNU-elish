import hashlib
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import tomllib

from hil_payload import addon, config, core, daily, digest, kernel, require, run, unpack
from metal_bundle import root

images = root / '.local/images'
p1_image = images / 'p1-all-v7/p1-all-v7-debug-hil.img'
audio_bundle = 'audio/T970Audio.driver'
audio_executable = 'audio/T970Audio.driver/T970Audio'
audio_sources = root / '.local/t970-hal-src'
p2 = images / 'p2-v11'
p2_image = p2 / 'p2-v11-debug-hil.img'
p2_sha = 'ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42'
adt_tool = root / '.local/elish-display/b2-persist/adt-chosen.py'
adt_sha = '2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b'
memory_window = 4 << 30
ax = root / 'tools/adrenoprobed'
debug_args = {'elish-gui-probe-seconds': 'elish-gui-probe-seconds=420', 'elish-usb-log': 'elish-usb-log=1'}
game_args = {**debug_args, 'elish-gui-probe-seconds': 'elish-gui-probe-seconds=480'}
nodog_args = {'elish-gui-probe-seconds': 'elish-gui-probe-seconds=0', 'elish-usb-log': 'elish-usb-log=0'}


def record(paths):
    return {str(path.relative_to(root)): digest(path) for path in paths}


def memory_tree(path, *, readback=False):
    require(digest(adt_tool) == '7b9412f3857dbbfae399c9b4cd62ca5bce6deeaf1806454d984b39d05e69eee9', 'ADT reader')
    blob = path.read_bytes()
    properties, _ = runpy.run_path(str(adt_tool))['find_chosen'](blob)
    chosen = {name: value for name, value, _ in properties}
    require(len(chosen) == len(properties) and 'darwinboot-memory-excluded' not in chosen, 'contiguous memory window')
    require(chosen['dram-base'] == struct.pack('<Q', 0x80000000) and
            chosen['dram-size'] == struct.pack('<Q', 0x17cc00000) and
            chosen['darwinboot-memory-outside'] == bytes(16 * 16) and
            list(struct.iter_unpack('<QQ', chosen['darwinboot-memory-outside-kept'])) == [
                (0x86e00000, 0x500000), (0xbcc00000, 0x3400000), (0xffc00000, 0x20000)], 'elish RAM reservations')
    offset, = [pos for name, _, pos in properties if name == 'darwinboot-memory-size']
    previous = struct.pack('<Q', 0xe0000000)
    target = struct.pack('<Q', memory_window)
    require(chosen['darwinboot-memory-size'] == (target if readback else previous), 'DarwinBoot window')
    original = blob[:offset] + previous + blob[offset + len(previous):]
    require(hashlib.sha256(original).hexdigest() == adt_sha, 'original ADT identity')
    if not readback:
        path.write_bytes(blob[:offset] + target + blob[offset + len(target):])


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
    for suffix in ('cpu', 'threads', 'gpu', 'display', 'touch', 'irq', 'controller', 'audio'):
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
            before[kernel + '.adt'] == adt_sha, 'P2 baseline')
    binary, inputs = kernel_inputs(tag, work)
    cfg = work / Path(config).name
    text = cfg.read_text()
    boot = tomllib.loads(text)
    entry = boot['entry'][0]
    arg = 'elish-hil-run=' + before[kernel][:16]
    require(entry['args'].split() == identity['args'] and text.count(arg) == 1 and
            {'vsync-fixed=1', 'elish-d5500=1', 'elish-hil=normal', 'memory-outside=1',
             'memory-outside-floor=0xb1400000', 'boot-payload-release=1', arg}.issubset(identity['args']), 'P2 arguments')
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


def restore_audio(work, tag, previous, identity):
    source_list = (images / tag / (tag + '.source.sha256')).read_text().splitlines()
    inputs = [p1_image]
    for name, sha in {
        'hal/T970AudioPlugIn.c': '6eb5ba741277dc52d75bbc069730d0e36ccc6c741145d8b9b7f64083a15f485f',
        'package/T970AudioAbi.h': '6f7e33aab4f740844877b05a21d0252e74348078f3bc80d79c4a844daf587a95',
    }.items():
        path = audio_sources / name
        require(digest(path) == sha and f'{sha}  {name}' in source_list, name)
        inputs.append(path)
    image_sha = digest(p1_image)
    require(image_sha == 'bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133', 'P1-v7 audio image')
    with tempfile.TemporaryDirectory(dir=work) as folder:
        source = Path(folder)
        _, payload = unpack(p1_image, source)
        components = {name: payload[kernel + '.' + name] for name in ('gpuaddon', 'trustcache')}
        require(components == {
            'gpuaddon': 'ba0d210147ae06455e88741afaf3aebe81b1eb89316b43d05e4d7f116fa5e652',
            'trustcache': '05684ceff9a1487b702a96ce804d99410b98ddb9a853ec28326c02524dd82b7f',
        }, 'P1-v7 audio components')
        donor = addon['read'](source / 'kernel.macho.gpuaddon')
        donor_modules, donor_hashes = daily['trust_hashes'](source / 'kernel.macho.trustcache')
    old, = [data for key, mode, data in previous if key == audio_executable and mode == 0o755]
    require(hashlib.sha256(old).hexdigest() == 'c34eb53ec20e3155aa4833673bc5de76750af2d78f1e0d14e7a95be38832f2e3',
            'P2 audio HAL')
    executable, = [data for key, mode, data in donor if key == audio_executable and mode == 0o755]
    sha = hashlib.sha256(executable).hexdigest()
    cdhash = daily['executable_cdhash'](executable, expected_shift=12)
    require(sha == '935c0dac685b75978e88bba1bd02e6d8b20e91226c7257ffe95dcbd3b365e50d' and
            cdhash == '4698331447b2768ed450ed7603e19c74239a3c86', 'P1-v7 audio HAL')
    expected = [(key, mode, executable if key == audio_executable else data)
                for key, mode, data in previous if key not in identity['venus']]
    require(len(identity['venus']) == 13 and sorted(expected) == sorted(donor), 'P1-v7 addon inventory')

    # P2 在共有模块后追加了 MediaProbe，保留其位置，再追加 P1 的独立音频模块。
    trust = work / 'kernel.macho.trustcache'
    modules, hashes = daily['trust_hashes'](trust)
    media = identity['media_probe']['cdhash']
    require(modules[:-1] == donor_modules[:-1] and daily['trust_module_hashes'](modules[-1]) == {media} and
            daily['trust_module_hashes'](donor_modules[-1]) == {cdhash} and cdhash not in hashes and
            donor_hashes | {media} == hashes | {cdhash}, 'P1-v7 audio trust inventory')
    signed = work / 'audio.trustcache'
    run(sys.executable, core / 'trust-append-module.py', trust, signed, cdhash)
    merged, trusted = daily['trust_hashes'](signed)
    require(merged == modules + [donor_modules[-1]] and trusted == hashes | {cdhash}, 'P1-v7 audio trust module')
    signed.replace(trust)
    receipt = dict(image_sha256=image_sha, components=components, sha256=sha, cdhash=cdhash)
    return executable, receipt, record(inputs)


def verify_audio(work, entries, receipt):
    expected = {audio_executable: 0o755, audio_bundle + '/Info.plist': 0o644,
                audio_bundle + '/_CodeSignature/CodeResources': 0o644}
    for key, mode, data in entries:
        if key.startswith(audio_bundle + '/'):
            require(expected.pop(key) == mode, 'audio HAL permissions')
            path = work / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(mode)
    require(not expected, 'audio HAL bundle inventory')
    subprocess.run(['codesign', '--verify', '--strict', work / audio_bundle], check=True)
    executable = work / audio_executable
    return (digest(executable) == receipt['sha256'] and
            daily['executable_cdhash'](executable.read_bytes(), expected_shift=12) == receipt['cdhash'])

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

from hil_payload import addon, config, core, daily, digest, kernel, require, run, unpack
from metal_bundle import root

sys.path.insert(0,str(root/'scripts/wsl'))
import elish_watchdog as watchdog

images = root / '.local/images'
p1_image = images / 'p1-all-v7/p1-all-v7-debug-hil.img'
audio_bundle = 'audio/T970Audio.driver'
audio_executable = 'audio/T970Audio.driver/T970Audio'
audio_sources = root / '.local/t970-hal-src'
p2 = images / 'p2-v11'
p2_image = p2 / 'p2-v11-debug-hil.img'
p2_sha = 'ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42'
adt_sha = '2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b'
ax = root / 'tools/adrenoprobed'
debug_args = watchdog.variant(420)
nodog_args = {'elish-gui-probe-seconds': 'elish-gui-probe-seconds=0', 'elish-usb-log': 'elish-usb-log=0'}
controlled_args = {watchdog.PROBE, watchdog.PROFILE, watchdog.USB, watchdog.DEBUG,
                   'elish-hil-run', 'memory-outside-floor'}
arg_token = re.compile(r'[!-~]+')


def nm_tool():
    for name in ('llvm-nm-20', 'llvm-nm', 'nm'):
        path = shutil.which(name)
        if path:
            return path
    raise ValueError('kernel symbol tool')


def kernel_args_delta(identity):
    delta = identity.get('args_delta')
    require(isinstance(delta, list), 'kernel args delta list')
    args = identity.get('args')
    require(isinstance(args, list) and all(isinstance(arg, str) for arg in args), 'kernel args list')
    tokens = []
    for token in delta:
        require(isinstance(token, str) and arg_token.fullmatch(token), 'kernel args delta syntax')
        name, separator, value = token.partition('=')
        require(re.fullmatch(r'-?[A-Za-z0-9][A-Za-z0-9_.-]*', name) and
                (not separator or value) and name not in controlled_args, 'kernel args delta name')
        require(token in args, 'kernel args delta identity')
        tokens.append(token)
    names = [token.partition('=')[0] for token in tokens]
    require(len(names) == len(set(names)), 'kernel args delta duplicate')
    return tokens


def merge_kernel_args(flags, extra):
    result = list(flags)
    known = {flag.partition('=')[0]: flag for flag in result}
    for token in extra:
        name = token.partition('=')[0]
        require(known.get(name, token) == token, 'kernel args delta conflict')
        if name not in known:
            result.append(token)
            known[name] = token
    return result


def verify_kernel_args(manifest, identity):
    delta = kernel_args_delta(identity)
    args = manifest.get('args')
    require(isinstance(args, list) and all(isinstance(arg, str) for arg in args), 'manifest args list')
    require(manifest.get('args_delta') == delta and
            all(args.count(token) == 1 for token in delta), 'kernel args delta receipt')
    return delta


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
            identity['kernel_bytes'] == binary.stat().st_size, 'kernel receipt')
    watchdog.check_args(identity['args'])
    data=binary.read_bytes()
    watchdog.check_kernel(data)
    require(b'[elish-gpu-app] verified Yuanshen 1277' in data,'GPU application build')
    require(f'{watchdog.SOURCE_SHA}  drivers/ElishUfs/ElishUfs.cpp' in source.read_text().splitlines(),
            'R45 ElishUfs source')
    require(f'{watchdog.PATCH_SHA}  {Path(watchdog.PATCH).name}' in sums.read_text().splitlines(),
            'R45 patch receipt')
    symbols = subprocess.check_output([nm_tool(), binary], text=True)
    for suffix in ('cpu', 'threads', 'gpu', 'display', 'touch', 'irq', 'controller', 'audio'):
        require(' _elish_performance_' + suffix + '\n' in symbols, 'kernel sampling symbol ' + suffix)
    scripts = root / 'scripts'
    wsl = scripts / 'wsl'
    patches = {row['id']: row['sha256'] for row in proof['patches']}
    require(patches.get('elish-encode-prime') == digest(wsl / 'patches/elish-encode-prime.patch') and
            patches.get('elish-fairplay') == digest(wsl / 'patches/elish-fairplay.patch') and
            b'[elish-encode-prime]' in data and b'com_apple_driver_FairPlayIOKit' in data and
            b'AvpFairPlayDriver' in data, 'prime and FairPlay kernel')
    listed = [scripts / 'elish_disk.py', scripts / 'elish_status_gate.py',
              wsl / 'elish_watchdog.py', root / watchdog.PATCH,
              wsl / 'debug-hil-build.sh', wsl / 'verify-elish-source.sh', wsl / 'verify-xnu-inputs.py', wsl / 'update-appsync-stamp.py',
              root / 'sprints/20261211/fence-tri-state/fence-tri-state.patch',
              root / 'sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch',
              root / 'sprints/20261212/p0-watchdog-amfi/early-watchdog.patch']
    listed.extend(wsl / 'patches' / (name + '.patch') for name in [
        'elish-c581af2', 'elish-ufs-input', 'elish-sensor-policy', 't970-memory-outside-pages',
        'elish-venus', 'elish-display-pace', 'elish-display-sync', 'elish-performance', 'elish-p1-inputs', 'elish-audio-hal',
        'elish-managed-ram', 'elish-gpu-budget', 'elish-gpu-application', 'elish-appsync', 'elish-encode-prime'])
    expected_ram = digest(wsl / 'patches/elish-managed-ram.patch')
    require([p['sha256'] for p in proof['patches'] if p['id'] == 'elish-managed-ram'] == [expected_ram] and
            b'[elish-ram] watchdog=' in data, 'managed RAM build')
    performance = wsl / 'performance'
    with tempfile.TemporaryDirectory(dir=work) as name:
        staged = Path(name)
        for path in listed:
            (staged / path.name).symlink_to(path)
        (staged / 'performance').symlink_to(performance, target_is_directory=True)
        module = staged / 'ElishFairPlay'
        module.mkdir()
        for source, target in (
            (root / 'drivers/ElishFairPlay/ElishFairPlay.cpp', 'ElishFairPlay.cpp'),
            (root / 'drivers/ElishFairPlay/ElishFairPlayProtocol.cpp', 'ElishFairPlayProtocol.cpp'),
            (root / 'drivers/ElishFairPlay/ElishFairPlayProtocol.h', 'ElishFairPlayProtocol.h'),
            (wsl / 'patches/elish-fairplay.patch', 'elish-fairplay.patch'),
        ):
            shutil.copyfile(source, module / target)
        subprocess.run(['bash', '-c', 'shasum -a 256 -- *.cpp *.h *.patch >inputs.sha256'],
                       cwd=module, check=True)
        client = staged / 'FairPlayClient'
        client.mkdir()
        for source in (wsl / 'fairplay-client.py', wsl / 'pack-appsync.py'):
            shutil.copyfile(source, client / source.name)
        subprocess.run([sys.executable, '-B', str(wsl / 'fairplay-client.py'), 'stage', str(client)],
                       cwd=root, env=dict(os.environ, TMPDIR=str(client)), check=True)
        subprocess.run(['bash', '-c', 'shasum -a 256 -- *.py adrenoprobed build.json >inputs.sha256'],
                       cwd=client, check=True)
        subprocess.run(['shasum', '-a', '256', '-c', str(sums)], cwd=staged, check=True,
                       stdout=subprocess.DEVNULL)
        client_record = json.loads((client / 'build.json').read_text())
        fairplay = identity.get('fairplay_client')
        require(isinstance(fairplay, dict) and client_record ==
                {key: value for key, value in fairplay.items() if key in client_record} and
                identity.get('fairplay_inputs_sha256') == digest(module / 'inputs.sha256') and
                all(digest(root / name) == value for name, value in client_record['inputs'].items()),
                'FairPlay inputs')
    fairplay_sources = [root / 'drivers/ElishFairPlay/ElishFairPlay.cpp',
                        root / 'drivers/ElishFairPlay/ElishFairPlayProtocol.cpp',
                        root / 'drivers/ElishFairPlay/ElishFairPlayProtocol.h',
                        wsl / 'stage-fairplay.sh', wsl / 'fairplay-client.py', wsl / 'pack-appsync.py',
                        wsl / 'macho_sign.py', wsl / 'patches/elish-fairplay.patch',
                        wsl / 'patches/elish-fairplay-client.patch']
    client_inputs = [root / name for name in sorted(identity['fairplay_client']['inputs'])]
    files = [*listed, *sorted(p for p in performance.iterdir() if p.is_file()),
             *fairplay_sources, *client_inputs,
             scripts / 'build-performance-kernel.sh', Path(__file__).resolve(),
             binary, manifest, xnu, source, sums, folder / (tag + '.build.log')]
    return binary, record(files), kernel_args_delta(identity)


def prepare(work, tag, before, variant):
    if variant!=nodog_args:
        seconds=int(variant['elish-gui-probe-seconds'].split('=')[1])
        require(variant==watchdog.variant(seconds),'P2 boot variant')
    proof = p2 / 'p2-v11.manifest.json'
    identity = json.loads(proof.read_text())
    require(identity['image_sha256'] == p2_sha and identity['payload'] == before and
            identity['kernel_sha256'] == before[kernel] and identity['loader']['preserved_modules'] == 111 and
            before[kernel + '.adt'] == adt_sha, 'P2 baseline')
    binary, inputs, extra = kernel_inputs(tag, work)
    cfg = work / Path(config).name
    text = cfg.read_text()
    boot = tomllib.loads(text)
    entry = boot['entry'][0]
    arg = 'elish-hil-run=' + before[kernel][:16]
    require(entry['args'].split() == identity['args'] and text.count(arg) == 1 and
            {'vsync-fixed=1', 'elish-d5500=1', 'elish-hil=normal', 'memory-outside=1',
             'memory-outside-floor=0xb1400000', 'boot-payload-release=1', arg}.issubset(identity['args']), 'P2 arguments')
    replacements = {arg: 'elish-hil-run=' + digest(binary)[:16],
                    'memory-outside-floor=0xb1400000': 'memory-outside-floor=0x85e00000'}
    for name, original in debug_args.items():
        require([flag for flag in identity['args'] if flag.startswith(name + '=')] == [original]
                and text.count(original) == 1, 'P2 ' + name)
        replacements[original] = variant[name]
    original_args = entry['args']
    require(text.count(original_args) == 1, 'P2 boot argument block')
    watchdog.check_args(identity['args'],420)
    flags=[replacements.get(flag,flag) for flag in identity['args']]
    if watchdog.PROFILE in variant:
        flags.append(variant[watchdog.PROFILE])
    flags = merge_kernel_args(flags, extra)
    if variant!=nodog_args:
        watchdog.check_args(flags,seconds)
    entry['args']=' '.join(flags)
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

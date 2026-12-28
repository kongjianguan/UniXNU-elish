#!/usr/bin/env python3
"""Combine the qualified Elish addons and build a single RAM Data launchd cache."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import runpy
import struct
import subprocess
import sys


AUDIO_SYSTEM_BUNDLE = 'audio/BTAudioHALPlugin.driver'
JOB_PREFIX = '/System/Library/LaunchDaemons/'
JETSAM_ADDON_PATH = 'daemons/com.apple.jetsamproperties.J120.plist'
METAL_BUNDLE = 'addons/NativeAdrenoMetal.bundle/'
METAL_ADDON_PATH = METAL_BUNDLE + 'NativeAdrenoMetal'
METAL_RESOURCES = ('Info.plist', 'gpu-build.json', 'libvulkan_freedreno.dylib', '_CodeSignature/CodeResources')
JETSAM_PEERS = {
    'org.unixnu.wifi.supplicant': ('com.apple.wifid', 140),
    'org.unixnu.bluetooth.bluetool': ('com.apple.bluetoothd', 120),
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def signed_slots(signature):
    magic, length, count = struct.unpack_from('>III', signature)
    require(magic == 0xFADE0CC0 and 12 + 8 * count <= length <= len(signature),
            'Invalid signature SuperBlob')
    slots = {}
    for slot, offset in struct.iter_unpack('>II', signature[12:12 + 8 * count]):
        require(slot not in slots and 12 + 8 * count <= offset <= length - 8,
                'Invalid signature slot')
        size = struct.unpack_from('>I', signature, offset + 4)[0]
        require(8 <= size <= length - offset, 'Invalid signature slot length')
        slots[slot] = signature[offset:offset + size]
    return slots


def page_hashes(data, page_size):
    return b''.join(hashlib.sha256(data[i:i + page_size]).digest()
                    for i in range(0, len(data), page_size))


def cdhash(directory, data, *, system=False):
    magic, length, _, _, offset, _, _, pages, limit, size, kind, _, shift = struct.unpack_from(
        '>9I4B', directory)
    require(magic == 0xFADE0C02 and length == len(directory) and size == 32 and kind == 2
            and limit <= len(data) and shift in (12, 14)
            and (offset + pages * size <= length if system else offset + pages * size == length),
            'Unexpected CodeDirectory format')
    require(page_hashes(data[:limit], 1 << shift) == directory[offset:offset + pages * size],
            'CodeDirectory page hashes do not match')
    return hashlib.sha256(directory).hexdigest()[:40]


def sign_cache(data, template):
    # Match the detached ad hoc format accepted by 21H461's launchd cache loader.
    slots = signed_slots(template)
    require(set(slots) == {0, 2, 0x10000, 0x10001}, 'Unexpected launchd signature slots')
    offset = struct.unpack_from('>I', slots[0], 16)[0]
    prefix = bytearray(slots[0][:offset])
    hashes = page_hashes(data, 4096)
    struct.pack_into('>I', prefix, 4, offset + len(hashes))
    struct.pack_into('>II', prefix, 28, len(hashes) // 32, len(data))
    slots[0] = bytes(prefix) + hashes
    slots[0x10001] = slots[0x10001][:8] + hashlib.sha1(data).digest()
    index = bytearray()
    body = bytearray()
    for slot, content in slots.items():
        index += struct.pack('>II', slot, 12 + 8 * len(slots) + len(body))
        body += content
    signature = struct.pack('>III', 0xFADE0CC0, 12 + len(index) + len(body), len(slots))
    return signature + index + body


def executable_signature(data):
    require(data[:4] == b'\xcf\xfa\xed\xfe', 'Expected a signed 64-bit Mach-O')
    cursor = 32
    count = struct.unpack_from('<I', data, 16)[0]
    for _ in range(count):
        command, size = struct.unpack_from('<II', data, cursor)
        require(size >= 8 and cursor + size <= len(data), 'Invalid Mach-O load command')
        if command == 0x1D:
            offset, length = struct.unpack_from('<II', data, cursor + 8)
            return offset, signed_slots(data[offset:offset + length])
        cursor += size
    raise SystemExit('Executable has no LC_CODE_SIGNATURE')


def executable_cdhash(data, *, expected_shift=None):
    offset, slots = executable_signature(data)
    require(struct.unpack_from('>I', slots[0], 32)[0] == offset,
            'Signature does not cover the full executable')
    require(not any(0x1000 <= x <= 0x1005 for x in slots),
            'Executable contains alternate CodeDirectories')
    require(expected_shift is None or slots[0][39] == expected_shift, 'Unexpected executable page size')
    return cdhash(slots[0], data)


def verify_metal(data, *, expect_frontend_publish=True):
    require(struct.unpack_from('<I', data, 4)[0] == 0x0100000c and
            b'tu-debug=' in data, 'Expected the rebuilt arm64 Metal executable')
    require((b'BoPublish' in data) == expect_frontend_publish,
            'Metal frontend cache publication differs from the recipe')
    _, slots = executable_signature(data)
    require(struct.unpack_from('>I', slots[0], 12)[0] & 0x2 and
            slots.get(0x10000) in (None, bytes.fromhex('fade0b0100000008')),
            'Expected an ad-hoc Metal signature')
    return executable_cdhash(data, expected_shift=12)


def verify_metal_bundle(files, *, expect_frontend_publish=True):
    binary = files[METAL_ADDON_PATH]
    seal = files[METAL_BUNDLE + '_CodeSignature/CodeResources']
    _, slots = executable_signature(binary)
    directory = slots[0]
    offset = struct.unpack_from('>I', directory, 16)[0]
    require(struct.unpack_from('>I', directory, 24)[0] >= 3 and
            directory[offset - 96:offset - 64] == hashlib.sha256(seal).digest() and
            directory[offset - 32:offset] == hashlib.sha256(files[METAL_BUNDLE + 'Info.plist']).digest(),
            'Metal bundle resource seal or Info.plist differs from its CodeDirectory')
    resource_hashes = plistlib.loads(seal)['files2']
    for name in ('gpu-build.json', 'libvulkan_freedreno.dylib'):
        require(resource_hashes[name]['hash2'] == hashlib.sha256(files[METAL_BUNDLE + name]).digest(),
                f'Metal bundle seal does not cover {name}')
    return verify_metal(binary, expect_frontend_publish=expect_frontend_publish)


def stock_audio_cdhash(data, stock_hashes):
    offset, slots = executable_signature(data)
    matches = set()
    for slot, directory in slots.items():
        if (slot == 0 or 0x1000 <= slot <= 0x1005) and directory[37] == 2:
            require(struct.unpack_from('>I', directory, 32)[0] == offset,
                    'Stock audio signature does not cover the full executable')
            value = cdhash(directory, data, system=True)
            if value in stock_hashes:
                matches.add(value)
    require(len(matches) == 1, 'Expected one stock-trusted BTAudioHALPlugin CDHash')
    return matches.pop()


def trust_module_hashes(module):
    version, _, entries = struct.unpack_from('<I16sI', module)
    require(version == 2 and len(module) == 24 + 24 * entries, 'Invalid version-2 trust module')
    return {entry[:20].hex() for (entry,) in struct.iter_unpack('24s', module[24:]) if entry[20] == 2}


def trust_hashes(path):
    data = path.read_bytes()
    count = struct.unpack_from('<I', data)[0]
    require(0 < count <= 16, 'Invalid trust module count')
    offsets = [*struct.unpack_from(f'<{count}I', data, 4), len(data)]
    require(offsets[0] == 4 * (count + 1), 'Invalid first trust module offset')
    modules = []
    hashes = set()
    for start, end in zip(offsets, offsets[1:]):
        module = data[start:end]
        modules.append(module)
        hashes.update(trust_module_hashes(module))
    return modules, hashes


def audio_entries(bundle):
    info = plistlib.loads((bundle / 'Info.plist').read_bytes())
    require(info['CFBundleExecutable'] == 'BTAudioHALPlugin', 'Unexpected stock HAL executable name')
    require((bundle / info['CFBundleExecutable']).is_file(), 'Missing stock HAL executable')
    files = {}
    for item in sorted(bundle.rglob('*')):
        require(not item.is_symlink(), 'Stock HAL bundle contains a symlink')
        if item.is_file():
            name = item.relative_to(bundle).as_posix()
            files[f'{AUDIO_SYSTEM_BUNDLE}/{name}'] = (
                0o755 if name == info['CFBundleExecutable'] else 0o644, item.read_bytes())
    return files


def build_jetsam_policy(path):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() ==
            '2742636433d333c4440421b50892a4ad8ce628557541f55355e006bb9c545430',
            'Expected 21H461 J120 Jetsam properties')
    whole_policy = plistlib.loads(data)
    overrides = whole_policy['Version4']['Daemon']['Override']
    webkit_gpu = overrides.setdefault('com.apple.WebKit.GPU', {})
    webkit_gpu.update(ActiveSoftMemoryLimit=512, InactiveHardMemoryLimit=512)
    policy = {}
    for label, (peer, priority) in JETSAM_PEERS.items():
        require(label not in overrides and overrides[peer]['JetsamPriority'] == priority,
                f'Unexpected stock Jetsam override for {peer}')
        policy[label] = {'JetsamPriority': priority, 'EnablePressuredExit': False,
                         'ActiveSoftMemoryLimit': 64, 'InactiveHardMemoryLimit': 64}
    overrides.update(policy)
    return plistlib.dumps(whole_policy, fmt=plistlib.FMT_BINARY, sort_keys=False), policy


def verify_jetsam_jobs(cache, jetsam):
    jobs = plistlib.loads(cache)['LaunchDaemons']
    for label in jetsam:
        job = jobs[JOB_PREFIX + label + '.plist']
        require(job['Label'] == label and job['POSIXSpawnType'] == 'Interactive' and
                job['EnablePressuredExit'] is False and 'JetsamProperties' not in job,
                f'Incorrect launchd Jetsam policy for {label}')


def merge_cache(wifi, bt, addon, jetsam):
    cache = plistlib.loads(wifi)
    other = plistlib.loads(bt)
    jobs = cache['LaunchDaemons']
    bt_jobs = other['LaunchDaemons']
    prefix = JOB_PREFIX
    wifi_job = prefix + 'org.unixnu.wifi.supplicant.plist'
    stock_blue = prefix + 'com.apple.BlueTool.plist'
    blue = prefix + 'org.unixnu.bluetooth.bluetool.plist'
    daemon = prefix + 'com.apple.bluetoothd.plist'
    gpu = 'org.blu-sharky.adrenoprobed.plist'
    require(cache['VersionNumber'] == other['VersionNumber'] == 7 and
            {k: v for k, v in cache.items() if k != 'LaunchDaemons'} ==
            {k: v for k, v in other.items() if k != 'LaunchDaemons'},
            'Launchd cache metadata differs between sources')
    require({k: v for k, v in jobs.items() if k not in (wifi_job, stock_blue, daemon)} ==
            {k: v for k, v in bt_jobs.items() if k not in (blue, daemon)},
            'Source caches differ outside the three service jobs')
    jobs.pop(stock_blue)
    jobs[blue] = bt_jobs[blue]
    jobs[daemon] = bt_jobs[daemon]
    for label in jetsam:
        job = jobs[prefix + label + '.plist']
        job.pop('JetsamProperties', None)
        job.update(POSIXSpawnType='Interactive', EnablePressuredExit=False)
    jobs[prefix + gpu] = plistlib.loads(addon['daemons/' + gpu][1])
    expected = {wifi_job: 'wifi-bin/unixnu-wpa_supplicant', blue: 'bt-bin/BlueTool',
                daemon: 'bt-bin/bluetoothd', prefix + gpu: 'bin/adrenoprobed'}
    require(all(jobs[k]['ProgramArguments'][0] == '/private/var/ngpu/' + v for k, v in expected.items()),
            'Wrong launchd executable path')
    require(sum('com.apple.BlueTool' in v.get('MachServices', {}) for v in jobs.values()) == 1,
            'Expected one BlueTool Mach service provider')
    require(len({j['Label'] for key, j in jobs.items() if key in expected}) == len(expected),
            'Duplicate service labels')
    return plistlib.dumps(cache, fmt=plistlib.FMT_BINARY, sort_keys=False), expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, help='parent directory containing the tested worktrees')
    parser.add_argument('output', type=Path)
    parser.add_argument('--supplicant', type=Path, required=True)
    parser.add_argument('--supplicant-report', type=Path, required=True)
    parser.add_argument('--system-audio', type=Path, required=True)
    parser.add_argument('--system-trust', type=Path, required=True)
    parser.add_argument('--jetsam-policy', type=Path, required=True)
    parser.add_argument('--metal', type=Path, required=True)
    args = parser.parse_args()
    core = args.workspace / 'UniXNU/scripts'
    read_write = runpy.run_path(str(core / 'addon-add-dir.py'))
    read, write = read_write['read'], read_write['write']
    sys.path.insert(0, str(core))
    from unixnu.ipsw import im4p_payload
    paths = {name: args.workspace / f'wt-{name}/build/{name}-artifacts' for name in ('wifi', 'audio', 'bt')}
    sources = {'gpu': paths['bt'] / 'gpu-base.addon', 'wifi': paths['wifi'] / 'gpu-wifi-elish.addon',
               'audio': paths['audio'] / 'gpu-audio-adsp.addon', 'bt': paths['bt'] / 'gpu-bt.addon'}
    base = paths['bt'] / 'owner-trust-base.bundle'
    base_modules, known = trust_hashes(base)
    addons = {}
    addon = {}
    for name, source in sources.items():
        contents = {p: (mode, body) for p, mode, body in read(source)}
        addons[name] = contents
        if name != 'gpu':
            modules, hashes = trust_hashes(paths[name] / f'owner-trust-{name}.bundle')
            require(modules[:len(base_modules)] == base_modules, f'{name}: trust base differs')
            known.update(hashes)
        for path, entry in contents.items():
            if path.startswith(('xpc/', 'bt-xpc/')):
                continue
            require(path not in addon or addon[path] == entry, f'{path}: colliding addon inputs')
            addon[path] = entry
    # Older GPU diagnostics borrowed bluetoothd's label. Its own daemon remains available.
    del addon['daemons/com.apple.bluetoothd.plist']
    wifi, bt = addons['wifi'], addons['bt']
    for contents, prefix in ((wifi, 'xpc'), (bt, 'bt-xpc')):
        plist = contents[prefix + '/launchd.plist'][1]
        signature = contents[prefix + '/launchd.plist.sig'][1]
        require(sign_cache(plist, signature) == signature, f'{prefix}: cannot reproduce original signature')
        require(cdhash(signed_slots(signature)[0], plist) in known, f'{prefix}: untrusted input cache')
    policy, jetsam = build_jetsam_policy(args.jetsam_policy)
    require(JETSAM_ADDON_PATH not in addon, 'Duplicate J120 addon policy')
    addon[JETSAM_ADDON_PATH] = (0o644, policy)
    cache, jobs = merge_cache(wifi['xpc/launchd.plist'][1], bt['bt-xpc/launchd.plist'][1], addon, jetsam)
    verify_jetsam_jobs(cache, jetsam)
    signature = sign_cache(cache, wifi['xpc/launchd.plist.sig'][1])
    addon['xpc/launchd.plist'] = (0o644, cache)
    addon['xpc/launchd.plist.sig'] = (0o644, signature)
    supplicant_path = jobs['/System/Library/LaunchDaemons/org.unixnu.wifi.supplicant.plist']
    supplicant = args.supplicant.read_bytes()
    supplicant_report = json.loads(args.supplicant_report.read_text())
    original_supplicant = executable_cdhash(addon[supplicant_path][1])
    require(supplicant_report['binary_sha256'] == hashlib.sha256(supplicant).hexdigest() and
            supplicant_report['code_signature_page_size'] == 4096,
            'Mac supplicant build and signature report do not match')
    addon[supplicant_path] = (addon[supplicant_path][0], supplicant)
    original_metal = executable_cdhash(addon[METAL_ADDON_PATH][1])
    for name in ('NativeAdrenoMetal', *METAL_RESOURCES):
        entry = METAL_BUNDLE + name
        mode, original = addon[entry]
        replacement = (args.metal / name).read_bytes()
        if name in ('Info.plist', 'libvulkan_freedreno.dylib'):
            require(replacement == original, f'Expected the qualified Metal bundle {name}')
        addon[entry] = (mode, replacement)
    metal = addon[METAL_ADDON_PATH][1]
    metal_cdhash = verify_metal_bundle({path: data for path, (_, data) in addon.items()})
    require(metal_cdhash != original_metal, 'Packaged Metal must have a new CDHash')
    for name in ('addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal',
                 'addons/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib',
                 'audio/T970Audio.driver/Info.plist', 'audio/T970Audio.driver/T970Audio',
                 'firmware/adsp/adsp.mbn', 'firmware/qca6390/bd_k81a.elf',
                 'firmware/qca6390/amss20.bin', 'firmware/qca6390/m3.bin',
                 'firmware/qca6390/htbtfw20.tlv', 'firmware/qca6390/htnv20.bin', *jobs.values()):
        require(name in addon, f'Missing addon file: {name}')
    cdhashes = {p: executable_cdhash(data) for p, (mode, data) in addon.items() if mode & 0o111}
    require(executable_cdhash(supplicant, expected_shift=12) == cdhashes[supplicant_path]
            == supplicant_report['cdhash'] != original_supplicant,
            'Mac and Linux supplicant CDHashes do not match')
    require(all(value in known for path, value in cdhashes.items() if path not in (supplicant_path, METAL_ADDON_PATH)),
            'Untrusted executable in merged addon')
    cdhashes['xpc/launchd.plist'] = cdhash(signed_slots(signature)[0], cache)
    system_audio = audio_entries(args.system_audio)
    stock_module = im4p_payload(args.system_trust.read_bytes())
    audio_cdhash = stock_audio_cdhash(system_audio[AUDIO_SYSTEM_BUNDLE + '/BTAudioHALPlugin'][1],
                                     trust_module_hashes(stock_module))
    require(stock_module in base_modules and audio_cdhash not in cdhashes.values(),
            'Stock audio must use the existing donor OS trust module')
    require(not (system_audio.keys() & addon.keys()), 'Duplicate stock HAL addon paths')
    addon.update(system_audio)
    args.output.mkdir(parents=True, exist_ok=True)
    addon_path = args.output / 'gpu-b2-daily.addon'
    trust_path = args.output / 'owner-trust.bundle'
    write(addon_path, [(p, m, b) for p, (m, b) in sorted(addon.items())])
    require({p: (m, b) for p, m, b in read(addon_path)} == addon, 'Addon round trip differs')
    subprocess.run([sys.executable, core / 'trust-append-module.py', base, trust_path, *cdhashes.values()], check=True)
    modules, trusted = trust_hashes(trust_path)
    require(modules[:-1] == base_modules and set(cdhashes.values()) <= trusted and
            audio_cdhash not in trust_module_hashes(modules[-1]) and
            original_supplicant not in trusted and original_metal not in trust_module_hashes(modules[-1]),
            'Final owner trust bundle is incomplete')
    report = {'jobs': jobs, 'jetsam': jetsam, 'cdhashes': cdhashes,
              'metal': {'cdhash': metal_cdhash, 'code_signature_page_size': 4096,
                        'binary_sha256': hashlib.sha256(metal).hexdigest()},
              'system_audio': {'cdhash': audio_cdhash, 'stock_trust_sha256': hashlib.sha256(stock_module).hexdigest()},
              'supplicant': {k: supplicant_report[k] for k in
                             ('binary_sha256', 'cdhash', 'code_signature_page_size', 'deployment_target', 'sdk')},
              'inputs': {name: hashlib.sha256(source.read_bytes()).hexdigest()
                         for name, source in sources.items()},
              'files': {p: {'mode': oct(m), 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()}
                        for p, (m, b) in sorted(addon.items())}}
    (args.output / 'addon-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Verified {len(addon)} addon files and {len(cdhashes)} CodeDirectories in one owner trust bundle')


if __name__ == '__main__':
    main()

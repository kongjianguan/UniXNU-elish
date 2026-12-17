import hashlib
from pathlib import Path
import plistlib
import struct
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SIGNER = ROOT / '.local/wsl-tools/rcodesign'
SIGNER_SHA256 = 'dab9a7465f96aba3c81e793775510f745b91a46b6418e89f7317b5d8fc7bcea2'
MAGIC = {0: 0xfade0c02, 2: 0xfade0c01, 5: 0xfade7171, 7: 0xfade7172, 65536: 0xfade0b01}


def require(valid, label):
    if not valid:
        raise ValueError('Invalid arm64 ad-hoc signature: ' + label)


def signature(data, *, kind=2, resources=None):
    magic, cpu, _, actual, count, size = struct.unpack_from('<6I', data)
    require(kind in (2, 6, 8) and (magic, cpu, actual) == (0xfeedfacf, 0x100000c, kind), 'Mach-O type')
    cursor = 32
    offset = None
    for _ in range(count):
        command, length = struct.unpack_from('<2I', data, cursor)
        require(8 <= length <= size + 32 - cursor and length % 8 == 0, 'load command')
        if command == 0x1d:
            require(length == 16 and offset is None, 'LC_CODE_SIGNATURE')
            offset, capacity = struct.unpack_from('<2I', data, cursor + 8)
        cursor += length
    require(cursor == 32 + size and offset is not None and cursor <= offset, 'signature offset')
    require(offset + capacity == len(data), 'signature extent')
    magic, total, count = struct.unpack_from('>3I', data, offset)
    require(magic == 0xfade0cc0 and 12 + count * 8 <= total <= capacity, 'SuperBlob')
    require(not any(data[offset + total:]), 'padding')
    slots = {}
    cursor = 12 + 8 * count
    for index in range(count):
        slot, start = struct.unpack_from('>2I', data, offset + 12 + index * 8)
        require(start == cursor and start + 8 <= total and slot not in slots, 'slot index')
        magic, length = struct.unpack_from('>2I', data, offset + start)
        require(magic == MAGIC.get(slot) and 8 <= length <= total - start, 'slot type or size')
        slots[slot] = data[offset + start:offset + start + length]
        cursor += length
    required = {0, 5, 7} if kind == 2 else {0}
    require(cursor == total and required <= slots.keys() <= required | {2, 65536}
            and len(slots.get(65536, b'')) <= 8, 'ad-hoc slots')
    if kind == 8:
        require(resources and set(resources) == {1, 3}, 'bundle resources')
        slots.update(resources)
    directory = slots[0]
    version, flags, hashes, ident, special, pages, limit, width, algorithm, platform, power = struct.unpack_from(
        '>7I4B', directory, 8)
    require(version in (0x20400, 0x20500) and flags == 2 and (width, algorithm, platform, power) == (32, 2, 0, 12),
            'expected SHA-256, 4096-byte pages')
    require(limit == offset and pages == (limit + 4095) // 4096 and special == {2: 7, 6: 2, 8: 3}[kind], 'coverage')
    require(88 <= ident < hashes - special * width and hashes + pages * width == len(directory), 'CodeDirectory')
    name, terminator, _ = directory[ident:hashes - special * width].partition(b'\0')
    require(name and terminator, 'identifier')
    for index in range(-special, pages):
        if index >= 0:
            block = data[index * 4096:min(limit, (index + 1) * 4096)]
        else:
            block = slots.get(-index)
        expected = hashlib.sha256(block).digest() if block else bytes(width)
        start = hashes + index * width
        require(directory[start:start + width] == expected, f'hash slot {index}')
    grants = plistlib.loads(slots[5][8:]) if kind == 2 else {}
    require(isinstance(grants, dict), 'entitlements')
    return {'identifier': name.decode('ascii'), 'cdhash': hashlib.sha256(directory).hexdigest()[:40]}, grants


def sign(path, identifier, *options):
    require(SIGNER.resolve() == SIGNER and hashlib.sha256(SIGNER.read_bytes()).hexdigest() == SIGNER_SHA256,
            'rcodesign executable')
    subprocess.run([SIGNER, 'sign', '--binary-identifier', identifier, '--digest', 'sha256', *options, path], check=True)


def sign_executable(path, identifier, permissions):
    sign(path, identifier, '--entitlements-xml-file', permissions)
    identity, grants = signature(path.read_bytes())
    require(identity['identifier'] == identifier and grants == plistlib.loads(permissions.read_bytes()),
            'signed identity and entitlements')
    return identity


def verify_metal(bundle):
    names = {'Info.plist', 'gpu-build.json', 'libvulkan_freedreno.dylib', 'NativeAdrenoMetal', '_CodeSignature/CodeResources'}
    require(bundle.resolve() == bundle and not any(path.is_symlink() for path in bundle.rglob('*')), 'bundle path')
    require({str(path.relative_to(bundle)) for path in bundle.rglob('*') if path.is_file()} == names, 'bundle files')
    files = {name: (bundle / name).read_bytes() for name in names}
    resources = {1: files['Info.plist'], 3: files['_CodeSignature/CodeResources']}
    info = plistlib.loads(resources[1])
    main, _ = signature(files['NativeAdrenoMetal'], kind=8, resources=resources)
    driver, _ = signature(files['libvulkan_freedreno.dylib'], kind=6)
    require(info['CFBundleExecutable'] == 'NativeAdrenoMetal' and info['CFBundleIdentifier'] == main['identifier']
            == 'org.blu-sharky.NativeAdrenoMetal' and driver['identifier'] == 'org.blu-sharky.turnip', 'bundle identity')
    sealed = plistlib.loads(resources[3])
    require(set(sealed['files2']) == {'gpu-build.json', 'libvulkan_freedreno.dylib'}, 'resource inventory')
    for name, record in sealed['files2'].items():
        require(record == {'hash2': hashlib.sha256(files[name]).digest()}, name)
    return main, driver

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import uuid
import zlib

ADDON_LIMIT = 4096
NAME_LIMIT = 160
IMAGE_LIMIT = 204472320
FIXED_MTIME = 1767225600


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(*args, cwd=None):
    result = subprocess.run([str(arg) for arg in args], cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(map(str, args))}\n"
                           f"{result.stdout[-4000:]}{result.stderr[-4000:]}")
    return result


def unpack_image(unpack, image, destination):
    destination.mkdir(parents=True, exist_ok=True)
    result = run(sys.executable, unpack, '--boot_img', image, '--out', destination, '--format=mkbootimg')
    args = shlex.split(result.stdout)
    kernel, ramdisk = destination / 'kernel', destination / 'ramdisk'
    if not kernel.is_file() or not ramdisk.is_file():
        raise ValueError('unpack_bootimg did not produce kernel and ramdisk')
    return args, kernel, ramdisk


def mcopy_read(fat, remote, destination):
    run('mcopy', '-i', fat, '::' + remote, destination)
    return Path(destination).read_bytes()


def mcopy_write(fat, remote, source):
    os.utime(source, (FIXED_MTIME, FIXED_MTIME))
    run('mcopy', '-i', fat, '-m', '-o', source, '::' + remote)


def pad8(data):
    return data + bytes(-len(data) % 8)


def parse_addon(data):
    if len(data) < 24 or data[:8] != b'NGPUADD2':
        raise ValueError('not an NGPUADD2 addon')
    count, reserved, total = struct.unpack_from('<IIQ', data, 8)
    if reserved != 0 or total != len(data) or count > ADDON_LIMIT:
        raise ValueError('invalid NGPUADD2 header')
    at, entries = 24, []
    for _ in range(count):
        if len(data) - at < 24:
            raise ValueError('truncated NGPUADD2 entry')
        name_length, mode, size, packed = struct.unpack_from('<IIQQ', data, at)
        record = at
        at += 24
        if not (2 <= name_length <= NAME_LIMIT and mode & ~0o777 == 0 and
                size <= 0x7fffffff and 0 < packed <= 0x7fffffff):
            raise ValueError('invalid NGPUADD2 entry fields')
        name_padded, body_padded = (name_length + 7) & ~7, (packed + 7) & ~7
        if at + name_padded + body_padded > len(data):
            raise ValueError('truncated NGPUADD2 body')
        raw_name = data[at:at + name_length]
        if raw_name[-1] != 0 or bytes([0]) in raw_name[:-1]:
            raise ValueError('invalid NGPUADD2 name')
        name = raw_name[:-1].decode('utf-8')
        if name.startswith('/') or '//' in name or any(part in ('.', '..') for part in name.split('/')):
            raise ValueError('unsafe NGPUADD2 name: ' + name)
        try:
            body = zlib.decompress(data[at + name_padded:at + name_padded + packed])
        except zlib.error as error:
            raise ValueError('invalid compressed NGPUADD2 body: ' + name) from error
        if len(body) != size:
            raise ValueError('NGPUADD2 size mismatch: ' + name)
        next_at = at + name_padded + body_padded
        entries.append({
            'name': name,
            'mode': mode,
            'size': size,
            'sha256': digest_bytes(body),
            'raw': data[record:next_at],
            'body': body,
        })
        at = next_at
    if at != len(data):
        raise ValueError('trailing NGPUADD2 bytes')
    names = [entry['name'] for entry in entries]
    if len(set(names)) != len(names):
        raise ValueError('duplicate NGPUADD2 entry')
    return entries


def addon_entry(name, mode, body):
    raw_name = name.encode() + b'\0'
    if not (2 <= len(raw_name) <= NAME_LIMIT and mode & ~0o777 == 0 and len(body) <= 0x7fffffff):
        raise ValueError('invalid new addon entry: ' + name)
    compressed = zlib.compress(body, 9)
    raw = struct.pack('<IIQQ', len(raw_name), mode, len(body), len(compressed)) + pad8(raw_name) + pad8(compressed)
    return raw


def encode_addon(records):
    if len(records) > ADDON_LIMIT:
        raise ValueError('NGPUADD2 entry limit exceeded')
    return b'NGPUADD2' + struct.pack('<IIQ', len(records), 0, 24 + sum(map(len, records))) + b''.join(records)


def build_addon(base_entries, runtime_files):
    if any(entry['name'].startswith('appsync/') for entry in base_entries):
        raise ValueError('base addon already contains AppSync entries')
    records = [entry['raw'] for entry in base_entries]
    app_sync_entries = {}
    for name in sorted(runtime_files):
        mode, body = runtime_files[name]
        records.append(addon_entry(name, mode, body))
        app_sync_entries[name] = {'mode': mode, 'sha256': digest_bytes(body), 'bytes': len(body)}
    blob = encode_addon(records)
    parsed = parse_addon(blob)
    if [entry['raw'] for entry in parsed[:len(base_entries)]] != [entry['raw'] for entry in base_entries]:
        raise ValueError('base addon bytes changed')
    if len(parsed) != len(base_entries) + len(runtime_files):
        raise ValueError('merged addon entry count mismatch')
    return blob, app_sync_entries


def parse_trust(data):
    if len(data) < 12:
        raise ValueError('truncated trust cache bundle')
    count = struct.unpack_from('<I', data, 0)[0]
    header = 4 + 4 * count
    if count == 0 or count > ADDON_LIMIT or header > len(data):
        raise ValueError('invalid trust cache module table')
    offsets = list(struct.unpack_from(f'<{count}I', data, 4))
    if offsets[0] != header or offsets[-1] >= len(data) or any(offsets[i] >= offsets[i + 1] for i in range(count - 1)):
        raise ValueError('invalid trust cache module offsets')
    modules = [data[offsets[i]:(offsets[i + 1] if i + 1 < count else len(data))] for i in range(count)]
    return modules


def expected_trust_module(cdhashes, owner='org.unixnu.elish.appsync'):
    if not 1 <= len(cdhashes) <= 64:
        raise ValueError('unexpected runtime trust entry count')
    identifier = uuid.uuid5(uuid.NAMESPACE_URL, owner + ':' + ''.join(cdhashes)).bytes
    entries = b''.join(bytes.fromhex(value) + bytes([2, 0, 0, 0]) for value in cdhashes)
    module = struct.pack('<I16sI', 2, identifier, len(cdhashes)) + entries
    if len(module) != 24 + 24 * len(cdhashes):
        raise ValueError('invalid generated trust module size')
    return module


def build_trust(base_data, cdhashes, owner='org.unixnu.elish.appsync'):
    modules = parse_trust(base_data)
    module = expected_trust_module(cdhashes, owner)
    appended = module not in modules
    result_modules = modules + ([module] if appended else [])
    offsets, cursor = [], 4 + 4 * len(result_modules)
    for item in result_modules:
        offsets.append(cursor)
        cursor += len(item)
    blob = struct.pack(f'<{len(result_modules) + 1}I', len(result_modules), *offsets) + b''.join(result_modules)
    if parse_trust(blob) != result_modules:
        raise ValueError('trust cache rebuild mismatch')
    return blob, modules, module, appended


def boot_args_from_config(text):
    document = tomllib.loads(text)
    entries = document.get('entry')
    if not isinstance(entries, list):
        raise ValueError('unixnu.toml has no entry list')
    xnu_entries = [entry for entry in entries if isinstance(entry, dict) and entry.get('id') == 'xnu']
    if len(xnu_entries) != 1:
        raise ValueError('unixnu.toml must have exactly one xnu entry')
    value = xnu_entries[0].get('args')
    if not isinstance(value, str):
        raise ValueError('xnu entry has no string args value')
    return document, xnu_entries[0], value


def set_boot_args(text):
    document, _, value = boot_args_from_config(text)
    tokens = value.split()
    gpu = [token for token in tokens if token.startswith('gpu-addon=')]
    if gpu != ['gpu-addon=1']:
        raise ValueError('base image must already enable gpu-addon=1')
    updated, inserted = [], False
    for token in tokens:
        if token.startswith('appsync='):
            if not inserted:
                updated.append('appsync=1')
                inserted = True
        else:
            updated.append(token)
    if not inserted:
        updated.append('appsync=1')
    new_value = ' '.join(updated)
    lines = text.splitlines(keepends=True)
    matching = [index for index, line in enumerate(lines) if re.match(r'^args\s*=', line)]
    if len(matching) != 1:
        raise ValueError('unixnu.toml does not have exactly one args line')
    index = matching[0]
    old = lines[index]
    prefix = old.split('=', 1)[0]
    lines[index] = prefix + '= ' + json.dumps(new_value) + ('\n' if old.endswith('\n') else '')
    rewritten = ''.join(lines)
    expected = copy.deepcopy(document)
    for entry in expected['entry']:
        if entry.get('id') == 'xnu':
            entry['args'] = new_value
            break
    if tomllib.loads(rewritten) != expected:
        raise ValueError('unixnu.toml rewrite changed unrelated settings')
    return rewritten, updated


def load_runtime(tar_path, report_path):
    report = json.loads(Path(report_path).read_text())
    if report.get('schema') != 'unixnu-appsync-runtime-v1' or report.get('build') != '21H461':
        raise ValueError('runtime report is not the 21H461 AppSync build')
    if report.get('scope') != 'all-user-bundles' or not report.get('dynamic_user_boot_lifetime_trust'):
        raise ValueError('runtime report has the wrong AppSync scope')
    if report.get('default_enabled') is not False or report.get('boot_arg') != 'appsync=1':
        raise ValueError('runtime report does not require an explicit opt-in boot arg')
    expected = report.get('payload_files', {})
    if not expected:
        raise ValueError('runtime report has no payload files')
    cdhashes = report.get('trust_cdhashes', [])
    signed_cdhashes = sorted({entry['cdhash'] for entry in report.get('signed_files', {}).values()})
    if cdhashes != signed_cdhashes or any(not re.fullmatch(r'[0-9a-f]{40}', value) for value in cdhashes):
        raise ValueError('runtime trust list does not match signed files')
    files = {}
    with tarfile.open(tar_path, 'r:gz') as archive:
        for member in archive:
            if not member.isfile():
                raise ValueError('runtime archive contains a non-file member: ' + member.name)
            name = member.name
            if name not in expected or name in files:
                raise ValueError('unexpected runtime archive member: ' + name)
            if not name.startswith('appsync/') or name.startswith('/') or '..' in name.split('/'):
                raise ValueError('unsafe runtime path: ' + name)
            mode = member.mode & 0o777
            data = archive.extractfile(member).read()
            metadata = expected[name]
            if (mode, len(data), digest_bytes(data)) != (metadata['mode'], metadata['bytes'], metadata['sha256']):
                raise ValueError('runtime archive member differs from report: ' + name)
            if len(name.encode()) > NAME_LIMIT:
                raise ValueError('runtime archive name is too long: ' + name)
            files[name] = (mode, data)
    if set(files) != set(expected):
        raise ValueError('runtime archive is missing reported files')
    return report, files


def verify_image(image, manifest, runtime_report, unpack, work):
    app = manifest.get('appsync', {})
    if not app:
        raise ValueError('manifest has no AppSync section')
    size = Path(image).stat().st_size
    if size > IMAGE_LIMIT:
        raise ValueError('boot image exceeds 195 MiB')
    if size != manifest['image_bytes'] or digest_file(image) != manifest['image_sha256']:
        raise ValueError('boot image digest or size differs from manifest')
    args, boot_kernel, ramdisk = unpack_image(unpack, image, work)
    if digest_file(boot_kernel) != app['boot_shim_sha256']:
        raise ValueError('BootShim+UEFI kernel changed')
    directory = work / 'readback'
    directory.mkdir()
    fat = directory / 'ramdisk'
    shutil.copyfile(ramdisk, fat)
    if run('fsck.fat', '-n', fat).returncode:
        raise ValueError('packed FAT is not clean')
    kernel = mcopy_read(fat, '/EFI/UniXNU/Payloads/kernel.macho', directory / 'kernel.macho')
    if digest_bytes(kernel) != manifest['kernel_sha256']:
        raise ValueError('payload kernel differs from built kernel')
    addon = mcopy_read(fat, '/EFI/UniXNU/Payloads/kernel.macho.gpuaddon', directory / 'gpuaddon')
    trust = mcopy_read(fat, '/EFI/UniXNU/Payloads/kernel.macho.trustcache', directory / 'trustcache')
    config = mcopy_read(fat, '/EFI/UniXNU/unixnu.toml', directory / 'unixnu.toml').decode()
    _, _, boot_args = boot_args_from_config(config)
    if boot_args.split() != manifest['args'] or 'appsync=1' not in manifest['args'] \
            or 'gpu-addon=1' not in manifest['args']:
        raise ValueError('boot arguments differ from manifest')
    if digest_bytes(addon) != app['addon_sha256'] or digest_bytes(trust) != app['trust_cache_sha256']:
        raise ValueError('payload addon or trust cache differs from manifest')
    entries = parse_addon(addon)
    base_entries = [entry for entry in entries if not entry['name'].startswith('appsync/')]
    app_entries = [entry for entry in entries if entry['name'].startswith('appsync/')]
    base_summary = [{'name': entry['name'], 'mode': entry['mode'], 'sha256': entry['sha256']}
                    for entry in base_entries]
    if base_summary != app['base_addon_entries']:
        raise ValueError('untouched addon entries changed')
    app_summary = {entry['name']: {'mode': entry['mode'], 'sha256': entry['sha256'], 'bytes': entry['size']}
                   for entry in app_entries}
    if app_summary != app['appsync_addon_entries']:
        raise ValueError('AppSync addon entries differ from manifest')
    modules = parse_trust(trust)
    original_hashes = [digest_bytes(module) for module in modules]
    stored_original = app['trust_original_module_sha256']
    if original_hashes[:len(stored_original)] != stored_original:
        raise ValueError('original trust modules changed')
    expected_module = expected_trust_module(app['trust_cdhashes'])
    if digest_bytes(expected_module) != app['trust_module_sha256']:
        raise ValueError('expected AppSync trust module differs')
    if app['trust_module_appended']:
        if len(modules) != len(stored_original) + 1 or modules[-1] != expected_module:
            raise ValueError('AppSync trust module was not appended once')
    elif len(modules) != len(stored_original) or expected_module not in modules:
        raise ValueError('reused AppSync trust module is absent')
    if app['trust_cdhashes'] != runtime_report['trust_cdhashes']:
        raise ValueError('runtime and payload trust lists differ')
    return {
        'image_sha256': digest_file(image),
        'image_bytes': size,
        'boot_shim_sha256': digest_bytes(boot_kernel.read_bytes()),
        'payload_kernel_sha256': digest_bytes(kernel),
        'addon_entries': len(entries),
        'appsync_addon_entries': len(app_entries),
        'trust_modules': len(modules),
        'trust_entries_added': len(app['trust_cdhashes']),
        'args': manifest['args'],
    }


def pack(base_image, base_manifest_path, runtime_tar, runtime_report_path, output, manifest_path, unpack, pack_tool, log):
    output = Path(output).resolve()
    if output.exists():
        raise ValueError('refusing to overwrite existing output: ' + str(output))
    base_image = Path(base_image).resolve()
    base_manifest = json.loads(Path(base_manifest_path).read_text())
    if digest_file(base_image) != base_manifest['image_sha256']:
        raise ValueError('base image differs from base manifest')
    runtime_report, runtime_files = load_runtime(runtime_tar, runtime_report_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='appsync-pack-', dir=output.parent) as temporary:
        work = Path(temporary)
        unpack_args, boot_kernel, ramdisk = unpack_image(unpack, base_image, work / 'base')
        fat = work / 'payload.fat'
        shutil.copyfile(ramdisk, fat)
        base_kernel = mcopy_read(fat, '/EFI/UniXNU/Payloads/kernel.macho', work / 'kernel.macho')
        if digest_bytes(base_kernel) != base_manifest['kernel_sha256']:
            raise ValueError('base payload kernel differs from manifest')
        base_addon = mcopy_read(fat, '/EFI/UniXNU/Payloads/kernel.macho.gpuaddon', work / 'gpuaddon.base')
        base_trust = mcopy_read(fat, '/EFI/UniXNU/Payloads/kernel.macho.trustcache', work / 'trustcache.base')
        config = mcopy_read(fat, '/EFI/UniXNU/unixnu.toml', work / 'unixnu.base.toml').decode()
        base_entries = parse_addon(base_addon)
        merged_addon, appsync_entries = build_addon(base_entries, runtime_files)
        merged_trust, original_modules, module, module_appended = build_trust(
            base_trust, runtime_report['trust_cdhashes'])
        updated_config, updated_args = set_boot_args(config)
        files = {
            '/EFI/UniXNU/Payloads/kernel.macho.gpuaddon': (work / 'gpuaddon.new', merged_addon),
            '/EFI/UniXNU/Payloads/kernel.macho.trustcache': (work / 'trustcache.new', merged_trust),
            '/EFI/UniXNU/unixnu.toml': (work / 'unixnu.new.toml', updated_config.encode()),
        }
        for remote, (source, data) in files.items():
            source.write_bytes(data)
            mcopy_write(fat, remote, source)
        fsck = subprocess.run(['fsck.fat', '-n', fat], capture_output=True, text=True)
        if fsck.returncode:
            raise ValueError('modified FAT failed fsck: ' + fsck.stdout + fsck.stderr)
        pack_args = list(unpack_args)
        if '--ramdisk' not in pack_args or '--out' in pack_args:
            raise ValueError('unexpected unpack_bootimg arguments')
        pack_args[pack_args.index('--ramdisk') + 1] = str(fat)
        pending = work / 'pending.img'
        run(sys.executable, pack_tool, *pack_args, '-o', pending)
        app = {
            'runtime_report_sha256': digest_file(runtime_report_path),
            'runtime_tar_sha256': digest_file(runtime_tar),
            'base_image_sha256': digest_file(base_image),
            'boot_shim_sha256': digest_file(boot_kernel),
            'base_addon_entries': [
                {'name': entry['name'], 'mode': entry['mode'], 'sha256': entry['sha256']}
                for entry in base_entries
            ],
            'appsync_addon_entries': appsync_entries,
            'addon_sha256': digest_bytes(merged_addon),
            'trust_cdhashes': runtime_report['trust_cdhashes'],
            'trust_original_module_sha256': [digest_bytes(item) for item in original_modules],
            'trust_module_appended': module_appended,
            'trust_module_sha256': digest_bytes(module),
            'trust_cache_sha256': digest_bytes(merged_trust),
            'ramdisk_sha256': digest_file(fat),
            'checks': ['runtime-files', 'base-addon-preserved', 'original-trust-modules-preserved',
                       'boot-args', 'image-readback'],
        }
        manifest = dict(base_manifest)
        manifest['source_build_log'] = base_manifest.get('build_log')
        if log:
            manifest['build_log'] = str(log)
        manifest.update({
            'tag': output.name.removesuffix('-appsync-debug-hil.img'),
            'image': str(output),
            'image_sha256': digest_file(pending),
            'image_bytes': pending.stat().st_size,
            'args': updated_args,
            'args_delta': [token for token in updated_args if token not in base_manifest.get('args', [])],
            'payload': {
                'EFI/UniXNU/Payloads/kernel.macho': digest_bytes(base_kernel),
                'EFI/UniXNU/Payloads/kernel.macho.gpuaddon': digest_bytes(merged_addon),
                'EFI/UniXNU/Payloads/kernel.macho.trustcache': digest_bytes(merged_trust),
                'EFI/UniXNU/unixnu.toml': digest_file(files['/EFI/UniXNU/unixnu.toml'][0]),
            },
            'appsync': app,
        })
        if 'fairplay_client' in manifest:
            manifest['fairplay_client'] = dict(manifest['fairplay_client'], gpuaddon_sha256=app['addon_sha256'],
                                               trustcache_sha256=app['trust_cache_sha256'])
        verification = verify_image(pending, manifest, runtime_report, unpack, work / 'verify')
        manifest['appsync']['verification'] = verification
        pending.rename(output)
        if digest_file(output) != manifest['image_sha256']:
            raise ValueError('final image digest changed after rename')
        Path(manifest_path).write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
        return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-image', type=Path)
    parser.add_argument('--base-manifest', type=Path)
    parser.add_argument('--runtime-tar', type=Path)
    parser.add_argument('--runtime-report', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--unpack', type=Path, default=Path('/home/misaka/workspace/unixnu-elish-build/wifi-ajfix/unpack_bootimg.py'))
    parser.add_argument('--pack', type=Path, default=Path('/home/misaka/workspace/unixnu-elish-build/wifi-ajfix/mkbootimg.py'))
    parser.add_argument('--log', type=Path)
    parser.add_argument('--verify-image', type=Path)
    args = parser.parse_args()
    if args.verify_image:
        manifest = json.loads(args.manifest.read_text())
        if digest_file(args.runtime_report) != manifest.get('appsync', {}).get('runtime_report_sha256'):
            raise SystemExit('runtime report differs from manifest')
        report = json.loads(args.runtime_report.read_text())
        with tempfile.TemporaryDirectory(prefix='appsync-verify-', dir=args.verify_image.parent) as temporary:
            result = verify_image(args.verify_image, manifest, report, args.unpack, Path(temporary))
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for name in ('base_image', 'base_manifest', 'runtime_tar', 'runtime_report', 'output', 'manifest'):
            if getattr(args, name) is None:
                raise SystemExit('--' + name.replace('_', '-') + ' is required')
        result = pack(args.base_image, args.base_manifest, args.runtime_tar, args.runtime_report,
                      args.output, args.manifest, args.unpack, args.pack, args.log)
        print(json.dumps(result['appsync']['verification'], indent=2, sort_keys=True))

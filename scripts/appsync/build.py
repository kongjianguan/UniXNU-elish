import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

import fetch_sdk
import signer

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
SCHEMA = 'unixnu-appsync-runtime-v1'
BUILD = '21H461'
IPADOS = '17.7.11'
TARGET = 'arm64-apple-ios17.0'
DYLIB = '/usr/lib/UniXNUAppSync.dylib'
FOUNDATION = '/System/Library/Frameworks/Foundation.framework/Foundation'
OS_TREE_SHA256 = '5cbd7d3f3f629848c3800853f1d983b474eabd840544e2a2746b6f782bf2941c'
OS_VERSION_SHA256 = '154896a8472c28ad361274eea6cbf8c979f6a9de246843db83b8720e4b94bf4f'
SYSTEM_INPUTS = {
    'usr/libexec/installd': {
        'sha256': '690e065e44a0e65e00ed2656f29b2e28e44d13367ae7382587590f38ece61f12',
        'identifier': 'com.apple.installd',
        'destination': 'libexec/installd',
        'bundle': False,
    },
    'System/Library/CoreServices/SpringBoard.app/SpringBoard': {
        'sha256': '62929b2b3c9080c83c43ee348bfc6abe2e1e27136dc4a34a633f5f42c8cbb24b',
        'identifier': 'com.apple.springboard',
        'destination': 'coreservices/SpringBoard.app/SpringBoard',
        'bundle': True,
    },
    'System/Library/PrivateFrameworks/MobileInstallation.framework/XPCServices/'
    'com.apple.MobileInstallationHelperService.xpc/com.apple.MobileInstallationHelperService': {
        'sha256': '4f3f27e5c593b04dc0f404ba61b4f5f510577a98257d12b3c04519d9177db2a0',
        'identifier': 'com.apple.MobileInstallationHelperService',
        'destination': 'helper/com.apple.MobileInstallationHelperService',
        'bundle': True,
    },
}
SYSTEM_ROOTS = {
    'System/Library/CoreServices/SpringBoard.app': 'coreservices/SpringBoard.app',
    'System/Library/PrivateFrameworks/MobileInstallation.framework/XPCServices/'
    'com.apple.MobileInstallationHelperService.xpc': 'helper',
}
APPINST_ENTITLEMENTS = {
    'application-identifier': 'org.unixnu.appinst',
    'com.apple.private.mobileinstall.allowedSPI': ['Install', 'InstallForLaunchServices'],
    'com.apple.security.exception.mach-lookup.global-name': ['com.apple.mobile.installd'],
    'platform-application': True,
}


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(*args, cwd=None, timeout=1200):
    result = subprocess.run([str(arg) for arg in args], cwd=cwd, capture_output=True, text=True,
                            timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(map(str, args))}\n"
                           f"{result.stdout[-4000:]}{result.stderr[-4000:]}")
    return result


def tree_digest(root):
    digest = hashlib.sha256()
    files = sorted(path for path in Path(root).rglob('*') if path.is_file())
    for path in files:
        mode = path.stat().st_mode & 0o777
        relative = path.relative_to(root).as_posix()
        digest.update(f'{relative}\0{mode:o}\0{sha(path)}\n'.encode())
    return len(files), digest.hexdigest()


def codesign_details(path):
    text = run('codesign', '-d', '--verbose=4', path).stderr
    identifier = re.search(r'^Identifier=(.+)$', text, re.M)
    cdhash = re.search(r'^CDHash=(.+)$', text, re.M)
    page = re.search(r'^Page size=(\d+)$', text, re.M)
    if not identifier or not cdhash or not page:
        raise ValueError('codesign metadata is incomplete: ' + str(path))
    flags = re.search(r'^CodeDirectory .* flags=(\S+)', text, re.M)
    return {'identifier': identifier.group(1).strip(), 'cdhash': cdhash.group(1).strip(),
            'page_size': int(page.group(1)), 'flags': flags.group(1) if flags else 'unknown'}


def raw_entitlements(path):
    result = subprocess.run(['codesign', '-d', '--entitlements', ':-', str(path)], check=True,
                            capture_output=True)
    return result.stdout if result.stdout.strip() else b''


def dependencies(path):
    text = run('otool', '-L', path).stdout.splitlines()[1:]
    return [line.strip().split(' (compatibility version ', 1)[0] for line in text if line.strip()]


def inspect_foundation(path):
    text = run('otool', '-L', path).stdout
    row = next((line for line in text.splitlines() if line.strip().startswith(FOUNDATION + ' ')), None)
    if not row:
        raise ValueError('system executable does not load Foundation directly: ' + str(path))
    match = re.search(r'\(compatibility version (\d+)\.(\d+)\.(\d+), current version (\d+)\.(\d+)\.(\d+)\)', row)
    if not match:
        raise ValueError('Foundation version is unavailable: ' + str(path))
    versions = tuple(int(value) for value in match.groups())
    return versions[:3], versions[3:]


def patch_system_file(source, target, expected):
    raw = sha(source)
    if raw != expected['sha256']:
        raise ValueError('system input digest mismatch: ' + str(source))
    architectures = run('lipo', '-archs', source).stdout.strip()
    if architectures != 'arm64':
        raise ValueError('system input is not thin arm64: ' + str(source))
    before = dependencies(source)
    if before.count(FOUNDATION) != 1:
        raise ValueError('system input has an unexpected Foundation dependency: ' + str(source))
    compat, current = inspect_foundation(source)
    if (compat, current) != ((300, 0, 0), (2602, 0, 0)):
        raise ValueError('unexpected Foundation versions for 21H461: ' + str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(source.stat().st_mode & 0o777)
    run('install_name_tool', '-change', FOUNDATION, DYLIB, target)
    expected_dependencies = [DYLIB if item == FOUNDATION else item for item in before]
    if dependencies(target) != expected_dependencies:
        raise ValueError('dependency order changed: ' + str(source))
    if run('shasum', '-a', '256', target).stdout.split()[0] != sha(target):
        raise ValueError('shasum readback mismatch: ' + str(source))
    return {'original_sha256': raw, 'compatibility_version': compat, 'current_version': current,
            'dependencies': len(before)}


def sign_adhoc(path, identifier, entitlements=None):
    args = ['codesign', '--force', '--sign', '-', '--pagesize', '4096', '--digest-algorithm', 'sha256',
            '--identifier', identifier]
    if entitlements is not None:
        args += ['--entitlements', entitlements]
    args.append(path)
    run(*args)
    run('codesign', '--verify', '--strict', path)
    if Path(path).is_dir():
        run('codesign', '--verify', '--strict', '--deep', path)
    return codesign_details(path)


def fetch_minizip(cache):
    source = json.loads((ROOT / 'ipa-sources.json').read_text())['minizip']
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / (source['directory'] + '.tar.gz')
    if not archive.is_file():
        with urllib.request.urlopen(source['url'], timeout=180) as response:
            bytes_data = response.read()
        if hashlib.sha256(bytes_data).hexdigest() != source['sha256']:
            raise ValueError('minizip archive digest mismatch')
        archive.write_bytes(bytes_data)
    if sha(archive) != source['sha256']:
        raise ValueError('minizip archive digest mismatch')
    return archive, source


def build_appinst(work, sdk):
    cache = REPO / '.local/appsync-ipa-sources'
    archive, source = fetch_minizip(cache / 'sources')
    with tempfile.TemporaryDirectory(prefix='ipa-', dir=work / 'tmp') as temporary:
        temporary = Path(temporary)
        with tarfile.open(archive) as tar:
            tar.extractall(temporary, filter='data')
        zlib = temporary / source['directory']
        shutil.copyfile(zlib / 'LICENSE', work / 'appsync/licenses/zlib-LICENSE')
        minizip = zlib / 'contrib/minizip'
        flags = ['-target', TARGET, '-isysroot', sdk, '-O2', '-I', minizip]
        objects = []
        for name in ('ioapi.c', 'unzip.c'):
            obj = temporary / (name + '.o')
            run('xcrun', 'clang', *flags, '-w', '-c', minizip / name, '-o', obj)
            objects.append(obj)
        archive_object = temporary / 'ipa_archive.o'
        run('xcrun', 'clang', *flags, '-I', ROOT, '-Wall', '-Wextra', '-Werror', '-c',
            ROOT / 'ipa_archive.c', '-o', archive_object)
        output = work / 'appsync/libexec/unixnu-appinst'
        output.parent.mkdir(parents=True, exist_ok=True)
        run('xcrun', 'clang', '-target', TARGET, '-isysroot', sdk, '-fobjc-arc', '-O2', '-g0',
            '-Wall', '-Wextra', '-Werror', '-Wl,-segalign,0x1000', '-framework', 'Foundation',
            '-I', ROOT, ROOT / 'appinst.m', archive_object, *objects, '-lz', '-o', output)
        output.chmod(0o755)
        ent = work / 'tmp/appinst.entitlements'
        ent.write_bytes(plistlib.dumps(APPINST_ENTITLEMENTS, fmt=plistlib.FMT_XML))
        sign_adhoc(output, 'org.unixnu.appinst', ent)
        return output


def copy_system_bundles(work, os_root):
    markers = []
    for original, destination in SYSTEM_ROOTS.items():
        source = os_root / original
        target = work / 'appsync' / destination
        if target.exists():
            raise ValueError('duplicate bundle destination: ' + str(target))
        shutil.copytree(source, target, symlinks=True)
        if any(path.is_symlink() for path in target.rglob('*')):
            raise ValueError('unexpected symlink in 21H461 system bundle: ' + original)
        for path in target.rglob('*'):
            if path.is_file() or path.is_dir():
                path.chmod(path.stat().st_mode | 0o200)
        markers.append(target)
    return markers


def build(os_root, output):
    os_root = Path(os_root).resolve()
    output = Path(output).resolve()
    if not os_root.is_dir():
        raise ValueError('missing OS input directory: ' + str(os_root))
    version = plistlib.loads((os_root / 'System/Library/CoreServices/SystemVersion.plist').read_bytes())
    if (version.get('ProductBuildVersion'), version.get('ProductVersion')) != (BUILD, IPADOS):
        raise ValueError('OS input is not iPadOS 17.7.11 21H461')
    if sha(os_root / 'System/Library/CoreServices/SystemVersion.plist') != OS_VERSION_SHA256:
        raise ValueError('SystemVersion.plist digest mismatch')
    count, digest = tree_digest(os_root)
    if (count, digest) != (44, OS_TREE_SHA256):
        raise ValueError(f'OS fragment differs: {count} files, {digest}')
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=output.name + '.build-', dir=output.parent))
    try:
        (staging / 'tmp').mkdir()
        (staging / 'appsync/lib').mkdir(parents=True)
        (staging / 'appsync/libexec').mkdir(parents=True)
        sdk = fetch_sdk.ensure()
        sdk_versions = json.loads((sdk / 'SDKSettings.json').read_text())
        sdk_version = sdk_versions['Version']
        if int(sdk_version.split('.')[0]) < 17:
            raise ValueError('iPhoneOS 17 SDK or newer is required')
        common = ['-target', TARGET, '-isysroot', sdk, '-fobjc-arc', '-O2', '-g0',
                  '-Wall', '-Wextra', '-Werror', '-Wl,-segalign,0x1000', '-framework', 'Foundation']
        dylib = staging / 'appsync/lib/UniXNUAppSync.dylib'
        run('xcrun', 'clang', *common, ROOT / 'AppSync.m', ROOT / 'Signing.m', '-dynamiclib',
            '-install_name', DYLIB, '-Wl,-reexport_framework,Foundation',
            '-Wl,-compatibility_version,300.0.0', '-Wl,-current_version,2602.0.0', '-o', dylib)
        dylib.chmod(0o755)
        sign_adhoc(dylib, 'org.unixnu.appsync')

        signer_output = staging / 'appsync/lib' / signer.LIBRARY
        signer_report = signer.build(signer_output, host=False, sdk=sdk)
        sign_adhoc(signer_output, 'org.unixnu.ldid')
        licenses = staging / 'appsync/licenses'
        licenses.mkdir()
        shutil.copytree(Path(signer_report['cache']) / 'licenses', licenses, dirs_exist_ok=True)
        shutil.copyfile(ROOT / 'NOTICE', licenses / 'UniXNU-AppSync-NOTICE.txt')

        build_appinst(staging, sdk)
        system_info = {}
        bundle_roots = copy_system_bundles(staging, os_root)
        for relative, expected in SYSTEM_INPUTS.items():
            source = os_root / relative
            target = staging / 'appsync' / expected['destination']
            meta = patch_system_file(source, target, expected)
            bundle_root = target.parent if expected['bundle'] else None
            if expected['bundle']:
                marker = bundle_root / 'UniXNUAppSync.runtime'
                if marker.exists():
                    raise ValueError('runtime marker already exists: ' + str(marker))
                marker.write_text(BUILD + '\n')
                identifier = codesign_details(source)['identifier']
                if identifier != expected['identifier']:
                    raise ValueError('system identifier changed: ' + relative)
                entitlements_before = plistlib.loads(raw_entitlements(source) or b'{}')
                ent_bytes = raw_entitlements(source)
                ent_file = staging / 'tmp' / (Path(expected['destination']).name + '.entitlements')
                ent_file.write_bytes(ent_bytes)
                sign_adhoc(bundle_root, identifier, ent_file)
                entitlements_after = plistlib.loads(raw_entitlements(target) or b'{}')
                if entitlements_after != entitlements_before:
                    raise ValueError('system entitlements changed: ' + relative)
                if codesign_details(target)['identifier'] != identifier:
                    raise ValueError('system identifier changed after signing: ' + relative)
                meta['entitlements_sha256'] = hashlib.sha256(ent_bytes).hexdigest()
            else:
                if codesign_details(source)['identifier'] != expected['identifier']:
                    raise ValueError('system identifier changed: ' + relative)
                entitlements_before = plistlib.loads(raw_entitlements(source) or b'{}')
                ent_bytes = raw_entitlements(source)
                ent_file = staging / 'tmp' / (Path(expected['destination']).name + '.entitlements')
                ent_file.write_bytes(ent_bytes)
                sign_adhoc(target, expected['identifier'], ent_file)
                entitlements_after = plistlib.loads(raw_entitlements(target) or b'{}')
                if entitlements_after != entitlements_before:
                    raise ValueError('system entitlements changed: ' + relative)
                meta['entitlements_sha256'] = hashlib.sha256(ent_bytes).hexdigest()
            system_info[relative] = meta

        signed_paths = [
            staging / 'appsync/lib/UniXNUAppSync.dylib',
            staging / 'appsync/lib' / signer.LIBRARY,
            staging / 'appsync/libexec/unixnu-appinst',
            *(staging / 'appsync' / row['destination'] for row in SYSTEM_INPUTS.values()),
        ]
        signed = {}
        for path in signed_paths:
            details = codesign_details(path)
            if details['page_size'] != 4096:
                raise ValueError('unexpected signature page size: ' + str(path))
            details['sha256'] = sha(path)
            details['bytes'] = path.stat().st_size
            signed[path.relative_to(staging).as_posix()] = details
        if len({row['cdhash'] for row in signed.values()}) != len(signed):
            raise ValueError('runtime CDHash collision')

        unchanged = {}
        for original, destination in SYSTEM_ROOTS.items():
            base = os_root / original
            copy = staging / 'appsync' / destination
            for source in base.rglob('*'):
                if not source.is_file():
                    continue
                relative = source.relative_to(base).as_posix()
                target = copy / relative
                if relative.endswith('/CodeResources') or target in {
                    staging / 'appsync' / SYSTEM_INPUTS[row]['destination'] for row in SYSTEM_INPUTS
                }:
                    continue
                if sha(source) != sha(target):
                    raise ValueError('unchanged bundle member differs: ' + relative)
                unchanged['appsync/' + destination + '/' + relative] = sha(target)
        for bundle_root in bundle_roots:
            if (bundle_root / 'UniXNUAppSync.runtime').read_text() != BUILD + '\n':
                raise ValueError('runtime marker mismatch: ' + str(bundle_root))

        signer_summary = {key: value for key, value in signer_report.items() if key != 'cache'}
        payload_files = {}
        for path in sorted((staging / 'appsync').rglob('*')):
            if path.is_file():
                relative = path.relative_to(staging).as_posix()
                if len(relative.encode()) > 160:
                    raise ValueError('addon path exceeds 160 bytes: ' + relative)
                payload_files[relative] = {
                    'sha256': sha(path),
                    'mode': path.stat().st_mode & 0o777,
                    'bytes': path.stat().st_size,
                }
        report = {
            'schema': SCHEMA,
            'target': 'ios17',
            'build': BUILD,
            'os_version': IPADOS,
            'hardware_verified': False,
            'scope': 'all-user-bundles',
            'default_enabled': False,
            'boot_arg': 'appsync=1',
            'signature_repair': True,
            'dynamic_user_boot_lifetime_trust': True,
            'signer': signer_summary,
            'sdk_version': sdk_version,
            'sdk_source': 'https://github.com/xybp888/iOS-SDKs/releases/tag/iOS17.0-SDKs',
            'os_inputs': {
                'files': count,
                'tree_sha256': digest,
                'system_version_sha256': OS_VERSION_SHA256,
                'system_executables': system_info,
            },
            'signed_files': signed,
            'trust_cdhashes': sorted(row['cdhash'] for row in signed.values()),
            'unchanged_files': unchanged,
            'payload_files': payload_files,
            'appinst_entitlements': APPINST_ENTITLEMENTS,
            'licenses': {path.name: sha(path) for path in sorted(licenses.iterdir())},
        }
        (staging / 'build-report.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
        if output.exists():
            old_report = output / 'build-report.json'
            if not old_report.is_file() or json.loads(old_report.read_text()).get('schema') != SCHEMA:
                raise ValueError('refusing to replace an output without the AppSync runtime schema')
            old = output.with_name(output.name + '.replaced')
            if old.exists():
                raise ValueError('stale replacement directory exists: ' + str(old))
            output.rename(old)
            staging.rename(output)
            shutil.rmtree(old)
        else:
            staging.rename(output)
        return report
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--os-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sdk', type=Path)
    args = parser.parse_args()
    if args.sdk:
        sdk = args.sdk.resolve()
        if not fetch_sdk.valid(sdk):
            raise SystemExit('not an iPhoneOS 17 SDK: ' + str(sdk))
        fetch_sdk.ensure = lambda: sdk
    result = build(args.os_root, args.output)
    print(json.dumps({key: result[key] for key in ('schema', 'build', 'signed_files', 'trust_cdhashes')},
                     indent=2, sort_keys=True))

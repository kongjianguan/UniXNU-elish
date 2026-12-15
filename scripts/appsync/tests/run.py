import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import struct
import subprocess
import tarfile
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
import sys
sys.path.insert(0, str(ROOT))
import build
import fetch_sdk
import signer

SCHEMA = 'unixnu-appsync-host-verification-v1'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(*args, expect=0, timeout=1800):
    result = subprocess.run([str(arg) for arg in args], capture_output=True, text=True, timeout=timeout)
    if result.returncode != expect:
        raise RuntimeError(f"command {args} returned {result.returncode}, expected {expect}\n"
                           f"{result.stdout[-4000:]}{result.stderr[-4000:]}")
    return result


def entitlements(path):
    result = subprocess.run(['codesign', '-d', '--entitlements', ':-', str(path)], capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace'))
    return plistlib.loads(result.stdout) if result.stdout.strip() else {}


def signature(path, arch=None):
    args = ['codesign', '-d', '--verbose=4']
    if arch:
        args += ['-a', arch]
    args.append(path)
    return subprocess.run(args, capture_output=True, text=True, check=True).stderr


def verify(path, deep=False, arch=None):
    args = ['codesign', '--verify', '--strict']
    if deep:
        args.append('--deep')
    if arch:
        args += ['-a', arch]
    args.append(path)
    run(*args)


def codesign_fixture(path, identifier, entitlements_file=None):
    args = ['codesign', '--force', '--sign', '-', '--pagesize', '4096', '--digest-algorithm', 'sha256',
            '--identifier', identifier]
    if entitlements_file:
        args += ['--entitlements', entitlements_file]
    args.append(path)
    run(*args)
    verify(path, deep=Path(path).is_dir())


def runtime_cases(work, cases):
    dylib = work / 'AppSync.dylib'
    flags = ['-fobjc-arc', '-O1', '-g', '-Wall', '-Wextra', '-Werror', '-framework', 'Foundation',
             '-fsanitize=address,undefined']
    run('xcrun', 'clang', *flags, '-DAS_HOST_TEST=1', '-dynamiclib', ROOT / 'AppSync.m',
        '-Wl,-undefined,dynamic_lookup', '-o', dylib)
    paths = [
        ('/private/var/containers/Bundle/Application/NEW/Unseen.app', 'user'),
        ('/var/containers/Bundle/Application/NEW/Unseen.app/Frameworks/New.framework', 'user'),
        ('/private/var/installd/Library/Caches/staging/Another.app/PlugIns/Widget.appex', 'user'),
        ('/private/var/mobile/Media/PublicStaging/Third.app', 'user'),
        ('/System/Library/CoreServices/SpringBoard.app', 'system'),
        ('/private/var/staged_system_apps/Weather.app', 'system'),
        ('/var/staged_system_apps/Weather.app', 'system'),
        ('/private/var/ngpu/appsync/helper', 'system'),
        ('/private/var-other/Unseen.app', 'system'),
        ('/private/var/X.app/../../System/Invalid.app', 'system'),
    ]
    count = 0
    for variant, macro in (('full', []), ('reduced', ['-DAS_REDUCED_OPTIONS=1'])):
        for process in ('installd', 'com.apple.MobileInstallationHelperService', 'SpringBoard'):
            directory = work / 'runtime' / variant
            directory.mkdir(parents=True, exist_ok=True)
            binary = directory / process
            run('xcrun', 'clang', *flags, *macro, ROOT / 'tests/test-runtime.m', '-o', binary)
            for path, scope in paths:
                run(binary, dylib, path, scope)
                count += 1
    cases.append({'name': 'runtime_hooks', 'result': 'PASS', 'runs': count,
                  'variants': ['all-options', 'allowAdhocSigning-only'],
                  'processes': ['installd', 'com.apple.MobileInstallationHelperService', 'SpringBoard']})


def kernel_cases(work, cases):
    patch = (ROOT.parent / 'wsl/patches/elish-appsync.patch').read_text()
    lines = patch.splitlines()
    source = []
    active = False
    for line in lines:
        if line.startswith('+++ b/bsd/kern/elish_appsync_trust.inc'):
            active = True
            continue
        if active and line.startswith('diff '):
            break
        if active and line.startswith('+'):
            source.append(line[1:])
    if not source or 'elish_appsync_trust_user_code' not in '\n'.join(source):
        raise RuntimeError('kernel patch does not contain the trust source')
    directory = work / 'kernel'
    directory.mkdir()
    (directory / 'elish_appsync_trust.inc').write_text('\n'.join(source) + '\n')
    binary = directory / 'test-kernel-trust'
    run('xcrun', 'clang', '-std=c11', '-O1', '-g', '-Wall', '-Wextra', '-Werror',
        '-fsanitize=address,undefined', '-pthread', '-I', directory, ROOT / 'tests/test-kernel-trust.c',
        '-o', binary)
    result = run(binary)
    cases.append({'name': 'kernel_trust', 'result': 'PASS', 'output': result.stdout.strip()})


def ipa_cases(work, cases):
    archive, source = build.fetch_minizip(REPO / '.local/appsync-ipa-sources/sources')
    directory = work / 'ipa'
    directory.mkdir()
    with tarfile.open(archive) as tar:
        tar.extractall(directory, filter='data')
    minizip = directory / source['directory'] / 'contrib/minizip'
    probe = directory / 'ipa-probe'
    run('xcrun', 'clang', '-O1', '-g', '-fsanitize=address,undefined', '-I', minizip, '-I', ROOT,
        ROOT / 'tests/ipa-probe.c', ROOT / 'ipa_archive.c', minizip / 'ioapi.c', minizip / 'unzip.c',
        '-lz', '-o', probe)
    plist = plistlib.dumps({'CFBundleIdentifier': 'com.example.unixnu.fixture', 'CFBundleExecutable': 'Demo'})
    expected = directory / 'expected.plist'
    expected.write_bytes(plist)

    def create_zip(path, entries, compression):
        with zipfile.ZipFile(path, 'w', compression=compression) as archive_file:
            for name, data in entries:
                archive_file.writestr(name, data)

    normal = directory / 'normal.ipa'
    create_zip(normal, [('Payload/Demo.app/Info.plist', plist)], zipfile.ZIP_DEFLATED)
    stored = directory / 'stored.ipa'
    create_zip(stored, [('Payload/Demo.app/Info.plist', plist)], zipfile.ZIP_STORED)
    leading = directory / 'leading.ipa'
    create_zip(leading, [('/Payload/Demo.app/Info.plist', plist)], zipfile.ZIP_DEFLATED)
    nested = directory / 'nested.ipa'
    create_zip(nested, [('Payload/Host.app/PlugIns/Widget.appex/Info.plist', plist)], zipfile.ZIP_DEFLATED)
    oversized = directory / 'oversized.ipa'
    with zipfile.ZipFile(oversized, 'w', compression=zipfile.ZIP_DEFLATED) as archive_file:
        with archive_file.open('Payload/Big.app/Info.plist', 'w') as stream:
            for _ in range(17):
                stream.write(bytes(1024 * 1024))
    malformed = directory / 'malformed.ipa'
    malformed.write_bytes(b'not a zip archive\n' * 128)
    for path in (normal, stored, leading):
        run(probe, path, expected)
    for path in (nested, oversized, malformed):
        result = run(probe, path, expected, expect=1)
        if 'rejected' not in result.stdout:
            raise RuntimeError('IPA rejection lacked a diagnostic: ' + str(path))
    cases.append({'name': 'ipa_archive', 'result': 'PASS',
                  'accepted': ['deflated', 'stored', 'leading-slash'],
                  'rejected': ['nested-only', 'over-16MiB', 'malformed']})


def compile_fixture(source, output, target='arm64-apple-ios17.0', dynamic=False):
    args = ['xcrun', 'clang', '-target', target, '-isysroot', str(fetch_sdk.ensure()), '-O0', '-g0',
            '-Wl,-headerpad,0x100']
    if dynamic:
        args.append('-dynamiclib')
    args += [source, '-o', output]
    run(*args)


def remove_codesignatures(root, binaries):
    for name in binaries:
        run('codesign', '--remove-signature', root / name)
    for path in sorted(root.rglob('_CodeSignature'), reverse=True):
        shutil.rmtree(path)


def mark_encrypted(path):
    data = bytearray(path.read_bytes())
    count, size = struct.unpack_from('<II', data, 16)
    at = 32
    for _ in range(count):
        command, length = struct.unpack_from('<II', data, at)
        if command == 0x2c:
            struct.pack_into('<I', data, at + 16, 1)
            path.write_bytes(data)
            return
        at += length
    at = 32 + size
    if data[at:at + 24] != bytes(24):
        raise RuntimeError('fixture has no header padding for encryption command')
    data[at:at + 24] = struct.pack('<6I', 0x2c, 24, 0, 0, 1, 0)
    struct.pack_into('<II', data, 16, count + 1, size + 24)
    path.write_bytes(data)


def signing_cases(work, cases, artifacts):
    signing_library = work / signer.LIBRARY
    signing = signer.build(signing_library, host=True)
    tool = Path(signing['tool'])
    harness = work / 'test-signing'
    run('xcrun', 'clang', '-fobjc-arc', '-fblocks', '-O1', '-g', '-Wall', '-Wextra', '-Werror',
        '-fsanitize=address,undefined', '-framework', 'Foundation', '-I', ROOT,
        '-DAS_SIGNER_PATH="' + str(signing_library) + '"', ROOT / 'Signing.m',
        ROOT / 'tests/test-signing.m', '-o', harness)
    source = work / 'main.c'
    source.write_text('int main(void) { return 0; }\n')
    base = work / 'Base.app'
    framework = base / 'Frameworks/Kit.framework'
    extension = base / 'PlugIns/Widget.appex'
    extension_kit = base / 'Extensions/Capture.appex'
    bundles = (
        (base, 'Main', 'org.unixnu.fixture', 'APPL'),
        (framework, 'Kit', 'org.unixnu.fixture.kit', 'FMWK'),
        (extension, 'Widget', 'org.unixnu.fixture.widget', 'XPC!'),
        (extension_kit, 'Capture', 'org.unixnu.fixture.capture', 'XPC!'),
    )
    for bundle, name, identifier, kind in bundles:
        bundle.mkdir(parents=True, exist_ok=True)
        (bundle / 'Info.plist').write_bytes(plistlib.dumps({
            'CFBundleIdentifier': identifier,
            'CFBundleExecutable': name,
            'CFBundleVersion': '1',
            'CFBundlePackageType': kind,
        }))
        (bundle / 'resource.txt').write_text('original resource')
    binaries = ['Main', 'Frameworks/Kit.framework/Kit', 'PlugIns/Widget.appex/Widget',
                'Extensions/Capture.appex/Capture']
    nested = ['Frameworks/Kit.framework', 'PlugIns/Widget.appex', 'Extensions/Capture.appex']
    entitlements_file = work / 'entitlements.plist'
    expected_entitlements = {
        'application-identifier': 'EXAMPLE.org.unixnu.fixture',
        'get-task-allow': True,
    }
    entitlements_file.write_bytes(plistlib.dumps(expected_entitlements))
    for relative in binaries:
        compile_fixture(source, base / relative, dynamic=relative.endswith('/Kit'))
        codesign_fixture(base / relative, 'org.unixnu.fixture.' + Path(relative).name, entitlements_file)
    run(tool, '-Hsha256', '-M', '-S', base)
    verify(base, deep=True)
    original = sha(base / 'Main')
    run(harness, base, 'valid')
    if sha(base / 'Main') != original:
        raise RuntimeError('valid signature was changed')

    unsigned = work / 'Unsigned.app'
    shutil.copytree(base, unsigned)
    remove_codesignatures(unsigned, binaries)
    run(harness, unsigned, 'repair')
    verify(unsigned, deep=True)
    for relative in nested:
        verify(unsigned / relative)
    for relative in binaries:
        run('codesign', '--verify', '--strict', unsigned / relative)
    preserved = work / 'Preserved.app'
    shutil.copytree(base, preserved)
    run(harness, preserved, 'repair')
    for relative in ('Main', 'PlugIns/Widget.appex/Widget'):
        if entitlements(preserved / relative) != expected_entitlements:
            raise RuntimeError('entitlements changed while re-signing a signed bundle')

    sign = ctypes.CDLL(str(signing_library)).unixnu_ldid_sign_bundle
    sign.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
    sign.restype = ctypes.c_int
    message = ctypes.create_string_buffer(512)
    if sign(str(work / 'Missing.app').encode(), message, len(message)) == 0 or not message.value:
        raise RuntimeError('failed signer call did not report an error')
    for index in range(2):
        again = work / f'Again{index}.app'
        shutil.copytree(unsigned, again)
        remove_codesignatures(again, binaries)
        result = sign(str(again).encode(), message, len(message))
        if result != 0:
            raise RuntimeError('reused signer failed: ' + message.value.decode(errors='replace'))
        for relative in binaries:
            verify(again / relative)

    modified = work / 'Modified.app'
    shutil.copytree(base, modified)
    (modified / 'Frameworks/Kit.framework/resource.txt').write_text('new resource')
    (modified / 'embedded.mobileprovision').write_bytes(b'expired profile fixture')
    (modified / 'PlugIns/Widget.appex/embedded.provisionprofile').write_bytes(b'stale profile fixture')
    run(harness, modified, 'repair')
    if list(modified.rglob('embedded.mobileprovision')) or list(modified.rglob('embedded.provisionprofile')):
        raise RuntimeError('stale provisioning profiles remain')
    if entitlements(modified / 'Main') != expected_entitlements or \
            entitlements(modified / 'PlugIns/Widget.appex/Widget') != expected_entitlements:
        raise RuntimeError('modified bundle lost entitlements')

    universal = work / 'Universal.app'
    shutil.copytree(base, universal)
    arm64e = work / 'arm64e'
    compile_fixture(source, arm64e, target='arm64e-apple-ios17.0')
    run('codesign', '--remove-signature', universal / 'Main')
    run('codesign', '--remove-signature', arm64e)
    fat = work / 'fat'
    run('xcrun', 'lipo', '-create', universal / 'Main', arm64e, '-output', fat)
    shutil.copyfile(fat, universal / 'Main')
    run(harness, universal, 'repair')
    for arch in ('arm64', 'arm64e'):
        verify(universal / 'Main', arch=arch)

    openssl = '/opt/homebrew/opt/openssl@3/bin/openssl'
    if not Path(openssl).is_file():
        openssl = shutil.which('openssl')
    key = work / 'FakeIdentity.key'
    certificate = work / 'FakeIdentity.crt'
    identity = work / 'FakeIdentity.p12'
    run(openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', certificate,
        '-days', '365', '-subj', '/CN=UniXNU Test/OU=EXAMPLE')
    run(openssl, 'pkcs12', '-export', '-inkey', key, '-in', certificate, '-out', identity,
        '-passout', 'pass:fixture')
    fake = work / 'FakeIdentity.app'
    shutil.copytree(base, fake)
    run(tool, '-K' + str(identity), '-Ufixture', '-M', '-S', fake)
    if 'Signature=adhoc' in signature(fake / 'Main'):
        raise RuntimeError('identity fixture is unexpectedly ad-hoc before repair')
    run(harness, fake, 'repair')
    if 'flags=0x2(adhoc)' not in signature(fake / 'Main'):
        raise RuntimeError('repair did not convert CMS signature to ad-hoc')
    if entitlements(fake / 'Main') != expected_entitlements:
        raise RuntimeError('ad-hoc repair lost entitlements')

    linked = work / 'Linked.app'
    shutil.copytree(base, linked)
    os.symlink(work / 'main.c', linked / 'outside')
    before = sha(linked / 'Main')
    run(harness, linked, 'reject')
    if sha(linked / 'Main') != before:
        raise RuntimeError('escaping symlink changed application code')

    encrypted = work / 'Encrypted.app'
    shutil.copytree(base, encrypted)
    mark_encrypted(encrypted / 'Main')
    before = sha(encrypted / 'Main')
    run(harness, encrypted, 'reject')
    if sha(encrypted / 'Main') != before:
        raise RuntimeError('encrypted application was modified')

    concurrent = work / 'Concurrent.app'
    shutil.copytree(unsigned, concurrent)
    remove_codesignatures(concurrent, binaries)
    processes = [subprocess.Popen([harness, concurrent, 'repair']) for _ in range(2)]
    if any(process.wait() != 0 for process in processes):
        raise RuntimeError('concurrent repair failed')
    verify(concurrent, deep=True)

    repaired = artifacts / 'Repaired.app'
    shutil.copytree(unsigned, repaired)
    repaired_ipa = artifacts / 'Repaired.ipa'
    with zipfile.ZipFile(repaired_ipa, 'w', zipfile.ZIP_DEFLATED) as archive_file:
        for path in sorted(repaired.rglob('*')):
            if path.is_file():
                archive_file.write(path, 'Payload/Repaired.app/' + path.relative_to(repaired).as_posix())
    unsigned_ipa = artifacts / 'Unsigned.ipa'
    shutil.copytree(unsigned, work / 'Reinput.app')
    remove_codesignatures(work / 'Reinput.app', binaries)
    with zipfile.ZipFile(unsigned_ipa, 'w', zipfile.ZIP_DEFLATED) as archive_file:
        for path in sorted((work / 'Reinput.app').rglob('*')):
            if path.is_file():
                archive_file.write(path, 'Payload/Reinput.app/' + path.relative_to(work / 'Reinput.app').as_posix())
    cases.append({
        'name': 'signature_repair',
        'result': 'PASS',
        'checks': ['valid-no-change', 'unsigned-repair', 'nested-framework-plugin-extension',
                   'signer-reuse-after-failure', 'resource-reseal', 'profile-removal',
                   'entitlement-preservation', 'universal-arm64-arm64e', 'cms-to-adhoc',
                   'encrypted-rejection', 'escaping-symlink-rejection', 'concurrent-lock'],
    })
    return {
        'repaired_app': repaired.relative_to(REPO).as_posix(),
        'repaired_app_main_cdhash': build.codesign_details(repaired / 'Main')['cdhash'],
        'repaired_ipa': repaired_ipa.relative_to(REPO).as_posix(),
        'repaired_ipa_sha256': sha(repaired_ipa),
        'unsigned_ipa': unsigned_ipa.relative_to(REPO).as_posix(),
        'unsigned_ipa_sha256': sha(unsigned_ipa),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=REPO / '.local/appsync-test')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    artifacts = output / 'artifacts'
    if artifacts.exists():
        marker = artifacts / 'report.json'
        if marker.is_file() and json.loads(marker.read_text()).get('schema') == SCHEMA:
            shutil.rmtree(artifacts)
        elif artifacts.is_dir() and not any(artifacts.iterdir()):
            artifacts.rmdir()
        else:
            raise SystemExit('refusing to replace artifacts without the test schema: ' + str(artifacts))
    artifacts.mkdir()
    cases = []
    with tempfile.TemporaryDirectory(prefix='run-', dir=output) as temporary:
        work = Path(temporary)
        runtime_cases(work, cases)
        kernel_cases(work, cases)
        ipa_cases(work, cases)
        artifact_report = signing_cases(work, cases, artifacts)
    report = {
        'schema': SCHEMA,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'host': {'platform': platform.platform(), 'machine': platform.machine(),
                 'python': platform.python_version()},
        'kernel_xnu': '10063.141.1',
        'ipados': {'version': '17.7.11', 'build': '21H461'},
        'cases': cases,
        'artifacts': artifact_report,
    }
    report_text = json.dumps(report, indent=2, sort_keys=True) + '\n'
    (artifacts / 'report.json').write_text(report_text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report_text)
    for case in cases:
        print('PASS', case['name'], case.get('runs', case.get('output', '')))
    print('ARTIFACT', artifacts / 'Repaired.app')
    print('ARTIFACT', artifacts / 'Repaired.ipa')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

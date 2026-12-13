import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
local = root / '.local'
archive = local / 'dag-bangdream'
source = archive / 'release/evidence/inputs/scripts'
base = local / 'elish-display/sprint-20261130/hil-run8/metal-input'
metal = base / 'drivers/AdrenoMetal'
pm4 = base / 'kits/AdrenoPM4'
sdk, = (local / 'elish-display/mac-gpu-addon/sdks').glob('*.sdk')
original = archive / 'staging/adrenoprobed'
permissions = archive / 'adrenoprobed-entitlements.plist'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entitlements(path):
    return plistlib.loads(subprocess.check_output(['codesign', '-d', '--entitlements', '-', '--xml', path]))


def build(output, patch, markers, *, ax=False, monitor=None):
    output.mkdir(parents=True, exist_ok=True)
    os.environ['TMPDIR'] = str(output)
    executable = output / 'adrenoprobed'
    for path, expected in [(original, 'a8d47bfeb09fd2c24a1c200953dc339961353a180c96a8f96f0cc91984090969'),
                           (source / 'NativeElishDebug.mm', '11e586b5765adfdf32a3a3b49f76da0ba8f165e5d04190278bb0e5a313e42a0c'),
                           (source / 'NativeAdrenoProbeDaemon.cpp', '81f1fb6eef1b500ba9152d807d3c559efe70aad8f2adebf67c997bd4ce82fb51')]:
        if digest(path) != expected:
            raise ValueError(path)
    if entitlements(original) != plistlib.loads(permissions.read_bytes()):
        raise ValueError('Unexpected debug service permissions')

    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp)
        auth = work / 'debug-auth.bin'
        token = (local / 'elish-display/debug-token.txt').read_bytes().rstrip(b'\r\n')
        auth.write_bytes(hashlib.sha256(token).digest())
        auth.chmod(0o600)
        if original.read_bytes().count(auth.read_bytes()) != 1:
            raise ValueError('Debug service identity mismatch')
        debug = work / 'NativeElishDebug.mm'
        shutil.copyfile(source / debug.name, debug)
        subprocess.run(['patch', '-p1', '-F0', '-f', '-i', patch], cwd=work, check=True)
        grants = entitlements(original)
        signing = permissions
        if ax:
            grants['com.apple.accessibility.api'] = True
            if monitor:
                grants['com.apple.private.mobileinstall.allowedSPI'].append('InstallForLaunchServices')
            shutil.copyfile(Path(__file__).with_name('ElishAX.inc'), work / 'ElishAX.inc')
            shutil.copyfile(Path(__file__).with_name('ElishDiagnostics.inc'), work / 'ElishDiagnostics.inc')
            signing = work / 'entitlements.plist'
            signing.write_bytes(plistlib.dumps(grants))
        flags = ['-target', 'arm64-apple-ios17.0', '-isysroot', sdk, '-O2', '-Wall', '-Wextra', '-Werror',
                 '-Wno-deprecated-declarations', '-fstack-protector-strong']
        if monitor:
            subprocess.run(['codesign', '--verify', '--strict', monitor], check=True)
            expected = digest(monitor)
            flags.append(f'-DELISH_MONITOR_SHA="{expected}"')
            markers = (*markers, expected.encode(), b'monitor identity', b'monitor diagnostic')
        obj = work / 'AdrenoPM4.o'
        subprocess.run(['clang', *flags, '-c', pm4 / 'AdrenoPM4.c', '-o', obj], check=True)
        subprocess.run(['clang++', *flags, '-std=c++17', '-fobjc-arc', '-DELISH_DEBUG_HIL=1',
                        '-I', metal, '-I', base / 'drivers/Adreno740', '-I', base / 'include', '-I', pm4,
                        source / 'NativeAdrenoProbeDaemon.cpp', metal / 'NativeOsLogExport.mm', debug, obj,
                        '-framework', 'Foundation', '-framework', 'CoreFoundation', '-framework', 'IOKit', '-lz',
                        '-Wl,-dead_strip', f'-Wl,-sectcreate,__TEXT,__elish_auth,{auth}', '-o', executable], check=True)
        subprocess.run(['codesign', '--force', '-s', '-', '--identifier', 'org.blu-sharky.adrenoprobed', '--pagesize', '4096',
                        '--entitlements', signing, '--timestamp=none', executable], check=True)
        subprocess.run(['codesign', '--verify', '--strict', executable], check=True)
        data = executable.read_bytes()
        if entitlements(executable) != grants or data.count(auth.read_bytes()) != 1:
            raise ValueError('Diagnostic service identity')
        for marker in markers:
            if marker not in data:
                raise ValueError(f'Missing diagnostic marker: {marker!r}')
        inputs = [patch, source / debug.name, source / 'NativeAdrenoProbeDaemon.cpp', permissions,
                  metal / 'NativeOsLogExport.mm', metal / 'NativeAdrenoUserTest.h', pm4 / 'AdrenoPM4.c']
        if ax:
            inputs.extend(Path(__file__).resolve().with_name(name) for name in
                          ('build.py', 'ElishAX.inc', 'ElishDiagnostics.inc'))
        if monitor:
            if digest(monitor) != expected:
                raise ValueError('Monitor changed during build')
            inputs.append(monitor)
        receipt = dict(sha256=digest(executable), original=digest(original), patched_source=digest(debug),
                       inputs={str(p.relative_to(root)): digest(p) for p in inputs})
        (output / 'build.json').write_text(json.dumps(receipt, indent=2) + '\n')
        return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('output', type=Path)
    parser.add_argument('--monitor', type=Path)
    args = parser.parse_args()
    patch = Path(__file__).resolve().with_name('elish-ax.patch')
    receipt = build(args.output.resolve() / 'service', patch,
                    (b'AXRuntime.framework', b'AX primaryApp', b'AX activate', b'AX scroll'), ax=True,
                    monitor=args.monitor.resolve() if args.monitor else None)
    print(receipt['sha256'])

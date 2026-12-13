import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import stat
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile

from hil_payload import daily, digest, require
from metal_bundle import root

package = 'com.bilibili.star'
source_sha = '99edc111ba184c372a488b566618f8a3d2cf82d54e5dbc5807cbbe17b48ed333'
signed_sha = '4622fe259719fdc21440f9544eef297a8fbb9b7c4206af3a6e2a8bd4c1cd4c20'
app_sha = 'b1a500ab634df65de92bd8d624ba373df5e3d2e6f06ac45df875bcf3e1290760'
unity_sha = '220f4c5a61eb58f9676856a90eb9dfecf1ffdfc93a4b91d6c548d74b2c3fd62f'
output = root / '.local/elish-ipa' / source_sha
archive = output / 'bundle.tar.gz'
manifest = output / 'package.json'
native_executable = output / 'native-executable'


def binary(folder):
    info = plistlib.loads((folder / 'Info.plist').read_bytes())
    exe = folder / info['CFBundleExecutable']
    require(exe.parent == folder and exe.is_file() and not exe.is_symlink(), 'application executable')
    return info, exe


def sign(folder, exe, entitlements=None):
    command = ['codesign', '--force', '-s', '-', '--timestamp=none', '--pagesize', '4096']
    if entitlements:
        command += ['--entitlements', entitlements, '--generate-entitlement-der']
    exe.chmod(0o755)
    subprocess.run([*command, folder], check=True)
    subprocess.run(['codesign', '--verify', '--strict', folder], check=True)
    if entitlements:
        actual = subprocess.check_output(['codesign', '-d', '--entitlements', '-', '--xml', folder])
        require(plistlib.loads(actual) == plistlib.loads(entitlements.read_bytes()), 'game entitlements')
    signature = subprocess.check_output(['codesign', '-dvvvv', exe], stderr=subprocess.STDOUT, text=True)
    cdhash = daily['executable_cdhash'](exe.read_bytes(), expected_shift=12)
    require('CDHash=' + cdhash in signature.splitlines(), 'game CodeDirectory')
    return dict(sha256=digest(exe), cdhash=cdhash, size=exe.stat().st_size)


def create(ipa, work):
    with ZipFile(ipa) as packages:
        paths = set()
        for item in packages.infolist():
            path = PurePosixPath(item.filename)
            key = path.as_posix().casefold()
            require(not path.is_absolute() and '..' not in path.parts and '\\' not in item.filename and
                    key not in paths and not item.flag_bits & 1 and
                    stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFDIR, stat.S_IFREG), 'IPA member')
            paths.add(key)
            if path.parts[0] == 'Payload':
                packages.extract(item, work)
    app, = (work / 'Payload').glob('*.app')
    framework, = (app / 'Frameworks').glob('*.framework')
    info, exe = binary(app)
    _, engine = binary(framework)
    require(info['CFBundleIdentifier'] == package and info['CFBundleShortVersionString'] == '10.1.3' and
            info['CFBundleVersion'] == '32' and digest(exe) == app_sha and digest(engine) == unity_sha,
            'game release identity')
    entitlements = work / 'game.plist'
    entitlements.write_bytes(plistlib.dumps({'application-identifier': package,
                                             'com.apple.security.ts.opengl-or-metal': True}))
    payload = work / 'Payload'
    code = {str(engine.relative_to(payload)): sign(framework, engine),
            str(exe.relative_to(payload)): sign(app, exe, entitlements)}
    subprocess.run(['codesign', '--verify', '--deep', '--strict', app], check=True)
    pending = work / archive.name
    members = sorted(p for p in app.rglob('*') if p.is_file())
    with gzip.GzipFile(pending, 'wb', compresslevel=4, mtime=0) as stream:
        with tarfile.open(mode='w|', fileobj=stream, format=tarfile.USTAR_FORMAT) as tar:
            for file in members:
                entry = tarfile.TarInfo(file.relative_to(payload).as_posix())
                entry.mode = 0o755 if entry.name in code else 0o644
                entry.size = file.stat().st_size
                with file.open('rb') as contents:
                    tar.addfile(entry, contents)
    receipt = dict(source_sha256=source_sha, identifier=package, version=info['CFBundleShortVersionString'],
                   build=info['CFBundleVersion'], app=app.name, executable=exe.name, code=code,
                   files=len(members), bytes=sum(p.stat().st_size for p in members),
                   plist_sha256=digest(app / 'Info.plist'), archive_sha256=digest(pending))
    require(digest(ipa) == source_sha, 'IPA changed during signing')
    marker = work / manifest.name
    marker.write_text(json.dumps(receipt, indent=2) + '\n')
    pending.replace(archive)
    marker.replace(manifest)


def sign_native_display(identity, stage):
    require(digest(archive) == signed_sha, 'game package readback')
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        work = Path(folder)
        with tarfile.open(archive, 'r:gz') as tar:
            tar.extractall(work, filter='data')
        app = work / identity['app']
        info, exe = binary(app)
        require(info['CFBundleIdentifier'] == package and exe.name == identity['executable'] and
                digest(app / 'Info.plist') == identity['plist_sha256'], 'native display source')
        subprocess.run(['codesign', '--verify', '--deep', '--strict', app], check=True)
        resources = app / '_CodeSignature/CodeResources'
        original = digest(resources)
        grants = plistlib.loads(subprocess.check_output(['codesign', '-d', '--entitlements', '-', '--xml', app]))
        require(grants == {'application-identifier': package, 'com.apple.security.ts.opengl-or-metal': True},
                'game access')
        grants['com.apple.springboard.disablecompatibilitymode.forever'] = True
        config = work / 'display.plist'
        config.write_bytes(plistlib.dumps(grants))
        native = sign(app, exe, config)
        subprocess.run(['codesign', '--verify', '--deep', '--strict', app], check=True)
        require(digest(resources) == original, 'resource signatures changed')
        if not native_executable.exists():
            exe.replace(native_executable)
        require(digest(native_executable) == native['sha256'], 'native display identity')
        return native


def prepare(ipa, stage):
    require(digest(ipa) == source_sha, 'expected supplied 10.1.3 build 32')
    output.mkdir(parents=True, exist_ok=True)
    if not manifest.exists():
        with tempfile.TemporaryDirectory(dir=stage) as folder:
            create(ipa, Path(folder))
    identity = json.loads(manifest.read_text())
    require(identity['source_sha256'] == source_sha and identity['identifier'] == package and
            identity['archive_sha256'] == signed_sha == digest(archive), 'game archive identity')
    seen = set()
    with tarfile.open(archive, 'r|gz') as tar:
        for item in tar:
            if item.name in identity['code']:
                data = tar.extractfile(item).read()
                sha = hashlib.sha256(data).hexdigest()
                value = daily['executable_cdhash'](data, expected_shift=12)
                require(dict(sha256=sha, cdhash=value, size=len(data)) == identity['code'][item.name],
                        'signed executable readback')
                seen.add(value)
    require(len(seen) == len(identity['code']) == 2, 'game code inventory')
    identity['native'] = sign_native_display(identity, stage)
    seen.add(identity['native']['cdhash'])
    inputs = (Path(__file__).resolve(), manifest, archive, native_executable)
    return identity, seen, {str(p.relative_to(root)): digest(p) for p in inputs}

import argparse
import base64
import fcntl
import gzip
import hashlib
import io
import itertools
import json
import mmap
from pathlib import Path, PurePosixPath
import plistlib
import re
import sys
import tarfile
import time
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'sprints/20261130/hil-run27-hotdebug-gfx'))
import elish_dbg as edb


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def report(event, **info):
    print(json.dumps(dict(time=time.time(), event=event, **info), ensure_ascii=False), flush=True)


class Device:
    def __init__(self, client):
        self.ids = itertools.count(1)
        self.client = client

    def read(self, *args):
        data = bytearray()
        deadline = time.monotonic() + edb.command_timeout(args)
        for status, part in self.client.responses(next(self.ids), list(args), deadline):
            data.extend(part)
            if status == b'ERR':
                raise RuntimeError(args[0], data.decode(errors='replace'))
            if status == b'OK':
                return data
        raise OSError('Missing EDB2 response')

    def call(self, *args):
        return self.read(*args).decode()

    def staging(self, name):
        try:
            info = self.call('stat', name)
        except RuntimeError as error:
            if 'No such file or directory' in str(error):
                return None
            raise
        check(info.startswith('mode=0100') and ' uid=0 ' in info, 'staging file identity')
        return {key: int(value) for key, value in re.findall(r'\b(size|inode|mtime)=(\d+)', info)}

    def size(self, name):
        current = self.staging(name)
        return current['size'] if current else None

    def check_archive(self, file, data, current):
        length = current['size']
        actual = self.call('sha256', file)
        check(actual == digest(memoryview(data)[:length]), 'device digest')
        check(current == self.staging(file), 'staging file changed during verification')
        report('verified', method='sha256', bytes=length, sha256=actual)

    def upload(self, file, data):
        sha = digest(data)
        current = self.staging(file)
        start = current['size'] if current else 0
        check(start <= len(data), 'staging length')
        if current:
            self.check_archive(file, data, current)
            if start == len(data):
                return current
        report('transfer', offset=start, size=len(data), sha256=sha)
        block = 48000
        window = block * 12
        acknowledged = hashlib.sha256()
        acknowledged.update(memoryview(data)[:start])
        segment = hashlib.sha256()
        segment_start = start
        count = 0
        for offset in range(start, len(data), window):
            sent = []
            deadline = time.monotonic() + 30
            for pos in range(offset, min(offset + window, len(data)), block):
                part = data[pos:pos + block]
                seq = next(self.ids)
                args = ['put-chunk', file, str(pos), base64.b64encode(part).decode()]
                self.client.send_record(edb.request_bytes(seq, args, edb.MAX_TCP_REQUEST), deadline)
                sent.append((seq, pos, part))
            for expected, pos, part in sent:
                actual = edb.decode_response(self.client.recv_record(deadline))
                result = f'wrote={len(part)} offset={pos}'.encode()
                check(actual == (expected, b'OK', result), f'upload confirmation at {pos}')
                acknowledged.update(part)
                segment.update(part)
                count += 1
            end = min(offset + window, len(data))
            if end - segment_start >= 32 * 1024**2 or end == len(data):
                written = self.staging(file)
                check(written and written['size'] == end, 'device archive length')
                check(not current or current['inode'] == written['inode'], 'staging file replaced')
                current = written
                report('acknowledged', start=segment_start, end=end, chunks=count,
                       sha256=segment.hexdigest(), stat=written)
                segment_start, count, segment = end, 0, hashlib.sha256()
        check(acknowledged.hexdigest() == sha == digest(data), 'source changed during upload')
        self.check_archive(file, data, current)
        return current

    def info(self, identifier):
        result = json.loads(self.call('ls-info', identifier))
        check(result['identifier'] == identifier, 'application identifier')
        report('application', **result)
        return result

    def launch(self, info):
        report('launch', result=self.call('open-app', info['identifier']))
        exe = info['path'] + '/' + info['executable']
        pid = None
        for delay in (4, 8, 8):
            time.sleep(delay)
            matching = [line for line in self.call('ps').splitlines() if line.endswith(' ' + exe)]
            check(len(matching) == 1, 'application process is missing or ambiguous after launch')
            current = matching[0].split()[0]
            check(pid is None or pid == current, 'application restarted during launch')
            pid = current
        report('running', process=matching[0])


def system_install(device, ipa, info, launch):
    identifier = info['CFBundleIdentifier']
    try:
        current = device.info(identifier)
    except RuntimeError as error:
        if error.args[0] != 'ls-info' or error.args[1].strip() != 'application: No such file or directory':
            raise
        current = None
    version = info.get('CFBundleShortVersionString')
    build = info['CFBundleVersion']
    if current is None or (current['version'], current['build']) != (version, build):
        with ipa.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            remote = '/private/var/ngpu/install-' + digest(data) + '.ipa'
            staged = device.upload(remote, data)
            report('installing', identifier=identifier, size=len(data))
            result = device.call('ls-install', remote, 'Developer', identifier)
            check(result.strip() == 'installed=1', result)
            current = device.info(identifier)
            check((current['version'], current['build']) == (version, build), 'installed version or build')
            report('installed', result=result, identifier=identifier, version=version, build=build)
            if device.staging(remote) == staged:
                device.call('rm-rf', remote)
    else:
        report('already-installed', identifier=identifier, version=version, build=build)
    if launch:
        device.launch(current)


def update_display(device, folder, game, live, previous):
    native = (folder / 'native-executable').read_bytes()
    check(digest(native) == game['native']['sha256'], 'native display executable')
    entry = tarfile.TarInfo('native-display')
    entry.size = len(native)
    entry.mode = 0o755
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        tar.addfile(entry, io.BytesIO(native))
    payload = gzip.compress(stream.getvalue(), mtime=0)
    archive = '/private/var/ngpu/' + digest(payload) + '.tar.gz'
    device.upload(archive, payload)
    device.call('untar-gz', archive, '/private/var/ngpu/updates', '33', '33')
    device.call('rm-rf', archive)
    check(device.call('sha256', '/private/var/ngpu/updates/native-display') == game['native']['sha256'], 'display readback')
    executable = previous['path'] + '/' + previous['executable']
    stop_game(device, executable)
    report('display', result=device.call('game-display', game['app']))
    current = device.info(game['identifier'])
    check(current['container'] == previous['container'] and current['disablesClassicMode'] is True, 'display registration')
    verify_game(device, live, game, native=True)
    device.launch(current)


def stop_game(device, executable):
    for line in device.call('ps').splitlines():
        if line.endswith(' ' + executable):
            report('stop_previous', result=device.call('kill', PurePosixPath(executable).name, '15'))
            time.sleep(1)
    check(not any(line.endswith(' ' + executable) for line in device.call('ps').splitlines()), 'game is running')


def game_install(device, image, source):
    manifest = json.loads(image.read_text())
    game = manifest['game']
    check(game['identifier'] == 'com.bilibili.star' and game['source_sha256'] == source and
          game['version'] == '10.1.3' and game['build'] == '32', 'game input')
    folder = root / '.local/elish-ipa' / source
    check({k: v for k, v in game.items() if k != 'native'} == json.loads((folder / 'package.json').read_text()), 'game receipt')
    service = device.call('sha256', '/private/var/ngpu/bin/adrenoprobed')
    check(service == manifest['inputs'][str((image.parent / 'service/adrenoprobed').relative_to(root))],
          'device service and image')
    live = '/private/var/containers/Bundle/Application/FE2A8098-4129-57FD-A19C-7096C2991C8F'
    app = live + '/' + game['app']
    executable = app + '/' + game['executable']
    identifier = game['identifier']
    installed = device.call('sha256', executable)
    new_sha = game['code'][game['app'] + '/' + game['executable']]['sha256']
    old_sha = 'd1017c4f7a88dbf64a7f0915d27536141c9f3d9fb6fc232e8efde59bb65d6b0b'
    native_sha = game['native']['sha256']
    check(installed in (old_sha, new_sha, native_sha), 'unexpected installed executable')
    known = [line.split('\t', 1)[1] for line in device.call('ls-apps').splitlines()
             if line.startswith(identifier + '\t')]
    check(len(known) <= 1, 'duplicate application registration')
    if known and known[0] != app:
        stale = PurePosixPath(known[0])
        check(stale.name == game['app'] and str(stale.parent.parent) == str(PurePosixPath(live).parent),
              'unexpected game path')
        check(device.size(str(stale / game['executable'])) is None, 'another game installation exists')
    if known != [app]:
        report('reconcile', result=device.call('register-dict', identifier, app, live, 'User'))
    previous = device.info(identifier)
    if installed in (new_sha, native_sha):
        verify_game(device, live, game, native=installed == native_sha)
        check(previous['version'] == game['version'] and previous['build'] == game['build'], 'installed version')
        if installed == native_sha and previous['disablesClassicMode'] is True:
            device.launch(previous)
        else:
            update_display(device, folder, game, live, previous)
        return
    check(previous['version'] == '9.4.3' and previous['path'] == app, 'expected installed version')
    data = (folder / 'bundle.tar.gz').read_bytes()
    sha = digest(data)
    check(sha == game['archive_sha256'], 'signed archive')
    remote = '/private/var/ngpu/game-' + sha + '.tar.gz'
    dest = '/private/var/ngpu/updates/' + identifier
    device.upload(remote, data)
    report('staging', destination=dest)
    result = device.call('untar-gz', remote, dest, '33', '33')
    check(result == f"files={game['files']} dirs=0 bytes={game['bytes']}", result)
    verify_game(device, dest, game)
    device.call('rm-rf', remote)
    check(device.info(identifier) == previous, 'application changed during transfer')
    stop_game(device, executable)
    report('exchange', result=device.call('exchange-game', game['app'], previous['version']))
    try:
        verify_game(device, live, game)
        report('register', result=device.call('register-dict', identifier, app, live, 'User'))
        time.sleep(1)
        current = device.info(identifier)
        check(current['path'] == app and current['build'] == game['build'] and current['version'] == game['version'],
              'registered package')
        if previous['container']:
            check(current['container'] == previous['container'], 'data container changed')
    except (ValueError, RuntimeError):
        report('exchange_back', result=device.call('exchange-game', game['app'], game['version']))
        report('restore', result=device.call('register-dict', identifier, app, live, 'User'))
        check(device.info(identifier) == previous, 'previous registration')
        raise
    update_display(device, folder, game, live, current)


def verify_game(device, base, game, native=False):
    files = {key: details['sha256'] for key, details in game['code'].items()}
    files[game['app'] + '/Info.plist'] = game['plist_sha256']
    if native:
        files[game['app'] + '/' + game['executable']] = game['native']['sha256']
    for name, sha in files.items():
        check(device.call('sha256', base + '/' + name) == sha, name)
        report('file', name=name, sha256=sha)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('ipa', type=Path)
    parser.add_argument('--tcp', required=True)
    parser.add_argument('--token', type=Path, default=root / '.local/elish-display/debug-token.txt')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--launch', action='store_true')
    mode.add_argument('--game-image-manifest', type=Path)
    args = parser.parse_args()
    with ZipFile(args.ipa) as archive:
        member, = [n for n in archive.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info.plist', n)]
        info = plistlib.loads(archive.read(member))
        check(info['CFBundlePackageType'] == 'APPL' and archive.testzip() is None, 'IPA integrity')
    with (root / '.local/elish-install.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with edb.EncryptedTcpClient(args.tcp, args.token) as client:
            device = Device(client)
            report('ready', reply=device.call('ping'))
            if args.game_image_manifest:
                game_install(device, args.game_image_manifest.resolve(), digest(args.ipa.read_bytes()))
            else:
                system_install(device, args.ipa, info, args.launch)


if __name__ == '__main__':
    main()

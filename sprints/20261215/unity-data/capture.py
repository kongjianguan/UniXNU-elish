import fcntl
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import runpy
import stat
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVIDENCE = HERE
BASE = runpy.run_path(str(EVIDENCE / 'evidence.py'))
DBG = runpy.run_path(str(ROOT / 'sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py'))
APP = BASE['APP']
PACKAGE = BASE['PACKAGE']
HIL = BASE['HIL']
require = BASE['require']
digest = BASE['digest']
fingerprint = BASE['fingerprint']
read = BASE['read']
REFERENCE = read(EVIDENCE / 'results.json')
EXPECTED = REFERENCE['packages']['target']
DATA = 'BanGDream.app/Data/'
UUID = r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}'
HEX = re.compile(r'[0-9a-f]{64}')
MASTER = HERE / 'master-manifest.json'


def manifest():
    archive = PACKAGE / 'bundle.tar.gz'
    require(EXPECTED['ipa_sha256'] == BASE['TARGET'] and digest(archive) == EXPECTED['archive_sha256']
            and digest(PACKAGE / 'package.json') == EXPECTED['install']['package_sha256'], '目标归档或版本凭据不符')
    meta = read(PACKAGE / 'package.json')
    require((meta['identifier'], meta['version'], meta['build'], meta['app'], meta['executable']) ==
            (APP, '10.1.3', '32', 'BanGDream.app', 'BanGDream'), '客户端版本不符')
    files = {}
    seals = None
    with tarfile.open(archive, 'r|gz') as bundle:
        for member in bundle:
            if member.name == 'BanGDream.app/_CodeSignature/CodeResources':
                require(member.isfile() and seals is None, '资源清单重复')
                with bundle.extractfile(member) as raw:
                    entries = plistlib.loads(raw.read())['files2']
                seals = {k.removeprefix('Data/'): v['hash2'].hex() for k, v in entries.items() if k.startswith('Data/')}
            if not member.name.startswith(DATA):
                continue
            name = member.name.removeprefix(DATA)
            parts = name.split('/')
            require(member.isfile() and name not in files and all(re.fullmatch(r'[A-Za-z0-9_. -]+', p)
                    and p not in ('.', '..') for p in parts), '归档中的 Data 路径不符')
            with bundle.extractfile(member) as raw:
                sha = hashlib.file_digest(raw, 'sha256').hexdigest()
            files[name] = (member.size, sha)
    require(len(files) == EXPECTED['data_files'] == 74 and sum(size for size, _ in files.values()) == 427013457 and
            seals == {name: sha for name, (_, sha) in files.items()} and
            fingerprint(seals) == EXPECTED['inventory_sha256'], '74 项资源与已核查清单不符')
    return dict(sorted(files.items()))


def registration(raw):
    info = json.loads(raw)
    require((info['identifier'], info['version'], info['build'], info['executable']) ==
            (APP, '10.1.3', '32', 'BanGDream'), '设备安装版本不符合 10.1.3 build 32')
    app = info['path']
    require(re.fullmatch(r'/(?:private/)?var/containers/Bundle/Application/' + UUID + r'/BanGDream\.app', app),
            '应用登记路径异常')
    container = info.get('container')
    if container is not None:
        require(re.fullmatch(r'/(?:private/)?var/mobile/Containers/Data/Application/' + UUID, container),
                '游戏数据目录登记异常')
        container = re.sub(r'^/var/', '/private/var/', container)
    return re.sub(r'^/var/', '/private/var/', app), container


def wire(seq, words):
    args, output = DBG['rewrite_cli_command'](list(words))
    require(output is None and args == list(words) and words[0] in ('ls-info', 'stat', 'sha256', 'ls', 'unity-audit'),
            '请求类型不符')
    return DBG['request_bytes'](seq, args)


def verify_row(directory, row, words):
    require(row['argv'] == list(words) and type(row['seq']) is int and row['seq'] > 0 and
            row['status'] in ('OK', 'ERR') and row['transport'] in ('usb', 'tcp') and
            row['file'] == f"{row['seq']:03d}.txt", '请求与回执不匹配')
    wire(row['seq'], words)
    file = directory / row['file']
    require(not file.is_symlink() and file.is_file() and file.stat().st_size <= 65536, '响应文件类型或大小异常')
    raw = file.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == row['sha256'], '回执摘要不匹配')
    return raw


def stat_fields(raw):
    match = re.fullmatch(rb'mode=([0-7]{7}) uid=\d+ gid=\d+ size=(\d+) inode=(\d+) mtime=(-?\d+)\n?', raw)
    require(match, 'stat 响应格式异常')
    mode, size, inode, mtime = match.groups()
    return int(mode, 8), int(size), int(inode), int(mtime)


def location(directory):
    path = Path(directory).resolve(strict=True)
    require(path.parent == HIL and path.is_dir() and not (path / 'requests.jsonl').is_symlink(),
            '需要当前真机运行目录')
    return path


def ledger_row(stream):
    data = stream.readline()
    require(data.endswith(b'\n'), '请求清单缺行或未写完')
    return json.loads(data)


class Session:
    def __init__(self, directory, request=None, offset=None):
        self.directory = location(directory)
        self.ledger = self.directory / 'requests.jsonl'
        self.request = request
        self.offset = offset
        self.first = None
        self.last = None
        self.error = None
        self.records = []

    def get(self, *words, optional=False):
        if self.offset is None:
            self.offset = self.ledger.stat().st_size if self.ledger.exists() else 0
        if self.first is None:
            self.start = self.offset
        if self.request is not None:
            wire(1, words)
            position = self.ledger.stat().st_size if self.ledger.exists() else 0
            require(self.offset == position, '检测到并发请求，采集已中止')
            try:
                response = self.request(*words)
            except RuntimeError:
                if not self.ledger.exists() or self.ledger.stat().st_size == position:
                    raise
                response = None
        with self.ledger.open('rb') as stream:
            stream.seek(self.offset)
            row = ledger_row(stream)
            self.offset = stream.tell()
        raw = verify_row(self.directory, row, words)
        require(self.last is None or row['seq'] == self.last + 1, '请求序号中断')
        if self.first is None:
            self.first = row['seq']
        self.last = row['seq']
        self.records.append(row)
        self.error = None
        if row['status'] == 'ERR':
            require(optional, f"设备拒绝第 {row['seq']} 条请求")
            self.error = 'missing' if raw.rstrip().endswith(b': No such file or directory') else 'unavailable'
            return None
        if self.request is not None:
            require(response == raw or response == raw.decode('utf-8'), '调用返回值与实测文件不一致')
        return raw

    def proof(self):
        return dict(first=self.first, last=self.last, count=len(self.records), offset=self.start,
                    receipt_sha256=fingerprint(self.records),
                    failed=[row['seq'] for row in self.records if row['status'] == 'ERR'])


def directories(files):
    expected = {}
    for name in files:
        entry = PurePosixPath('Data', name)
        for parent in entry.parents:
            if parent == PurePosixPath('.'):
                break
            expected.setdefault(str(parent), set()).add(entry.name)
            entry = parent
    return dict(sorted(expected.items()))


def check_data(session, app, files):
    extra = 0
    absent = 0
    unreadable = 0
    for directory, expected in directories(files).items():
        listing = session.get('ls', app + '/' + directory, optional=True)
        if listing is None:
            unreadable += 1
            continue
        names = listing.decode().splitlines()
        require(len(names) == len(set(names)), 'Data 目录返回重名项目')
        extra += len(set(names) - expected)
        absent += len(expected - set(names))
    verified = {}
    failures = {}
    for number, (name, (size, reference)) in enumerate(files.items(), 1):
        remote = app + '/Data/' + name
        info = session.get('stat', remote, optional=True)
        if info is None:
            failures[number] = session.error
            continue
        mode, length, _, _ = stat_fields(info)
        require(stat.S_ISREG(mode), f'Data 第 {number} 项文件类型异常')
        sha = session.get('sha256', remote, optional=True)
        if sha is None:
            failures[number] = 'digest_error'
        elif length != size:
            failures[number] = 'size_mismatch'
        elif sha.decode().strip() != reference:
            failures[number] = 'digest_mismatch'
        else:
            verified[name] = reference
    complete = not (extra or absent or unreadable or failures) and verified.keys() == files.keys()
    return dict(expected=len(files), verified=len(verified), bytes_verified=sum(files[k][0] for k in verified),
                verified_inventory_sha256=fingerprint(verified), unexpected_entries=extra,
                absent_entries=absent, unreadable_directories=unreadable, failures=failures, complete=complete)


def master_manifest(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4 * 1024 * 1024,
            '主数据清单须为本地普通文件')
    meta = read(path)
    require(set(meta) == {'bundle', 'version', 'build', 'resource_version', 'files'} and
            (meta['bundle'], meta['version'], meta['build']) == (APP, '10.1.3', '32') and
            re.fullmatch(r'[A-Za-z0-9._-]{1,80}', meta['resource_version']) and
            isinstance(meta['files'], list) and meta['files'], '主数据清单版本或结构不符')
    names = set()
    for item in meta['files']:
        require(set(item) == {'path', 'bytes', 'sha256'} and type(item['bytes']) is int and
                0 < item['bytes'] <= 1024 ** 3 and HEX.fullmatch(item['sha256']), '主数据条目摘要或长度异常')
        relative = item['path']
        require(len(relative) <= 300 and re.fullmatch(
            r'(?:Documents|Library/Caches|Library/Application Support)/'
            r'(?:[Mm]aster(?:[Dd]ata|_data)?/(?:[A-Za-z0-9_-]+/){0,4}[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*'
            r'|[Mm]aster(?:[Dd]ata|_data)?(?:\.(?:dat|bin|bytes|json|db|sqlite|cache))?)', relative)
            and not re.search(r'(?i)(?:account|auth|login|session|token|cookie|profile|player|user|password|credential|secret)', relative)
            and relative.casefold() not in names, '主数据清单包含重复路径或未授权项目')
        names.add(relative.casefold())
    return meta


def master_status(session, container, meta):
    if meta is None:
        return dict(status='expected_manifest_required', coverage_pct=None, missing=None)
    if container is None:
        return dict(status='game_container_unavailable', coverage_pct=None, missing=None)
    items = []
    for index, entry in enumerate(meta['files'], 1):
        path = container + '/' + entry['path']
        result = dict(index=index, expected_bytes=entry['bytes'], expected_sha256=entry['sha256'])
        items.append(result)
        before = session.get('stat', path, optional=True)
        if before is None:
            result['state'] = session.error
            continue
        mode, length, _, _ = stat_fields(before)
        require(stat.S_ISREG(mode), '主数据目标文件类型异常')
        result['observed_bytes'] = length
        sha = session.get('sha256', path, optional=True)
        after = session.get('stat', path, optional=True)
        if sha is None or before != after:
            result['state'] = 'unreadable_or_changed'
            continue
        actual = sha.decode().strip()
        require(HEX.fullmatch(actual), '设备摘要格式不符')
        result['observed_sha256'] = actual
        result['state'] = 'match' if (length, actual) == (entry['bytes'], entry['sha256']) else 'mismatch'
    matches = sum(item['state'] == 'match' for item in items)
    missing = sum(item['state'] == 'missing' for item in items)
    unknown = sum(item['state'] in ('unavailable', 'unreadable_or_changed') for item in items)
    return dict(status='provided_manifest_checked', resource_version_sha256=fingerprint(meta['resource_version']),
                supplied_manifest_sha256=fingerprint(meta), expected=len(items), matched=matches,
                coverage_pct=100 * matches / len(items), missing=None if unknown else missing,
                confirmed_missing=missing, unknown=unknown, items=items)


def inspect(session, files, master=None):
    app, container = registration(session.get('ls-info', APP))
    root = stat_fields(session.get('stat', app))
    require(stat.S_ISDIR(root[0]), '应用路径没有指向目录')
    data = check_data(session, app, files)
    runtime = master_status(session, container, master)
    require(stat_fields(session.get('stat', app)) == root and
            registration(session.get('ls-info', APP)) == (app, container),
            '核查期间应用登记或目录发生变化')
    return dict(version='10.1.3', build='32', data=data, master=runtime, proof=session.proof())


def save(name, report):
    path = HERE / name
    raw = BASE['encoded'](report)
    if path.exists():
        require(not path.is_symlink() and path.read_bytes() == raw, '已存在不同内容的同名凭据')
    else:
        with tempfile.NamedTemporaryFile(dir=HERE, delete=False) as stream:
            stream.write(raw)
        pending = Path(stream.name)
        try:
            path.hardlink_to(pending)
        finally:
            pending.unlink()
    return path


def exercise(request, directory):
    folder = location(directory)
    files = manifest()
    master = master_manifest(MASTER) if MASTER.exists() else None
    with (HERE / 'capture.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        session = Session(folder, request=request)
        report = inspect(session, files, master)
        result = save(f'{folder.name}-{session.first:03d}-data.json', report)
    print('UNITY-DATA', report['data']['verified'], '/', len(files), report['master']['status'], result.name, flush=True)
    require(report['data']['complete'], '已保留逐项差异，安装包核验未通过')
    if master:
        require(report['master'].get('matched') == len(master['files']), '已保留主数据差异')
    return report


def snapshot_digest(resource_sha256, launches):
    material = 'elish-unity-snapshot-v1\ncom.bilibili.star\t10.1.3\t32\n'
    material += (resource_sha256 or '-') + '\n'
    for entry in launches:
        material += '\t'.join((entry['start_sha256'], '1' if entry['complete'] else '0',
                               str(entry['master_errors']), str(entry['wording_errors']),
                               str(entry['null_configs']))) + '\n'
    return hashlib.sha256(material.encode()).hexdigest()


def runtime_snapshot(session):
    app = registration(session.get('ls-info', APP))
    records = {}
    header = None
    while True:
        page = json.loads(session.get('unity-audit', str(len(records))))
        require(set(page) == {'bundle', 'version', 'build', 'resource_sha256', 'snapshot_sha256',
                              'offset', 'total', 'files', 'launches'} and
                (page['bundle'], page['version'], page['build']) == (APP, '10.1.3', '32'), '运行时诊断版本异常')
        require(type(page['offset']) is int and page['offset'] == len(records) and
                HEX.fullmatch(page['snapshot_sha256']) and
                (page['resource_sha256'] is None or HEX.fullmatch(page['resource_sha256'])), '诊断快照或分页异常')
        items = page.pop('files')
        page.pop('offset')
        if header is None:
            header = page
        require(header == page and isinstance(items, list) and len(items) <= 128, '采集期间快照发生变化')
        total = header['total']
        if total is None:
            require(not items, '未提供完整清单时禁止报告逐项覆盖')
            break
        require(type(total) is int and 0 < total <= 100000 and header['resource_sha256'] and
                0 < len(items) <= total - len(records), '运行时清单数量异常')
        for row in items:
            require(set(row) == {'id_sha256', 'expected_sha256', 'actual_sha256', 'state'} and
                    HEX.fullmatch(row['id_sha256']) and row['id_sha256'] not in records and
                    HEX.fullmatch(row['expected_sha256']) and row['state'] in ('read', 'missing', 'unavailable'),
                    '主数据摘要标识重复或无效')
            if row['state'] == 'read':
                require(HEX.fullmatch(row['actual_sha256']), '实测摘要缺失')
            else:
                require(row['actual_sha256'] is None, '未读文件不能携带实测摘要')
            records[row['id_sha256']] = row
        if len(records) == total:
            break
    launches = header['launches']
    require(isinstance(launches, list) and len(launches) <= 3, '启动记录数量异常')
    seen = set()
    for entry in launches:
        require(set(entry) == {'start_sha256', 'complete', 'master_errors', 'wording_errors', 'null_configs'} and
                HEX.fullmatch(entry['start_sha256']) and entry['start_sha256'] not in seen and
                type(entry['complete']) is bool, '启动边界或身份异常')
        seen.add(entry['start_sha256'])
        for field in ('master_errors', 'wording_errors', 'null_configs'):
            require(type(entry[field]) is int and entry[field] >= 0, '启动事件计数无效')
        require(entry['wording_errors'] <= entry['master_errors'], '文案错误数超过主数据错误总数')
    require(header['snapshot_sha256'] == snapshot_digest(header['resource_sha256'], launches),
            '诊断快照摘要与返回内容不一致')
    require(registration(session.get('ls-info', APP)) == app, '采集期间客户端登记变化')
    matched = sum(r['expected_sha256'] == r['actual_sha256'] for r in records.values())
    unreadable = sum(r['state'] == 'unavailable' for r in records.values())
    missing = sum(r['state'] == 'missing' for r in records.values())
    return dict(**header, proof=session.proof(), files=list(records.values()),
                coverage_pct=100 * matched / total if total else None,
                missing=missing if total and not unreadable else None,
                load_errors_min=sum(r['master_errors'] for r in launches) if launches else None,
                complete_launches=sum(r['complete'] for r in launches))


def exercise_runtime(request, directory):
    folder = location(directory)
    with (HERE / 'capture.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        session = Session(folder, request=request)
        report = runtime_snapshot(session)
        result = save(f'{folder.name}-{session.first:03d}-runtime.json', report)
    print('UNITY-DATA', report['total'], report['complete_launches'], report['load_errors_min'], result.name, flush=True)
    return report

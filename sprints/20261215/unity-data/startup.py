from collections import Counter
import json
import plistlib
import re
from uuid import UUID

from evidence import (APP, CLIENT, DECODER, HIL, LEGACY, LOCAL, PACKAGE, TARGET, command,
                      digest, fingerprint, read, receipt, require, rows)


STARTS = (
    ('owner-1412', 'gfx-play-long14', 31, [('current', 'capture-later')]),
    ('owner-1412', 'gfx-play-long14', 76, [('restart', 'restart-capture'), ('draw', 'draw-capture')]),
    ('sound-1412', 'gfx-audio-long14', 35, [('launch', 'launch-capture'), ('live', 'live-capture')]),
)
TITLES = (
    ('input23-region', 'gfx-region23', 18), ('audio24-title', 'gfx-window24', 18),
    ('ram31-title', 'gfx-ram31', 20), ('ram32-title', 'gfx-ram32', 20),
)
UNITY_FORMAT = 0x80011978
UNITY_SENDER = 'CF2BBD8D-BFF4-38CA-A3ED-57CF11641CA1'
SIGNALS = {
    'start': 'TitleController:GameStart(', 'home': 'ScreenLayerHome:OnInitComponent(',
    'master_error': 'master data load error.', 'master_load': 'CE.MasterDataManager:LoadMasterData(',
    'collection': 'CE.MasterDataManager:GetMasterWordingCollections(',
    'wording': 'CE.WordingManager:LoadWordData(', 'reporter': 'biliCrashReportException',
    'postprocess': 'CE.MasterDataManager:postProcessDownloadMaster(',
    'master_save': 'CE.MasterDataManager:SaveMasterData(',
    'master_download': 'CE.MasterDataManager:DownloadMasterData(',
    'missing_script': 'The referenced script on this Behaviour',
    'possible_loss': 'MasterDataが消えている可能性あり',
    'not_loaded': 'マスタデータをロードできていません', 'null_config': 'commonConfigTypeがnullです',
}


def version_evidence():
    records = read(CLIENT)['runs']
    require(len(records) == 3 and all(r['source_sha256'] == TARGET and r['version'] == '10.1.3' and
            r['build'] == '32' and r['reached_login'] for r in records.values()), '客户端准入记录变化')
    history = []
    for path in sorted((LEGACY / 'unity').glob('pid-*.log')):
        data = path.read_bytes().splitlines()
        history.append(dict(sha256=digest(path), title_starts=data.count(b'TitleController:GameStart()'),
                            master_errors=data.count(b'master data load error.')))
    require(len(history) == 4, '旧版启动记录不足')
    old_path = LEGACY / 'bd24-repeat/installed.json'
    old_info = read(old_path)
    require((old_info['CFBundleIdentifier'], old_info['CFBundleShortVersionString'], old_info['CFBundleVersion']) ==
            (APP, '9.4.3', '22'), '历史真机安装信息不匹配')
    return dict(legacy=history, legacy_info_sha256=digest(old_path), client_sha256=digest(CLIENT),
                reached_login=len(records))


def image(folder, tag, meta):
    base = LOCAL / 'images' / tag
    spec = read(base / f'{tag}.manifest.json')
    game = spec['game']
    require({k: v for k, v in game.items() if k != 'native'} == meta and
            digest(PACKAGE / 'native-executable') == game['native']['sha256'], '启动镜像中的客户端不匹配')
    gate = read(base / folder.name / 'pregate.json')
    require(gate['status'] == gate['pregate_status'] == gate['stage3_status'] == 'PASS' and
            all(step['status'] == 'PASS' for step in gate['checks']), '启动门禁异常')
    path = base / spec['image']
    require(path.resolve().parent == base and digest(path) == spec['image_sha256'] == gate['artifacts']['candidate']
            and spec['image_sha256'].encode() in (folder / 'boot.log').read_bytes(), '启动镜像摘要不匹配')
    return dict(tag=tag, image_sha256=spec['image_sha256'], native_sha256=game['native']['sha256'],
                boot_log_sha256=digest(folder / 'boot.log'), requests_sha256=digest(folder / 'requests.jsonl'))


def registration(meta):
    folder = HIL / 'play-1411'
    version, = [r for r in rows(folder / 'requests.jsonl') if r['argv'] == ['ls-info', APP]]
    path = receipt(folder, version, 'ls-info')
    info = read(path)
    require(all(info[key] == meta[key] for key in ('identifier', 'version', 'build', 'executable')) and
            info['path'].endswith('/' + meta['app']), '真机应用登记与安装输入不匹配')
    proof = dict(request=version['seq'], sha256=digest(path), version=info['version'], build=info['build'],
                 run=folder.name, **image(folder, 'gfx-play1411', meta))
    return info['path'] + '/' + info['executable'], proof


def game_pids(file, executable):
    suffix = (' ' + executable).encode()
    return [int(line.split()[0]) for line in file.read_bytes().splitlines() if line.endswith(suffix)]


def process(folder, seq, executable):
    data = rows(folder / 'requests.jsonl')
    index = {entry['seq']: entry for entry in data}
    require(len(data) == len(index) and list(index) == sorted(index), '回执序号重复或乱序')
    launch = receipt(folder, index[seq], 'open-app')
    require(index[seq]['argv'] == ['open-app', APP] and APP.encode() in launch.read_bytes(), '启动应用不匹配')
    pid, = game_pids(receipt(folder, index[seq + 1], 'ps'), executable)
    if folder.name == 'owner-1412' and seq == 76:
        old_pid, = game_pids(receipt(folder, index[32], 'ps'), executable)
        stopped = receipt(folder, index[71], 'kill').read_text()
        require(old_pid != pid and re.search(rf'\bpid={old_pid}\b', stopped) and
                not game_pids(receipt(folder, index[72], 'ps'), executable), '前一进程终止凭据不完整')
    return pid


def capture(directory, ledger):
    items = rows(ledger)
    require('start' in items[0] and 'end' in items[-1], '归档没有采集起止记录')
    files = set()
    for item in items[1:-1]:
        name = item['file']
        require(re.fullmatch(r'version\.plist|timesync/[\w.-]+\.timesync|'
                             r'(Persist|Special|HighVolume|Signpost)/[\w.-]+\.tracev3', name), '日志文件类型异常')
        path = directory / name
        require(path.resolve().is_relative_to(directory) and path not in files and
                path.stat().st_size == item['before']['size'] <= item['after']['size'] and
                digest(path) == item['sha256'], '归档内容校验失败')
        files.add(path)
    traces = sorted(path for path in files if path.suffix == '.tracev3')
    require(traces and traces == sorted(directory.glob('*/*.tracev3')) and
            {p for p in files if p.suffix == '.timesync'} == set(directory.glob('timesync/*.timesync')),
            '归档文件与采集清单不一致')
    clock = command('/usr/bin/log', 'raw-dump', '--no-pager', '--timesync', directory / 'timesync').decode()
    last = clock.rsplit('== boot', 1)[1]
    boot = UUID(re.search(r'uuid:\s+(\S+)', last)[1])
    num, den = map(int, re.search(r'timebase:\s+(\d+) / (\d+)', last).groups())
    require(num > 0 and den > 0, '时钟比例无效')
    return boot, (num, den), traces


def classify(message):
    text = '\n'.join(message['public'])
    labels = set()
    # 归档中部分日文由 UTF-8 字节经过 MacRoman 映射，限定到已知诊断短语。
    for label, needle in SIGNALS.items():
        if needle in text or (not needle.isascii() and needle.encode().decode('mac_roman') in text):
            labels.add(label)
    if re.search(r'file not found|filenotfoundexception|directorynotfoundexception|no such file', text, re.I):
        labels.add('file_missing')
    if re.search(r'assetbundle.*tim(eout|ed out)|tim(eout|ed out).*assetbundle', text, re.I):
        labels.add('bundle_timeout')
    if 'null_config' in labels:
        config, = re.findall(r'commonConfigId\s*:\s*([0-9]+)', text)
        labels.add('config_' + config)
    return frozenset(labels)


def messages(boot, pid, traces):
    raw = command(DECODER, boot.hex.upper(), str(pid), *traces)
    events = {}
    for line in raw.splitlines():
        entry = json.loads(line)
        if entry['fmt'] != UNITY_FORMAT:
            continue
        require(entry['pid'] == pid, '进程编号不匹配')
        key = entry['ticks'], entry['thread']
        value = entry['pc'], classify(entry)
        require(events.setdefault(key, value) == value, '同一事件分类或位置冲突')
    return events


def check_index(archive, boot, pid, app_uuid, events):
    metadata = plistlib.loads((archive / 'Info.plist').read_bytes())
    require(UUID(metadata['EndTimeRef']['UUID']) == boot, '归档启动标识不符')
    raw = command('/usr/bin/log', 'show', '--archive', archive, '--style', 'ndjson', '--no-pager',
                  '--info', '--debug', '--predicate', f'processID == {pid}')
    indexed = set()
    for line in raw.splitlines():
        event = json.loads(line)
        if event.get('traceID', 0) >> 32 != UNITY_FORMAT or UUID(event['bootUUID']) != boot:
            continue
        key = event['machTimestamp'], event['threadID']
        require(event['processImageUUID'] == app_uuid and event['senderImageUUID'] == UNITY_SENDER and
                key in events and (events[key][0] - event['senderProgramCounter']) % 4096 == 0,
                '系统索引与解码记录不一致')
        indexed.add(key)
    require(indexed and indexed == events.keys(), 'Unity 事件索引不完整')


def summarize(events, clock, full):
    ordered = sorted((ticks, thread, flags) for (ticks, thread), (_, flags) in events.items())
    start, = [t for t, _, labels in ordered if 'start' in labels]
    homes = [t for t, _, labels in ordered if 'home' in labels and t > start]
    require(bool(homes) == full, '主页边界变化')
    end = min(homes) if full else ordered[-1][0]
    window = [(t, thread, flags) for t, thread, flags in ordered if t <= end]
    counts = Counter(label for _, _, flags in window for label in flags)
    errors = [(t, flags) for t, _, flags in window if 'master_error' in flags]
    direct = [flags for _, _, flags in window if 'reporter' not in flags]
    configs = {key for key in counts if key.startswith('config_')}
    alerts = [(thread, flags) for _, thread, flags in window
              if flags & {'master_error', 'possible_loss', 'not_loaded'}]
    triplets = sum(a == b == c and 'master_error' in x and 'possible_loss' in y and 'not_loaded' in z
                   for (a, x), (b, y), (c, z) in zip(alerts, alerts[1:], alerts[2:]))
    num, den = clock

    def relative(tick):
        return round((tick - start) * num / (den * 1000))

    summary = dict(
        unique_events=len(events), observed_events=len(window), first_us=relative(window[0][0]),
        end_us=relative(end), reached_home=bool(homes), master_errors=len(errors),
        same_thread_alert_triplets=triplets, distinct_null_configs=len(configs),
        null_config_us=[relative(t) for t, _, flags in window if 'null_config' in flags],
        wording_errors=sum({'master_load', 'collection', 'wording'} <= flags for _, flags in errors),
        error_us=[relative(t) for t, _ in errors],
        alerts={name: counts[name] for name in ('possible_loss', 'not_loaded', 'null_config',
                                               'missing_script', 'bundle_timeout', 'file_missing')},
        config_context={name: sum({'null_config', name} <= flags for flags in direct)
                        for name in ('postprocess', 'master_save', 'master_download')},
    )
    return summary, configs


def audit(meta):
    native = PACKAGE / 'native-executable'
    app_uuid = command('/usr/bin/dwarfdump', '--uuid', native).decode().split()[1]
    require(app_uuid == '473CEBD2-D493-3B8C-9A85-BEEA247CAE6C', '客户端二进制标识不符')
    executable, installed = registration(meta)
    sources = {}
    configurations = []
    identities = []
    launches = []
    for name, tag, seq, scopes in STARTS:
        folder = HIL / name
        if name not in sources:
            sources[name] = image(folder, tag, meta)
        pid = process(folder, seq, executable)
        combined = {}
        archives = []
        identities_seen = set()
        for scope, capture_name in scopes:
            archive = folder / scope / 'weather.logarchive'
            ledger = folder / f'{capture_name}.jsonl'
            boot, clock, traces = capture(archive, ledger)
            identities_seen.add((boot, clock))
            events = messages(boot, pid, traces)
            check_index(archive, boot, pid, app_uuid, events)
            previous = read(folder / scope / 'game-summary.json')['game']
            require(sorted(t for t, _ in events) == sorted(e['ticks'] for e in previous) and
                    sorted(t for (t, _), (_, labels) in events.items() if 'master_error' in labels) ==
                    sorted(e['ticks'] for e in previous if 'master data load error' in e['category']),
                    '历史事件时间或错误记录不符')
            old_size = len(combined)
            for k, v in events.items():
                require(combined.setdefault(k, v) == v, '多份采集内容矛盾')
            archives.append(dict(scope=scope, events=len(events), added=len(combined) - old_size,
                                 ledger_sha256=digest(ledger), summary_sha256=fingerprint(previous)))
        (boot, clock), = identities_seen
        identities.append((boot, pid))
        summary, configs = summarize(combined, clock, True)
        configurations.append(configs)
        launches.append(dict(run=name, request=seq, captures=archives, **summary))
    require(len(set(identities)) == 3 and identities[0][0] == identities[1][0] != identities[2][0],
            '三次启动身份不匹配')
    titles = []
    for name, tag, seq in TITLES:
        folder = HIL / name
        sources[name] = image(folder, tag, meta)
        pid = process(folder, seq, executable)
        ledger = folder / 'capture.jsonl'
        boot, clock, traces = capture(folder / 'diagnostics', ledger)
        require((boot, pid) not in identities, '标题记录重复')
        identities.append((boot, pid))
        events = messages(boot, pid, traces)
        summary, _ = summarize(events, clock, False)
        titles.append(dict(run=name, request=seq, ledger_sha256=digest(ledger), **summary))
    return dict(sources=sources, history=version_evidence(), registration=installed, decoder_sha256=digest(DECODER),
                captured_events=sum(capture['events'] for record in launches for capture in record['captures']),
                unique_events=sum(record['unique_events'] for record in launches),
                observed_events=sum(record['observed_events'] for record in launches),
                shared_null_configs=len(set.intersection(*configurations)),
                through_home=launches, title_only=titles, boots=len({b for b, _ in identities[:3]}),
                starts=len(launches), master_errors=sum(item['master_errors'] for item in launches))

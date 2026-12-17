import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess


HERE = Path(__file__).resolve().parent
API = runpy.run_path(str(HERE / 'capture.py'))
require = API['require']
fingerprint = API['fingerprint']
Session = API['Session']
HIL = API['HIL']
REFERENCE = API['REFERENCE']
START = 'TitleController:GameStart'
HOME = 'ScreenLayerHome:OnInitComponent'
WORDING = {'CE.MasterDataManager:LoadMasterData', 'CE.MasterDataManager:GetMasterWordingCollections',
           'CE.WordingManager:LoadWordData'}


def game_summary(folder, scope):
    require(re.fullmatch(r'[a-zA-Z0-9_-]+', scope), '采集名无效')
    path = folder / scope / 'game-summary.json'
    require(path.resolve(strict=True) == path and path.is_file(), '游戏摘要路径异常')
    raw = subprocess.check_output(['/usr/bin/jq', '-ce', '.game', path],
                                  cwd=HERE, stderr=subprocess.DEVNULL, timeout=20)
    events = json.loads(raw)
    require(isinstance(events, list) and events, '当前采集缺少游戏事件')
    for row in events:
        require(set(row) == {'ticks', 'category', 'methods'} and type(row['ticks']) is int and row['ticks'] > 0
                and isinstance(row['category'], list) and isinstance(row['methods'], list) and
                all(isinstance(value, str) for value in row['category'] + row['methods']), '游戏事件格式错误')
    require(all(a['ticks'] < b['ticks'] for a, b in zip(events, events[1:])), '事件顺序或时间唯一性异常')
    return events


def start_window(captures):
    joined = {}
    starts = set()
    for events in captures:
        first = [e['ticks'] for e in events if START in e['methods']]
        require(len(first) == 1, '每份游戏摘要都需要一次独立标题启动')
        starts.add(first[0])
        for event in events:
            require(joined.setdefault(event['ticks'], event) == event, '同一时刻的多份采集存在冲突')
    ordered = [joined[t] for t in sorted(joined)]
    require(len(starts) == 1, '多个游戏进程须分开核验')
    start, = starts
    home = next((e['ticks'] for e in ordered if e['ticks'] > start and HOME in e['methods']), None)
    early = [e for e in ordered if home is None or e['ticks'] <= home]
    errors = [e for e in early if 'master data load error' in e['category']]
    return dict(captures=len(captures), unique_events=len(ordered), observed_events=len(early),
                reached_home=home is not None, errors_observed=len(errors),
                master_errors=len(errors) if home is not None else None,
                wording_errors=sum(WORDING <= set(e['methods']) for e in errors),
                game_sha256=fingerprint(ordered))


def historical():
    reference = REFERENCE['startup']
    info = reference['registration']
    session = Session(HIL / info['run'], offset=0)
    raw = session.get('ls-info', API['APP'])
    app, _ = API['registration'](raw)
    require(session.first == info['request'] and session.records[0]['sha256'] == info['sha256'], '历史安装回执异常')
    files = API['manifest']()
    directories = API['directories'](files)
    commands = [('ls-info', API['APP']), ('stat', app)]
    commands.extend(('ls', app + '/' + directory) for directory in directories)
    for name in files:
        commands.extend((op, app + '/Data/' + name) for op in ('stat', 'sha256'))
    commands.extend([('stat', app), ('ls-info', API['APP'])])
    lengths = [len(API['wire'](seq, words)) for seq, words in enumerate(commands, 1)]
    launches = []
    for previous in reference['through_home']:
        folder = API['location'](HIL / previous['run'])
        samples = []
        for capture in previous['captures']:
            events = game_summary(folder, capture['scope'])
            require(fingerprint(events) == capture['summary_sha256'], '历史游戏摘要变化')
            samples.append(events)
        result = start_window(samples)
        require(all(result[k] == previous[k] for k in ('reached_home', 'unique_events', 'observed_events',
                                                        'master_errors', 'wording_errors')), '启动事件与历史证据不符')
        launches.append(result)
    return dict(version=info['version'], build=info['build'], registration_sha256=info['sha256'],
                local_files=len(files), data_bytes=sum(size for size, _ in files.values()),
                directories=len(directories), planned_requests=len(commands), max_request_bytes=max(lengths),
                device_files_verified=None, runtime_master_coverage=None, historical_starts=launches)


def replay(folder, name):
    require(re.fullmatch(re.escape(folder.name) + r'-[0-9]{3,}-(?:data|runtime)\.json', name),
            '仅接受本次采集的结果文件名')
    path = HERE / name
    require(path.is_file() and not path.is_symlink(), '采集结果路径异常')
    stored = API['read'](path)
    proof = stored['proof']
    offset = proof['offset']
    require(type(offset) is int and offset >= 0, '回执位置异常')
    session = Session(folder, offset=offset)
    prefix = f"{folder.name}-{proof['first']:03d}"
    if name == prefix + '-data.json':
        master = None
        if stored['master']['status'] != 'expected_manifest_required':
            master = API['master_manifest'](API['MASTER'])
        result = API['inspect'](session, API['manifest'](), master)
    else:
        require(name == prefix + '-runtime.json', '报告与采集目录不匹配')
        result = API['runtime_snapshot'](session)
    require(API['BASE']['encoded'](result) == path.read_bytes(), '回执复算结果不一致')
    print('reproduced', fingerprint(result), 'receipts', result['proof']['count'])
    if 'data' in result:
        master = result['master']
        print('Data', result['data']['verified'], 'master', master['status'], master.get('matched'))
        if not result['data']['complete'] or any(item['state'] != 'match' for item in master.get('items', [])):
            return 1
        return 0 if master['status'] == 'provided_manifest_checked' else 2
    print('master', result['coverage_pct'], 'launches', result['complete_launches'], 'errors', result['load_errors_min'])
    if result['load_errors_min'] or result['missing'] or any(item['state'] == 'read' and
            item['expected_sha256'] != item['actual_sha256'] for item in result['files']):
        return 1
    return 0 if result['complete_launches'] == 3 and result['coverage_pct'] == 100 else 2


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--offline', action='store_true')
    group.add_argument('--replay', metavar='REPORT')
    group.add_argument('--events', nargs='+', metavar='SCOPE')
    parser.add_argument('--run')
    args = parser.parse_args()
    if args.offline:
        result = historical()
        path = API['save']('offline-results.json', result)
        print('offline', fingerprint(result), path.name, 'Data', result['local_files'],
              'planned', result['planned_requests'], 'historical_errors',
              [row['master_errors'] for row in result['historical_starts']])
        return 0
    require(args.run and re.fullmatch(r'[A-Za-z0-9_.-]+', args.run), '请给出 --run 运行目录名')
    folder = API['location'](HIL / args.run)
    if args.replay:
        return replay(folder, args.replay)
    require(len(set(args.events)) == len(args.events), '采集范围重复')
    events = [game_summary(folder, scope) for scope in args.events]
    result = start_window(events)
    file = API['save'](f"{folder.name}-{result['game_sha256'][:16]}-events.json", result)
    print('home', result['reached_home'], 'errors_observed', result['errors_observed'],
          'wording', result['wording_errors'], file.name)
    if result['errors_observed']:
        return 1
    return 0 if result['reached_home'] else 2


if __name__ == '__main__':
    raise SystemExit(main())

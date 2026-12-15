import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from itertools import pairwise
import json
import locale
import math
from pathlib import Path
import plistlib
import re
import runpy
import statistics
import subprocess
import sys


HERE = Path(__file__).resolve().parent
SESSION = runpy.run_path(str(HERE / 'verify-session.py'))
UI, LOAD = SESSION['UI'], SESSION['LOAD']
ROOT, LOCAL = UI['ROOT'], UI['LOCAL']
require, small, read, lines, digest = (UI[k] for k in ('require', 'small', 'read', 'lines', 'digest'))
HIL = LOCAL / 'gfx-hil'
FLOW = HIL / 'ui47-flow'
REPORTS = LOCAL / 'gfx-work/coreduet-ui47-flow'
APPLE = LOCAL / 'elish-display/venus-hwdec/apple-evidence'
IPSW = APPLE / 'tools/ipsw'
DSC = APPLE / 'dsc-21H461/dyld_shared_cache_arm64'
TRACE = LOCAL / 'gfx-work/weather-trace/target/debug/bangdream-trace'
RESULT = HERE / 'prediction-results.json'
RECEIPT_SHA = 'e3b9009a7ee3d81027f04b1e3af3e893dcae2ff49427ef8f60b48a0da0c6b7af'
RECORD_SHA = '961a2d364f9e0e9e7545a50f0149c42a4d9014b5b14bddefb376be02f3500415'
LEDGER_SHA = '4874a1bce00bf372acb48a1ea52078ab92766bd70b5df9efb69a534434b81ac7'
TOOLS = {IPSW: '29ec36460f704e0daab70564e5a292a5306fdd5853f4ea790393488af7feb210',
         TRACE: 'dab151253e68968d8a4d00096b5d5acc596e267990f264443c6b863442f5abf3'}
FRAMES = {
    'storage': ('CoreDuet', '-[_DKKnowledgeStorage executeQuery:error:]'),
    'prediction': ('CoreDuet', '-[_DKPredictionQuery executeUsingCoreDataStorage:error:]'),
    'event': ('CoreDuet', '-[_DKEventQuery executeUsingCoreDataStorage:error:]'),
    'biome': ('CoreDuet', '-[_DKBiomeQuery executeBiomeQueryError:]'),
    'subscription': ('BiomePubSub', '-[BPSPublisher(BPSSubscribers) sinkWithCompletion:shouldContinue:]'),
    'filter': ('BiomePubSub', '-[BPSFilter nextEvent]'),
    'decode': ('BiomeStreams', '-[BMDKEvent initWithData:dataVersion:decodeMetadata:]'),
    'protobuf': ('BiomeStreams', '-[_BMDKEventCodec_DKPREvent decodeWithProtoData:]'),
}


def sha(path):
    require(path.resolve()==path and path.is_relative_to(LOCAL) and path.is_file(), '本地证据路径异常')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def execute(args):
    result = subprocess.run(args, capture_output=True, timeout=90)
    require(result.returncode==0, f'{Path(args[0]).name} 离线读取失败')
    return result


def library_ids():
    identifiers = {}
    for library in sorted({image for image, symbol in FRAMES.values()}):
        command = [IPSW, '--no-color', 'dyld', 'macho', DSC, library]
        info = json.loads(execute([*command, '-j']).stdout)
        identifier, = [row['uuid'] for row in info['loads'] if row['load_cmd']=='LC_UUID']
        identifiers[library] = identifier
        symbols = execute([*command, '-n']).stdout.decode()
        require(all(symbol in symbols for image,symbol in FRAMES.values() if image==library), '本机符号表缺少目标方法')
    return identifiers


def verify_blocks(path, receipt):
    require(digest(path)==receipt['sha256'] and path.stat().st_size==receipt['bytes'], '诊断文件摘要不符')
    with path.open('rb') as stream:
        for block in receipt['blocks']:
            require(block['offset']==stream.tell(), '诊断分块偏移不连续')
            data = stream.read(65536)
            require(len(data)==block['bytes']>0 and hashlib.sha256(data).hexdigest()==block['sha256'], '诊断分块不符')
        require(stream.tell()==receipt['bytes'], '诊断分块未覆盖完整报告')


def resource_report(path, receipt, identifiers, recording_start):
    verify_blocks(path, receipt)
    with path.open('rb') as stream:
        meta = json.loads(next(stream))
    require(meta['bug_type']=='202' and meta['name']=='coreduetd' and '21H461' in meta['os_version'], '诊断类型或系统版本不符')
    timestamp = datetime.strptime(meta['timestamp'], '%Y-%m-%d %H:%M:%S.%f %z')
    require(timestamp<recording_start, '历史诊断与录制顺序异常')
    decoded = execute([IPSW, '--no-color', 'symbolicate', path, DSC])
    warning = decoded.stderr.strip()
    require(not warning or (b'libobjc.A.dylib' in warning and b'selector' in warning and len(warning.splitlines())==1),
            '符号工具出现额外诊断')
    output = ' '.join(decoded.stdout.decode().split())
    require('SymptomsCPUUsage - coreduetd' in output and 'Event cpu usage' in output and 'Build 21H461' in output,
            'ipsw 解析报告失败')
    cpu = re.search(r'CPU: (\d+) seconds cpu time over (\d+) seconds \((\d+)% cpu average\)',output)
    require(cpu and 'exceeding limit of 50% cpu over 180 seconds' in output, 'CPU 报告摘要缺失')
    used, duration, percent = map(int,cpu.groups())
    duration_ms = int(meta['duration_ms'])
    require(used==90 and abs(duration-duration_ms/1000)<.5 and abs(used*100/duration-percent)<=.5,
            '诊断时长或 CPU 占用异常')
    counts = {}
    previous = -1
    for key,(library,symbol) in FRAMES.items():
        match = re.search(r'(\d+): (\d+) samples '+re.escape(library+' '+symbol)+' ',output)
        require(match and int(match[1])>previous, f'主要调用路径缺少 {key}')
        previous = int(match[1])
        counts[key] = int(match[2])
    require(all(a>=b>0 for a,b in pairwise(counts.values())), '调用分支样本数异常')

    # ipsw 的摘要省略请求方和调度状态。按已绑定整份摘要的原件行号核对人工摘录。
    citations = {
        '20261213-051634': (98,37,{'dasd':37},37,'Default','p-core'),
        '20261213-220622': (117,52,{'dasd':51,'audiomxd':1},49,'User Initiated','p-core'),
        '20261214-105235': (113,15,{'UNKNOWN':15},10,'Utility','e-core'),
    }
    line,total,origin,primary,qos,core = citations[timestamp.strftime('%Y%m%d-%H%M%S')]
    original = path.read_text().splitlines()
    require(all(any(library in text and identifier in text for text in original) for library,identifier in identifiers.items()),
            '系统库身份不符')
    require('On Behalf Of:' in original[14] and sum(origin.values())==total and
            all(f"{n} sample{'s' if n>1 else ''} {name} " in original[14] for name,n in origin.items()), '请求方摘录不符')
    require(f'Num samples:      {total} (' in original[line-1] and
            f'{primary} samples Non-Frontmost App' in original[line+1] and
            f'Effective Thread QoS {qos}, Requested Thread QoS Utility' in original[line+1] and
            original[line+1].endswith(core), '主要状态摘录不符')
    return dict(file=path.name, sha256=receipt['sha256'], bytes=receipt['bytes'], blocks=len(receipt['blocks']),
                report_utc=timestamp.astimezone(timezone.utc).isoformat(), duration_ms=duration_ms,
                cpu_seconds=used, reported_window_s=duration, reported_cpu_pct=percent, target_samples=total,
                on_behalf_of=origin, primary=dict(samples=primary, requested='Utility', effective=qos, core=core),
                source_lines=dict(origin=15, samples=line, primary=line+2), branch_samples=counts,
                libobjc_selector_warning=bool(warning))


def reports(recording_start):
    ledger = REPORTS/'receipts.json'
    require(digest(ledger)==RECEIPT_SHA, '诊断回执摘要不符')
    receipt = read(ledger)
    rows = receipt['reports']
    require(receipt['run']==FLOW.name and len(rows)==len({row['file'] for row in rows})==3 and
            sum(row['bytes'] for row in rows)==receipt['total_bytes']<=4*1024*1024, '诊断数量或总长度异常')
    identifiers = library_ids()
    items = []
    for row in reversed(rows):
        require(re.fullmatch(r'coreduetd\.cpu_resource-\d{4}-\d\d-\d\d-\d{6}\.ips',row['file']), '诊断名称异常')
        items.append(resource_report(REPORTS/row['file'],row,identifiers,recording_start))
    totals = dict(target_samples=sum(item['target_samples'] for item in items),
                  on_behalf_of=dict(sum((Counter(item['on_behalf_of']) for item in items),Counter())),
                  branch_samples={key:sum(item['branch_samples'][key] for item in items) for key in FRAMES})
    return dict(directory=str(REPORTS.relative_to(ROOT)), receipts_sha256=RECEIPT_SHA, total_bytes=receipt['total_bytes'],
                system_build='21H461', checked_libraries=sorted(identifiers), before_ui47=True,
                functions={k:dict(image=image,method=method) for k,(image,method) in FRAMES.items()}, reports=items, totals=totals)


def period(entries):
    # Collector.mm 逐进程计时，录制只保留各行的跨度，区间边界用快照完成时刻估计。
    completed_us = [t for t,item in entries]
    span = sum(item['span_us'] for t,item in entries)
    work = math.fsum(item['pct']*item['span_us']/100 for t,item in entries)
    require(len({item['pid'] for t,item in entries})==1 and all(0<b-a<1500000 for a,b in pairwise(completed_us)),
            '同一进程的排行记录不连续')
    differences = [abs(current-previous-row['span_us'])
                   for previous,(current,row) in zip(completed_us[:-1],entries[1:],strict=True)]
    return dict(snapshots=len(entries), estimated_start_us=completed_us[0]-entries[0][1]['span_us'], end_us=completed_us[-1],
                span_us=span, cpu_seconds=round(work/1e6,6), weighted_pct=round(100*work/span,4),
                peak_pct=round(max(item['pct'] for t,item in entries),4),
                max_timing_difference_us=max(differences))


def recording():
    path, = FLOW.glob('*.elishperf')
    require(digest(path)==RECORD_SHA, 'ui47 录制摘要不符')
    pid = int(small(FLOW/'pid.txt').read_text())
    samples, info = LOAD['recording'](FLOW,pid)
    session = next(lines(path))['session']
    start = session['started_us']
    ranks = {}
    ranked = 0
    for sample in samples:
        if 'cpu_ranking' not in sample:
            continue
        ranked += 1
        entry = sample['cpu_ranking']
        # gfx-scene47 (9ce7734) 的 processSnapshot 在枚举返回后读取 EPUptime()，命中缓存时沿用该值。
        completed_us, rows = entry['t_us'],entry['rows']
        require(start<=completed_us<=sample['t_us']<=completed_us+2000000 and entry['available'] and
                len(rows)==len({r['pid'] for r in rows})==3 and
                all(math.isfinite(r['pct']) and r['pct']>=0 and 0<r['span_us']<=3000000 for r in rows) and
                rows==sorted(rows,key=lambda r:(-r['pct'],r['pid'])) and ranks.setdefault(completed_us,rows)==rows, '排行快照异常')
    require(len(ranks)==127 and ranked==508 and all(b-a>=900000 for a,b in pairwise(ranks)), '快照数量或时序变化')
    require(digest(FLOW/'requests.jsonl')==LEDGER_SHA, 'ui47 请求摘要不符')
    check, = [r for r in lines(FLOW/'requests.jsonl') if r['seq']==64]
    require(check['argv']==['monitor-check'] and check['status']=='OK' and check['file']=='064.txt' and
            digest(FLOW/'064.txt')==check['sha256'], '排行自检回执变化')
    status, payload = small(FLOW/'064.txt').read_text().splitlines()
    ranking = json.loads(payload)['hud']['ranking']
    require(status=='exit=0' and ranks[ranking['t_us']]==ranking['rows'], '自检与录制排行不符')
    processes = {name:[(t-start,row) for t,rows in ranks.items() for row in rows if row['name']==name]
                 for name in ('coreduetd','dasd')}
    target = processes['coreduetd']
    high = [(t,row) for t,row in target if row['pct']>=90]
    require(len(high)==68 and len(target)==71 and high==target[:68] and [t for t,row in target]==[t-start for t in list(ranks)[:71]],
            '高占用区间或后续可见性变化')
    burst = [(t,r) for t,r in processes['dasd'] if r['pct']>=75]
    require(len(burst)==12, '调度进程高占用区间变化')
    game = [s for s in samples if s.get('bundle')==SESSION['GAME']]
    require(game and game[-1]['seq']-game[0]['seq']+1==len(game), '游戏前台时段不连续')
    windows = UI['serial_metrics'](FLOW)['windows']
    gestures = {}
    for prefix in ('process','wide'):
        group = [w for w in windows if w['name'].startswith(prefix)]
        require(len(group)==6, '手势窗口数变化')
        gestures[prefix] = dict(count=len(group), start_us=group[0]['start_us']-start,end_us=group[-1]['end_us']-start)
    require(gestures['process']['end_us']<high[-1][0]<target[-1][0]<game[0]['t_us']-start<burst[-1][0]<
            game[-1]['t_us']-start<gestures['wide']['start_us'], '游戏、手势和进程排行时序不符')
    return dict(directory=str(FLOW.relative_to(ROOT)), sha256=RECORD_SHA, proof=info['proof'],
                started_utc=session['started_utc'], screen_report_sha256=info['report_sha256'],
                ledger_sha256=LEDGER_SHA, metrics_sha256=digest(FLOW/'metrics.json'), check_064_sha256=check['sha256'],
                check_offset_us=ranking['t_us']-start, ranked_samples=ranked, unique_snapshots=len(ranks),
                sampled_game_overlap_dasd_us=burst[-1][0]-(game[0]['t_us']-start),
                coreduetd_visible=period(target), coreduetd_ge90=period(high),
                coreduetd_rank1_ge90=sum(ranks[t+start][0]==row for t,row in high),
                coreduetd_tail=[dict(end_us=t,pct=round(r['pct'],3)) for t,r in target[-3:]],
                missing_from_top_three=len(ranks)-len(target), dasd_ge75=period(burst),
                game_first_us=game[0]['t_us']-start, game_last_us=game[-1]['t_us']-start, gestures=gestures)


def services(folder):
    listing = set()
    checked = {}
    for row in lines(folder.parent/'requests.jsonl'):
        if row['argv']!=['ps']:
            continue
        name = f"{row['seq']:03d}.txt"
        require(row['status']=='OK' and row['file']==name and digest(folder.parent/name)==row['sha256'],
                '历史进程清单回执不符')
        checked[name] = row['sha256']
        listing.update((folder.parent/name).read_text().splitlines())
    server, = {int(s.split()[0]) for s in listing if s.endswith(' /usr/libexec/coreduetd')}
    scheduler, = {int(s.split()[0]) for s in listing if s.endswith(' /usr/libexec/dasd')}
    return server, scheduler, checked


def archive_inputs(folder):
    archive = folder/'weather.logarchive'
    raw = folder/'diagnostics'
    boot = plistlib.loads(small(archive/'Info.plist').read_bytes())['EndTimeRef']['UUID']
    traces = sorted(raw.glob('*/*.tracev3'))
    clocks = list((raw/'timesync').glob('*.timesync'))
    require(len(traces)==6 and len(clocks)==1, '归档缺少事件或时钟文件')
    hashes = {'weather.logarchive/Info.plist':digest(archive/'Info.plist'),
              '../requests.jsonl':digest(folder.parent/'requests.jsonl')}
    for path in traces+clocks:
        value = sha(path)
        require(value==sha(archive/path.relative_to(raw)), '统一日志归档与原始文件不符')
        hashes[str(path.relative_to(folder))] = value
    clock = execute(['/usr/bin/log','raw-dump','--no-pager','--timesync',raw/'timesync']).stdout.decode()
    require(set(re.findall(r'timebase:\s+(\d+) / (\d+)',clock))=={('625','12')} and boot.lower() in clock.lower(),
            '归档时钟来源不符')
    return boot, traces, hashes


def budget_events(archive, boot, scheduler, arguments):
    logs = execute(['/usr/bin/log','show','--no-pager','--archive',archive,'--style','ndjson','--info','--debug',
                    '--predicate',f'processID == {scheduler} AND category == "budgetModulationWidgets"'])
    events = []
    for line in logs.stdout.splitlines():
        if not line.startswith(b'{'):
            continue
        row = json.loads(line)
        if row.get('bootUUID')!=boot or row.get('category')!='budgetModulationWidgets' or row['traceID']>>32!=1096738:
            continue
        require(row['processID']==scheduler and row['subsystem']=='com.apple.duetactivityscheduler', '预算事件来源异常')
        t = row['machTimestamp']
        fields = arguments[t,row['threadID'],row['traceID']>>32]
        require(len(fields)==5, '预算事件字段数量变化')
        # 只比较可见日期区间。隐藏字段无法用于识别小组件或判断请求等价。
        begin, end = (datetime.strptime(field,'%a %b %d %H:%M:%S %Y') for field in fields[1:3])
        events.append((t,begin,end))
    events.sort()
    periods = [(begin,end) for t,begin,end in events]
    width = len(set(periods))
    require(width==34 and len(periods)==204 and periods==periods[:width]*6 and
            all((end-begin).total_seconds()==7200 for begin,end in periods) and
            all(a[0]==b[1] for a,b in pairwise(periods[:width])), '预算日期窗口顺序或周期不符')
    return [t for t,begin,end in events], dict(events=len(events), distinct_windows=width, rounds=len(periods)//width,
                                              window_hours=2, step_hours=-2, hours_per_round=width*2)


def widget_queries(events):
    pending, calls, formats = {}, [], set()
    for event in sorted(events,key=lambda e:e['ticks']):
        args = event['public']
        if not args or args[0]!='dasd':
            continue
        t, thread = event['ticks'],event['thread']
        if event['pc']==316507200:
            require(thread not in pending, '同一线程的查询重叠')
            if len(args)==3 and args[1]=='_DKPredictionQuery' and 'name=/dasd/widgetView,' in args[2]:
                formats.add((event['fmt'],b'Starting executeQuery'))
                pending[thread] = t
        elif event['pc']==316507696 and thread in pending:
            formats.add((event['fmt'],b'Completed executeQuery'))
            require(args[1]=='1' and t>pending[thread], '查询失败或时间异常')
            calls.append((pending.pop(thread),t))
    require(not pending and len(calls)==204 and all(a[1]<=b[0] for a,b in pairwise(calls)), '查询配对或串行次序不符')
    for offset,marker in formats:
        text = execute([IPSW,'--no-color','dyld','dump',DSC,hex(0x180000000+offset),'-s','96','-b']).stdout
        require(marker in text.partition(b'\0')[0], '系统查询事件格式不符')
    return calls


def history(folder):
    boot, traces, hashes = archive_inputs(folder)
    server, scheduler, checked = services(folder)
    output = execute([TRACE,boot.replace('-',''),f'{scheduler},{server}',*traces])
    records = list(map(json.loads,output.stdout.splitlines()))
    arguments = {(r['ticks'],r['thread'],r['fmt']):r['public'] for r in records if r['pid']==scheduler}
    stamps, budget = budget_events(folder/'weather.logarchive',boot,scheduler,arguments)
    calls = widget_queries(r for r in records if r['pid']==server)
    # 两侧都以连续时钟计时。只允许在本次查询结束和下一次开始之间匹配一条预算事件。
    require(all(end<=stamp for (begin,end),stamp in zip(calls,stamps,strict=True)) and
            all(stamp<begin for stamp,(begin,end) in zip(stamps[:-1],calls[1:],strict=True)), '预算与查询时间次序异常')
    ticks_per_ms = 19200
    delays = [(stamp-end)/ticks_per_ms for stamp,(begin,end) in zip(stamps,calls,strict=True)]
    elapsed = [end-begin for begin,end in calls]
    summary = dict(directory=str(folder.relative_to(ROOT)), inputs_sha256=hashes, process_receipts_sha256=checked,
                   ticks_per_ms=ticks_per_ms, successful_queries=len(calls), overlapping_queries=0,
                   elapsed_s=round(sum(elapsed)/ticks_per_ms/1000,6), median_ms=round(statistics.median(elapsed)/ticks_per_ms,3),
                   budget=budget, matched_before_next=len(calls)-1, within_50_ms=sum(delay<=50 for delay in delays),
                   median_delay_ms=round(statistics.median(delays),3), maximum_delay_ms=round(max(delays),3))
    return boot, summary


def verify():
    locale.setlocale(locale.LC_TIME,'C')
    require(all(sha(path)==expected for path,expected in TOOLS.items()) and DSC.is_file() and
            Path(str(DSC)+'.a2s').is_file(), '现有离线工具或符号缓存缺失或变化')
    flow = recording()
    diagnostics = reports(datetime.fromisoformat(flow['started_utc']))
    first, owner = history(HIL/'owner-1412/current')
    second, sound = history(HIL/'sound-1412/live')
    require(first!=second, '历史归档来自同一次启动')
    return dict(tools_sha256={str(path.relative_to(ROOT)):value for path,value in TOOLS.items()},
                ui47=flow, diagnostics=diagnostics, separate_history_boots=True, history=[owner,sound])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    try:
        result = verify()
    except (OSError, subprocess.SubprocessError, KeyError, IndexError, ValueError, TypeError) as error:
        # 归档异常可能包含标识或查询原文，仅显示核验位置。
        trace = error.__traceback__
        while trace.tb_next and trace.tb_next.tb_frame.f_code.co_filename==__file__:
            trace = trace.tb_next
        sys.exit(f'核验失败，{trace.tb_frame.f_code.co_name} 第 {trace.tb_lineno} 行，{type(error).__name__}')
    data = SESSION['encoded'](result)
    if args.write:
        require(not RESULT.is_symlink(), '结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes()==data, '脱敏复算结果与存档不一致')
    print(RESULT.name,digest(RESULT))

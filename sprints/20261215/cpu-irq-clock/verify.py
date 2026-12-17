import argparse
from collections import Counter
from datetime import datetime
import hashlib
from itertools import pairwise
import json
import operator
from pathlib import Path
import plistlib
import re
import runpy
import subprocess


HERE = Path(__file__).resolve().parent
UI = runpy.run_path(str(HERE.parent / 'elish-performance-ui/verify.py'))
ROOT, ANALYZER, require = UI['ROOT'], UI['ANALYZER'], UI['require']
HIL = ROOT / '.local/gfx-hil'
WORK = ROOT / '.local/gfx-work'
ARCHIVE = ROOT / 'sprints/20261214/elish-performance'
RESULT = HERE / 'results.json'
SERVICES = ('launchd', 'logd', 'runningboardd', 'SpringBoard', 'backboardd', 'adrenoprobed',
            'mediaserverd', 'thermalmonitord', 'powerd', 'configd', 'notifyd', 'wifid', 'BlueTool', 'bluetoothd')
RUNS = ('ui38-scene', 'ui39-devices', 'ui40-final', 'ui41-flow', 'ui42-flow', 'ui43-flow',
        'ui44-library', 'ui45-flow', 'ui45-library', 'ui46-library', 'ui47-flow', 'ui48-flow', 'ui48-late-flow')


def digest(path):
    require(path.is_relative_to(ROOT) and path.resolve() == path and path.is_file(), '证据路径异常')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def core_window(samples, start):
    cores = []
    for index in range(8):
        rows = [c for s in samples[1:] for c in s.get('cores', []) if c['id'] == index]
        mhz = [c['mhz'] for c in rows if c.get('mhz', 0) > 0]
        busy = [c['pct'] for c in rows if 'pct' in c]
        require(all(0 <= value <= 100 for value in busy), '核心占用越界')
        active = sum(c.get('pct', 0) > 0 and c.get('cycles', 0) > 0 for c in rows)
        cores.append(dict(id=index, load_samples=len(busy), busy_with_cycles=active,
                          idle_to_busy=sum(a == 0 and b > 0 for a, b in pairwise(busy)) if len(busy)==len(samples)-1 else None,
                          mhz_samples=len(mhz), mhz_range=[min(mhz), max(mhz)] if mhz else None))
    return dict(start_seq=samples[0]['seq'], end_seq=samples[-1]['seq'], intervals=len(samples)-1,
                start_offset_us=samples[0]['t_us']-start, end_offset_us=samples[-1]['t_us']-start,
                duration_us=samples[-1]['t_us']-samples[0]['t_us'],
                clock_reversals=sum(b['t_us']<a['t_us'] for a,b in pairwise(samples)),
                max_interval_us=max(s['span_us'] for s in samples[1:]),
                active_cores=sum(row['busy_with_cycles'] > 0 for row in cores), cores=cores)


def recording(path):
    sha = digest(path)
    proof = ANALYZER['verify'](path)
    touch = ANALYZER['TouchStats']()
    touch.counters = (*touch.counters, 'irq')
    segments = []
    previous = None
    reversals = equal = 0
    fields = set()
    last_stamp = None
    with path.open('rb') as stream:
        session = json.loads(next(stream))['session']
        start = session['started_us']
        for row in map(json.loads, stream):
            if row['record'] == 'break':
                previous = None
            elif row['record'] == 'sample':
                sample = row['sample']
                fields.update(sample)
                for part in ('threads','cores'):
                    for entry in sample.get(part, []):
                        fields.update(entry)
                now = sample['t_us']
                if last_stamp is not None:
                    reversals += now < last_stamp
                    equal += now == last_stamp
                last_stamp = now
                if previous is None or ANALYZER['timing_gap'](previous, sample):
                    segments.append([])
                    previous = None
                touch.add(previous, sample, {}, start, start+proof['duration_us']+1)
                cores = sample.get('cores', [])
                require(len(cores)==len({c['id'] for c in cores}) and all(0<=c['id']<8 for c in cores), '核心编号异常')
                segments[-1].append(dict(t_us=now, seq=sample['seq'], span_us=sample.get('span_us'), cores=cores))
                previous = sample
            elif row['record'] == 'footer':
                elapsed = datetime.fromisoformat(row['ended_utc']) - datetime.fromisoformat(session['started_utc'])
    require(sum(map(len, segments)) == proof['samples'], '录制样本计数不符')
    require(not any(re.search(r'runnable|ready_us|irq_p99|scheduler_p99|lost_interrupt|wake_count|idle_exit', k)
                    for k in fields), '发现新的中断、唤醒或调度字段，请核对语义')
    longest = max(segments, key=lambda part: part[-1]['t_us']-part[0]['t_us'])
    duration = longest[-1]['t_us']-longest[0]['t_us']
    stop = next((i for i, s in enumerate(longest) if s['t_us']-longest[0]['t_us'] >= 300_000_000), None)
    stats = touch.report()
    return dict(sha256=sha, proof=proof, segments=len(segments), longest_us=duration,
                segment_sequences=[[part[0]['seq'], part[-1]['seq']] for part in segments],
                window=core_window(longest[:stop+1],start) if stop is not None else None,
                sample_reversals=reversals, equal_timestamps=equal,
                utc_minus_uptime_us=round(elapsed.total_seconds()*1e6)-proof['duration_us'],
                touch_samples=stats['samples'], irq_to_hid_us=stats['irq_to_hid_us'],
                touch_irq_gaps=stats['deltas'].get('irq_gaps'), touch_irq_delta=stats['deltas'].get('irq'))


def compare_services(snapshots):
    missing = [sorted(set(SERVICES)-set(snapshot)) for snapshot in snapshots]
    changed = [name for name in SERVICES if len({s[name] for s in snapshots if name in s}) > 1]
    return dict(missing=missing, changed=changed)


def bluetooth_history(text):
    pattern = r'^\[c3-bt\] services t=(\d+)s BlueTool pid=(\d+) bluetoothd pid=(\d+) '
    rows = [tuple(map(int, match)) for match in re.findall(pattern, text, re.M)]
    require(rows and all(a[0]<b[0] for a,b in pairwise(rows)), '蓝牙时间线不连续')
    history = dict(samples=len(rows), last_s=rows[-1][0])
    for index, name in enumerate(('BlueTool','bluetoothd'),1):
        first = next(row[0] for row in rows if row[index])
        absent = [row[0] for row in rows if row[0]>first and not row[index]]
        returned = [b[0] for a,b in pairwise(rows) if a[0]>=first and not a[index] and b[index]]
        history[name] = dict(first_s=first, absent_s=absent, present_again_s=returned,
                             distinct_processes=len({row[index] for row in rows if row[index]}))
    return history


def serial(folder):
    boot, console = folder/'boot.log', folder/'console.log'
    receipt = boot.read_text().splitlines()
    require(receipt[0].endswith('product: elish') and receipt[0][9:]==receipt[-3][9:] and
            all('18d1:d00d' in line for line in (receipt[1],receipt[-2])) and
            "Sending 'boot.img'" in receipt[3] and 'OKAY' in receipt[3] and
            re.fullmatch(r'Booting\s+OKAY .*', receipt[4]) and ' returned ' in receipt[-1], '启动回执异常')
    text = console.read_text(errors='replace')
    require(not re.search(r'runnable_us|scheduler_p99|irq_p99|lost_interrupt|wake_count|idle_exit',text),
            '串口出现新的调度记录')
    snapshots, counts, ranges = [], [], []
    for second in (60, 150):
        prefix = f'[c3-procs] t={second} '
        group = [(i, line[len(prefix):]) for i, line in enumerate(text.splitlines(), 1) if line.startswith(prefix)]
        require(group and group[-1][1].startswith('total='), '进程清单结束行缺失')
        entries = []
        for number, (_, block) in enumerate(group[:-1], 1):
            label, values = block.split(' ', 1)
            require(label==f'#{number}', '进程清单分块异常')
            entries.extend(item.split(':', 1) for item in values.split(','))
        total = int(group[-1][1].split('=')[1])
        require(total==len(entries)==len({int(pid) for pid, name in entries}), '进程数异常')
        selected = {name:pid for pid,name in entries if name in SERVICES}
        require(len(selected)==sum(name in SERVICES for pid,name in entries), '服务名称重复')
        snapshots.append(selected)
        counts.append(total)
        ranges.append([group[0][0], group[-1][0]])
    timer, = set(re.findall(r'^\[touch-clk\] timer cntfrq=(\d+)', text, re.M))
    probe, = set(re.findall(r'^\[c3-boot\] probe=(\d+)ms', text, re.M))
    touch = re.findall(r'^\[touch-latency\] irq=(\d+) gaps=(\d+) read_err=(\d+) fallback=\d+ n=(\d+) max_us=(\d+)', text, re.M)
    domains = re.findall(r'^\[elish-cpufreq\].*? d0=\d+/(\d+)MHz.*? d1=\d+/(\d+)MHz.*? d2=\d+/(\d+)MHz',text,re.M)
    ranges_mhz = []
    for column in zip(*domains):
        values = list(map(int,column))
        ranges_mhz.append([min(values),max(values)])
    return dict(boot_sha256=digest(boot), console_sha256=digest(console), counter_hz=int(timer), probe_ms=int(probe),
                bluetooth=bluetooth_history(text), frequency_rows=len(domains),
                second_mhz_ranges=ranges_mhz,
                lines=ranges, totals=counts, **compare_services(snapshots),
                last_touch=dict(zip(('irq','gaps','read_errors','samples','max_us'), map(int, touch[-1]))) if touch else None)


def launchd_history(folder):
    predicate = ('processID == 1 AND (eventMessage CONTAINS "adrenoprobed" OR '
                 'subsystem CONTAINS "adrenoprobed" OR category CONTAINS "adrenoprobed")')
    seen, boots, archives = set(), set(), {}
    counts = Counter()
    for subdir in ('.', 'current', 'draw', 'restart'):
        archive = folder/subdir/'weather.logarchive'
        info = archive/'Info.plist'
        boot = plistlib.loads(info.read_bytes())['EndTimeRef']['UUID']
        boots.add(boot)
        files = [info, *sorted(archive.glob('*/*.tracev3')), *sorted(archive.glob('timesync/*.timesync'))]
        require(len(files)>2, '历史归档不完整')
        archives[str(archive.relative_to(folder))] = {str(f.relative_to(archive)):digest(f) for f in files}
        log = subprocess.run(['/usr/bin/log','show','--no-pager','--archive',archive,'--style','ndjson',
                              '--info','--debug','--predicate',predicate], capture_output=True, check=True, timeout=60)
        for line in log.stdout.splitlines():
            if not line.startswith(b'{'):
                continue
            event = json.loads(line)
            if not event.get('eventMessage'):
                continue
            require(event['processID']==1 and event['bootUUID']==boot, 'launchd 记录来源异常')
            message = event['eventMessage']
            key = (event['machTimestamp'],event['threadID'],event['traceID'],event['subsystem'],message)
            if key in seen:
                continue
            seen.add(key)
            if 'adrenoprobed' in event['subsystem'] or 'adrenoprobed' in event['category']:
                counts['target'] += 1
                counts['running'] += 'job state = running' in message
                counts['exit_candidates'] += bool(re.search(r'\b(exit(ed)?|crashed|killed|signaled|died)\b', message, re.I))
            elif 'sent by adrenoprobed' in message:
                counts['sender_only'] += 1
            else:
                counts['other_mentions'] += 1
    require(len(boots)==1, '归档跨越多次启动')
    return dict(archives=archives, distinct_events=len(seen), **counts)


def owner_services(folder):
    snapshots, receipts = [], {}
    for row in UI['lines'](folder/'requests.jsonl'):
        if row.get('argv') != ['ps']:
            continue
        name = f"{row['seq']:03d}.txt"
        path = folder/name
        require(row['file']==name and row['status']=='OK' and digest(path)==row['sha256'], '进程回执异常')
        receipts[name] = row['sha256']
        entries = [line.split(' ',1) for line in path.read_text().splitlines() if re.match(r'^\d+ /',line)]
        snapshots.append({Path(exe).name:pid for pid,exe in entries if Path(exe).name in SERVICES})
    require(len(snapshots)==8, '进程清单数量变化')
    logs = {}
    for name in ('service-logs.jsonl', 'current/service-logs.jsonl'):
        path = folder/name
        counts = Counter()
        with path.open('rb') as stream:
            for event in map(json.loads, stream):
                counts['rows'] += 1
                message = event.get('eventMessage', '')
                counts['mentions'] += 'adrenoprobed' in message
        logs[name] = dict(sha256=digest(path), **counts)
    return dict(boot_sha256=digest(folder/'boot.log'), requests_sha256=digest(folder/'requests.jsonl'),
                ps=receipts, **compare_services(snapshots), logs=logs, launchd=launchd_history(folder))


def historical():
    logs = {}
    for path in sorted(WORK.glob('perf[0-9]*.hil.log')):
        text = path.read_text(errors='replace')
        require(not re.search(r'runnable_us|scheduler_p99|irq_p99|lost_interrupt|wake_count|idle_exit',text),
                '历史 HIL 日志出现新的调度记录')
        logs[path.name] = dict(sha256=digest(path), boot=bool(re.search(r'Booting\s+OKAY', text)),
                               returned=bool(re.search(r'\breturned \d+\.\d+', text)),
                               process_totals=len(re.findall(r'\[c3-procs\] t=\d+ total=', text)))
    summaries, sources = {}, {}
    for name in ('evidence.json', 'login-300s.json', 'composition.json'):
        path = ARCHIVE/name
        sources[name] = digest(path)
        rows = UI['read'](path)
        if name=='login-300s.json':
            rows = {'perf44-duration-confirm-engine':rows}
        for run, info in sorted(rows.items()):
            record = info['recording']
            item = dict(samples=record['samples'], duration_us=record['duration_us'], proof_sha256=record['sha256'],
                        original_available=any((HIL/run).glob('*.elishperf')))
            if 'window' in info:
                window = info['window']
                duration = window['end_us']-window['start_us']
                require(duration==round(window['duration_ms']*1000) and duration<=record['duration_us'], '历史测量时长不符')
                item.update(window_us=duration, cpu_samples=info['game_cpu_samples'], login_samples=info['login_samples'])
                log_name = run+'.hil.log'
                if log_name in logs:
                    text = (WORK/log_name).read_text()
                    markers = re.findall(r'^(\d\d:\d\d:\d\d) (\d+) usb .* OK window-(start|end) login$',text,re.M)
                    require([row[1:] for row in markers]==[('015','start'),('016','end')], '历史窗口回执不匹配')
                    begin, end = [datetime.strptime(row[0], '%H:%M:%S') for row in markers]
                    item['host_elapsed_s'] = (end-begin).total_seconds()
                    require(abs(item['host_elapsed_s']-duration/1e6)<1, '主机与历史窗口时长不符')
            summaries[run] = item
    return dict(hil=logs, sources=sources, summaries=summaries)


def verify():
    node, = [n for n in UI['read'](ROOT/'NEXT_DAG_PLAN.json')['nodes'] if n['id']=='CPU-IRQ-CLOCK']
    runs = {name:serial(HIL/name) for name in RUNS}
    records = {}
    for name in (*RUNS, 'owner-1412'):
        paths = sorted((HIL/name).glob('*.elishperf'), key=recording_start)
        require(len(paths)==(2 if name=='owner-1412' else 1), '录制数量变化')
        records[name] = [recording(path) for path in paths]
    require(len({r['sha256'] for rows in records.values() for r in rows})==15, '重复录制')
    for field in ('boot_sha256','console_sha256','probe_ms'):
        require(len({r[field] for r in runs.values()})==len(runs), '启动证据重复')
    primary = records['owner-1412'][0]
    window = primary['window']
    require(window is not None, '首份录制缺少规定时长的窗口')
    owner = owner_services(HIL/'owner-1412')
    changes = [name for name, run in {**runs, 'owner-1412':owner}.items() if 'adrenoprobed' in run['changed']]
    candidates = owner['launchd']['exit_candidates']
    require(not changes and not candidates, '发现图形服务变化，需逐次核对 launchd 退出与重启回执')
    missing = {name for run in runs.values() for snapshot in run['missing'] for name in snapshot}
    stable = []
    for name, run in runs.items():
        for service in ('BlueTool','bluetoothd'):
            if run['bluetooth'][service]['absent_s']:
                missing.add(service)
        if not any(run['missing']) and not run['changed'] and all(
            not run['bluetooth'][key]['absent_s'] and run['bluetooth'][key]['distinct_processes']==1
            for key in ('BlueTool','bluetoothd')
        ):
            stable.append(name)
    values = dict(window_seconds=window['duration_us']/1e6, active_cores=window['active_cores'],
                  clock_reversals=window['clock_reversals'], service_boots=len(runs), service_restarts=len(changes),
                  missing_services=len(missing), scheduler_p99_us=None, irq_p99_us=None, lost_interrupts=None)
    require(values.keys()==node['metric_rules'].keys(), '节点指标变化')
    checks = {}
    for key, rule in node['metric_rules'].items():
        value = values[key]
        compare = {'>=':operator.ge, '<=':operator.le, '==':operator.eq}[rule['op']]
        checks[key] = dict(**rule, observed=value, passes=None if value is None else compare(value,rule['value']))
    coverage = dict(within_600_seconds=values['window_seconds']<=600, per_core_wake=None,
                    required_service_list_confirmed=None, independent_clock=None)
    passed = all(c['passes'] for c in checks.values()) and all(coverage.values())
    return dict(node=node['id'], done_means=node['done_means'], verdict='PASS' if passed else 'BLOCK', checks=checks,
                primary='owner-1412/1', coverage=coverage, service_scope=SERVICES, snapshot_seconds=[60,150],
                stable_scope_boots=stable, missing_in_scope=sorted(missing),
                ui_boots=runs, recordings=records, owner=owner, perf=historical())


def recording_start(path):
    with path.open('rb') as stream:
        return json.loads(next(stream))['session']['started_utc']


if __name__=='__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--write', action='store_true')
    args = cli.parse_args()
    result = verify()
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if args.write:
        require(not RESULT.is_symlink(), '统计路径异常')
        RESULT.write_bytes(data)
    require(RESULT.read_bytes()==data, '统计结果与复算不符')
    print('复算一致', digest(RESULT), result['node'], result['verdict'])

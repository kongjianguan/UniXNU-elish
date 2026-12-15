import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
LOAD = runpy.run_path(str(HERE / 'verify-load.py'))
PROCESS, UI = LOAD['PROCESS'], LOAD['UI']
LOCAL, BUNDLE, ANALYZER = LOAD['LOCAL'], LOAD['BUNDLE'], LOAD['ANALYZER']
read, lines, small, digest, require = (UI[key] for key in ('read', 'lines', 'small', 'digest', 'require'))
FRAME = runpy.run_path(str(UI['ROOT'] / 'drivers/AdrenoMetal/bridge/frame-window.py'))
RUN = LOCAL / 'gfx-hil/ui41-flow'
OLD = PROCESS['RUN']
RESULT = HERE / 'flow-results.json'
IMAGE_SHA = '215edff4f525599bf0797a6a53257698fc95f90f55f27f3e29d85d0f57b9d993'
LEDGER_SHA = '9323ed038e12dd4e48fd5ba45643298b9d5110f3868076bba96ef94219a3aa9e'
NAMES = [prefix + direction + str(i) for prefix in ('process', 'wide') for i in range(3)
         for direction in ('up', 'down')]


def pid_nodes(nodes):
    return [node for node in nodes if node['value'].startswith('PID ')]


def pid_of(node):
    return int(re.match(r'PID (\d+)，', node['value'])[1])


def ax_counts(folder, seq, pid):
    tree = read(folder / f'{seq:03d}.json')
    nodes = tree['nodes']
    require(tree['pid'] == pid and tree['bundle'] == BUNDLE and len(nodes) == tree['count'], '前台进程不符')
    count, = [int(n['label'].split()[0]) for n in nodes if n['visible'] and re.fullmatch(r'\d+ 个进程', n['label'])]
    items = pid_nodes(nodes)
    visible = [n for n in items if n['visible']]
    hidden = [n for n in items if not n['visible']]
    indexed = [n for n in items if re.fullmatch(r'\d+:\d+', n['identifier'])]
    require(all(n['type'] == 'Button' for n in items) and len(indexed) == count, '表格行号与标题计数不符')

    def subset(group):
        counts = Counter(map(pid_of, group))
        return dict(rows=len(group), unique_pids=len(counts), excess_rows=len(group) - len(counts),
                    duplicate_pids=sum(n > 1 for n in counts.values()), unique=len(group) == len(counts))

    hidden_frames = {(pid_of(n), tuple(n['frame'])) for n in hidden}
    common = set(map(pid_of, visible)) & set(map(pid_of, hidden))
    same = [n for n in visible if (pid_of(n), tuple(n['frame'])) in hidden_frames]
    return dict(request=seq, title_count=count, all=subset(items), visible=subset(visible), hidden=subset(hidden),
                indexed=subset(indexed), visible_indexed=sum(n['visible'] for n in indexed),
                pids_in_both=len(common), same_pid_and_frame_pairs=len(same),
                target_rows=sum(pid_of(n) == pid for n in items), target_visible=sum(pid_of(n) == pid for n in visible))


def bands(folder, seq):
    with Image.open(small(folder / f'{seq:03d}.png')) as image:
        dark = np.asarray(image.convert('L'))[120:1270, 24:776].max(axis=1) < 25
    edges = np.flatnonzero(np.diff(np.r_[False, dark, False])) + 120
    return [[int(a), int(b)] for a, b in edges.reshape(-1, 2) if b-a >= 10]


def verify_controls(rows, pid):
    require(len(rows) == 125 and all(row['transport'] == 'tcp' for row in rows[44:]), '恢复协议或数量异常')
    log = small(LOCAL / 'gfx-work/ui41-flow.gate.log').read_text()
    require("capture failed ValueError('too many values to unpack (expected 1, got 2)')" in log and
            'item, = [node for node in filtered' in log and 'fastboot returned' in log, '自动化中断或恢复记录缺失')
    marks = read(RUN / 'scene.json') | read(RUN / 'step.json')
    require(set(marks.values()) <= {r['file'] for r in rows}, '页面标记缺失')
    expected = {'library':7, 'duration':10, 'running':13, 'overview':16, 'processes':19, 'processup0':23,
                'processdown0':27, 'process-list':40, 'filtered':43, 'process-search':44, 'detail':46, 'details':47,
                'hud':58, 'hud-view':59, 'thermal':62, 'monitor-check':63, 'io':74, 'io-values':75, 'wide-overview':80,
                'wide-list':83, 'wide-library':104, 'replay':107, 'report':108, 'foreground':111, 'lower':113,
                'power':116, 'power-lower':118, 'power-tree':119, 'groups':121, 'group-buttons':122, 'expanded':124,
                'expanded-ax':125}
    require(all(marks[key] == rows[seq-1]['file'] for key, seq in expected.items()), '页面与回执对应异常')
    require({r['seq'] for r in rows if r['argv'][0] == 'screenshot'} ==
            {n for n in expected.values() if rows[n-1]['file'].endswith('.png')}, '截图编号不匹配')
    for seq, bundle in [(2,BUNDLE), (78,PROCESS['GAME']), (79,BUNDLE)]:
        require(rows[seq-1]['argv'] == ['open-app',bundle] and
                small(RUN / f'{seq:03d}.txt').read_text().strip() == 'opened via FBSSystemService(unlock): ' + bundle,
                '前台切换回执不符')
    buttons = {5:'录制记录', 8:'新建录制', 11:'手动停止', 52:'开启悬浮窗', 55:'悬浮窗设置', 60:'温度监测',
               64:'恢复默认', 67:'关闭悬浮窗', 70:'硬件监测', 72:'I/O', 109:'前台变化', 114:'电池统计'}
    for seq, label in buttons.items():
        button, = [n for n in nodes(seq) if n['type'] == 'Button' and n['label'] == label and n['enabled']]
        PROCESS['tapped'](rows[seq], button)
    require(not nodes(57) and any(n['label'] == '温度监测' for n in nodes(59)), '温度监测首次查询状态不符')
    presses = {}
    for row in rows:
        args = row['argv']
        if args[:2] == ['ax','press']:
            presses[row['seq']] = UI['ax_reply'](row, RUN / row['file'], pid, '')['label']
    require(presses == {48:'完成',81:'进程',102:'概览',103:'录制记录',105:'停止并回看'}, 'AX 按钮派发不完整')
    for seq, value in [(42,'ElishPerformance'), (50,'')]:
        result = read(RUN / f'{seq:03d}.json')
        require(rows[seq-1]['argv'] == ['ax','input',value,'--bundle',BUNDLE,'--type','SearchField','--editing','true']
                and result['action'] == 'input' and result['verified'] and result['dispatched'] and
                result['bundle'] == BUNDLE and result['pid'] == pid, '搜索框输入或清空未确认')
    field, = [n for n in nodes(40) if n['visible'] and n['type'] == 'SearchField']
    PROCESS['tapped'](rows[40], field)
    require(any(n['value'] == 'ElishPerformance' and n['type'] == 'SearchField' for n in nodes(44)), '筛选词未读回')
    hits = pid_nodes(nodes(44))
    require(len(hits) == 2 and all(pid_of(n) == pid for n in hits) and hits[0]['frame'] == hits[1]['frame'] and
            hits[0]['parent'] == hits[1]['parent'] and hits[0]['visible'] != hits[1]['visible'], '重复目标结构不符')
    visible, = [n for n in hits if n['visible'] and n['enabled']]
    PROCESS['tapped'](rows[44], visible)
    details = nodes(47)
    start, = [i for i, n in enumerate(details) if n['visible'] and n['label'] == '进程快照']
    fields = [n['label'] for n in details[start+1:] if n['type'] == 'StaticText' and n['label']]
    snapshot = {key: fields[fields.index(key)+1] for key in ('PID','应用标识','常驻内存','物理内存足迹','全部线程')}
    require(snapshot['PID'] == str(pid) and snapshot['应用标识'] == BUNDLE, '进程详情身份不符')
    status, text = small(RUN / '063.txt').read_text().splitlines()
    data = json.loads(text)
    hud = data['hud']
    require(status == 'exit=0' and data['ok'] and data['recording'] and data['health']['pid'] == pid and
            hud['active'] and hud['enabled'] and hud['options']['mode'] == 'thermal' and hud['stage'] == 'submitted'
            and not hud['hidden'] and not hud['error'], '悬浮窗温度监测未生效')
    for seq in (112,117,120):
        x, y, a, b, ms = rows[seq-1]['argv'][1:]
        require(small(RUN / f'{seq:03d}.txt').read_text().startswith(f'swipe ok ({x},{y})->({a},{b}) dur_ms={ms} '),
                '回看操作回执异常')
    return dict(page_requests=expected, activated_by_tap=buttons, dispatched=presses, detail=snapshot,
                thermal_mode=hud['options']['mode'], thermal_state=hud['stage'],
                identical_power_shots=rows[115]['sha256'] == rows[117]['sha256'],
                automation_completed=False, failure_after=44, failure='PID 匹配 2 个按钮，唯一匹配断言中止',
                resumed_edb2_range=[45,125], visible_target_tap=45, empty_find=57, retry_find=60,
                outside_recording_swipes=[112,117,120])


def nodes(seq):
    return read(RUN / f'{seq:03d}.json')['nodes']


def verify_recording(rows, pid):
    path, = RUN.glob('*.elishperf')
    before, after = [set(small(RUN / f'{n:03d}.txt').read_text().splitlines()) for n in (3,14)]
    require(after - before == {path.name} and not before - after and
            all(rows[i-1]['argv'] == ['ls',UI['HISTORY']] for i in (3,14)) and
            any(n['visible'] and n['enabled'] and n['label'] == '开始录制' for n in nodes(4)), '新建录制身份异常')
    samples, info = LOAD['recording'](RUN, pid)
    contents = list(lines(path))
    header, footer = contents[0]['session'], contents[-1]
    require(info['proof']['duration_us'] == 209341211 and info['proof']['samples'] == 838 and
            info['sha256'] == 'e97def9c1c6f85736d52818c02d5d49add995041c40bddf15040192b6d1145c0', '录制不匹配')
    info.update(started_utc=header['started_utc'], ended_utc=footer['ended_utc'], started_us=header['started_us'],
                ended_us=footer['ended_us'], first_seq=samples[0]['seq'], last_seq=samples[-1]['seq'])
    game = [s for s in samples if s.get('bundle') == PROCESS['GAME']]
    require(game and all(s['orientation'] == 3 and s['pid'] == game[0]['pid'] for s in game) and
            game[-1]['seq'] - game[0]['seq'] + 1 == len(game) and
            all(s.get('bundle') == BUNDLE and s['hz'] == 120 for s in samples if s.get('pid') == pid), '录制前台不符')
    info['game'] = dict(samples=len(game), first_us=game[0]['t_us'], last_us=game[-1]['t_us'], orientation=3)
    io = [n['label'] for n in nodes(75) if n['visible']]
    require(any(n['selected'] and n['label'] == 'I/O' for n in nodes(75)) and
            {'Wi-Fi 接收，—','Wi-Fi 发送，—','前台磁盘读取，0 B/s','前台磁盘写入，0 B/s'} <= set(io), 'I/O 页面读回不符')
    info['io'] = {key: PROCESS['distribution']([s[key] for s in samples if key in s])
                  for key in ('net_rx_bps','net_tx_bps','app_disk_read_bps','app_disk_write_bps')}
    info['io']['page_075'] = 'Wi-Fi 收发缺测，前台磁盘读写均为 0 B/s。'
    return path, samples, info


def verify_replay(rows, path, info):
    labels = [' '.join(n['label'].split()) for n in nodes(108) if n['visible']]
    summary, = [label for label in labels if 'SHA-256 校验通过' in label]
    stamps = [datetime.fromisoformat(info[key]).astimezone(timezone(timedelta(hours=8))).strftime('%Y年%m月%d日 %H:%M:%S')
              for key in ('started_utc','ended_utc')]
    primary = ANALYZER['analyze'](path, None, 0, None, None, source='primary')
    slow = sum(item['slow_frames'] for item in primary['frames'].values())
    require('录制回看' in labels and f'开始 {stamps[0]} 结束 {stamps[1]} 时长 03:29' in summary and
            primary['selected_samples'] == info['proof']['samples'] and
            f"选中 838 / 838 个样本 {primary['segments']} 个分段 录制丢失 0 按刷新率计慢帧 {slow}" in summary, '回看与录制不符')
    result = dict(samples=primary['selected_samples'], segments=primary['segments'], slow_frames=slow)
    for key, label in [('app','应用完成'), ('screen','屏幕呈现')]:
        stats = primary['frames'][key]
        require(f"{label} {stats['fps']:.3f} FPS {stats['intervals']} 个间隔 慢帧 {stats['slow_frames']} "
                f"错过刷新 {stats['missed_refreshes']} 恢复 {stats['recovery_intervals']}" in summary, '回看帧统计不符')
        result[key] = {k: stats[k] for k in ('fps','intervals','slow_frames','missed_refreshes','recovery_intervals')}
    require(any(info['started_utc'] in n['label'] for n in nodes(119)), '电池统计录制身份异常')
    for seq, state in [(122,'已收起'), (125,'已展开')]:
        group, = [n for n in nodes(seq) if n['visible'] and n['label'].endswith(PROCESS['GAME']) and n['type']=='Button']
        require(group['value'].startswith(state + '，1 段') and '有效 19.75 秒' in group['value'] and
                any(n['label'] == '时段功率覆盖 207.41 / 209.34 秒（99.1%）' for n in nodes(seq)), '电池分组或覆盖不符')
        if seq == 122:
            PROCESS['tapped'](rows[122], group)
    result.update(power_coverage_s=207.41, game_group_s=19.75, game_group_expanded=True)
    return result


def frame_summary(trace, gestures):
    draws, schedule, complete = [], [], []
    for item in gestures:
        frames = trace[(trace.t3 >= item['start_us']) & (trace.t3 <= item['end_us'])]
        require(len(frames) == item['metal_commit_to_complete_us']['count'], '合成命令数量不符')
        draws.extend(frames.tid2.tolist())
        timed = frames[(frames.t2 >= frames.t1) & (frames.t2 <= frames.t3)]
        schedule.extend((timed.t2 - timed.t1).tolist())
        complete.extend((timed.t3 - timed.t2).tolist())
    dist = PROCESS['distribution']
    return dict(draws_per_command=dist(draws), draws_total=sum(draws), commit_to_schedule_us=dist(schedule),
                schedule_to_complete_us=dist(complete), first_wait_us=dist([g['first_wait_us'] for g in gestures]),
                early_peak_us=dist([max(g['first_wait_us'], *g['adjacent_us'][:4]) for g in gestures]),
                after_first_four=PROCESS['pacing']([dt for g in gestures for dt in g['adjacent_us'][4:]]),
                over_100ms=sum(dt > 100000 for g in gestures for dt in g['adjacent_us']))


def compare(baseline, current, old_trace, new_trace):
    result = {}
    for name, subset in [('portrait', slice(0, 6)), ('landscape', slice(6, 12)), ('all', slice(None))]:
        pair = {}
        for version, stats, trace in [('ui38', baseline, old_trace), ('ui41', current, new_trace)]:
            items = stats['gestures'][subset]
            require([g['name'] for g in items] == NAMES[subset], '基准手势不匹配')
            summary = stats[name]
            keys = ('gestures', 'updates', 'intervals', 'over_12500_us', 'over_12500_pct', 'interval_us',
                    'metal_commit_to_complete_us', 'inject_to_hid_us', 'inject_to_next_update_us')
            pair[version] = {k: summary[k] for k in keys} | frame_summary(trace, items)
        a, b = pair['ui38'], pair['ui41']
        pair['ui41_minus_ui38'] = dict(
            slow_percentage_points=round(100 * (b['over_12500_us']/b['intervals'] - a['over_12500_us']/a['intervals']), 3),
            p99_us=round(b['interval_us']['p99'] - a['interval_us']['p99'], 3),
            max_us=b['interval_us']['maximum'] - a['interval_us']['maximum'],
            over_100ms=b['over_100ms'] - a['over_100ms'],
            median_draws=b['draws_per_command']['median'] - a['draws_per_command']['median'],
            mean_draws=round(b['draws_per_command']['mean'] - a['draws_per_command']['mean'], 3))
        result[name] = pair
    return result


def verify_swipes(rows, samples, serial, trace, pid):
    counts, groups = UI['touch_data'](samples)
    windows = serial['windows']
    require([window['name'] for window in windows] == NAMES, '内核手势窗口缺失或乱序')
    inputs = [row for row in rows if 12 < row['seq'] < 105 and row['argv'][0] in ('swipe', 'tap')]
    drags = []
    for row, events in zip(inputs, groups, strict=True):
        seq = row['seq']
        if row['argv'][0] == 'tap':
            require(len(events) == 2, f'点击 HID 数量不符 {seq}')
            continue
        marker = windows[len(drags)]
        name = marker['name']
        portrait = name.startswith('process')
        require(rows[seq-2]['argv'] == ['window-start', name] and rows[seq]['argv'] == ['window-end', name] and
                row['transport'] == ('usb' if portrait else 'tcp'), '窗口边界或协议不符 ' + name)
        coords = [530, 1880, 530, 810] if portrait else [360, 880, 1160, 880]
        direction = 'up' if 'up' in name else 'down'
        if direction == 'down':
            coords = coords[2:] + coords[:2]
        drag = PROCESS['measure_drag'](RUN, pid, row, marker, events, samples, trace, portrait, direction, coords, 590, 71)
        item = drag[0]
        item['draws_per_command'] = frame_summary(trace, [item])['draws_per_command']
        drags.append(drag)
    require(len(drags) == 12 and counts['injected_reports'] == 12 * 73 + 2 * (len(inputs) - 12),
            '触点和手势数量不匹配')
    result = dict(hid=counts, taps=len(inputs)-12, gestures=[d[0] for d in drags], all=PROCESS['combine'](drags))
    for key, part in [('portrait', drags[:6]), ('landscape', drags[6:])]:
        result[key] = PROCESS['combine'](part)
        result[key]['directions'] = {d: PROCESS['combine']([entry for entry in part if entry[0]['direction'] == d])
                                     for d in ('up', 'down')}
    return result


def explain_gap(raw, frames, left, right):
    # 按时间交集定位合成完成间隔。两个完成事件在各自的时钟位置保留。
    ends = frames.t3.astype(np.int64)
    overlap = np.minimum(ends[1:], right) - np.maximum(ends[:-1], left)
    i = int(overlap.argmax())
    require(overlap[i] > 0, '缺少重叠的合成时间区间')
    pair = frames[i:i+2]
    gap = FRAME['longest_gap'](raw, pair, np.diff(pair.t3))
    previous, current = pair
    cmd, = raw[(raw.type == 1) & (raw.idx == current.a) & (raw.t0 == current.t0) & (raw.t1 == current.t1)]
    require(current.t1 <= current.t2 <= current.t3 and cmd.t3 == current.t3, '命令排期或完成时间异常')
    cpu = None
    if cmd.tid == cmd.tid2 and cmd.cpu0 and cmd.cpu1:
        cpu = (int(cmd.cpu1) - int(cmd.cpu0)) % 2**32
    probes = gap.get('thread_samples', [])
    return dict(start_us=int(previous.t3), end_us=int(current.t3), overlap_us=int(overlap[i]),
                gap_us=gap['interval_us'], previous_completion_to_create_us=gap['after_completion_us'],
                previous_commit_to_create_us=gap.get('commit_to_create_us'),
                previous_commit_to_create_cpu_us=gap.get('thread_cpu_us'),
                create_to_commit_us=int(current.t1-current.t0), create_to_commit_cpu_us=cpu,
                commit_to_schedule_us=int(current.t2-current.t1), schedule_to_complete_us=int(current.t3-current.t2),
                draws=int(current.tid2), wait_samples=len(probes),
                mach_message_samples=sum(any('mach_msg' in call for call in p['calls']) for p in probes),
                metal_waits=len(gap['metal_waits']) if 'metal_waits' in gap else None)


def cadence(raw, trace, gestures, samples, pid):
    first, last = gestures[0]['start_us'], gestures[-1]['end_us']
    series = trace[(trace.t0 >= first) & (trace.t0 <= last)]
    series = series[np.argsort(series.t0, kind='stable')]
    require(np.all(series.tid == (0 if gestures[0]['name'].startswith('process') else 3)) and
            all(s.get('pid') == pid for s in samples if first <= s['t_us'] <= last), '连续观测区间前台或方向变化')
    events = []
    for frame in series[series.t1 - series.t0 > 25000]:
        t = int(frame.t0)
        cmd, = raw[(raw.type == 1) & (raw.idx == frame.a) & (raw.t0 == t) & (raw.t1 == frame.t1)]
        require(cmd.tid == cmd.tid2 != 0 and cmd.cpu0 and cmd.cpu1, '缺少同线程 CPU 计时')
        gesture = next((g['name'] for g in gestures if g['start_us'] <= t <= g['end_us']), None)
        sample = next(s for s in samples if s['t_us'] >= t)
        events.append(dict(created_us=t, gesture=gesture, sample_seq=sample['seq'], draws=int(frame.tid2),
                           create_to_commit_us=int(frame.t1)-t, cpu_us=(int(cmd.cpu1)-int(cmd.cpu0))%2**32))
    dist = PROCESS['distribution']
    return dict(first_us=first, last_us=last, commands=len(series), threshold_us=25000, count=len(events),
                during_drag=sum(event['gesture'] is not None for event in events),
                between_drags=sum(event['gesture'] is None for event in events),
                create_to_commit_us=dist((series.t1-series.t0).tolist()),
                long_command_spacing_us=dist([b['created_us']-a['created_us'] for a,b in zip(events,events[1:])]),
                long_commands=events)


def timeline(folder, samples, swipes, trace, pid):
    raw = np.fromfile(small(folder / 'display.trace'), dtype=UI['RECORD']).view(np.recarray)
    results = {}
    for label, subset in [('portrait', swipes['gestures'][:6]), ('landscape', swipes['gestures'][6:])]:
        buckets = {k: [] for k in ('start_0_100ms','middle_100_300ms','late_300ms_end','after_lift_250ms')}
        stalls = []
        for item in subset:
            begin, end, lift = item['start_us'], item['end_us'], item['lift_us']
            chain = [s for s in samples if s['t_us'] >= begin and s['t_us'] - s.get('span_us',0) <= lift+250000]
            require(chain and chain[-1]['t_us'] >= lift+250000 and all(s.get('pid') == pid and s.get('bundle') == BUNDLE
                    and s.get('orientation') == (1 if label == 'portrait' else 3) and s.get('fps_source') == 'screen'
                    and not s.get('frame_break') and not s.get('screen_overrun') for s in chain) and
                    all(not ANALYZER['split'](a,b) and b['screen_sequence']-a['screen_sequence'] == len(b['screen_frames'])
                        for a,b in zip(chain,chain[1:])), '手势与松手后采样不连续')
            times = [t for s in chain for t,dt in s['screen_frames'] if begin <= t <= end]
            require(np.diff(times).tolist() == item['adjacent_us'], '录制与手势间隔不符')
            frames = trace[(trace.t3 >= begin-200000) & (trace.t3 <= lift+250000)]
            frames = frames[np.argsort(frames.t3, kind='stable')]
            for i, (left, right) in enumerate(zip(times,times[1:])):
                offset = left-begin
                phase = 'start_0_100ms' if offset < 100000 else 'middle_100_300ms' if offset < 300000 else 'late_300ms_end'
                duration = right-left
                buckets[phase].append(duration)
                if duration <= 33333:
                    continue
                reports = [e for s in chain for e in s['touch'].get('changes',[]) if left <= e['t_us'] < right]
                covering = [s for s in chain if s['t_us'] >= left and s['t_us']-s['span_us'] < right]
                stalls.append(dict(name=item['name'], phase=phase, interval_index=i, start_us=left, end_us=right,
                                   offset_us=offset, duration_us=duration, hid_reports=len(reports),
                                   max_inject_to_hid_us=max((e['inject_to_hid_us'] for e in reports), default=None),
                                   samples=[dict(seq=s['seq'], app_cpu_pct=round(s['app_cpu_pct'],2),
                                                 gpu_pct=round(s['gpu_pct'],2)) for s in covering],
                                   metal=explain_gap(raw, frames, left, right)))
            after = [t for s in chain for t,dt in s['screen_frames'] if lift <= t <= lift+250000]
            buckets['after_lift_250ms'].extend(np.diff(after).tolist())
        stats = {key: dict(PROCESS['pacing'](gaps), over_100ms=sum(dt>100000 for dt in gaps))
                 for key,gaps in buckets.items()}
        require(sum(s['intervals'] for k,s in stats.items() if k != 'after_lift_250ms') == swipes[label]['intervals'],
                '时段分母不符')
        results[label] = dict(phases=stats, gaps_over_33333_us=stalls,
                              cadence=cadence(raw,trace,subset,samples,pid))
    return results


def verify():
    gate = PROCESS['verify_gate']('gfx-scene41', RUN, IMAGE_SHA)
    serial = UI['serial_metrics'](RUN)
    trace, display = UI['gpu_trace'](RUN)
    require(all(serial['gpu'][k] == 0 for k in ('faults','smmu_fault_samples','restarts','vm_failures')) and
            serial['metal']['inflight'] == serial['metal']['bad'] == serial['scanout']['cpu_failures'] ==
            serial['scanout']['gpu_failures'] == serial['swaps']['rejected'] == 0, '图形故障或未完成命令')
    console = small(RUN / 'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console, '缺少运行时看门狗记录')
    gate['watchdog_deadline_line'] = console[:console.index('[c3-gui] watchdog deadline reached')].count('\n')+1
    pid = int(small(RUN / 'pid.txt').read_text())
    rows, protocol = LOAD['receipts'](RUN, pid, LEDGER_SHA)
    protocol['verified_reply_sha256'] = len(rows)
    protocol['failed_requests'] = [r['seq'] for r in rows if r['status'] != 'OK']
    controls = verify_controls(rows, pid)
    path, samples, info = verify_recording(rows, pid)
    swipes = verify_swipes(rows, samples, serial, trace, pid)
    for gesture, marker in zip(swipes['gestures'],serial['windows'],strict=True):
        gesture['window']['retirement_gaps'] = [{k: gap[k] for k in ('line','start_us','end_us','duration_us')}
                                                for gap in marker['retirement_gaps']]
    require(swipes['gestures'][5]['lift_us'] < info['game']['first_us'] < info['game']['last_us'] <
            swipes['gestures'][6]['down_us'], '横屏手势与游戏切换时序不符')
    old = PROCESS['verify']()
    require(old == read(PROCESS['RESULT']), 'ui38 复算不符')
    old_trace, _ = UI['gpu_trace'](OLD)
    old_samples = [r['sample'] for r in lines(next(OLD.glob('*.elishperf'))) if r['record']=='sample']
    old_pid = old['recording']['pid']
    gate['process_source_sha256'] = read(LOCAL / 'images/gfx-scene41/gfx-scene41.manifest.json')['inputs'][
        'scripts/elish-performance-app/EPProcessList.m']
    baseline = dict(sha256=digest(PROCESS['RESULT']), run=OLD.name, image_sha256=old['gate']['image_sha256'],
                    recording_sha256=old['recording']['file_sha256'], graphics=old['graphics'])
    ax = {}
    for key,folder,process,listing,search,screens in [('ui38',OLD,old_pid,35,39,(14,18,22)),
                                                     ('ui41',RUN,pid,40,44,(19,23,27))]:
        ledger = list(lines(folder / 'requests.jsonl'))
        ax[key] = dict(list=ax_counts(folder,listing,process), search=ax_counts(folder,search,process),
                       traversal_ms=ledger[listing-1]['ms'], bands_y_half_open={str(n):bands(folder,n) for n in screens})
    ax['interpretation'] = ('040 中的带行号节点全部隐藏，另有可见的按钮。044 中两个同一 PID 的按钮具有相同父节点和位置。'
                            'AX 读取跨越多次更新，无法由同次遍历推断单帧存在重复进程。')
    controls['landscape_visual'] = {'ui38':dict(request=80, filter='应用进程', count=20, hud=True),
                                    'ui41':dict(request=83, filter='所有进程', count=308, hud=False)}
    files = ('boot.log','console.log','metrics.json','frames.jsonl','scene.json','step.json','pid.txt','active-name.txt')
    return dict(run=RUN.name, gate=gate, baseline=baseline, sha256={f:digest(RUN/f) for f in files},
                protocol=protocol, controls=controls, recording=info, replay=verify_replay(rows,path,info), ax=ax,
                graphics=dict(display_trace=display, **{k:serial[k] for k in ('gpu','metal','scanout','swaps')}),
                rules=dict(intervals='同次拖动回执 start_us 至 end_us 的相邻屏幕更新。严格超过 12500 微秒计慢帧，分位数用 inclusive。',
                           timing='按间隔起点相对 swipe 起点分段。松手后 250 毫秒另计，两个端点均在该时段。首帧等待单列。',
                           association='按时间重叠最大的一对 Metal 完成事件核对长间隔。CPU 及 GPU 百分比覆盖完整采样周期。注入至更新只表示时序。',
                           draws='按拖动内完成的 type 23 命令统计 tid2。横屏筛选和悬浮窗状态不同，不能单独归因于绘制改动。',
                           cadence='每个方向从首次拖动开始至末次拖动结束，以创建时间统计包含手势间隙的命令。超过 25 毫秒相当于三个 120 Hz 刷新周期。',
                           bands='竖屏横坐标 [24,776) 亮度均低于 25 且连续至少 10 行的区间，仅代表截图。'),
                swipes=swipes, comparison=compare(old['swipes'],swipes,old_trace,trace),
                timeline=dict(ui38=timeline(OLD,old_samples,old['swipes'],old_trace,old_pid),
                              ui41=timeline(RUN,samples,swipes,trace,pid)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = verify()
    data = (json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
    if args.write:
        require(not RESULT.is_symlink(),'结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes() == data,'存档与离线复算不一致')
    print('离线复核一致。044 后自动化中止，045 起同次启动通过 EDB2 继续。')
    for name,pair in result['comparison'].items():
        for run in ('ui38','ui41'):
            item = pair[run]
            print(name,run,'慢间隔',f"{item['over_12500_us']}/{item['intervals']}",f"{item['over_12500_pct']}%",
                  'P99',item['interval_us']['p99'],'us','每次合成绘制中位数',item['draws_per_command']['median'])
    print(RESULT.name, digest(RESULT))

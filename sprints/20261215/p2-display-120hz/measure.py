import argparse
from bisect import bisect_left, bisect_right
import csv
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

import numpy as np
from PIL import Image, ImageChops, ImageStat

from capture import COORDS, gesture, require, swipe_data


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / '.local/gfx-work/p2-display'
sys.path.insert(0, str(ROOT / 'scripts/elish-performance-app'))
from analyze import distribution
from verify import verify

parse_windows = runpy.run_path(str(ROOT / 'scripts/elish-run-metrics.py'))['parse_windows']
SWAP = runpy.run_path(str(ROOT / 'scripts/bangdream-offline.py'))['swap_pattern']
TRACE = runpy.run_path(str(ROOT / 'drivers/AdrenoMetal/bridge/frame-window.py'))['record']
PLAN = next(node for node in json.loads((ROOT / 'NEXT_DAG_PLAN.json').read_text())['nodes']
            if node['id'] == 'P2-DISPLAY-120HZ')
RULES = PLAN['metric_rules']
DIRECTIONS = ('from_home', 'to_home')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inspect_windows(path):
    errors = []
    with path.open(errors='replace') as stream:
        windows, _ = parse_windows(enumerate((line.rstrip() for line in stream), 1), errors)
    require(not errors, errors)
    for window in windows:
        n = window['intervals']
        missed = window['missed_refreshes']
        window.update(on_time_pct=100 * window['on_time'] / n if n else None,
                      missed_pct=100 * missed / (n + missed) if n else None,
                      p99_us=None, duplicate_pct=None)
    return windows


def swap_times(path, windows, *, archive=False):
    times, stages = [], []
    pattern = SWAP
    if archive:
        pattern = re.compile(r'\[c3-swap-us\] n=(\d+) submit=\d+ offer=\d+ done=(\d+)(?: begin=\d+ ready=\d+ mapped=\d+)?')
    previous = None
    with path.open(errors='replace') as stream:
        for line in stream:
            if not line.startswith('[c3-swap-us]'):
                continue
            match = pattern.fullmatch(line.rstrip())
            require(match, line)
            if archive:
                seq, t = map(int, match.groups())
            else:
                seq, submit, offer, t, begin, ready, mapped = map(int, match.groups())
            if not windows[0]['start_us'] <= t < windows[-1]['end_us']:
                continue
            require(previous is None or (seq == previous + 1 and t > times[-1]), f'swap 序列异常 {seq}')
            times.append(t)
            if not archive:
                stages.append((submit, begin, ready, mapped, offer, t))
            previous = seq
    for marker in windows:
        gaps = intervals(times, marker['start_us'], marker['end_us'])
        require(len(gaps) == marker['intervals'], f"swap 数量与内核窗口不一致 {marker['name']}")
        marker['swap_done'] = pacing(gaps)
    return times, stages


def pacing(gaps):
    if not gaps:
        return dict(intervals=0, mean_us=None, on_time_pct=None, missed_pct=None, p99_us=None)
    period = 1_000_000 // 120
    misses = [max(0, (dt + period // 2) // period - 1) for dt in gaps]
    missed = sum(misses)
    on_time = misses.count(0)
    total = sum(gaps)
    n = len(gaps)
    return dict(intervals=n, total_us=total, mean_us=total / n, fps=n * 1e6 / total,
                on_time=on_time, on_time_pct=100 * on_time / n, missed_refreshes=missed,
                missed_pct=100 * missed / (n + missed), p99_us=distribution(gaps)['p99'],
                longest_us=max(gaps), over_12500_us=sum(dt > 12500 for dt in gaps))


def intervals(times, start, end):
    inside = times[bisect_left(times, start):bisect_left(times, end)]
    return [b - a for a, b in zip(inside, inside[1:])]


def read_trace(recording, start, end, orientation):
    times, changes, excluded = [], [], []
    gpu_samples = []
    first = previous = None
    pid = None
    missing_updates = 0
    previous_frame = None
    with recording.open('rb') as stream:
        for line in stream:
            row = json.loads(line)
            if row['record'] == 'break' and previous:
                raise ValueError('录制中断')
            if row['record'] != 'sample' or row['sample']['t_us'] < start:
                continue
            sample = row['sample']
            touch = sample['touch']
            require(sample['orientation'] == orientation and sample['hz'] == 120 and not sample.get('gap_us')
                    and not touch.get('overrun'), f"前台、方向、刷新率或采样异常 {sample['seq']}")
            frames = sample.get('screen_frames', [])
            left = sample['t_us'] - sample['span_us']
            home = sample.get('foreground_source') == 'home_screen' and sample.get('bundle') == 'com.apple.springboard'
            if home and pid is None:
                pid = sample['pid']
            usable = (home and sample['pid'] == pid and sample.get('fps_source') == 'screen'
                      and not sample.get('frame_break') and not sample.get('screen_overrun'))
            if previous:
                delta = sample['screen_sequence'] - previous['screen_sequence']
                require(sample['seq'] == previous['seq'] + 1 and previous['t_us'] == left and delta >= len(frames)
                        and touch['sequence'] - previous['touch']['sequence'] == len(touch['changes']),
                        f"采样序号不连续 {sample['seq']}")
                missing_updates += delta - len(frames)
                require(delta == len(frames) or not usable, 'DPU 序号不连续')
            else:
                require(left <= start, '起点缺测')
                first = sample
            if not usable:
                if excluded and excluded[-1][1] == left:
                    excluded[-1][1] = min(end, sample['t_us'])
                else:
                    excluded.append([max(start, left), min(end, sample['t_us'])])
                previous_frame = None
                frames = []
            elif sample.get('gpu_pct') is not None:
                gpu_samples.append((left, sample['t_us'], sample['gpu_pct'], sample.get('gpu_mhz')))
            for t, dt in frames:
                require(dt > 0 and t <= sample['t_us'] and (previous_frame is None or t - previous_frame == dt), f'DPU 间隔异常 {t}')
                times.append(t)
                previous_frame = t
            changes.extend(touch['changes'])
            previous = sample
            if sample['t_us'] >= end:
                break
    require(previous and previous['t_us'] >= end and times, '终点缺测')
    require(all(a['t_us'] < b['t_us'] for a, b in zip(changes, changes[1:])), 'HID 时间异常')
    return times, [e for e in changes if start <= e['t_us'] < end], gpu_samples, dict(
        pid=pid, first_seq=first['seq'], last_seq=previous['seq'], hz=first['hz'], orientation=orientation,
        excluded_us=excluded, missing_updates=missing_updates, excluded_seconds=sum(b-a for a, b in excluded)/1e6)


def metal_trace(path, layout, side=None):
    rows = np.memmap(path, dtype=TRACE, mode='r').view(np.recarray)
    header = rows[rows.type == 0]
    require(len(header) == 1 and header.d[0] == 2 and TRACE.itemsize == 72 and
            not np.any((rows.type != 1) & (rows.idx != np.arange(len(rows), dtype=np.uint32))), 'Metal 跟踪不连续')
    w, h, rotation = (1600, 2560, 0) if layout == 'portrait' else (2560, 1600, 3)
    if side in (2,4):rotation=(rotation+2)%4
    commands = rows[(rows.type == 23) & (rows.cpu1 == 4) & (rows.c == w) & (rows.d == h) & (rows.tid == rotation)]
    require(len(commands) and np.all(commands.t0 <= commands.t1) and np.all(commands.t1 <= commands.t3)
            and len(np.unique(commands.a)) == len(commands), 'Metal 完成记录异常')
    timed = rows[(rows.a == (w | (h << 16))) & (rows.t2 > 0) & (rows.t3 >= rows.t2)]
    moves = timed[(timed.type == 31) & ((timed.b >> 24) == rotation)]
    return dict(commands=commands, render=timed[timed.type == 7],
                rotation_load=moves[(moves.b & 255) == 3], rotation_store=moves[(moves.b & 255) == 4])


def motion_stages(items, swaps, stages, metal, gpu_samples):
    names = ('previous_done_to_submit', 'submit_to_begin', 'begin_to_ready', 'ready_to_mapped',
             'mapped_to_offer', 'offer_to_done')
    segments, windows, samples = [], [], []
    for drag, *_ in items:
        if not drag['desktop_covered'] or not drag['hid_complete']:
            continue
        left, right = drag['down_us'], drag['last_move_us']
        windows.append((left, right))
        samples.extend(s for s in gpu_samples if left <= s[0] and s[1] <= right)
        for i in range(bisect_left(swaps, left)+1, bisect_right(swaps, right)):
            previous = swaps[i-1]
            stage = stages[i]
            require(stage[0] > 0 and list(stage) == sorted(stage), f'非直接显示路径 {stage}')
            edges = [previous] + [max(previous, t) for t in stage]
            parts = [b-a for a, b in zip(edges, edges[1:])]
            segments.append((stage[-1]-previous, parts, drag['request'], previous-left))
    if not windows:
        return None
    starts, ends = np.array(windows).T

    def timing(begin, finish):
        idx = np.searchsorted(starts, begin, side='right')-1
        valid = (idx >= 0) & (finish <= ends[idx]) & (finish >= begin)
        return distribution((finish[valid] - begin[valid]).tolist(), pacing=True)

    cmd = metal['commands']
    scheduled = cmd[(cmd.t2 >= cmd.t1) & (cmd.t2 <= cmd.t3)]
    metal_us = dict(create_to_commit=timing(cmd.t0, cmd.t1), commit_to_complete=timing(cmd.t1, cmd.t3),
                    commit_to_schedule=timing(scheduled.t1, scheduled.t2),
                    schedule_to_complete=timing(scheduled.t2, scheduled.t3))
    for key, rows in metal.items():
        if key != 'commands':
            # GPU 时间戳仅用于相减，按同一设备时钟的 t0 选择绘制记录。
            idx = np.searchsorted(starts, rows.t0, side='right')-1
            valid = rows[(idx >= 0) & (rows.t0 <= ends[idx])]
            metal_us[key+'_gpu'] = distribution((valid.t3-valid.t2).tolist(), pacing=True)
    covered = sum(b-a for a, b, *_ in samples)
    duration = sum(b-a for a, b in windows)
    gpu = dict(covered_us=covered, motion_us=duration, samples=len(samples),
               busy_pct=sum((b-a)*pct for a, b, pct, _ in samples)/covered if covered else None,
               at_least_96_us=sum(b-a for a, b, pct, _ in samples if pct >= 96),
               at_least_98_us=sum(b-a for a, b, pct, _ in samples if pct >= 98),
               mhz=distribution([mhz for *_, mhz in samples if mhz is not None]))
    result = dict(gpu=gpu, metal_us=metal_us)
    for label, group in [('all', segments), ('late', [s for s in segments if s[0] >= 12500])]:
        if not group:
            continue
        longest, parts, request, offset = max(group)
        total = sum(s[0] for s in group)
        series = {name: [s[1][i] for s in group] for i, name in enumerate(names)}
        result[label] = dict(intervals=len(group), total_us=total, longest_us=longest, request=request,
                             offset_us=offset, longest_parts_us=dict(zip(names, parts)),
                             share_pct={k: 100*sum(v)/total for k, v in series.items()},
                             stage_us={k: distribution(v, pacing=True) for k, v in series.items()})
    return result


def page_evidence(directory, shots):
    images = []
    for row in shots:
        with Image.open(directory / row['file']) as image:
            require(image.size == (400, 640), '截图尺寸变化')
            images.append(image.convert('RGB').crop((24, 24, 376, 616)))
    distances = []
    for row, image in zip(shots, images):
        home, away = [sum(ImageStat.Stat(ImageChops.difference(image, ref)).mean) / 3 for ref in images[:2]]
        distances.append(dict(file=row['file'], home_mae=round(home, 3), away_mae=round(away, 3)))
    return distances


def receipts(directory, markers, layout, historic, side):
    rows = [json.loads(line) for line in (directory / 'requests.jsonl').read_text().splitlines()]
    require([row['seq'] for row in rows] == list(range(1, len(rows)+1)), '请求序号不连续')
    for row in rows:
        path = directory / row['file']
        require(path.parent == directory and row['sha256'] == sha(path) and row['status'] == 'OK', path)
    coords = (810, 2040, 810, 420) if historic else gesture(COORDS[layout],side)
    duration = '510' if historic else '520'
    gestures = []
    for marker in markers:
        name = marker['name']
        left, = [i for i, row in enumerate(rows) if row['argv'] == ['window-start', name]]
        right, = [i for i, row in enumerate(rows) if row['argv'] == ['window-end', name]]
        for row in (rows[left], rows[right]):
            require((directory / row['file']).read_text().strip() == ' '.join(row['argv']), name)
        require(marker['hz'] == 120 and right > left + 1 and (not historic or right == left + 2), name)
        for row in rows[left+1:right]:
            index = len(gestures) % 2
            expected = coords if not index else coords[2:] + coords[:2]
            require(row['argv'] == ['swipe', *map(str, expected), duration], row)
            drag = swipe_data(row['argv'], (directory / row['file']).read_text())
            require(marker['start_us'] <= drag['begin'] < drag['end'] < marker['end_us'] and
                    (not gestures or gestures[-1]['end'] < drag['begin']), row)
            gestures.append(dict(**drag, direction=DIRECTIONS[index], request=row['seq'], window=name))
    require(len(gestures) % 2 == 0, '缺少往返手势')
    shots = [row for row in rows if row['argv'][0] == 'screenshot' and (not historic or 62 <= row['seq'] <= 86)]
    require(len(shots) == (7 if historic else 4), '缺少桌面截图')
    return gestures, page_evidence(directory, shots)


def scanout(directory, recording_hash, start, end):
    path = WORK / directory.name / 'scanout.csv'
    if not path.exists():
        return None
    stamps, hashes = [], []
    previous = None
    with path.open(newline='') as file:
        for row in csv.DictReader(file):
            t, seq = int(row['t_us']), int(row['refresh_seq'])
            require(row['recording_sha256'] == recording_hash and re.fullmatch('[0-9a-f]{64}', row['rgb_sha256']), path)
            if previous is not None:
                require(seq == previous + 1 and 0 < t - stamps[-1] < 12500, f'刷新记录不连续 {seq}')
            stamps.append(t)
            hashes.append(row['rgb_sha256'])
            previous = seq
    require(stamps and stamps[0] <= start and stamps[-1] >= end and
            abs(1e6 * (len(stamps)-1) / (stamps[-1]-stamps[0]) - 120) <= 1, '逐刷新画面时间范围或速率异常')
    return stamps, hashes, sha(path)


def pixels(trace, ranges):
    if trace is None:
        return dict(duplicate_pct=None, effective_fps=None)
    stamps, hashes, digest = trace
    count = duplicates = elapsed = 0
    for start, end in ranges:
        lo, hi = bisect_left(stamps, start), bisect_left(stamps, end)
        require(hi - lo >= 2, '手势内刷新证据不足')
        count += hi - lo - 1
        elapsed += stamps[hi-1] - stamps[lo]
        duplicates += sum(hashes[i] == hashes[i-1] for i in range(lo+1, hi))
    return dict(refresh_intervals=count, duplicates=duplicates, duplicate_pct=100 * duplicates / count,
                effective_fps=1e6 * (count - duplicates) / elapsed, scanout_sha256=digest)


def analyze_gestures(gestures, times, changes, trace, excluded, swaps):
    other = [e['t_us'] for e in changes if e['source'] != 'injected']
    changes = [e for e in changes if e['source'] == 'injected']
    stamps = [e['t_us'] for e in changes]
    for i, drag in enumerate(gestures):
        start, end = drag['begin'], drag['end']
        stop = gestures[i+1]['begin'] if i+1 < len(gestures) else end + 100000
        events = changes[bisect_left(stamps, start):bisect_left(stamps, stop)]
        mask = events[0]['began'] if events else 0
        require(mask and not events[-1]['active'] & mask and all(e['active'] & mask for e in events[:-1])
                and not any(e['began'] for e in events[1:]), drag)
        down, lift = events[0]['t_us'], events[-1]['t_us']
        require(start <= down < end <= lift < end + 100000, drag)
        overlap = any(e['active'] & ~mask for e in events) or bisect_right(other, lift) > bisect_left(other, start)
        usable = not overlap and not any(a <= lift and b >= start for a, b in excluded)
        limit = next((a for a, b in excluded if a > lift), times[-1]+1)
        waits = []
        if usable:
            for event in events:
                index = bisect_right(times, event['t_us'])
                if index < len(times) and times[index] < limit:
                    waits.append(times[index] - event['t_us'])
        injected = [e['inject_to_hid_us'] for e in events]
        require(min(injected) >= 0, drag)
        gaps = intervals(times, start, end + 1) if usable else []
        held = intervals(times, down, lift) if usable else []
        last_move = events[-2]['t_us']
        complete = len(events) == drag['steps'] + 2
        moving = times[bisect_left(times, down):bisect_right(times, last_move)] if usable and complete else []
        drag.update(down_us=down, last_move_us=last_move, lift_us=lift, reports=len(events), adjacent_us=gaps,
                    motion_offsets_us=[t-down for t in moving], motion_us=[b-a for a, b in zip(moving, moving[1:])],
                    desktop_covered=usable, other_contact=overlap, swap_done_us=intervals(swaps, start, end+1),
                    hid_complete=complete, down_to_next_dpu_us=waits[0] if waits else None,
                    dpu=pacing(gaps))
        yield drag, held, injected, waits


def summarize(items, trace):
    drags = [item[0] for item in items]
    gaps = [dt for d in drags for dt in d['adjacent_us']]
    held, injected, waits = [[dt for item in items for dt in item[i]] for i in (1, 2, 3)]
    ranges = [(d['down_us'], d['last_move_us']+1) for d in drags if d['desktop_covered'] and d['hid_complete']]
    metrics = pacing([dt for d in drags for dt in d['motion_us']])
    thirds = [[], [], []]
    for drag in drags:
        span = drag['last_move_us'] - drag['down_us']
        for offset, dt in zip(drag['motion_offsets_us'], drag['motion_us']):
            thirds[(2*offset + dt)*3 // (2*span)].append(dt)
    content = pixels(trace if ranges else None, ranges)
    checks = {}
    for key in ('mean_us', 'p99_us', 'on_time_pct', 'missed_pct', 'duplicate_pct'):
        value = content[key] if key == 'duplicate_pct' else metrics[key]
        rule = RULES[key]
        if value is None:
            checks[key] = None
        else:
            checks[key] = value <= rule['value'] if rule['op'] == '<=' else value >= rule['value']
    return dict(gestures=len(drags), active_us=sum(d['end']-d['begin'] for d in drags),
                dpu_motion=metrics, motion_gestures=len(ranges), motion_thirds=[pacing(part) for part in thirds],
                other_contact=sum(d['other_contact'] for d in drags),
                skipped_moves=sum(d['planned']-d['steps'] for d in drags),
                incomplete_hid=sum(not d['hid_complete'] for d in drags),
                desktop_covered=sum(d['desktop_covered'] for d in drags),
                insufficient_dpu=sum(d['desktop_covered'] and d['hid_complete'] and not d['motion_us'] for d in drags),
                swap_done_during_swipe=pacing([dt for d in drags for dt in d['swap_done_us']]),
                dpu_during_swipe=pacing(gaps), checks=checks, content=content, dpu_during_hid_contact=pacing(held),
                inject_to_hid_us=distribution(injected, pacing=True), hid_to_next_dpu_us=distribution(waits, pacing=True),
                down_to_next_dpu_us=distribution([d['down_to_next_dpu_us'] for d in drags if d['down_to_next_dpu_us']], pacing=True))


def check_recording(directory,recording):
    rows=[json.loads(line) for line in (directory/'requests.jsonl').read_text().splitlines()]
    stop,=[r['seq'] for r in rows if r['argv'][:2]==['ax','press'] and r['seq']>max(
        event['seq'] for event in rows if event['argv'][0]=='window-end')]
    samples=[r['argv'] for r in rows if r['argv'][0]=='cat' and r['seq']<stop]
    require(len(samples) in (3,4) and all(Path(a[1]).name==recording.name for a in samples),'录制与取样文件不一致')
    receipt=directory/'recording-source.json'
    if not receipt.is_file():
        require(not directory.name.startswith('queue') and len(samples)==3,'缺少队列导出凭据')
        return
    doc=json.loads(receipt.read_text())
    require(doc['sha256']==sha(recording) and Path(doc['remote']).name==recording.name,'录制摘要不符')
    with recording.open('rb') as stream:
        for row in rows[stop:]:
            args=row['argv']
            if args[:2]!=['cat',doc['remote']]:continue
            require(int(args[2])==stream.tell(),'导出偏移不连续')
            chunk=stream.read(int(args[3]))
            require(len(chunk)==int(args[3]) and hashlib.sha256(chunk).hexdigest()==row['sha256'],'传输摘要不符')
        require(stream.tell()==doc['bytes']==recording.stat().st_size,'录制传输不完整')


def measure(name):
    historic = name == 'input23-region'
    require(historic or re.fullmatch(r'(?:ui|queue)[\w-]+-p2-(portrait|landscape)', name), name)
    directory = ROOT / '.local/gfx-hil' / name
    layout = 'landscape' if historic else name.split('-')[-1]
    recording, = directory.glob('*.elishperf')
    info = verify(recording)
    boot = (directory / 'boot.log').read_text()
    image, = re.findall(r'(\S+-debug-hil.img) ([a-f0-9]{64})', boot)
    returned = bool(re.search(r'returned (?:boot_ok_ns )?[\d.]+\s*$', boot))
    markers = inspect_windows(directory / 'console.log')
    if historic:
        markers = [m for m in markers if re.fullmatch('(next|back)[0-2]', m['name'])]
        require([m['name'] for m in markers] == [f'{p}{i}' for i in range(3) for p in ('next', 'back')], name)
    else:
        require([m['name'] for m in markers] == ['p2tall' if layout == 'portrait' else 'p2wide'], name)
    start, end = markers[0]['start_us'], markers[-1]['end_us']
    with recording.open('rb') as stream:
        side=next(row['sample']['orientation'] for row in map(json.loads,stream)
                  if row['record']=='sample' and start<=row['sample']['t_us']<=end)
    require(side in ((1,2) if layout=='portrait' else (3,4)),'实际方向不符')
    gestures, shots = receipts(directory, markers, layout, historic,side)
    if not historic:check_recording(directory,recording)
    times, events, gpu, coverage = read_trace(recording, start, end, side)
    swaps, stages = swap_times(directory / 'console.log', markers)
    metal = metal_trace(directory / 'display.trace', layout,side)
    excluded = coverage['excluded_us']
    for marker in markers:
        left, right = marker['start_us'], marker['end_us']
        segments = []
        for a, b in excluded:
            if a < right and b > left:
                segments.extend(intervals(times, left, a))
                left = b
        segments.extend(intervals(times, left, right))
        marker['covered_dpu'] = pacing(segments)
    trace = scanout(directory, info['sha256'], start, end)
    items = list(analyze_gestures(gestures, times, events, trace, excluded, swaps))
    require(sum(g['reports'] for g in gestures) == sum(e['source'] == 'injected' for e in events), '注入报告未全部匹配')
    groups = {direction: summarize(items[i::2], trace) for i, direction in enumerate(DIRECTIONS)}
    for i, direction in enumerate(DIRECTIONS):
        groups[direction]['motion_stages'] = motion_stages(items[i::2], swaps, stages, metal, gpu)
    other = [e for e in events if e['source'] != 'injected']
    irq = [e for e in other if e['source'] == 'irq']
    coverage.update(other_reports=len(other), irq_reports=len(irq), irq_downs=sum(bool(e['began']) for e in irq),
                    irq_to_hid_us=distribution([e['irq_to_hid_us'] for e in irq if 'irq_to_hid_us' in e], pacing=True))
    prefix = None
    if other or excluded:
        stop = min(other[0]['t_us'] if other else end, excluded[0][0] if excluded else end)
        clean = [item for item in items if item[0]['lift_us'] < stop]
        prefix = dict(until_us=stop, seconds=(stop-start)/1e6,
                      directions={d: summarize(clean[i::2], trace) for i, d in enumerate(DIRECTIONS) if i < len(clean)})
        for i, group in enumerate(prefix['directions'].values()):
            group['motion_stages'] = motion_stages(clean[i::2], swaps, stages, metal, gpu)
    elapsed = (gestures[-1]['end'] - gestures[0]['begin']) / 1e6
    pauses = [b['begin'] - a['end'] for a, b in zip(gestures, gestures[1:])]
    sources = {p.name: sha(p) for p in [directory/'requests.jsonl', directory/'boot.log', directory/'console.log',
                                       directory/'display.trace', recording]}
    receipt = json.loads((directory/'frames.jsonl').read_text())
    require(receipt['name'] == 'display' and receipt['sha256'] == sources['display.trace'] and
            receipt['bytes'] == (directory/'display.trace').stat().st_size, '图形跟踪校验失败')
    serial = json.loads((directory/'metrics.json').read_text())
    sources['metrics.json'] = sha(directory/'metrics.json')
    require(serial['scanout']['hz'] == 120 and all(any(w['name'] == m['name'] and w['start_us'] == m['start_us']
            and w['end_us'] == m['end_us'] for w in serial['windows']) for m in markers), '串口指标与窗口不符')
    return dict(directory=str(directory.relative_to(ROOT)), sha256=sources, image=Path(image[0]).name,
                gpu_health=serial['gpu'], scanout=serial['scanout'],
                image_sha256=image[1], returned=returned, recording=info, layout=layout, coverage=coverage,
                screenshots=shots, elapsed_seconds=elapsed, longest_pause_us=max(pauses),
                command_duration_met=not historic and elapsed >= RULES[layout+'_seconds']['value'],
                windows=markers, directions=groups, uninterrupted_prefix=prefix, gestures=gestures,
                touch_p95_ms=None, lost_taps=None)


def archives():
    series = {}
    for version in ('p2-v7', 'p2-v8', 'p2-v10'):
        path = ROOT / 'sprints/20261212/p2-elish' / version / 'telemetry.log'
        windows = inspect_windows(path)
        swap_times(path, windows, archive=True)
        series[version] = dict(source=str(path.relative_to(ROOT)), sha256=sha(path), windows=windows)
    for source in ('composition.json', 'evidence.json'):
        path = ROOT / 'sprints/20261214/elish-performance' / source
        for name, run in json.loads(path.read_text()).items():
            desktop = run.get('desktop')
            if not desktop:
                continue
            data = []
            if 'measurements' in desktop:
                for row in desktop['measurements']:
                    n, elapsed = row['intervals'], row['elapsed_us']
                    data.append(dict(direction=row['direction'], duration_ms=row['duration_ms'], intervals=n,
                                     total_us=elapsed, mean_us=elapsed/n, fps=1e6*n/elapsed, longest_us=max(row['peak_us'])))
            else:
                for direction in ('out', 'back'):
                    rows = desktop[direction]['gestures']
                    n = sum(r['intervals'] for r in rows)
                    elapsed = sum(r['total_us'] for r in rows)
                    data.append(dict(direction=direction, gestures=len(rows), intervals=n, total_us=elapsed,
                                     mean_us=elapsed/n, fps=1e6*n/elapsed, longest_us=max(r['longest_us'] for r in rows),
                                     over_12500_us=sum(r['over_12500_us'] for r in rows)))
            series[name] = dict(source=str(path.relative_to(ROOT)), sha256=sha(path), archived_summaries=data)
    return series


def motion_groups(result):
    prefix = result['uninterrupted_prefix']
    return prefix['directions'] if prefix else result['directions']


def public_result(result):
    coverage = result['coverage']
    gestures = result['gestures']
    evidence = {('recording' if name.endswith('.elishperf') else name): digest
                for name, digest in result['sha256'].items()}
    windows = [{key: window[key] for key in ('name', 'duration_ms', 'hz', 'intervals', 'mean_us', 'on_time',
                'on_time_pct', 'missed_refreshes', 'missed_pct', 'longest_us')} for window in result['windows']]
    prefix = result['uninterrupted_prefix']
    summary = dict(input_sha256=evidence, image_sha256=result['image_sha256'], returned=result['returned'],
                   recording=result['recording'], gpu_health=result['gpu_health'], scanout=result['scanout'],
                   command_seconds=result['elapsed_seconds'], commands=len(gestures),
                   injected_reports=sum(d['reports'] for d in gestures), moves=sum(d['steps'] for d in gestures),
                   other_reports=coverage['other_reports'], irq_downs=coverage['irq_downs'],
                   irq_to_hid_us=coverage['irq_to_hid_us'], overlapping_commands=sum(d['other_contact'] for d in gestures),
                   excluded_segments=len(coverage['excluded_us']), excluded_seconds=coverage['excluded_seconds'],
                   motion_cutoff_seconds=prefix['seconds'] if prefix else None, windows_with_pauses=windows,
                   screenshots=result['screenshots'], motion={}, touch_p95_ms=None, lost_taps=None)
    for key, group in motion_groups(result).items():
        stage = group['motion_stages']
        row = {k: group[k] for k in ('motion_gestures', 'skipped_moves', 'incomplete_hid', 'insufficient_dpu',
               'dpu_motion', 'motion_thirds', 'checks', 'content', 'inject_to_hid_us', 'down_to_next_dpu_us')}
        if stage:
            row.update(gpu=stage['gpu'], metal_us=stage['metal_us'])
            for label in ('all', 'late'):
                if label in stage:
                    series = stage[label]
                    row['swap_'+label] = {k: series[k] for k in ('intervals', 'total_us', 'longest_us', 'request',
                                          'offset_us', 'longest_parts_us', 'share_pct')}
                    row['swap_'+label]['mean_us'] = {k: v['mean'] for k, v in series['stage_us'].items()}
        summary['motion'][key] = row
    return summary


def main():
    parser = argparse.ArgumentParser(description='离线复算桌面翻页，缺省读取 input23-region 及历史归档')
    parser.add_argument('runs', nargs='*')
    parser.add_argument('--summary', action='store_true', help='将脱敏运动摘要写入本目录 summary.json')
    args = parser.parse_args()
    runs = args.runs or ['input23-region']
    results = {name: measure(name) for name in runs}
    output = dict(node=PLAN['id'], rules=RULES, runs=results)
    if not args.runs:
        output['archives'] = archives()
    WORK.mkdir(exist_ok=True)
    target = WORK / ('+'.join(runs) + '.json')
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    if args.summary:
        public = {name: public_result(result) for name, result in results.items()}
        (HERE/'summary.json').write_text(json.dumps(public, indent=2, allow_nan=False) + '\n')
    print(target)
    for name, result in results.items():
        print(name, result['elapsed_seconds'], 's', 'returned', result['returned'])
        for direction, group in motion_groups(result).items():
            print(direction, group['motion_gestures'], group['dpu_motion'])


if __name__ == '__main__':
    main()

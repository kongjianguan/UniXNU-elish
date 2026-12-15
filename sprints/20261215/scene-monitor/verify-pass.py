import argparse
from collections import Counter
from pathlib import Path
import runpy

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
DISPLAY = runpy.run_path(str(HERE / 'verify-display.py'))
UI = DISPLAY['UI']
require, small, lines = (UI[key] for key in ('require', 'small', 'lines'))
describe = DISPLAY['SESSION']['FLOW']['FRAME']['describe']
FOLDER = UI['LOCAL'] / 'gfx-hil/ui48-flow'
LATE = FOLDER.with_name('ui48-late-flow')
IMAGE = '81ee764038a96915dad0edac79383f6081266c5fa653efeedc8a3c214e00d6fe'
LEDGER = 'be467a8d7d0f3315939edd13742e173934ee6e7cacdae4304286516f2f209b9d'
LATE_LEDGER = '5428d9faf55e2365ce1ea09eb8cff527bd66aefc7f0a07d97c0a2c4e248273cb'
RESULT = HERE / 'pass-results.json'


def counter_deltas(data, gestures):
    samples = data[(data.type == 35) & (gestures[0]['start_us'] <= data.t0) &
                   (data.t0 <= gestures[-1]['end_us'])]
    require(len(samples) > 1 and np.all(np.diff(samples.t1) == 16), '合成计数采样序号不连续')
    fields = dict(commands='t1', instances='t2', inline_splits='t3', barrier='a', tile_memory='b',
                  memoryless_write='c', pending_pipeline='d', stand_ins='tid', stand_in_bytes='cpu0',
                  stand_in_copies='cpu1', copies_at_draw='tid2')
    result = dict(samples=len(samples), first_us=int(samples.t0[0]), last_us=int(samples.t0[-1]))
    for key, field in fields.items():
        values = samples[field]
        require(np.all(values[1:] >= values[:-1]), f'{key} 计数回退')
        result[key] = int(values[-1]) - int(values[0])
    return result


def timing(frames, gestures):
    completions = []
    intervals = []
    for gesture in gestures:
        inside = frames[(gesture['start_us'] <= frames.t3) & (frames.t3 <= gesture['end_us'])]
        ordered = inside[np.argsort(inside.t3)]
        require(np.all(ordered.t1 <= ordered.t2) and np.all(ordered.t2 <= ordered.t3), '合成排期时间异常')
        completions.extend(ordered)
        for previous, current in zip(ordered, ordered[1:]):
            if int(current.a) == int(previous.a) + 1:
                intervals.append((int(previous.t3), current))
    slow = [(end, c) for end, c in intervals if int(c.t3) - end > 12500]
    pending = [(end, c) for end, c in slow if int(c.t1) < end]
    return dict(completed=len(completions), consecutive=len(intervals),
                encode_us=describe([int(c.t1 - c.t0) for c in completions]),
                commit_to_schedule_us=describe([int(c.t2 - c.t1) for c in completions]),
                schedule_to_completion_us=describe([int(c.t3 - c.t2) for c in completions]),
                schedule_to_completion_over_period=sum(int(c.t3 - c.t2) * 120 > 1000000 for c in completions),
                slow_completion_intervals=len(slow), committed_before_previous_completion=len(pending),
                pending_schedule_gap_us=describe([int(c.t2) - end for end, c in pending]),
                late_commit_gap_us=describe([int(c.t1) - end for end, c in slow if int(c.t1) >= end]))


def load(samples, gestures, pid):
    start, end = gestures[0]['start_us'], gestures[-1]['end_us']
    group = [s for s in samples if start <= s['t_us'] <= end]
    require(group and all(s['pid'] == pid and s['hz'] == 120 for s in group), '进程或刷新率变化')
    ranks = {}
    for sample in group:
        rank = sample.get('cpu_ranking')
        if not rank or rank['t_us'] < start:
            continue
        require(rank['available'] and 0 <= sample['t_us'] - rank['t_us'] <= 2000000 and
                ranks.setdefault(rank['t_us'], rank['rows']) == rank['rows'], '排行时序异常')
    result = dict(samples=len(group), rankings=len(ranks), first_gesture_offset_us=start - samples[0]['t_us'])
    for name in ('coreduetd', 'dasd', 'backboardd'):
        hits = [row for rows in ranks.values() for row in rows if row['name'] == name]
        result[name] = dict(in_top_three=len(hits), at_least_90_pct=sum(row['pct'] >= 90 for row in hits))
    for metric in ('cpu_pct', 'app_cpu_pct', 'gpu_pct', 'temp_c', 'collector_us'):
        values = [s[metric] for s in group if metric in s]
        if values:
            result[metric] = dict(count=len(values), mean=round(float(np.mean(values)), 3),
                                  maximum=round(max(values), 3))
    return result


def matched_passes(data, commands, size):
    # 追踪中没有跨层编号。用提交边界划分绘制，再按相同尺寸、绘制数和时间筛选唯一匹配。
    submits = data[data.type == 8].t0
    require(np.all(submits[1:] >= submits[:-1]), 'GPU 提交时间乱序')
    passes = data[data.type == 7]
    passes = passes[np.argsort(passes.t0, kind='stable')]
    ends = np.searchsorted(passes.t0, submits, side='right')
    batches = [passes[a:b] for a, b in zip([0, *ends[:-1]], ends, strict=True)]
    candidates = []
    for command in commands:
        first = np.searchsorted(submits, max(int(command.t1), int(command.t2) - 2000))
        last = np.searchsorted(submits, min(int(command.t3), int(command.t2) + 2000), side='right')
        matches = []
        for index in range(first, last):
            group = batches[index]
            if (len(group) and np.all(group.a == size) and group.t0[0] >= command.t0 and
                    int((group.c & 65535).sum()) == command.tid2):
                matches.append(index)
        if len(matches) == 1:
            candidates.append(matches[0])
    chosen = [batches[i] for i, count in Counter(candidates).items() if count == 1]
    require(chosen and all(np.all(g.t3 >= g.t2) and np.all(g.t2 > 0) for g in chosen), '缺少有效的绘制计时')
    times = [int((g.t3 - g.t2).sum()) for g in chosen]
    return dict(commands=len(commands), matched=len(chosen), unmatched=len(commands) - len(chosen),
                pass_counts=dict(sorted(Counter(str(len(g)) for g in chosen).items())),
                mean_gpu_us=round(sum(times) / len(times), 3), p99_gpu_us=round(float(np.percentile(times, 99)), 3))


def bands(path):
    with Image.open(small(path)) as image:
        require(image.size == (800, 1280), '进程页截图分辨率异常')
        pixels = np.array(image.convert('RGB'))[120:1198, 24:776]
    background = (pixels == (9, 13, 22)).all(axis=(1, 2))
    edges = np.flatnonzero(np.diff(np.r_[False, background, False])) + 120
    return [[a, b - 1] for a, b in edges.reshape(-1, 2).tolist() if b - a >= 8]


def profile(folder, report, counters):
    frames, trace = UI['gpu_trace'](folder)
    require(trace['sha256'] == report['display']['sha256'], '追踪与实测报告不符')
    data = np.fromfile(small(folder / 'display.trace'), dtype=UI['RECORD']).view(np.recarray)
    recording, = folder.glob('*.elishperf')
    samples = [row['sample'] for row in lines(recording) if row['record'] == 'sample']
    result = {}
    for key, prefix, width, height in [('portrait', 'process', 1600, 2560), ('landscape', 'wide', 2560, 1600)]:
        gestures = [g for g in report['swipes']['gestures'] if g['name'].startswith(prefix)]
        require(len(gestures) == 6, '每个方向应有六次手势')
        inside = np.logical_or.reduce([(g['start_us'] <= frames.t0) & (frames.t0 <= g['end_us']) for g in gestures])
        commands = frames[inside]
        require(len(commands) == report['display'][key]['commands'], '手势合成命令数不符')
        result[key] = matched_passes(data, commands, width + (height << 16))
        result[key]['timing'] = timing(frames, gestures)
        result[key]['load'] = load(samples, gestures, report['recording']['pid'])
        if counters:
            transient = data[(data.type == 36) & np.isin(data.t1, commands.t0)]
            require(np.array_equal(np.sort(transient.t1), np.sort(commands.t0)) and
                    np.all((transient.a == 0) & (transient.b == 0) & (transient.c == 3) & (transient.d == 80)),
                    '临时颜色附件与命令不匹配')
            result[key]['temporary_attachments'] = len(transient)
            result[key]['continuous_counters'] = counter_deltas(data, gestures)
    result['background_bands_y'] = {name: bands(folder / name) for name in ('019.png', '023.png', '027.png')}
    return result


def verify():
    baseline = runpy.run_path(str(HERE / 'verify-ranking.py'))
    old = baseline['verify']()
    encode = DISPLAY['SESSION']['encoded']
    require(encode(old) == small(baseline['RESULT']).read_bytes(), 'UI47 基准复算不符')
    result = DISPLAY['check'](FOLDER, 'gfx-scene48', IMAGE, LEDGER, 109)
    require(result['gate']['kernel_sha256'] == old['gate']['kernel_sha256'], '对照内核不一致')
    late = DISPLAY['check'](LATE, 'gfx-scene48', IMAGE, LATE_LEDGER, 109)
    profiles = dict(ui47=profile(baseline['FOLDER'], old, False), ui48=profile(FOLDER, result, True),
                    ui48_late=profile(LATE, late, True))
    delay = (profiles['ui48_late']['portrait']['load']['first_gesture_offset_us'] -
             profiles['ui48']['portrait']['load']['first_gesture_offset_us'])
    require(85000000 < delay < 95000000, '延后滑动的时间差不符')
    result.update(profiles=profiles, first_gesture_delay_us=delay, late=late)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    report = verify()
    payload = DISPLAY['SESSION']['encoded'](report)
    if args.write:
        require(not RESULT.is_symlink(), '输出路径异常')
        RESULT.write_bytes(payload)
    require(small(RESULT).read_bytes() == payload, '渲染过程实测结果与复算不符')
    print(RESULT.name, UI['digest'](RESULT))

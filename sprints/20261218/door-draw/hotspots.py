import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
import sys

PROFILE = Path(__file__).resolve().parents[2] / '20261217/door-profile'
sys.path.insert(0, str(PROFILE))
import measure

draw_report = runpy.run_path(str(PROFILE / 'draw-times.py'))['report']
frame_samples = runpy.run_path(str(PROFILE / 'pass-timing.py'))['frame_samples']
host_cost = runpy.run_path(str(PROFILE / 'host-cost.py'))['analyze']
TARGETS = ((9, 819, 512, (54, 55)), (26, 2560, 1600, (10,)),
           (13, 1638, 1024, (14,)), (4, 1638, 1024, (68,)))
HOT = (4, 9, 13)


def draw_groups(slices):
    measure.require([item['slot'] for item in slices] == list(range(12)), '需要三组完整绘制采样')
    groups = defaultdict(list)
    for item in slices:
        step, width, height, counts = TARGETS[item['slot'] % 4]
        capture = item['capture']
        measure.require((capture['width'], capture['height']) == (width, height) and item['count'] in counts,
                        '绘制布局变化')
        if item['step']:
            measure.require(item['step']['samples'] == (4 if step == 9 else 1), '采样数变化')
        measure.require(item['us'] > 0 and all(row['program']['early'] == 0 for row in item['shaders']),
                        '计时无效或启用了提前前导')
        groups[step].append(item)
    result = {}
    for step, samples in sorted(groups.items()):
        programs = defaultdict(list)
        for sample in samples:
            for rank, row in enumerate(sample['shaders'], 1):
                programs[row['hash'], row['flags']].append((sample, rank, row))
        ranked = []
        for (shader, flags), entries in programs.items():
            if len(entries) != len(samples):
                continue
            first = entries[0][2]
            static = ('fs', 'regs', 'tex', 'sy', 'ss')
            detail = ('preamble', 'nops', 'group', 'waves')
            measure.require(all(all(row[key] == first[key] for key in static) and
                                all(row['program'][key] == first['program'][key] for key in detail)
                                for _, _, row in entries), '同一程序统计变化')
            ranked.append(dict(shader=shader, flags=flags, ranks=[rank for _, rank, _ in entries],
                               draw_indices=[row['draws'] for _, _, row in entries],
                               vertices=[row['vertices'] for _, _, row in entries],
                               us=measure.median(row['us'] for _, _, row in entries),
                               share_pct=measure.median(100 * row['us'] / sample['us'] for sample, _, row in entries),
                               **{key: first[key] for key in static},
                               **{key: first['program'][key] for key in detail}))
        result[step] = dict(slots=[sample['slot'] for sample in samples],
                            draw_us=measure.median(sample['us'] for sample in samples),
                            pass_us=measure.median(sample['capture']['ns'] / 1000 for sample in samples),
                            recurring=sorted(ranked, key=lambda row: -row['us'])[:3])
    return result


def gpu_budget(frames, meters, excluded):
    stats = defaultdict(list)
    for frame in frames:
        if any(step['seq'] in excluded for step in frame):
            continue
        span = frame[-1]['end'] - frame[0]['begin']
        durations = [step['end'] - step['begin'] for step in frame]
        hotspots = sum(durations[index - 1] for index in HOT)
        binning = 0
        for index in HOT:
            step = frame[index - 1]
            duration = durations[index - 1]
            bin_us = meters[step['seq']]['binUs']
            measure.require(step['mode'] == 0 and 0 < bin_us < duration, '缺少有效分箱末端时间戳')
            binning += bin_us
            stats[f'pass_{index}_us'].append(duration)
            stats[f'after_bin_{index}_us'].append(duration - bin_us)
        stats['span_us'].append(span)
        stats['gaps_us'].append(span - sum(durations))
        stats['hot_us'].append(hotspots)
        stats['after_bin_us'].append(hotspots - binning)
        stats['rest_us'].append(span - hotspots)
        stats['without_largest_us'].append(span - max(durations))
        stats['required_after_bin_cut_pct'].append(100 * (span - 1e6 / 60) / (hotspots - binning))
    measure.require(stats['span_us'], '没有排除计数器和绘制探针后的完整帧')
    return dict(complete=len(frames), clean=len(stats['span_us']),
                medians={key: measure.median(values) for key, values in stats.items()})


def match_programs(control, experiment):
    result = {}
    for step, samples in control.items():
        matches = []
        unmatched = []
        for before in samples['recurring']:
            candidates = [row for row in experiment[step]['recurring']
                          if all(before[key] == row[key] for key in ('flags', 'draw_indices', 'vertices'))]
            if len(candidates) != 1:
                unmatched.append([before['shader'], before['flags']])
                continue
            after, = candidates
            matches.append(dict(control=before['shader'], experiment=after['shader'], flags=before['flags'],
                                delta={key: round(after[key] - before[key], 3)
                                       for key in ('us', 'fs', 'preamble', 'regs', 'group', 'waves')}))
        result[step] = dict(matched=matches, unmatched_control=unmatched)
    return result


def analyze(name):
    data = draw_report(name)
    measure.require(not data['interrupted'], '只处理完整开门窗口')
    folder = measure.RUNS / name
    events = measure.read(folder / 'door-state/profile.json')
    frames, meters, counters = frame_samples(events, *data['window_us'])
    probes = {sample['seq'] for sample in data['slices']}
    host = host_cost(folder, 'door-window.json', 'door-state')
    measure.require(host['profile_sha256'] == measure.read(folder / 'result.json')['files']['door-state/profile.json'],
                    '编码与分块诊断来源不一致')
    return dict(run=name, profile_sha256=host['profile_sha256'], pid=host['pid'],
                gpu=gpu_budget(frames, meters, counters | probes), draws=draw_groups(data['slices']),
                host_frames=host['frames'], host_methods=host['methods'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=measure.root)
    parser.add_argument('--compare', action='store_true', help='按三次采样的绘制位置、状态和顶点总数对齐前两场')
    parser.add_argument('runs', nargs='+')
    args = parser.parse_args()
    if args.compare and not (len(args.runs) == len(set(args.runs)) == 2):
        parser.error('--compare 需要两个不同的场次，先对照后实验')
    measure.root = args.root.resolve(strict=True)
    measure.RUNS = measure.root / '.local/gfx-hil'
    runs = [analyze(name) for name in args.runs]
    if args.compare:
        output = dict(control=args.runs[0], experiment=args.runs[1],
                      programs=match_programs(runs[0]['draws'], runs[1]['draws']))
    else:
        output = runs
    print(json.dumps(output, ensure_ascii=False, indent=2))

import argparse
import csv
import json
import math
import os
import statistics
import tempfile
from collections import Counter, defaultdict
from contextlib import nullcontext
from pathlib import Path

from verify import verify


def distribution(values, *, pacing=False):
    if not values:
        return None
    cuts = statistics.quantiles(values, n=100, method='inclusive') if len(values) > 1 else values * 99
    result = dict(count=len(values), mean=round(statistics.fmean(values), 3),
                  median=statistics.median(values), p99=round(cuts[98], 3), maximum=max(values))
    if pacing:
        result.update(p01=round(cuts[0], 3), p95=round(cuts[94], 3))
    return result


def split(previous, sample):
    if previous is None or sample.get('frame_break') or sample.get('gap_us'):
        return True
    if sample['seq'] != previous['seq'] + 1:
        return True
    if any(sample.get(key) != previous.get(key) for key in ('pid', 'bundle', 'process', 'fps_source', 'hz')):
        return True
    elapsed = sample['t_us'] - previous['t_us']
    return elapsed <= 0 or elapsed > max(1_000_000, 2 * sample.get('span_us', 0))


def frame_streams(sample, selected):
    for source in ('app', 'screen', 'compositor'):
        primary = sample.get('fps_source') == source
        if selected == 'primary' and not primary:
            continue
        if selected not in (None, 'primary', source):
            continue
        pairs = sample.get(source + '_frames')
        if primary:
            yield source, sample.get('frames') if pairs is None else pairs
        elif pairs or (pairs == [] and sample.get(source + '_sequence')):
            yield source, pairs


def sample_windows(stream, origin, source):
    previous = None
    previous_streams = {}
    previous_time = origin
    boundaries = {}
    for record in map(json.loads, stream):
        if record['record'] == 'break':
            previous = None
            previous_streams = {}
            continue
        if record['record'] != 'sample':
            continue
        sample = record['sample']
        streams = dict(frame_streams(sample, source))
        starts = split(previous, sample)
        start = max(origin, previous_time, sample['t_us'] - sample.get('span_us', 0))
        windows = {}
        selected_source = sample.get('fps_source') if source in (None, 'primary') else source
        segment_start = starts
        for key, pairs in streams.items():
            reset = starts or key not in previous_streams or sample.get(key + '_overrun')
            if reset:
                boundaries[key] = start
                if key == selected_source:
                    segment_start = True
            after_empty = not reset and previous_streams[key] == []
            windows[key] = (pairs or [], boundaries[key], after_empty, reset)
        yield previous, sample, windows, segment_start
        previous, previous_streams, previous_time = sample, streams, sample['t_us']


def recovered(previous, source, left, stamp):
    if source == 'app' and previous.get('present'):
        return False
    span = previous.get('span_us', 0)
    return span > 0 and left <= previous['t_us'] - span and previous['t_us'] < stamp


def gpu_load(previous, sample):
    if 'gpu_pct' in sample or previous is None or sample.get('gap_us'):
        return sample.get('gpu_pct')
    span = sample.get('span_us', 0)
    if not 0 < span < 1_000_000 or sample['t_us'] - previous['t_us'] != span or sample['seq'] != previous['seq'] + 1:
        return None
    if 'busy_ticks' not in sample or 'busy_ticks' not in previous:
        return None
    busy = (sample['busy_ticks'] - previous['busy_ticks']) / 19.2
    if 0 <= busy <= span + min(4, span / 10_000):
        return min(100.0, busy * 100 / span)
    return None


def cycles_reason(previous, sample):
    if 'cycles_reason' in sample:
        return sample['cycles_reason']
    if not sample.get('pid'):
        return 'no_pid'
    for key in ('thread_list_errno', 'task_errno', 'threads_truncated', 'io_return'):
        if key in sample:
            return key
    if (previous is None or sample.get('gap_us') or sample['seq'] != previous['seq'] + 1
            or previous.get('pid') != sample['pid'] or previous.get('bundle') != sample.get('bundle')
            or not 0 < sample.get('span_us', 0) < 1_000_000):
        return 'baseline'
    threads = sample.get('threads', [])
    if not previous.get('threads') or not threads:
        return 'unknown'
    before = previous['threads']
    if len(threads) != len(before) or {t.get('tid') for t in threads} != {t.get('tid') for t in before}:
        return 'threads_changed'
    if sample.get('pmu_thread_count', len(threads)) < len(threads):
        return 'pmu_incomplete'
    return 'unknown'


def missed_periods(duration, rate):
    periods = duration * rate
    return int((periods + 500_000) // 1_000_000 - 1) if periods > 1_500_000 else 0


class FrameStats:
    def __init__(self):
        self.intervals = []
        self.jitter = []
        self.changes_2x = self.repeated_2x = 0
        self.previous_change = False
        self.rated = self.slow = self.missed = 0
        self.target_slow = self.target_missed = 0
        self.recoveries = self.recovery_us = 0

    def add(self, duration, hz, target_fps, recovery, adjacent):
        changed = False
        if adjacent:
            previous = self.intervals[-1]
            self.jitter.append(abs(duration - previous))
            changed = max(duration, previous) >= 2 * min(duration, previous)
            self.changes_2x += changed
            self.repeated_2x += changed and self.previous_change
        self.previous_change = changed
        self.intervals.append(duration)
        if recovery:
            self.recoveries += 1
            self.recovery_us += duration
        lost = target_lost = None
        if hz and 0 < hz <= 10_000:
            self.rated += 1
            lost = missed_periods(duration, hz)
            self.slow += lost > 0
            self.missed += lost
        if target_fps:
            target_lost = missed_periods(duration, target_fps)
            self.target_slow += target_lost > 0
            self.target_missed += target_lost
        return lost, target_lost

    def report(self, target_fps):
        count, duration = len(self.intervals), sum(self.intervals)
        group = dict(interval_us=distribution(self.intervals, pacing=True), fps=math.floor(count * 1e9 / duration + 0.5) / 1000,
                     jitter_us=distribution(self.jitter, pacing=True), changes_2x=self.changes_2x, repeated_2x=self.repeated_2x,
                     intervals=count, duration_us=duration, rated_intervals=self.rated,
                     recovery_intervals=self.recoveries, recovery_us=self.recovery_us)
        for limit in (33_333, 50_000, 100_000):
            group[f'over_{limit}_us'] = sum(interval > limit for interval in self.intervals)
        if self.rated:
            group.update(slow_frames=self.slow, missed_refreshes=self.missed)
        if target_fps:
            group['target'] = dict(fps=target_fps, source='user', rated_intervals=count,
                                   slow_frames=self.target_slow, missed_frames=self.target_missed)
        return group


def analyze(path, bundle, start, end, csv_file, *, pid=None, source=None, target_fps=None):
    measurements = defaultdict(list)
    stats = defaultdict(FrameStats)
    previous_ends = {}
    cycles_missing = Counter()
    gpu_adjusted = segments = 0
    coverage = Counter()
    loads = defaultdict(Counter)
    scalar_keys = ('pid', 'cpu_pct', 'app_cpu_pct', 'cycles', 'gpu_pct', 'gpu_mhz', 'temp_c', 'rss_mb')
    if csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(['seconds', 'bundle', 'source', 'dt_us', 'hz', 'missed', 'sample_seq', 'sample_span_us',
                         'gpu_us', 'queue_us', 'draws', *scalar_keys, 'cores_json', 'threads_json',
                         'recovery', 'target_fps', 'target_missed', 'cycles_reason', 'gpu_pct_adjusted'])
    with path.open('rb') as stream:
        origin = json.loads(next(stream))['session']['started_us']
        first = origin + round(start * 1e6)
        last = origin + round(end * 1e6) if end is not None else math.inf
        for prior, sample, windows, segment_start in sample_windows(stream, origin, source):
            target = sample.get('bundle')
            if bundle is not None and (target or '') != bundle:
                continue
            if pid is not None and sample.get('pid', 0) != pid:
                continue
            if source and source != 'primary' and not windows:
                continue
            reason = cycles_reason(prior, sample) if 'cycles' not in sample else None
            gpu = gpu_load(prior, sample)
            adjusted = bool(sample.get('gpu_pct_adjusted') or ('gpu_pct' not in sample and gpu is not None))
            if first <= sample['t_us'] < last:
                if segment_start or not segments:
                    segments += 1
                coverage[target or '(前台未知)'] += 1
                if reason:
                    cycles_missing[reason] += 1
                gpu_adjusted += adjusted
                for k in scalar_keys[1:]:
                    value = gpu if k == 'gpu_pct' else sample.get(k)
                    if value is not None:
                        measurements[k].append(value)
                for core in sample.get('cores', []):
                    if 'mhz' in core:
                        measurements[f"cpu{core['id']}_mhz"].append(core['mhz'])
                for thread in sample.get('threads', []):
                    if 'tid' in thread and 'cpu_us' in thread:
                        key = (sample.get('pid'), thread['tid'])
                        loads[key]['cpu_us'] += thread['cpu_us']
                        if 'cycles' in thread:
                            loads[key]['cycles'] += thread['cycles']
            present = {item['t_us']: item for item in sample.get('present', [])}
            for stamp, item in present.items():
                if first <= stamp < last:
                    for k in ('gpu_us', 'queue_us', 'draws'):
                        if k in item:
                            measurements[k].append(item[k])
            hz = sample.get('hz')
            for key, (pairs, boundary, after_empty, reset) in windows.items():
                if reset or not pairs:
                    previous_ends.pop(key, None)
                for stamp, duration in pairs:
                    left = stamp - duration
                    if not max(first, boundary) <= left < stamp < last or stamp > sample['t_us']:
                        previous_ends.pop(key, None)
                        continue
                    recovery = after_empty and recovered(prior, key, left, stamp)
                    adjacent = not recovery and previous_ends.get(key) == left
                    previous_ends[key] = None if recovery else stamp
                    lost, target_lost = stats[key].add(duration, hz, target_fps, recovery, adjacent)
                    if csv_file and (lost or target_lost):
                        timing = present.get(stamp, {}) if key == 'app' else {}
                        writer.writerow([(stamp - origin) / 1e6, target, key, duration, hz, lost, sample['seq'],
                                         sample.get('span_us'), *(timing.get(k) for k in ('gpu_us', 'queue_us', 'draws')),
                                         *(gpu if k == 'gpu_pct' else sample.get(k) for k in scalar_keys),
                                         json.dumps(sample.get('cores'), ensure_ascii=False),
                                         json.dumps(sample.get('threads'), ensure_ascii=False),
                                         recovery, target_fps, target_lost, reason, adjusted])
    if not coverage and not stats:
        raise ValueError('指定范围内没有样本')
    frames = {key: group.report(target_fps) for key, group in stats.items()}
    threads = sorted(loads.items(), key=lambda pair: pair[1]['cpu_us'], reverse=True)
    selection = dict(source=source or 'all')
    if bundle is not None:
        selection['bundle'] = bundle
    if pid is not None:
        selection['pid'] = pid
    if target_fps:
        selection.update(target_fps=target_fps, target_fps_source='user')
    return dict(start_us=first, end_us=last if end is not None else None, samples=coverage, frames=frames,
                selection=selection, selected_samples=sum(coverage.values()), segments=segments,
                cycles_missing=cycles_missing, gpu_pct_adjusted=gpu_adjusted,
                metrics={name: distribution(values) for name, values in measurements.items()},
                busiest_threads=[dict(pid=pid, tid=tid, **values) for (pid, tid), values in threads[:10]])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='校验单文件录制并分析帧时间、处理器和线程数据')
    parser.add_argument('recording', type=Path)
    parser.add_argument('--bundle', help='按应用标识筛选')
    parser.add_argument('--pid', type=int, help='按前台进程筛选，0 表示前台 PID 不可用')
    parser.add_argument('--source', choices=('primary', 'app', 'screen', 'compositor'),
                        help='选择录制主来源、应用完成、屏幕呈现或合成完成。省略时分别统计所有来源')
    parser.add_argument('--target-fps', type=int, help='用户指定的目标帧率，单独计算目标慢帧')
    parser.add_argument('--start', type=float, default=0, help='录制开始后的秒数')
    parser.add_argument('--end', type=float, help='录制开始后的结束秒数')
    parser.add_argument('--slow-frames', type=Path, help='将慢帧及所在采样区间的指标写入新 CSV 文件')
    args = parser.parse_args()
    if args.pid is not None and args.pid < 0:
        parser.error('PID 应为非负整数')
    if args.target_fps is not None and not 1 <= args.target_fps <= 1000:
        parser.error('目标帧率应为 1 至 1000 的整数')
    if not math.isfinite(args.start) or args.start < 0:
        parser.error('开始时间应为非负秒数')
    if args.end is not None and (not math.isfinite(args.end) or args.end <= args.start):
        parser.error('结束时间必须晚于开始时间')
    integrity = verify(args.recording)
    destination = args.slow_frames
    export = tempfile.NamedTemporaryFile(mode='w', dir=destination.parent, newline='', encoding='utf-8') if destination else nullcontext()
    with export as output:
        report = analyze(args.recording, args.bundle, args.start, args.end, output,
                         pid=args.pid, source=args.source, target_fps=args.target_fps)
        if output:
            output.flush()
            os.link(output.name, destination)
    print(json.dumps(dict(recording=integrity, **report), ensure_ascii=False, indent=2, allow_nan=False))

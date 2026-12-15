import argparse
import csv
import json
import math
import os
import statistics
import tempfile
from collections import Counter, defaultdict, deque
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


def timing_gap(previous, sample):
    span = sample.get('span_us', 0)
    if sample.get('gap_us') or span >= 1_000_000:
        return True
    return previous is not None and (span <= 0 or sample['t_us'] - previous['t_us'] != span
                                     or sample['seq'] != previous['seq'] + 1)


def gpu_load(previous, sample):
    if 'gpu_pct' in sample or previous is None or timing_gap(previous, sample):
        return sample.get('gpu_pct')
    span = sample['span_us']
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


def counter_deltas(previous, current, fields):
    delta = {k: current[k] - previous[k] for k in fields if k in previous and k in current}
    return {} if any(value < 0 for value in delta.values()) else delta


def touch_frames(matches):
    frames = {}
    for key, pairs in matches.items():
        intervals, remaining = zip(*pairs)
        frames[key] = dict(interval_us=distribution(intervals, pacing=True),
                           to_frame_end_us=distribution(remaining, pacing=True))
    return frames


class TouchStats:
    movement_sources = ('irq', 'controller', 'injected')
    injected_bit = 1 << (12 - 1)
    counters = ('reports', 'forced_releases', 'irq_gaps', 'read_errors', 'firmware_resets', 'overflows', 'hid_errors',
                'idle_read_errors', 'signal_read_errors', 'retries', 'recovered_reads', 'bad_reports', 'out_of_range',
                'limit_clamps', 'reenters', 'continuous_reenters', 'coalesced_moves', 'injected_reports')

    def __init__(self):
        self.samples = self.changes = self.max_active = 0
        self.deltas = Counter()
        self.sources = defaultdict(Counter)
        self.previous = {}
        self.last_move = {}
        self.released = defaultdict(dict)
        self.retouch_gaps = defaultdict(list)
        self.move_intervals = defaultdict(list)
        self.delays = defaultdict(list)
        self.pending = defaultdict(deque)
        self.matches = defaultdict(lambda: defaultdict(list))

    def add_report(self, event):
        source = event.get('source')
        if source not in self.movement_sources and source != 'release':
            source = 'unknown'
        stamp, active, began = event['t_us'], event['active'], event['began']
        # 调试触点 12 独立于控制器的十个触点。旧录制中的调试触点共用控制器编号。
        injected = source == 'injected' and (active & self.injected_bit or 'injected' in self.previous)
        channel = 'injected' if injected else 'panel'
        mask = self.injected_bit if injected else ~self.injected_bit
        active &= mask
        began &= mask
        if source != 'injected' and not (event['active'] & self.injected_bit):
            other = self.previous.get('injected')
            if other and other['active']:
                self.sources['injected']['lifts'] += 1
                self.previous.pop('injected')
        previous = self.previous.get(channel)
        released = self.released[channel]
        if not previous or previous.get('source') != event.get('source') or previous['t_us'] >= stamp:
            released.clear()
            self.last_move.pop(channel, None)
            previous = None
        before = previous['active'] if previous else 0
        self.previous[channel] = dict(event, active=active)
        counts = self.sources[source]
        counts['reports'] += 1
        counts['began'] += began.bit_count()
        counts['restarts'] += (before & began).bit_count()
        counts['max_active'] = max(counts['max_active'], active.bit_count())
        if 'edge' in event:
            counts['edge_contacts'] += (event['edge'] & began).bit_count()
        if source == 'injected' and 'inject_to_hid_us' in event:
            self.delays[source].append(event['inject_to_hid_us'])
        if (source == 'irq' or 'source' not in event) and 'irq_to_hid_us' in event:
            self.delays[source].append(event['irq_to_hid_us'])

        moving = source in self.movement_sources and active and active == before and not began
        if moving:
            counts['move_reports'] += 1
            if self.last_move.get(channel) is not None:
                self.move_intervals[source].append(stamp - self.last_move[channel])
        self.last_move[channel] = stamp if moving else None
        lifted = before & ~active
        counts['lifts'] += lifted.bit_count()
        for slot in range((lifted | began).bit_length()):
            if lifted & (1 << slot):
                released[slot] = stamp
            if began & (1 << slot) and slot in released:
                self.retouch_gaps[source].append(stamp - released.pop(slot))
        return stamp, source

    def add(self, previous, sample, windows, first, last):
        touch = sample.get('touch')
        before = previous.get('touch') if previous and previous['t_us'] >= first else None
        changes = touch.get('changes', []) if touch else []
        delta = {}
        if touch and before and not touch.get('discontinuity'):
            added = touch['sequence'] - before['sequence']
            if 0 <= added < len(changes):
                changes = changes[len(changes) - added:]
            if added == len(changes) + touch.get('overrun', 0):
                delta = counter_deltas(before, touch, self.counters)
        if not delta or delta.get('firmware_resets') or touch.get('overrun'):
            self.pending.clear()
            self.previous.clear()
        if not touch:
            return
        now = sample['t_us']
        if first <= now < last:
            self.samples += 1
            self.max_active = max(self.max_active, touch['active'].bit_count())
            self.deltas.update(delta)
        stamps = []
        for event in changes:
            stamp = event['t_us']
            if not first <= stamp < last or stamp > now:
                continue
            stamps.append(self.add_report(event))
            self.changes += 1
            self.max_active = max(self.max_active, event['active'].bit_count())
        for key, (_, _, _, reset) in windows.items():
            if reset:
                self.pending[key].clear()
            self.pending[key].extend(stamps)

    def frame(self, key, left, stamp):
        pending = self.pending[key]
        while pending and pending[0][0] <= stamp:
            event, source = pending.popleft()
            if left < event:
                self.matches[source][key].append((stamp - left, stamp - event))

    def report(self):
        groups = {}
        matches = defaultdict(list)
        gaps = []
        delay_keys = {'irq': 'irq_to_hid_us', 'injected': 'inject_to_hid_us', 'unknown': 'reported_to_hid_us'}
        for source, counts in self.sources.items():
            retouches = self.retouch_gaps[source]
            gaps.extend(retouches)
            for key, pairs in self.matches[source].items():
                matches[key].extend(pairs)
            initial = counts['began'] - counts['restarts'] - len(retouches)
            group = dict(counts, initial_contacts=initial, retouches=len(retouches),
                         retouch_gap_us=distribution(retouches, pacing=True),
                         frames=touch_frames(self.matches[source]))
            if source in self.movement_sources:
                group.update(move_reports=counts['move_reports'],
                             move_interval_us=distribution(self.move_intervals[source], pacing=True))
            if source in delay_keys:
                group[delay_keys[source]] = distribution(self.delays[source], pacing=True)
            groups[source] = group
        return dict(samples=self.samples, changes=self.changes, max_active=self.max_active, by_source=groups,
                    lifts=sum(c['lifts'] for c in groups.values()),
                    initial_contacts=sum(c['initial_contacts'] for c in groups.values()),
                    began=sum(c['began'] for c in self.sources.values()),
                    restarts=sum(c['restarts'] for c in self.sources.values()), retouches=len(gaps),
                    deltas=self.deltas, frames=touch_frames(matches), retouch_gap_us=distribution(gaps, pacing=True),
                    irq_to_hid_us=groups.get('irq', {}).get('irq_to_hid_us'))


class AudioStats:
    def __init__(self):
        self.samples = 0
        self.previous = None
        self.deltas = Counter()
        self.timing = []

    def add(self, sample, reset, time_gap, first, last):
        previous, self.previous = self.previous, None
        audio = sample.get('audio')
        if not audio or not first <= audio['t_us'] < last or audio['t_us'] > sample['t_us']:
            return
        self.samples += 1
        write = audio.get('write_us')
        if (time_gap or not audio['state'] & 1 or audio['rate'] <= 0 or type(write) is not int or write <= 0
                or not 0 <= audio['t_us'] - write <= 100_000):
            return
        if not reset and previous and previous['rate'] == audio['rate']:
            if previous['t_us'] >= audio['t_us'] or previous['timeline'] > audio['timeline']:
                return
            self.deltas.update(counter_deltas(previous, audio, ('sent', 'returned', 'errors', 'late', 'resyncs', 'holes')))
        self.previous = audio
        self.timing.append(audio)

    def report(self):
        result = dict(samples=self.samples, timing_samples=len(self.timing), deltas=self.deltas)
        for left, right in (('written', 'timeline'), ('taken', 'timeline'), ('written', 'taken')):
            values = [(a[left] - a[right]) * 1000 / a['rate'] for a in self.timing]
            result[f'{left}_minus_{right}_ms'] = distribution(values, pacing=True)
        return result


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
    touch, audio = TouchStats(), AudioStats()
    previous_ends = {}
    cycles_missing = Counter()
    gpu_adjusted = segments = 0
    coverage = Counter()
    loads = defaultdict(Counter)
    scalar_keys = ('pid', 'cpu_pct', 'app_cpu_pct', 'cycles', 'gpu_pct', 'gpu_mhz', 'temp_c', 'rss_mb',
                   'net_rx_bps', 'net_tx_bps', 'app_disk_read_bps', 'app_disk_write_bps',
                   'instructions', 'app_rusage_cycles', 'app_ipc')
    if csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(['seconds', 'bundle', 'source', 'dt_us', 'hz', 'missed', 'sample_seq', 'sample_span_us',
                         'gpu_us', 'queue_us', 'draws', *scalar_keys, 'cores_json', 'threads_json',
                         'recovery', 'target_fps', 'target_missed', 'cycles_reason', 'gpu_pct_adjusted',
                         'cpu_ranking_json'])
    with path.open('rb') as stream:
        origin = json.loads(next(stream))['session']['started_us']
        first = origin + round(start * 1e6)
        last = origin + round(end * 1e6) if end is not None else math.inf
        previous_selected = None
        for prior, sample, windows, segment_start in sample_windows(stream, origin, source):
            target = sample.get('bundle')
            if bundle is not None and (target or '') != bundle:
                continue
            if pid is not None and sample.get('pid', 0) != pid:
                continue
            if source and source != 'primary' and not windows:
                continue
            time_gap = timing_gap(prior, sample)
            # 触摸序列属于整台设备，帧关联仍按各来源的分段清除。
            touch.add(prior if prior is previous_selected and not time_gap else None, sample, windows, first, last)
            previous_selected = sample
            audio.add(sample, segment_start, time_gap, first, last)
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
                    if touch.pending.get(key):
                        touch.frame(key, left, stamp)
                    if csv_file and (lost or target_lost):
                        timing = present.get(stamp, {}) if key == 'app' else {}
                        writer.writerow([(stamp - origin) / 1e6, target, key, duration, hz, lost, sample['seq'],
                                         sample.get('span_us'), *(timing.get(k) for k in ('gpu_us', 'queue_us', 'draws')),
                                         *(gpu if k == 'gpu_pct' else sample.get(k) for k in scalar_keys),
                                         json.dumps(sample.get('cores'), ensure_ascii=False),
                                         json.dumps(sample.get('threads'), ensure_ascii=False),
                                         recovery, target_fps, target_lost, reason, adjusted,
                                         json.dumps(sample['cpu_ranking'], ensure_ascii=False) if 'cpu_ranking' in sample else ''])
    extra = {}
    if touch.samples or touch.changes:
        extra['touch'] = touch.report()
    if audio.samples:
        extra['audio'] = audio.report()
    if not coverage and not stats and not extra:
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
                busiest_threads=[dict(pid=pid, tid=tid, **values) for (pid, tid), values in threads[:10]], **extra)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='校验单文件录制并分析帧时间、触控、音频、处理器和线程数据')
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

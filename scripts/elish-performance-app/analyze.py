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


def distribution(values):
    if not values:
        return None
    p99 = statistics.quantiles(values, n=100, method='inclusive')[98] if len(values) > 1 else values[0]
    return dict(count=len(values), mean=round(statistics.fmean(values), 3),
                median=statistics.median(values), p99=round(p99, 3), maximum=max(values))


def analyze(path, bundle, start, end, csv_file):
    measurements = defaultdict(list)
    intervals = defaultdict(list)
    jank = Counter()
    missed = Counter()
    rated = Counter()
    coverage = Counter()
    loads = defaultdict(Counter)
    scalar_keys = ('pid', 'cpu_pct', 'app_cpu_pct', 'cycles', 'gpu_pct', 'gpu_mhz', 'temp_c', 'rss_mb')
    if csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(['seconds', 'bundle', 'source', 'dt_us', 'hz', 'missed', 'sample_seq', 'sample_span_us',
                         'gpu_us', 'queue_us', 'draws', *scalar_keys, 'cores_json', 'threads_json'])
    with path.open('rb') as stream:
        origin = json.loads(next(stream))['session']['started_us']
        first = origin + round(start * 1e6)
        last = origin + round(end * 1e6) if end is not None else math.inf
        for line in stream:
            record = json.loads(line)
            if record['record'] != 'sample':
                continue
            sample = record['sample']
            target = sample.get('bundle')
            if bundle and target != bundle:
                continue
            if first <= sample['t_us'] < last:
                coverage[target or '(前台未知)'] += 1
                for k in scalar_keys[1:]:
                    if k in sample:
                        measurements[k].append(sample[k])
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
            sources = {key: sample[key + '_frames'] for key in ('app', 'screen') if key + '_frames' in sample}
            if 'fps_source' in sample:
                sources.setdefault(sample['fps_source'], sample.get('frames', []))
            for source, frames in sources.items():
                for stamp, duration in frames:
                    if duration <= 0 or not first <= stamp - duration < stamp < last:
                        continue
                    intervals[source].append(duration)
                    if not hz:
                        continue
                    rated[source] += 1
                    if duration * hz <= 1_500_000:
                        continue
                    lost = (duration * hz + 500_000) // 1_000_000 - 1
                    jank[source] += 1
                    missed[source] += lost
                    if csv_file:
                        timing = present.get(stamp, {}) if source == 'app' else {}
                        writer.writerow([(stamp - origin) / 1e6, target, source, duration, hz, lost, sample['seq'],
                                         sample.get('span_us'), *(timing.get(k) for k in ('gpu_us', 'queue_us', 'draws')),
                                         *(sample.get(k) for k in scalar_keys),
                                         json.dumps(sample.get('cores'), ensure_ascii=False),
                                         json.dumps(sample.get('threads'), ensure_ascii=False)])
    if not coverage and not intervals:
        raise ValueError('指定范围内没有样本')
    frames = {}
    for key, values in intervals.items():
        group = dict(interval_us=distribution(values), fps=round(len(values) * 1e6 / sum(values), 3),
                     rated_intervals=rated[key])
        if rated[key]:
            group.update(slow_frames=jank[key], missed_refreshes=missed[key])
        frames[key] = group
    threads = sorted(loads.items(), key=lambda pair: pair[1]['cpu_us'], reverse=True)
    return dict(start_us=first, end_us=last if end is not None else None, samples=coverage, frames=frames,
                metrics={name: distribution(values) for name, values in measurements.items()},
                busiest_threads=[dict(pid=pid, tid=tid, **values) for (pid, tid), values in threads[:10]])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='校验单文件录制并分析帧时间、处理器和线程数据')
    parser.add_argument('recording', type=Path)
    parser.add_argument('--bundle', help='按应用标识筛选')
    parser.add_argument('--start', type=float, default=0, help='录制开始后的秒数')
    parser.add_argument('--end', type=float, help='录制开始后的结束秒数')
    parser.add_argument('--slow-frames', type=Path, help='将慢帧及所在采样区间的指标写入新 CSV 文件')
    args = parser.parse_args()
    if not math.isfinite(args.start) or args.start < 0:
        parser.error('开始时间应为非负秒数')
    if args.end is not None and (not math.isfinite(args.end) or args.end <= args.start):
        parser.error('结束时间必须晚于开始时间')
    integrity = verify(args.recording)
    destination = args.slow_frames
    export = tempfile.NamedTemporaryFile(mode='w', dir=destination.parent, newline='', encoding='utf-8') if destination else nullcontext()
    with export as output:
        report = analyze(args.recording, args.bundle, args.start, args.end, output)
        if output:
            output.flush()
            os.link(output.name, destination)
    print(json.dumps(dict(recording=integrity, **report), ensure_ascii=False, indent=2, allow_nan=False))

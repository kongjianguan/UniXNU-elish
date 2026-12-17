import argparse
import bisect
import csv
import hashlib
import heapq
import importlib.util
import json
import math
import re
import runpy
import statistics
import sys
from collections import Counter, defaultdict, deque
from datetime import datetime, time as clock_time, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PERF_APP = ROOT / 'scripts/elish-performance-app'
P2_DIR = ROOT / 'sprints/20261215/p2-display-120hz'
if str(PERF_APP) not in sys.path:
    sys.path.insert(0, str(PERF_APP))

import analyze as ep_analyze
from verify import verify as verify_recording


METRICS = runpy.run_path(str(ROOT / 'scripts/elish-run-metrics.py'))
parse_console_metrics = METRICS['measure']

ANALYSIS_SCHEMA = 'elish.performance.analysis.v1'
COMPARISON_SCHEMA = 'elish.performance.comparison.v1'
BATCH_SCHEMA = 'elish.performance.batch.v1'
SOURCE_NAMES = ('app', 'screen', 'compositor')
IMAGE_PATTERN = re.compile(r'([A-Za-z0-9_.-]+-debug-hil)\.img\s+([0-9a-f]{64})')


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def compact_number(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    number = round(float(value), 3)
    return 0.0 if number == 0 else number


def quantile_sorted(values, fraction):
    if len(values) == 1:
        return float(values[0])
    position = (len(values) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return float(values[low])
    weight = position - low
    return values[low] * (1 - weight) + values[high] * weight


def stats_block(values, unit=None):
    numbers = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    if not numbers:
        return None
    ordered = sorted(numbers)
    result = {
        'count': len(ordered),
        'mean': compact_number(statistics.fmean(ordered)),
        'min': compact_number(ordered[0]),
        'p50': compact_number(quantile_sorted(ordered, 0.5)),
        'p90': compact_number(quantile_sorted(ordered, 0.9)),
        'p95': compact_number(quantile_sorted(ordered, 0.95)),
        'p99': compact_number(quantile_sorted(ordered, 0.99)),
        'p999': compact_number(quantile_sorted(ordered, 0.999)),
        'max': compact_number(ordered[-1]),
    }
    if unit:
        result['unit'] = unit
    return result


def low_fps_block(intervals):
    ordered = sorted(float(value) for value in intervals if value is not None and value > 0)
    if not ordered:
        return None

    def group(fraction, label):
        count = max(1, math.ceil(len(ordered) * fraction))
        slowest = ordered[-count:]
        mean_us = statistics.fmean(slowest)
        return {
            'label': label,
            'slowest_interval_count': count,
            'mean_interval_us': compact_number(mean_us),
            'fps': compact_number(1e6 / mean_us) if mean_us else None,
        }

    return {
        'definition': '取最慢的 1% 与 0.1% 帧间隔子集，计算平均帧间隔并换算为 FPS；不足一帧时按一帧计',
        'one_percent': group(0.01, '1% Low'),
        'point_one_percent': group(0.001, '0.1% Low'),
    }


def percent(numerator, denominator):
    return compact_number(100 * numerator / denominator) if denominator else None


def load_p2_module():
    if importlib.util.find_spec('numpy') is None or importlib.util.find_spec('PIL') is None:
        return None, 'optional_dependencies_unavailable:numpy_or_PIL'
    if str(P2_DIR) not in sys.path:
        sys.path.insert(0, str(P2_DIR))
    import measure as p2_module
    return p2_module, None


def validate_selection_args(start, end, pid, target_fps):
    if pid is not None and pid < 0:
        raise ValueError('PID 应为非负整数')
    if target_fps is not None and not 1 <= target_fps <= 1000:
        raise ValueError('目标帧率应为 1 至 1000 的整数')
    if not math.isfinite(start) or start < 0:
        raise ValueError('开始时间应为非负秒数')
    if end is not None and (not math.isfinite(end) or end <= start):
        raise ValueError('结束时间必须晚于开始时间')


def recording_version(recording, version=None, context_dir=None):
    directory = Path(context_dir) if context_dir is not None else recording.parent
    info = {
        'label': version or directory.name,
    }
    sources = ['argument'] if version else ['directory_name']
    boot = directory / 'boot.log'
    if not boot.exists():
        info['source'] = '+'.join(sources)
        return info
    matches = list(IMAGE_PATTERN.finditer(boot.read_text(errors='replace')))
    if not matches:
        info['source'] = '+'.join(sources)
        return info
    tag, image_hash = matches[-1].groups()
    manifest_tag = tag[:-len('-debug-hil')] if tag.endswith('-debug-hil') else tag
    sources.append('boot_log')
    info.update(image_tag=manifest_tag, boot_image_tag=tag, image_sha256=image_hash)
    manifest = ROOT / '.local/images' / manifest_tag / f'{manifest_tag}.manifest.json'
    if manifest.exists():
        sources.append('manifest')
        data = json.loads(manifest.read_text())
        info['manifest_path'] = str(manifest)
        info['manifest_tag'] = data.get('tag')
        info['kernel_tag'] = data.get('kernel_tag')
        info['manifest_image_sha256'] = data.get('image_sha256')
        info['manifest_verified'] = data.get('image_sha256') == image_hash and data.get('tag') == manifest_tag
        game = data.get('game') or {}
        if game.get('version'):
            info['game_version'] = game['version']
        if game.get('identifier'):
            info['game_identifier'] = game['identifier']
        if data.get('baseline'):
            info['baseline_image'] = data['baseline']
        if data.get('kernel_sha256'):
            info['kernel_sha256'] = data['kernel_sha256']
    if not version:
        info['label'] = info.get('kernel_tag') or manifest_tag
    info['source'] = '+'.join(sources)
    return info


def context_paths(recording, context_dir=None, console=None, display_trace=None, scanout_csv=None, no_context=False):
    directory = Path(context_dir) if context_dir is not None else recording.parent
    paths = {}
    if console is not None:
        paths['console'] = Path(console)
    elif not no_context and (directory / 'console.log').exists():
        paths['console'] = directory / 'console.log'
    if display_trace is not None:
        paths['display_trace'] = Path(display_trace)
    elif not no_context and (directory / 'display.trace').exists():
        paths['display_trace'] = directory / 'display.trace'
    if scanout_csv is not None:
        paths['scanout_csv'] = Path(scanout_csv)
    elif not no_context:
        candidate = ROOT / '.local/gfx-work/p2-display' / recording.parent.name / 'scanout.csv'
        if candidate.exists():
            paths['scanout_csv'] = candidate
    return directory, paths


def compact_audio(audio):
    if not audio:
        return None
    keys = ('t_us', 'state', 'rate', 'period_frames', 'io_frames', 'lead_frames', 'write_us', 'written',
            'taken', 'timeline', 'sent', 'returned', 'errors', 'late', 'resyncs', 'holes')
    return {key: audio[key] for key in keys if key in audio}


def compact_threads(threads):
    rows = []
    for thread in threads:
        row = {key: thread[key] for key in ('tid', 'name', 'pct', 'cpu_us', 'cycles', 'state') if key in thread}
        rows.append(row)
    ranked = sorted(rows, key=lambda item: (item.get('pct', 0), item.get('cpu_us', 0), item.get('cycles', 0)),
                    reverse=True)
    states = Counter(str(row.get('state')) if row.get('state') is not None else 'unknown' for row in rows)
    return {
        'count': len(rows),
        'states': dict(sorted(states.items())),
        'top': ranked[:3],
        'top_pct': max((row.get('pct') for row in rows if row.get('pct') is not None), default=None),
        'cpu_us_sum': sum(row.get('cpu_us', 0) for row in rows if row.get('cpu_us') is not None),
    }


def compact_sample(sample, gpu_pct, gpu_derived, cycles_reason):
    keys = (
        'seq', 't_us', 'span_us', 'bundle', 'process', 'pid', 'foreground_source', 'pid_source',
        'orientation', 'hz', 'fps_source', 'cpu_pct', 'app_cpu_pct', 'cycles', 'instructions',
        'app_rusage_cycles', 'app_ipc', 'gpu_mhz', 'temp_c', 'battery_pct', 'battery_power_mw', 'power_mw',
        'battery_temp_c', 'battery_voltage_mv', 'battery_current_ma', 'battery_external', 'battery_charging',
        'rss_mb', 'footprint_bytes', 'physical_bytes', 'free_bytes', 'wired_bytes', 'file_backed_bytes',
        'speculative_bytes', 'purgeable_bytes', 'compressor_bytes', 'memory_pressure', 'page_bytes',
        'compressions', 'decompressions', 'pageins', 'pageouts', 'swapins', 'swapouts', 'net_rx_bps',
        'net_tx_bps', 'app_disk_read_bps', 'app_disk_write_bps', 'collector_cpu_pct', 'collector_us',
        'collector_peak_bytes', 'submit_count', 'submit_phases_ns', 'busy_ticks', 'gap_us', 'frame_break',
    )
    row = {key: sample.get(key) for key in keys if key in sample}
    row['gpu_pct'] = gpu_pct
    row['gpu_pct_reported'] = sample.get('gpu_pct')
    row['gpu_pct_derived'] = gpu_derived
    row['cycles_reason'] = sample.get('cycles_reason') if 'cycles' in sample else cycles_reason
    row['span_us'] = sample.get('span_us', 0)
    row['sample_start_us'] = row['t_us'] - row['span_us']
    row['cores'] = [
        {key: core[key] for key in ('id', 'pct', 'mhz', 'cycles') if key in core}
        for core in sample.get('cores', [])
    ]
    row['threads'] = compact_threads(sample.get('threads', []))
    if sample.get('cpu_ranking'):
        ranking = sample['cpu_ranking']
        row['cpu_ranking'] = {
            't_us': ranking.get('t_us'),
            'rows': [
                {key: entry[key] for key in ('name', 'pid', 'pct', 'resident', 'span_us') if key in entry}
                for entry in ranking.get('rows', [])
            ],
        }
    row['present'] = [
        {key: item[key] for key in ('t_us', 'flags', 'gpu_us', 'queue_us', 'draws') if key in item}
        for item in sample.get('present', [])
    ]
    row['audio'] = compact_audio(sample.get('audio'))
    return row


def raw_source_pairs(sample, source):
    pairs = sample.get(source + '_frames')
    if pairs is None and sample.get('fps_source') == source and 'frames' in sample:
        pairs = sample.get('frames')
    return pairs


def scan_recording(path, *, bundle, pid, source, target_fps, start, end):
    validate_selection_args(start, end, pid, target_fps)
    integrity = verify_recording(path)
    full_sha256 = file_digest(path)
    with path.open('rb') as stream:
        header = json.loads(next(stream))
    origin = header['session']['started_us']
    first = origin + round(start * 1e6)
    last = origin + round(end * 1e6) if end is not None else math.inf
    official = ep_analyze.analyze(path, bundle, start, end, None, pid=pid, source=source, target_fps=target_fps)

    stream_stats = {}
    history = defaultdict(lambda: deque(maxlen=3))
    previous_ends = {}
    last_interval_end = {}
    slow_run = defaultdict(int)
    segment_ids = {}
    events = []
    samples = []
    touch_events = []
    global_completions = {name: [] for name in SOURCE_NAMES}
    selected_completions = {name: [] for name in SOURCE_NAMES}
    source_presence = {name: Counter() for name in SOURCE_NAMES}
    bundles = Counter()
    fps_sources = Counter()
    hz_values = Counter()
    orientations = Counter()
    foreground_sources = Counter()
    previous_selected = None
    previous_selected_touch = None
    previous_selected_time = None

    with path.open('rb') as stream:
        next(stream)
        for prior, sample, windows, _ in ep_analyze.sample_windows(stream, origin, source):
            for name in SOURCE_NAMES:
                pairs = raw_source_pairs(sample, name)
                if pairs is not None:
                    for stamp, _ in pairs:
                        if first <= stamp < last:
                            global_completions[name].append(stamp)

            target = sample.get('bundle')
            if bundle is not None and (target or '') != bundle:
                continue
            if pid is not None and sample.get('pid', 0) != pid:
                continue
            if source and source != 'primary' and not windows:
                continue

            time_gap = ep_analyze.timing_gap(prior, sample)
            gpu_pct = ep_analyze.gpu_load(prior, sample)
            gpu_derived = 'gpu_pct' not in sample and gpu_pct is not None
            reason = ep_analyze.cycles_reason(prior, sample) if 'cycles' not in sample else None
            compact = compact_sample(sample, gpu_pct, gpu_derived, reason)
            samples.append(compact)

            bundles[target or '(前台未知)'] += 1
            fps_sources[str(sample.get('fps_source') or 'unknown')] += 1
            hz_values[str(sample.get('hz'))] += 1
            if 'orientation' in sample:
                orientations[str(sample['orientation'])] += 1
            if sample.get('foreground_source'):
                foreground_sources[sample['foreground_source']] += 1

            for name in SOURCE_NAMES:
                pairs = raw_source_pairs(sample, name)
                if name + '_frames' in sample or (sample.get('fps_source') == name and 'frames' in sample):
                    source_presence[name]['reported_samples'] += 1
                    if not pairs:
                        source_presence[name]['empty_samples'] += 1
                if pairs is not None:
                    for stamp, _ in pairs:
                        if first <= stamp < last:
                            selected_completions[name].append(stamp)

            touch = sample.get('touch')
            changes = touch.get('changes', []) if touch else []
            before_touch = None
            if (touch and previous_selected is prior and not time_gap and previous_selected_touch is not None
                    and previous_selected['t_us'] >= first):
                before_touch = previous_selected_touch
            if touch and before_touch and not touch.get('discontinuity'):
                added = touch['sequence'] - before_touch['sequence']
                if 0 <= added < len(changes):
                    changes = changes[len(changes) - added:] if added else []
            now = sample['t_us']
            for item in changes:
                stamp = item['t_us']
                if not first <= stamp < last or stamp > now:
                    continue
                touch_events.append({
                    't_us': stamp,
                    'source': item.get('source', 'unknown'),
                    'active': item.get('active', 0),
                    'began': item.get('began', 0),
                    'irq_to_hid_us': item.get('irq_to_hid_us'),
                    'inject_to_hid_us': item.get('inject_to_hid_us'),
                })

            hz = sample.get('hz')
            rated = bool(hz and 0 < hz <= 10000)
            present = {item['t_us']: item for item in sample.get('present', [])}
            for key, (pairs, boundary, after_empty, reset) in windows.items():
                if reset or not pairs:
                    previous_ends.pop(key, None)
                    history[key].clear()
                if reset:
                    last_interval_end.pop(key, None)
                    slow_run[key] = 0
                    segment_ids[key] = segment_ids.get(key, 0) + 1
                stats = stream_stats.setdefault(key, {
                    'intervals': [], 'slow': 0, 'missed': 0, 'rated': 0, 'recoveries': 0,
                    'perfdog_classifiable': 0, 'perfdog_unclassified': 0, 'perfdog_jank': 0,
                    'perfdog_big_jank': 0, 'max_slow_run': 0, 'slow_sequences_ge2': 0,
                })
                for stamp, duration in pairs:
                    left = stamp - duration
                    if not max(first, boundary) <= left < stamp < last or stamp > sample['t_us']:
                        previous_ends.pop(key, None)
                        last_interval_end.pop(key, None)
                        history[key].clear()
                        slow_run[key] = 0
                        continue
                    recovery = after_empty and ep_analyze.recovered(prior, key, left, stamp)
                    adjacent = not recovery and previous_ends.get(key) == left
                    contiguous = last_interval_end.get(key) == left
                    if recovery or (last_interval_end.get(key) is not None and not contiguous):
                        history[key].clear()
                    previous_ends[key] = None if recovery else stamp
                    lost = ep_analyze.missed_periods(duration, hz) if rated else None
                    stream_stats[key]['intervals'].append(duration)
                    stream_stats[key]['rated'] += int(rated)
                    if lost:
                        stream_stats[key]['slow'] += 1
                        stream_stats[key]['missed'] += lost
                    if recovery:
                        stream_stats[key]['recoveries'] += 1

                    perf_jank = None
                    perf_big = None
                    prior_three_mean = None
                    if len(history[key]) == 3:
                        prior_sum = sum(history[key])
                        prior_three_mean = prior_sum / 3
                        fast_slow = 3 * duration > 2 * prior_sum
                        perf_jank = fast_slow and duration * 12 > 1_000_000
                        perf_big = perf_jank and duration > 125_000
                        stream_stats[key]['perfdog_classifiable'] += 1
                        stream_stats[key]['perfdog_jank'] += int(perf_jank)
                        stream_stats[key]['perfdog_big_jank'] += int(perf_big)
                    else:
                        stream_stats[key]['perfdog_unclassified'] += 1
                    history[key].append(duration)

                    if lost:
                        if contiguous and slow_run[key]:
                            slow_run[key] += 1
                        else:
                            slow_run[key] = 1
                        stream_stats[key]['max_slow_run'] = max(stream_stats[key]['max_slow_run'], slow_run[key])
                    else:
                        if slow_run[key] >= 2:
                            stream_stats[key]['slow_sequences_ge2'] += 1
                        slow_run[key] = 0
                    last_interval_end[key] = stamp

                    if lost or recovery or perf_jank:
                        events.append({
                            'source': key,
                            'start_us': left,
                            'end_us': stamp,
                            'duration_us': duration,
                            'relative_start_s': round((left - origin) / 1e6, 6),
                            'relative_end_s': round((stamp - origin) / 1e6, 6),
                            'missed_refreshes': lost or 0,
                            'recovery': recovery,
                            'refresh_hz': hz,
                            'sample_seq': sample['seq'],
                            'segment': segment_ids.get(key, 1),
                            'slow_frame': bool(lost),
                            'perfdog_jank': bool(perf_jank),
                            'perfdog_big_jank': bool(perf_big),
                            'previous_3_mean_us': compact_number(prior_three_mean),
                            'adjacent': adjacent,
                        })

            previous_selected = sample
            previous_selected_touch = touch
            previous_selected_time = sample['t_us']

    for key, run in slow_run.items():
        if run >= 2:
            stream_stats[key]['slow_sequences_ge2'] += 1

    for key, stats in stream_stats.items():
        intervals = stats['intervals']
        duration = sum(intervals)
        stats['fps'] = math.floor(len(intervals) * 1e9 / duration + 0.5) / 1000 if duration else None
        official_frame = official['frames'].get(key)
        if official_frame is None:
            raise ValueError(f'现有分析器缺少来源 {key}')
        expected = {
            'intervals': official_frame['intervals'],
            'duration_us': official_frame['duration_us'],
            'fps': official_frame['fps'],
            'slow': official_frame.get('slow_frames', 0),
            'missed': official_frame.get('missed_refreshes', 0),
            'recoveries': official_frame['recovery_intervals'],
            'rated': official_frame['rated_intervals'],
        }
        observed = {
            'intervals': len(intervals),
            'duration_us': duration,
            'fps': stats['fps'],
            'slow': stats['slow'],
            'missed': stats['missed'],
            'recoveries': stats['recoveries'],
            'rated': stats['rated'],
        }
        if expected != observed:
            raise ValueError(f'与 scripts/elish-performance-app/analyze.py 复算不一致 {key}: {expected} != {observed}')

    return {
        'integrity': integrity,
        'file_sha256': full_sha256,
        'header': header,
        'official': official,
        'origin': origin,
        'first_us': first,
        'last_us': last if end is not None else None,
        'recording_end_us': origin + integrity['duration_us'],
        'streams': stream_stats,
        'events': events,
        'samples': samples,
        'touch_events': touch_events,
        'global_completions': {name: sorted(set(values)) for name, values in global_completions.items()},
        'selected_completions': {name: sorted(set(values)) for name, values in selected_completions.items()},
        'source_presence': source_presence,
        'bundles': bundles,
        'fps_sources': fps_sources,
        'hz_values': hz_values,
        'orientations': orientations,
        'foreground_sources': foreground_sources,
    }


def values_in_range(timestamps, start, end):
    low = bisect.bisect_left(timestamps, start)
    high = bisect.bisect_left(timestamps, end) if end is not None else len(timestamps)
    return timestamps[low:high]


def interval_summary(timestamps, start, end, hz):
    inside = values_in_range(timestamps, start, end)
    intervals = [right - left for left, right in zip(inside, inside[1:]) if right > left]
    result = {
        'completions': len(inside),
        'intervals': stats_block(intervals, 'us'),
        'fps': compact_number(len(intervals) * 1e6 / sum(intervals)) if intervals and sum(intervals) else None,
    }
    if intervals and hz and 0 < hz <= 10000:
        missed = sum(ep_analyze.missed_periods(duration, hz) for duration in intervals)
        slow = sum(ep_analyze.missed_periods(duration, hz) > 0 for duration in intervals)
        result.update(slow_frames=slow, missed_refreshes=missed,
                      slow_pct=percent(slow, len(intervals)),
                      missed_pct=percent(missed, len(intervals) + missed))
    return result


def selection_bounds(scan):
    end = scan['official']['end_us']
    return scan['first_us'], scan['recording_end_us'] if end is None else min(end, scan['recording_end_us'])


def load_display_trace(path, scan, hint_layout=None):
    module, reason = load_p2_module()
    if module is None:
        return {'status': 'missing', 'reason': reason}, None
    import numpy as np
    try:
        rows = np.memmap(path, dtype=module.TRACE, mode='r').view(np.recarray)
    except (ValueError, OSError) as error:
        raise ValueError(f'display.trace 结构错误: {error}') from error
    if not len(rows):
        raise ValueError('display.trace 为空')
    header = rows[rows.type == 0]
    if len(header) != 1 or header.d[0] != 2 or module.TRACE.itemsize != 72:
        raise ValueError('display.trace 头或记录大小不符')
    if np.any((rows.type != 1) & (rows.idx != np.arange(len(rows), dtype=np.uint32))):
        raise ValueError('display.trace 记录顺序不连续')

    candidates = []
    if hint_layout in ('portrait', 'landscape'):
        candidates.append(hint_layout)
    elif scan['orientations'] == Counter({'1': 1}) or set(scan['orientations']) == {'1'}:
        candidates.append('portrait')
    elif set(scan['orientations']) == {'3'}:
        candidates.append('landscape')
    else:
        candidates.extend(('portrait', 'landscape'))

    def layout_shape(layout):
        return (1600, 2560, 0) if layout == 'portrait' else (2560, 1600, 3)

    def match_count(layout):
        width, height, rotation = layout_shape(layout)
        return int(np.count_nonzero(
            (rows.type == 23) & (rows.cpu1 == 4) & (rows.c == width) & (rows.d == height) & (rows.tid == rotation)
        ))

    counts = {layout: match_count(layout) for layout in candidates}
    available = [layout for layout, count in counts.items() if count > 0]
    if not available:
        return {'status': 'missing', 'reason': 'no_matching_fullscreen_metal_commands',
                'layout_candidates': candidates}, None
    layout = max(available, key=lambda item: counts[item])
    metal = module.metal_trace(path, layout)
    first, last = selection_bounds(scan)
    commands = metal['commands']
    commands = commands[(commands.t0 < last) & (commands.t3 >= first)]
    commands = commands[np.argsort(commands.t0, kind='stable')]
    scheduled = commands[(commands.t2 >= commands.t1) & (commands.t2 <= commands.t3) & (commands.t3 >= commands.t2)]
    passes = metal['render']
    passes = passes[(passes.t0 >= first) & (passes.t0 < last)]
    loads = metal['rotation_load']
    loads = loads[(loads.t0 >= first) & (loads.t0 < last)]
    stores = metal['rotation_store']
    stores = stores[(stores.t0 >= first) & (stores.t0 < last)]
    submits = rows[(rows.type == 8) & (rows.t0 >= first) & (rows.t0 < last)]
    submits = submits[np.argsort(submits.t0, kind='stable')]

    def ordered_commands(items):
        t0 = np.asarray(items.t0, dtype=np.int64)
        t3 = np.asarray(items.t3, dtype=np.int64)
        prefix_max_t3 = np.maximum.accumulate(t3).tolist() if len(t3) else []
        return {
            't0': t0.tolist(), 't1': np.asarray(items.t1, dtype=np.int64).tolist(),
            't2': np.asarray(items.t2, dtype=np.int64).tolist(), 't3': t3.tolist(),
            'prefix_max_t3': prefix_max_t3,
        }

    def ordered_passes(items):
        return {
            't0': np.asarray(items.t0, dtype=np.int64).tolist(),
            'gpu_us': (np.asarray(items.t3, dtype=np.int64) - np.asarray(items.t2, dtype=np.int64)).tolist(),
        }

    def ordered_submits(items):
        return {
            't0': np.asarray(items.t0, dtype=np.int64).tolist(),
            'sync_wait_us': np.asarray(items.b, dtype=np.int64).tolist(),
            'call_us': np.asarray(items.c, dtype=np.int64).tolist(),
            'space_wait_us': np.asarray(items.d, dtype=np.int64).tolist(),
        }

    raw = {
        'layout': layout,
        'first_us': int(first),
        'last_us': int(last),
        'commands': ordered_commands(commands),
        'render': ordered_passes(passes),
        'rotation_load': ordered_passes(loads),
        'rotation_store': ordered_passes(stores),
        'submission': ordered_submits(submits),
    }
    result = {
        'status': 'present',
        'sha256': file_digest(path),
        'layout': layout,
        'trace_records': len(rows),
        'metal_command_buffers': {
            'count': len(commands),
            'create_to_commit_us': stats_block((commands.t1 - commands.t0).tolist(), 'us'),
            'commit_to_complete_us': stats_block((commands.t3 - commands.t1).tolist(), 'us'),
            'commit_to_schedule_us': stats_block((scheduled.t2 - scheduled.t1).tolist(), 'us') if len(scheduled) else None,
            'schedule_to_complete_us': stats_block((scheduled.t3 - scheduled.t2).tolist(), 'us') if len(scheduled) else None,
        },
        'gpu_passes': {
            'render_count': len(passes),
            'render_gpu_us': stats_block((passes.t3 - passes.t2).tolist(), 'us') if len(passes) else None,
            'rotation_load_count': len(loads),
            'rotation_load_gpu_us': stats_block((loads.t3 - loads.t2).tolist(), 'us') if len(loads) else None,
            'rotation_store_count': len(stores),
            'rotation_store_gpu_us': stats_block((stores.t3 - stores.t2).tolist(), 'us') if len(stores) else None,
        },
        'submission': {
            'count': len(submits),
            'sync_wait_us': stats_block(submits.b.tolist(), 'us') if len(submits) else None,
            'call_us': stats_block(submits.c.tolist(), 'us') if len(submits) else None,
            'space_wait_us': stats_block(submits.d.tolist(), 'us') if len(submits) else None,
        },
    }
    return result, raw


def analyze_display_trace(path, scan, hint_layout=None):
    result, _ = load_display_trace(path, scan, hint_layout)
    return result


def analyze_scanout(path, scan, window_ranges):
    module, reason = load_p2_module()
    if module is None:
        return {'status': 'missing', 'reason': reason}
    with path.open(newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'recording_sha256', 'refresh_seq', 't_us', 'rgb_sha256'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f'scanout.csv 缺少字段 {sorted(required - set(reader.fieldnames or []))}')
        stamps = []
        hashes = []
        previous_seq = None
        for row in reader:
            if row['recording_sha256'] != scan['integrity']['sha256']:
                raise ValueError('scanout.csv 的录制摘要与 .elishperf 结束行摘要不一致')
            if not re.fullmatch('[0-9a-f]{64}', row['rgb_sha256']):
                raise ValueError('scanout.csv 的 rgb_sha256 格式错误')
            stamp = int(row['t_us'])
            sequence = int(row['refresh_seq'])
            if previous_seq is not None:
                if sequence != previous_seq + 1 or stamp <= stamps[-1]:
                    raise ValueError('scanout.csv 刷新序号或时间不连续')
                expected_hz = int(Counter({int(key): count for key, count in scan['hz_values'].items() if key.isdigit()}).most_common(1)[0][0]) if any(key.isdigit() for key in scan['hz_values']) else 120
                if stamp - stamps[-1] >= 1.5e6 / expected_hz:
                    raise ValueError('scanout.csv 刷新间隔超过刷新周期上限')
            stamps.append(stamp)
            hashes.append(row['rgb_sha256'])
            previous_seq = sequence
    if len(stamps) < 2:
        raise ValueError('scanout.csv 少于两次刷新')
    observed_hz = 1e6 * (len(stamps) - 1) / (stamps[-1] - stamps[0])
    expected_hz = Counter({int(key): count for key, count in scan['hz_values'].items() if key.isdigit()}).most_common(1)[0][0] if any(key.isdigit() for key in scan['hz_values']) else 120
    if abs(observed_hz - expected_hz) > 1:
        raise ValueError('scanout.csv 刷新速率与录制刷新率不一致')
    digest = file_digest(path)
    ranges = {'selection': selection_bounds(scan)}
    for name, bounds in window_ranges.items():
        ranges[name] = bounds
    results = {}
    for name, (start, end) in ranges.items():
        low = bisect.bisect_left(stamps, start)
        high = bisect.bisect_left(stamps, end)
        if high - low < 2:
            results[name] = {'status': 'missing', 'reason': 'pixel_refresh_evidence_too_short'}
            continue
        measured = module.pixels((stamps, hashes, digest), [(start, end)])
        results[name] = {
            'status': 'present',
            **measured,
            'effective_content_frames': measured['refresh_intervals'] - measured['duplicates'],
            'range_us': [start, end],
        }
    return {
        'status': 'present' if results.get('selection', {}).get('status') == 'present' else 'partial',
        'reason': None if results.get('selection', {}).get('status') == 'present' else results.get('selection', {}).get('reason'),
        'sha256': digest,
        'rows': len(stamps),
        'observed_refresh_hz': compact_number(observed_hz),
        'selection': results['selection'],
        'windows': {key: value for key, value in results.items() if key != 'selection'},
    }


def load_p2_context(recording, scan, context_directory, p2_run, no_context):
    module, reason = load_p2_module()
    directory = context_directory
    name = p2_run
    explicit = bool(p2_run)
    if name is None and not no_context:
        if re.fullmatch(r'ui[\w-]+-p2-(portrait|landscape)', directory.name) or directory.name == 'input23-region':
            name = directory.name
    if name is None:
        return None, None
    if module is None:
        return {'status': 'missing', 'reason': reason, 'run': name}, None
    folders = [ROOT / '.local/gfx-hil' / name]
    if explicit and directory != folders[0]:
        folders.append(directory)
    folder = next((item for item in folders if item.exists()), None)
    if folder is None:
        if explicit:
            raise ValueError(f'P2 运行目录不存在: {name}')
        return {'status': 'missing', 'reason': 'p2_run_directory_missing', 'run': name}, None
    required = ('requests.jsonl', 'boot.log', 'console.log', 'display.trace', 'frames.jsonl')
    recordings = list(folder.glob('*.elishperf'))
    if not all((folder / item).exists() for item in required) or len(recordings) != 1:
        if explicit:
            raise ValueError(f'P2 运行输入不完整: {folder}')
        return {'status': 'missing', 'reason': 'p2_run_inputs_incomplete', 'run': name}, None
    result = module.measure(name)
    public = module.public_result(result)
    if (result['recording']['sha256'] != scan['integrity']['sha256']
            or public['input_sha256']['recording'] != scan['file_sha256']):
        raise ValueError('P2 复算所用录制与当前输入摘要不一致')
    public['status'] = 'present'
    public['run'] = name
    return public, result


def analyze_console(path, scan):
    text = path.read_text(errors='replace')
    parsed = parse_console_metrics(str(path), text)
    summary = {
        'path': str(path),
        'sha256': file_digest(path),
        'errors': parsed['errors'],
        'usable': not parsed['errors'],
    }
    if parsed['errors']:
        return summary
    summary.update(
        gpu_health=parsed['gpu'],
        swaps=parsed['swaps'],
        scanout=parsed['scanout'],
        retirement_paths=parsed['retirement_paths'],
        boot_ms=parsed['boot_ms'],
        windows=[],
    )
    for window in parsed['windows']:
        start, end = window['start_us'], window['end_us']
        hz = window.get('hz') or scan['header'].get('hz')
        selected_screen = scan['selected_completions']['screen']
        global_screen = scan['global_completions']['screen']
        completions = interval_summary(global_screen, start, end, hz)
        gaps = sorted(window.get('retirement_gaps', []), key=lambda item: item['duration_us'], reverse=True)
        item = {
            'name': window['name'],
            'start_us': start,
            'end_us': end,
            'relative_start_s': compact_number((start - scan['origin']) / 1e6),
            'relative_end_s': compact_number((end - scan['origin']) / 1e6),
            'hz': window['hz'],
            'duration_ms': compact_number(window['duration_ms']),
            'display_retired_frames': window['frames_in_window'],
            'screen_completions_global': len(values_in_range(global_screen, start, end)),
            'screen_completions_selected': len(values_in_range(selected_screen, start, end)),
            'screen_presentation_intervals': completions,
            'screen_vs_retired_delta': len(values_in_range(global_screen, start, end)) - window['frames_in_window'],
            'dpu_retirement_pacing': {
                'intervals': window['intervals'],
                'mean_us': window['mean_us'],
                'max_us': window['longest_us'],
                'on_time': window['on_time'],
                'on_time_pct': percent(window['on_time'], window['intervals']),
                'one_miss': window['one_miss'],
                'multi_miss': window['multi_miss'],
                'missed_refreshes': window['missed_refreshes'],
                'missed_pct': percent(window['missed_refreshes'], window['intervals'] + window['missed_refreshes']),
                'stall': window['stall'],
                'long_gaps': window['long_gaps'],
                'gaps_over_50ms': window['gaps_over_50ms'],
            },
            'retirement_gaps': {
                'count': len(gaps),
                'total_us': sum(gap['duration_us'] for gap in gaps),
                'max_us': gaps[0]['duration_us'] if gaps else 0,
                'top': [
                    {key: gap[key] for key in ('start_us', 'end_us', 'duration_us', 'offset_us', 'from', 'to')}
                    for gap in gaps[:10]
                ],
            },
            'all_retirement_gaps': gaps,
        }
        summary['windows'].append(item)
    return summary


def build_context(recording, scan, context_dir, console, display_trace, scanout_csv, p2_run, no_context):
    directory, paths = context_paths(recording, context_dir, console, display_trace, scanout_csv, no_context)
    context = {'directory': str(directory), 'console': None, 'p2': None, 'display_trace': None, 'scanout': None}
    trace_raw = None
    if 'console' in paths:
        context['console'] = analyze_console(paths['console'], scan)
    context['p2'], p2_raw = load_p2_context(recording, scan, directory, p2_run, no_context)
    if 'display_trace' in paths:
        hint = context['p2'].get('run', '').rsplit('-', 1)[-1] if context['p2'] and '-p2-' in context['p2'].get('run', '') else None
        context['display_trace'], trace_raw = load_display_trace(paths['display_trace'], scan, hint)
    window_ranges = {}
    if context['console'] and context['console'].get('usable'):
        for window in context['console']['windows']:
            window_ranges[window['name']] = (window['start_us'], window['end_us'])
    if 'scanout_csv' in paths:
        context['scanout'] = analyze_scanout(paths['scanout_csv'], scan, window_ranges)
    return context, p2_raw, trace_raw


UNITS = {
    'temperature': 'C', 'temp_c': 'C', 'battery_temp_c': 'C', 'battery_pct': '%', 'battery_power_mw': 'mW',
    'power_mw': 'mW', 'battery_voltage_mv': 'mV', 'battery_current_ma': 'mA', 'rss_mb': 'MB',
    'cpu_pct': '%', 'app_cpu_pct': '%', 'gpu_pct': '%', 'gpu_mhz': 'MHz', 'mhz': 'MHz', 'cycles': 'cycles',
    'instructions': 'instructions', 'app_rusage_cycles': 'cycles', 'app_ipc': 'instructions/cycle',
    'net_rx_bps': 'bytes/s', 'net_tx_bps': 'bytes/s', 'app_disk_read_bps': 'bytes/s',
    'app_disk_write_bps': 'bytes/s', 'collector_us': 'us', 'collector_cpu_pct': '%',
    'collector_peak_bytes': 'bytes', 'footprint_bytes': 'bytes', 'physical_bytes': 'bytes',
    'free_bytes': 'bytes', 'wired_bytes': 'bytes', 'file_backed_bytes': 'bytes',
    'speculative_bytes': 'bytes', 'purgeable_bytes': 'bytes', 'compressor_bytes': 'bytes',
}


def field_block(series, key):
    values = series.get(key, [])
    return stats_block(values, UNITS.get(key)) if values else None


def counter_delta_report(samples, fields):
    totals = Counter()
    intervals = Counter()
    covered_us = Counter()
    for previous, current in zip(samples, samples[1:]):
        if ep_analyze.timing_gap(previous, current):
            continue
        duration = current['t_us'] - previous['t_us']
        for field in fields:
            if field not in previous or field not in current:
                continue
            delta = current[field] - previous[field]
            if delta < 0:
                continue
            totals[field] += delta
            intervals[field] += 1
            covered_us[field] += duration
    result = {}
    for field in fields:
        if not intervals[field]:
            continue
        result[field] = {
            'delta': totals[field],
            'rate_per_s': compact_number(totals[field] * 1e6 / covered_us[field]) if covered_us[field] else None,
            'intervals': intervals[field],
            'covered_us': covered_us[field],
        }
    return result


def present_aggregate(samples, first, end):
    values = {'gpu_us': [], 'queue_us': [], 'draws': []}
    timestamps = []
    flags = Counter()
    for sample in samples:
        for item in sample.get('present', []):
            stamp = item.get('t_us')
            if stamp is None or stamp < first or (end is not None and stamp >= end):
                continue
            timestamps.append(stamp)
            flags[str(item.get('flags'))] += 1
            for key in values:
                if item.get(key) is not None:
                    values[key].append(item[key])
    return {
        'count': len(timestamps),
        'unique_completion_timestamps': len(set(timestamps)),
        'flags': dict(sorted(flags.items())),
        'gpu_us': stats_block(values['gpu_us'], 'us'),
        'queue_us': stats_block(values['queue_us'], 'us'),
        'draws': stats_block(values['draws'], 'draws'),
    }


def audio_timing_extended(samples, first, end):
    values = {'written_minus_timeline_ms': [], 'taken_minus_timeline_ms': [], 'written_minus_taken_ms': []}
    snapshots = timing = 0
    for sample in samples:
        audio = sample.get('audio')
        if not audio:
            continue
        if audio['t_us'] < first or (end is not None and audio['t_us'] >= end) or audio['t_us'] > sample['t_us']:
            continue
        snapshots += 1
        write_us = audio.get('write_us')
        if (not audio['state'] & 1 or audio['rate'] <= 0 or type(write_us) is not int or write_us <= 0
                or not 0 <= audio['t_us'] - write_us <= 100_000):
            continue
        timing += 1
        rate = audio['rate']
        values['written_minus_timeline_ms'].append((audio['written'] - audio['timeline']) * 1000 / rate)
        values['taken_minus_timeline_ms'].append((audio['taken'] - audio['timeline']) * 1000 / rate)
        values['written_minus_taken_ms'].append((audio['written'] - audio['taken']) * 1000 / rate)
    return {
        'snapshots': snapshots,
        'timing_snapshots': timing,
        **{name: stats_block(series, 'ms') for name, series in values.items()},
    }


def aggregate_telemetry(scan):
    official_end = scan['official']['end_us']
    first = scan['first_us']
    samples = [
        sample for sample in scan['samples']
        if sample['t_us'] >= first and (official_end is None or sample['t_us'] < official_end)
    ]
    series = defaultdict(list)
    scalar_fields = (
        'cpu_pct', 'app_cpu_pct', 'cycles', 'instructions', 'app_rusage_cycles', 'app_ipc', 'gpu_pct',
        'gpu_mhz', 'temp_c', 'battery_pct', 'battery_power_mw', 'power_mw', 'battery_temp_c',
        'battery_voltage_mv', 'battery_current_ma', 'rss_mb', 'footprint_bytes', 'physical_bytes',
        'free_bytes', 'wired_bytes', 'file_backed_bytes', 'speculative_bytes', 'purgeable_bytes',
        'compressor_bytes', 'net_rx_bps', 'net_tx_bps', 'app_disk_read_bps', 'app_disk_write_bps',
        'collector_us', 'collector_cpu_pct', 'collector_peak_bytes',
    )
    for sample in samples:
        for field in scalar_fields:
            if sample.get(field) is not None:
                series[field].append(sample[field])
        physical = sample.get('physical_bytes')
        available = sample.get('free_bytes')
        if physical and available is not None and 0 <= available <= physical:
            series['memory_used_pct'].append(100 * (physical - available) / physical)

    gpu_reported = sum(sample.get('gpu_pct_reported') is not None for sample in samples)
    gpu_derived = sum(bool(sample.get('gpu_pct_derived')) for sample in samples)
    gpu_missing = len(samples) - gpu_reported - gpu_derived

    cores = defaultdict(lambda: defaultdict(list))
    for sample in samples:
        for core in sample.get('cores', []):
            core_id = core.get('id')
            if core_id is None:
                continue
            for field in ('mhz', 'pct', 'cycles'):
                if core.get(field) is not None:
                    cores[str(core_id)][field].append(core[field])
    core_report = {}
    for core_id in sorted(cores, key=lambda item: (not item.isdigit(), int(item) if item.isdigit() else item)):
        core_report[core_id] = {
            'mhz': stats_block(cores[core_id]['mhz'], 'MHz') if cores[core_id]['mhz'] else None,
            'pct': stats_block(cores[core_id]['pct'], '%') if cores[core_id]['pct'] else None,
            'cycles': stats_block(cores[core_id]['cycles'], 'cycles') if cores[core_id]['cycles'] else None,
        }

    thread_states = Counter()
    thread_samples = 0
    max_threads = 0
    max_thread_pct = None
    thread_cpu = []
    sampled_threads = {}
    rankings = {}
    for sample in samples:
        threads = sample['threads']
        if threads['count']:
            thread_samples += 1
            max_threads = max(max_threads, threads['count'])
            thread_states.update(threads['states'])
            if threads['top_pct'] is not None:
                max_thread_pct = threads['top_pct'] if max_thread_pct is None else max(max_thread_pct, threads['top_pct'])
            thread_cpu.append(threads['cpu_us_sum'])
            for entry in threads['top']:
                if entry.get('tid') is None:
                    continue
                key = (sample.get('pid'), entry['tid'])
                aggregate = sampled_threads.setdefault(key, {
                    'pid': key[0], 'tid': key[1], 'name': entry.get('name'), 'samples': 0,
                    'cpu_us': 0, 'cycles': 0, 'max_pct': 0,
                })
                aggregate['samples'] += 1
                aggregate['cpu_us'] += entry.get('cpu_us', 0) or 0
                aggregate['cycles'] += entry.get('cycles', 0) or 0
                aggregate['max_pct'] = max(aggregate['max_pct'], entry.get('pct', 0) or 0)
        ranking = sample.get('cpu_ranking')
        if ranking and ranking.get('t_us') is not None:
            rankings[ranking['t_us']] = ranking['rows']

    processes = {}
    for rows in rankings.values():
        for row in rows:
            pid = row.get('pid')
            if pid is None:
                continue
            aggregate = processes.setdefault(pid, {
                'pid': pid, 'name': row.get('name'), 'max_pct': 0, 'max_resident': 0,
            })
            aggregate['max_pct'] = max(aggregate['max_pct'], row.get('pct', 0) or 0)
            aggregate['max_resident'] = max(aggregate['max_resident'], row.get('resident', 0) or 0)

    memory_fields = (
        'physical_bytes', 'free_bytes', 'wired_bytes', 'file_backed_bytes', 'speculative_bytes',
        'purgeable_bytes', 'compressor_bytes',
    )
    memory_counters = counter_delta_report(
        samples, ('compressions', 'decompressions', 'pageins', 'pageouts', 'swapins', 'swapouts')
    )
    memory_pressure = Counter(sample.get('memory_pressure') for sample in samples if sample.get('memory_pressure'))

    return {
        'selected_samples': len(samples),
        'series': {
            **{field: field_block(series, field) for field in scalar_fields if series.get(field)},
            'memory_used_pct': stats_block(series['memory_used_pct'], '%') if series['memory_used_pct'] else None,
        },
        'cpu': {
            'utilization_pct': field_block(series, 'cpu_pct'),
            'app_utilization_pct': field_block(series, 'app_cpu_pct'),
            'cycles': field_block(series, 'cycles'),
            'cycles_samples': len(series['cycles']),
            'cycles_coverage_pct': percent(len(series['cycles']), len(samples)),
            'cycles_measured_sum': sum(series['cycles']) if series['cycles'] else None,
            'cycles_missing': scan['official']['cycles_missing'],
            'cores': core_report,
        },
        'gpu': {
            'utilization_pct': field_block(series, 'gpu_pct'),
            'utilization_coverage': {
                'reported_samples': gpu_reported,
                'derived_from_busy_ticks_samples': gpu_derived,
                'missing_samples': gpu_missing,
                'adjusted_count': scan['official']['gpu_pct_adjusted'],
            },
            'frequency_mhz': field_block(series, 'gpu_mhz'),
            'present': present_aggregate(scan['samples'], first, official_end),
        },
        'memory': {
            'used_pct': stats_block(series['memory_used_pct'], '%') if series['memory_used_pct'] else None,
            'pressure_counts': dict(sorted(memory_pressure.items())),
            **{
                field: field_block(series, field)
                for field in memory_fields if series.get(field)
            },
            'counter_deltas': memory_counters,
        },
        'storage': {
            'app_disk_read_bps': field_block(series, 'app_disk_read_bps'),
            'app_disk_write_bps': field_block(series, 'app_disk_write_bps'),
        },
        'network': {
            'rx_bps': field_block(series, 'net_rx_bps'),
            'tx_bps': field_block(series, 'net_tx_bps'),
        },
        'power': {
            'temp_c': field_block(series, 'temp_c'),
            'battery_temp_c': field_block(series, 'battery_temp_c'),
            'battery_pct': field_block(series, 'battery_pct'),
            'battery_power_mw': field_block(series, 'battery_power_mw'),
            'discharge_power_mw': field_block(series, 'power_mw'),
            'battery_voltage_mv': field_block(series, 'battery_voltage_mv'),
            'battery_current_ma': field_block(series, 'battery_current_ma'),
        },
        'threads': {
            'samples_with_threads': thread_samples,
            'max_thread_count': max_threads,
            'state_counts': dict(sorted(thread_states.items())),
            'max_thread_pct': compact_number(max_thread_pct),
            'sampled_thread_cpu_us': stats_block(thread_cpu, 'us'),
            'busiest_threads': scan['official']['busiest_threads'],
            'sampled_top_thread_names': sorted(
                sampled_threads.values(), key=lambda item: (item['cpu_us'], item['cycles']), reverse=True
            )[:10],
        },
        'processes': {
            'ranking_snapshots': len(rankings),
            'top_processes': sorted(processes.values(), key=lambda item: item['max_pct'], reverse=True)[:10],
        },
        'audio_extended': audio_timing_extended(scan['samples'], first, official_end),
    }


def overlapping_samples(samples, ends, start, end):
    index = bisect.bisect_left(ends, start)
    result = []
    while index < len(samples):
        sample = samples[index]
        if sample['sample_start_us'] > end:
            break
        result.append(sample)
        index += 1
    return result


def trace_event_summary(trace, start, end):
    if trace is None:
        return {
            'status': 'unavailable',
            'reason': 'display_trace_context_unavailable',
            'layout': None,
            'commands': None,
            'gpu_passes': None,
            'submission': None,
        }

    def clipped(left, right):
        duration = min(right, end) - max(left, start)
        return duration if duration > 0 else None

    def values(items):
        return [value for value in items if value is not None]

    commands = trace['commands']
    command_t0, command_t1 = commands['t0'], commands['t1']
    command_t2, command_t3 = commands['t2'], commands['t3']
    high = bisect.bisect_right(command_t0, end)
    low = bisect.bisect_left(commands['prefix_max_t3'], start)
    overlapping = [index for index in range(low, max(low, high)) if command_t3[index] >= start]
    created = [index for index in overlapping if command_t0[index] >= start]
    scheduled = [index for index in overlapping
                 if command_t1[index] <= command_t2[index] <= command_t3[index]]

    pass_stats = {}
    for name in ('render', 'rotation_load', 'rotation_store'):
        group = trace[name]
        lo = bisect.bisect_left(group['t0'], start)
        hi = bisect.bisect_right(group['t0'], end)
        durations = group['gpu_us'][lo:hi]
        pass_stats[name] = {
            'count': len(durations),
            'gpu_us': stats_block(durations, 'us') if durations else None,
        }

    submits = trace['submission']
    lo = bisect.bisect_left(submits['t0'], start)
    hi = bisect.bisect_right(submits['t0'], end)
    submission = {
        'count': hi - lo,
        'sync_wait_us': stats_block(submits['sync_wait_us'][lo:hi], 'us') if hi > lo else None,
        'call_us': stats_block(submits['call_us'][lo:hi], 'us') if hi > lo else None,
        'space_wait_us': stats_block(submits['space_wait_us'][lo:hi], 'us') if hi > lo else None,
    }
    return {
        'status': 'present',
        'layout': trace['layout'],
        'window_us': [start, end],
        'commands': {
            'overlapping_count': len(overlapping),
            'created_count': len(created),
            'scheduled_count': len(scheduled),
            'create_to_commit_us': stats_block(values(clipped(command_t0[index], command_t1[index])
                                                       for index in created), 'us') if created else None,
            'commit_to_complete_us': stats_block(values(clipped(command_t1[index], command_t3[index])
                                                        for index in overlapping), 'us') if overlapping else None,
            'commit_to_schedule_us': stats_block(values(clipped(command_t1[index], command_t2[index])
                                                         for index in scheduled), 'us') if scheduled else None,
            'schedule_to_complete_us': stats_block(values(clipped(command_t2[index], command_t3[index])
                                                          for index in scheduled), 'us') if scheduled else None,
        },
        'gpu_passes': pass_stats,
        'submission': submission,
    }


def console_gap_list(context):
    console = context.get('console')
    if not console or not console.get('usable'):
        return None
    gaps = []
    for window in console['windows']:
        for gap in window.get('all_retirement_gaps', []):
            gaps.append({**gap, 'window': window['name']})
    gaps.sort(key=lambda item: item['start_us'])
    return gaps


def event_audio_summary(samples):
    snapshots = []
    for sample in samples:
        audio = sample.get('audio')
        if audio:
            snapshots.append((sample, audio))
    timing_values = {
        'written_minus_timeline_ms': [], 'taken_minus_timeline_ms': [], 'written_minus_taken_ms': [],
    }
    timing_count = 0
    for _, audio in snapshots:
        write_us = audio.get('write_us')
        if (not audio['state'] & 1 or audio['rate'] <= 0 or type(write_us) is not int or write_us <= 0
                or not 0 <= audio['t_us'] - write_us <= 100_000):
            continue
        timing_count += 1
        rate = audio['rate']
        timing_values['written_minus_timeline_ms'].append((audio['written'] - audio['timeline']) * 1000 / rate)
        timing_values['taken_minus_timeline_ms'].append((audio['taken'] - audio['timeline']) * 1000 / rate)
        timing_values['written_minus_taken_ms'].append((audio['written'] - audio['taken']) * 1000 / rate)
    delta = Counter()
    delta_intervals = 0
    for (previous_sample, previous), (current_sample, current) in zip(snapshots, snapshots[1:]):
        if current_sample['seq'] != previous_sample['seq'] + 1 or previous['rate'] != current['rate']:
            continue
        if previous['t_us'] >= current['t_us'] or previous['timeline'] > current['timeline']:
            continue
        step = {field: current[field] - previous[field]
                for field in ('sent', 'returned', 'errors', 'late', 'resyncs', 'holes')
                if field in previous and field in current}
        if any(value < 0 for value in step.values()):
            continue
        delta.update(step)
        delta_intervals += 1
    last = snapshots[-1][1] if snapshots else None
    return {
        'snapshots': len(snapshots),
        'timing_snapshots': timing_count,
        'written_minus_timeline_ms': stats_block(timing_values['written_minus_timeline_ms'], 'ms'),
        'taken_minus_timeline_ms': stats_block(timing_values['taken_minus_timeline_ms'], 'ms'),
        'written_minus_taken_ms': stats_block(timing_values['written_minus_taken_ms'], 'ms'),
        'delta_intervals': delta_intervals,
        'delta': {key: delta[key] for key in sorted(delta)} if delta_intervals else None,
        'last_counters': {
            key: last[key] for key in ('sent', 'returned', 'errors', 'late', 'resyncs', 'holes') if key in last
        } if last else None,
    }


def event_touch_summary(touch, times, start, end):
    low = bisect.bisect_left(times, start)
    high = bisect.bisect_right(times, end)
    inside = touch[low:high]
    by_source = Counter(item.get('source', 'unknown') for item in inside)
    irq = [item['irq_to_hid_us'] for item in inside
           if item.get('source') == 'irq' and item.get('irq_to_hid_us') is not None]
    injected = [item['inject_to_hid_us'] for item in inside
                if item.get('source') == 'injected' and item.get('inject_to_hid_us') is not None]
    prior_index = bisect.bisect_right(times, end) - 1
    nearest = None
    if prior_index >= 0:
        gap = end - touch[prior_index]['t_us']
        if gap <= 5_000_000:
            nearest = {
                'delta_us': gap,
                'source': touch[prior_index].get('source', 'unknown'),
                't_us': touch[prior_index]['t_us'],
            }
    return {
        'count': len(inside),
        'by_source': dict(sorted(by_source.items())),
        'irq_to_hid_us': stats_block(irq, 'us'),
        'inject_to_hid_us': stats_block(injected, 'us'),
        'nearest_before_end': nearest,
    }


def overlapping_gaps(gaps, gap_starts, start, end):
    if gaps is None:
        return None
    index = bisect.bisect_left(gap_starts, start)
    if index:
        index -= 1
    overlaps = []
    while index < len(gaps) and gaps[index]['start_us'] <= end:
        gap = gaps[index]
        overlap = max(0, min(end, gap['end_us']) - max(start, gap['start_us']))
        if overlap:
            overlaps.append({
                'start_us': gap['start_us'], 'end_us': gap['end_us'], 'duration_us': gap['duration_us'],
                'from': gap.get('from'), 'to': gap.get('to'), 'window': gap.get('window'),
                'overlap_us': overlap,
                'event_coverage_pct': percent(overlap, end - start),
                'gap_coverage_pct': percent(overlap, gap['duration_us']),
            })
        index += 1
    overlaps.sort(key=lambda item: (item['overlap_us'], item['duration_us']), reverse=True)
    return overlaps


def summarize_event(event, scan, context, indexes):
    samples = scan['samples']
    overlaps = overlapping_samples(samples, indexes['sample_ends'], event['start_us'], event['end_us'])
    values = defaultdict(list)
    present_items = []
    memory_pressure = []
    core_peak = {}
    cycle_missing = 0
    max_thread_pct = None
    top_thread_pct = None
    for sample in overlaps:
        for field in ('cpu_pct', 'app_cpu_pct', 'gpu_pct', 'gpu_mhz', 'temp_c', 'free_bytes'):
            if sample.get(field) is not None:
                values[field].append(sample[field])
        if sample.get('memory_pressure'):
            memory_pressure.append(sample['memory_pressure'])
        if sample.get('cycles') is None:
            cycle_missing += 1
        if sample['threads']['top_pct'] is not None:
            peer = sample['threads']['top_pct']
            max_thread_pct = peer if max_thread_pct is None else max(max_thread_pct, peer)
            if top_thread_pct is None or sample['threads']['top_pct'] > top_thread_pct:
                top_thread_pct = sample['threads']['top_pct']
        for core in sample.get('cores', []):
            core_id = str(core.get('id'))
            bucket = core_peak.setdefault(core_id, {'mhz_min': None, 'mhz_max': None, 'pct_max': None, 'cycles_sum': 0})
            if core.get('mhz') is not None:
                bucket['mhz_min'] = core['mhz'] if bucket['mhz_min'] is None else min(bucket['mhz_min'], core['mhz'])
                bucket['mhz_max'] = core['mhz'] if bucket['mhz_max'] is None else max(bucket['mhz_max'], core['mhz'])
            if core.get('pct') is not None:
                bucket['pct_max'] = core['pct'] if bucket['pct_max'] is None else max(bucket['pct_max'], core['pct'])
            if core.get('cycles') is not None:
                bucket['cycles_sum'] += core['cycles']
        for item in sample.get('present', []):
            if event['start_us'] <= item.get('t_us', -1) <= event['end_us']:
                present_items.append(item)
    if not present_items and overlaps:
        nearest = min(
            (item for sample in overlaps for item in sample.get('present', [])),
            key=lambda item: abs(item.get('t_us', 0) - event['end_us']),
            default=None,
        )
        if nearest is not None and abs(nearest.get('t_us', 0) - event['end_us']) <= max(32_000, event['duration_us']):
            present_items.append(nearest)

    present_gpu = [item['gpu_us'] for item in present_items if item.get('gpu_us') is not None]
    present_queue = [item['queue_us'] for item in present_items if item.get('queue_us') is not None]
    present_draws = [item['draws'] for item in present_items if item.get('draws') is not None]
    gpu_pct_stats = stats_block(values['gpu_pct'], '%')
    cpu_pct_stats = stats_block(values['cpu_pct'], '%')
    queue_stats = stats_block(present_queue, 'us')
    render_stats = stats_block(present_gpu, 'us')
    touch_summary = event_touch_summary(scan['touch_events'], indexes['touch_times'], event['start_us'], event['end_us'])
    audio_summary = event_audio_summary(overlaps)
    gaps = overlapping_gaps(indexes['gaps'], indexes['gap_starts'], event['start_us'], event['end_us'])
    trace_summary = trace_event_summary(indexes.get('trace'), event['start_us'], event['end_us'])

    duration = event['duration_us']
    console_usable = indexes['gaps'] is not None
    trace_present = trace_summary['status'] == 'present'
    trace_submission = trace_summary.get('submission') or {}
    trace_commands = trace_summary.get('commands') or {}
    trace_passes = trace_summary.get('gpu_passes') or {}
    trace_wait_values = [
        block['max'] for key in ('sync_wait_us', 'space_wait_us')
        if (block := trace_submission.get(key)) is not None
    ]
    trace_wait_max = max(trace_wait_values) if trace_wait_values else None
    schedule_block = trace_commands.get('commit_to_schedule_us')
    schedule_max = schedule_block['max'] if schedule_block else None
    trace_render_block = (trace_passes.get('render') or {}).get('gpu_us')
    trace_render_max = trace_render_block['max'] if trace_render_block else None
    trace_wait_cutoff = max(duration * 0.5, 1000)

    def trace_signal(value, cutoff):
        if not trace_present:
            return 'unknown', trace_summary['reason']
        if value is None:
            return 'absent', None
        return ('present' if value >= cutoff else 'absent'), None

    trace_wait_status, trace_wait_reason = trace_signal(trace_wait_max, trace_wait_cutoff)
    schedule_status, schedule_reason = trace_signal(schedule_max, trace_wait_cutoff)
    trace_render_status, trace_render_reason = trace_signal(trace_render_max, trace_wait_cutoff)
    signals = {
        'display_retirement_gap': {
            'status': 'unknown' if gaps is None else ('present' if gaps else 'absent'),
            'reason': None if gaps is not None else 'console_retirement_gap_evidence_unavailable',
            'max_overlap_us': gaps[0]['overlap_us'] if gaps else 0,
        },
        'gpu_queue_wait': {
            'status': 'unknown' if queue_stats is None else (
                'present' if queue_stats['max'] >= max(duration * 0.5, 1) else 'absent'
            ),
            'reason': None if queue_stats is not None else (
                'present_records_unavailable_for_selected_source' if overlaps else 'no_overlapping_telemetry_sample'
            ),
            'max_us': queue_stats['max'] if queue_stats else None,
            'mean_us': queue_stats['mean'] if queue_stats else None,
        },
        'gpu_render_time': {
            'status': 'unknown' if render_stats is None else (
                'present' if render_stats['max'] >= 0.75 * duration else 'absent'
            ),
            'reason': None if render_stats is not None else 'present_gpu_time_unavailable',
            'max_us': render_stats['max'] if render_stats else None,
        },
        'trace_submission_wait': {
            'status': trace_wait_status,
            'reason': trace_wait_reason,
            'max_us': trace_wait_max,
            'sync_wait_max_us': (trace_submission.get('sync_wait_us') or {}).get('max'),
            'space_wait_max_us': (trace_submission.get('space_wait_us') or {}).get('max'),
        },
        'trace_schedule_wait': {
            'status': schedule_status,
            'reason': schedule_reason,
            'max_us': schedule_max,
        },
        'trace_gpu_render_time': {
            'status': trace_render_status,
            'reason': trace_render_reason,
            'max_us': trace_render_max,
        },
        'gpu_high_utilization': {
            'status': 'unknown' if gpu_pct_stats is None else (
                'present' if gpu_pct_stats['mean'] >= 90 else 'absent'
            ),
            'reason': None if gpu_pct_stats is not None else 'gpu_utilization_unavailable_in_overlapping_samples',
            'mean_pct': gpu_pct_stats['mean'] if gpu_pct_stats else None,
        },
        'cpu_saturation': {
            'status': 'unknown' if cpu_pct_stats is None else (
                'present' if cpu_pct_stats['mean'] >= 95 else 'absent'
            ),
            'reason': None if cpu_pct_stats is not None else 'cpu_utilization_unavailable_in_overlapping_samples',
            'mean_pct': cpu_pct_stats['mean'] if cpu_pct_stats else None,
        },
        'memory_pressure': {
            'status': 'unknown' if not memory_pressure else (
                'present' if any(value in ('warning', 'critical') for value in memory_pressure) else 'absent'
            ),
            'reason': None if memory_pressure else 'memory_pressure_unavailable_in_overlapping_samples',
            'values': sorted(set(memory_pressure)),
        },
        'audio_delivery_anomaly': {
            'status': (
                'unknown' if audio_summary['delta'] is None else (
                    'present' if any(audio_summary['delta'].get(key, 0) > 0 for key in ('errors', 'late', 'holes')) else 'absent'
                )
            ),
            'reason': None if audio_summary['delta'] is not None else 'audio_interval_delta_unavailable_in_event_samples',
        },
        'touch_activity': {
            'status': 'present' if touch_summary['count'] else 'absent',
            'count': touch_summary['count'],
        },
    }

    evidence = []
    if signals['display_retirement_gap']['status'] == 'present':
        top = gaps[0]
        evidence.append({
            'kind': 'display_retirement_gap', 'window': top['window'], 'duration_us': top['duration_us'],
            'from': top['from'], 'to': top['to'], 'overlap_us': top['overlap_us'],
            'event_coverage_pct': top['event_coverage_pct'],
        })
    if signals['gpu_queue_wait']['status'] == 'present':
        evidence.append({'kind': 'gpu_queue_wait', 'max_us': queue_stats['max'], 'mean_us': queue_stats['mean']})
    if signals['trace_submission_wait']['status'] == 'present':
        evidence.append({
            'kind': 'trace_submission_wait', 'max_us': trace_wait_max,
            'sync_wait_max_us': signals['trace_submission_wait']['sync_wait_max_us'],
            'space_wait_max_us': signals['trace_submission_wait']['space_wait_max_us'],
        })
    if signals['trace_schedule_wait']['status'] == 'present':
        evidence.append({'kind': 'trace_schedule_wait', 'max_us': schedule_max})
    if signals['gpu_render_time']['status'] == 'present':
        evidence.append({'kind': 'gpu_render_time', 'max_us': render_stats['max'], 'mean_us': render_stats['mean']})
    if signals['trace_gpu_render_time']['status'] == 'present':
        evidence.append({'kind': 'trace_gpu_render_time', 'max_us': trace_render_max})
    if signals['memory_pressure']['status'] == 'present':
        evidence.append({'kind': 'memory_pressure', 'values': signals['memory_pressure']['values']})
    if signals['gpu_high_utilization']['status'] == 'present':
        evidence.append({'kind': 'gpu_high_utilization', 'mean_pct': gpu_pct_stats['mean']})
    if signals['cpu_saturation']['status'] == 'present':
        evidence.append({'kind': 'cpu_saturation', 'mean_pct': cpu_pct_stats['mean']})
    if signals['audio_delivery_anomaly']['status'] == 'present':
        evidence.append({'kind': 'audio_delivery_anomaly', 'delta': audio_summary['delta']})

    sync_present = any(signals[name]['status'] == 'present' for name in (
        'gpu_queue_wait', 'trace_submission_wait', 'trace_schedule_wait'
    ))
    render_present = any(signals[name]['status'] == 'present' for name in (
        'gpu_render_time', 'trace_gpu_render_time'
    ))
    if signals['display_retirement_gap']['status'] == 'present':
        primary, confidence = 'display_retirement_gap', 'high'
    elif sync_present:
        primary, confidence = 'gpu_queue_or_sync_wait', 'medium'
    elif render_present:
        primary, confidence = 'gpu_render_time', 'medium'
    elif signals['memory_pressure']['status'] == 'present':
        primary, confidence = 'memory_pressure', 'low'
    elif signals['gpu_high_utilization']['status'] == 'present':
        primary, confidence = 'gpu_high_utilization', 'low'
    elif signals['cpu_saturation']['status'] == 'present':
        primary, confidence = 'cpu_saturation', 'low'
    elif signals['audio_delivery_anomaly']['status'] == 'present':
        primary, confidence = 'coincident_audio_delivery_anomaly', 'low'
    elif event['recovery']:
        evidence.append({'kind': 'recovery_interval', 'duration_us': duration})
        primary, confidence = 'recovery_after_no_source_update', 'low'
    elif event['source'] == 'app':
        evidence.append({'kind': 'application_frame_gap', 'duration_us': duration})
        primary, confidence = 'application_or_pipeline_gap', 'low'
    else:
        primary, confidence = 'unattributed_pipeline_gap', 'low'

    missing = []
    if not overlaps:
        missing.append('no_telemetry_sample_overlaps_event')
    if not console_usable:
        missing.append('console_retirement_gaps_unavailable')
    if queue_stats is None:
        missing.append('present_queue_time_unavailable')
    if touch_summary['count'] == 0:
        missing.append('no_touch_report_inside_event_interval')
    if audio_summary['delta'] is None:
        missing.append('audio_interval_delta_unavailable')
    if not trace_present:
        missing.append(trace_summary['reason'])
    missing.append('scheduler_ready_wait_not_in_elishperf')

    return {
        'source': event['source'],
        'start_us': event['start_us'],
        'end_us': event['end_us'],
        'duration_us': duration,
        'duration_ms': compact_number(duration / 1000),
        'relative_start_s': event['relative_start_s'],
        'relative_end_s': event['relative_end_s'],
        'missed_refreshes': event['missed_refreshes'],
        'refresh_hz': event['refresh_hz'],
        'sample_seq': event['sample_seq'],
        'segment': event['segment'],
        'recovery': event['recovery'],
        'classification': {
            'slow_frame': event['slow_frame'],
            'perfdog_jank': event['perfdog_jank'],
            'perfdog_big_jank': event['perfdog_big_jank'],
            'previous_3_mean_us': event['previous_3_mean_us'],
        },
        'signals': signals,
        'attribution': {'primary': primary, 'confidence': confidence, 'evidence': evidence},
        'context': {
            'overlapping_samples': [sample['seq'] for sample in overlaps],
            'cpu_pct': cpu_pct_stats,
            'gpu_pct': gpu_pct_stats,
            'gpu_mhz': stats_block(values['gpu_mhz'], 'MHz'),
            'core_peaks': dict(sorted(core_peak.items())),
            'cycles_missing_samples': cycle_missing,
            'max_thread_pct': compact_number(max_thread_pct),
            'present': {
                'count': len(present_items),
                'gpu_us': render_stats,
                'queue_us': queue_stats,
                'draws': stats_block(present_draws, 'draws'),
            },
            'touch': touch_summary,
            'audio': audio_summary,
            'display': {'retirement_gaps': gaps[:5] if gaps is not None else None},
            'display_trace': trace_summary,
            'missing': missing,
        },
    }


def analyze_events(scan, context, trace_raw, top_events, events_jsonl=None):
    samples = scan['samples']
    touch = sorted(scan['touch_events'], key=lambda item: item['t_us'])
    gaps = console_gap_list(context)
    indexes = {
        'sample_ends': [sample['t_us'] for sample in samples],
        'touch_times': [item['t_us'] for item in touch],
        'gaps': gaps,
        'gap_starts': [gap['start_us'] for gap in gaps] if gaps is not None else [],
        'trace': trace_raw,
    }
    events = scan['events']
    primary_counts = Counter()
    confidence_counts = Counter()
    signal_counts = defaultdict(Counter)
    event_kinds = Counter()
    overlaps_count = audio_delta_count = gap_count = touch_count = 0
    heap = []
    serial = 0
    target = None
    if events_jsonl is not None:
        target = Path(events_jsonl)
        target.parent.mkdir(parents=True, exist_ok=True)
        target = target.open('w', encoding='utf-8')
    try:
        for event in events:
            detail = summarize_event(event, scan, context, indexes)
            primary_counts[detail['attribution']['primary']] += 1
            confidence_counts[detail['attribution']['confidence']] += 1
            for name, signal in detail['signals'].items():
                signal_counts[name][signal['status']] += 1
            for name in ('slow_frame', 'perfdog_jank', 'perfdog_big_jank'):
                if event[name]:
                    event_kinds[name] += 1
            if event['recovery']:
                event_kinds['recovery'] += 1
            if detail['context']['overlapping_samples']:
                overlaps_count += 1
            if detail['context']['audio']['delta'] is not None:
                audio_delta_count += 1
            if detail['signals']['display_retirement_gap']['status'] == 'present':
                gap_count += 1
            if detail['context']['touch']['count']:
                touch_count += 1
            if target is not None:
                target.write(json.dumps(detail, ensure_ascii=False, allow_nan=False) + '\n')
            if top_events:
                key = (event['duration_us'], event['missed_refreshes'], serial)
                if len(heap) < top_events:
                    heapq.heappush(heap, (key, detail))
                elif key > heap[0][0]:
                    heapq.heapreplace(heap, (key, detail))
            serial += 1
    finally:
        if target is not None:
            target.close()
    details = [item[1] for item in sorted(heap, key=lambda entry: entry[0], reverse=True)]
    summary = {
        'events_considered': len(events),
        'slow_frame_events': event_kinds['slow_frame'],
        'perfdog_jank_events': event_kinds['perfdog_jank'],
        'perfdog_big_jank_events': event_kinds['perfdog_big_jank'],
        'recovery_events': event_kinds['recovery'],
        'events_with_overlapping_telemetry': overlaps_count,
        'events_with_audio_interval_delta': audio_delta_count,
        'events_with_console_retirement_gap': gap_count,
        'events_with_touch_report_inside_interval': touch_count,
        'by_primary': dict(sorted(primary_counts.items())),
        'by_confidence': dict(sorted(confidence_counts.items())),
        'signal_presence': {
            name: {key: counts[key] for key in ('present', 'absent', 'unknown')}
            for name, counts in sorted(signal_counts.items())
        },
    }
    return details, summary


def read_footer(path):
    size = path.stat().st_size
    with path.open('rb') as stream:
        stream.seek(max(0, size - 65536))
        lines = stream.read().splitlines()
    if not lines:
        raise ValueError('录制缺少结束行')
    row = json.loads(lines[-1])
    if row.get('record') != 'footer':
        raise ValueError('录制末行不是 footer')
    return row


def load_startup_markers(path, origin_us):
    if path is None:
        return []
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    entries = data.get('markers', []) if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError('启动标记文件应包含 markers 列表')
    markers = []
    for index, entry in enumerate(entries):
        kind = entry.get('kind')
        if kind not in ('cold', 'warm'):
            raise ValueError(f'启动标记 {index} 的 kind 应为 cold 或 warm')
        if 't_us' in entry:
            t_us = int(entry['t_us'])
        elif 'relative_us' in entry:
            t_us = origin_us + int(entry['relative_us'])
        elif 'relative_s' in entry:
            relative = float(entry['relative_s'])
            if not math.isfinite(relative):
                raise ValueError(f'启动标记 {index} 的相对时间无效')
            t_us = origin_us + round(relative * 1_000_000)
        else:
            raise ValueError(f'启动标记 {index} 缺少 t_us、relative_us 或 relative_s')
        markers.append({
            'kind': kind,
            'bundle': entry.get('bundle'),
            'pid': entry.get('pid'),
            't_us': t_us,
            'source': 'sidecar',
            'confidence': 'explicit',
            'timestamp_precision_us': int(entry.get('timestamp_precision_us', 0)),
            'evidence': entry.get('evidence'),
        })
    return markers


def parse_boot_open_apps(path, origin_us, started_utc):
    path = Path(path)
    if not path.exists():
        return [], 'boot_log_unavailable'
    time_pattern = re.compile(r'^(\d{2}):(\d{2}):(\d{2})')
    open_pattern = re.compile(r"\['open-app',\s*'([^']+)'\]")
    ping_pattern = re.compile(r'\bpong\b.*?\buptime_ms=(\d+)')
    anchors, actions = [], []
    day_offset = 0
    previous_second = None
    for line in path.read_text(errors='replace').splitlines():
        time_match = time_pattern.match(line)
        if not time_match:
            continue
        hour, minute, second = map(int, time_match.groups())
        wall_second = hour * 3600 + minute * 60 + second
        if previous_second is not None and wall_second < previous_second - 12 * 3600:
            day_offset += 86400
        previous_second = wall_second
        wall_seconds = day_offset + wall_second
        open_match = open_pattern.search(line)
        if open_match:
            actions.append({
                'bundle': open_match.group(1),
                'wall_seconds': wall_seconds,
                'wall_clock': f'{hour:02d}:{minute:02d}:{second:02d}',
            })
        ping_match = ping_pattern.search(line)
        if ping_match:
            anchors.append((wall_seconds, int(ping_match.group(1)) * 1000))
    if not actions:
        return [], 'no_open_app_action_in_boot_log'
    nearby = [
        anchor for anchor in anchors
        if origin_us - 4 * 3600_000_000 <= anchor[1] <= origin_us + 4 * 3600_000_000
    ]
    if len(nearby) >= 1:
        anchors = nearby
    started = datetime.fromisoformat(started_utc.replace('Z', '+00:00')).astimezone()
    events = []
    for action in actions:
        wall_seconds = action['wall_seconds']
        before = [anchor for anchor in anchors if anchor[0] <= wall_seconds]
        after = [anchor for anchor in anchors if anchor[0] >= wall_seconds]
        mapping_precision = None
        if before and after:
            left = before[-1]
            right = after[0]
            if right[0] == left[0]:
                mapped_us = left[1]
                mapping_precision = 1_000_000
                mapping = 'ping_uptime_anchor'
            elif right[1] > left[1]:
                slope = (right[1] - left[1]) / (right[0] - left[0])
                mapped_us = left[1] + round((wall_seconds - left[0]) * slope)
                mapping_precision = max(1_000_000, round(abs(slope)))
                mapping = 'ping_uptime_interpolation'
            else:
                mapped_us, mapping_precision, mapping = None, None, None
        else:
            mapped_us, mapping_precision, mapping = None, None, None
        if mapped_us is None and anchors:
            nearest = min(anchors, key=lambda anchor: abs(anchor[0] - wall_seconds))
            mapped_us = nearest[1] + round((wall_seconds - nearest[0]) * 1_000_000)
            mapping_precision = 2_000_000
            mapping = 'ping_uptime_nearest_anchor'
        if mapped_us is None:
            hour = (wall_seconds % 86400) // 3600
            minute = ((wall_seconds % 86400) % 3600) // 60
            second = (wall_seconds % 86400) % 60
            wall_time = clock_time(hour=hour, minute=minute, second=second)
            candidate = datetime.combine(started.date(), wall_time, tzinfo=started.tzinfo)
            delta = (candidate - started).total_seconds()
            if delta > 12 * 3600:
                candidate -= timedelta(days=1)
            elif delta < -12 * 3600:
                candidate += timedelta(days=1)
            mapped_us = origin_us + round((candidate - started).total_seconds() * 1_000_000)
            mapping_precision = 2_000_000
            mapping = 'started_utc_fallback_without_ping_anchor'
        events.append({
            'bundle': action['bundle'],
            't_us': int(mapped_us),
            'wall_clock': action['wall_clock'],
            'timestamp_precision_us': int(mapping_precision),
            'clock_mapping': mapping,
        })
    events.sort(key=lambda item: item['t_us'])
    return events, None


def read_startup_observations(recording, targets):
    transitions = []
    frames = {bundle: {source: [] for source in SOURCE_NAMES} for bundle in targets}
    previous = None
    with Path(recording).open('rb') as stream:
        next(stream)
        for line in stream:
            row = json.loads(line)
            if row.get('record') != 'sample':
                continue
            sample = row['sample']
            key = (sample.get('bundle'), sample.get('pid'))
            if key != previous:
                transitions.append({
                    't_us': sample['t_us'],
                    'bundle': sample.get('bundle'),
                    'pid': sample.get('pid'),
                    'process': sample.get('process'),
                })
                previous = key
            bundle = sample.get('bundle')
            if bundle not in frames:
                continue
            pid = sample.get('pid')
            for source in SOURCE_NAMES:
                pairs = raw_source_pairs(sample, source)
                if pairs:
                    frames[bundle][source].extend(
                        (int(stamp), int(duration), pid) for stamp, duration in pairs
                    )
    return transitions, frames


def analyze_startup(recording, scan, context_directory, bundle, pid, startup_markers_path=None):
    origin = scan['origin']
    ended = scan['recording_end_us']
    explicit = load_startup_markers(startup_markers_path, origin)
    targets = set()
    if bundle is not None:
        targets.add(bundle)
    else:
        targets.update(name for name in scan['bundles'] if name and name != '(前台未知)')
    targets.update(marker['bundle'] for marker in explicit if marker.get('bundle'))
    if not targets:
        return {
            'status': 'missing',
            'reason': 'no_selected_bundle_for_startup_markers',
            'markers': [],
            'summary': {},
            'confirmed_launch_types': [],
        }
    for marker in explicit:
        if marker.get('bundle') is None:
            if len(targets) != 1:
                raise ValueError('显式启动标记缺少 bundle，且当前存在多个候选应用')
            marker['bundle'] = next(iter(targets))
        if bundle is not None and marker['bundle'] != bundle:
            raise ValueError(f"启动标记应用 {marker['bundle']} 与筛选应用 {bundle} 不一致")
    boot_path = Path(context_directory) / 'boot.log'
    boot_actions, boot_reason = parse_boot_open_apps(
        boot_path, origin, scan['header']['session']['started_utc']
    )
    transitions, frames = read_startup_observations(recording, targets)

    def matching_transitions(target):
        return [item for item in transitions if item.get('bundle') == target]

    def before_at(items, stamp):
        selected = None
        for item in items:
            if item['t_us'] < stamp:
                selected = item
            else:
                break
        return selected

    def after_at(items, stamp):
        for item in items:
            if item['t_us'] >= stamp:
                return item
        return None

    def launch_metrics(marker_t, target, marker_pid, within_recording):
        result = {
            'within_recording': within_recording,
            'launch_to_first_app_frame_us': None,
            'launch_to_first_screen_frame_us': None,
            'launch_to_first_compositor_frame_us': None,
            'launch_metric_reason': None,
        }
        if not within_recording:
            result['launch_metric_reason'] = 'marker_outside_recording_interval'
            return result
        missing = []
        for source, key in (
            ('app', 'launch_to_first_app_frame_us'),
            ('screen', 'launch_to_first_screen_frame_us'),
            ('compositor', 'launch_to_first_compositor_frame_us'),
        ):
            pairs = frames.get(target, {}).get(source, [])
            candidates = [
                stamp for stamp, duration, pair_pid in pairs
                if stamp - duration >= marker_t and (marker_pid is None or pair_pid == marker_pid)
            ]
            if candidates:
                result[key] = min(candidates) - marker_t
            else:
                missing.append(source)
        if missing:
            result['launch_metric_reason'] = 'no_matching_frame_after_marker:' + ','.join(missing)
        return result

    def unconfirmed_launch_metrics(reason):
        return {
            'within_recording': False,
            'launch_to_first_foreground_sample_us': None,
            'launch_to_first_app_frame_us': None,
            'launch_to_first_screen_frame_us': None,
            'launch_to_first_compositor_frame_us': None,
            'launch_metric_reason': reason,
        }

    markers = []
    for entry in explicit:
        target = entry['bundle']
        marker_t = entry['t_us']
        within = origin <= marker_t <= ended
        marker_pid = entry.get('pid')
        following = after_at(matching_transitions(target), marker_t)
        markers.append({
            **entry,
            **launch_metrics(marker_t, target, marker_pid, within),
            'launch_to_first_foreground_sample_us': (
                following['t_us'] - marker_t if following is not None else None
            ),
            'relative_s': compact_number((marker_t - origin) / 1e6),
            'auto_candidate': False,
        })

    explicit_targets = {marker['bundle'] for marker in explicit}
    for target in sorted(targets):
        if target in explicit_targets:
            continue
        target_transitions = matching_transitions(target)
        target_actions = [action for action in boot_actions if action['bundle'] == target]
        for action_index, action in enumerate(target_actions):
            action_t = action['t_us']
            if not origin <= action_t <= ended:
                continue
            prior = before_at(target_transitions, action_t - 100_000)
            following = after_at(target_transitions, action_t - 100_000)
            earlier_same_action = action_index > 0
            if following is None:
                kind, confidence = 'launch_unobserved', 'low'
            elif prior is not None and prior['pid'] == following['pid']:
                recent = prior['t_us'] >= action_t - 1_000_000
                kind = 'already_foreground' if recent else 'warm_candidate'
                confidence = 'medium'
            elif prior is not None and prior['pid'] != following['pid']:
                kind, confidence = 'cold_candidate', 'medium'
            else:
                kind = 'cold_candidate'
                confidence = 'low' if earlier_same_action else 'medium'
            marker_pid = following.get('pid') if following else None
            metrics = unconfirmed_launch_metrics(
                'automatic_open_app_candidate_has_clock_mapping_uncertainty'
            )
            markers.append({
                'kind': kind,
                'bundle': target,
                'pid': marker_pid,
                't_us': action_t,
                'relative_s': compact_number((action_t - origin) / 1e6),
                'source': 'boot.log_open_app_and_elishperf_foreground',
                'confidence': confidence,
                'timestamp_precision_us': action['timestamp_precision_us'],
                'auto_candidate': True,
                'evidence': {
                    'boot_wall_clock': action['wall_clock'],
                    'clock_mapping': action['clock_mapping'],
                    'prior_foreground': prior,
                    'next_foreground': following,
                    'candidate_observation_delta_us': (
                        following['t_us'] - action_t if following is not None else None
                    ),
                    'earlier_open_app_same_bundle': earlier_same_action,
                },
                **metrics,
            })

    if not explicit:
        for target in sorted(targets):
            target_transitions = matching_transitions(target)
            if not target_transitions:
                continue
            first = target_transitions[0]
            has_launch = any(
                marker['bundle'] == target and marker['kind'] in ('cold', 'warm', 'cold_candidate', 'warm_candidate')
                for marker in markers
            )
            if first['t_us'] <= origin + 500_000:
                if not any(marker['bundle'] == target and marker['kind'] == 'already_running_at_recording_start'
                           for marker in markers):
                    markers.append({
                        'kind': 'already_running_at_recording_start',
                        'bundle': target,
                        'pid': first.get('pid'),
                        't_us': origin,
                        'relative_s': 0.0,
                        'source': 'elishperf_foreground',
                        'confidence': 'high',
                        'timestamp_precision_us': 0,
                        'auto_candidate': False,
                        'evidence': {'first_foreground': first},
                        **unconfirmed_launch_metrics(
                            'already_running_marker_is_not_a_launch_boundary'
                        ),
                    })
            elif not has_launch:
                markers.append({
                    'kind': 'first_foreground_observed',
                    'bundle': target,
                    'pid': first.get('pid'),
                    't_us': first['t_us'],
                    'relative_s': compact_number((first['t_us'] - origin) / 1e6),
                    'source': 'elishperf_foreground',
                    'confidence': 'low',
                    'timestamp_precision_us': 0,
                    'auto_candidate': True,
                    'evidence': {'first_foreground': first, 'boot_log_reason': boot_reason},
                    **unconfirmed_launch_metrics(
                        'foreground_observation_is_not_a_confirmed_launch_boundary'
                    ),
                })

    markers.sort(key=lambda item: (item['t_us'], item['kind'], item['bundle']))
    summary = {}
    for kind in sorted({marker['kind'] for marker in markers}):
        group = [marker for marker in markers if marker['kind'] == kind]
        summary[kind] = {'count': len(group)}
        for key in (
            'launch_to_first_foreground_sample_us',
            'launch_to_first_app_frame_us',
            'launch_to_first_screen_frame_us',
            'launch_to_first_compositor_frame_us',
        ):
            values = [marker[key] for marker in group if marker.get(key) is not None]
            summary[kind][key] = stats_block(values, 'us') if values else None
    confirmed = sorted({
        marker['kind'] for marker in markers
        if marker['kind'] in ('cold', 'warm') and marker.get('confidence') == 'explicit'
    })
    if confirmed:
        status, reason = 'present', None
    elif markers:
        status = 'partial'
        reason = boot_reason or 'cold_warm_requires_explicit_process_lifecycle_evidence'
    else:
        status, reason = 'missing', boot_reason or 'no_foreground_or_launch_marker_observed'
    return {
        'status': status,
        'reason': reason,
        'markers': markers,
        'summary': summary,
        'confirmed_launch_types': confirmed,
        'interpretation': 'boot.log 的 open-app 与 elishperf 前台、PID 变化用于标记启动窗口；未提供显式过程生命周期标记时归类为 cold_candidate、warm_candidate 或前景观察，保留不确定性',
    }


def mark_availability(availability, name, status, reason=None, **detail):
    entry = {'status': status}
    if reason:
        entry['reason'] = reason
    if detail:
        entry['detail'] = detail
    availability[name] = entry


def build_time_sources(scan, context, frames):
    def source_block(name, description, missing_reason):
        frame = frames.get(name)
        if frame is None:
            return {
                'status': 'missing',
                'reason': missing_reason,
                'description': description,
                'clock': 'CLOCK_UPTIME_RAW',
                'unit': 'us',
            }
        return {
            'status': 'present',
            'description': description,
            'clock': 'CLOCK_UPTIME_RAW',
            'unit': 'us',
            'completions_in_selection': len(scan['selected_completions'][name]),
            'intervals': frame['intervals'],
            'fps': frame['fps'],
            'p99_us': (frame.get('interval_percentiles_us') or {}).get('p99'),
            'low_fps': frame.get('low_fps'),
            'slow_frames': frame.get('slow_frames'),
            'missed_refreshes': frame.get('missed_refreshes'),
        }

    app = source_block(
        'app',
        '应用自身 Metal 命令完成时间，来自 .elishperf app_frames 与 AdrenoMetal 完成记录',
        'application_completion_source_not_recorded',
    )
    compositor = source_block(
        'compositor',
        '系统合成完成时间，来自 .elishperf compositor_frames',
        'compositor_frame_source_not_emitted_by_current_collector',
    )
    screen = source_block(
        'screen',
        '显示侧呈现或锁存完成时间，来自 .elishperf screen_frames 与显示驱动 elishScreenHistory',
        'screen_presentation_source_not_recorded',
    )

    console = context.get('console') or {}
    if console.get('usable'):
        windows = console.get('windows') or []
        retired_frames = sum(window.get('display_retired_frames', 0) for window in windows)
        matched_screen_frames = sum(window.get('screen_completions_selected', 0) for window in windows)
        retired = {
            'status': 'present',
            'description': '内核显示退役计数与退役空档，来自 [c3-window] 与 [c3-retire-gap]；屏幕呈现对比仅统计同一控制台窗口',
            'clock': 'mach_absolute_time 微秒',
            'unit': 'us',
            'windows': len(windows),
            'window_duration_ms': compact_number(sum(window.get('duration_ms', 0) for window in windows)),
            'retired_frames_total': retired_frames,
            'matched_window_screen_presentations': matched_screen_frames,
            'matched_window_screen_minus_retired': matched_screen_frames - retired_frames,
            'retirement_gap_count': sum((window.get('retirement_gaps') or {}).get('count', 0) for window in windows),
            'retirement_gap_total_us': sum(
                (window.get('retirement_gaps') or {}).get('total_us', 0) for window in windows
            ),
            'retirement_gap_max_us': max(
                ((window.get('retirement_gaps') or {}).get('max_us', 0) for window in windows), default=0
            ),
        }
    else:
        retired = {
            'status': 'missing',
            'reason': 'console_log_unavailable_or_invalid',
            'description': '内核显示退役计数与退役空档',
            'clock': 'mach_absolute_time 微秒',
            'unit': 'us',
        }

    trace = context.get('display_trace') or {}
    if trace.get('status') == 'present':
        pipeline = {
            'status': 'present',
            'description': 'Metal 命令缓冲创建、提交、排期、完成与提交等待；GPU pass 使用 GPU 局部计时差值',
            'cpu_clock': 'mach_absolute_time 微秒',
            'gpu_clock': 'GPU 局部硬件计时微秒，仅在同一 pass 内相减，不与 CPU 时间戳混用',
            'layout': trace.get('layout'),
            'command_buffers': trace.get('metal_command_buffers'),
            'gpu_passes': trace.get('gpu_passes'),
            'submission': trace.get('submission'),
        }
    else:
        pipeline = {
            'status': 'missing',
            'reason': trace.get('reason') or 'display_trace_unavailable',
            'description': 'Metal 命令缓冲与提交等待追踪',
        }

    hz_counts = dict(sorted(scan['hz_values'].items()))
    nominal_hz = next((int(key) for key, _ in scan['hz_values'].most_common(1) if key.isdigit()), None)
    panel = {
        'status': 'partial',
        'description': '驱动上报名义刷新率与面板显示周期',
        'nominal_hz': nominal_hz,
        'hz_samples': hz_counts,
        'reason': 'actual_panel_vblank_timestamps_not_instrumented; nominal_hz_is_driver_reported',
    }
    return {
        'synchronization': {
            'elishperf_and_console': '.elishperf 使用 CLOCK_UPTIME_RAW 微秒，内核 nowUs 使用 mach_absolute_time 微秒，同一开机窗口内可按同一时间基准关联',
            'display_trace_gpu': 'GPU pass 的 t2/t3 是 GPU 局部计时，只计算 t3-t2；命令缓冲与提交记录的 t0-t3 使用 CPU 时钟',
            'panel_refresh': '面板物理 VBlank 时间戳尚未采集，不能将名义 hz、屏幕呈现完成或显示退役当作面板 VBlank 实测',
        },
        'application_completion': app,
        'system_compositor': compositor,
        'screen_presentation': screen,
        'display_retirement': retired,
        'metal_command_pipeline': pipeline,
        'panel_refresh': panel,
    }


def build_availability(report, scan, telemetry, context):
    availability = {}
    frames = report['frames']
    frame_count = sum(item['intervals'] for item in frames.values())
    rated_count = sum(item['rated_intervals'] for item in frames.values())
    classifiable = sum(item['perfdog']['classifiable_intervals'] for item in frames.values())
    touch = report['touch']
    audio = report['audio']
    cpu = report['processors']['cpu']
    gpu = report['processors']['gpu']
    memory = report['memory']
    storage = report['storage']
    power = report['power']
    threads = report['processors']['threads']

    mark_availability(availability, 'frames.frame_intervals', 'present' if frame_count else 'missing',
                      None if frame_count else 'no_valid_frame_intervals', intervals=frame_count)
    low_fps_count = sum(1 for frame in frames.values() if frame.get('low_fps'))
    mark_availability(availability, 'frames.low_fps_1pct_0_1pct', 'present' if low_fps_count else 'missing',
                      None if low_fps_count else 'no_valid_frame_intervals',
                      frame_sources_with_metric=low_fps_count)
    mark_availability(availability, 'frames.refresh_rate_slow_rule', 'present' if rated_count else 'missing',
                      None if rated_count else 'refresh_rate_not_recorded', rated_intervals=rated_count)
    mark_availability(availability, 'frames.missed_refreshes', 'present' if rated_count else 'missing',
                      None if rated_count else 'refresh_rate_not_recorded')
    mark_availability(availability, 'frames.perfdog_jank_big_jank', 'present' if classifiable else 'missing',
                      None if classifiable else 'fewer_than_three_preceding_intervals_per_segment',
                      classifiable_intervals=classifiable)
    console_ok = bool(context.get('console') and context['console'].get('usable'))
    mark_availability(availability, 'display.display_retirements', 'present' if console_ok else 'missing',
                      None if console_ok else 'console_log_unavailable_or_invalid')
    mark_availability(availability, 'display.retirement_gaps', 'present' if console_ok else 'missing',
                      None if console_ok else 'console_log_unavailable_or_invalid')
    scanout = context.get('scanout')
    if scanout and scanout.get('selection', {}).get('status') == 'present':
        mark_availability(availability, 'frames.effective_content_frames', 'present',
                          effective_content_frames=scanout['selection']['effective_content_frames'])
        mark_availability(availability, 'frames.duplicate_frames', 'present',
                          duplicates=scanout['selection']['duplicates'])
        mark_availability(availability, 'frames.effective_fps', 'present',
                          effective_fps=scanout['selection']['effective_fps'])
    else:
        reason = scanout.get('reason') if scanout else 'scanout_pixel_hashes_unavailable'
        reason = reason or 'scanout_pixel_hashes_unavailable'
        mark_availability(availability, 'frames.effective_content_frames', 'missing', reason)
        mark_availability(availability, 'frames.duplicate_frames', 'missing', reason)
        mark_availability(availability, 'frames.effective_fps', 'missing', reason)

    mark_availability(availability, 'cpu.utilization', 'present' if cpu['utilization_pct'] else 'missing',
                      None if cpu['utilization_pct'] else 'cpu_utilization_not_in_recording')
    mark_availability(availability, 'cpu.core_frequency',
                      'present' if any(item['mhz'] for item in cpu['cores'].values()) else 'missing',
                      None if any(item['mhz'] for item in cpu['cores'].values()) else 'core_frequency_not_in_recording')
    mark_availability(availability, 'cpu.core_utilization',
                      'present' if any(item['pct'] for item in cpu['cores'].values()) else 'missing',
                      None if any(item['pct'] for item in cpu['cores'].values()) else 'core_utilization_not_in_recording')
    mark_availability(availability, 'cpu.core_cycles',
                      'present' if any(item['cycles'] for item in cpu['cores'].values()) else 'missing',
                      None if any(item['cycles'] for item in cpu['cores'].values()) else 'core_cycles_not_in_recording')
    if cpu['cycles']:
        status = 'partial' if cpu['cycles_missing'] else 'present'
        reason = 'some_samples_lack_process_cycles' if cpu['cycles_missing'] else None
        mark_availability(availability, 'cpu.process_cycles', status, reason,
                          measured_samples=cpu['cycles_samples'], missing_reasons=cpu['cycles_missing'])
    else:
        mark_availability(availability, 'cpu.process_cycles', 'missing', 'process_cycles_not_in_recording',
                          missing_reasons=cpu['cycles_missing'])
    mark_availability(availability, 'cpu.scheduling_latency_and_ready_wait', 'missing',
                      'not_collected_by_elishperf_or_p2')

    coverage = gpu['utilization_coverage']
    gpu_total = coverage['reported_samples'] + coverage['derived_from_busy_ticks_samples'] + coverage['missing_samples']
    if coverage['reported_samples'] or coverage['derived_from_busy_ticks_samples']:
        status = 'partial' if coverage['missing_samples'] else 'present'
        reason = 'gpu_utilization_missing_in_some_samples' if coverage['missing_samples'] else None
        mark_availability(availability, 'gpu.utilization', status, reason,
                          reported_samples=coverage['reported_samples'],
                          derived_from_busy_ticks_samples=coverage['derived_from_busy_ticks_samples'],
                          missing_samples=coverage['missing_samples'],
                          total_samples=gpu_total)
    else:
        mark_availability(availability, 'gpu.utilization', 'missing', 'gpu_pct_and_busy_ticks_unavailable')
    mark_availability(availability, 'gpu.frequency', 'present' if gpu['frequency_mhz'] else 'missing',
                      None if gpu['frequency_mhz'] else 'gpu_mhz_not_in_recording')
    present = gpu['present']
    trace = context.get('display_trace') or {}
    trace_render = ((trace.get('gpu_passes') or {}).get('render_gpu_us')
                    if trace.get('status') == 'present' else None)
    if present.get('gpu_us'):
        mark_availability(availability, 'gpu.render_time', 'present', source='present_records')
    elif trace_render:
        mark_availability(availability, 'gpu.render_time', 'present', source='display_trace_fullscreen_pass')
    else:
        mark_availability(availability, 'gpu.render_time', 'missing', 'present_gpu_time_unavailable')
    mark_availability(availability, 'gpu.queue_wait', 'present' if present.get('queue_us') else 'missing',
                      None if present.get('queue_us') else 'present_queue_time_unavailable')
    submissions = trace.get('submission') if trace.get('status') == 'present' else None
    p2 = context.get('p2')
    p2_motion = p2.get('motion') if p2 and p2.get('status') == 'present' else None
    sync_present = bool((submissions and (submissions.get('sync_wait_us') or submissions.get('space_wait_us')))
                        or (trace.get('metal_command_buffers', {}).get('commit_to_schedule_us') if trace.get('status') == 'present' else None)
                        or p2_motion)
    mark_availability(availability, 'gpu.synchronization_wait', 'present' if sync_present else 'missing',
                      None if sync_present else 'needs_display_trace_or_p2_motion_evidence')
    mark_availability(availability, 'gpu.queue_depth', 'missing', 'not_measured_by_available_instrumentation')
    mark_availability(availability, 'display.compositor_submit_stages',
                      'present' if p2_motion else 'missing',
                      None if p2_motion else 'per_frame_compositor_stage_timing_unavailable')
    scanout_time = bool(console_ok or p2_motion)
    mark_availability(availability, 'display.scanout_completion', 'present' if scanout_time else 'missing',
                      None if scanout_time else 'needs_console_or_p2_scanout_evidence')
    mark_availability(availability, 'display.panel_vblank_timestamps', 'missing', 'not_directly_instrumented')

    mark_availability(availability, 'memory.usage', 'present' if memory.get('used_pct') else 'missing',
                      None if memory.get('used_pct') else 'memory_pages_unavailable')
    reclaim_present = bool(memory.get('counter_deltas'))
    mark_availability(availability, 'memory.reclaim_and_page_io_counters',
                      'present' if reclaim_present else 'missing',
                      None if reclaim_present else 'memory_counter_deltas_unavailable')
    mark_availability(availability, 'memory.page_faults', 'missing', 'minor_and_major_fault_counters_not_in_schema')
    mark_availability(availability, 'memory.allocation_latency', 'missing', 'allocation_latency_not_in_schema')
    disk_present = bool(storage.get('app_disk_read_bps') or storage.get('app_disk_write_bps'))
    mark_availability(availability, 'storage.app_disk_throughput', 'present' if disk_present else 'missing',
                      None if disk_present else 'app_disk_throughput_not_in_recording')
    mark_availability(availability, 'storage.ufs_latency_and_queue', 'missing',
                      'ufs_latency_and_queue_not_in_elishperf_or_p2')
    power_present = bool(power.get('battery_power_mw') or power.get('temp_c') or power.get('discharge_power_mw'))
    mark_availability(availability, 'power.battery_and_thermal', 'present' if power_present else 'missing',
                      None if power_present else 'battery_power_and_temperature_unavailable')
    if not power.get('discharge_power_mw'):
        mark_availability(availability, 'power.discharge_power', 'missing',
                          'external_power_or_no_discharge_power_samples')

    touch_samples = touch.get('samples', 0)
    touch_irq = (touch.get('by_source') or {}).get('irq', {}).get('irq_to_hid_us')
    if touch_irq and touch_irq.get('count'):
        mark_availability(availability, 'touch.irq_to_hid', 'present', reports=touch_irq['count'])
    elif touch_samples:
        mark_availability(availability, 'touch.irq_to_hid', 'partial', 'physical_irq_timing_reports_absent',
                          samples=touch_samples)
    else:
        mark_availability(availability, 'touch.irq_to_hid', 'missing', 'touch_not_recorded')
    mark_availability(availability, 'touch.driver_reports', 'present' if touch_samples and touch.get('changes') else 'missing',
                      None if touch_samples and touch.get('changes') else 'no_touch_changes_recorded',
                      changes=touch.get('changes', 0))
    frame_touch = touch.get('frames') or {}
    has_frame_touch = any(group.get('to_frame_end_us', {}).get('count') for group in frame_touch.values())
    mark_availability(availability, 'touch.to_frame_end', 'present' if has_frame_touch else 'missing',
                      None if has_frame_touch else 'no_touch_report_matched_to_frame_interval')
    mark_availability(availability, 'touch.first_screen_change', 'missing',
                      'requires_touch_to_scanout_pixel_correlation')

    audio_samples = audio.get('samples', 0)
    timing_samples = audio.get('timing_samples', 0)
    if timing_samples:
        mark_availability(availability, 'audio.submission_and_buffer', 'present',
                          timing_samples=timing_samples)
    elif audio_samples:
        mark_availability(availability, 'audio.submission_and_buffer', 'partial',
                          'audio_timing_snapshots_unavailable', samples=audio_samples)
    else:
        mark_availability(availability, 'audio.submission_and_buffer', 'missing', 'audio_not_recorded')
    deltas = audio.get('deltas') or {}
    if deltas:
        mark_availability(availability, 'audio.delivery_counters', 'present')
    elif audio_samples:
        mark_availability(availability, 'audio.delivery_counters', 'partial', 'no_valid_audio_counter_intervals')
    else:
        mark_availability(availability, 'audio.delivery_counters', 'missing', 'audio_not_recorded')
    mark_availability(availability, 'audio.actual_playback_and_acoustic_latency', 'missing',
                      'requires_external_acoustic_measurement')

    mark_availability(availability, 'threads.runtime', 'present' if threads.get('busiest_threads') else 'missing',
                      None if threads.get('busiest_threads') else 'thread_runtime_not_in_recording')
    state_present = bool(threads.get('state_counts'))
    mark_availability(availability, 'threads.state', 'present' if state_present else (
        'partial' if threads.get('samples_with_threads') else 'missing'),
        None if state_present else (
            'thread_state_field_absent' if threads.get('samples_with_threads') else 'thread_state_not_in_recording'))
    mark_availability(availability, 'threads.ready_wait', 'missing', 'ready_wait_not_collected_by_elishperf')
    mark_availability(availability, 'system.process_exit_or_kernel_fault_timeline', 'missing',
                      'not_collected_by_elishperf')
    mark_availability(availability, 'gpu.console_faults', 'present' if console_ok else 'missing',
                      None if console_ok else 'console_log_unavailable_or_invalid')
    time_sources = report.get('time_sources') or {}
    compositor_source = time_sources.get('system_compositor') or {}
    mark_availability(
        availability, 'display.system_compositor_frames',
        'present' if compositor_source.get('status') == 'present' else 'missing',
        None if compositor_source.get('status') == 'present' else (
            compositor_source.get('reason') or 'compositor_frame_source_not_emitted_by_current_collector'
        ),
    )
    screen_source = time_sources.get('screen_presentation') or {}
    mark_availability(
        availability, 'display.screen_presentation_frames',
        'present' if screen_source.get('status') == 'present' else 'missing',
        None if screen_source.get('status') == 'present' else (
            screen_source.get('reason') or 'screen_presentation_source_not_recorded'
        ),
    )
    startup = report.get('startup') or {}
    launch_status = startup.get('status', 'missing')
    if launch_status == 'present':
        mark_availability(availability, 'startup.cold_warm_markers', 'present',
                          confirmed_launch_types=startup.get('confirmed_launch_types'))
    elif launch_status == 'partial':
        mark_availability(availability, 'startup.cold_warm_markers', 'partial',
                          startup.get('reason') or 'cold_warm_requires_explicit_process_lifecycle_evidence')
    else:
        mark_availability(availability, 'startup.cold_warm_markers', 'missing',
                          startup.get('reason') or 'no_launch_markers')
    launch_values = [
        marker.get(key)
        for marker in startup.get('markers', [])
        for key in ('launch_to_first_app_frame_us', 'launch_to_first_screen_frame_us')
        if marker.get(key) is not None
    ]
    mark_availability(
        availability, 'startup.launch_to_first_frame',
        'present' if launch_values else 'missing',
        None if launch_values else 'no_launch_marker_with_matching_frame_completion',
        measurements=len(launch_values),
    )

    missing = []
    for name, entry in sorted(availability.items()):
        if entry['status'] != 'present':
            item = {'field': name, 'status': entry['status']}
            if entry.get('reason'):
                item['reason'] = entry['reason']
            if entry.get('detail'):
                item['detail'] = entry['detail']
            missing.append(item)
    return availability, missing


def analyze_recording(recording, *, bundle=None, pid=None, source='primary', target_fps=None, start=0.0, end=None,
                      version_tag=None, context_dir=None, console=None, display_trace=None, scanout_csv=None,
                      p2_run=None, no_context=False, top_events=20, events_jsonl=None, startup_markers=None):
    recording = Path(recording)
    validate_selection_args(start, end, pid, target_fps)
    scan = scan_recording(recording, bundle=bundle, pid=pid, source=source, target_fps=target_fps,
                          start=start, end=end)
    official = scan['official']
    context, _, trace_raw = build_context(
        recording, scan, context_dir, console, display_trace, scanout_csv, p2_run, no_context
    )
    telemetry = aggregate_telemetry(scan)
    event_details, attribution = analyze_events(scan, context, trace_raw, top_events, events_jsonl)
    startup = analyze_startup(
        recording, scan, context['directory'], bundle, pid, startup_markers
    )
    if context.get('console') and context['console'].get('usable'):
        for window in context['console']['windows']:
            window.pop('all_retirement_gaps', None)

    frames = {}
    for name, official_frame in official['frames'].items():
        stats = scan['streams'][name]
        intervals = stats['intervals']
        frames[name] = {
            **official_frame,
            'interval_percentiles_us': stats_block(intervals, 'us'),
            'low_fps': low_fps_block(intervals),
            'frame_budget': {
                'rule': '帧间隔严格超过当前刷新周期的 1.5 倍计为慢帧',
                'slow_frames': stats['slow'],
                'pct_of_intervals': percent(stats['slow'], len(intervals)),
                'pct_of_rated_intervals': percent(stats['slow'], stats['rated']),
                'max_consecutive_slow_frames': stats['max_slow_run'],
                'consecutive_slow_sequences_ge2': stats['slow_sequences_ge2'],
            },
            'missed_refresh_pct': percent(stats['missed'], len(intervals) + stats['missed']),
            'perfdog': {
                'rule': '帧间隔严格大于前三个连续帧间隔均值的 2 倍且大于 83.333 毫秒为 Jank，大于 125 毫秒为 BigJank',
                'rule_basis': 'PerfDog 公开的 Jank/BigJank 定义；Scene APK 将计算委托给外部 adb-monitor-fps，外部二进制不在附件 APK 内，未验证与 Scene 输出逐项一致',
                'scene_exact_rule_verified': False,
                'ratio_threshold': 2.0,
                'jank_min_us_exclusive': 83333.333,
                'big_jank_min_us_exclusive': 125000,
                'classifiable_intervals': stats['perfdog_classifiable'],
                'unclassified_intervals': stats['perfdog_unclassified'],
                'jank': {
                    'count': stats['perfdog_jank'],
                    'pct': percent(stats['perfdog_jank'], stats['perfdog_classifiable']),
                },
                'big_jank': {
                    'count': stats['perfdog_big_jank'],
                    'pct': percent(stats['perfdog_big_jank'], stats['perfdog_classifiable']),
                },
            },
        }
    time_sources = build_time_sources(scan, context, frames)

    matched_samples = len(scan['samples'])
    accounting = {}
    for name in SOURCE_NAMES:
        presence = scan['source_presence'][name]
        reported = presence.get('reported_samples', 0)
        accounting[name] = {
            'reported_samples': reported,
            'empty_samples': presence.get('empty_samples', 0),
            'missing_samples': matched_samples - reported,
            'selected_completion_timestamps': len(scan['selected_completions'][name]),
            'all_foreground_completion_timestamps': len(scan['global_completions'][name]),
        }
    accounting['present_records'] = telemetry['gpu']['present']
    console = context.get('console')
    windows_summary = []
    if console and console.get('usable'):
        for window in console['windows']:
            windows_summary.append({
                key: window[key] for key in (
                    'name', 'start_us', 'end_us', 'relative_start_s', 'relative_end_s', 'hz', 'duration_ms',
                    'display_retired_frames', 'screen_completions_global', 'screen_completions_selected',
                    'screen_vs_retired_delta', 'dpu_retirement_pacing', 'retirement_gaps',
                )
            })
    accounting['display'] = {
        'screen_presented_frames_selected': len(scan['selected_completions']['screen']),
        'screen_presented_frames_all_foreground': len(scan['global_completions']['screen']),
        'app_completed_frames_selected': len(scan['selected_completions']['app']),
        'compositor_completed_frames_selected': len(scan['selected_completions']['compositor']),
        'console_windows': windows_summary,
        'display_retired_frames_total': sum(item['display_retired_frames'] for item in windows_summary) if windows_summary else None,
        'screen_vs_retired_delta_total': sum(item['screen_vs_retired_delta'] for item in windows_summary) if windows_summary else None,
    }
    scanout = context.get('scanout')
    if scanout and scanout.get('selection', {}).get('status') == 'present':
        accounting['display'].update(
            effective_content_frames=scanout['selection']['effective_content_frames'],
            duplicate_frames=scanout['selection']['duplicates'],
            duplicate_pct=scanout['selection']['duplicate_pct'],
            effective_content_fps=scanout['selection']['effective_fps'],
            scanout_sha256=scanout['selection'].get('scanout_sha256'),
        )

    official_touch = official.get('touch') or {
        'samples': 0, 'changes': 0, 'max_active': 0, 'by_source': {}, 'frames': {}, 'deltas': {},
    }
    official_touch['event_correlation'] = {
        'events_with_touch_report_inside_interval': attribution['events_with_touch_report_inside_interval'],
        'event_touch_report_overlap_note': '事件时间内存在 HID 上报仅表示时间重合，不能单独证明触控造成卡顿',
    }
    official_audio = official.get('audio') or {'samples': 0, 'timing_samples': 0, 'deltas': {}}
    official_audio['extended_percentiles'] = telemetry['audio_extended']
    official_audio['event_correlation'] = {
        'events_with_audio_interval_delta': attribution['events_with_audio_interval_delta'],
        'event_audio_snapshot_note': '事件归因使用覆盖事件采样区间的音频快照；短帧间隔通常没有独立音频快照',
    }
    processors = {
        'cpu': telemetry['cpu'],
        'gpu': {
            **telemetry['gpu'],
            'trace': context.get('display_trace'),
        },
        'threads': telemetry['threads'],
        'processes': telemetry['processes'],
    }
    if context.get('display_trace') and context['display_trace'].get('status') == 'present':
        processors['gpu']['trace_render_us'] = context['display_trace']['gpu_passes']['render_gpu_us']
        processors['gpu']['submission'] = context['display_trace']['submission']

    footer = read_footer(recording)
    device = scan['header'].get('device', {})
    report = {
        'schema': ANALYSIS_SCHEMA,
        'generated_utc': utc_now(),
        'analysis_rules': {
            'timebase': 'CLOCK_UPTIME_RAW，单位微秒；.elishperf、P2 窗口与退役区间按同一时钟关联',
            'percentiles': '排序后按包含端点的线性插值计算 P50、P90、P95、P99、P99.9，与性能应用 analyze.py 的 inclusive 分位数一致',
            'slow_frame': '帧间隔严格超过当前刷新周期的 1.5 倍计为慢帧，错过刷新次数为四舍五入周期数减 1',
            'low_fps': '1% Low 与 0.1% Low 取最慢帧间隔子集，计算子集平均间隔并换算 FPS；不足一帧时按一帧计',
            'perfdog_jank': '每个连续帧流在已有三个前序帧后，当前间隔大于前三个间隔均值的 2 倍且大于 83.333 毫秒为 Jank，大于 125 毫秒为 BigJank；分段、来源变化、空样本或断档后重置。该规则来自 PerfDog 公开定义，未取得 Scene 外部 adb-monitor-fps 二进制核验',
            'display_counts': '应用完成、合成完成、屏幕呈现、内核显示退役分别计数；只有逐刷新像素摘要才能判定有效画面和重复帧，缺少像素摘要时不推算有效 FPS',
            'startup_markers': '冷启动与热启动确认需要显式过程生命周期标记；没有显式标记时仅依据 boot.log open-app 与 elishperf 前台、PID 变化标出 cold_candidate、warm_candidate、already_running_at_recording_start、first_foreground_observed 或 launch_unobserved，候选标记不计算启动耗时',
            'time_sources': '应用完成、系统合成、屏幕呈现、内核显示退役、Metal 命令缓冲与面板名义刷新率分别记录；GPU pass 局部计时只用于时长差值，面板物理 VBlank 未采集',
            'event_alignment': '逐帧事件与重叠采样区间、显示退役空档、display.trace 命令与 GPU pass、提交等待、触控与音频快照按同一时间基准关联；硬件计数通常每 250 毫秒采样一次，单帧事件不等同于单次硬件计数',
            'attribution': '精确显示退役区间为高可信；GPU 队列、提交同步等待或渲染时间为中可信；利用率、内存压力、触控重合和音频异常为低可信候选。时间重合与阶段耗时用于定位候选原因，不代表已证明因果',
        },
        'recording': {
            **scan['integrity'],
            'file_sha256': scan['file_sha256'],
            'path': str(recording),
            'filename': recording.name,
            'started_utc': scan['header']['session']['started_utc'],
            'ended_utc': footer.get('ended_utc'),
            'device': {
                key: device.get(key) for key in ('machine', 'system_name', 'system_version', 'kernel', 'collector',
                                                 'period_us', 'abi') if key in device
            },
            'jank_rule': scan['header'].get('jank_rule'),
        },
        'version': recording_version(recording, version_tag, context_dir),
        'selection': {
            **official['selection'],
            'start_s': start,
            'end_s': end,
            'bundle': bundle,
            'pid': pid,
            'source': source,
            'target_fps': target_fps,
        },
        'coverage': {
            'selected_samples': official['selected_samples'],
            'segments': official['segments'],
            'samples_by_foreground': dict(sorted(scan['bundles'].items())),
            'samples_by_primary_fps_source': dict(sorted(scan['fps_sources'].items())),
            'hz_counts': dict(sorted(scan['hz_values'].items())),
            'orientation_counts': dict(sorted(scan['orientations'].items())),
            'foreground_source_counts': dict(sorted(scan['foreground_sources'].items())),
        },
        'official_check': {
            'analyzer': 'scripts/elish-performance-app/analyze.py',
            'matched': True,
            'sources_checked': sorted(scan['streams']),
        },
        'frames': frames,
        'low_fps': {
            'definition': '每个帧来源分别取最慢 1% 与 0.1% 帧间隔子集，计算平均帧间隔并换算 FPS',
            'sources': {
                name: frame.get('low_fps') for name, frame in frames.items() if frame.get('low_fps')
            },
        },
        'startup': startup,
        'time_sources': time_sources,
        'frame_accounting': accounting,
        'processors': processors,
        'memory': telemetry['memory'],
        'storage': telemetry['storage'],
        'network': telemetry['network'],
        'power': telemetry['power'],
        'touch': official_touch,
        'audio': official_audio,
        'external_context': context,
        'attribution_summary': attribution,
        'aligned_events': event_details,
    }
    availability, missing = build_availability(report, scan, telemetry, context)
    report['field_availability'] = availability
    report['missing_fields'] = missing
    report['field_availability_summary'] = {
        status: sum(1 for item in availability.values() if item['status'] == status)
        for status in ('present', 'partial', 'missing')
    }
    return report


def comparison_metric_map(report):
    metrics = {}

    def put(path, value, unit, direction):
        if value is not None:
            metrics[path] = {'value': compact_number(value) if isinstance(value, float) else value,
                             'unit': unit, 'direction': direction}

    def add_dist(prefix, block, unit, direction, keys=('mean', 'p50', 'p90', 'p95', 'p99', 'p999', 'max')):
        if not block:
            return
        for key in keys:
            put(f'{prefix}.{key}', block.get(key), block.get('unit') or unit, direction)

    for source, frame in sorted(report.get('frames', {}).items()):
        prefix = f'frames.{source}'
        put(f'{prefix}.fps', frame.get('fps'), 'fps', 'higher')
        add_dist(f'{prefix}.interval_us', frame.get('interval_percentiles_us'), 'us', 'lower')
        low_fps = frame.get('low_fps') or {}
        for bucket in ('one_percent', 'point_one_percent'):
            block = low_fps.get(bucket) or {}
            put(f'{prefix}.low_fps.{bucket}.fps', block.get('fps'), 'fps', 'higher')
            put(f'{prefix}.low_fps.{bucket}.mean_interval_us', block.get('mean_interval_us'), 'us', 'lower')
        budget = frame.get('frame_budget') or {}
        put(f'{prefix}.slow_frame.count', budget.get('slow_frames'), 'intervals', 'lower')
        put(f'{prefix}.slow_frame.pct', budget.get('pct_of_intervals'), '%', 'lower')
        put(f'{prefix}.slow_frame.max_consecutive', budget.get('max_consecutive_slow_frames'),
            'intervals', 'lower')
        put(f'{prefix}.slow_frame.consecutive_sequences_ge2', budget.get('consecutive_slow_sequences_ge2'),
            'sequences', 'lower')
        put(f'{prefix}.missed_refreshes', frame.get('missed_refreshes'), 'refreshes', 'lower')
        put(f'{prefix}.missed_refresh_pct', frame.get('missed_refresh_pct'), '%', 'lower')
        put(f'{prefix}.recovery_intervals', frame.get('recovery_intervals'), 'intervals', 'lower')
        put(f'{prefix}.recovery_us', frame.get('recovery_us'), 'us', 'lower')
        for key in ('over_33333_us', 'over_50000_us', 'over_100000_us'):
            put(f'{prefix}.{key}', frame.get(key), 'intervals', 'lower')
        perfdog = frame.get('perfdog') or {}
        put(f'{prefix}.perfdog.jank.count', perfdog.get('jank', {}).get('count'), 'intervals', 'lower')
        put(f'{prefix}.perfdog.jank.pct', perfdog.get('jank', {}).get('pct'), '%', 'lower')
        put(f'{prefix}.perfdog.big_jank.count', perfdog.get('big_jank', {}).get('count'), 'intervals', 'lower')
        put(f'{prefix}.perfdog.big_jank.pct', perfdog.get('big_jank', {}).get('pct'), '%', 'lower')
        put(f'{prefix}.perfdog.classifiable_intervals', perfdog.get('classifiable_intervals'), 'intervals', 'neutral')
        target = frame.get('target') or {}
        put(f'{prefix}.target.slow_frames', target.get('slow_frames'), 'intervals', 'lower')
        put(f'{prefix}.target.missed_frames', target.get('missed_frames'), 'frames', 'lower')

    display = report.get('frame_accounting', {}).get('display', {})
    for key, direction in (
        ('screen_presented_frames_selected', 'neutral'), ('screen_presented_frames_all_foreground', 'neutral'),
        ('app_completed_frames_selected', 'neutral'), ('compositor_completed_frames_selected', 'neutral'),
        ('display_retired_frames_total', 'neutral'), ('screen_vs_retired_delta_total', 'neutral'),
        ('effective_content_frames', 'higher'), ('duplicate_frames', 'lower'), ('duplicate_pct', 'lower'),
        ('effective_content_fps', 'higher'),
    ):
        put(f'frame_accounting.display.{key}', display.get(key), 'count' if 'frames' in key else 'percent', direction)
    for window in display.get('console_windows', []):
        prefix = f'display.windows.{window["name"]}'
        pacing = window.get('dpu_retirement_pacing') or {}
        for key, unit, direction in (
            ('mean_us', 'us', 'lower'), ('max_us', 'us', 'lower'), ('missed_refreshes', 'refreshes', 'lower'),
            ('missed_pct', '%', 'lower'), ('on_time_pct', '%', 'higher'), ('long_gaps', 'gaps', 'lower'),
            ('gaps_over_50ms', 'gaps', 'lower'), ('stall', 'count', 'lower'),
        ):
            put(f'{prefix}.{key}', pacing.get(key), unit, direction)
        gaps = window.get('retirement_gaps') or {}
        put(f'{prefix}.retirement_gap_count', gaps.get('count'), 'gaps', 'lower')
        put(f'{prefix}.retirement_gap_total_us', gaps.get('total_us'), 'us', 'lower')
        put(f'{prefix}.retirement_gap_max_us', gaps.get('max_us'), 'us', 'lower')
        put(f'{prefix}.screen_vs_retired_delta', window.get('screen_vs_retired_delta'), 'frames', 'neutral')

    cpu = report.get('processors', {}).get('cpu', {})
    add_dist('cpu.utilization_pct', cpu.get('utilization_pct'), '%', 'neutral')
    add_dist('cpu.app_utilization_pct', cpu.get('app_utilization_pct'), '%', 'neutral')
    add_dist('cpu.cycles', cpu.get('cycles'), 'cycles', 'neutral')
    put('cpu.cycles_coverage_pct', cpu.get('cycles_coverage_pct'), '%', 'higher')
    for core_id, core in sorted(cpu.get('cores', {}).items()):
        for field in ('mhz', 'pct', 'cycles'):
            add_dist(f'cpu.cores.{core_id}.{field}', core.get(field), core.get(field, {}).get('unit')
                     if core.get(field) else None, 'neutral', keys=('mean', 'p95', 'max'))

    gpu = report.get('processors', {}).get('gpu', {})
    add_dist('gpu.utilization_pct', gpu.get('utilization_pct'), '%', 'neutral')
    add_dist('gpu.frequency_mhz', gpu.get('frequency_mhz'), 'MHz', 'neutral')
    present = gpu.get('present') or {}
    add_dist('gpu.render_us', present.get('gpu_us'), 'us', 'lower')
    add_dist('gpu.queue_wait_us', present.get('queue_us'), 'us', 'lower')
    add_dist('gpu.draws', present.get('draws'), 'draws', 'neutral', keys=('mean', 'p50', 'p95', 'max'))
    trace = gpu.get('trace') or {}
    if trace.get('status') == 'present':
        metal = trace.get('metal_command_buffers') or {}
        for key in ('create_to_commit_us', 'commit_to_complete_us', 'commit_to_schedule_us',
                    'schedule_to_complete_us'):
            add_dist(f'gpu.trace.{key}', metal.get(key), 'us', 'neutral' if key == 'create_to_commit_us' else 'lower',
                     keys=('mean', 'p50', 'p95', 'p99', 'max'))
        passes = trace.get('gpu_passes') or {}
        for key in ('render_gpu_us', 'rotation_load_gpu_us', 'rotation_store_gpu_us'):
            add_dist(f'gpu.trace.{key}', passes.get(key), 'us', 'lower', keys=('mean', 'p50', 'p95', 'p99', 'max'))
        submission = trace.get('submission') or {}
        for key in ('sync_wait_us', 'call_us', 'space_wait_us'):
            add_dist(f'gpu.trace.submission.{key}', submission.get(key), 'us',
                     'neutral' if key == 'call_us' else 'lower', keys=('mean', 'p50', 'p95', 'p99', 'max'))

    memory = report.get('memory') or {}
    add_dist('memory.used_pct', memory.get('used_pct'), '%', 'neutral')
    add_dist('memory.free_bytes', memory.get('free_bytes'), 'bytes', 'neutral')
    add_dist('memory.compressor_bytes', memory.get('compressor_bytes'), 'bytes', 'neutral')
    for key, value in sorted((memory.get('counter_deltas') or {}).items()):
        put(f'memory.counter_deltas.{key}.rate_per_s', value.get('rate_per_s'), 'events/s', 'neutral')

    storage = report.get('storage') or {}
    add_dist('storage.app_disk_read_bps', storage.get('app_disk_read_bps'), 'bytes/s', 'neutral')
    add_dist('storage.app_disk_write_bps', storage.get('app_disk_write_bps'), 'bytes/s', 'neutral')

    power = report.get('power') or {}
    for key in ('temp_c', 'battery_temp_c', 'battery_power_mw', 'discharge_power_mw', 'battery_pct'):
        add_dist(f'power.{key}', power.get(key), power.get(key, {}).get('unit') if power.get(key) else None,
                 'neutral')

    touch = report.get('touch') or {}
    irq = (touch.get('by_source') or {}).get('irq', {}).get('irq_to_hid_us')
    add_dist('touch.irq_to_hid_us', irq, 'us', 'lower')
    injected = (touch.get('by_source') or {}).get('injected', {}).get('inject_to_hid_us')
    add_dist('touch.inject_to_hid_us', injected, 'us', 'neutral')
    for source, group in sorted((touch.get('frames') or {}).items()):
        add_dist(f'touch.frames.{source}.to_frame_end_us', group.get('to_frame_end_us'), 'us', 'lower')
    put('touch.event_touch_overlap', (touch.get('event_correlation') or {}).get(
        'events_with_touch_report_inside_interval'), 'events', 'neutral')

    audio = report.get('audio') or {}
    for key in ('written_minus_timeline_ms', 'taken_minus_timeline_ms', 'written_minus_taken_ms'):
        add_dist(f'audio.{key}', audio.get(key), 'ms', 'neutral')
    for key in ('errors', 'late', 'holes'):
        put(f'audio.deltas.{key}', (audio.get('deltas') or {}).get(key), 'events', 'lower')
    extended = audio.get('extended_percentiles') or {}
    for key in ('written_minus_timeline_ms', 'taken_minus_timeline_ms', 'written_minus_taken_ms'):
        add_dist(f'audio.extended.{key}', extended.get(key), 'ms', 'neutral',
                 keys=('p90', 'p95', 'p99', 'p999', 'max'))

    p2 = (report.get('external_context') or {}).get('p2') or {}
    if p2.get('status') == 'present':
        for direction, group in sorted((p2.get('motion') or {}).items()):
            prefix = f'p2.motion.{direction}'
            motion = group.get('dpu_motion') or {}
            for key, unit, direction_name in (
                ('fps', 'fps', 'higher'), ('mean_us', 'us', 'lower'), ('p99_us', 'us', 'lower'),
                ('longest_us', 'us', 'lower'), ('missed_pct', '%', 'lower'), ('on_time_pct', '%', 'higher'),
            ):
                put(f'{prefix}.dpu_motion.{key}', motion.get(key), unit, direction_name)
            content = group.get('content') or {}
            put(f'{prefix}.content.effective_fps', content.get('effective_fps'), 'fps', 'higher')
            put(f'{prefix}.content.duplicate_pct', content.get('duplicate_pct'), '%', 'lower')
            gpu_group = group.get('gpu') or {}
            put(f'{prefix}.gpu.busy_pct', gpu_group.get('busy_pct'), '%', 'neutral')
            add_dist(f'{prefix}.gpu.mhz', gpu_group.get('mhz'), 'MHz', 'neutral')
            for label in ('swap_all', 'swap_late'):
                swap = group.get(label)
                if not swap:
                    continue
                for stage, value in (swap.get('mean_us') or {}).items():
                    put(f'{prefix}.{label}.{stage}.mean_us', value, 'us', 'lower')
                put(f'{prefix}.{label}.longest_us', swap.get('longest_us'), 'us', 'lower')
            for stage, block in (group.get('metal_us') or {}).items():
                add_dist(f'{prefix}.metal.{stage}', block, 'us', 'lower',
                         keys=('mean', 'p50', 'p95', 'p99', 'max'))
    startup = report.get('startup') or {}
    for kind, group in sorted((startup.get('summary') or {}).items()):
        if kind not in ('cold', 'warm'):
            continue
        put(f'startup.{kind}.count', group.get('count'), 'markers', 'neutral')
        for field in (
            'launch_to_first_foreground_sample_us',
            'launch_to_first_app_frame_us',
            'launch_to_first_screen_frame_us',
        ):
            add_dist(f'startup.{kind}.{field}', group.get(field), 'us', 'lower',
                     keys=('mean', 'p50', 'p95', 'max'))
    return metrics


def missing_reason_for_metric(report, path):
    fields = {item['field']: item for item in report.get('missing_fields', [])}
    if path.startswith('p2.'):
        context = (report.get('external_context') or {}).get('p2') or {}
        return context.get('reason') or 'p2_context_unavailable'
    if path.startswith('display.windows') or 'display_retired' in path:
        return fields.get('display.display_retirements', {}).get('reason') or 'console_metrics_unavailable'
    if 'effective_content' in path or 'effective_fps' in path or 'duplicate' in path:
        return (fields.get('frames.effective_content_frames', {}).get('reason')
                or fields.get('frames.duplicate_frames', {}).get('reason') or 'scanout_pixel_hashes_unavailable')
    if path.startswith('gpu.trace'):
        context = (report.get('external_context') or {}).get('display_trace') or {}
        return context.get('reason') or 'display_trace_unavailable'
    if path.startswith('gpu.queue_wait'):
        return fields.get('gpu.queue_wait', {}).get('reason') or 'gpu_queue_wait_unavailable'
    if path.startswith('gpu.render') or path.startswith('gpu.draws'):
        return fields.get('gpu.render_time', {}).get('reason') or 'present_gpu_time_unavailable'
    if path.startswith('touch.irq'):
        return fields.get('touch.irq_to_hid', {}).get('reason') or 'physical_irq_timing_unavailable'
    if path.startswith('touch.frames'):
        return fields.get('touch.to_frame_end', {}).get('reason') or 'touch_to_frame_matching_unavailable'
    if path.startswith('audio'):
        return (fields.get('audio.submission_and_buffer', {}).get('reason')
                or fields.get('audio.delivery_counters', {}).get('reason') or 'audio_metric_unavailable')
    if path.startswith('startup.'):
        return (fields.get('startup.cold_warm_markers', {}).get('reason')
                or fields.get('startup.launch_to_first_frame', {}).get('reason')
                or 'startup_metric_unavailable')
    if path.startswith('frames.') and 'perfdog' in path:
        return fields.get('frames.perfdog_jank_big_jank', {}).get('reason') or 'perfdog_metric_unavailable'
    if path.startswith('frames.'):
        return fields.get('frames.frame_intervals', {}).get('reason') or 'frame_metric_unavailable'
    return 'metric_not_present_in_report'


def compare_reports(baseline, candidate, baseline_label=None, candidate_label=None, tolerance_pct=1.0):
    if not math.isfinite(tolerance_pct) or tolerance_pct < 0:
        raise ValueError('比较容差应为非负有限数值')
    base_metrics = comparison_metric_map(baseline)
    candidate_metrics = comparison_metric_map(candidate)
    rows = []
    regressions = []
    improvements = []
    unavailable = []
    for path in sorted(set(base_metrics) | set(candidate_metrics)):
        base = base_metrics.get(path)
        cand = candidate_metrics.get(path)
        if base is None or cand is None:
            row = {
                'metric': path,
                'status': 'unavailable',
                'baseline': base['value'] if base else None,
                'candidate': cand['value'] if cand else None,
                'unit': (base or cand)['unit'],
                'reason': missing_reason_for_metric(baseline if base is None else candidate, path),
            }
            unavailable.append(row)
            continue
        b, c = base['value'], cand['value']
        delta = c - b
        delta_pct = compact_number(100 * delta / abs(b)) if b else None
        threshold = max(abs(b) * tolerance_pct / 100, 1e-9)
        direction = base['direction']
        if direction == 'higher':
            status = 'improved' if delta > threshold else ('regressed' if delta < -threshold else 'unchanged')
        elif direction == 'lower':
            status = 'improved' if delta < -threshold else ('regressed' if delta > threshold else 'unchanged')
        else:
            status = 'changed' if abs(delta) > threshold else 'unchanged'
        row = {
            'metric': path,
            'status': status,
            'baseline': b,
            'candidate': c,
            'delta': compact_number(delta),
            'delta_pct': delta_pct,
            'unit': base['unit'],
            'direction': direction,
        }
        if status == 'regressed':
            magnitude = abs(delta_pct) if delta_pct is not None else float('inf')
            row['severity'] = 'high' if magnitude >= 10 else ('medium' if magnitude >= 2 else 'low')
            regressions.append(row)
        elif status == 'improved':
            improvements.append(row)
        rows.append(row)

    def regression_sort(row):
        delta_pct = abs(row['delta_pct']) if row['delta_pct'] is not None else float('inf')
        return ({'high': 0, 'medium': 1, 'low': 2}.get(row.get('severity'), 3), -delta_pct, row['metric'])

    regressions.sort(key=regression_sort)
    improvements.sort(key=regression_sort)

    def metric_location(path):
        parts = path.split('.')
        if parts[:2] == ['display', 'windows'] and len(parts) > 2:
            return '.'.join(parts[:3])
        if parts[:2] == ['p2', 'motion'] and len(parts) > 3:
            return '.'.join(parts[:4])
        if parts[0] == 'gpu' and parts[1] in ('render_us', 'queue_wait_us', 'draws') and len(parts) > 2:
            return '.'.join(parts[:2])
        if parts[0] == 'gpu' and parts[1] == 'trace' and len(parts) > 3:
            return '.'.join(parts[:3])
        if parts[0] == 'audio' and parts[1] == 'extended' and len(parts) > 3:
            return '.'.join(parts[:3])
        if parts[0] == 'cpu' and parts[1] == 'cores' and len(parts) > 4:
            return '.'.join(parts[:4])
        if parts[0] == 'cpu' and len(parts) > 2 and parts[-1] in (
            'mean', 'min', 'p50', 'p90', 'p95', 'p99', 'p999', 'max'
        ):
            return '.'.join(parts[:2])
        if parts[0] == 'p2' and len(parts) > 4 and parts[-1] == 'mean_us':
            return '.'.join(parts[:4])
        if parts[:2] == ['p2', 'motion'] and len(parts) > 2:
            return '.'.join(parts[:3])
        if parts[0] == 'frames' and len(parts) > 1:
            return '.'.join(parts[:2])
        return '.'.join(parts[:3])

    locations = {}
    for row in regressions:
        location = metric_location(row['metric'])
        current = locations.get(location)
        if current is None or regression_sort(row) < regression_sort(current['row']):
            locations[location] = {'location': location, 'row': row}
    regression_locations = []
    for entry in sorted(locations.values(), key=lambda item: regression_sort(item['row']))[:20]:
        row = entry['row']
        regression_locations.append({
            'location': entry['location'],
            'metric': row['metric'],
            'severity': row['severity'],
            'baseline': row['baseline'],
            'candidate': row['candidate'],
            'delta': row['delta'],
            'delta_pct': row['delta_pct'],
            'unit': row['unit'],
        })

    warnings = []
    base_selection = baseline.get('selection', {})
    cand_selection = candidate.get('selection', {})
    for key in ('source', 'bundle', 'pid'):
        if base_selection.get(key) != cand_selection.get(key):
            warnings.append({'code': 'selection_differs', 'field': key,
                             'baseline': base_selection.get(key), 'candidate': cand_selection.get(key)})
    if set(baseline.get('frames', {})) != set(candidate.get('frames', {})):
        warnings.append({'code': 'frame_sources_differ',
                         'baseline': sorted(baseline.get('frames', {})),
                         'candidate': sorted(candidate.get('frames', {}))})
    base_duration = baseline.get('recording', {}).get('duration_us')
    cand_duration = candidate.get('recording', {}).get('duration_us')
    if base_duration and cand_duration:
        ratio = cand_duration / base_duration
        if ratio > 1.2 or ratio < 1 / 1.2:
            warnings.append({'code': 'recording_duration_differs_by_more_than_20_pct',
                             'baseline_us': base_duration, 'candidate_us': cand_duration, 'ratio': compact_number(ratio)})
    base_samples = baseline.get('coverage', {}).get('selected_samples')
    cand_samples = candidate.get('coverage', {}).get('selected_samples')
    if base_samples and cand_samples:
        ratio = cand_samples / base_samples
        if ratio > 1.2 or ratio < 1 / 1.2:
            warnings.append({'code': 'selected_samples_differ_by_more_than_20_pct',
                             'baseline': base_samples, 'candidate': cand_samples, 'ratio': compact_number(ratio)})
    base_game = baseline.get('version', {}).get('game_version')
    cand_game = candidate.get('version', {}).get('game_version')
    if base_game and cand_game and base_game != cand_game:
        warnings.append({'code': 'game_version_differs', 'baseline': base_game, 'candidate': cand_game})
    base_hz = baseline.get('coverage', {}).get('hz_counts', {})
    cand_hz = candidate.get('coverage', {}).get('hz_counts', {})
    if set(base_hz) != set(cand_hz):
        warnings.append({'code': 'refresh_rate_samples_differ', 'baseline': base_hz, 'candidate': cand_hz})
    base_orient = baseline.get('coverage', {}).get('orientation_counts', {})
    cand_orient = candidate.get('coverage', {}).get('orientation_counts', {})
    if set(base_orient) != set(cand_orient):
        warnings.append({'code': 'orientation_samples_differ',
                         'baseline': base_orient, 'candidate': cand_orient})
    base_touch_sources = (baseline.get('touch') or {}).get('by_source') or {}
    cand_touch_sources = (candidate.get('touch') or {}).get('by_source') or {}
    if set(base_touch_sources) != set(cand_touch_sources):
        warnings.append({
            'code': 'touch_sources_differ',
            'baseline': {key: value.get('reports') for key, value in sorted(base_touch_sources.items())},
            'candidate': {key: value.get('reports') for key, value in sorted(cand_touch_sources.items())},
        })
    for source in sorted(set(base_touch_sources) & set(cand_touch_sources)):
        base_reports = base_touch_sources[source].get('reports', 0)
        cand_reports = cand_touch_sources[source].get('reports', 0)
        if base_reports and cand_reports:
            ratio = cand_reports / base_reports
            if ratio > 1.2 or ratio < 1 / 1.2:
                warnings.append({
                    'code': 'touch_report_counts_differ_by_more_than_20_pct',
                    'source': source,
                    'baseline': base_reports,
                    'candidate': cand_reports,
                    'ratio': compact_number(ratio),
                })
    base_context = baseline.get('external_context') or {}
    cand_context = candidate.get('external_context') or {}
    base_console = bool((base_context.get('console') or {}).get('usable'))
    cand_console = bool((cand_context.get('console') or {}).get('usable'))
    if base_console != cand_console:
        warnings.append({'code': 'console_evidence_available_on_one_side',
                         'baseline': base_console, 'candidate': cand_console})
    if base_console and cand_console:
        base_windows = (base_context.get('console') or {}).get('windows', [])
        cand_windows = (cand_context.get('console') or {}).get('windows', [])
        base_names = [window['name'] for window in base_windows]
        cand_names = [window['name'] for window in cand_windows]
        if base_names != cand_names:
            warnings.append({'code': 'console_window_layout_differs',
                             'baseline': base_names, 'candidate': cand_names})
        base_window_ms = sum(window.get('duration_ms', 0) for window in base_windows)
        cand_window_ms = sum(window.get('duration_ms', 0) for window in cand_windows)
        if base_window_ms and cand_window_ms:
            ratio = cand_window_ms / base_window_ms
            if ratio > 1.2 or ratio < 1 / 1.2:
                warnings.append({'code': 'console_window_duration_differs_by_more_than_20_pct',
                                 'baseline_ms': compact_number(base_window_ms),
                                 'candidate_ms': compact_number(cand_window_ms), 'ratio': compact_number(ratio)})
    base_p2 = (base_context.get('p2') or {}).get('status') == 'present'
    cand_p2 = (cand_context.get('p2') or {}).get('status') == 'present'
    if base_p2 != cand_p2:
        warnings.append({'code': 'p2_context_available_on_one_side', 'baseline': base_p2, 'candidate': cand_p2})
    base_trace = (base_context.get('display_trace') or {}).get('status') == 'present'
    cand_trace = (cand_context.get('display_trace') or {}).get('status') == 'present'
    if base_trace != cand_trace:
        warnings.append({'code': 'display_trace_available_on_one_side',
                         'baseline': base_trace, 'candidate': cand_trace})
    launch_kinds = {'cold', 'warm'}
    base_launch = {
        marker['kind'] for marker in (baseline.get('startup') or {}).get('markers', [])
        if marker.get('kind') in launch_kinds
    }
    cand_launch = {
        marker['kind'] for marker in (candidate.get('startup') or {}).get('markers', [])
        if marker.get('kind') in launch_kinds
    }
    if base_launch != cand_launch:
        warnings.append({'code': 'startup_marker_types_differ',
                         'baseline': sorted(base_launch), 'candidate': sorted(cand_launch)})

    attribution_changes = []
    base_attr = baseline.get('attribution_summary', {}).get('by_primary', {})
    cand_attr = candidate.get('attribution_summary', {}).get('by_primary', {})
    base_events = baseline.get('attribution_summary', {}).get('events_considered', 0) or 1
    cand_events = candidate.get('attribution_summary', {}).get('events_considered', 0) or 1
    for key in sorted(set(base_attr) | set(cand_attr)):
        b = base_attr.get(key, 0)
        c = cand_attr.get(key, 0)
        if b != c:
            attribution_changes.append({
                'primary': key, 'baseline_count': b, 'candidate_count': c, 'delta': c - b,
                'baseline_share_pct': percent(b, base_events), 'candidate_share_pct': percent(c, cand_events),
            })
    attribution_changes.sort(key=lambda item: abs(item['delta']), reverse=True)

    base_fields = baseline.get('field_availability', {})
    cand_fields = candidate.get('field_availability', {})
    field_changes = []
    for field in sorted(set(base_fields) | set(cand_fields)):
        base_field = base_fields.get(field) or {'status': 'absent', 'reason': 'not_in_report'}
        cand_field = cand_fields.get(field) or {'status': 'absent', 'reason': 'not_in_report'}
        if (base_field.get('status'), base_field.get('reason')) == (cand_field.get('status'), cand_field.get('reason')):
            continue
        field_changes.append({
            'field': field,
            'baseline_status': base_field.get('status'),
            'candidate_status': cand_field.get('status'),
            'baseline_reason': base_field.get('reason'),
            'candidate_reason': cand_field.get('reason'),
        })

    compatible = (bool(baseline.get('frames')) and bool(candidate.get('frames'))
                  and set(baseline.get('frames', {})) == set(candidate.get('frames', {}))
                  and base_selection.get('source') == cand_selection.get('source')
                  and base_selection.get('bundle') == cand_selection.get('bundle')
                  and set(base_hz) == set(cand_hz)
                  and set(base_orient) == set(cand_orient))
    return {
        'schema': COMPARISON_SCHEMA,
        'generated_utc': utc_now(),
        'baseline': {
            'label': baseline_label or baseline.get('version', {}).get('label') or baseline.get('recording', {}).get('filename'),
            'version': baseline.get('version'),
            'recording': {
                key: baseline.get('recording', {}).get(key)
                for key in ('filename', 'sha256', 'file_sha256', 'duration_us', 'samples')
            },
        },
        'candidate': {
            'label': candidate_label or candidate.get('version', {}).get('label') or candidate.get('recording', {}).get('filename'),
            'version': candidate.get('version'),
            'recording': {
                key: candidate.get('recording', {}).get(key)
                for key in ('filename', 'sha256', 'file_sha256', 'duration_us', 'samples')
            },
        },
        'tolerance_pct': tolerance_pct,
        'compatible': compatible,
        'warnings': warnings,
        'summary': {
            'metrics_compared': len(rows) - len(unavailable),
            'metrics_unavailable': len(unavailable),
            'regressions': len(regressions),
            'improvements': len(improvements),
        },
        'regression_locations': regression_locations,
        'regressions': regressions,
        'improvements': improvements,
        'unavailable_metrics': unavailable,
        'field_availability_changes': field_changes,
        'attribution_changes': attribution_changes,
        'metrics': rows,
    }


def write_json(data, path=None):
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if path is None:
        sys.stdout.write(text)
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')


def parse_analyze_options(args):
    validate_selection_args(args.start, args.end, args.pid, args.target_fps)
    if args.top_events < 0:
        raise ValueError('事件数量应为非负整数')
    return {
        'bundle': args.bundle,
        'pid': args.pid,
        'source': args.source,
        'target_fps': args.target_fps,
        'start': args.start,
        'end': args.end,
        'version_tag': args.version,
        'context_dir': args.context_dir,
        'console': args.console,
        'display_trace': args.display_trace,
        'scanout_csv': args.scanout_csv,
        'p2_run': args.p2_run,
        'no_context': args.no_context,
        'top_events': args.top_events,
        'events_jsonl': args.events_jsonl,
        'startup_markers': args.startup_markers,
    }


def add_filter_arguments(parser):
    parser.add_argument('--bundle', help='按前台应用标识筛选')
    parser.add_argument('--pid', type=int, help='按前台进程筛选，0 表示前台 PID 不可用')
    parser.add_argument('--source', choices=('primary', 'app', 'screen', 'compositor'), default='primary',
                        help='选择主来源、应用完成、屏幕呈现或合成完成；缺省为主来源')
    parser.add_argument('--target-fps', type=int, help='用户指定的目标帧率')
    parser.add_argument('--start', type=float, default=0.0, help='录制开始后的起始秒数')
    parser.add_argument('--end', type=float, help='录制开始后的结束秒数')
    parser.add_argument('--no-context', action='store_true', help='跳过自动发现的控制台、显示追踪、P2 与像素摘要')
    parser.add_argument('--top-events', type=int, default=20, help='主报告保留的详细事件数量')


def add_analysis_context_arguments(parser):
    parser.add_argument('--version', help='版本标签，缺省从 boot.log 映射或目录名提取')
    parser.add_argument('--context-dir', type=Path, help='console.log、boot.log、display.trace 所在目录')
    parser.add_argument('--console', type=Path, help='覆盖 console.log 路径')
    parser.add_argument('--display-trace', type=Path, help='覆盖 display.trace 路径')
    parser.add_argument('--scanout-csv', type=Path, help='逐刷新像素摘要 CSV，列名包含 recording_sha256,refresh_seq,t_us,rgb_sha256')
    parser.add_argument('--p2-run', help='已有 P2 桌面采集目录名，例如 ui48-p2-portrait')
    parser.add_argument('--events-jsonl', type=Path, help='将全部关联事件逐行写入 JSONL')
    parser.add_argument('--startup-markers', type=Path,
                        help='显式冷启动热启动标记 JSON，包含 kind=cold/warm 与 bundle、t_us 或 relative_s')
    parser.add_argument('-o', '--output', type=Path, help='输出 JSON 文件，缺省写到标准输出')


def add_side_context_arguments(parser, prefix):
    parser.add_argument(f'--{prefix}-version', dest=f'{prefix}_version', help=f'{prefix} 版本标签')
    parser.add_argument(f'--{prefix}-context-dir', dest=f'{prefix}_context_dir', type=Path)
    parser.add_argument(f'--{prefix}-console', dest=f'{prefix}_console', type=Path)
    parser.add_argument(f'--{prefix}-display-trace', dest=f'{prefix}_display_trace', type=Path)
    parser.add_argument(f'--{prefix}-scanout-csv', dest=f'{prefix}_scanout_csv', type=Path)
    parser.add_argument(f'--{prefix}-p2-run', dest=f'{prefix}_p2_run')
    parser.add_argument(f'--{prefix}-startup-markers', dest=f'{prefix}_startup_markers', type=Path)


def resolve_manifest_path(value, manifest):
    path = Path(value)
    if path.is_absolute():
        return path
    root_candidate = ROOT / path
    if root_candidate.exists() or str(path).startswith(('.local/', 'sprints/', 'scripts/', 'drivers/')):
        return root_candidate
    return manifest.parent / path


def command_analyze(args):
    options = parse_analyze_options(args)
    report = analyze_recording(args.recording, **options)
    write_json(report, args.output)
    return 0


def command_compare(args):
    validate_selection_args(args.start, args.end, args.pid, args.target_fps)
    if args.top_events < 0:
        raise ValueError('事件数量应为非负整数')
    if not math.isfinite(args.tolerance_pct) or args.tolerance_pct < 0:
        raise ValueError('比较容差应为非负有限数值')
    common = {
        'bundle': args.bundle, 'pid': args.pid, 'source': args.source, 'target_fps': args.target_fps,
        'start': args.start, 'end': args.end, 'no_context': args.no_context, 'top_events': 0,
    }
    baseline = analyze_recording(
        args.baseline,
        version_tag=args.baseline_version,
        context_dir=args.baseline_context_dir,
        console=args.baseline_console,
        display_trace=args.baseline_display_trace,
        scanout_csv=args.baseline_scanout_csv,
        p2_run=args.baseline_p2_run,
        startup_markers=args.baseline_startup_markers,
        **common,
    )
    candidate = analyze_recording(
        args.candidate,
        version_tag=args.candidate_version,
        context_dir=args.candidate_context_dir,
        console=args.candidate_console,
        display_trace=args.candidate_display_trace,
        scanout_csv=args.candidate_scanout_csv,
        p2_run=args.candidate_p2_run,
        startup_markers=args.candidate_startup_markers,
        **common,
    )
    result = compare_reports(baseline, candidate, args.baseline_label, args.candidate_label, args.tolerance_pct)
    write_json(result, args.output)
    return 0


def command_batch(args):
    manifest = args.manifest
    data = json.loads(manifest.read_text(encoding='utf-8'))
    entries = data.get('entries', [])
    if isinstance(entries, dict):
        entries = [{'id': key, **value} for key, value in entries.items()]
    results = {}
    output_dir = args.output_dir
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        identifier = entry.get('id') or Path(entry['recording']).name
        recording = resolve_manifest_path(entry['recording'], manifest)
        context_dir = resolve_manifest_path(entry['context_dir'], manifest) if entry.get('context_dir') else None
        console = resolve_manifest_path(entry['console'], manifest) if entry.get('console') else None
        display_trace = resolve_manifest_path(entry['display_trace'], manifest) if entry.get('display_trace') else None
        scanout_csv = resolve_manifest_path(entry['scanout_csv'], manifest) if entry.get('scanout_csv') else None
        events_jsonl = resolve_manifest_path(entry['events_jsonl'], manifest) if entry.get('events_jsonl') else None
        startup_markers = (
            resolve_manifest_path(entry['startup_markers'], manifest) if entry.get('startup_markers') else None
        )
        options = {
            'bundle': entry.get('bundle'),
            'pid': entry.get('pid'),
            'source': entry.get('source', 'primary'),
            'target_fps': entry.get('target_fps'),
            'start': entry.get('start', 0.0),
            'end': entry.get('end'),
            'version_tag': entry.get('version'),
            'context_dir': context_dir,
            'console': console,
            'display_trace': display_trace,
            'scanout_csv': scanout_csv,
            'p2_run': entry.get('p2_run'),
            'no_context': bool(entry.get('no_context', False)),
            'top_events': int(entry.get('top_events', 20)),
            'events_jsonl': events_jsonl,
            'startup_markers': startup_markers,
        }
        report = analyze_recording(recording, **options)
        results[identifier] = report
        if output_dir is not None:
            write_json(report, output_dir / f'{identifier}.json')
    comparisons = {}
    for comparison in data.get('comparisons', []):
        base_id, cand_id = comparison['baseline'], comparison['candidate']
        if base_id not in results or cand_id not in results:
            raise ValueError(f'比较项引用了未分析条目: {base_id}, {cand_id}')
        name = comparison.get('id') or f'{base_id}__vs__{cand_id}'
        result = compare_reports(
            results[base_id], results[cand_id],
            comparison.get('baseline_label'), comparison.get('candidate_label'),
            float(comparison.get('tolerance_pct', 1.0)),
        )
        comparisons[name] = result
        if output_dir is not None:
            write_json(result, output_dir / f'{name}.json')
    batch = {
        'schema': BATCH_SCHEMA,
        'generated_utc': utc_now(),
        'manifest': str(manifest),
        'analyses': results,
        'comparisons': comparisons,
    }
    write_json(batch, args.output)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description='复算 .elishperf、P2 显示窗口、逐事件归因与跨版本比较')
    subparsers = parser.add_subparsers(dest='command', required=True)

    analyze_parser = subparsers.add_parser('analyze', help='分析单个录制与上下文')
    analyze_parser.add_argument('recording', type=Path, help='.elishperf 原始录制文件')
    add_filter_arguments(analyze_parser)
    add_analysis_context_arguments(analyze_parser)
    analyze_parser.set_defaults(func=command_analyze)

    compare_parser = subparsers.add_parser('compare', help='分析并比较两份录制')
    compare_parser.add_argument('baseline', type=Path, help='基准 .elishperf 文件')
    compare_parser.add_argument('candidate', type=Path, help='候选 .elishperf 文件')
    compare_parser.add_argument('--tolerance-pct', type=float, default=1.0,
                                help='判定变化的最小相对百分比，缺省为 1')
    add_filter_arguments(compare_parser)
    for prefix in ('baseline', 'candidate'):
        compare_parser.add_argument(f'--{prefix}-label', dest=f'{prefix}_label',
                                    help=f'{prefix} 显示标签')
        add_side_context_arguments(compare_parser, prefix)
    compare_parser.add_argument('-o', '--output', type=Path, help='输出 JSON 文件，缺省写到标准输出')
    compare_parser.set_defaults(func=command_compare)

    batch_parser = subparsers.add_parser('batch', help='按清单分析多份录制并生成比较')
    batch_parser.add_argument('manifest', type=Path, help='JSON 清单，包含 entries 与 comparisons')
    batch_parser.add_argument('--output-dir', type=Path, help='可选，将各分析与比较写入独立 JSON')
    batch_parser.add_argument('-o', '--output', type=Path, help='批量结果 JSON，缺省写到标准输出')
    batch_parser.set_defaults(func=command_batch)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())

import argparse
import hashlib
import json
import math
import runpy
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HIL = ROOT / '.local/gfx-hil'
PERF = ROOT / 'scripts/elish-performance-app'
GAME = 'com.bilibili.star'
PLAYER_RUN = 'sound-1412'
PLAYER_WINDOW_US = (460_000_000, 500_000_000)
TITLE_RUNS = ('audio19-title', 'audio24-title')
RESULT = HERE / 'playback-results.json'

sys.path.insert(0, str(PERF))
RECORDING_VERIFY = runpy.run_path(str(PERF / 'verify.py'))['verify']
ANALYZER = runpy.run_path(str(PERF / 'analyze.py'))
sys.path.pop(0)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encoded(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def read(path):
    return json.loads(path.read_bytes())


def distribution(values):
    if not values:
        return None
    ordered = sorted(values)
    cuts = statistics.quantiles(ordered, n=100, method='inclusive') if len(ordered) > 1 else ordered * 99
    return dict(count=len(ordered), mean=round(statistics.fmean(ordered), 3),
                median=round(statistics.median(ordered), 3), p95=round(cuts[94], 3),
                p99=round(cuts[98], 3), maximum=round(max(ordered), 3))


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    index = 0
    while index < len(order):
        end = index + 1
        while end < len(order) and values[order[end]] == values[order[index]]:
            end += 1
        rank = (index + end - 1) / 2 + 1
        for position in range(index, end):
            result[order[position]] = rank
        index = end
    return result


def pearson(left, right):
    require(len(left) == len(right), '关联样本长度不一致')
    if len(left) < 3 or len(set(left)) < 2 or len(set(right)) < 2:
        return None
    mean_left = statistics.fmean(left)
    mean_right = statistics.fmean(right)
    covariance = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    spread_left = sum((a - mean_left) ** 2 for a in left)
    spread_right = sum((b - mean_right) ** 2 for b in right)
    require(spread_left > 0 and spread_right > 0, '关联方差为零')
    return round(covariance / math.sqrt(spread_left * spread_right), 4)


def correlation(left, right):
    return dict(n=len(left), pearson=pearson(left, right), spearman=pearson(ranks(left), ranks(right)))


def recording_path(run):
    require(run == Path(run).name and run not in ('.', '..'), '运行名无效')
    folder = HIL / run
    require(folder.is_dir(), '缺少真实运行目录')
    paths = [path for path in folder.glob('*.elishperf') if path.is_file() and not path.is_symlink()]
    require(len(paths) == 1, '每次运行仅接受一份完整录制')
    return paths[0]


def header(path):
    with path.open('rb') as stream:
        row = json.loads(next(stream))
    require(row['format'] == 'elish.performance.recording' and row['format_version'] == 1, '录制格式异常')
    return row


def frame_report(report, sources=('app', 'screen')):
    result = {key: report.get(key) for key in ('selected_samples', 'segments', 'gpu_pct_adjusted', 'cycles_missing')}
    frames = {}
    for source in sources:
        if source not in report['frames']:
            continue
        group = report['frames'][source]
        frames[source] = {key: group[key] for key in (
            'fps', 'intervals', 'duration_us', 'interval_us', 'jitter_us', 'changes_2x', 'repeated_2x',
            'slow_frames', 'missed_refreshes', 'over_33333_us', 'over_50000_us', 'over_100000_us') if key in group}
        if 'target' in group:
            frames[source]['target'] = {key: group['target'][key] for key in (
                'fps', 'rated_intervals', 'slow_frames', 'missed_frames')}
    metrics = {}
    for key in ('gpu_pct', 'gpu_mhz', 'gpu_us', 'queue_us', 'draws', 'cpu_pct', 'app_cpu_pct', 'temp_c'):
        if key in report.get('metrics', {}):
            metrics[key] = report['metrics'][key]
    result['frames'] = frames
    result['metrics'] = metrics
    return result


def analyze_recording(run, start_us=None, end_us=None):
    path = recording_path(run)
    integrity = RECORDING_VERIFY(path)
    origin = header(path)['session']['started_us']
    start = 0 if start_us is None else (start_us - origin) / 1e6
    end = None if end_us is None else (end_us - origin) / 1e6
    report = ANALYZER['analyze'](path, GAME, start, end, None, source=None, target_fps=120)
    if start_us is not None:
        require((report['start_us'], report['end_us']) == (start_us, end_us), '分析窗口偏移')
    return path, integrity, report


def window_frames(path, first, last):
    origin = header(path)['session']['started_us']
    intervals = defaultdict(list)
    presents = {}
    hz_values = set()
    with path.open('rb') as stream:
        next(stream)
        for previous, sample, windows, _ in ANALYZER['sample_windows'](stream, origin, None):
            if sample.get('bundle') != GAME:
                continue
            if first <= sample['t_us'] < last and sample.get('hz'):
                hz_values.add(sample['hz'])
            for source, (pairs, boundary, _, _) in windows.items():
                for stamp, duration in pairs or ():
                    left = stamp - duration
                    if max(first, boundary) <= left < stamp < last and stamp <= sample['t_us']:
                        intervals[source].append((stamp, duration))
            for item in sample.get('present', []):
                stamp = item.get('t_us')
                if stamp is not None and first <= stamp < last:
                    if stamp in presents:
                        require(presents[stamp] == item, '同一呈现记录出现冲突')
                    presents[stamp] = item
    return intervals, presents, sorted(hz_values)


def cadence(intervals, hz):
    require(hz in (60, 120), '刷新率读数异常')
    period = 1_000_000 / hz
    buckets = Counter()
    for _, duration in intervals:
        slots = max(1, int(duration / period + 0.5))
        buckets[str(slots) if slots <= 4 else '5+'] += 1
    require(sum(buckets.values()) == len(intervals), '刷新周期分桶总数不符')
    return dict(refresh_hz=hz, intervals=len(intervals),
                refresh_slots={key: buckets[key] for key in ('1', '2', '3', '4', '5+') if buckets[key]})


def present_associations(intervals, presents):
    keys = ('gpu_us', 'queue_us', 'draws')
    joined = []
    for stamp, duration in intervals:
        item = presents.get(stamp)
        if item and all(type(item.get(key)) in (int, float) for key in keys):
            joined.append((duration, item['gpu_us'], item['queue_us'], item['draws']))
    require(len(joined) > 0, '缺少可关联的呈现记录')
    durations = [row[0] for row in joined]
    names = ('interval_us', *keys)
    return dict(matched=len(joined), intervals=len(intervals),
                distributions={name: distribution([row[index] for row in joined])
                               for index, name in enumerate(names)},
                correlations={f'interval_us_vs_{name}': correlation(durations, [row[index] for row in joined])
                              for index, name in enumerate(keys, 1)})


def audio_frame_samples(path):
    origin = header(path)['session']['started_us']
    rows = []
    valid = 0
    previous_audio = None
    with path.open('rb') as stream:
        next(stream)
        for prior, sample, _, segment_start in ANALYZER['sample_windows'](stream, origin, None):
            if sample.get('bundle') != GAME:
                previous_audio = None
                continue
            time_gap = ANALYZER['timing_gap'](prior, sample)
            audio = sample.get('audio')
            write = audio.get('write_us') if audio else None
            previous = previous_audio
            previous_audio = None
            if not audio or not origin <= audio['t_us'] <= sample['t_us']:
                continue
            if (time_gap or not audio['state'] & 1 or audio['rate'] <= 0 or type(write) is not int
                    or write <= 0 or not 0 <= audio['t_us'] - write <= 100_000):
                continue
            if not segment_start and previous is not None and previous['rate'] == audio['rate']:
                if previous['t_us'] >= audio['t_us'] or previous['timeline'] > audio['timeline']:
                    continue
            previous_audio = audio
            valid += 1
            rate = audio['rate']
            values = dict(
                written_minus_timeline_ms=(audio['written'] - audio['timeline']) * 1000 / rate,
                taken_minus_timeline_ms=(audio['taken'] - audio['timeline']) * 1000 / rate,
                written_minus_taken_ms=(audio['written'] - audio['taken']) * 1000 / rate,
            )
            start = sample['t_us'] - sample.get('span_us', 0)
            frames = {}
            for source in ('app', 'screen'):
                pairs = [(stamp, duration) for stamp, duration in sample.get(f'{source}_frames') or []
                         if duration > 0 and start <= stamp - duration and stamp <= sample['t_us']]
                if pairs:
                    durations = [duration for _, duration in pairs]
                    frames[source] = dict(
                        mean_interval_us=statistics.fmean(durations),
                        max_interval_us=max(durations),
                        slow_count=sum(duration > 12_500 for duration in durations),
                    )
            if frames:
                rows.append((values, frames))
    return valid, rows


def audio_correlation(run):
    path, integrity, report = analyze_recording(run)
    require('audio' in report, '录制不含音频字段')
    valid, rows = audio_frame_samples(path)
    require(rows, '没有有效的音频与帧样本')
    require(valid == report['audio']['timing_samples'], '音频有效样本数与分析器不符')
    pairs = {}
    for audio_key in ('written_minus_taken_ms', 'written_minus_timeline_ms', 'taken_minus_timeline_ms'):
        for source in ('app', 'screen'):
            for metric in ('mean_interval_us', 'max_interval_us'):
                matched = [(values[audio_key], frames[source][metric]) for values, frames in rows if source in frames]
                if len(matched) >= 3:
                    pairs[f'{audio_key}_vs_{source}_{metric}'] = correlation(
                        [a for a, _ in matched], [b for _, b in matched])
    return dict(run=run, recording={key: integrity[key] for key in (
        'samples', 'breaks', 'lost_total', 'duration_us', 'sha256')},
                selected_samples=report['selected_samples'], segments=report['segments'],
                frames=frame_report(report)['frames'],
                audio=dict(samples=report['audio']['samples'], timing_samples=report['audio']['timing_samples'],
                           deltas=report['audio']['deltas'], distributions={
                               key: report['audio'][key] for key in (
                                   'written_minus_timeline_ms', 'taken_minus_timeline_ms', 'written_minus_taken_ms')}),
                paired_samples=len(rows),
                frame_samples={source: sum(source in frames for _, frames in rows) for source in ('app', 'screen')},
                correlations=pairs)


def audio_log_evidence(pid):
    live = HIL / PLAYER_RUN / 'live'
    summary = read(live / 'game-summary.json')
    decoded = live / 'decoded.jsonl'
    audio_errors = 0
    decoded_pid = 0
    with decoded.open('rb') as stream:
        for line in stream:
            row = json.loads(line)
            if row.get('pid') != pid:
                continue
            decoded_pid += 1
            if row.get('pc') in (2079694064, 2079726260) or 'audio' in row.get('fields', {}):
                audio_errors += 1
    dispatch = live / 'dispatch.jsonl'
    evaluated = delivered = 0
    first, last = PLAYER_WINDOW_US
    first_tick, last_tick = first * 192 // 10, last * 192 // 10
    with dispatch.open('rb') as stream:
        for line in stream:
            row = json.loads(line)
            if first_tick <= row['ticks'] < last_tick and row['fmt'] == 189162214:
                evaluated += 1
                delivered += row['public'][4] == '1'
    report = dict(game_events=len(summary['game']), audio_events=len(summary.get('audio', [])),
                  decoded_pid_events=decoded_pid, pid_audio_errors=audio_errors,
                  window_event_dispatch=dict(evaluated=evaluated, delivered=delivered))
    hashes = dict(game_summary=digest(live / 'game-summary.json'), decoded=digest(decoded),
                  dispatch=digest(dispatch))
    return report, hashes


def game_pid(path):
    with path.open('rb') as stream:
        next(stream)
        for line in stream:
            row = json.loads(line)
            if row.get('record') == 'sample' and row['sample'].get('bundle') == GAME:
                pid = row['sample'].get('pid')
                require(type(pid) is int, '游戏进程号缺失')
                return pid
    raise ValueError('录制中没有游戏前台样本')


def player_analysis():
    first, last = PLAYER_WINDOW_US
    path, integrity, report = analyze_recording(PLAYER_RUN, first, last)
    require('audio' not in report and 'touch' not in report, '旧玩家录制字段预期发生变化')
    intervals, presents, hz_values = window_frames(path, first, last)
    require(len(hz_values) == 1, '所选窗口刷新率不唯一')
    cadence_by_source = {source: cadence(intervals[source], hz_values[0]) for source in ('app', 'screen')}
    require(cadence_by_source['app']['intervals'] == report['frames']['app']['intervals'], '应用帧分桶不符')
    require(cadence_by_source['screen']['intervals'] == report['frames']['screen']['intervals'], '屏幕帧分桶不符')
    log_report, log_hashes = audio_log_evidence(game_pid(path))
    summary = frame_report(report)
    return dict(run=PLAYER_RUN, window_us=list(PLAYER_WINDOW_US),
                recording={key: integrity[key] for key in (
                    'samples', 'breaks', 'lost_total', 'duration_us', 'sha256')},
                selected_samples=summary['selected_samples'], segments=summary['segments'],
                gpu_pct_adjusted=summary['gpu_pct_adjusted'], cycles_missing=summary['cycles_missing'],
                frames=summary['frames'], metrics=summary['metrics'],
                cadence_refresh_slots=cadence_by_source,
                presentation_association=present_associations(intervals['app'], presents),
                audio=dict(snapshot_fields_present=False, touch_fields_present=False, **log_report),
                note_speed=dict(note_positions_available=False, chart_timeline_available=False),
                log_hashes=log_hashes)


def overview():
    result = dict(
        player=player_analysis(),
        title_references=[audio_correlation(run) for run in TITLE_RUNS],
        scope=dict(
            player_window='sound-1412 真人在场游玩。指标窗口为已归档密集交互 40 秒，未以像素或谱面事件证明每个时刻的音符位置。',
            title_references='audio19-title 与 audio24-title 是音乐标题画面，只用于检验音频字段与游戏帧间隔的可计算关联，不代表实际谱面。',
            note_speed='现有录制不含逐帧音符位置、判定结果或谱面时间线，无法直接计算音符速度变化。',
            audio_player='sound-1412 录制不含 audio 快照字段，只能核对日志中记录的游戏音频错误为零，不能推断声学延迟或断音次数。',
        ),
        inputs=dict(
            player_run=PLAYER_RUN,
            audio_title_runs=list(TITLE_RUNS),
            implementation='scripts/elish-performance-app/analyze.py',
        ),
    )
    return result


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = overview()
    raw = encoded(result)
    if args.write:
        RESULT.write_bytes(raw)
    require(RESULT.resolve() == RESULT and not RESULT.is_symlink() and RESULT.read_bytes() == raw, '结果与复算不符')
    print('playback reproduced', hashlib.sha256(raw).hexdigest())
    player = result['player']
    for source in ('app', 'screen'):
        frame = player['frames'][source]
        slots = player['cadence_refresh_slots'][source]['refresh_slots']
        print(source, 'fps', frame['fps'], 'mean_us', frame['interval_us']['mean'], 'p99_us', frame['interval_us']['p99'],
              'changes_2x', frame['changes_2x'], 'slots', slots)
    print('player audio', player['audio'])
    for row in result['title_references']:
        selected = {key: value for key, value in row['correlations'].items()
                    if key in ('written_minus_taken_ms_vs_app_mean_interval_us',
                               'written_minus_taken_ms_vs_screen_mean_interval_us',
                               'taken_minus_timeline_ms_vs_app_mean_interval_us')}
        print(row['run'], 'timing', row['audio']['timing_samples'], selected)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

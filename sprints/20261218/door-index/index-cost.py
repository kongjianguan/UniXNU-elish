import argparse
import json
from pathlib import Path
import re
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'door-draw'))
import hotspots
from hotspots import measure

HOST = runpy.run_path(str(hotspots.PROFILE / 'host-cost.py'))
COUNTERS = re.compile(r'detail indexed compact=(\d+) fallback=(\d+)')


def compact_counts(events, required):
    rows = []
    for event in events:
        if not event['detail'].startswith('detail indexed'):
            continue
        match = COUNTERS.fullmatch(event['detail'])
        measure.require(match is not None, '索引计数器格式变化')
        row = dict(ticks=event['ticks'], compact=int(match[1]), fallback=int(match[2]))
        if rows:
            measure.require(row['ticks'] > rows[-1]['ticks'], '索引时钟不递增')
            HOST['delta'](rows[-1], row)
        rows.append(row)
    if not rows and not required:
        return None
    measure.require(len(rows) >= 3, '索引计数器缺失或样本不足')
    delta = HOST['delta'](rows[0], rows[-1])
    total = delta['compact'] + delta['fallback']
    measure.require(total > 0 and (not required or delta['compact'] > 0), '没有目标绘制')
    return dict(snapshots=len(rows), compact=delta['compact'], fallback=delta['fallback'],
                compact_pct=round(100 * delta['compact'] / total, 3),
                range_us=[round(row['ticks'] / 19.2) for row in (rows[0], rows[-1])])


def intervals(rows):
    measure.require(len(rows) >= 3, '编码样本不足')
    costs = []
    calls = 0
    for left, right in zip(rows, rows[1:]):
        measure.require(left['end'] < right['time'], '编码样本重叠或乱序')
        delta = HOST['delta'](left['method'][3], right['method'][3])
        measure.require(delta['calls'] > 0 and delta['ticks'] > 0, '缺少索引抽样')
        calls += delta['calls']
        clock = left['sample']
        costs.append(delta['ticks'] * clock['num'] / clock['den'] / 1000 / delta['calls'])
    return dict(calls=calls, intervals=len(costs), min_us=round(min(costs), 3),
                median_us=measure.median(costs), max_us=round(max(costs), 3))


def analyze(name, required):
    result = measure.run(name)
    formal = result['formal']
    full = result['full_window']
    pid = formal['pid']
    start, end = full['window_us']
    measure.require(formal['counter_span_s'] >= 300 and formal['zero_draws'] == 0 and
                    formal['screen_count'] == formal['distinct_images'] == 21 and
                    not formal['animation_interrupted'] and result['scene']['motion_detected'], '非完整运动窗口')
    folder = measure.RUNS / name
    image = Path(measure.read(folder / 'result.json')['image']['path'])
    manifest = measure.read(measure.root / image.with_name(image.parent.name + '.manifest.json'))
    patches = {Path(path).name for path in manifest['inputs'] if path.endswith('.patch')}
    measure.require(('metal-render-indexfast.patch' in patches) == required, '索引实验镜像与参数不匹配')
    if required:
        measure.require('metal-render-offset.patch' in patches and 'metal-render-nohoist.patch' not in patches,
                        '缺少 offset 基线或混入了其他实验')
    host = hotspots.host_cost(folder, 'door-window.json', 'door-state')
    measure.require(host['pid'] == pid == result['runs'][0]['pid'] and
                    host['profile_sha256'] == result['runs'][0]['input'], '编码采样来源变化')
    draws = hotspots.draw_report(name)
    measure.require(not draws['interrupted'] and draws['window_us'] == [start, end], '绘制采样窗口变化')
    hotspots.draw_groups(draws['slices'])
    events = measure.read(folder / 'door-state/profile.json')
    measure.require(all(event['pid'] == pid for event in events), '混合进程')
    frames, meters, probes = hotspots.frame_samples(events, start, end)
    gpu = hotspots.gpu_budget(frames, meters, probes | {item['seq'] for item in draws['slices']})
    window = [event for event in events if start <= event['ticks'] / 19.2 < end]
    samples = intervals(list(HOST['series'](window)))
    indexed = host['methods']['indexed']
    measure.require(samples['calls'] == indexed['calls'], '索引样本数不匹配')
    return dict(run=name, image=result['image'], pid=pid, profile=host['profile_sha256'],
                offset='metal-render-offset.patch' in patches, nohoist='metal-render-nohoist.patch' in patches,
                seconds=formal['counter_span_s'], frames=full['n'], fps=formal['completion_rate'],
                frame_us=full['frame_us'], low_1=full['low_1'], low_01=full['low_01'],
                same_throttle=full['same_throttle'],
                encoder_cpu_us=result['runs'][0]['queue']['cpu_us_per_completion']['encoder']['mean'],
                gpu_mean_us=formal['gpu_us']['mean'], gpu_clean=gpu['clean'], hot_gpu_us=gpu['medians']['hot_us'],
                host_frames=host['frames'], indexed=indexed, interval_means=samples, compact=compact_counts(window, required))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=measure.root)
    parser.add_argument('--require-fast', action='store_true', help='要求最后一场实际进入紧凑路径')
    parser.add_argument('runs', nargs='+')
    args = parser.parse_args()
    measure.root = args.root.resolve(strict=True)
    measure.RUNS = measure.root / '.local/gfx-hil'
    runs = [analyze(name, args.require_fast and name == args.runs[-1]) for name in args.runs]
    measure.require(len({row['image'] for row in runs}) == len(runs), '重复镜像')
    levels = sorted(set.intersection(*(set(row['same_throttle']) for row in runs)))
    measure.require(levels, '没有共同温控档位')
    if args.require_fast:
        measure.require(all(row['offset'] and not row['nohoist'] and row['compact'] is None for row in runs[:-1]),
                        '对照组必须为单独的 offset')
    print(json.dumps(dict(shared_throttle=levels, runs=runs), indent=2, allow_nan=False))

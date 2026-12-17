import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
from statistics import mean, median
import subprocess


metrics = runpy.run_path(str(Path(__file__).with_name('elish-run-metrics.py')))
swap_pattern = re.compile(r'\[c3-swap-us\] n=(\d+) submit=(\d+) offer=(\d+) done=(\d+) begin=(\d+) ready=(\d+) mapped=(\d+)')


def require(condition, context):
    if not condition:
        raise ValueError(context)


def distribution(values):
    ordered = sorted(values)
    return dict(count=len(values), mean_us=round(mean(values), 2), p50_us=median(values),
                p99_us=ordered[(99 * len(values) - 1) // 100], max_us=ordered[-1])


def stages(swaps, blanks):
    delays = {key: [] for key in ('submit_to_begin', 'begin_to_ready', 'ready_to_mapped', 'mapped_to_offer', 'offer_to_done')}
    residual = []
    overlap = 0
    for i, (number, submit, offer, done, begin, ready, mapped) in enumerate(swaps):
        if number in blanks:
            require(begin == ready == mapped == 0 and submit < offer == done, number)
            continue
        stamps = [submit, begin, ready, mapped, offer, done]
        require(0 < submit and stamps == sorted(stamps), number)
        for series, first, last in zip(delays.values(), stamps[:-1], stamps[1:], strict=True):
            series.append(last - first)
        if i and swaps[i - 1][0] not in blanks:
            previous = swaps[i - 1][3]
            overlap += submit < previous
            residual.append(done - previous - max(0, ready - max(previous, begin)))
    waits = delays['begin_to_ready']
    return dict(stages={k: distribution(v) for k, v in delays.items()},
                waits_over_50ms=sum(x > 50000 for x in waits),
                waits_over_120hz_period=sum(120 * x > 1000000 for x in waits),
                overlapping_submissions=overlap, interval_outside_current_wait=distribution(residual),
                outside_wait_over_8600us=sum(x > 8600 for x in residual))


def pixels(path, crop):
    data = subprocess.check_output(['magick', path, '-crop', crop, '+repage', '-depth', '8', 'rgb:-'])
    width, height = map(int, crop.split('+', 1)[0].split('x'))
    require(len(data) == 3 * width * height, crop)
    colors = Counter(zip(data[::3], data[1::3], data[2::3], strict=True))
    color, count = colors.most_common(1)[0]
    return dict(crop=crop, pixels=colors.total(), distinct=len(colors), mode=color, mode_count=count)


def orientation(folder):
    baseline = json.loads((folder / 'results.json').read_text())
    raw = Path(baseline['raw_log']).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == baseline['raw_sha256'], folder)
    lines = raw.decode(errors='replace').splitlines()
    errors = []
    windows, _ = metrics['parse_windows'](list(enumerate(lines, 1)), errors)
    require(not errors, errors)
    samples = [tuple(map(int, m.groups())) for line in lines if (m := swap_pattern.fullmatch(line))]
    result = {}
    for name in ('continuous', 'continuousWide'):
        w, = [w for w in windows if w['name'] == name]
        reference, = [w for w in baseline['windows'] if w['name'] == name]
        batch = [s for s in samples if w['start_us'] <= s[3] < w['end_us']]
        require(len(batch) == reference['timed_swaps'] == w['retires'], name)
        require(all(b[3] > a[3] for a, b in zip(batch, batch[1:])), name)
        stats = stages(batch, set())
        waits = [s[5] - s[4] for s in batch]
        require(round(mean(waits), 1) == reference['mean_stage_us']['fence'], name)
        require(w['mean_us'] == reference['mean_us'], name)
        result[name] = dict(mean_us=w['mean_us'], on_time=w['on_time'], intervals=w['intervals'], **stats)
    return dict(console_sha256=baseline['raw_sha256'], windows=result)


def inspect(folder):
    def load(name):
        return json.loads((folder / name).read_text())

    result = load('results.json')
    console = Path(result['source'])
    raw = console.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == result['console_sha256'], console)
    text = raw.decode(errors='replace')
    lines = text.splitlines()
    report = metrics['measure'](console, text)
    report['budget_violations'] = metrics['check_budgets'](report, ['gpu_faults=0'])
    require(report == load('gpu.json'), 'full log replay')
    window, = report['windows']
    expected, = result['windows']
    timing, = load('timing.json')
    start, end = window['start_us'], window['end_us']
    first, = [i for i, s in enumerate(lines, 1) if metrics['WINDOW_START'].fullmatch(s)]
    last, = [i for i, s in enumerate(lines, 1) if metrics['WINDOW_END'].fullmatch(s)]
    require(first < last and end - start == expected['duration_us'], 'window boundaries')
    selected = []
    kicks = []
    snapshots = {}
    switches = []
    issued = []
    damaged = []
    for i, line in enumerate(lines, 1):
        if line.startswith('[c3-swap-us]'):
            match = swap_pattern.fullmatch(line)
            require(match, f'incomplete swap at {i}')
            swap = tuple(map(int, match.groups()))
            if start <= swap[3] < end:
                require(first < i < last, f'swap outside serial window at {i}')
                selected.append(swap)
        if line.startswith(('[c3-display] prepare ', '[c3-display] vsync ')) and not metrics['DISPLAY'].fullmatch(line):
            damaged.append(i)
        if not first < i < last:
            continue
        if line.startswith('[c3-gpu-fault2]'):
            kicks.append(int(re.search(r' ust=(\d+)/', line)[1]))
        elif line.startswith('[c3-gpu-fault]'):
            fence, status, rp, wp = re.search(r' f=(\d+) st=\d+ rbbm=(\w+)/.* rp=(\w+) wp=(\w+) ', line).groups()
            if int(fence):
                snapshots[int(fence)] = (bool(int(status, 16) & (1 << 23)), int(rp, 16) == int(wp, 16))
        elif line.startswith('[c3-gpu-diag]'):
            switches.append(list(map(int, re.search(r' tsw=(\d+)/(\d+)/(\d+) ', line).groups())))
            issued.append(int(re.search(r' f=1:(\d+)/', line)[1]))
    require(len(selected) == window['retires'] == expected['frames'] == timing['records'], 'frame count')
    require(all(b[0] == a[0] + 1 and b[3] > a[3] for a, b in zip(selected, selected[1:])), 'swap sequence')
    require(all(b >= a for a, b in zip(kicks, kicks[1:])), 'GPU intervention counter decreased')
    require(len(issued) > 1 and all(b >= a for a, b in zip(issued, issued[1:])), 'GPU submission counters')
    require(not any(s[2] for s in switches), 'GPU address space switch errors')
    require(all(i > last for i in damaged), 'damaged display record before window end')
    blanks = set(timing['blank_swaps'])
    direct = stages(selected, blanks)
    wait = direct['stages']['begin_to_ready']
    require(wait['count'] == timing['valid_waits'] and wait['mean_us'] == timing['fence_mean_us']
            and direct['waits_over_50ms'] == timing['fence_over_50ms'], 'wait replay')
    intervals = distribution([b[3] - a[3] for a, b in zip(selected, selected[1:])])
    require(intervals['p99_us'] == expected['swap_p99_us'], 'swap p99')
    process, = load('timeline.json')['processes']
    require([process['pid']] == result['process']['pids'], 'game PID')
    display_fps = round(len(selected) * 1000000 / (end - start), 4)
    require(display_fps == expected['display_fps'], 'display rate')
    draws = {}
    for event in process['readbacks']:
        if match := re.match(r'pass 1 run: draws (\d+)\.\.(\d+) \| Unlit/Text ', event['detail']):
            draws.setdefault(event['cb'], []).extend(range(int(match[1]), int(match[2]) + 1))
    notice = folder / 'maintenance-land.png'
    require(subprocess.check_output(['magick', 'identify', '-format', '%wx%h', notice]) == b'640x400', notice)
    return dict(console_sha256=result['console_sha256'], boot=process['boot_uuid'], pid=process['pid'],
                window_lines=[first, last], malformed_display_lines=damaged, full_log_errors=report['errors'],
                global_display_fps=display_fps, gameplay_fps=None, full_log_pass=not report['errors'] and not report['budget_violations'],
                swap_ids=[selected[0][0], selected[-1][0]], blank_swaps=sorted(blanks), intervals=intervals,
                observed_kick_counter_range=[kicks[0], kicks[-1]] if kicks else None,
                distinct_stall_fences=len(snapshots), busy_snapshots=sum(busy for busy, _ in snapshots.values()),
                equal_ring_pointers=sum(equal for _, equal in snapshots.values()),
                table_switches_first_last=[switches[0], switches[-1]], issued_first_last=[issued[0], issued[-1]],
                cpu_switch_delta=switches[-1][1] - switches[0][1], submitted_delta=issued[-1] - issued[0],
                fence_targets=text.count('[bd-fence]'), job_records=text.count('[bd-job]'), **direct,
                text_draws=draws, first_pass_input_readbacks=sum('pass 1 input texture ' in e['detail']
                                                               for e in process['readbacks']),
                notice={k: pixels(notice, crop) for k, crop in [('header', '28x11+87+68'),
                         ('button', '29x11+306+317'), ('body', '425x20+107+154')]})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', type=Path, nargs='+')
    parser.add_argument('--orientation', type=Path)
    args = parser.parse_args()
    report = {str(run): inspect(run) for run in args.runs}
    if args.orientation:
        report[str(args.orientation)] = orientation(args.orientation)
    print(json.dumps(report, indent=2))

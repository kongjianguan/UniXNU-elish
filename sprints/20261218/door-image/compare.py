import json
from pathlib import Path
import re
import runpy
import sys


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sprints/20261217/door-profile'))
import measure
from device import digest, live, metrics, read, require, watchdog


observation = runpy.run_path(str(ROOT / 'sprints/20261216/r45-watchdog-900/frames.py'))['observation']
display = runpy.run_path(str(ROOT / 'scripts/bangdream-offline.py'))
capture = re.compile(r'\[bd-capture\] pitch=6400 scale=4 size=400x640 rgb=\d+ error=0')


def swap_cost(lines, frames):
    swaps = []
    for line in lines.splitlines():
        if not line.startswith('[c3-swap-us]'):
            continue
        match = display['swap_pattern'].fullmatch(line)
        require(match, 'invalid swap record')
        swap = tuple(map(int, match.groups()))
        require(frames['start_us'] <= swap[3] < frames['end_us'], 'swap outside window')
        if swaps:
            require(swap[0] == swaps[-1][0] + 1 and swap[3] > swaps[-1][3], 'swap sequence')
        swaps.append(swap)
    require(len(swaps) == frames['compositor_delta'] and len(swaps) > 1, 'swap count')
    costs = display['stages'](swaps, set())
    gaps = []
    for previous, current in zip(swaps, swaps[1:]):
        number, submit, _, done, begin, ready, _ = current
        duration = done - previous[3]
        submission = submit - previous[1]
        prior = previous[3] - previous[1]
        gaps.append(dict(number=number, interval_us=duration, submit_interval_us=submission,
                         previous_us=prior, current_us=done - submit, fence_us=ready - begin))
    for threshold in (50000, 100000):
        group = [gap for gap in gaps if gap['interval_us'] > threshold]
        costs[f'over_{threshold // 1000}ms'] = dict(
            n=len(group), long_submissions=sum(gap['submit_interval_us'] > 50000 for gap in group),
            means={key: measure.mean(gap[key] for gap in group) for key in gaps[0] if key != 'number'} if group else {})
    costs['worst'] = max(gaps, key=lambda gap: gap['interval_us'])
    return costs


def intervals(lines, pid, data):
    rows = []
    shots = []
    for line in lines.splitlines():
        if line.startswith('[bd-capture]'):
            require(capture.fullmatch(line), 'failed screen capture or changed dimensions')
            shots.append(len(rows))
        if not line.startswith('[elish-game-frame]'):
            continue
        row = measure.game.fullmatch(line)
        require(row and int(row[1]) == pid and int(row[7]) == 7 and int(row[6]) > 0, 'invalid frame or PID')
        rows.append(tuple(map(int, row.groups()[1:5])))
    require(len(shots) == 21 and len(set(shots)) == 21, 'capture markers')
    require(len(rows) == data['n'] and [rows[0][0], rows[-1][0]] == data['seq'], 'window sequence')
    require(all(right[0] == left[0] + 1 and right[1] > left[1] for left, right in zip(rows, rows[1:])),
            'discontinuous frame records')
    pairs = [(right[1] - left[1], right[2], right[3]) for left, right in zip(rows, rows[1:])]
    distance = [min(abs(index - shot) for shot in shots) for index in range(1, len(rows))]
    nearby = [pair for pair, delta in zip(pairs, distance) if delta <= 5]
    far = [pair for pair, delta in zip(pairs, distance) if delta > 5]

    def group(values):
        if not values:
            return dict(n=0)
        duration, schedule, gpu = map(measure.mean, zip(*values))
        return dict(n=len(values), interval_us=duration, schedule_us=schedule, gpu_us=gpu)

    def tail(values):
        return dict(n=len(values), over_50ms=sum(pair[0] > 50000 for pair in values),
                    over_100ms=sum(pair[0] > 100000 for pair in values))

    return dict(n=len(pairs), within_16667_us=sum(pair[0] <= 16667 for pair in pairs),
                near_capture=tail(nearby), away_from_capture=tail(far),
                over_100ms=group([pair for pair in pairs if pair[0] > 100000]),
                min_gpu_us=min(row[3] for row in rows),
                over_50ms=group([pair for pair in pairs if pair[0] > 50000]),
                other=group([pair for pair in pairs if pair[0] <= 50000]))


def sample(folder, *, truncated=False):
    path = folder / 'console.log'
    raw = path.read_text(errors='replace')
    pid, lines, frames = observation(folder, raw, False)
    data = measure.segment(raw, pid, frames['start_us'], frames['end_us'])
    require(data['compositor_count'] == frames['compositor_delta'], 'compositor count')
    if truncated:
        require(digest(path) == 'c718b20a1e772c02f55cb8cbde191e9e9718ffe206dc43bc2487eaa002afbf79'
                and raw.endswith('[c3-gui] watchdog deadline r'), 'unexpected diagnostic source')
        watchdog.check_serial(raw, 900, finished=False)
        require(read(folder / 'timing.json')['returned_ns'] > 0, 'missing return timestamp')
        frames.update(pid=pid, completion_rate=data['completion_rate'], completions=data['n'], low_1pct=data['low_1'],
                      low_01pct=data['low_01'], compositor_rate=data['compositor_rate'])
    else:
        frames = measure.formal(folder, 'door-samples.jsonl', False, None, None, None)
        require(not frames['animation_interrupted'] and not frames['missing_seconds'] and not frames['zero_draws'], 'interruption')
        require(data['n'] == frames['completions'] and data['seq'] == frames['seq'] and
                data['completion_rate'] == frames['completion_rate'], 'inconsistent frame counts')
    require(frames['screen_count'] == frames['distinct_images'] == 21 and frames['panel_hz'] == 120, 'incomplete window')
    report = metrics['measure'](path, raw)
    refused = [int(value) for value in re.findall(r'\[c3-gpu-memory\].*? refused=(\d+)', raw)]
    require(refused, 'no memory records')
    return dict(run=folder.name, log=digest(path), pid=frames['pid'], seconds=frames['counter_span_s'],
                fps=frames['completion_rate'], frames=data['n'], low_1=frames['low_1pct'], low_01=frames['low_01pct'],
                seq=data['seq'], intervals=intervals(lines, pid, data), swap=swap_cost(lines, frames),
                frame_us=data['frame_us'], gpu_us=data['gpu_us'], schedule_us=data['schedule_us'],
                compositor=frames['compositor_rate'], panel_hz=frames['panel_hz'], screenshots=frames['distinct_images'],
                same_throttle=data['same_throttle'], tsens_c=data['tsens_c'], gpu=report['gpu'], refused=max(refused),
                telemetry_errors=report['errors'])


def current(run, mode):
    require(live['RUN_ID'].fullmatch(run), 'invalid run')
    folder = measure.RUNS / run
    truncated = run == 'win73nh01'
    if truncated:
        job = read(ROOT / '.local/hil-queue/win73nh01.json')
        require(job['state'] == 'blocked' and job['problem'] == '串口未覆盖 R45 的最后一个采样周期和到期记录', 'queue diagnostic')
        evidence = read(ROOT / 'sprints/20261218/live-upstream-win73nh01/results.json')['nodes']['P0-UPSTREAM-GFX']['evidence']
        files = {Path(name).name: value for name, value in evidence.items() if not name.endswith('/pregate.json')}
        require({'console.log', 'door-window.json', 'timing.json', 'win-hil.log'} <= files.keys(), 'diagnostic inventory')
    else:
        result = read(folder / 'result.json')
        job, files = result['job'], result['files']
        require(job['state'] in ('captured', 'failed') and job['recovery'] == 'watchdog' and job['windows'] == 1,
                'missing capture or watchdog')
    require(job['name'] == run and job['tasks'] == ['yuanshen-door'], 'unexpected job')
    for name, expected in files.items():
        require(digest(live['checked_path'](folder, name)) == expected, name)
    app = read(folder / 'door-application.json')
    require(app == dict(identifier='com.miHoYo.Yuanshen', version='7.3.0', build='1277', executable='Yuanshen'), 'game build')
    stage = ROOT / '.local/images' / job['tag']
    image = stage / (job['tag'] + '-debug-hil.img')
    manifest = read(stage / (job['tag'] + '.manifest.json'))
    gate = stage / run / 'pregate.json'
    session, = (ROOT / 'sprints').glob(f'????????/live-upstream-{run}/session.json')
    doc = read(session)
    require(doc['commit'] == job['commit'] and doc['run_id'] == run and digest(gate) == job['gate_sha256'] and
            doc['image'] == live['inspect_image'](ROOT, image, False) and job['sha256'] == manifest['image_sha256']
            and manifest['graphics_mode'] == mode, 'build binding')
    live['check_gate'](live['Plan'](ROOT).nodes['P0-UPSTREAM-GFX'], doc, read(gate))
    row = sample(folder, truncated=truncated)
    if truncated:
        row['telemetry_errors'].append(job['problem'])
    else:
        require(read(folder / 'door-frames.json') == measure.formal(folder, 'door-samples.jsonl', False, None, None, None),
                'frame replay')
        require(row['telemetry_errors'] == job['problems'] and (job['state'] == 'captured') == (not job['problems']),
                'inconsistent queue diagnostic')
    row.update(mode=mode, image=job['sha256'], queue=job['state'])
    return row, manifest


def compare(names):
    require(1 <= len(names) <= 2 and len(set(names)) == len(names), 'expected offset [nohoist]')
    baseline = Path('/mnt/d/workspace/git_repo/UniXNU-elish/.local/gfx-hil/door73at')
    rows = [sample(baseline)]
    require((rows[0]['frames'], rows[0]['fps']) == (7940, 26.426), 'reference mismatch')
    controls = []
    for name, mode in zip(names, ('offset', 'nohoist')):
        row, manifest = current(name, mode)
        rows.append(row)
        controls.append(manifest)
    if len(controls) == 2:
        left, right = controls
        for key in ('baseline_sha256', 'kernel_sha256', 'args', 'turnip', 'service', 'commit'):
            require(left[key] == right[key], 'control changed: ' + key)
        require(left['metal'] != right['metal'], 'identical Metal')
    levels = sorted(set.intersection(*(set(row['same_throttle']) for row in rows)))
    return dict(diagnostic_only=any(row['telemetry_errors'] for row in rows), shared_throttle=levels, target_fps=60, runs=rows)


if __name__ == '__main__':
    print(json.dumps(compare(sys.argv[1:]), indent=2, allow_nan=False))

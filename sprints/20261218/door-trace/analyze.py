import hashlib
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HOT = runpy.run_path(str(HERE.parent / 'door-draw/hotspots.py'))
COMPARE = runpy.run_path(str(HERE.parent / 'door-image/compare.py'))
measure = HOT['measure']
host = runpy.run_path(str(HOT['PROFILE'] / 'host-cost.py'))
history = Path('/mnt/d/workspace/git_repo/UniXNU-elish/.local/gfx-hil/door73at')
current = measure.RUNS / 'win73trace01'


def throttle_five(lines, events, frames, meters, excluded, start, end):
    return throttle_cost(lines, events, frames, meters, excluded, start, end, level=5)


def throttle_cost(lines, events, frames, meters, excluded, start, end, *, level):
    completions = []
    sensors = []
    pending = []
    for line in lines.splitlines():
        if match := measure.game.fullmatch(line):
            time = int(match[3])
            if completions and time - completions[-1] < 500000:
                sensors.extend((completions[-1], time, valid) for valid in pending)
            pending.clear()
            completions.append(time)
        if sensor := measure.thermal.match(line):
            pending.append(sensor[3] == '1' and sensor[4] == str(level))
    spans = []
    for left, right in zip(sensors, sensors[1:]):
        if not (left[2] and right[2] and right[1] - left[0] <= 4000000):
            continue
        if spans and spans[-1][1] == left[0]:
            spans[-1] = (spans[-1][0], right[0])
        elif left[1] < right[0]:
            spans.append((left[1], right[0]))

    def inside(first, last):
        return any(begin <= first <= last <= stop for begin, stop in spans)

    def count(first, last):
        return sum(first <= value < last for value in completions)

    samples = list(host['series']([row for row in events if start <= row['ticks'] / 19.2 < end]))
    elapsed = dict.fromkeys(host['methods'], 0)
    intervals = covered = 0
    for left, right in zip(samples, samples[1:]):
        if not inside(left['time'], right['end']):
            continue
        intervals += 1
        covered += count(left['time'], right['time'])
        for row in (left, right):
            measure.require((row['sample']['num'], row['sample']['den']) == (625, 12), 'sample clock')
        for index, name in enumerate(host['methods']):
            elapsed[name] += host['delta'](left['method'][index], right['method'][index])['ticks']
    measure.require(covered > 0, f'no host intervals in throttle {level}')
    cpu = []
    for row in events:
        if row['detail'].startswith('detail threads '):
            fields = measure.fields(row['detail'][7:])
            last = fields['time']
            first = last - fields['span']
            if inside(first, last):
                values = [int(field[8:]) for field in row['detail'].split() if field.startswith('encoder=')]
                if values:
                    cpu.append(sum(values) / count(first, last))
    matched = [frame for frame in frames if inside(min(step['time'] for step in frame), max(step['time'] for step in frame))]
    return dict(host_intervals=intervals, frames=covered, methods_us={name: round(ticks * 32 / 19.2 / covered, 3)
                for name, ticks in elapsed.items()}, encoder_samples=len(cpu), encoder_us=measure.mean(cpu),
                gpu=HOT['gpu_budget'](matched, meters, excluded))


def programs(events):
    codes = {}
    for row in events:
        if not row['detail'].startswith('detail code '):
            continue
        fields = measure.fields(row['detail'][7:])
        key = fields['slot'], fields['draw']
        measure.require(key not in codes and fields['early'] == 0, 'duplicate or unexpected draw')
        del fields['seq']
        codes[key] = fields
    measure.require(len(codes) == 441, 'incomplete shader samples')
    return hashlib.sha256(json.dumps([codes[key] for key in sorted(codes)], sort_keys=True).encode()).hexdigest()


def bindings(events, raw, pid, start, end, offset):
    points = []
    moves = []
    for event in events:
        time = event['ticks'] / 19.2
        if not start <= time < end:
            continue
        text = event['detail']
        if text.startswith('detail reuse '):
            points.append((time, measure.fields(text[7:])))
        if text.startswith('detail offset '):
            moves.append((time, measure.fields(text[7:])['moves']))
    measure.require(len(points) >= 2 and len(moves) == (len(points) if offset else 0), 'missing counters')
    for (time, row), (stamp, count) in zip(points, moves):
        measure.require(0 <= stamp - time < 100000 and 0 <= count <= row['checked'], 'unpaired counters')
        row['moves'] = count
    for (before, left), (after, right) in zip(points, points[1:]):
        measure.require(before < after and left.keys() == right.keys() and all(right[key] >= left[key] for key in left),
                        'counter rollback')
    (first, left), (last, right) = points[0], points[-1]
    frames = [int(row[2]) for line in raw.splitlines() if (row := measure.game.fullmatch(line))
              and int(row[1]) == pid and first <= int(row[3]) < last]
    measure.require(frames and len(frames) == frames[-1] - frames[0] + 1, 'missing completions')
    delta = {key: right[key] - left[key] for key in sorted(left)}
    skipped = sum(delta[key] for key in ('buffers', 'textures', 'samplers', 'states'))
    measure.require(0 < skipped <= delta['checked'] - delta.get('moves', 0), 'binding totals')
    return dict(points=len(points), frames=len(frames), delta=delta, skipped_per_frame=round(skipped / len(frames), 3),
                moved_per_frame=round(delta['moves'] / len(frames), 3) if offset else None)


def analyze(folder, profile, expected):
    measure.require(measure.digest(profile) == expected, 'profile mismatch')
    offset = folder == current
    sample = COMPARE['current'](folder.name, 'offset')[0] if offset else COMPARE['sample'](folder)
    measure.require(not sample['telemetry_errors'] and not sample['refused'], 'telemetry error')
    raw = (folder / 'console.log').read_text(errors='replace')
    window = measure.read(folder / 'door-window.json')
    events = measure.read(profile)
    pid = window['pid']
    measure.require(all(row['pid'] == pid for row in events), 'profile owner')
    analysis = measure.analyze(folder, raw, window, profile, [1])
    start, end = analysis['window']
    stage, = analysis['stages']
    frames, meters, counters = HOT['frame_samples'](events, start, end)
    probes = [measure.fields(row['detail'][7:]) for row in events if row['detail'].startswith('detail slicePass ')]
    measure.require(sorted(row['slot'] for row in probes) == list(range(12)) and
                    len({row['seq'] for row in probes}) == 12, 'incomplete drawing probes')
    excluded = counters | {row['seq'] for row in probes}
    budget = HOT['gpu_budget'](frames, meters, excluded)
    owner, lines, _ = COMPARE['observation'](folder, raw, False)
    measure.require(owner == pid, 'window owner')
    same = throttle_five(lines, events, frames, meters, excluded, start, end)
    scene = measure.scene(folder, window, history / '091.png')
    measure.require(scene['motion_detected'] and not analysis['interrupted'] and not analysis['oom_us'], 'invalid scene')
    cost = HOT['host_cost'](folder, 'door-window.json', 'door-state', profile_path=profile)
    measure.require(cost['profile_sha256'] == expected and cost['pid'] == pid, 'host sample mismatch')
    return dict(run=folder.name, profile=expected, fps=sample['fps'], gpu=budget, motion=scene['motion'],
                throttle_five=same, shader_samples=programs(events),
                dimensions=[(step['size'], step['samples']) for step in stage['steps']],
                threads={key: value['mean'] for key, value in analysis['queue']['cpu_us_per_completion'].items()},
                bindings=bindings(events, raw, pid, start, end, offset), frames=cost['frames'], methods=cost['methods'])


if __name__ == '__main__':
    control = analyze(history, history / 'door-state/profile.json',
                      'b4c8a781a10d6a9bbc30bc40f96d866ea37712a3f95c1439794ef70f407ad151')
    experiment = analyze(current, ROOT / '.local/win-draw-work/trace73-01/win73trace01-profile.json',
                         '859224f8b93f699ca6f56755b0a9314194c2c6417272440f6858b4b4eacb4111')
    measure.require(control['dimensions'] == experiment['dimensions'], 'render dimensions or sampling changed')
    measure.require(control['shader_samples'] == experiment['shader_samples'], 'sampled shaders changed')
    print(json.dumps([control, experiment], indent=2, allow_nan=False))

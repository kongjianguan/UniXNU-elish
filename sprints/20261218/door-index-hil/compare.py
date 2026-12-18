import hashlib
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TRACE = runpy.run_path(str(HERE.parent / 'door-trace/analyze.py'))
INDEX = runpy.run_path(str(HERE.parent / 'door-index/index-cost.py'))
HOT, COMPARE, measure = TRACE['HOT'], TRACE['COMPARE'], TRACE['measure']
live, require, digest, read = COMPARE['live'], measure.require, measure.digest, measure.read
sys.path.insert(0, str(ROOT / 'scripts/wsl'))
import door_trace


STAGE = ROOT / '.local/win-draw-work/trace73-01'
PROFILES = {
    'win73ctl01': '34557fb7f3dbdab1c404aee7d99465698cd2976cba598c7d0ded2f71517ac3a5',
    'win73idx01': 'de4b6692308653def3327dff82cfa9c2070e2312d0b265d8d795bd1934a7c517',
}
EVENTS = {
    'win73ctl01': '75d2a1a9e1c4d44e220ea938e1c8e806d1838689673c67d272b0249a416edca4',
    'win73idx01': '554657f90626613547e126a66d4c93f79ddb868c2b00b25704fd4416717b8244',
}


def evidence(folder, job):
    session = HERE.parent / ('live-upstream-' + folder.name)
    results = read(session / 'results.json')
    node = results['nodes']['P0-UPSTREAM-GFX']
    require(digest(session / 'session.json') == results['session_sha256'] and results['recovery'] == 'watchdog'
            and node['verdict'] == 'FAIL', 'unexpected session result')
    stage = ROOT / '.local/images' / job['tag']
    for path, expected in node['evidence'].items():
        name = Path(path).name
        base = folder / 'door-state' if name in ('source.json', 'new-reports.json') else folder
        if name == 'pregate.json':
            base = stage / folder.name
        require(digest(live['checked_path'](base, name)) == expected == digest(live['checked_path'](session, path)), name)
    require(job['commit'] == '79ee89fc5ada6e8fa0b548995869565e03bdc23f' and job['name'] == folder.name
            and job['seconds'] == job['watchdog'] == 900 and not job['early'] and job['door_trace']
            and job['tasks'] == ['yuanshen-door'] and read(folder / 'timing.json')['returned_ns'] > 0, 'job binding')
    return stage, read(session / 'session.json')


def retirement(raw, events, returned):
    metrics = COMPARE['metrics']
    samples = [match for line in raw.splitlines() if (match := metrics['GUI'].fullmatch(line))]
    retired = [int(match['retires']) for line in raw.splitlines() if (match := metrics['BOOT'].fullmatch(line))]
    arrivals = [row for row in events if row['line'].startswith('[c3-gui] t=')]
    require(len(samples) == len(retired) == len(arrivals) and samples, 'missing retirement samples')
    accepted = [int(sample['accepted']) for sample in samples]
    for index, (sample, event) in enumerate(zip(samples, arrivals)):
        require(sample[0] == event['line'] and int(sample['t']) == index * 3 and event['host_ns'] < returned
                and int(sample['retired']) == retired[index] and 0 <= accepted[index] - retired[index] <= 1,
                'unpaired arrival or unexpected queue depth')
        if index:
            require(arrivals[index - 1]['host_ns'] < event['host_ns'] and accepted[index - 1] <= accepted[index]
                    and retired[index - 1] <= retired[index], 'retirement rollback')
    pending = [index for index, count in enumerate(accepted) if count != retired[index]]
    covered = sum(index + 1 < len(samples) and retired[index + 1] >= accepted[index] for index in pending)
    return dict(samples=len(samples), pending=len(pending), covered_next=covered,
                final_accepted=accepted[-1], final_retired=retired[-1], last_tick=int(samples[-1]['t']),
                return_after_last_s=round((returned - arrivals[-1]['host_ns']) / 1e9, 6))


def control(folder, job, stage, doc, raw):
    problem = '串口未覆盖 R45 的最后一个采样周期和到期记录'
    require(digest(ROOT / '.local/hil-queue/win73ctl01.json') == 'eb108d5a320ccecea6a97c3bd9392bc7251a3705b1e01a6281b0a06f83632cd1'
            and job['state'] == 'blocked' and job['problem'] == problem and not (folder / 'result.json').exists(), 'control state')
    image = stage / (job['tag'] + '-debug-hil.img')
    gate = stage / folder.name / 'pregate.json'
    manifest = read(stage / (job['tag'] + '.manifest.json'))
    require(doc['commit'] == job['commit'] and doc['run_id'] == folder.name and digest(gate) == job['gate_sha256']
            and doc['image'] == live['inspect_image'](ROOT, image, False) and job['sha256'] == manifest['image_sha256']
            and manifest['graphics_mode'] == 'offset', 'control binding')
    live['check_gate'](live['Plan'](ROOT).nodes['P0-UPSTREAM-GFX'], doc, read(gate))
    require(read(folder / 'door-application.json') == dict(identifier='com.miHoYo.Yuanshen', version='7.3.0',
                                                          build='1277', executable='Yuanshen'), 'application')
    measure.watchdog.check_serial(raw, 900, finished=False)
    try:
        measure.watchdog.check_serial(raw, 900)
    except ValueError as error:
        require(str(error) == problem, 'unexpected watchdog failure')
    else:
        raise ValueError('expected truncated control log')
    return manifest


def decode_control(binary, folder, pid):
    state = folder / 'door-state'
    source = read(state / 'source.json')
    require(source['pid'] == pid and source['new_reports'] == 0 and read(state / 'new-reports.json') == [], 'trace owner')
    files = []
    for item in source['files']:
        path = live['checked_path'](state, item['file'])
        require(path.stat().st_size == item['size'] and digest(path) == item['sha256'], item['file'])
        files.append(path)
    require([path.suffix for path in files] == ['.timesync'] + ['.tracev3'] * 3, 'trace inventory')
    rows = door_trace.decode(binary, files[0], pid, files[1:])
    encoded = (json.dumps(rows, indent=2, ensure_ascii=False) + '\n').encode()
    require(hashlib.sha256(encoded).hexdigest() == PROFILES[folder.name], 'control trace changed')
    target = STAGE / 'win73ctl01-diagnostic-profile.json'
    require(target.resolve() == target, 'diagnostic path')
    if not target.exists():
        with target.open('xb') as stream:
            stream.write(encoded)
    return target


def programs(events):
    tables = {'slice': {}, 'code': {}, 'slicePass': {}}
    status = None
    for row in events:
        text = row['detail']
        if not text.startswith(('detail slice ', 'detail code ', 'detail slicePass ', 'detail sliceStatus ')):
            continue
        kind = text.split()[1]
        fields = measure.fields(text[7:])
        if kind == 'sliceStatus':
            status = fields
            continue
        key = fields['slot'] if kind == 'slicePass' else (fields['slot'], fields['draw'])
        require(key not in tables[kind], 'duplicate probe')
        tables[kind][key] = fields
    passes, draws, codes = tables['slicePass'], tables['slice'], tables['code']
    require(status == dict(claimed=4095, published=4095, emitted=4095) and sorted(passes) == list(range(12))
            and len({item['seq'] for item in passes.values()}) == 12 and draws.keys() == codes.keys(), 'probe coverage')
    result, costs = [], []
    for slot in range(12):
        capture = passes[slot]
        _, width, height, allowed = HOT['TARGETS'][slot % 4]
        require((slot, 0) in draws, 'empty probe')
        count = draws[slot, 0]['count']
        require(count in allowed and (capture['width'], capture['height']) == (width, height), 'probe dimensions')
        group, durations = [], []
        for index in range(count):
            require((slot, index) in draws, 'missing draw')
            draw, code = draws[slot, index], codes[slot, index]
            require(draw['count'] == count and draw['seq'] == code['seq'] == capture['seq'] and draw['hash'] == code['hash']
                    and draw['seen'] == draw['tiles'] > 0 and code['early'] == 0
                    and 0 <= draw['peak'] <= draw['ns'] < draw['tiles'] * (draw['peak'] + 1), 'unmatched shader')
            group.append({key: value for key, value in code.items() if key != 'seq'})
            durations.append((draw['flags'], draw['vertices'], draw['ns']))
        require(0 < sum(duration for _, _, duration in durations) <= capture['ns'] + count, 'invalid draw time')
        result.append(group)
        costs.append(durations)
    require(sum(map(len, result)) == len(codes), 'extra probes')
    return result, costs, {item['seq'] for item in passes.values()}


def indexed(events, lines, pid, enabled):
    counts = INDEX['compact_counts'](events, enabled)
    if not enabled:
        require(counts is None, 'unexpected compact path')
        return None
    points = [row['ticks'] / 19.2 for row in events if row['detail'].startswith('detail indexed ')]
    offsets = [row['ticks'] / 19.2 for row in events if row['detail'].startswith('detail offset ')]
    require(len(points) == len(offsets) and all(0 <= stamp - offset < 100000 for offset, stamp in zip(offsets, points)),
            'unpaired compact counters')
    frames = [int(match[2]) for line in lines.splitlines() if (match := measure.game.fullmatch(line))
              and int(match[1]) == pid and points[0] <= int(match[3]) < points[-1]]
    require(frames and frames == list(range(frames[0], frames[-1] + 1)), 'compact completion coverage')
    return dict(counts, frames=len(frames), per_frame=round(counts['compact'] / len(frames), 3))


def analyze(binary, name):
    folder = measure.RUNS / name
    job = read(ROOT / '.local/hil-queue' / (name + '.json'))
    stage, doc = evidence(folder, job)
    raw = (folder / 'console.log').read_text(errors='replace')
    pid, lines, counters = COMPARE['observation'](folder, raw, False)
    experiment = name == 'win73idx01'
    if experiment:
        require(digest(folder / 'result.json') == 'd375455eb69e27fc558710b8754492fa12a41e0f05d5e3a6392510019e591673'
                and job['state'] == 'failed', 'experiment receipt')
        sample, manifest = COMPARE['current'](name, 'indexfast')
        require(sample['telemetry_errors'] == ['[c3-boot] retires disagree with [c3-gui] retired or accepted'], 'unexpected failure')
        door_trace.replay(binary, name, STAGE)
        profile = STAGE / (name + '-profile.json')
    else:
        manifest = control(folder, job, stage, doc, raw)
        profile = decode_control(binary, folder, pid)
    require(digest(profile) == PROFILES[name], 'profile binding')
    rows = read(profile)
    window = read(folder / 'door-window.json')
    scene = measure.scene(folder, window, TRACE['history'] / '091.png')
    analysis = measure.analyze(folder, raw, window, profile, [1])
    start, end = analysis['window']
    require([start, end] == [counters['start_us'], counters['end_us']] and scene['motion_detected'] and
            not analysis['interrupted'] and not analysis['oom_us'] and counters['screen_count'] == counters['distinct_images'] == 21
            and counters['panel_hz'] == 120 and all(row['pid'] == pid for row in rows), 'invalid observation')
    data = measure.segment(raw, pid, start, end)
    require(data['compositor_count'] == counters['compositor_delta'], 'compositor count')
    intervals = COMPARE['intervals'](lines, pid, data)
    require(digest(folder / 'events.jsonl') == EVENTS[name], 'arrival clock changed')
    arrivals = [json.loads(line) for line in (folder / 'events.jsonl').read_text().splitlines()]
    timing = retirement(raw, arrivals, read(folder / 'timing.json')['returned_ns'])
    shaders, costs, probes = programs(rows)
    frames, meters, excluded = HOT['frame_samples'](rows, start, end)
    gpu = HOT['gpu_budget'](frames, meters, excluded | probes)
    same = TRACE['throttle_five'](lines, rows, frames, meters, excluded | probes, start, end)
    bindings = TRACE['bindings'](rows, raw, pid, start, end, True)
    sampled = [row for row in rows if start <= row['ticks'] / 19.2 < end]
    compact = indexed(sampled, lines, pid, experiment)
    if compact:
        require(compact['snapshots'] == bindings['points'] and compact['frames'] == bindings['frames'], 'counter coverage')
    host = HOT['host_cost'](folder, 'door-window.json', 'door-state', profile_path=profile)
    batches = INDEX['intervals'](list(TRACE['host']['series'](sampled)))
    require(host['pid'] == pid and host['profile_sha256'] == PROFILES[name]
            and batches['calls'] == host['methods']['indexed']['calls'], 'host trace mismatch')
    stage_data, = analysis['stages']
    spec = [(step['size'], step['samples']) for step in stage_data['steps']]
    metrics = COMPARE['metrics']['measure'](folder / 'console.log', raw)
    result = dict(name=name, queue=job['state'], events=len(rows), pid=pid, seconds=counters['counter_span_s'],
                  telemetry_errors=metrics['errors'], gpu_status=metrics['gpu'], fps=data['completion_rate'], n=data['n'],
                  low_1=data['low_1'], low_01=data['low_01'], compositor=data['compositor_rate'], frame_us=data['frame_us'],
                  gpu_us=data['gpu_us'], schedule_us=data['schedule_us'], intervals=intervals, throttle=data['same_throttle'],
                  host_frames=host['frames'], host_indexed=host['methods']['indexed'], bindings=bindings, compact=compact,
                  gpu=gpu, throttle_five=same, draw_counts=list(map(len, shaders)), batches=batches, retirement=timing)
    return result, manifest, spec, shaders, costs


def recurring(before, after, control_times, experiment_times):
    result = {}
    for position, (step, _, _, _) in enumerate(HOT['TARGETS']):
        slots = [slot for slot in range(position, 12, 4) if before[slot] == after[slot] and
                 all(old[0] == new[0] for old, new in zip(control_times[slot], experiment_times[slot]))]
        if len(slots) < 2:
            continue
        programs_by_slot = [{(row['hash'], flags) for row, (flags, _, _) in zip(before[slot], control_times[slot])}
                            for slot in slots]
        shared = set.intersection(*programs_by_slot)

        def group(times, shader, slot):
            return [(vertices, duration) for row, (flags, vertices, duration) in zip(before[slot], times[slot])
                    if (row['hash'], flags) == shader]

        ranking, excluded = [], []
        for shader in sorted(shared):
            pairs = [(group(control_times, shader, slot), group(experiment_times, shader, slot)) for slot in slots]
            if any([row[0] for row in left] != [row[0] for row in right] for left, right in pairs):
                excluded.append(shader)
                continue
            ranking.append(dict(shader=shader, draws=[len(left) for left, _ in pairs],
                                vertices=[sum(row[0] for row in left) for left, _ in pairs],
                                control_us=measure.median(sum(row[1] for row in left) / 1000 for left, _ in pairs),
                                experiment_us=measure.median(sum(row[1] for row in right) / 1000 for _, right in pairs)))
        result[step] = dict(slots=slots, excluded=excluded, top=sorted(ranking, key=lambda item: -item['control_us'])[:3])
    return result


def compare():
    binary = STAGE / 'target/debug/bangdream-trace'
    require(digest(binary) == 'ab8929fc398cff36e93edef808916680382fec482e1b5ab7a8f2764562fedf30', 'decoder binding')
    control_row, left, spec, before, control_times = analyze(binary, 'win73ctl01')
    experiment, right, changed, after, experiment_times = analyze(binary, 'win73idx01')
    require(len(spec) == 26 and spec == changed, 'render dimensions or samples changed')
    for key in ('baseline_sha256', 'kernel_sha256', 'args', 'turnip', 'service', 'commit'):
        require(left[key] == right[key], 'changed control: ' + key)

    def patches(manifest):
        return {path: sha for path, sha in manifest['inputs'].items() if path.endswith('.patch')}

    patch = 'drivers/AdrenoMetal/bridge/metal-render-indexfast.patch'
    require(left['metal'] != right['metal'] and patch not in patches(left)
            and patches(right) == patches(left) | {patch: digest(ROOT / patch)}, 'patch set')
    matched = {slot: sum(first == second for first, second in zip(old, new))
               for slot, (old, new) in enumerate(zip(before, after)) if len(old) == len(new)}
    return dict(diagnostic_only=True, target_fps=60, steps=spec, matched_programs=matched,
                recurring=recurring(before, after, control_times, experiment_times),
                comparable=sum(len(before[slot]) for slot in matched), runs=[control_row, experiment])


if __name__ == '__main__':
    with door_trace.reserve():
        print(json.dumps(compare(), indent=2, ensure_ascii=False, allow_nan=False))

import argparse
import json
import re
import shutil

from arm64 import COST, PC, STAGE, functions
from compare import COMPARE, HOT, TRACE, digest, live, measure, programs, read, require, retirement
from door_inputs import BUILDS, PAIR, ROOT, reserve
from door_slotmask import LABELS, PINS
import door_trace
from native import LIBRARY, TARGET, checked


RUNS = {'win73base01': ('offset', '4bb86d2cc4a96f23dc77c664870cc5fabef3f313f75208e4d865b06eeef8f318'),
        'win73sm01': ('slotmask', '6efbb118c1b39334a0ec473596d88f7411603c5a65842aaf58913e16a5c4de82')}
BUILD = '9a21f05a2ef5b0a577bb62c1da12a954de1f3067'
DECODER = ROOT / '.local/win-draw-work/trace73-01/target/debug/bangdream-trace'


def linked(mode, manifest):
    index = int(mode == 'slotmask')
    folder = PAIR['WORK'] / LABELS[index]
    receipt = folder / 'build.json'
    require(digest(receipt) == BUILDS['slotmask'][index] == manifest['inputs'][str(receipt.relative_to(ROOT))], 'build')
    record = read(receipt)
    bundle = folder / 'NativeAdrenoMetal.bundle'
    require(record['mode'] == mode and PAIR['verify_metal'](bundle) == (manifest['metal'], manifest['turnip']), 'signature')
    binary = checked(bundle / 'NativeAdrenoMetal', record['files']['NativeAdrenoMetal']).read_bytes()
    archive = STAGE / PINS[mode][0] / TARGET / 'release' / LIBRARY
    require(manifest['inputs'][str(archive.relative_to(ROOT))] == record['rust'], 'archive binding')
    objects = functions(checked(archive, record['rust']).read_bytes(), 523)
    result = {}
    for method in ('draw_rebound', 'draw_resident'):
        member, start, end, _ = objects[method]
        (position, size), = [value for name, value in record['layout'].items() if name.endswith(method)]
        text, relocations = PC['text_section'](member)
        count = PC['match'](binary[position:position + size], text, start, relocations)
        require(size == end - start and count == size // 4 - sum(start <= pos < end for pos in relocations), method)
        result[method] = dict(position=position, size=size, checked=count)
    return result


def evidence(folder, window, tag):
    session, = (ROOT / 'sprints').glob('????????/live-upstream-' + folder.name)
    target = session / '.local'
    require(target.resolve() == target, 'evidence path')
    target.mkdir(exist_ok=True)
    paths = [ROOT / '.local/images' / tag / folder.name / 'pregate.json', folder / 'console.log',
             folder / 'door-window.json', folder / 'win-hil.log', folder / 'timing.json', folder / 'recognition.jsonl',
             folder / 'door-state/source.json', folder / 'door-state/new-reports.json']
    for name in ('door-frames.json', 'metrics.json'):
        if (folder / name).exists():
            paths.append(folder / name)
    for row in window['samples']:
        paths.append(checked(folder / row['file'], row['sha256']))
    result = {}
    for source in paths:
        dest = target / source.name
        require(source.resolve() == source and dest.resolve() == dest and source.stat().st_size <= 20000000,
                'unsafe or oversized evidence')
        if not dest.exists():
            with source.open('rb') as original, dest.open('xb') as output:
                shutil.copyfileobj(original, output)
        require(digest(dest) == digest(source), 'evidence mismatch')
        if dest.suffix != '.png' or dest.name in (window['samples'][0]['file'], window['samples'][-1]['file']):
            result['.local/' + source.name] = digest(dest)
    return result


def hardware(events, frames, meters, measured, start, end):
    logs = [row['detail'] for row in events]
    passes = [measure.fields(text) for text in logs if text.startswith('render seq=')]
    costs = measure.work_cost(logs, passes, meters, start, end)
    require(costs and not costs['incomplete'], 'incomplete counters')
    steps = {row['seq']: index for frame in frames for index, row in enumerate(frame, 1)}
    result = {}
    unanchored = []
    for group in costs['groups']:
        sequence = group['sequence']
        anchors = [steps[seq] for seq in sequence if seq in steps]
        if not anchors:
            unanchored.append((group['size'], group['shader'], len(sequence)))
            continue
        if not set(anchors).intersection(HOT['HOT']):
            continue
        step, = set(anchors)
        signature = group['size'], group['samples'], group['shader'], group['color']
        positions = {index for frame in frames for index, row in enumerate(frame, 1)
                     if (row['size'], row['samples'], row['hash'], row['color']) == signature}
        require(positions == {step} and set(sequence) <= measured and step not in result, 'ambiguous hot pass')
        result[step] = dict(anchors=len(anchors), samples=len(sequence), shader=group['shader'],
                            **{field: group['median'][field] for field in ('mhz', 'draws', 'fragments_per_pixel',
                               'per_sample', 'texels_per_fragment', 'alu_per_quad', 'tp_read_bytes')})
    return dict(hot=result, missing=sorted(set(HOT['HOT']) - result.keys()), unanchored=unanchored)


def diagnostic(folder, job, raw, pid, lines, clock, decoder):
    name = folder.name
    problem = '串口未覆盖 R45 的最后一个采样周期和到期记录'
    require(name == 'win73base01' and job['state'] == 'blocked' and job['problem'] == problem
            and not (folder / 'result.json').exists(), 'not the truncated control')
    pins = {
        ROOT / '.local/hil-queue/win73base01.json': '775f2511acafa3f19d48bd529209822cce6bd6d43aababbb8e8f6fd3d41b01d6',
        folder / 'console.log': 'f4800ca8687c1222dac438f91f79a9168c06034f9fe42db46ff9e7c49d7656d1',
        folder / 'door-window.json': '197c2244a6db78c0d3c10feb106a197635c7a838ca37504b8676420c558fd139',
        folder / 'door-state/source.json': 'd1e9154522882fa985ea1355d0652e0558de82e1e29467013ef99163e079c4b3',
        folder / 'door-state/new-reports.json': '712bade8e2356a8d1058f30af0ab266a0b255e35f2117627ce5d233419717647',
        folder / 'events.jsonl': '023791d2e0b217893e9195ed0e60ecad3b571c3fa433e39cf407b8e39cb1b4ff',
        folder / 'timing.json': '1d17522605e71e2406f1a7bc678669b8e6822151bdca6181e0e927fcc6861877',
        folder / 'win-hil.log': '153bb12df353ac2ff5529a2b3ac4490d3bb08c64fe4ff09019b23192ff606f0a',
    }
    for path, expected in pins.items():
        checked(path, expected)
    stage = ROOT / '.local/images' / job['tag']
    image = stage / (job['tag'] + '-debug-hil.img')
    manifest = read(stage / (job['tag'] + '.manifest.json'))
    session = read(ROOT / 'sprints/20261219/live-upstream-win73base01/session.json')
    gate = checked(stage / name / 'pregate.json', job['gate_sha256'])
    require(session['image'] == live['inspect_image'](ROOT, image, False) and session['run_id'] == name and
            session['commit'] == BUILD and manifest['graphics_mode'] == 'offset' and read(folder / 'timing.json')['returned_ns'] > 0,
            'diagnostic binding')
    live['check_gate'](live['Plan'](ROOT).nodes['P0-UPSTREAM-GFX'], session, read(gate))
    require(read(folder / 'door-application.json') == dict(identifier='com.miHoYo.Yuanshen', version='7.3.0',
            build='1277', executable='Yuanshen'), 'application')
    measure.watchdog.check_serial(raw, 900, finished=False)
    try:
        measure.watchdog.check_serial(raw, 900)
    except ValueError as error:
        require(str(error) == problem, 'unexpected watchdog failure')
    else:
        raise ValueError('not the original incomplete capture')
    data = measure.segment(raw, pid, clock['start_us'], clock['end_us'])
    require(data['compositor_count'] == clock['compositor_delta'] and clock['panel_hz'] == 120 and
            clock['distinct_images'] == 21, 'diagnostic window')
    state = folder / 'door-state'
    source = read(state / 'source.json')
    require(source['pid'] == pid and source['new_reports'] == len(read(state / 'new-reports.json')) == 1, 'trace owner')
    files = []
    for item in source['files']:
        path = live['checked_path'](state, item['file'])
        require(path.stat().st_size == item['size'] and digest(path) == item['sha256'], item['file'])
        files.append(path)
    require([path.suffix for path in files] == ['.timesync'] + ['.tracev3'] * 4, 'trace inventory')
    events = door_trace.decode(decoder, files[0], pid, files[1:])
    profile = STAGE / (name + '-diagnostic-profile.json')
    require(profile.resolve() == profile, 'profile path')
    if not profile.exists():
        with profile.open('x') as output:
            json.dump(events, output, indent=2, ensure_ascii=False)
            output.write('\n')
    require(read(profile) == events, 'profile mismatch')
    metrics = COMPARE['metrics']['measure'](folder / 'console.log', raw)
    refused = [int(value) for value in re.findall(r'\[c3-gpu-memory\].*? refused=(\d+)', raw)]
    row = dict(run=name, diagnostic_only=True, queue=job['state'], telemetry_errors=[problem, *metrics['errors']],
               trace=dict(events=len(events), profile_sha256=digest(profile)), gpu=metrics['gpu'], refused=max(refused),
               seconds=clock['counter_span_s'], pid=pid, frames=data['n'], seq=data['seq'], fps=data['completion_rate'],
               low_1=data['low_1'], low_01=data['low_01'], compositor=data['compositor_rate'], panel_hz=clock['panel_hz'],
               frame_us=data['frame_us'], gpu_us=data['gpu_us'], schedule_us=data['schedule_us'],
               intervals=COMPARE['intervals'](lines, pid, data), same_throttle=data['same_throttle'])
    return row, manifest, profile


def diagnostic_retirement(raw, arrivals, returned):
    metrics = COMPARE['metrics']
    gui = [item for line in raw.splitlines() if (item := metrics['GUI'].fullmatch(line))]
    retired = [int(item['retires']) for line in raw.splitlines() if (item := metrics['BOOT'].fullmatch(line))]
    events = [row for row in arrivals if row['line'].startswith('[c3-gui] t=')]
    require(len(gui) == len(retired) == len(events) == 300, 'incomplete diagnostic snapshots')
    accepted = [int(item['accepted']) for item in gui]
    stamps = [event['host_ns'] for event in events]
    require(accepted == sorted(accepted) and retired == sorted(retired) and stamps == sorted(set(stamps))
            and stamps[-1] < returned, 'counter rollback')
    failed = []
    for index, (item, event) in enumerate(zip(gui, events)):
        require(item[0] == event['line'] and int(item['t']) == index * 3 and int(item['retired']) == retired[index],
                'unpaired arrival')
        if not 0 <= accepted[index] - retired[index] <= 1:
            failed.append((index * 3, accepted[index], retired[index]))
    require(failed == [(207, 1218, 1216)] and accepted[70] == retired[70] == 1246, 'unexpected queue depth')
    return dict(verdict='FAIL', failed=failed, final_accepted=accepted[-1], final_retired=retired[-1],
                last_tick=int(gui[-1]['t']), return_after_last_s=round((returned - stamps[-1]) / 1e9, 6))


def sample(name, collect):
    mode, sha = RUNS[name]
    folder = measure.RUNS / name
    job = read(ROOT / '.local/hil-queue' / (name + '.json'))
    require(job['commit'] == BUILD and job['sha256'] == sha and job['tag'] == f'gfx-win73-{mode}-03'
            and job['door_trace'] and job['seconds'] == job['watchdog'] == 900 and not job['early'], 'job')
    raw = (folder / 'console.log').read_text(errors='replace')
    pid, lines, clock = COMPARE['observation'](folder, raw, False)
    decoder = checked(DECODER, 'ab8929fc398cff36e93edef808916680382fec482e1b5ab7a8f2764562fedf30')
    if name == 'win73base01':
        row, manifest, profile = diagnostic(folder, job, raw, pid, lines, clock, decoder)
    else:
        row, manifest = COMPARE['current'](name, mode)
        row['trace'] = door_trace.replay(decoder, name, STAGE)
        profile = STAGE / (name + '-profile.json')
    require(manifest['commit'] == BUILD and manifest['image_sha256'] == sha and row['seconds'] >= 300, 'image or window')
    layout = linked(mode, manifest)
    window = read(folder / 'door-window.json')
    require(pid == window['pid'] and len(window['samples']) == 21, 'capture')
    if collect:
        row['evidence'] = evidence(folder, window, job['tag'])
    arrivals = [json.loads(line) for line in (folder / 'events.jsonl').read_text().splitlines()]
    inspect = diagnostic_retirement if row.get('diagnostic_only') else retirement
    row['retirement'] = inspect(raw, arrivals, read(folder / 'timing.json')['returned_ns'])
    events = read(profile)
    scene = measure.scene(folder, window, TRACE['history'] / '091.png')
    analysis = measure.analyze(folder, raw, window, profile, [1])
    start, end = analysis['window']
    require([start, end] == [clock['start_us'], clock['end_us']] and scene['motion_detected'] and
            not analysis['interrupted'] and not analysis['oom_us'] and all(item['pid'] == pid for item in events), 'scene')
    stage, = analysis['stages']
    vector = []
    for step in stage['steps']:
        samples, = step['samples']
        vector.append((step['size'], samples))
    require(len(vector) == 26 and vector[8] == ('819x512', 4) and vector[3] == vector[12] == ('1638x1024', 1)
            and vector[25] == ('2560x1600', 1), 'quality')
    header, = [measure.fields(item['detail'][7:]) for item in events if item['detail'].startswith('detail worker ')]
    if row.get('diagnostic_only') and header['end'] < start:
        require((header['start'], header['end']) == (1234683498, 1265574797), 'unexpected early PC capture')
        row['pc_excluded'] = header
        modules, addresses = None, None
    else:
        header, modules, addresses = PC['worker'](events, start, end)
    for method, entry in layout.items():
        if addresses is None:
            entry['hits'] = None
            continue
        offsets = [address - entry['position'] for address in addresses if 0 <= address - entry['position'] < entry['size']]
        entry['hits'] = len(offsets)
        if method == 'draw_rebound':
            first, end_scan = (0x177c, 0x17b0) if mode == 'offset' else (0x1994, 0x19c8)
            entry['scan'] = [hex(value) for value in offsets if first <= value < end_scan]
            if mode == 'slotmask':
                entry['mask'] = [hex(value) for value in offsets if 0x1910 <= value < 0x197c]
    row.update(pc=layout, modules=modules, worker=header if addresses is not None else None)
    shaders, _, probes = programs(events)
    passes = {measure.fields(item['detail'][7:])['slot'] for item in events if start <= item['ticks'] / 19.2 < end
              and item['detail'].startswith('detail slicePass ')}
    row['in_window_probes'] = sorted(passes)
    frames, meters, excluded = HOT['frame_samples'](events, start, end)
    require(not probes.intersection(excluded), 'overlapping samples')
    row['hardware'] = hardware(events, frames, meters, excluded, start, end)
    counts = COST['counts']([item for item in events if start <= item['ticks'] / 19.2 < end])
    row['counts'] = dict(commits=counts['commits'], repeat=counts['per_commit']['repeat'])
    row['gpu_budget'] = HOT['gpu_budget'](frames, meters, excluded | probes)
    row['bindings'] = TRACE['bindings'](events, raw, pid, start, end, True)
    row['throttle_five'] = TRACE['throttle_five'](lines, events, frames, meters, excluded | probes, start, end)
    row['new_reports'] = len(read(folder / 'door-state/new-reports.json'))
    return row, manifest, vector, shaders


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs='+', choices=RUNS)
    parser.add_argument('--evidence', action='store_true')
    args = parser.parse_args()
    require(len(args.runs) == len(set(args.runs)), 'duplicate run')
    with reserve():
        results = [sample(name, args.evidence) for name in args.runs]
    if len(results) == 2:
        first, second = results
        require(args.runs == list(RUNS) and first[2] == second[2] and all(first[1][key] == second[1][key] for key in
                ('baseline_sha256', 'kernel_sha256', 'args', 'turnip', 'service', 'commit')), 'unmatched control')
        common = set(first[0]['in_window_probes']).intersection(second[0]['in_window_probes'])
        print('matching in-window draw probes', [index for index in sorted(common) if first[3][index] == second[3][index]])
    for result in results:
        print(json.dumps(result[0], allow_nan=False))

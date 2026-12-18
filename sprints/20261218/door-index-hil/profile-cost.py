from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import runpy
import subprocess

from compare import COMPARE, HERE, HOT, INDEX, PROFILES, ROOT, STAGE, digest, measure, read, require
from door_inputs import BUILDS
from macho_sign import verify_metal


PC = runpy.run_path(str(HERE.parent / 'door-index/worker-pc.py'))
ARCHIVE = Path('/home/misaka/workspace/unixnu-elish-build/build/elish-rust-3f789dc633b279cc/libadreno_metal_bridge.a.gz')
RUST_SHA = '4eb82f1ad41c18322b44989608b1ba115dc2f2e152be3813d4f2c76eedbc3f26'
SOURCES = '.local/gfx-work/rust-3f789dc633b279cc/sources.json'
CASES = {
    'win73ctl01': ('offset', 'offset', '39545d2104830fd59efeea91596412cc277de9ea2e611cdf41911890867af951'),
    'win73idx01': ('indexfast', 'fast', '43814945feac8b300dd4e2c1d9c150daa657f287b22069b01d465f9305f13c68'),
}


def objects(library):
    require(library.startswith(b'!<arch>\n'), 'archive signature')
    position = 8
    while position < len(library):
        header = library[position:position + 60]
        require(len(header) == 60 and header.endswith(b'`\n'), 'archive header')
        length = int(header[48:58])
        prefix = int(header[3:16]) if header.startswith(b'#1/') else 0
        position += 60
        require(0 <= prefix < length <= len(library) - position, 'archive bounds')
        name = library[position:position + prefix].rstrip(b'\0') if prefix else header[:16].strip()
        if name != b'__.SYMDEF':
            yield name.decode(), library[position + prefix:position + length]
        position += length + length % 2
    require(position == len(library), 'archive alignment')


def symbols(library):
    output = subprocess.check_output(['llvm-nm-20', '--no-llvm-bc', '-n', '--defined-only', '--demangle', '-'], input=library)
    result = {}
    for line in output.decode().splitlines():
        if line.endswith('.o:'):
            name = line[:-1]
            require(name not in result, 'duplicate archive member')
            result[name] = defaultdict(list)
        elif line[16:19] in (' t ', ' T '):
            result[name][int(line[:16], 16)].append(line[19:])
    return result


def functions(binary, addresses):
    raw = subprocess.check_output(['llvm-objdump-20', '--macho', '--function-starts', '-'], input=binary)
    starts = [int(line, 16) for line in raw.splitlines()[1:]]
    require(starts == sorted(set(starts)) and starts[0] == 0x4000 and starts[-1] < len(binary), 'function starts')
    hits = Counter(bisect_right(starts, address) - 1 for address in addresses)
    result = defaultdict(list)
    for index, count in hits.items():
        if 0 <= index < len(starts) - 1:
            start, stop = starts[index:index + 2]
            result[stop - start].append((start, count, binary[start:stop]))
    return result


def resolve(library, samples, expected):
    tables = symbols(library)
    matches = {name: defaultdict(list) for name in samples}
    require(len(tables) == expected, 'incomplete symbol inventory')
    for member, data in objects(library):
        names = tables.pop(member)
        text, relocations = PC['text_section'](data)
        positions = sorted(names)
        for start, stop in zip(positions, positions[1:] + [len(text)]):
            if stop - start < 128 or stop > len(text):
                continue
            for run, functions_by_size in samples.items():
                for address, hits, code in functions_by_size.get(stop - start, ()):
                    checked = PC['match'](code, text, start, relocations)
                    if checked:
                        for name in names[start]:
                            matches[run][address].append(dict(name=name, hits=hits, checked=checked, size=len(code),
                                                              object_sha256=PC['digest'](data), offset=start, pc=hex(address)))
    require(not tables, 'missing object')
    return matches


def counts(rows):
    groups = ('repeat', 'setZero', 'graphics', 'vkHeap', 'pushStorage', 'pages')
    series = {name: [] for name in groups}
    for row in rows:
        if not row['detail'].startswith('detail '):
            continue
        kind = row['detail'].split()[1]
        if kind in series:
            series[kind].append(dict(ticks=row['ticks'], **measure.fields(row['detail'][7:])))
    batches = list(zip(*series.values(), strict=True))
    require(len(batches) >= 3, 'missing snapshots')
    for batch in batches:
        stamps = [item['ticks'] for item in batch]
        require(max(stamps) - min(stamps) <= 1920000, 'unpaired snapshots')
    changes = {}
    delta = INDEX['HOST']['delta']
    for kind, values in series.items():
        for left, right in zip(values, values[1:]):
            require(delta(left, right)['ticks'] > 0, 'unordered counters')
        changes[kind] = delta(values[0], values[-1])
        del changes[kind]['ticks']
    commits = changes['pages']['commits']
    require(commits > 0 and changes['pages']['refused'] == 0, 'submission counts')
    return dict(snapshots=len(batches), commits=commits, per_commit={kind: {key: round(value / commits, 4)
                for key, value in fields.items()} for kind, fields in changes.items()})


def counters(events, start, end):
    frames, meters, measured = HOT['frame_samples'](events, start, end)
    steps = {row['seq']: step for frame in frames for step, row in enumerate(frame, 1)}
    signatures = defaultdict(set)
    for frame in frames:
        for step, row in enumerate(frame, 1):
            signatures[row['size'], row['samples'], row['hash'], row['color']].add(step)
    logs = [row['detail'] for row in events]
    probes = {measure.fields(text[7:])['seq'] for text in logs if text.startswith('detail slicePass ')}
    require(not probes.intersection(measured), 'overlapping probes')
    passes = [measure.fields(text) for text in logs if text.startswith('render seq=')]
    costs = measure.work_cost(logs, passes, meters, start, end)
    require(costs and not costs['incomplete'], 'incomplete counters')
    result = {}
    for group in costs['groups']:
        seq = group['sequence']
        step, = {steps[item] for item in seq if item in steps}
        if step not in HOT['HOT']:
            continue
        key = group['size'], group['samples'], group['shader'], group['color']
        require(step not in result and set(seq) <= measured and signatures[key] == {step}, 'ambiguous pass')
        value = group['median']
        result[step] = dict(anchors=sum(item in steps for item in seq), samples=len(seq), key=group['shader'],
                            **{key: value[key] for key in ('mhz', 'draws', 'fragments_per_pixel', 'per_sample',
                                                          'texels_per_fragment', 'alu_per_quad', 'tp_read_bytes')})
    require(set(result) == set(HOT['HOT']), 'missing hot pass')
    return result


def sample(name, rust):
    mode, label, image = CASES[name]
    folder = measure.RUNS / name
    stage = ROOT / '.local/images' / ('gfx-win73-' + mode + '-02')
    manifest = read(stage / (stage.name + '.manifest.json'))
    require(manifest['image_sha256'] == image == digest(stage / (stage.name + '-debug-hil.img')), 'image mismatch')
    build = ROOT / '.local/gfx-work/yuanshen' / ('win-index-' + label + '-01')
    receipt = build / 'build.json'
    require(digest(receipt) == BUILDS['indexfast'][int(mode == 'indexfast')] ==
            manifest['inputs'][str(receipt.relative_to(ROOT))], 'component binding')
    record = read(receipt)
    for source in (PC['RUST'], SOURCES):
        require(digest(ROOT / source) == record['inputs'][source] == manifest['inputs'][source], source)
    bundle = build / 'NativeAdrenoMetal.bundle'
    require(verify_metal(bundle) == (record['main'], record['driver']) and record['main'] == manifest['metal']
            and record['rust'] == rust['sha256'] and record['mode'] == mode, 'signed component')
    path = bundle / 'NativeAdrenoMetal'
    binary = path.read_bytes()
    require(PC['digest'](binary) == record['files'][path.name] == manifest['inputs'][str(path.relative_to(ROOT))], 'Metal')
    node = read(HERE.parent / ('live-upstream-' + name) / 'results.json')['nodes']['P0-UPSTREAM-GFX']
    for filename in ('console.log', 'door-window.json'):
        require(digest(folder / filename) == node['evidence']['.local/' + filename], filename)
    raw = (folder / 'console.log').read_text(errors='replace')
    pid, _, window = COMPARE['observation'](folder, raw, False)
    profile = STAGE / (name + ('-diagnostic' if mode == 'offset' else '') + '-profile.json')
    require(digest(profile) == PROFILES[name], 'profile')
    events = read(profile)
    require(all(row['pid'] == pid for row in events), 'mixed PID')
    start, end = window['start_us'], window['end_us']
    header, modules, addresses = PC['worker'](events, start, end)
    sampled = [row for row in events if start <= row['ticks'] / 19.2 < end]
    return functions(binary, addresses), addresses, dict(worker=header, modules=modules, hardware=counters(events, start, end),
                                                        counters=counts(sampled))


def scan_loop(samples, report):
    fragments = []
    for name, run in report.items():
        rebound, = [row for row in run['functions'] if row['name'].endswith('RenderLowering>::draw_rebound')]
        require(rebound['object_sha256'] == PC['OBJECT'] and rebound['size'] == 30736, 'unexpected rebound code')
        code, = [code for address, _, code in samples[name][rebound['size']] if address == int(rebound['pc'], 16)]
        fragments.append(code[0x177c:0x17b0])
        run['scan_offsets'] = [hex(value) for value in rebound['offsets'] if 0x177c <= value < 0x17b0]
    require(len(set(fragments)) == 1, 'different slot scan instructions')
    return PC['digest'](fragments[0])


def main():
    require(digest(ROOT / PC['RUST']) == RUST_SHA, 'Rust receipt')
    rust = read(ROOT / PC['RUST'])
    require(digest(ARCHIVE) == rust['gzip_sha256'], 'archive digest')
    library = gzip.decompress(ARCHIVE.read_bytes())
    require(len(library) == rust['bytes'] and PC['digest'](library) == rust['sha256'], 'library digest')
    samples, addresses, report = {}, {}, {}
    for name in CASES:
        samples[name], addresses[name], report[name] = sample(name, rust)
    for name, groups in resolve(library, samples, rust['arm64_objects']).items():
        unique = [rows[0] for rows in groups.values() if len(rows) == 1]
        for row in unique:
            start = int(row['pc'], 16)
            offsets = [value - start for value in addresses[name] if start <= value < start + row['size']]
            require(len(offsets) == row['hits'] and all(offset % 4 == 0 for offset in offsets), 'PC alignment')
            row['offsets'] = sorted(offsets)
        hits = sum(row['hits'] for row in unique)
        ambiguous = sum(rows[0]['hits'] for rows in groups.values() if len(rows) > 1)
        report[name].update(matched=hits, ambiguous=ambiguous, unmatched=report[name]['modules']['m'] - hits - ambiguous,
                            functions=sorted(unique, key=lambda row: (-row['hits'], row['pc'])))
    print(json.dumps(dict(diagnostic_only=True, scan_sha256=scan_loop(samples, report), runs=report),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()

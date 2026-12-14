import argparse
from bisect import bisect_left
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUNS = {'ui34-pressure': 'gfx-ram33', 'ui35-taps': 'gfx-ram33', 'ui36-taps': 'gfx-input36', 'ui37-taps': 'gfx-input36'}
PAGES = ('概览', '趋势', '线程')
sys.path.insert(0, str(ROOT / 'scripts/elish-performance-app'))
from analyze import distribution, verify


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def sidebar(folder, row):
    assert row['argv'][0] == 'screenshot'
    with Image.open(folder / row['file']) as shot:
        assert shot.size == (400, 640)
        return np.array(shot.convert('RGB').crop((5, 100, 177, 606)), dtype=np.int16)


def contacts(rows, events):
    groups = []
    active = []
    for report in events:
        assert report['source'] == 'injected' and bool(report['began']) == (not active)
        active.append(report)
        if not report['active']:
            groups.append(active)
            active = []
    commands = [row for row in rows if row['argv'][0] in ('swipe', 'tap')]
    assert not active and len(commands) == len(groups)
    return {row['seq']: group for row, group in zip(commands, groups, strict=True)}


def swipes(folder, rows, groups, frames):
    results = {}
    for row in rows:
        if row['argv'][0] != 'swipe':
            continue
        group = groups[row['seq']]
        text = (folder / row['file']).read_text()
        match = re.search(r'steps=(\d+) planned=(\d+) start_us=(\d+) end_us=(\d+) worst_us=(\d+)', text)
        moves, planned, start, end, worst = map(int, match.groups())
        assert moves + 2 == len(group) and moves <= planned
        down, up = group[0]['t_us'], group[-1]['t_us']
        assert start <= down < up and abs(end - up) < 50000
        first = bisect_left(frames, down)
        inside = frames[first:bisect_left(frames, up)]
        gaps = [b - a for a, b in zip(inside, inside[1:])]
        results[row['seq']] = dict(seq=row['seq'], single_path=group[0].get('single_path'), down=down, up=up,
                                   moves=moves, planned=planned, worst_step_us=worst,
                                   down_to_hid_us=group[0]['inject_to_hid_us'], first_update_us=frames[first] - down,
                                   updates=len(inside), intervals=len(gaps), over_12500_us=sum(dt > 12500 for dt in gaps),
                                   longest_us=max(gaps, default=None))
    return results


def title(folder, row):
    assert row['argv'][0] == 'screenshot'
    with Image.open(folder / row['file']) as image:
        assert image.size == (400, 640)
        return hashlib.sha256(image.convert('L').crop((8, 44, 69, 64)).tobytes()).hexdigest()


def taps(folder, rows, groups, windows):
    baseline = ROOT / '.local/gfx-hil/ui35-taps'
    references = list(map(json.loads, (baseline / 'requests.jsonl').read_text().splitlines()))
    titles = [title(baseline, references[i - 1]) for i in (13, 16, 20)]
    assert len(set(titles)) == 3
    trials = []
    for index, row in enumerate(rows):
        if row['argv'][0] != 'tap':
            continue
        assert row['transport'] == 'tcp'
        group = groups[row['seq']]
        assert len(group) == 2 and group[0]['began'] and not group[1]['active']
        number = len(trials) + 1
        window = windows[f'tabs{(number - 1) // 29}']
        down, up = group[0]['t_us'], group[1]['t_us']
        assert window['start_us'] <= down < up < window['end_us']
        target = (588, 800, 1012).index(int(row['argv'][1]))
        assert target == number % 3 and row['argv'][2:] == ['90', '85']
        selected = titles.index(title(folder, rows[index + 1]))
        ax = None
        if rows[index + 2]['argv'][:2] == ['ax', 'find']:
            tree = json.loads((folder / rows[index + 2]['file']).read_text())
            assert tree['bundle'] == 'local.elish.Performance' and tree['pid'] == int((folder / 'pid.txt').read_text())
            node, = [n for n in tree['nodes'] if n['visible'] and n['selected'] and n['label'] in PAGES]
            ax = PAGES.index(node['label'])
        trials.append(dict(number=number, seq=row['seq'], target=target, selected=selected, ax=ax,
                           down_us=down, up_us=up, single_path=group[0].get('single_path')))
    checked = [t for t in trials if t['ax'] is not None]
    assert len(trials) == 232 and len(checked) == 24
    return dict(title_sha256=titles, count=len(trials), failed=[t['number'] for t in trials if t['target'] != t['selected']],
                ax_checked=len(checked), ax_failed=[t['number'] for t in checked if t['target'] != t['ax']], trials=trials)


def interrupted_capture(path):
    samples = []
    checkpoints = 0
    completed = 0
    with path.open('rb') as stream:
        header = json.loads(next(stream))
        assert header['record'] == 'header' and header['session']['id'] + '.elishperf.running' == path.name
        while line := stream.readline():
            row = json.loads(line)
            if row['record'] == 'checkpoint':
                assert row['samples'] == len(samples) and row['bytes'] == stream.tell() - len(line)
                checkpoints += 1
                completed = len(samples)
            else:
                assert row['record'] == 'sample'
                samples.append(row['sample'])
    assert completed > 0 and all(b['seq'] == a['seq'] + 1 for a, b in zip(samples, samples[1:]))
    return dict(footer=False, checkpoints=checkpoints, samples=completed, trailing=len(samples) - completed), samples[:completed]


def display_trace(folder, pairs):
    profile = runpy.run_path(str(ROOT / 'drivers/AdrenoMetal/bridge/frame-window.py'))
    path = folder / 'display.trace'
    receipt = json.loads((folder / 'frames.jsonl').read_text())
    assert receipt['sha256'] == digest(path) and receipt['bytes'] == path.stat().st_size
    rows = np.fromfile(path, dtype=profile['record']).view(np.recarray)
    assert len(rows) * rows.itemsize == receipt['bytes']
    header, = rows[rows.type == 0]
    assert header.d == 2 and not np.any((rows.type != 1) & (rows.idx != np.arange(len(rows))))
    completions = rows[rows.type == 23]
    assert len(completions) and np.all(completions.cpu1 == 4)
    portrait = completions[(completions.c == 1600) & (completions.d == 2560) & (completions.tid == 0)]
    portrait = portrait[np.argsort(portrait.t3)]
    starts = []
    for pair in pairs:
        action = pair['forward']
        down = action['down']
        pos = int(np.searchsorted(portrait.t3, down))
        assert 0 < pos < len(portrait)
        frame = portrait[pos]
        assert down < frame.t0 <= frame.t1 <= frame.t3
        starts.append(dict(name=pair['name'], previous_completion_us=int(portrait[pos - 1].t3), down_us=down,
                           create_us=int(frame.t0), commit_us=int(frame.t1), completed_us=int(frame.t3),
                           next_screen_us=down + action['first_update_us']))
    return dict(sha256=receipt['sha256'], records=len(rows), completions=len(completions), pid=int(header.b),
                first_drag=starts, down_to_create_us=distribution([s['create_us'] - s['down_us'] for s in starts], pacing=True),
                down_to_screen_us=distribution([s['next_screen_us'] - s['down_us'] for s in starts], pacing=True))


def inspect(run, tag):
    folder = ROOT / '.local/gfx-hil' / run
    build = ROOT / '.local/images' / tag
    gate = json.loads((build / run / 'pregate.json').read_text())
    manifest = json.loads((build / f'{tag}.manifest.json').read_text())
    boot = (folder / 'boot.log').read_text()
    image = digest(build / f'{tag}-debug-hil.img')
    assert gate['artifacts']['candidate'] == manifest['image_sha256'] == image and image in boot
    assert gate['stage3_status'] == gate['pregate_status'] == 'PASS' and all(c['returncode'] == 0 for c in gate['checks'])
    assert gate['verified_patch_count'] == gate['closed_inventory_count'] > 0
    assert 'elish-gui-probe-seconds=480' in manifest['args'] and manifest['watchdog_image_suffix']
    assert boot.count('fastboot 551038f4 product: elish') == boot.count("['18d1:d00d']") == 2
    assert 'returned' in boot.splitlines()[-1]
    source = folder / 'requests.jsonl'
    requests = list(map(json.loads, source.read_text().splitlines()))
    for seq, row in enumerate(requests, 1):
        assert row['seq'] == seq and row['sha256'] == digest(folder / row['file'])
        if row['status'] == 'OK':
            continue
        if run == 'ui35-taps' and seq == 4:
            assert row['argv'][-1] == '开始录制' and 'primaryApp unavailable' in (folder / row['file']).read_text()
        else:
            assert run == 'ui36-taps' and seq in (540, 541) and row['argv'][0] == 'open-app'
            assert 'SBSLaunchApplicationWithIdentifier rc=11' in (folder / row['file']).read_text()
    recording = folder / (folder / 'active-name.txt').read_text()
    if run == 'ui36-taps':
        recording = recording.with_suffix('.elishperf.running')
        proof, samples = interrupted_capture(recording)
    else:
        proof = verify(recording)
        assert proof['lost_total'] == proof['breaks'] == 0
        with recording.open() as stream:
            samples = [row['sample'] for row in map(json.loads, stream) if row['record'] == 'sample']
    touch = [s['touch'] for s in samples]
    assert all(not row.get('overrun') for row in touch)
    counters = {k: touch[-1][k] - v for k, v in touch[0].items() if type(v) is int and k in touch[-1]}
    events = [item for row in touch for item in row.get('changes', [])]
    assert counters['reports'] == counters['injected_reports'] == len(events) == counters['sequence']
    assert touch[0]['reports'] == touch[0]['active'] == touch[-1]['active'] == 0
    groups = contacts(requests, events)
    assert not counters['irq'] and not counters['hid_errors'] and not counters['overflows']
    if tag == 'gfx-input36':
        paths = [i for i in range(1, 30) if i != 11]
        for i, group in enumerate(groups.values()):
            assert {e['single_path'] for e in group[:-1]} == {paths[i % len(paths)]}
            assert 'single_path' not in group[-1]
    console = folder / 'console.log'
    assert '[c3-gui] watchdog deadline reached' in console.read_text(errors='replace')
    metrics = runpy.run_path(str(ROOT / 'scripts/elish-run-metrics.py'))
    result = metrics['measure'](console.relative_to(ROOT), console.read_text(errors='replace'))
    result['budget_violations'] = metrics['check_budgets'](result, ['gpu_faults=0'])
    assert result == json.loads((folder / 'metrics.json').read_text())
    assert not result['errors'] and not result['budget_violations']
    windows = {w['name']: w for w in result['windows']}
    report = dict(proof=proof, requests_sha256=digest(source), console_sha256=digest(console), counters=counters,
                  recording_sha256=digest(recording), image_sha256=image, kernel_sha256=manifest['kernel_sha256'],
                  return_time=boot.splitlines()[-1].split()[0], gpu=result['gpu'], swaps=result['swaps'],
                  inject_to_hid_us=distribution([e['inject_to_hid_us'] for e in events], pacing=True))
    if 'tabs0' in windows:
        report['taps'] = taps(folder, requests, groups, windows)
        if run == 'ui37-taps':
            final, = [r for r in requests if r['argv'][-1] == 'final.png']
            overview, = [r for r in requests if r['argv'][-1] == 'overview.png']
            assert title(folder, final) == report['taps']['title_sha256'][1]
            assert title(folder, overview) == report['taps']['title_sha256'][0]
        if run == 'ui36-taps':
            last = max(t for sample in samples for t, _ in sample.get('screen_frames', []))
            pending = [s for s in samples if s['t_us'] - s.get('span_us', 0) >= last]
            assert pending and all(s['memory_pressure'] == 'normal' for s in pending)
            report['freeze'] = dict(last_screen_us=last, observed_until_us=pending[-1]['t_us'],
                                    after_last_frame=report['taps']['trials'][-1]['down_us'] > last,
                                    failed_requests=[r['seq'] for r in requests if r['status'] != 'OK'])
    if 'reverse0' not in windows:
        return report
    frames = [t for sample in samples if sample.get('bundle') == 'com.apple.Preferences'
              for t, _ in sample.get('screen_frames', [])]
    assert frames == sorted(set(frames))
    actions = swipes(folder, requests, groups, frames)
    pairs = []
    start = next(i for i, row in enumerate(requests) if row['argv'] == ['window-start', 'reverse0'])
    top = sidebar(folder, requests[start - 1])

    def difference(shot):
        return round(float(np.abs(sidebar(folder, shot) - top).mean()), 4)

    for index, row in enumerate(requests):
        if row['argv'][0] != 'window-start' or not row['argv'][1].startswith('reverse'):
            continue
        name = row['argv'][1]
        assert name == f'reverse{len(pairs)}'
        forward = actions[row['seq'] + 1]
        reverse = actions.get(row['seq'] + 2)
        stop = index + (3 if reverse else 2)
        assert requests[stop]['argv'] == ['window-end', name]
        assert windows[name]['start_us'] < forward['down'] < (reverse or forward)['up'] < windows[name]['end_us']
        pairs.append(dict(name=name, start_difference=difference(requests[index - 1]), forward=forward, reverse=reverse,
                          delay_us=reverse['down'] - forward['up'] if reverse else None,
                          end_difference=difference(requests[stop + 1]), reset=actions[requests[stop + 2]['seq']],
                          reset_difference=difference(requests[stop + 3])))
    assert len(pairs) == 24
    if run == 'ui37-taps':
        report['trace'] = display_trace(folder, pairs)
    reverse = [p for p in pairs if p['reverse']]
    reference = [p for p in pairs if not p['reverse']]
    comparable = [p for p in reverse if p['start_difference'] < 1]
    report['swipes'] = dict(
        total_swipes=len(actions), planned_moves=sum(s['planned'] for s in actions.values()),
        sent_moves=sum(s['moves'] for s in actions.values()),
        no_update_while_down=[n for n, s in enumerate(actions.values(), 1) if not s['updates']],
        reset_at_top=sum(p['reset_difference'] < 1 for p in pairs),
        down_to_hid_us=distribution([s['down_to_hid_us'] for s in actions.values()], pacing=True),
        forward_only=len(reference), scrolled=sum(p['end_difference'] > 1 for p in reference),
        reverse_count=len(reverse), ended_at_top=sum(p['end_difference'] < 1 for p in reverse),
        comparable=len(comparable), comparable_at_top=sum(p['end_difference'] < 1 for p in comparable),
        return_delay_us=distribution([p['delay_us'] for p in comparable], pacing=True),
        next_update_us=distribution([p['reverse']['first_update_us'] for p in comparable], pacing=True),
        reverse_intervals=sum(p['reverse']['intervals'] for p in comparable),
        over_12500_us=sum(p['reverse']['over_12500_us'] for p in comparable), trials=pairs)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    options = parser.parse_args()
    measured = {name: inspect(name, tag) for name, tag in RUNS.items()}
    if options.json:
        print(json.dumps(measured, ensure_ascii=False, indent=2))
    else:
        assert measured == json.loads((HERE / 'interrupt.json').read_text())
        print('已核对全部手势、触摸上报、显示窗口和列表截图。')

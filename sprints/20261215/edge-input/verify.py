import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

from PIL import Image


here = Path(__file__).resolve().parent
root = here.parents[2]
scripts = root / 'scripts'
verify = runpy.run_path(str(scripts / 'elish-performance-app/verify.py'))['verify']


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def control_center(path):
    with Image.open(path) as screenshot:
        image = screenshot.transpose(Image.Transpose.ROTATE_90).convert('RGB')
        assert image.size == (640, 400)
        buttons = image.crop((482, 93, 538, 116))
        return sum(b > 190 and r < 65 and 50 < g < 185 for r, g, b in buttons.get_flattened_data()) > 450


def compositor(folder, starts):
    windows = [dict(width=2560, height=1600, rotation=3, begin_ms=t // 1000 - 130,
                    end_ms=t // 1000 + 660) for t in starts]
    trace = folder / 'display.trace'
    receipt = json.loads((folder / 'frames.jsonl').read_text())
    assert receipt['name'] == 'display' and receipt['sha256'] == digest(trace)
    with tempfile.TemporaryDirectory(dir=folder) as work:
        intervals = Path(work) / 'windows.json'
        output = Path(work) / 'result.json'
        intervals.write_text(json.dumps(windows))
        subprocess.run([sys.executable, '-B', root / 'drivers/AdrenoMetal/bridge/frame-window.py',
                        trace, intervals, '-o', output], check=True)
        data = json.loads(output.read_text())
    results = []
    for row in data['windows']:
        gap = row['longest_gap']
        samples = gap.pop('thread_samples')
        gap['thread_samples'] = len(samples)
        gap['message_wait_samples'] = sum(bool(e['calls']) and e['calls'][0].endswith(' mach_msg2_trap')
                                          for e in samples)
        results.append(gap)
    return dict(sha256=data['sha256'], records=data['records'], gaps=results)


def inspect(tag, name):
    folder = root / '.local/gfx-hil' / name
    image = root / '.local/images' / tag
    gate = json.loads((image / name / 'pregate.json').read_text())
    boot = (folder / 'boot.log').read_text()
    console = folder / 'console.log'
    candidate = digest(image / (tag + '-debug-hil.img'))
    assert candidate == gate['artifacts']['candidate'] and candidate in boot
    assert gate['pregate_status'] == gate['stage3_status'] == 'PASS'
    assert gate['verified_patch_count'] == gate['closed_inventory_count'] > 0
    assert '[c3-gui] watchdog deadline reached' in console.read_text(errors='replace')
    assert boot.count('fastboot 551038f4 product: elish') == boot.count("['18d1:d00d']") == 2
    assert 'returned' in boot.splitlines()[-1]
    metrics = json.loads(subprocess.check_output([sys.executable, '-B', scripts / 'elish-run-metrics.py',
                         console.relative_to(root), '--budget', 'gpu_faults=0'], cwd=root))
    assert metrics == json.loads((folder / 'metrics.json').read_text())
    assert not metrics['errors'] and not metrics['budget_violations']
    recording, = folder.glob('*.elishperf')
    proof = verify(recording)
    assert proof['lost_total'] == proof['breaks'] == 0
    with recording.open() as stream:
        snapshots = [row['sample']['touch'] for row in map(json.loads, stream) if row['record'] == 'sample']
    events = [e for snapshot in snapshots for e in snapshot.get('changes', [])]
    totals = {key: snapshots[-1][key] - snapshots[0][key] for key in snapshots[0]
              if key in snapshots[-1] and type(snapshots[0][key]) is int and key != 'active'}
    requests = folder / 'requests.jsonl'
    shots, swipes = [], []
    for row in map(json.loads, requests.read_text().splitlines()):
        path = folder / row['file']
        assert row['status'] == 'OK' and row['sha256'] == digest(path)
        if row['argv'][0] == 'screenshot':
            shots.append(path)
        if row['argv'][0] == 'swipe':
            match = re.search(r'steps=(\d+) planned=(\d+) start_us=(\d+) end_us=(\d+)', path.read_text())
            sent, planned, start, end = map(int, match.groups())
            swipes.append(dict(start=start, end=end, sent=sent, planned=planned, x=int(row['argv'][1])))
    assert len(swipes) == 20 and len(shots) == 13
    assert [control_center(path) for path in shots] == [False] + [True, False] * 6
    assert sum(s['sent'] + 2 for s in swipes) == totals['reports']
    result = dict(image_sha256=candidate, console_sha256=digest(console), requests_sha256=digest(requests),
                  recording=proof, counters=totals, begins=sum(bool(e['began']) for e in events),
                  lifts=sum(not e['active'] for e in events), recorded=len(events),
                  gpu=metrics['gpu'], swaps=metrics['swaps'], pulldowns=[])
    for i, (swipe, window) in enumerate(zip(swipes[8::2], metrics['windows'], strict=True)):
        assert window['name'] == f'pulldown{i}' and window['start_us'] < swipe['start'] < swipe['end'] < window['end_us']
        gap = max(window['retirement_gaps'], key=lambda item: item['duration_us'])
        assert gap['duration_us'] == window['longest_us'] and gap['start_us'] < swipe['end'] and gap['end_us'] > swipe['start']
        result['pulldowns'].append(dict(edge_px=1600-swipe['x'], first=shots[2*i+1].name, home=shots[2*i+2].name,
                                        gap_us=gap['duration_us'], gap_start_from_down_us=gap['start_us']-swipe['start'],
                                        gap_end_from_up_us=gap['end_us']-swipe['end']))
    if 'injected_reports' in totals:
        assert totals['injected_reports'] == len(events) == totals['sequence'] == totals['reports']
        assert all(e['source'] == 'injected' and 'irq_to_hid_us' not in e for e in events)
        assert all(not s.get('overrun') for s in snapshots)
        starts = []
        offset = 0
        for i, swipe in enumerate(swipes):
            group = events[offset:offset + swipe['sent'] + 2]
            assert group[0]['began'] == group[0]['active'] != 0 and not group[-1]['active']
            assert bool(group[0]['edge']) == (i >= 6)
            assert all(e['active'] == group[0]['active'] and not e['began'] for e in group[1:-1])
            if i >= 8 and i % 2 == 0:
                starts.append(group[0]['t_us'])
            offset += len(group)
        result['compositor'] = compositor(folder, starts)
    return result


if __name__ == '__main__':
    results = {name: inspect(tag, name) for tag, name in [('gfx-audio19', 'audio19-edge'), ('gfx-edge20', 'input20-edge')]}
    if sys.argv[1:] == ['--json']:
        print(json.dumps(results, indent=2))
    else:
        assert results == json.loads((here / 'results.json').read_text())
        print('两次真机录制、触摸序列、控制中心截图、显示等待和看门狗恢复均已核验')

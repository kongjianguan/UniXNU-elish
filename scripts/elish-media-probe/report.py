import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import statistics
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'wsl'))
import elish_watchdog

parser = argparse.ArgumentParser()
parser.add_argument('tag')
parser.add_argument('output', type=Path)
args = parser.parse_args()
work = Path('.local/p2-work')
run = work / args.tag
dest = args.output / args.tag
dest.mkdir(parents=True, exist_ok=True)
log = run / 'console.log'
raw = log.read_bytes()
lines = raw.splitlines(keepends=True)
boot = (work / f'{args.tag}.hil.log').read_text()
manifest = json.loads((Path('.local/images') / args.tag / f'{args.tag}.manifest.json').read_text())
image, claimed, started = boot.splitlines()[0].split()
expected = Path('.local/images') / args.tag / f'{args.tag}-debug-hil.img'
if (Path(image) != expected or claimed != manifest['image_sha256'] or manifest['tag'] != args.tag
        or not re.search(r'^Booting +OKAY', boot, re.M)
        or not re.search(r'551038f4\s+fastboot\s+recovered \d\d:\d\d:\d\d', boot)):
    sys.exit('Missing matching image or fastboot receipt')
with expected.open('rb') as stream:
    if hashlib.file_digest(stream, 'sha256').hexdigest() != claimed:
        sys.exit('Image content differs from boot record')
summary = {'tag': args.tag, 'started': started, 'serial': '551038f4', 'raw_log': str(log),
           'raw_sha256': hashlib.sha256(raw).hexdigest(), 'raw_bytes': len(raw),
           'recovery': boot.split('recovered ')[-1].splitlines()[0],
           'image_sha256': manifest['image_sha256'], 'kernel_sha256': manifest['kernel_sha256'],
           'media_probe': manifest.get('media_probe')}
markers = re.compile(rb'^\[(?:elish-venus|c3-(?:adsp|gui|dpu-timing|window[^]]*|retire[^]]*|boot[^]]*|display|gpu-(?:fault2?|diag|metal)|swap-us|client))\]')
elish_watchdog.check_args(manifest['args'])
elish_watchdog.check_serial(raw.decode(errors='replace'))
end=next(i+1 for i,line in enumerate(lines) if line.rstrip()==b'[c3-gui] watchdog deadline reached')
summary['capture_lines'] = end
summary['tail_lines'] = len(lines) - end
capture = dest / 'telemetry.log'
capture.write_bytes(b''.join(line.rstrip() + b'\n' for line in lines[:end] if markers.match(line)))
text = capture.read_text(errors='replace')
frames = re.findall(r'\[elish-venus\] (AVC|HEVC) sid=(\d+) frame=(\d+) pts-us=\d+ sha256=([a-f0-9]{64}) match=(\d+)', text)
summary['venus'] = []
for codec, sid in sorted(set((f[0], f[1]) for f in frames)):
    decoded = [f for f in frames if f[:2] == (codec, sid)]
    ids = {int(f[2]) for f in decoded}
    summary['venus'].append({'codec': codec, 'session': int(sid), 'frames': len(decoded),
                             'unique_frames': len(ids), 'complete_sequence': [int(f[2]) for f in decoded] == list(range(24)),
                             'matches': sum(f[4] == '1' for f in decoded),
                             'eos_pass': bool(re.search(rf'{codec} sid={sid} frames=24 EOS=1 .* pass=1', text))})
if '[c3-window]' in text:
    output = dest / 'metrics.json'
    subprocess.run([sys.executable, 'scripts/elish-run-metrics.py', capture, '--budget', 'gpu_faults=0', '--json', output], check=True)
    report = json.loads(output.read_text())
    summary['scanout'] = report['retirement_paths']
    summary['gpu'] = report['gpu']
    summary['copied'] = report['swaps']['copied']
    summary['windows'] = []
    metrics = runpy.run_path('scripts/elish-run-metrics.py')
    samples = {}
    current = None
    for line in text.splitlines():
        if start := metrics['WINDOW_START'].fullmatch(line):
            current = samples[start['name']] = {'direct': [], 'copied': []}
        elif metrics['WINDOW_END'].fullmatch(line):
            current = None
        elif current is not None:
            if retire := metrics['RETIRE'].fullmatch(line):
                current['direct'].append(int(retire['direct']))
            elif gui := metrics['GUI'].fullmatch(line):
                current['copied'].append(int(gui['copied']))
    swaps = {}
    for row in re.finditer(r'n=(\d+) submit=(\d+) offer=(\d+) done=(\d+)(?: begin=(\d+) ready=(\d+) mapped=(\d+))?', text):
        n, start, offer, done, begin, ready, mapped = map(int, row.groups('0'))
        if n in swaps or not start <= offer <= done:
            sys.exit(f'Invalid swap {n}')
        swaps[n] = (start, offer, done, begin, ready, mapped)
    for w in report['windows']:
        total, on, missed = w['intervals'], w['on_time'], w['missed_refreshes']
        rate = 100 * on / total if total else None
        loss = 100 * missed / (total + missed) if total else None
        rows = [r for r in swaps.values() if w['start_us'] <= r[2] < w['end_us']]
        if len(rows) != w['retires'] or any(a[2] >= b[2] for a, b in zip(rows, rows[1:])):
            sys.exit(f"Incomplete swap timing for {w['name']}")
        sample = samples[w['name']]
        direct = sample['direct']
        sample['direct_growing'] = len(direct) >= 2 and all(a < b for a, b in zip(direct, direct[1:]))
        sample['zero_copies'] = bool(sample['copied']) and not any(sample['copied'])
        stats = {'name': w['name'], 'intervals': total, 'mean_us': w['mean_us'], 'on_time': on,
                 'on_time_percent': rate, 'missed_refreshes': missed, 'missed_percent': loss,
                 'timing_pass': bool(total and w['hz'] == 120 and w['mean_us'] <= 8500 and rate >= 95 and loss <= 0.15),
                 'timed_swaps': len(rows), 'scanout_samples': sample}
        stages = {'submit_to_offer': (0, 1), 'offer_to_done': (1, 2)}
        if rows and all(r[0] <= r[3] <= r[4] <= r[5] <= r[1] for r in rows):
            stages.update(queue=(0, 3), fence=(3, 4), mapping=(4, 5), clean=(5, 1))
        if rows:
            stats['mean_stage_us'] = {k: round(statistics.mean(r[b] - r[a] for r in rows), 1)
                                      for k, (a, b) in stages.items()}
        summary['windows'].append(stats)
for name in ['list', 'scroll', 'scroll2', 'scrolling', 'portrait', 'rotated', 'continuous', 'continuousWide',
             'landscape', 'video-view', 'upright', 'result', 'decode']:
    path = run / f'{name}.png'
    if path.is_file():
        shutil.copyfile(path, dest / path.name)
(dest / 'results.json').write_text(json.dumps(summary, indent=2) + '\n')
print(args.tag, summary['recovery'], len(summary['venus']), [w['name'] for w in summary.get('windows', [])])

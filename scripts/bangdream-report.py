import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys

metrics = runpy.run_path(str(Path(__file__).with_name('elish-run-metrics.py')))
parser = argparse.ArgumentParser()
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source
out = args.output / source.name
out.mkdir(parents=True, exist_ok=True)
boot = source.with_suffix('.hil.log')
boot_text = boot.read_text()
image, digest, launch = boot_text.splitlines()[0].split()
if (not image.endswith('-debug-hil.img') or hashlib.sha256(Path(image).read_bytes()).hexdigest() != digest
        or not re.search(r'Booting +OKAY', boot_text) or 'pong pid=' not in boot_text
        or not re.search(r'551038f4\s+fastboot\s+recovered \d\d:\d\d:\d\d', boot_text)):
    raise ValueError('Missing boot or recovery evidence')
serial = (source / 'console.log').read_bytes()
markers = re.compile(rb'^\[c3-(?:window|gui|retire|retire-gap|swap-us|gpu-fault2?|audio-stream|display)\]')
rows = [row for row in serial.splitlines() if markers.match(row) or b':BanGDream,' in row]
trace = b'\n'.join(rows) + b'\n'
if b'watchdog start duration=420' not in trace or b'armed=1' not in trace:
    raise ValueError('Missing watchdog evidence')
(out / 'telemetry.log').write_bytes(trace)
shutil.copyfile(boot, out / 'boot.log')
shutil.copyfile(source / 'game.log', out / 'game.log')
game = (out / 'game.log').read_text()
if 'opened via FBSSystemService(unlock): com.bilibili.star' not in game:
    raise ValueError('Missing BanGDream launch acknowledgement')
observations = []
for row in game.splitlines():
    fields = row.split(maxsplit=2)
    if len(fields) < 3 or fields[1] not in ('initial-pid', 'pid', 'final-pid'):
        continue
    _, event, payload = fields
    stamp = None
    if event == 'pid':
        seconds, payload = payload.split(maxsplit=1)
        stamp = float(seconds)
    processes = ast.literal_eval(payload)
    pid = None
    if len(processes) == 1 and processes[0].endswith('/BanGDream.app/BanGDream'):
        pid = int(processes[0].split()[0])
    observations.append((event, stamp, pid))
if not observations:
    raise ValueError('No process observations')
pids = sorted({pid for _, _, pid in observations if pid is not None})
stamps = [t for _, t, _ in observations if t is not None]
complete = (observations[0][0] == 'initial-pid' and observations[-1][0] == 'final-pid'
            and len(pids) == 1 and all(pid == pids[0] for _, _, pid in observations)
            and bool(stamps) and stamps[-1] >= 300
            and all(y > x for x, y in zip(stamps, stamps[1:])))
process = dict(pids=pids, samples=len(stamps), last_elapsed_s=stamps[-1] if stamps else None,
               continuous_300s='PASS' if complete else 'BLOCKED')
lines = list(enumerate(trace.decode().splitlines(), 1))
errors = []
windows, _ = metrics['parse_windows'](lines, errors)
if errors:
    raise ValueError(errors)
swaps = [tuple(map(int, match.groups())) for match in re.finditer(
    rb'\[c3-swap-us\] n=(\d+) submit=\d+ offer=\d+ done=(\d+)', trace)]
summary = []
for w in windows:
    name = w['name']
    duration = w['end_us'] - w['start_us']
    fps = w['retires'] * 1_000_000 / duration
    frames = [(i, t) for i, t in swaps if w['start_us'] <= t < w['end_us']]
    deltas = [b - a for (_, a), (_, b) in zip(frames, frames[1:])]
    if (len(frames) != w['retires'] or len(deltas) != w['intervals'] or
            any(b != a + 1 for (a, _), (b, _) in zip(frames, frames[1:])) or any(d <= 0 for d in deltas)):
        raise ValueError(f'{name}: incomplete or non-monotonic frame trace')
    rank = (len(deltas) * 99 + 99) // 100
    p99 = sorted(deltas)[rank-1] if deltas else None
    gaps = sorted(int(g['end']) - int(g['start']) for _, line in lines
                  if (g := metrics['GAP'].fullmatch(line)) and g['window'] == name)
    if len(gaps) != w['gaps_over_50ms']:
        raise ValueError(f'{name}: incomplete retirement gaps')
    offset = rank - 1 - (len(deltas) - len(gaps))
    retire_p99 = gaps[offset] if offset >= 0 else None
    measured = retire_p99 if retire_p99 is not None else p99
    summary.append(dict(name=name, start_us=w['start_us'], end_us=w['end_us'], duration_us=duration,
                        frames=len(frames), intervals=len(deltas), display_fps=round(fps, 4),
                        mean_us=w['mean_us'], swap_p99_us=p99, retire_p99_us=retire_p99,
                        over_50ms=len(gaps), max_us=w['longest_us'], hz=w['hz'],
                        duration_pass=duration >= 300_000_000, fps_pass=fps >= 116,
                        mean_pass=bool(deltas) and w['mean_us'] <= 8600,
                        p99_pass=measured is not None and measured <= 12000))
clips = []
for capture in sorted(source.glob('*/frames.jsonl')):
    directory = capture.parent
    label = directory.name
    frames = [json.loads(line) for line in capture.read_text().splitlines()]
    if len(frames) < 2:
        raise ValueError('Missing video frames')
    movie = out / ('launch.mp4' if label.startswith('game-') else label + '.mp4')
    subprocess.run([sys.executable, 'scripts/elish-media-probe/recording.py', directory, movie], check=True)
    maxima = subprocess.check_output(['magick', 'identify', '-format', '%[max]\n',
                                      *[str(directory / f['file']) for f in frames]], text=True).splitlines()
    if len(maxima) != len(frames):
        raise ValueError('Missing pixel statistics')
    with (out / (movie.stem + '.jsonl')).open('w') as data:
        for f, value in zip(frames, maxima, strict=True):
            file = directory / f['file']
            print(json.dumps(dict(**f, max_rgb=int(value), sha256=hashlib.sha256(file.read_bytes()).hexdigest())), file=data)
    clips.append(dict(source=str(capture), file=movie.name, frames=len(frames), black=maxima.count('0')))
    for i in sorted({0, len(frames)//2, len(frames)-1}):
        shutil.copyfile(directory / frames[i]['file'], out / f'{movie.stem}-{i:05}.png')
if not clips:
    raise ValueError('No recording evidence')
if complete and (len(clips) != 1 or clips[0]['frames'] != len(stamps)):
    raise ValueError('Process and screenshot sample counts disagree')
for w in summary:
    if not w['duration_pass'] or not complete:
        w['display_gate'] = 'BLOCKED'
    elif not (w['fps_pass'] and w['mean_pass'] and w['p99_pass']):
        w['display_gate'] = 'FAIL'
    else:
        w['display_gate'] = 'PASS'
result = dict(source=str(source / 'console.log'), console_sha256=hashlib.sha256(serial).hexdigest(),
              boot='PASS', fastboot_return='PASS', process=process,
              image=image, image_sha256=digest, launch=launch, recovery=boot_text.split()[-1],
              windows=summary, clips=clips)
(out / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(summary))

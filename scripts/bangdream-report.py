import argparse
import ast
from bisect import bisect_left
from collections import Counter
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
audio = [line.rstrip() for line in serial.splitlines() if line.startswith((b'[c3-audio]', b'[c3-audio-mic]'))]
if audio:
    (out / 'audio.log').write_bytes(b'\n'.join(audio) + b'\n')
markers = re.compile(rb'^\[c3-(?:boot|window|gui|retire|retire-gap|swap-us|swap-cancel|gpu-fault2?|audio-stream|display)\]')
rows = [row for row in serial.splitlines() if markers.match(row) or b':BanGDream,' in row]
trace = b'\n'.join(rows) + b'\n'
if b'watchdog start duration=420' not in trace or b'armed=1' not in trace:
    raise ValueError('Missing watchdog evidence')
(out / 'telemetry.log').write_bytes(b'\n'.join(row.rstrip() for row in rows) + b'\n')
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
    rb'^\[c3-swap-us\] n=(\d+) submit=(\d+) offer=(\d+) done=(\d+) begin=(\d+) ready=(\d+) mapped=(\d+)$',
    trace, re.MULTILINE)]
if b'[c3-swap-unmatched]' in serial:
    raise ValueError('Unmatched display request')
if len(swaps) != trace.count(b'[c3-swap-us]'):
    raise ValueError('Incomplete swap timing record')
canceled = re.findall(rb'^\[c3-swap-cancel\] n=(\d+) us=(\d+)$', trace, re.MULTILINE)
if len(canceled) != serial.count(b'[c3-swap-cancel]'):
    raise ValueError('Incomplete cancellation record')
summary = []
sequence_errors = []
stage_errors = []
timing = []
segments = []


def confirmed_short_blank(index, boundaries):
    done = swaps[index][3]
    following = swaps[index + 1]
    if not any(gap['source'] == 'blank' and gap['target'] == 'direct'
               and done <= int(gap['start']) < following[1] <= following[3] <= int(gap['end'])
               and int(gap['start']) - swaps[index - 1][3] <= metrics['GAP_TRACE_THRESHOLD_US']
               for gap in boundaries):
        return False
    samples = [match for _, line in lines if (match := metrics['RETIRE'].fullmatch(line))]
    for left, right in zip(samples, samples[1:]):
        start, end = int(left['retired']), int(right['retired'])
        if start <= index < end <= len(swaps):
            counts = [int(right[k]) - int(left[k]) for k in metrics['RETIRE_PATHS']]
            candidates = [i for i in range(start, end) if swaps[i][4:] == (0, 0, 0)]
            return counts == [end - start - 1, 1, 0, 0] and candidates == [index]
    return False


def audio_stream(name):
    active = False
    samples = []
    for _, line in lines:
        if start := metrics['WINDOW_START'].fullmatch(line):
            active = start['name'] == name
        elif metrics['WINDOW_END'].fullmatch(line):
            active = False
        elif active and line.startswith('[c3-audio-stream]'):
            match = re.fullmatch(r'\[c3-audio-stream\] stream\[3\]=(\d+) stream\[4\]=(\d+) out_late=(\d+) peak=(\d+)/(\d+)', line)
            if not match:
                raise ValueError(line)
            samples.append(tuple(map(int, match.groups())))
    if not samples:
        return None
    return dict(records=len(samples), first_sent=samples[0][0], last_sent=samples[-1][0],
                first_returned=samples[0][1], last_returned=samples[-1][1],
                non_advancing=sum(b[0] <= a[0] or b[1] <= a[1] for a, b in zip(samples, samples[1:])),
                max_out_late=max(s[2] for s in samples), peak=[max(s[i] for s in samples) for i in (3, 4)])


for w in windows:
    name = w['name']
    canceled_ids = [int(n) for n, stamp in canceled if w['start_us'] <= int(stamp) < w['end_us']]
    if canceled_ids:
        sequence_errors.append(dict(name=name, canceled=canceled_ids))
    duration = w['end_us'] - w['start_us']
    fps = w['retires'] * 1_000_000 / duration
    frames = []
    waits = []
    invalid = []
    blank = []
    boundaries = [gap for _, line in lines if (gap := metrics['GAP'].fullmatch(line)) and gap['window'] == name]
    blank_transitions = [(int(a['start']), int(a['end']), int(b['end']))
                         for a, b in zip(boundaries, boundaries[1:])
                         if a['target'] == b['source'] == 'blank' and a['end'] == b['start']]
    for index, (n, submit, offer, done, begin, ready, mapped) in enumerate(swaps):
        if not w['start_us'] <= done < w['end_us']:
            continue
        frames.append((n, done))
        if begin == ready == mapped == 0 and 0 < submit < offer == done and 0 < index < len(swaps) - 1:
            previous, following = swaps[index - 1], swaps[index + 1]
            paired = any(previous[3] <= start < submit < done <= end < following[1] <= following[3] <= next_end
                         for start, end, next_end in blank_transitions)
            if (previous[0] == n - 1 and following[0] == n + 1 and previous[3] < submit
                    and (paired or confirmed_short_blank(index, boundaries))):
                blank.append(n)
                continue
        if not 0 < submit <= begin <= ready <= mapped <= offer <= done:
            invalid.append(n)
            continue
        waits.append(ready - begin)
    if invalid:
        stage_errors.append(dict(name=name, invalid_stages=invalid))
    timing.append(dict(name=name, records=len(frames), blank_swaps=blank, invalid_stages=invalid, valid_waits=len(waits),
                       fence_mean_us=round(sum(waits) / len(waits), 2) if waits else None,
                       fence_over_50ms=sum(wait > 50_000 for wait in waits)))
    for start_s in range(0, duration // 10_000_000 * 10, 10):
        start = w['start_us'] + start_s * 1_000_000
        batch = [row for row in swaps if start <= row[3] < start + 10_000_000]
        delays = [ready - begin for n, submit, offer, done, begin, ready, mapped in batch
                  if 0 < submit <= begin <= ready <= mapped <= offer <= done]
        segments.append(dict(window=name, start_s=start_s, duration_s=10,
                             display_completions=len(batch), display_fps=len(batch) / 10,
                             valid_waits=len(delays), fence_over_50ms=sum(d > 50_000 for d in delays),
                             fence_mean_us=round(sum(delays) / len(delays), 2) if delays else None))
    deltas = [b - a for (_, a), (_, b) in zip(frames, frames[1:])]
    if (len(frames) != w['retires'] or len(deltas) != w['intervals'] or any(d <= 0 for d in deltas)
            or (frames and sorted(n for n, _ in frames) != list(range(min(frames)[0], min(frames)[0] + len(frames))))):
        raise ValueError(f'{name}: incomplete frame trace or non-monotonic completion times')
    discontinuities = [(a, b) for (a, _), (b, _) in zip(frames, frames[1:]) if b != a + 1]
    if discontinuities:
        sequence_errors.append(dict(name=name, nonconsecutive_pairs=discontinuities))
    rank = (w['intervals'] * 99 + 99) // 100
    p99 = sorted(deltas)[rank-1] if deltas and not discontinuities and not canceled_ids else None
    gaps = sorted(int(g['end']) - int(g['start']) for g in boundaries)
    if len(gaps) != w['gaps_over_50ms']:
        raise ValueError(f'{name}: incomplete retirement gaps')
    offset = rank - 1 - (len(deltas) - len(gaps))
    retire_p99 = gaps[offset] if offset >= 0 else None
    measured = retire_p99 if retire_p99 is not None else p99
    summary.append(dict(name=name, start_us=w['start_us'], end_us=w['end_us'], duration_us=duration,
                        frames=len(frames), intervals=len(deltas), display_fps=round(fps, 4),
                        mean_us=w['mean_us'], swap_p99_us=p99, retire_p99_us=retire_p99,
                        over_50ms=len(gaps), max_us=w['longest_us'], hz=w['hz'], audio_stream=audio_stream(name),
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
    if any(error['name'] == w['name'] for error in sequence_errors):
        w['swap_sequence'] = 'FAIL'
    if any(error['name'] == w['name'] for error in stage_errors):
        w['swap_stages'] = 'FAIL'
    if 'swap_sequence' in w or 'swap_stages' in w:
        w['display_gate'] = 'FAIL'
    elif not w['duration_pass'] or not complete:
        w['display_gate'] = 'BLOCKED'
    elif not (w['fps_pass'] and w['mean_pass'] and w['p99_pass']):
        w['display_gate'] = 'FAIL'
    else:
        w['display_gate'] = 'PASS'
result = dict(source=str(source / 'console.log'), console_sha256=hashlib.sha256(serial).hexdigest(),
              boot='PASS', fastboot_return='PASS', process=process,
              image=image, image_sha256=digest, launch=launch, recovery=boot_text.split()[-1],
              windows=summary, clips=clips)
def queue_snapshots(window, owners):
    active = False
    records = []
    pending = Counter()
    counts = Counter()
    for number, raw in enumerate(serial.splitlines(), 1):
        if raw.startswith(b'[c3-window]'):
            marker = raw.decode()
            start = metrics['WINDOW_START'].fullmatch(marker)
            end = metrics['WINDOW_END'].fullmatch(marker)
            if not (start or end) or (start or end)['name'] != window['name']:
                raise ValueError(f'Unexpected window at line {number}')
            active = bool(start)
            continue
        if not active or not raw.startswith(b'[c3-gpu-diag]'):
            continue
        match = re.search(rb' f=([01]):(\d+)/(\d+)\(([0-9a-f]+),([01]),([0-9a-f]+)\) ', raw)
        if not match:
            raise ValueError(f'Invalid GPU snapshot at line {number}')
        known, issued, done = map(int, match.groups()[:3])
        if not known:
            state = 'unknown'
        elif issued < done:
            raise ValueError(f'Reversed GPU progress at line {number}')
        elif issued == done:
            state = 'idle'
        else:
            state = 'pending'
            first = owners[done + 1]
            if issued not in owners or not window['start_us'] <= int(first['us']) < window['end_us']:
                raise ValueError(f'Unmatched GPU progress at line {number}')
            pending[first['name']] += 1
        counts[state] += 1
        records.append(dict(line=number, issued=issued, done=done, state=state,
                            first_pending_pid=int(first['pid']) if state == 'pending' else None,
                            advanced_by_poll=match[5] == b'1'))
    if not records:
        return None
    (out / 'queue.json').write_text(json.dumps(records, indent=2) + '\n')
    return dict(samples=len(records), states=dict(counts), first_pending_owner=dict(pending),
                max_depth=max((r['issued'] - r['done'] for r in records if r['state'] != 'unknown'), default=None))


def diagnose():
    if len(summary) != 1 or len(pids) != 1 or len(clips) != 1:
        raise ValueError('Diagnostic runs require one PID, window and clip')
    w = summary[0]
    diag = [line for line in serial.splitlines() if line.startswith(b'[bd-')]
    (out / 'graphics.log').write_bytes(b'\n'.join(diag) + b'\n')
    captures = []
    jobs = Counter()
    failures = Counter()
    fences = []
    scans = []
    imports = {}
    targets = {}
    owners = {}
    for raw in diag:
        event, *fields = raw.decode().split()
        row = dict(f.split('=', 1) for f in fields)
        if event == '[bd-capture]':
            captures.append(row)
            continue
        if event == '[bd-fence]':
            seq = int(row['n'])
            if not seq or seq in targets:
                raise ValueError(f'Invalid fence sequence {seq}')
            targets[seq] = int(row['target'])
            continue
        if event == '[bd-job]' and row['method'] == '5' and not int(row['status'], 16):
            fence = int(row['fence'])
            if fence in owners:
                raise ValueError(f'Duplicate GPU submission {fence}')
            owners[fence] = row
        if not w['start_us'] <= int(row['us']) < w['end_us']:
            continue
        if event == '[bd-job]':
            if row['method'] != '5':
                continue
            if int(row['status'], 16):
                failures[row['pid']] += 1
                continue
            jobs[row['pid']] += 1
            fences.append(int(row['fence']))
        elif event == '[bd-scan]':
            scans.append(row)
        elif event == '[bd-import]':
            imports.setdefault(row['pid'], []).append(row)
        else:
            raise ValueError(event)
    if not scans or not fences or max(fences) - min(fences) + 1 != len(set(fences)) or len(set(fences)) != len(fences):
        raise ValueError('Incomplete display samples or GPU submission sequence')
    images = [json.loads(line) for line in (out / 'launch.jsonl').read_text().splitlines()]
    for capture, frame in zip(captures, images, strict=True):
        if (int(capture['error']) or int(capture['scale']) != frame['scale'] or
                capture['size'] != f"{frame['width']}x{frame['height']}" or
                (int(capture['rgb']) == 0) != (frame['max_rgb'] == 0)):
            raise ValueError(f"Capture mismatch: {frame['file']}")
    starts = sorted(int(owners[f]['us']) for f in fences if int(owners[f]['pid']) == pids[0])
    long_waits = entered = 0
    by_owner = Counter()
    long_by_owner = Counter()
    next_game_calls = overlapping_calls = 0
    durations = {}
    for f in fences:
        job = owners[f]
        if 'elapsed' in job:
            durations.setdefault(job['name'], []).append(int(job['elapsed']))
    for n, submit, offer, done, begin, ready, mapped in swaps:
        if not w['start_us'] <= done < w['end_us'] or not 0 < submit <= begin <= ready <= mapped <= offer <= done:
            continue
        if ready - begin > 50_000:
            long_waits += 1
            index = bisect_left(starts, begin)
            entered += index < len(starts) and starts[index] < ready
        if targets:
            if n not in targets or (targets[n] and targets[n] not in owners):
                raise ValueError(f'Missing GPU task for display request {n}')
            owner = owners[targets[n]]['name'] if targets[n] else 'idle'
            by_owner[owner] += 1
            if ready - begin > 50_000:
                long_by_owner[owner] += 1
                following = owners.get(targets[n] + 1)
                if owner == 'backboardd' and following and int(following['pid']) == pids[0]:
                    next_game_calls += 1
                    start = int(following['us'])
                    end = start + int(following['elapsed'])
                    overlapping_calls += min(end, ready) - max(start, begin) >= 50_000
    layouts = {}
    for pid, rows in imports.items():
        for row in rows:
            if 'layout' not in row:
                continue
            last = int(row['last'])
            if (int(row['done']) < last or last not in owners or owners[last]['pid'] != pid
                    or row['samples'] != '128'):
                raise ValueError(f'Unverified import sample for {pid}')
            layouts.setdefault(pid, set()).add(row['layout'])
    server = {r['pid'] for r in owners.values() if r['name'] == 'backboardd'}
    shared = set().union(*(layouts.get(pid, set()) for pid in server)) & layouts.get(str(pids[0]), set())
    return dict(display_scope='global_retires', game_content_fps=None,
                waits_over_50ms=long_waits, game_submit_entered_during_long_wait=entered,
                queue_snapshots=queue_snapshots(w, owners),
                target_submission_owner=dict(by_owner) if targets else None,
                long_wait_target_owner=dict(long_by_owner) if targets else None,
                long_backboardd_waits_followed_by_game=next_game_calls if targets else None,
                next_game_call_overlap_ge_50ms=overlapping_calls if targets else None,
                submit_call_us={name: dict(count=len(times), mean=round(sum(times) / len(times), 2),
                                           p50=sorted(times)[(len(times) - 1) // 2],
                                           p99=sorted(times)[(len(times) * 99 - 1) // 100],
                                           over_50ms=sum(t > 50_000 for t in times))
                                for name, times in durations.items()} or None,
                matching_idle_layout_hashes=len(shared) if layouts else None,
                game_submits=jobs[str(pids[0])], submits_by_pid=dict(jobs), failed_submits_by_pid=dict(failures),
                first_fence=min(fences), last_fence=max(fences),
                captures=len(captures), direct_captures=sum(int(c['pitch']) > 0 for c in captures),
                capture_zero_rgb=sum(int(c['rgb']) == 0 for c in captures),
                scan_samples=len(scans), scan_zero_rgb=sum(int(s['rgb']) == 0 for s in scans),
                scan_invalid=sum(s['match'] != '1' or s['flush'] != '0' or s['samples'] != '160' for s in scans),
                scan_all_opaque=sum(s['opaque'] == '160' for s in scans),
                imports_by_pid={pid: dict(samples=len(rows), short_reads=sum(r['samples'] != '128' for r in rows),
                                          zero_rgb=sum(int(r['rgb']) == 0 for r in rows),
                                          zero_alpha=sum(int(r['alpha']) == 0 for r in rows),
                                          all_opaque=sum(r['opaque'] == '128' for r in rows),
                                          distinct_hashes=len({r['hash'] for r in rows}))
                                for pid, rows in imports.items()})


if b'[bd-job]' in serial:
    result['graphics'] = diagnose()
if sequence_errors:
    result['swap_sequence_errors'] = sequence_errors
if stage_errors:
    result['swap_stage_errors'] = stage_errors
(out / 'segments.json').write_text(json.dumps(segments, indent=2) + '\n')
(out / 'timing.json').write_text(json.dumps(timing, indent=2) + '\n')
(out / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(summary))
if sequence_errors or stage_errors:
    sys.exit(f'FAIL: swap trace: {sequence_errors + stage_errors}')

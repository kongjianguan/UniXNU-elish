import argparse
import json
from pathlib import Path
import subprocess
import time

import numpy as np

from device import LOCAL, RUNS, append, digest, live, read, require
from yuanshen import BUNDLE, confirm


REFERENCE = Path('/mnt/d/workspace/git_repo/UniXNU-elish/.local/gfx-hil/door73at')
FRAMES = {
    'lock': ('048.png', 'aaec191cd3a400f76274da55e27c8a9d5f242679a7f7201f775f718876341b1b'),
    'desktop': ('054.png', '60cb0c2f51a6deb2159a9dae48915ffa68f4ce0d098fd2972a03a20d67433368'),
    'door': ('091.png', 'fc4851224fc5ad134290f8e0bb32e8203d475ffbfbfe398c71d072be747f1388'),
}


def pixels(folder, name, expected):
    path = live['checked_path'](folder, name)
    require(path.parent == folder and path.suffix == '.png' and digest(path) == expected, 'screenshot hash')
    raw = subprocess.check_output(['magick', path, '-depth', '8', 'rgb:-'], timeout=4)
    return np.frombuffer(raw, dtype=np.uint8).reshape(640, 400, 3).astype(np.float32)


def edges(frame):
    gray = frame.mean(axis=2)
    x = np.zeros_like(gray)
    y = np.zeros_like(gray)
    x[:, 1:-1] = (gray[:, 2:] - gray[:, :-2]) / 2
    y[1:-1] = (gray[2:] - gray[:-2]) / 2
    return np.hypot(x, y)


def match_lock(frame, reference):
    hint, expected = [np.min(data[590:640, 40:360], axis=2) >= 230 for data in (frame, reference)]
    intersect = int(np.sum(hint & expected))
    if intersect < 100 or 2 * intersect < .9 * (int(hint.sum()) + int(expected.sum())):
        return False
    ink = frame[40:140, 60:350].mean(axis=2) >= 200
    rows, columns = np.nonzero(ink)
    if not 1800 <= len(rows) <= 8000:
        return False
    top, bottom = 40 + int(rows.min()), 40 + int(rows.max())
    left, right = 60 + int(columns.min()), 60 + int(columns.max())
    return bool(45 <= top <= 60 and 120 <= bottom <= 135 and 80 <= left <= 125 and 250 <= right <= 340)


def match_desktop(frame, reference):
    expected = edges(reference)[212:640]
    actual = edges(frame)[212:640]
    strong = expected > 12
    if int(strong.sum()) < 1000:
        return False
    denominator = float(np.sqrt((expected * expected).sum() * (actual * actual).sum()))
    if denominator == 0:
        return False
    recall = float((actual[strong] > 8).mean())
    cosine = float((expected * actual).sum()) / denominator
    return bool(recall >= .8 and cosine >= .75)


def match(stage, frame, reference):
    if stage == 'lock':
        return match_lock(frame, reference)
    if stage == 'desktop':
        return match_desktop(frame, reference)
    for top, left, bottom, right in ((488, 26, 623, 196), (293, 13, 349, 34), (22, 23, 51, 54)):
        current, expected = [np.min(data[top:bottom, left:right], axis=2) >= 246 for data in (frame, reference)]
        if 2 * np.sum(current & expected) < .95 * (current.sum() + expected.sum() + 1):
            return False
    return True


def moving(previous, current):
    delta = np.abs(previous - current).mean(axis=2)
    return all(.002 < delta[top:bottom, 205:380].mean() / 255 < .22 for top, bottom in ((50, 245), (380, 585)))


def verify_stage(folder, stage, reference):
    path = folder / (stage + '-samples.jsonl')
    if not path.is_file():
        return False
    lines = path.read_bytes().split(b'\n')[:-1]
    count = 3 if stage == 'door' else 2
    if len(lines) < count:
        return False
    rows = [json.loads(line) for line in lines[-count:]]
    if len({row['pid'] for row in rows}) != 1 or not 0 <= time.monotonic_ns() - rows[-1]['host_ns'] < 12_000_000_000:
        return False
    if not all(2e9 <= later['host_ns'] - earlier['host_ns'] <= 15e9 for earlier, later in zip(rows, rows[1:])):
        return False
    images = [pixels(folder, row['file'], row['sha256']) for row in rows]
    if not all(match(stage, frame, reference) for frame in images):
        return False
    if stage == 'door':
        require(read(folder / 'door-application.json') == dict(identifier=BUNDLE, version='7.3.0', build='1277',
                executable='Yuanshen'), 'unexpected application')
        if not all(moving(left, right) for left, right in zip(images, images[1:])):
            return False
    append(folder / 'recognition.jsonl', dict(stage=stage, reference=FRAMES[stage][1], samples=rows))
    confirm(folder.name, rows[-1]['file'], stage)
    print(stage, rows[-1]['file'], rows[-1]['pid'], flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('run')
    args = parser.parse_args()
    require(live['RUN_ID'].fullmatch(args.run), 'run id')
    folder = live['checked_path'](RUNS, args.run, file=False)
    job = LOCAL / 'hil-queue' / (args.run + '.json')
    deadline = time.monotonic() + 1200
    for stage, (name, expected) in FRAMES.items():
        reference = pixels(REFERENCE, name, expected)
        while time.monotonic() < deadline:
            state = read(job)
            require(state['name'] == args.run and state['tasks'] == ['yuanshen-door'] and state['seconds'] == 900
                    and not state['early'] and state['state'] in ('pending', 'checking', 'ready', 'running')
                    and not (folder / 'failure.log').exists(), 'not an active R45 door run')
            if state['state'] == 'running' and verify_stage(folder, stage, reference):
                break
            time.sleep(1)
        else:
            raise TimeoutError(stage)


if __name__ == '__main__':
    main()

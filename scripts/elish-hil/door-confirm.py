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


def match(stage, frame, reference):
    if stage != 'door':
        region = slice(210, 640) if stage == 'lock' else slice(150, 640)
        error = np.sqrt(np.mean(np.square(frame[region] - reference[region]))) / 255
        return bool(error < .055)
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

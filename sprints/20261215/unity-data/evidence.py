import hashlib
import json
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT / '.local'
WORK = LOCAL / 'gfx-work/unity-data'
HIL = LOCAL / 'gfx-hil'
LEGACY = ROOT / 'sprints/20261212/rel-bangdream-120'
CLIENT = ROOT / 'sprints/20261214/client/launches.json'
APP = 'com.bilibili.star'
TARGET = '99edc111ba184c372a488b566618f8a3d2cf82d54e5dbc5807cbbe17b48ed333'
PACKAGE = LOCAL / 'elish-ipa' / TARGET
DECODER = LOCAL / 'gfx-work/weather-trace/target/debug/bangdream-trace'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open('rb') as stream:
        return [json.loads(line) for line in stream]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encoded(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def fingerprint(data):
    return hashlib.sha256(encoded(data)).hexdigest()


def command(*args):
    env = dict(os.environ, TMPDIR=str(WORK), DEVELOPER_DIR='/Library/Developer/CommandLineTools')
    return subprocess.check_output(args, cwd=WORK, env=env, stderr=subprocess.DEVNULL, timeout=60)


def receipt(folder, row, operation):
    file = folder / row['file']
    require(row['argv'][0] == operation and row['status'] == 'OK' and
            file.stem == f"{row['seq']:03d}" and file.resolve().parent == folder and
            digest(file) == row['sha256'], '回执内容或摘要不匹配')
    return file

import argparse
import hashlib
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODULE = ROOT / 'scripts/wsl/performance/cpu-irq'
RECEIPT = HERE / 'collection-results.json'
MEASURE = runpy.run_path(str(MODULE / 'measure.py'))['measure']


def checked_console(path):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT) or resolved != path or not resolved.is_file() or resolved.is_symlink():
        raise ValueError('控制台证据路径异常')
    return resolved


def recompute(path):
    path = checked_console(path)
    measured = MEASURE(path)
    exercise = path.parent / 'cpu-irq-exercise.json'
    receipt = None
    if exercise.is_file() and not exercise.is_symlink():
        with exercise.open('rb') as stream:
            receipt = hashlib.file_digest(stream, 'sha256').hexdigest()
    result = dict(
        module='04 CPU-IRQ-CLOCK',
        evidence=str(path.relative_to(ROOT)),
        exercise_receipt_sha256=receipt,
        **measured,
    )
    result['services_included'] = False
    return result


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('console', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = recompute(args.console)
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    if args.write:
        if RECEIPT.is_symlink():
            raise ValueError('复算回执路径异常')
        RECEIPT.write_bytes(data)
    elif RECEIPT.exists():
        if RECEIPT.is_symlink() or RECEIPT.read_bytes() != data:
            raise ValueError('复算回执与现有结果不一致')
    print(data.decode(), end='')


if __name__ == '__main__':
    main()

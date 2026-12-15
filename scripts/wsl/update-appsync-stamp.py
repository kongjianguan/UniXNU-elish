import argparse
import hashlib
from pathlib import Path
import os
import tempfile


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return sha_bytes(Path(path).read_bytes())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--device', type=Path, required=True)
    parser.add_argument('--stamp', type=Path, required=True)
    args = parser.parse_args()
    if not args.stamp.exists():
        print('no performance stamp to update')
        raise SystemExit(0)
    entries = []
    for line in args.stamp.read_text().splitlines():
        value, relative = line.split('  ', 1)
        entries.append([value, relative])
    series = [entry for entry in entries if entry[1] == 'patches/xnu/series']
    if len(series) != 1:
        raise SystemExit('performance stamp has no unique patches/xnu/series entry')
    for value, relative in entries:
        if relative in ('patches/xnu/series', 'patches/xnu/elish-appsync.patch'):
            continue
        path = args.device / relative
        if not path.is_file() or sha(path) != value:
            raise SystemExit('performance stamp input differs: ' + relative)
    series_path = args.device / 'patches/xnu/series'
    series_text = series_path.read_text()
    series_lines = series_text.splitlines(keepends=True)
    app_lines = [index for index, line in enumerate(series_lines) if line.rstrip('\n') == 'elish-appsync.patch']
    if len(app_lines) != 1:
        raise SystemExit('patches/xnu/series must contain exactly one elish-appsync.patch line')
    without_appsync = ''.join(line for index, line in enumerate(series_lines) if index != app_lines[0]).encode()
    current_series = sha_bytes(series_text.encode())
    previous_series = sha_bytes(without_appsync)
    stored_series = series[0][0]
    if stored_series not in (current_series, previous_series):
        raise SystemExit('performance stamp series hash differs from the current or pre-AppSync series')
    appsync_patch = sha(args.device / 'patches/xnu/elish-appsync.patch')
    app_entries = [entry for entry in entries if entry[1] == 'patches/xnu/elish-appsync.patch']
    if len(app_entries) > 1:
        raise SystemExit('performance stamp contains duplicate AppSync entries')
    if stored_series == current_series and len(app_entries) == 1 and app_entries[0][0] == appsync_patch:
        print('performance stamp already matches the AppSync kernel inputs')
        raise SystemExit(0)
    updated = [[current_series if relative == 'patches/xnu/series' else value, relative]
               for value, relative in entries if relative != 'patches/xnu/elish-appsync.patch']
    updated.append([appsync_patch, 'patches/xnu/elish-appsync.patch'])
    text = ''.join(f'{value}  {relative}\n' for value, relative in updated)
    args.stamp.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=args.stamp.parent, prefix=args.stamp.name + '.',
                                     delete=False) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    os.chmod(temporary, 0o644)
    temporary.replace(args.stamp)
    print('updated performance stamp with elish-appsync.patch')

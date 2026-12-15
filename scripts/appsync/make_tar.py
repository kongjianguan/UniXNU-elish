import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import stat
import tarfile


def sha_file(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    runtime = args.runtime_dir.resolve()
    report = json.loads((runtime / 'build-report.json').read_text())
    expected = report.get('payload_files', {})
    actual = sorted(path.relative_to(runtime).as_posix()
                    for path in (runtime / 'appsync').rglob('*') if path.is_file() or path.is_symlink())
    if actual != sorted(expected) or any((runtime / name).is_symlink() for name in actual):
        raise SystemExit('runtime tree differs from build-report.json')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with args.output.open('wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode='w', format=tarfile.PAX_FORMAT) as archive:
                for name in actual:
                    path = runtime / name
                    data = path.read_bytes()
                    metadata = expected[name]
                    mode = stat.S_IMODE(path.stat().st_mode)
                    if (mode, len(data), sha_bytes(data)) != (metadata['mode'], metadata['bytes'], metadata['sha256']):
                        raise SystemExit('runtime file differs from report: ' + name)
                    info = tarfile.TarInfo(name)
                    info.size, info.mode, info.mtime = len(data), mode, 0
                    info.uid = info.gid = 0
                    info.uname = info.gname = ''
                    archive.addfile(info, io.BytesIO(data))
                    count += 1
    print(f'TAR {args.output} SHA256 {sha_file(args.output)} FILES {count}')

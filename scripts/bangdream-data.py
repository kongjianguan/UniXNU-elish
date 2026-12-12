import hashlib
import json
from pathlib import Path
import sys
import tarfile
import zipfile


def digest(stream):
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory(bundle, members, prefix, open_file):
    files = {}
    for name in members:
        if not name.startswith(prefix):
            continue
        key = name.removeprefix(prefix)
        if key in files:
            raise ValueError(f'{bundle}: duplicate Data file {key}')
        with open_file(name) as stream:
            files[key] = digest(stream)
    if not files:
        raise ValueError(f'{bundle}: no Unity Data files')
    return files


ipa, archive = map(Path, sys.argv[1:])
with zipfile.ZipFile(ipa) as source, tarfile.open(archive, 'r:gz') as staged:
    base = 'BanGDream.app/Data/'
    expected = inventory(ipa, (f.filename for f in source.infolist() if not f.is_dir()), 'Payload/' + base, source.open)
    actual = inventory(archive, (f.name for f in staged if f.isfile()), base, staged.extractfile)
if expected != actual:
    raise ValueError(sorted(name for name in expected.keys() | actual.keys() if expected.get(name) != actual.get(name)))
with ipa.open('rb') as original, archive.open('rb') as uploaded:
    print(json.dumps(dict(ipa_sha256=digest(original), archive_sha256=digest(uploaded),
                          equal_files=len(expected), data_sha256=expected), indent=2, sort_keys=True))

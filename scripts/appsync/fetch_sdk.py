import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def valid(sdk):
    settings = sdk / 'SDKSettings.json'
    return (sdk.is_dir() and settings.is_file() and
            json.loads(settings.read_text()).get('CanonicalName') == 'iphoneos17.0' and
            (sdk / 'usr/lib/libz.tbd').is_file() and
            (sdk / 'System/Library/Frameworks/Foundation.framework/Headers/Foundation.h').is_file())


def ensure():
    source = json.loads((ROOT / 'sdk-sources.json').read_text())['iphoneos17']
    cache = REPO / '.local/appsync-sdk'
    sdk = cache / source['directory']
    if valid(sdk):
        return sdk
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / source['asset']
    if not archive.is_file() or sha(archive) != source['sha256']:
        request = urllib.request.Request(source['url'], headers={'User-Agent': 'UniXNU-elish-appsync'})
        with urllib.request.urlopen(request, timeout=900) as response:
            archive.write_bytes(response.read())
        if sha(archive) != source['sha256']:
            raise ValueError('iPhoneOS SDK archive digest mismatch')
    with tempfile.TemporaryDirectory(prefix='sdk-', dir=cache) as temporary:
        temporary = Path(temporary)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(temporary)
        candidate = temporary / source['directory']
        if not valid(candidate):
            raise ValueError('iPhoneOS SDK archive has unexpected contents')
        replacement = cache / (source['directory'] + '.replacement')
        if replacement.exists():
            raise ValueError('stale SDK replacement directory exists')
        candidate.rename(replacement)
        if sdk.exists():
            old = cache / (source['directory'] + '.invalid')
            if old.exists():
                raise ValueError('stale invalid SDK directory exists')
            sdk.rename(old)
            replacement.rename(sdk)
            shutil.rmtree(old)
        else:
            replacement.rename(sdk)
    return sdk


if __name__ == '__main__':
    print(ensure())

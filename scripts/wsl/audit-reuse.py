import hashlib
import json
from pathlib import Path
import subprocess
import tomllib


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / '.local/images/door-73reuse'
COMMIT = '18d853224f20a77c93d963aff44e6eb0a4122b16'
RECIPE = 'e8c093a7c5667cd3f80954180e935428ddd3be1c10052f35b7597af8dc10bf31'
MANIFEST = '1a75bcca074e4f0d00144a2b961a30f1c2469cb68127c3fff2e619814b739389'
PARENT = '.local/images/door-73depth/verified-inputs/parent/'
COPIES = {PARENT + name: '.local/images/hotapp02/inputs/door-ram02/' + name for name in
          ('scripts/wsl/verify-elish-source.sh', 'scripts/build-performance-kernel.sh')}


def matches(path, expected):
    path = ROOT / path
    if not path.is_relative_to(ROOT) or path.resolve() != path or not path.is_file():
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == expected


def audit():
    recipe = BASE / 'release-recipe.toml'
    manifest = BASE / 'door-73reuse.manifest.json'
    if not matches(recipe, RECIPE) or not matches(manifest, MANIFEST):
        raise ValueError('door73at recipe or manifest changed')
    data = json.loads(manifest.read_bytes())
    inputs = tomllib.loads(recipe.read_text())['input']
    if data['commit'] != COMMIT or inputs != {name: dict(path=name, sha256=digest)
                                               for name, digest in data['inputs'].items()}:
        raise ValueError('door73at inventory mismatch')
    tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT, text=True).split('\0'))
    report = dict(inputs=len(inputs), tracked=0, local=0, historical=[], copies={}, missing=[], changed=[])
    for name, entry in inputs.items():
        if matches(name, entry['sha256']):
            report['tracked' if name in tracked else 'local'] += 1
            continue
        if name in COPIES and matches(COPIES[name], entry['sha256']):
            report['copies'][name] = COPIES[name]
        elif not name.startswith('.local/'):
            content = subprocess.check_output(['git', '--no-replace-objects', 'show', COMMIT + ':' + name], cwd=ROOT)
            if hashlib.sha256(content).hexdigest() == entry['sha256']:
                report['historical'].append(name)
            else:
                report['changed'].append(name)
        else:
            report['changed' if (ROOT / name).exists() else 'missing'].append(name)
    return report


if __name__ == '__main__':
    result = audit()
    print(json.dumps(result, indent=2))
    raise SystemExit(int(any(result[key] for key in ('historical', 'copies', 'missing', 'changed'))))

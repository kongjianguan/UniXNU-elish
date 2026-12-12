from pathlib import Path
import subprocess
import sys
import tomllib

here = Path(__file__).parent
wt = Path('wifi-ajfix/wt')
recipe = wt / 'release-recipe.toml'
r = tomllib.loads(recipe.read_text())
items = sorted({key for component in r['component'].values() for key in component.get('patches', [])})
argv = [sys.executable, str(here / 'verify-release-invariants.py'), '--recipe', str(recipe),
        '--candidate', 'out/p2-v11-debug-hil.img', '--baseline', 'out/p2-v3-debug-hil.img',
        '--out', str(here / 'inventory.json')]
for key in items:
    entry = r['input'][key]
    if 'path' in entry:
        path = wt / entry['path']
    else:
        path = wt / 'patches/xnu/upstream' / (key + '.patch')
    argv.extend(['--patch-file', f'{key}={path}'])
raise SystemExit(subprocess.call(argv))

import argparse
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/upstream'))
import sources

TOOLS = runpy.run_path(str(ROOT / 'scripts/upstream/verify-profile.py'))
check = TOOLS['check']
HEAD = 'a28c12ee2abee7ad6297c43f54a2629a6c3c33d1'
ARCHIVE = 'd47d7b1f517d0d4d3f5c0204fc8265fcebb51a5cd655d7183654c12a6f5ebe7a'


def classify(stage, archive, component):
    entries = component['patches']
    hashes, data = sources.scan_archive(archive, component['files'], expected=component['files'],
                                        keep={row['target'] for row in entries})
    sources.write_tree(stage, {row['target']: data[row['target']] for row in entries if row['target'] in data})
    result = {}
    for row in entries:
        name = row['target']
        patch = TOOLS['checked'](ROOT, row['path'], row['sha256'])
        check(sources.patch_targets(patch) == [name], name)
        if hashes.get(name) == row['after_sha256']:
            status = 'equivalent'
        else:
            command = ['git', 'apply', '--check', '--directory=' + str(stage.relative_to(ROOT)), patch]
            attempt = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            if attempt.returncode:
                check(attempt.returncode == 1 and name in attempt.stderr, attempt.stderr)
                status = 'conflict'
            else:
                sources.apply_patch(stage, patch)
                status = 'identical' if sources.sha(stage / name) == row['after_sha256'] else 'applies_with_drift'
        result[name] = status
    changed = [name for name, value in component['files'].items() if hashes.get(name) != value]
    return dict(files=len(component['files']), absent=sum(name not in hashes for name in component['files']),
                different_from_local=len(changed), patches=result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['locked', 'head'])
    parser.add_argument('--donor', required=True, type=Path)
    args = parser.parse_args()
    component = sources.read_json(TOOLS['checked'](ROOT, 'scripts/upstream/graphics.lock.json', TOOLS['LOCK_SHA']))['sources']['adrenometal']
    expected = component['archive_sha256'] if args.mode == 'locked' else ARCHIVE
    raw = sys.stdin.buffer.read((8 << 20) + 1)
    check(len(raw) <= 8 << 20 and sources.sha_bytes(raw) == expected, 'unexpected archive')
    with TOOLS['reservation'](args.donor.resolve(strict=True)) as (stage, budget):
        archive = stage / 'source.tar.gz'
        with archive.open('xb') as output:
            output.write(raw)
        report = classify(stage / 'source', archive, component)
        if args.mode == 'locked':
            check(set(report['patches'].values()) == {'identical'}, 'locked patch results')
            actual = {**sources.scan_archive(archive, component['files'])[0],
                      **sources.collect_hashes(stage / 'source', report['patches'])}
            check(actual == component['files'], 'locked sources')
        report.update(commit=component['commit'] if args.mode == 'locked' else HEAD, sha256=expected)
        print(report)
        sources.save_json(stage / 'verification.json', dict(result=report, budget=budget))


if __name__ == '__main__':
    main()

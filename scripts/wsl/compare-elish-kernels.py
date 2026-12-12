import argparse
import difflib
from functools import cache
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tomllib


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@cache
def strings(path):
    output = subprocess.check_output(['llvm-objdump', '--macho', '--section=__TEXT,__cstring', path])
    rows = re.findall(rb'^([0-9a-f]{16})  (.*)$', output, re.M)
    return {int(address, 16): value for address, value in rows}


def instructions(path, symbol, expected):
    output = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn',
                                      '--disassemble-symbols=' + symbol, path], text=True)
    rows = re.findall(r'^\s*([0-9a-f]+):\s+(\S.*)$', output, re.M)
    first, end = int(rows[0][0], 16), int(rows[-1][0], 16) + 4

    def relative(match):
        address = int(match[0], 16)
        return f'@{address - first:+#x}' if first <= address < end else '@external'

    lines = [re.sub(r'0x[0-9a-f]{12,}', relative, line) for _, line in rows]
    if hashlib.sha256('\n'.join(lines).encode()).hexdigest() != expected:
        raise ValueError(f'Inconsistent disassembly of {symbol}')
    references = []
    for i, ((_, first_op), (_, second_op)) in enumerate(zip(rows, rows[1:])):
        page = re.match(r'adrp\s+(x\d+), (0x[0-9a-f]+)', first_op)
        offset = re.match(r'add\s+x\d+, (x\d+), #(0x[0-9a-f]+)$', second_op)
        if not page or not offset or page[1] != offset[1]:
            continue
        address = int(page[2], 16) + int(offset[2], 16)
        value = strings(path).get(address)
        if value is not None:
            references.append(dict(offset=i * 4, sha256=hashlib.sha256(value).hexdigest(),
                                   value=value.decode(errors='replace') if symbol == '_native_gpu_addon_mount' else None))
    calls = [line for line in lines if line.startswith(('bl\t', 'blr\t'))]
    return lines, references, calls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    device = root / 'wifi-ajfix/wt'
    offline = device / 'build/offline'
    kernel = 'build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho'
    paths = {
        'discovery_v2': offline / 'preflight/discovery/v2/kernel.macho',
        'discovery_v3': offline / 'preflight/discovery/v3/kernel.macho',
        'edb25': root / 'wt-b2-persist' / kernel,
        'target': device / kernel,
    }
    report = json.loads(args.report.read_text())
    recipe = device / 'release-recipe.toml'
    if report['recipe_sha256'] != sha(recipe) or report['target']['artifacts']['kernel'] != sha(paths['target']):
        raise ValueError('Mismatched recipe or target kernel')
    if sha(paths['edb25']) != 'fb0626981d041884a51e0a1100d1d22bf3e7cd214160a72fb7fdcc93c40b3eda':
        raise ValueError('Mismatched EDB25 kernel')
    verify = device / 'scripts/verify-release-invariants.py'
    rules = runpy.run_path(str(verify))
    contract = tomllib.loads(recipe.read_text())
    expected = contract['kernel_function']
    compared = {}
    for name, binary in paths.items():
        checks = rules['check_functions'](rules['Audit'](), contract, binary, baseline=True)
        if set(checks) != set(expected):
            raise ValueError(f'Incomplete function index for {name}')
        compared[name] = checks
    if compared['target'] != report['target']['kernel_functions']:
        raise ValueError('Stage 1 target fingerprint mismatch')
    compared['p2_v3'] = report['baseline']['kernel_functions']
    kernels = {k: sha(path) for k, path in paths.items()}
    kernels['p2_v3'] = report['baseline']['artifacts']['kernel']
    results = {}
    for key, spec in expected.items():
        digests = {name: checks[key].get('sha256') for name, checks in compared.items()}
        matches = [name for name, value in digests.items() if value == spec['sha256']]
        target = compared['target'][key]
        if not target['present']:
            raise ValueError(key)
        results[key] = dict(symbol=spec['symbol'], expected=spec['sha256'], fingerprints=digests,
                            matches_recipe=matches, matches_target=[name for name, value in digests.items()
                                                                   if name != 'target' and value == target['sha256']],
                            target_patterns=target['patterns'])
        if 'edb25' not in results[key]['matches_target']:
            old, old_refs, old_calls = instructions(paths['edb25'], spec['symbol'], digests['edb25'])
            new, new_refs, new_calls = instructions(paths['target'], spec['symbol'], digests['target'])
            results[key]['direct_string_references'] = dict(edb25=old_refs, target=new_refs)
            results[key]['same_call_sequence'] = old_calls == new_calls
            results[key]['same_mnemonics'] = [line.split()[0] for line in old] == [line.split()[0] for line in new]
            changes = list(difflib.unified_diff(old, new, 'edb25', 'target', n=1, lineterm=''))
            results[key]['edb25_diff'] = changes
            results[key]['edb25_lines'] = len(old)
            results[key]['target_lines'] = len(new)
    output = dict(stage1_sha256=sha(args.report), recipe_sha256=sha(recipe), verifier_sha256=sha(verify),
                  llvm=subprocess.check_output(['llvm-objdump', '--version'], text=True).splitlines()[0],
                  kernel_sha256=kernels, functions=results, verdict=report['verdict'], blocks=report['blocks'])
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()

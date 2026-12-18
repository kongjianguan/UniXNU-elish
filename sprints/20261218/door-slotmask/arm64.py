import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

from native import LIBRARY, PATCH, PATCH_SHA, ROOT, SOURCE, SOURCES, TARGET, UPDATED, checked, identity, require


HERE = Path(__file__).resolve().parent
INDEX = HERE.parent / 'door-index-hil'
sys.path.insert(0, str(INDEX))
COST = runpy.run_path(str(INDEX / 'profile-cost.py'))
PC = COST['PC']
STAGE = ROOT / '.local/win-draw-work/sm01'
BASE = ROOT / COST['SOURCES']


def compare_specs(baseline, control, trial):
    require(baseline['target'] == control['target'] == TARGET and len(baseline['patches']) == 17, 'baseline')
    require(control == dict(baseline, tools=control['tools'], env=control['env']), 'control sources')
    for key, value in baseline['env'].items():
        if key not in ('AR_aarch64_apple_ios', 'CC_aarch64_apple_ios'):
            require(control['env'][key] == value, 'profile flags')
    patch = PATCH.relative_to(ROOT).as_posix()
    require(control['compiled_sources'][SOURCE] != UPDATED and len(control['compiled_sources']) == 6073, 'target')
    require(trial == dict(control, compiled_sources=control['compiled_sources'] | {SOURCE: UPDATED},
                          patches=control['patches'] + [patch], inputs=control['inputs'] | {patch: PATCH_SHA}),
            'not an isolated slotmask patch')


def functions(data, count):
    tables = COST['symbols'](data)
    require(len(tables) == count, 'member count')
    result = {}
    for name, member in COST['objects'](data):
        names = tables.pop(name)
        require(member[:8] == bytes.fromhex('cffaedfe0c000001'), 'non-ARM64 object')
        offsets = sorted(names)
        for index, start in enumerate(offsets):
            for symbol in names[start]:
                if not symbol.endswith(('RenderLowering>::draw_rebound', 'RenderLowering>::draw_resident')):
                    continue
                method = symbol.rsplit('::', 1)[1]
                text, relocations = PC['text_section'](member)
                end = offsets[index + 1] if index + 1 < len(offsets) else len(text)
                require(method not in result and 0 <= start < end <= len(text), 'ambiguous function')
                result[method] = (member, start, end, sum(start <= pos < end for pos in relocations))
    require(not tables and 'draw_rebound' in result, 'missing target')
    return result


def decode(member, start, end):
    raw = subprocess.check_output(['llvm-objdump-20', '-d', '--no-show-raw-insn', '--start-address=' + hex(start),
                                   '--stop-address=' + hex(end), '-'], input=member).decode()
    lines = {int(address, 16) - start: ' '.join(body.split()) for address, body in
             re.findall(r'^\s*([0-9a-f]+):\s+([^\n]+)', raw, re.M)}
    require(list(lines) == list(range(0, end - start, 4)) and '<unknown>' not in raw, 'incomplete disassembly')
    return lines


def mask_path(lines, start):
    expected = {0x18c4: 'cmp x14, #0xf0', 0x18c8: 'cset w11, hi', 0x18d8: 'stp q0, q0, [x6]',
                0x18f0: 'add x9, x9, #0x10', 0x1920: 'cmp w0, #0x80', 0x1948: 'cmp w0, #0x40',
                0x1954: 'lsl x0, x13, x0', 0x195c: 'tst x2, x0', 0x1964: 'cmp x22, #0x40',
                0x196c: 'orr x13, x2, x0', 0x1970: 'str x13, [x1]', 0x19a0: 'ldur w3, [x2, #-0x5]',
                0x19ac: 'ldurb w3, [x2, #-0x1]', 0x19b8: 'ldrb w3, [x2]', 0x19c8: 'cmp x22, #0x40'}
    require(expected.items() <= lines.items(), 'slotmask instructions')
    for offset, mnemonic, target in [(0x1910, 'tbz w13, #0x0,', 0x197c), (0x1924, 'b.hs', 0x197c),
                                     (0x194c, 'b.hs', 0x197c), (0x1960, 'b.ne', 0x19f8), (0x19c4, 'b', 0x19f8),
                                     (0x1968, 'b.hs', 0x1c2c), (0x19cc, 'b.eq', 0x1c2c)]:
        require(lines[offset].split(' <')[0] == f'{mnemonic} {hex(start + target)}', 'slotmask branch')


def analyze(mode, window=None):
    prefix = STAGE / mode
    spec = json.loads((prefix / 'sources.json').read_bytes())
    receipt = json.loads((prefix / 'result.json').read_bytes())
    archive = STAGE / ('o' if mode == 'offset' else 's') / TARGET / 'release' / LIBRARY
    data = checked(archive, receipt['sha256']).read_bytes()
    require(identity(spec) == receipt['key'] and len(data) == receipt['bytes'] and
            receipt['key'][:32].encode() in data, 'archive identity')
    stats = {}
    for name, (member, start, end, relocations) in functions(data, receipt['arm64_objects']).items():
        lines = decode(member, start, end)
        stats[name] = dict(bytes=end - start, instructions=len(lines), relocations=relocations,
                           calls=sum(line.startswith(('bl ', 'blr ')) for line in lines.values()),
                           object_sha256=PC['digest'](member), start=hex(start))
        if name == 'draw_rebound':
            if mode == 'slotmask':
                mask_path(lines, start)
            for offset, line in lines.items():
                if window and window[0] <= offset < window[1]:
                    print(hex(offset), line)
            stats[name]['shifts'] = [hex(offset) for offset, line in lines.items()
                                     if re.fullmatch(r'lsl x\d+, x\d+, x\d+', line)]
    print(mode, json.dumps(stats))
    return spec, receipt, stats


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', nargs='?', choices=('offset', 'slotmask'))
    parser.add_argument('--window', nargs=2, type=lambda value: int(value, 0))
    args = parser.parse_args()
    if args.mode:
        analyze(args.mode, args.window)
    else:
        control, trial = [analyze(mode) for mode in ('offset', 'slotmask')]
        compare_specs(json.loads(checked(BASE, SOURCES).read_bytes()), control[0], trial[0])
        require(control[1]['exports_sha256'] == trial[1]['exports_sha256'], 'exports changed')

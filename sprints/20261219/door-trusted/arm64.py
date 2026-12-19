import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from native import BASE, LIBRARY, ROOT, STAGE, TARGET, checked, compare_specs, identity, require


def objects(library):
    require(library.startswith(b'!<arch>\n'), 'archive signature')
    position = 8
    while position < len(library):
        header = library[position:position + 60]
        require(len(header) == 60 and header.endswith(b'`\n'), 'archive header')
        length = int(header[48:58])
        prefix = int(header[3:16]) if header.startswith(b'#1/') else 0
        position += 60
        require(0 <= prefix < length <= len(library) - position, 'archive bounds')
        name = library[position:position + prefix].rstrip(b'\0') if prefix else header[:16].strip()
        if name != b'__.SYMDEF':
            yield name.decode(), library[position + prefix:position + length]
        position += length + length % 2
    require(position == len(library), 'archive alignment')


def symbols(library):
    output = subprocess.check_output(['llvm-nm-20', '--no-llvm-bc', '-n', '--defined-only', '-'], input=library)
    result = {}
    for line in output.decode().splitlines():
        if line.endswith('.o:'):
            name = line[:-1]
            require(name not in result, 'duplicate archive member')
            result[name] = {}
        elif line[16:19] in (' t ', ' T '):
            result[name][int(line[:16], 16)] = line[19:]
    return result


def target_function(library, symbol='_nmb_device_open_with_policy'):
    tables = symbols(library)
    for member, data in objects(library):
        names = tables.get(member)
        if not names or symbol not in names.values():
            continue
        start = next(address for address, name in names.items() if name == symbol)
        following = [address for address in names if address > start]
        stop = min(following) if following else len(data)
        raw = subprocess.check_output(
            ['llvm-objdump-20', '-d', '-r', '--no-show-raw-insn', '--start-address=' + hex(start),
             '--stop-address=' + hex(stop), '-'], input=data).decode()
        lines = [(address, body) for address, body in re.findall(r'^\s*([0-9a-f]+):\s+(.+)$', raw, re.M)
                 if not body.startswith('ARM64_RELOC')]
        require(len(lines) == (stop - start) // 4, 'incomplete disassembly')
        return dict(member=member, start=start, stop=stop, bytes=stop - start,
                    instructions=len(lines), raw=raw, lines=lines, member_sha256=hashlib.sha256(data).hexdigest())
    raise ValueError('missing target function')


def policy_call(function):
    return [line.strip() for line in function['raw'].splitlines() if '_getprogname' in line]


def require_policy_pair(before, after):
    require(not policy_call(before) and len(policy_call(after)) == 1, 'getprogname gate')
    require(after['bytes'] > before['bytes'], 'policy path size')
    raw = after['raw']
    position = raw.index('_getprogname')
    window = raw[position:position + 2500]
    require('_strlen' in window and re.search(r'cmp\s+x0, #0x8', window), 'process name length')
    for marker in ('#0x7559', '#0x6e61', '#0x6873', '#0x6e65'):
        require(marker in window, 'process name bytes')
    require('mov\tw8, #0x101' in window and re.search(r'strh\s+w8, \[sp, #0x[0-9a-f]+\]', window),
            'policy flags')
    require('#0x101' not in before['raw'] and 'Yuanshen' not in before['raw'], 'policy flags absent in control')


def check_pair():
    control_spec = json.loads((STAGE / 'offset/sources.json').read_bytes())
    trial_spec = json.loads((STAGE / 'unsafeoff/sources.json').read_bytes())
    compare_specs(control_spec, trial_spec)
    control = checked(STAGE / 'o' / TARGET / 'release' / LIBRARY,
                      json.loads((STAGE / 'offset/result.json').read_bytes())['sha256']).read_bytes()
    trial = checked(STAGE / 'u' / TARGET / 'release' / LIBRARY,
                    json.loads((STAGE / 'unsafeoff/result.json').read_bytes())['sha256']).read_bytes()
    before = target_function(control)
    after = target_function(trial)
    require_policy_pair(before, after)
    print(json.dumps({
        'offset': {key: before[key] for key in ('member', 'start', 'bytes', 'instructions', 'member_sha256')},
        'unsafeoff': {key: after[key] for key in ('member', 'start', 'bytes', 'instructions', 'member_sha256')},
        'unsafeoff_getprogname_calls': policy_call(after),
    }, sort_keys=True))
    return before, after


if __name__ == '__main__':
    check_pair()

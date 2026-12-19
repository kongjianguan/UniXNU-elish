import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / '.local/win-draw-work'
BUILD = Path('/home/misaka/workspace/unixnu-elish-build')
TREE = BUILD / 'wifi-ajfix/wt/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree'
SOURCE = TREE / '.cache/xnu-work'
OBJECTS = TREE / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/bsd/DEVELOPMENT'
PATCH = ROOT / 'scripts/wsl/patches/elish-encode-prime.patch'
UNIT = Path('bsd/kern/proc_info.c')
CLANG = Path('/opt/unixnu-linux/llvm/bin/clang-24')
CHECKS = {
    SOURCE / UNIT: 'f700edb2972d3f356e8e3af85aae8a9ec0030082b5518f92ba8e2075d760b696',
    SOURCE / 'osfmk/kern/sched_clutch.c': 'c5114f02afcbdb3c17553b4af4ca31b5131ee37cd62c3187b55d0f2754a72267',
    SOURCE / 'osfmk/kern/sched_prim.c': '7a8a87dd5ee0d04b4284a3c16765b063e0ea328d147722cbc035d9880cb84a8c',
    OBJECTS / 'proc_info.o.json': '90c3adc6b5e07560d6d9d1b365d79d26733fcee51b0819b710304eda1a5f863c',
    OBJECTS / 'proc_info.o': '3097b2aa16ad96996912b8f8857cfa3017bf434e7a66f19e992eea00a6d5f01d',
    CLANG: '24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887',
}
reserve = runpy.run_path(str(ROOT / 'sprints/20261218/door-slotmask/reserve.py'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checked():
    for path, expected in CHECKS.items():
        require(sha(path) == expected, path)


def text_symbols(path):
    rows = []
    for line in subprocess.check_output(['llvm-nm-20', '-n', '--defined-only', str(path)], text=True).splitlines():
        bits = line.split()
        if len(bits) == 3 and bits[1] in ('t', 'T'):
            rows.append((int(bits[0], 16), bits[2]))
    return rows


def symbol_range(symbols, name):
    for index, (address, symbol) in enumerate(symbols):
        if symbol == name:
            require(index + 1 < len(symbols), 'last symbol ' + name)
            return address, symbols[index + 1][0]
    raise ValueError('missing symbol ' + name)


def call_addresses(assembly, target):
    pattern = re.compile(r'^\s*([0-9a-f]+):.*\bbl\s+' + re.escape(target) + r'\s*$')
    return [int(match.group(1), 16) for line in assembly.decode().splitlines()
            if (match := pattern.match(line))]


def compile_unit(stage, name, source):
    record = json.loads((OBJECTS / 'proc_info.o.json').read_text().strip().removesuffix(','))
    require(Path(record['directory']) == OBJECTS and Path(record['file']) == SOURCE / UNIT, 'unexpected unit')
    command = record['arguments']
    require(command[0] == str(CLANG) and command.count('-o') == command.count(record['file']) == 1, 'compiler')
    output = stage / (name + '.o')
    command[command.index(record['file'])] = str(source)
    command[command.index('-o') + 1] = str(output)
    completed = subprocess.run(command, cwd=OBJECTS, text=True, capture_output=True)
    if completed.returncode:
        sys.stderr.write(completed.stderr[-8000:])
        raise subprocess.CalledProcessError(completed.returncode, command)
    header = subprocess.check_output(['llvm-objdump-20', '--macho', '--private-header', output], text=True)
    require('ARM64' in header and 'OBJECT' in header, 'target')
    symbols = subprocess.check_output(['llvm-nm-20', '-u', output], text=True).split()
    assembly = subprocess.check_output(['llvm-objdump-20', '--macho', '-d', output])
    (stage / (name + '.asm')).write_bytes(assembly)
    digest = sha(output)
    print(name, output.stat().st_size, digest)
    if name == 'offset':
        require(digest == CHECKS[OBJECTS / 'proc_info.o'], 'baseline object differs from original')
    return set(symbols), assembly


def replay(stage):
    checked()
    candidate = stage / UNIT
    candidate.parent.mkdir(parents=True)
    shutil.copyfile(SOURCE / UNIT, candidate)
    subprocess.run(['git', 'apply', '--directory=' + str(stage.relative_to(ROOT)), PATCH], check=True)
    helper = candidate.read_text().split('static void\nelish_prefer_encode_prime(', 1)[1].split('\n#endif', 1)[0]
    (stage / 'helper.h').write_text('static void\nelish_prefer_encode_prime(' + helper + '\n')
    test = stage / 'host'
    subprocess.run(['clang-20', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', stage, HERE / 'test.c', '-o', test], check=True)
    subprocess.run([test], check=True)
    baseline, original = compile_unit(stage, 'offset', SOURCE / UNIT)
    experiment, assembly = compile_unit(stage, 'prime', candidate)
    added = experiment - baseline
    expected = {
        '_PE_parse_boot_argn', '_csproc_get_identity', '_ml_get_cluster_count',
        '_ml_get_die_cluster_id', '_ml_get_topology_info', '_proc_getcdhash',
        '_proc_selfname', '_thread_bind_cluster_id', '_thread_bound_cluster_id',
        '_thread_get_requested_qos',
    }
    require(expected <= added, ('missing imports', sorted(expected - added)))
    require('_thread_bind_cluster_id' in added and b'_thread_bind_cluster_id' in assembly
            and b'_thread_bind_cluster_id' not in original, 'missing soft bind')
    require(assembly.count(b'bl\t_thread_bind_cluster_id') == 1, 'unexpected bind sites')
    offset_symbols = text_symbols(stage / 'offset.o')
    prime_symbols = text_symbols(stage / 'prime.o')
    require('_elish_prefer_encode_prime' not in {name for _, name in offset_symbols}
            and '_elish_prefer_encode_prime' in {name for _, name in prime_symbols}, 'helper symbol')
    setcontrol_lo, setcontrol_hi = symbol_range(prime_symbols, '_proc_setcontrol')
    helper_lo, helper_hi = symbol_range(prime_symbols, '_elish_prefer_encode_prime')
    helper_calls = call_addresses(assembly, '_elish_prefer_encode_prime')
    require(len(helper_calls) == 1 and setcontrol_lo <= helper_calls[0] < setcontrol_hi,
            ('helper call site', helper_calls))
    threadname_calls = [address for address in call_addresses(assembly, '_bsd_setthreadname')
                        if setcontrol_lo <= address < helper_calls[0]]
    require(threadname_calls, 'threadname call order')
    bind_calls = call_addresses(assembly, '_thread_bind_cluster_id')
    require(len(bind_calls) == 1 and helper_lo <= bind_calls[0] < helper_hi,
            ('bind call site', bind_calls))
    lines = assembly.decode().splitlines()
    bind_line = next(index for index, line in enumerate(lines)
                     if re.search(r'\bbl\s+_thread_bind_cluster_id\s*$', line))
    window = '\n'.join(lines[max(0, bind_line - 4):bind_line])
    require(re.search(r'mov\s+w1,\s+#0x2\b', window) and re.search(r'mov\s+w2,\s+#0x6\b', window),
            'bind arguments')
    print('callsite', hex(helper_calls[0]), 'setcontrol', hex(setcontrol_lo), hex(setcontrol_hi),
          'thread_bind', hex(bind_calls[0]), 'helper', hex(helper_lo), hex(helper_hi))
    print('imports', sorted(added), 'patch', sha(PATCH), 'source', sha(candidate))
    checked()


if __name__ == '__main__':
    require(ROOT == Path.cwd() and ROOT.is_relative_to('/mnt/c') and Path(os.environ['TMPDIR']) == WORK
            and WORK.resolve() == WORK, 'workspace')
    with Path('/mnt/d/workspace/git_repo/UniXNU-elish/scripts/elish_disk.py').open('rb') as source, (ROOT / 'scripts/elish_disk.py').open('rb') as local:
        for guard in source, local:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        peak = reserve['disk'].GIB
        before, used = reserve['measure'](peak)
        subprocess.run([sys.executable, '-B', 'scripts/elish_disk.py', '--wsl-check', BUILD], check=True)
        stage = Path(tempfile.mkdtemp(prefix='prime-', dir=WORK))
        print(stage, flush=True)
        os.environ.update(TMPDIR=str(stage), TMP=str(stage), TEMP=str(stage), XDG_CACHE_HOME=str(stage))
        try:
            replay(stage)
        finally:
            after, current = reserve['measure'](0)
            require(current == used and after <= before + peak, 'volume delta')

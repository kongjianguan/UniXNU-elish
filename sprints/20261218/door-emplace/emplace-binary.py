import argparse
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess

TOOLS = runpy.run_path(str(Path(__file__).resolve().parent.parent / 'door-pass/pass-binary.py'))
PAIR = TOOLS['PAIR']
check = PAIR['check']
MEMORY = re.compile(r'(ldr|ldur|ldp|str|stur|stp) ([xq]\d+)(?:, ([xq]\d+))?, \[(x\d+|sp)(?:, #(0x[\da-f]+))?\]')
ADD = re.compile(r'add (x\d+), (x\d+|sp), #(0x[\da-f]+)')


def transfers(instructions, pointers):
    pointers = pointers.copy()
    registers = {}
    written = {}
    for instruction in instructions:
        add = ADD.fullmatch(instruction)
        if add:
            base, offset = pointers[add[2]]
            pointers[add[1]] = base, offset + int(add[3], 16)
            registers.pop(add[1], None)
            continue
        match = MEMORY.fullmatch(instruction)
        check(match is not None, '未知快照指令 ' + instruction)
        operation, first, second, pointer, displacement = match.groups()
        base, offset = pointers[pointer]
        offset += int(displacement or '0', 16)
        for register in (first, second) if second else (first,):
            width = 16 if register.startswith('q') else 8
            if operation.startswith('ld'):
                check(base == 'pass', '非描述符读取')
                registers[register] = range(offset, offset + width)
                pointers.pop(register, None)
            else:
                check(base == 'slot', '非队列写入')
                for target, source in zip(range(offset, offset + width), registers[register], strict=True):
                    check(target not in written, '重复写入快照')
                    written[target] = source
            offset += width
    return written


def verify_snapshot(instructions):
    written = transfers(instructions, {'x8': ('pass', 0), 'x22': ('slot', 0)})
    expected = [*range(240), *range(960, 1272)]
    check(written == dict(enumerate(expected, 16)), '描述符来源或快照范围不符')
    return len(written)


def consumer(label, mode, report):
    _, data, ends, stubs, _ = TOOLS['component'](label, mode)
    binary = PAIR['WORK'] / label / 'NativeAdrenoMetal.bundle/NativeAdrenoMetal'
    symbols = subprocess.check_output(['llvm-nm-20', binary], text=True)
    create, = [int(line.split()[0], 16) for line in symbols.splitlines() if line.endswith(' T _nmb_render_encoder_new')]
    advance = int(report['slot_608'][-1], 16)
    callbacks = []
    for site in range(advance, advance + 40, 4):
        word, = struct.unpack_from('<I', data, site)
        if word & 0x9f000000 == 0x10000000:
            delta = ((word >> 5 & 0x7ffff) << 2) | (word >> 29 & 3)
            target = site + (delta ^ 0x100000) - 0x100000
            if target in ends:
                callbacks.append(target)
    callback, = callbacks
    start = callback
    if mode == 'passpack':
        start, = [dest for dest in TOOLS['calls'](data, callback, ends[callback]).values() if dest in ends]
    calls = TOOLS['calls'](data, start, ends[start])
    new, = [site for site, dest in calls.items() if dest == create]
    check(stubs['_memcpy'] not in calls.values() and new - start == 174 * 4, '工作线程还原路径变化')
    report.update(callback=hex(callback), restore=hex(start), create=hex(new))
    return data[start:new]


def inspect(label):
    record, data, ends, stubs, groups = TOOLS['component'](label, 'emplace')
    entries, = [group for group in groups if TOOLS['FACTORY'] in group and TOOLS['RENDER'] in group]
    start = entries[TOOLS['RENDER']]
    render = TOOLS['calls'](data, start, ends[start])
    fallback, = [site for site, target in render.items() if target == stubs['_memcpy']]
    check(struct.unpack_from('<I', data, fallback - 4)[0] == 0x52809f02, '回退复制长度变化')
    candidates = {}
    for target in set(render.values()).intersection(ends):
        slots = [site for site in range(target, ends[target], 4)
                 if struct.unpack_from('<I', data, site)[0] & 0xfffffc00 == 0x91000000 | (608 << 10)]
        if len(slots) == 2:
            candidates[target] = slots
    (helper, slots), = candidates.items()
    calls = TOOLS['calls'](data, helper, ends[helper])
    check(not {stubs['_memcpy'], stubs['_objc_retainBlock']}.intersection(calls.values()), '入队仍有外部复制')
    retains = [site for site, target in calls.items() if target == stubs['_objc_retain'] and site > slots[-1]]
    check(len(retains) == 2, '强引用捕获变化')
    binary = PAIR['WORK'] / label / 'NativeAdrenoMetal.bundle/NativeAdrenoMetal'
    output = subprocess.check_output(['llvm-objdump-20', '-d', '--no-show-raw-insn',
                                      f'--start-address={slots[-1]}', f'--stop-address={ends[helper]}', binary], text=True)
    code = [' '.join(line.split(':', 1)[1].split()) for line in output.splitlines() if re.match(r'^\s*[\da-f]+:', line)]
    begin = code.index('ldr x8, [x20]') + 1
    end = code.index('ldr x8, [x20, #0x8]', begin)
    check('cmp x8, #0x40' in code[end:], '批次上限变化')
    size = verify_snapshot(code[begin:end])
    return record, dict(render=hex(start), copy_1272=hex(fallback), enqueue=hex(helper),
                        slot_608=list(map(hex, slots)), retain=list(map(hex, retains)),
                        direct_bytes=size, snapshot_instructions=end - begin)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control')
    parser.add_argument('experiment')
    args = parser.parse_args()
    control, first = TOOLS['inspect'](args.control, 'passpack')
    experiment, second = inspect(args.experiment)
    patch = PAIR['EXPERIMENTS']['emplace']
    PAIR['compare'](control, experiment, patch)
    for name in (PAIR['EXPERIMENTS']['passpack'], patch):
        check(experiment['patches'][name] == PAIR['digest'](PAIR['ROOT'] / name), '补丁版本变化')
    before = consumer(args.control, 'passpack', first)
    check(before == consumer(args.experiment, 'emplace', second), '工作线程还原指令变化')
    print(json.dumps(dict(passpack=first, emplace=second, identical_restore_insns=len(before) // 4), indent=2))

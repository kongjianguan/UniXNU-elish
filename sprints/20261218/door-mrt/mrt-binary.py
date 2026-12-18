import argparse
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess

DIRECT = runpy.run_path(str(Path(__file__).resolve().parent.parent / 'door-emplace/emplace-binary.py'))
TOOLS = DIRECT['TOOLS']
PAIR = TOOLS['PAIR']
check = PAIR['check']


def disassemble(binary, start, stop):
    output = subprocess.check_output(['llvm-objdump-20', '-d', '--no-show-raw-insn',
                                      f'--start-address={start}', f'--stop-address={stop}', binary], text=True)
    lines = [' '.join(line.split(':', 1)[1].split(';')[0].split('<')[0].split())
             for line in output.splitlines() if re.match(r'^\s*[\da-f]+:', line)]
    check(len(lines) * 4 == stop - start, '反汇编范围不连续')
    return lines


def producer(code, wide, memcpy):
    pointers = {'x27': ('slot', 0), 'x26': ('pass', 960), 'x25': ('pass', 1080), 'sp': ('pass', -0x638)}
    tail = 'x9' if wide else 'x8'
    split = code.index(f'ldr {tail}, [sp, #0x70]')
    if wide:
        check(code[split-4:split] == ['add x0, x27, #0x10', 'add x1, sp, #0x638', 'mov w2, #0x1e0',
                                      f'bl {memcpy:#x}'], '颜色前缀复制来源或长度变化')
        depth = DIRECT['transfers'](code[:split-4], pointers)
        check(depth == dict(enumerate(range(960, 1200), 496)), '深度或模板写入异常')
        colors = 480
    else:
        prefix = DIRECT['transfers'](code[:split], pointers)
        colors = 240
        check(prefix == dict(enumerate([*range(colors), *range(960, 1200)], 16)), '单色前缀异常')
    suffix = DIRECT['transfers'](code[split+1:], {'x27': ('slot', 0), tail: ('pass', 1200)})
    check(suffix == dict(enumerate(range(1200, 1272), 16 + colors + 240)), '快照尾部不符')
    return colors + 312


def restore(code, memcpy):
    start = code.index(f'bl {memcpy:#x}')
    check(code[start-4:start] == ['add x20, sp, #0x30', 'add x0, sp, #0x30', 'mov x1, x19', 'mov w2, #0x168']
          and 'mov x19, x0' in code[:start], '还原前三个颜色槽异常')
    stop = code.index('ldr x8, [sp, #0x500]', start)
    written = DIRECT['transfers'](code[start+1:stop], {'sp': ('slot', -48), 'x20': ('slot', 0), 'x19': ('pass', 0)})
    expected = list(range(360, 480)) * 5 + list(range(480, 792))
    check(written == dict(enumerate(expected, 360)), '还原空槽、深度、模板或尾部异常')
    check('ldarb w8, [x8]' in code[stop:] and 'str xzr, [sp, #0x500]' in code[stop:]
          and code[-1] == 'add x1, sp, #0x30', '可见性或描述符参数变化')
    return 360 + len(written)


def inspect(label, before=None, *, cached=False):
    record, data, ends, stubs, groups = TOOLS['component'](label, 'blankcache' if cached else 'mrt')
    binary = PAIR['WORK'] / label / 'NativeAdrenoMetal.bundle/NativeAdrenoMetal'
    symbols = subprocess.check_output(['llvm-nm-20', binary], text=True)
    create, = [int(line.split()[0], 16) for line in symbols.splitlines() if line.endswith(' T _nmb_render_encoder_new')]
    entries, = [group for group in groups if TOOLS['FACTORY'] in group and TOOLS['RENDER'] in group]
    start = entries[TOOLS['RENDER']]
    render = disassemble(binary, start, ends[start])
    copies = [site for site, dest in TOOLS['calls'](data, start, ends[start]).items() if dest == stubs['_memcpy']]
    fallback, prefix = copies
    check(render[(fallback-start)//4-2:(fallback-start)//4] == ['add x1, sp, #0x638', 'mov w2, #0x4f8'],
          '完整回退复制异常')
    for sequence in (['add x8, sp, #0x638', 'add x26, x8, #0x3c0'],
                     ['add x8, sp, #0x638', 'add x25, x8, #0x438'],
                     ['add x8, sp, #0x638', 'add x8, x8, #0x4b0', 'str x8, [sp, #0x70]']):
        check(any(render[index:index+len(sequence)] == sequence for index in range(len(render))), '描述符基址变化')
    report = dict(render=hex(start), fallback_1272=hex(fallback), prefix_480=hex(prefix))
    for name, stride in [('single', 608), ('multi', 848)]:
        wide = name == 'multi'
        guard = render.index(f'add x12, x12, #{stride:#x}')
        advance = render.index(f'add x9, x10, #{stride:#x}', guard)
        stop = render.index('cmp x8, #0x40', advance)
        block = render[advance:stop]
        header = block.index('str d0, [x27, #0x8]')
        page = int(block[header-2].removeprefix('adrp x8, '), 16)
        offset = int(block[header-1].removeprefix('ldr d0, [x8, #').removesuffix(']'), 16)
        check(struct.unpack_from('<II', data, page + offset) == (stride, 1), '槽长度或 Make 分类不符')
        callback, = [int(line.split()[-1], 16) for line in block[:header] if line.startswith('adr ')]
        branches = TOOLS['calls'](data, start + advance*4, start + stop*4)
        expected = ([stubs['_memcpy']] if wide else []) + [stubs['_objc_retain']] * 2
        check(list(branches.values()) == expected, '入槽调用或强引用计数变化')
        size = producer(block[header+1:block.index('mov x0, x22', header)], wide, stubs['_memcpy'])
        calls = TOOLS['calls'](data, callback, ends[callback])
        new, = [site for site, dest in calls.items() if dest == create]
        earlier = {site: dest for site, dest in calls.items() if site < new}
        expected_calls = [stubs['_memcmp']] if cached else ([stubs['_memcpy']] if wide else [])
        check(list(earlier.values()) == expected_calls, '还原时出现意外调用')
        result = dict(slots=[hex(start + index*4) for index in (guard, advance)], snapshot=size,
                      calls=list(map(hex, branches)), callback=hex(callback), create=hex(new))
        if cached:
            result['compare'] = hex(next(iter(earlier)))
        elif wide:
            result['copy_360'] = hex(next(iter(earlier)))
            result['restore_bytes'] = restore(disassemble(binary, callback, new), stubs['_memcpy'])
        elif before is not None:
            after = data[callback:new]
            check(len(before) == len(after) == 696, '单色还原长度异常')
            differences = [index for index in range(0, len(before), 4) if before[index:index+4] != after[index:index+4]]
            check(differences == [159*4, 167*4], '单色还原变化不止计数器偏移')
            for index in differences:
                old, = struct.unpack_from('<I', before, index)
                updated, = struct.unpack_from('<I', after, index)
                check(old & 0xffc003ff == 0x91000108 and updated == old + (16 << 10), '非计数器偏移变化')
            result['same_insns'] = len(before)//4 - len(differences)
        report[name] = result
    return record, report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control')
    parser.add_argument('experiment')
    args = parser.parse_args()
    control, first = DIRECT['inspect'](args.control)
    experiment, second = inspect(args.experiment, DIRECT['consumer'](args.control, 'emplace', first))
    PAIR['compare'](control, experiment, PAIR['EXPERIMENTS']['mrt'])
    for name in ('passpack', 'emplace', 'mrt'):
        patch = PAIR['EXPERIMENTS'][name]
        check(experiment['patches'][patch] == PAIR['digest'](PAIR['ROOT'] / patch), '补丁版本变化')
    print(json.dumps(dict(emplace=first, mrt=second), indent=2))

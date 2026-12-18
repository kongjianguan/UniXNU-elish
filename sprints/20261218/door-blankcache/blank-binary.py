import argparse
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess

MRT = runpy.run_path(str(Path(__file__).resolve().parent.parent / 'door-mrt/mrt-binary.py'))
PAIR = MRT['PAIR']
check = PAIR['check']
transfers = MRT['DIRECT']['transfers']


def verify_segments(count, active, blank, suffix):
    limit = count * 120
    origin = {'x19': ('pass', 0), 'x8': ('slot', 0)}
    head = transfers(active, {'x19': ('pass', 0), 'x1': ('slot', 0)})
    check(head == dict(enumerate(range(limit))), '活动颜色槽变化')
    expected = list(range(limit, limit + 120)) * (8 - count)
    check(transfers(blank, origin) == dict(enumerate(expected, limit)), '空槽模板或覆盖范围变化')
    check(transfers(suffix, origin) == dict(enumerate(range(limit + 120, limit + 432), 960)), '深度、模板或尾部变化')
    return dict(hit_bytes=limit + 312, bypassed_bytes=len(expected), bypassed_insns=len(blank))


def verify_branch(code, base, compare, count):
    offset = count * 120
    fill = compare + 4
    target = base + 4 * fill
    check(code[compare-9:compare] == [f'tbnz w22, #0x0, {target:#x}', 'ldrb w9, [x20, #0x4f8]',
                                     'mov x8, x20', 'cmp w9, #0x1',
                                     f'b.ne {target:#x}', f'add x0, x20, #{offset:#x}', 'mov x21, x1',
                                     f'add x1, x19, #{offset:#x}', 'mov w2, #0x78'],
          '空槽比较参数或首用分支变化')
    check(code[compare+1:compare+3] == ['mov x1, x21', 'mov x8, x20'], '描述符地址变化')
    match = re.fullmatch(r'cbz w0, (0x[\da-f]+)', code[compare+3])
    check(match, '命中跳转变化')
    hit = (int(match[1], 16) - base) // 4
    primed = code.index('strb w8, [x20, #0x4f8]', fill)
    merge = primed + 3
    check(merge < hit < len(code)-2 and code[hit+2] == f'b {base + merge*4:#x}', '命中没有绕过填充')
    check(code[hit] == code[primed+1] and code[hit+1] != code[primed+2] and
          all(re.fullmatch(r'add x8, x8, #0x[\da-f]+', code[index]) for index in (hit+1, primed+2)),
          '命中和填充未分开统计')
    check(code[primed-2:primed] == [f'tbnz w22, #0x0, {base + (primed+1)*4:#x}', 'mov w8, #0x1'],
          '重入错误修改缓存')
    check(code[merge:merge+7] == ['ldxr x9, [x8]', f'add x9, x9, #{8-count:#x}', 'stxr w10, x9, [x8]',
                                  f'cbnz w10, {base + merge*4:#x}', 'cmp w22, #0x0', 'add x8, sp, #0x30',
                                  'csel x8, x8, x20, ne'], '槽计数或栈副本变化')
    return fill, primed - 2, merge + 7, hit


def worker(binary, data, ends, row, count):
    base = int(row['callback'], 16)
    code = MRT['disassemble'](binary, base, ends[base])
    compare = (int(row['compare'], 16) - base) // 4
    create = (int(row['create'], 16) - base) // 4
    tls = code.index('blr x8')
    address = int(code[tls-3].removeprefix('adrp x0, '), 16) + int(code[tls-2].removeprefix('add x0, x0, #'), 16)
    check(code[tls-1:tls+4] == ['ldr x8, [x0]', 'blr x8', 'mov x20, x0', 'ldrb w22, [x0, #0x4f9]', 'cmp w22, #0x0'],
          '线程存储加载或重入检查变化')
    start = code.index('ldp q0, q1, [x19]', tls)
    check('csel x1, x8, x0, ne' in code[tls:start] and 'add x8, sp, #0x30' in code[tls:start] and
          any(line.startswith('strb ') and line.endswith('[x0, #0x4f9]') for line in code[tls:start]), '重入栈选择变化')
    fill, stop, suffix, hit = verify_branch(code, base, compare, count)
    query = code.index('ldr x9, [x8, #0x4d0]', suffix)
    result = verify_segments(count, code[start:compare-9], code[fill:stop], code[suffix:query])
    check('ldarb w9, [x9]' in code[query:create] and 'str xzr, [x8, #0x4d0]' in code[query:create] and
          code[create+2] == 'strb w22, [x20, #0x4f9]' and code.count('strb w22, [x20, #0x4f9]') == 2,
          '查询或工作区释放变化')
    result.update(hit=hex(base+hit*4), fill=hex(base+fill*4), tls=hex(address),
                  tls_offset=struct.unpack_from('<Q', data, address+16)[0])
    return result


def inspect(label, cached):
    record, report = MRT['inspect'](label, cached=cached)
    binary = PAIR['WORK'] / label / 'NativeAdrenoMetal.bundle/NativeAdrenoMetal'
    data = binary.read_bytes()
    sections = subprocess.check_output(['llvm-objdump-20', '--macho', '--section-headers', binary], text=True)
    report['tls_bss'] = int(re.search(r'__thread_bss\s+([\da-f]+)', sections)[1], 16)
    if not cached:
        start, stop = [int(report['single'][key], 16) for key in ('callback', 'create')]
        code = MRT['disassemble'](binary, start, stop)
        written = transfers(code[code.index('add x8, sp, #0x30'):code.index('ldr x8, [sp, #0x500]')],
                            {'x0': ('pass', 0), 'sp': ('slot', -48)})
        expected = list(range(120)) + list(range(120, 240))*7 + list(range(240, 552))
        check(written == dict(enumerate(expected)), '控制单色描述符变化')
        report['single']['restore_bytes'] = len(written)
        return record, report
    exports = subprocess.check_output(['llvm-objdump-20', '--macho', '--exports-trie', binary])
    check(b'NBPassPrefix' not in exports, '工作区不可导出')
    starts = subprocess.check_output(['llvm-objdump-20', '--macho', '--function-starts', binary], text=True)
    addresses = [int(line, 16) for line in starts.splitlines()[1:]]
    ends = dict(zip(addresses, addresses[1:]))
    for name, count in [('single', 1), ('multi', 3)]:
        report[name].update(worker(binary, data, ends, report[name], count))
    check(abs(report['single']['tls_offset'] - report['multi']['tls_offset']) >= 1280, '线程工作区重叠')
    return record, report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control')
    parser.add_argument('experiment')
    args = parser.parse_args()
    control, first = inspect(args.control, False)
    experiment, second = inspect(args.experiment, True)
    PAIR['compare'](control, experiment, PAIR['EXPERIMENTS']['blankcache'])
    for name in ('passpack', 'emplace', 'mrt', 'blankcache'):
        patch = PAIR['EXPERIMENTS'][name]
        check(experiment['patches'][patch] == PAIR['digest'](PAIR['ROOT'] / patch), '补丁绑定变化')
    check(second['tls_bss'] - first['tls_bss'] == 2560, 'TLS 增量变化')
    print(json.dumps(dict(mrt=first, blankcache=second), indent=2))

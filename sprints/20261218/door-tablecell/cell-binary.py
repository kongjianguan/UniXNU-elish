import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
SPARSE = runpy.run_path(str(HERE.parent / 'door-sparse/sparse-binary.py'))
TOOLS = SPARSE['TOOLS']
PAIR = TOOLS['PAIR']
check = PAIR['check']
disassemble = runpy.run_path(str(HERE.parent / 'door-mrt/mrt-binary.py'))['disassemble']


def pointer(code, index, register):
    page = re.fullmatch(fr'adrp {register}, (0x[\da-f]+)', code[index])
    add = re.fullmatch(fr'add {register}, {register}, #(0x[\da-f]+)', code[index+1])
    check(page and add, '静态存储地址计算变化')
    return int(page[1], 16) + int(add[1], 16)


def allocation(code, start, heap, masks):
    acquire = code.index('ldaxrb w9, [x20]')
    address = start + acquire*4
    flag = pointer(code, acquire-3, 'x20')
    cell = pointer(code, acquire+3, 'x21')
    check(cell % 8 == 0 and not cell <= flag < cell+3264, '存储对齐或独占标志重叠')
    check(code[acquire-1:acquire+3] == ['mov w8, #0x1', 'ldaxrb w9, [x20]', 'stxrb w10, w8, [x20]',
                                       f'cbnz w10, {address:#x}'], '原子获取或重试变化')
    check(code[acquire+5:acquire+13] == ['mov x8, x21', f'tbz w9, #0x0, {address+52:#x}', 'mov x19, x0',
                                        'mov x22, x0', 'mov w0, #0xcc0', f'bl {heap:#x}', 'mov x8, x0',
                                        'mov x0, x22'], '占用时未按原大小回退或空闲仍分配')
    check(code[acquire+13:acquire+19] == [f'str wzr, [x8, #{offset:#x}]' for offset in reversed(masks)],
          '两条路径未共同清空六个槽掩码')
    check(code[acquire+19:acquire+27] == ['str xzr, [x8, #0xc00]', 'strb wzr, [x8, #0xc08]',
                                         'str xzr, [x8, #0xc10]', 'strb wzr, [x8, #0xc18]',
                                         'add x9, x8, #0xc98', 'str wzr, [x8, #0xcb8]',
                                         'movi.16b v0, #0x0', 'stp q0, q0, [x9]'], '状态或计数初始化变化')
    return address, cell, flag


def disposal(code, start, destructor, free, cell, flag):
    index = code.index(f'bl {destructor:#x}')
    address = start + index*4
    check(pointer(code, index+1, 'x8') == cell and pointer(code, index+7, 'x8') == flag, '释放与申请地址不符')
    check(code[index+3:index+7] == ['cmp x0, x8', f'b.eq {address+28:#x}', f'bl {free:#x}',
                                    f'b {address+40:#x}'] and code[index+9] == 'stlrb wzr, [x8]',
          '析构后未按指针选择堆释放或独占归还')
    return dict(destroy=hex(address), heap_free=hex(address+20), release=hex(address+36))


def arc_sequence(data, ends, stubs, start):
    calls = TOOLS['calls'](data, start, ends[start])
    check(len(calls) == 8 and set(calls.values()) == {stubs['_objc_release']}, '析构 ARC 调用变化')
    return [b'ARC' if site in calls else data[site:site+4] for site in range(start, ends[start], 4)]


def inspect(control_label, experiment_label):
    control, baseline = SPARSE['inspect'](control_label, 'sparse')
    _, original, limits, imports, _ = TOOLS['component'](control_label, 'sparse')
    record, data, ends, stubs, groups = TOOLS['component'](experiment_label, 'tablecell')
    PAIR['compare'](control, record, PAIR['EXPERIMENTS']['tablecell'])
    for name in ('sparse', 'tablecell'):
        patch = PAIR['EXPERIMENTS'][name]
        check(record['patches'][patch] == PAIR['digest'](PAIR['ROOT'] / patch), '绑定表补丁变化')
    binary = PAIR['WORK'] / experiment_label / 'NativeAdrenoMetal.bundle/NativeAdrenoMetal'
    exports = subprocess.check_output(['llvm-objdump-20', '--macho', '--exports-trie', binary])
    check(b'NBRenderBindings' not in exports, '表分配器不可导出')
    render, = [group for group in groups if 'setRenderPipelineState:' in group]
    parent, = [group for group in groups if 'buffer:offset:index:stage:' in group]
    init, end, cleanup = render['init'], render['endEncoding'], parent['.cxx_destruct']
    code = disassemble(binary, init, ends[init])
    acquire, cell, flag = allocation(code, init, stubs['__Znwm'], baseline['masks'])
    calls = TOOLS['calls'](data, end, ends[end])
    report, destructor = list(calls.values())[:2]
    before = arc_sequence(original, limits, imports, int(baseline['destructor'], 16))
    check(before == arc_sequence(data, ends, stubs, destructor), '除 ARC 调用重定位外析构序列变化')
    free = stubs['__ZdlPv']
    replace = code.index(f'bl {destructor:#x}')
    site = init + replace*4
    check(code[replace+1:replace+7] == ['cmp x19, x21', f'b.eq {site+24:#x}', 'mov x0, x19',
                                      f'bl {free:#x}', f'b {site+28:#x}', 'stlrb wzr, [x20]'], '初始化替换释放变化')
    exits = {name: disposal(disassemble(binary, start, ends[start]), start, destructor, free, cell, flag)
             for name, start in [('end', end), ('cleanup', cleanup)]}
    stats = disassemble(binary, report, ends[report])
    match = stats.index('cmp x0, x10')
    count = report + match*4
    check(pointer(stats, match-2, 'x10') == cell and stats[match+1] == f'b.ne {count+32:#x}' and
          stats[match+4:match+8] == ['ldxr x11, [x10]', 'add x11, x11, #0x1', 'stxr w12, x11, [x10]',
                                     f'cbnz w12, {count+16:#x}'], '非独占表也计入命中')
    return dict(sparse=baseline, tablecell=dict(init=hex(init), acquire=hex(acquire), heap_new=hex(acquire+40),
                cell=hex(cell), flag=hex(flag), replacement_release=hex(site+24), counter_test=hex(count),
                destructor=hex(destructor), normalized_insns=len(before), **exits))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control')
    parser.add_argument('experiment')
    args = parser.parse_args()
    print(json.dumps(inspect(args.control, args.experiment), indent=2))

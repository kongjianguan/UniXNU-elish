import argparse
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess

PAIR = runpy.run_path(str(Path(__file__).resolve().parent.parent / 'door-draw/local-pair.py'))
check = PAIR['check']
RENDER = 'renderCommandEncoderWithDescriptor:'
FACTORY = 'encoder:make:what:format:'


def method_lists(data, sections):
    position, end = sections['__objc_methlist']
    refs, refs_end = sections['__objc_selrefs']
    names, names_end = sections['__objc_methname']
    while position < end:
        result = {}
        header, count = struct.unpack_from('<II', data, position)
        position += 8
        check(header == 0x8000000c and position + 12 * count <= end, '非相对方法表')
        for _ in range(count):
            relative, _, implementation = struct.unpack_from('<iii', data, position)
            slot = position + relative
            check(refs <= slot <= refs_end - 8 and slot % 8 == 0, '选择器越界')
            name = struct.unpack_from('<Q', data, slot)[0] & ((1 << 36) - 1)
            check(names <= name < names_end, '方法名越界')
            selector = data[name:data.index(b'\0', name, names_end)].decode()
            check(selector not in result, '方法不唯一')
            result[selector] = position + 8 + implementation
            position += 12
        yield result


def calls(data, start, stop):
    result = {}
    for address in range(start, stop, 4):
        word, = struct.unpack_from('<I', data, address)
        if word >> 26 == 0b100101:
            result[address] = address + 4 * ((word & 0x1ffffff) - (word & 0x2000000))
    return result


def component(label, mode):
    folder = PAIR['WORK'] / label
    check(folder.parent == PAIR['WORK'] and folder.resolve(strict=True) == folder, '场次目录变化')
    record = json.loads((folder / 'build.json').read_bytes())
    bundle = folder / 'NativeAdrenoMetal.bundle'
    binary = bundle / 'NativeAdrenoMetal'
    check(record['mode'] == mode and PAIR['verify_metal'](bundle) == (record['main'], record['driver']), '签名不符')
    check(PAIR['digest'](binary) == record['files'][binary.name], '组件摘要不符')
    data = binary.read_bytes()

    def dump(option):
        return subprocess.check_output(['llvm-objdump-20', '--macho', option, binary], text=True)

    sections = {name: (int(address, 16), int(address, 16) + int(size, 16)) for name, size, address in
                re.findall(r'\d+ +(__\w+) +([\da-f]+) +([\da-f]+) ', dump('--section-headers'))}
    starts = [int(line, 16) for line in dump('--function-starts').splitlines()[1:]]
    ends = dict(zip(starts, starts[1:]))
    lower, upper = sections['__stubs']
    stubs = {name: int(address, 16) for address, name in
             re.findall(r'^(0x[\da-f]+) +\d+ +(_\w+)$', dump('--indirect-symbols'), re.M)
             if lower <= int(address, 16) < upper}
    return record, data, ends, stubs, list(method_lists(data, sections))


def inspect(label, mode):
    record, data, ends, stubs, groups = component(label, mode)
    entries, = [group for group in groups if FACTORY in group and RENDER in group]
    factory = calls(data, entries[FACTORY], ends[entries[FACTORY]])
    retain, = [site for site, dest in factory.items() if dest == stubs['_objc_retainBlock']]
    render = calls(data, entries[RENDER], ends[entries[RENDER]])

    def copies(branches, size):
        return [site for site, dest in branches.items() if dest == stubs['_memcpy'] and
                struct.unpack_from('<I', data, site - 4)[0] == 0x52800002 | (size << 5)]

    fallback, = copies(render, 1272)
    report = dict(render=hex(entries[RENDER]), factory=hex(entries[FACTORY]),
                  retain_block=hex(retain), copy_1272=hex(fallback))
    if mode == 'offset':
        check(not copies(render, 552), '控制组含快照复制')
    else:
        snapshot, = copies(render, 552)
        enqueue, = [dest for site, dest in render.items() if snapshot < site < snapshot + 96 and dest in ends]
        helper = calls(data, enqueue, ends[enqueue])
        slots = [address for address in range(enqueue, ends[enqueue], 4)
                 if struct.unpack_from('<I', data, address)[0] & 0xfffffc00 == 0x91000000 | (608 << 10)]
        check(len(slots) >= 2 and copies(helper, 552) and stubs['_objc_retainBlock'] not in helper.values(),
              '快照入队指令不符')
        report.update(copy_552=hex(snapshot), enqueue=hex(enqueue), slot_608=list(map(hex, slots)),
                      helper_copy_552=list(map(hex, copies(helper, 552))))
    return record, report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control')
    parser.add_argument('experiment')
    args = parser.parse_args()
    control, first = inspect(args.control, 'offset')
    experiment, second = inspect(args.experiment, 'passpack')
    patch = PAIR['EXPERIMENTS']['passpack']
    PAIR['compare'](control, experiment, patch)
    check(experiment['inputs'][patch] == PAIR['digest'](PAIR['ROOT'] / patch), '快照补丁变化')
    print(json.dumps(dict(offset=first, passpack=second), indent=2))

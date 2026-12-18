import argparse
import json
from pathlib import Path
import runpy
import struct

TOOLS = runpy.run_path(str(Path(__file__).resolve().parent.parent / 'door-pass/pass-binary.py'))
PAIR = TOOLS['PAIR']
check = PAIR['check']


def inspect(label, mode):
    record, data, ends, stubs, groups = TOOLS['component'](label, mode)
    render, = [group for group in groups if 'setRenderPipelineState:' in group]
    start, finish = render['init'], render['endEncoding']

    def word(address):
        return struct.unpack_from('<I', data, address)[0]

    def calls(address):
        return TOOLS['calls'](data, address, ends[address])

    size = 3208 if mode == 'offset' else 3264
    allocate, = [site for site, dest in calls(start).items() if dest == stubs['__Znwm'] and
                 word(site - 4) == 0x52800000 | (size << 5)]
    free, = [site for site, dest in calls(finish).items() if dest == stubs['__ZdlPvm'] and
             word(site - 4) == 0x52800001 | (size << 5)]
    release = stubs['_objc_release']
    teardown = [dest for site, dest in calls(finish).items() if free - 40 <= site < free]
    report = dict(init=hex(start), end=hex(finish), bytes=size, allocation=hex(allocate), deletion=hex(free))
    if mode == 'offset':
        check(len(teardown) == 4 and teardown[:2] == [release, release] and
              teardown[2] == teardown[3], '基线阶段析构变化')
        stage = teardown[2]
        sites = [site for site, dest in calls(stage).items() if dest == release]
        check(len(sites) == 79 and all(word(site - 4) & 0xffc0001f == 0xf9400000 for site in sites),
              '基线 ARC 释放调用变化')
        check([((word(site - 4) >> 10) & 4095) * 8 for site in sites] == list(range(78 * 16, -1, -16)),
              '基线槽位顺序变化')
        report.update(stage=hex(stage), releases_per_stage=len(sites))
    else:
        destructor, = teardown
        sites = [site for site, dest in calls(destructor).items() if dest == release]
        check(len(sites) == 8, '稀疏析构调用变化')
        masks = []
        for site in sites[2:]:
            check(word(site - 28) & 0xfffffc00 == 0x5ac01000 and word(site + 8) & 0xffffffe0 == 0x35fffee0,
                  '缺少最高位索引或循环回跳')
            load, store = word(site + 4), word(site - 12)
            check(load & 0xffc00000 == 0xb9400000 and store == load ^ 0x400000, '掩码未原位更新')
            masks.append(((load >> 10) & 4095) * 4)
        cleared = [((word(site) >> 10) & 4095) * 4 for site in range(allocate, allocate + 40, 4)
                   if word(site) & 0xffc0001f == 0xb900001f]
        check(len(set(cleared)) == 6 and cleared[::-1] == masks, '掩码初始化和析构不对应')
        report.update(destructor=hex(destructor), masks=masks, conditional_loops=len(masks))
    return record, report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control')
    parser.add_argument('experiment')
    args = parser.parse_args()
    control, first = inspect(args.control, 'offset')
    experiment, second = inspect(args.experiment, 'sparse')
    patch = PAIR['EXPERIMENTS']['sparse']
    PAIR['compare'](control, experiment, patch)
    check(experiment['inputs'][patch] == PAIR['digest'](PAIR['ROOT'] / patch), '稀疏补丁变化')
    print(json.dumps(dict(offset=first, sparse=second), indent=2))

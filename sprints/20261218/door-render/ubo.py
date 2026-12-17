import argparse
import json
from pathlib import Path
import runpy
import struct
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'door-draw'))
import hotspots
from hotspots import measure
from measure import require

PAIR = runpy.run_path(str(HERE.parent / 'door-draw/local-pair.py'))
MODES = {'offset': b'noearlypreamble', 'noubo': b'noearlypreamble,nouboopt'}
TARGETS = {4: ('9d6a2220', 5639), 9: ('99641ee0', 1537), 13: ('da5d17b6', 1541), 26: ('f43c5e56', 1792)}


def options(driver):
    values = {}
    for name, bit in [('nouboopt', 9), ('nopreamble', 13), ('noearlypreamble', 17)]:
        token = b'\0' + name.encode() + b'\0'
        require(driver.count(token) == 1, 'IR3 选项名缺失或不唯一')
        entry = struct.pack('<QQ', driver.index(token) + 1, 1 << bit)
        require(driver.count(entry) == 1, 'IR3 选项位与驱动不一致')
        values[name] = driver.index(entry)
    require(values['nopreamble'] - values['nouboopt'] == 4 * 24 and
            values['noearlypreamble'] - values['nopreamble'] == 3 * 24, 'IR3 选项表布局变化')
    return values


def mesa_sources(root):
    source = measure.read(ROOT / 'scripts/upstream/graphics.lock.json')['sources']['mesa']
    archive = root / source['archive']
    require(measure.digest(archive) == source['archive_sha256'], 'Mesa 归档变化')
    members = {'ir3/ir3_compiler.h', 'ir3/ir3_nir.c', 'ir3/ir3_nir_analyze_ubo_ranges.c',
               'vulkan/tu_device.cc', 'vulkan/tu_pipeline.cc'}
    files = {}
    with tarfile.open(archive, 'r|gz') as stream:
        for member in stream:
            name = member.name.partition('/src/freedreno/')[2]
            if name in members:
                require(member.isfile() and name not in files, 'Mesa 成员不唯一')
                files[name] = stream.extractfile(member).read().decode()
    require(files.keys() == members, 'Mesa 编译输入不全')
    return source, files


def mesa(root):
    source, files = mesa_sources(root)
    header = files['ir3/ir3_compiler.h']
    key = header.split('ir3_shader_debug_hash_key()', 1)[1].split('}', 1)[0]
    for flag, bit in [('NOUBOOPT', 9), ('NOEARLYPREAMBLE', 17)]:
        require(f'IR3_DBG_{flag} = BITFIELD_BIT({bit})' in header and f'IR3_DBG_{flag}' not in key,
                'IR3 编译选项或缓存键变化')
    require('ir3_shader_debug &' in key and '~(' in key and
            files['vulkan/tu_pipeline.cc'].count('ir3_shader_debug_hash_key()') >= 2, '管线缓存没有区分 IR3 位')
    ranges = files['ir3/ir3_nir_analyze_ubo_ranges.c'].split('ir3_nir_analyze_ubo_ranges(', 1)[1]
    require(ranges.index('memset(state, 0') < ranges.index('if (ir3_shader_debug & IR3_DBG_NOUBOOPT)\n      return;')
            < ranges.index('gather_ubo_ranges('), 'UBO 范围提升顺序变化')
    require('.push_ubo_with_preamble = true' in files['vulkan/tu_device.cc'] and
            'if (!so->binning_pass)\n      ir3_nir_analyze_ubo_ranges(s, so);' in files['ir3/ir3_nir.c'],
            'UBO 前导路径变化')
    return source


def check_pair(root, labels):
    source = mesa(root)
    builds = []
    for label, (mode, flags) in zip(labels, MODES.items(), strict=True):
        folder = PAIR['WORK'] / label
        require(folder.parent == PAIR['WORK'] and folder.resolve(strict=True) == folder, '非法组件目录')
        receipt = measure.read(folder / 'build.json')
        bundle = folder / 'NativeAdrenoMetal.bundle'
        require(receipt['mode'] == mode and PAIR['verify_metal'](bundle) == (receipt['main'], receipt['driver']), '签名变化')
        for name, expected in receipt['files'].items():
            require(measure.digest(bundle / name) == expected, '组件变化 ' + name)
        require(receipt['inputs'][source['archive']] == source['archive_sha256'], 'Mesa 版本不符')
        binary = (bundle / 'NativeAdrenoMetal').read_bytes()
        require(binary.count(b'noearlypreamble') == binary.count(flags + b'\0') == 1, 'IR3 配置不唯一')
        builds.append(receipt)
    PAIR['compare'](*builds, PAIR['EXPERIMENTS']['noubo'])
    require(builds[0]['layout'] == builds[1]['layout'], '混入布局实验')
    driver = (bundle / 'libvulkan_freedreno.dylib').read_bytes()
    return dict(mesa=source['commit'], table=options(driver), offset_mask=1 << 17, noubo_mask=(1 << 17) | (1 << 9))


def signature(row):
    return {key: row[key] for key in ('fs', 'regs', 'tex', 'sy', 'ss')} | {
        key: row['program'][key] for key in ('preamble', 'nops', 'cat6', 'ldp', 'stp', 'waves', 'group', 'early')}


def compare_slots(before, after):
    result = {}
    for step, target in TARGETS.items():
        matched, excluded = [], []
        for left, right in zip(before, after, strict=True):
            if hotspots.TARGETS[left['slot'] % 4][0] != step:
                continue
            require(left['slot'] == right['slot'], '探针槽位错位')
            control, = [row for row in left['shaders'] if (row['hash'], row['flags']) == target]
            candidates = [row for row in right['shaders'] if all(row[key] == control[key]
                          for key in ('flags', 'draws', 'vertices'))]
            if len(candidates) != 1 or any(left[key] != right[key] for key in ('count', 'tiles')):
                excluded.append(left['slot'])
                continue
            test, = candidates
            original, updated = signature(control), signature(test)
            require(original['early'] == updated['early'] == 0, '提前前导重新启用')
            matched.append(dict(slot=left['slot'], shader=test['hash'], us=test['us'],
                                delta_us=round(test['us'] - control['us'], 3),
                                delta={key: updated[key] - value for key, value in original.items()}))
        require(len(matched) >= 2, '可比槽不足 ' + str(step))
        stable = len({row['shader'] for row in matched}) == 1
        result[step] = dict(matched=matched, excluded=excluded,
                            changed=stable and all(row['shader'] != target[0] and any(row['delta'].values()) for row in matched),
                            median_delta_us=measure.median(row['delta_us'] for row in matched))
    return result


def samples(name, mode=None):
    data = hotspots.draw_report(name)
    require(not data['interrupted'], '观测中断')
    if mode:
        image = Path(measure.read(measure.RUNS / name / 'result.json')['image']['path'])
        inputs = measure.read(measure.root / image.with_name(image.parent.name + '.manifest.json'))['inputs']
        offset = 'drivers/AdrenoMetal/bridge/metal-render-offset.patch'
        require(inputs.get(offset) == measure.digest(ROOT / offset), '缺少同版 offset 基线')
        changes = set(inputs).intersection(PAIR['EXPERIMENTS'].values())
        expected = {PAIR['EXPERIMENTS']['noubo']} if mode == 'noubo' else set()
        require(changes == expected and all(inputs[path] == measure.digest(ROOT / path) for path in changes),
                '对照镜像配置不匹配')
    hotspots.draw_groups(data['slices'])
    return data['slices']


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--labels', nargs=2, required=True)
    parser.add_argument('--runs', nargs=2, metavar=('CONTROL', 'EXPERIMENT'))
    parser.add_argument('--require-change', action='store_true')
    args = parser.parse_args()
    measure.root = args.root.resolve(strict=True)
    measure.RUNS = measure.root / '.local/gfx-hil'
    report = check_pair(measure.root, args.labels)
    if args.runs:
        require(args.runs[0] != args.runs[1], '重复场次')
        modes = MODES if args.require_change else (None, None)
        report['slots'] = compare_slots(*(samples(name, mode) for name, mode in zip(args.runs, modes)))
    if args.require_change:
        require(args.runs and any(report['slots'][step]['changed'] for step in hotspots.HOT), '热点程序未证实变化')
    print(json.dumps(report, indent=2, allow_nan=False))

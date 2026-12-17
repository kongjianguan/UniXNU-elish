import argparse
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/wsl'))
from macho_sign import verify_metal

HERE = Path(__file__).resolve().parent
PC = runpy.run_path(str(HERE.parent / 'door-index/worker-pc.py'))
PAIR = runpy.run_path(str(HERE.parent / 'door-draw/local-pair.py'))
measure = PC['measure']
require = measure.require
PAGE = 16384


def footprint(layout, offsets):
    pages = set()
    sampled = set()
    for name, (start, size) in layout.items():
        require(size > 0 and start % 4 == size % 4 == 0, '函数布局未对齐')
        pages.update(range(start // PAGE, (start + size - 1) // PAGE + 1))
        for offset in offsets[name]:
            require(0 <= offset < size and not offset % 4, '采样超出原函数')
            sampled.add((start + offset) // PAGE)
    first = min(block[0] for block in layout.values())
    return dict(span_bytes=max(map(sum, layout.values())) - first, pages=len(pages), sampled_pages=len(sampled))


def symbols(data, demangle=False):
    options = ['--demangle'] if demangle else []
    output = subprocess.check_output(['llvm-nm-20', '-n', *options, '-'], input=data).decode()
    return {row[19:]: int(row[:16], 16) for row in output.splitlines() if row[16:19] in (' t ', ' T ')}


def direct_edges(binary, layout):
    entries = {start: name for name, (start, _) in layout.items()}
    require(len(entries) == len(layout), '函数入口重叠')
    edges = {}
    for name, (start, size) in layout.items():
        for offset in range(0, size, 4):
            word, = struct.unpack_from('<I', binary, start + offset)
            if word >> 26 not in (0b000101, 0b100101):
                continue
            distance = ((word & 0x1ffffff) - (word & 0x2000000)) * 4
            target = entries.get(start + offset + distance)
            if target and target != name:
                edges[name, offset, word >> 26] = target
    return edges


def check_layout(receipt, binary, text, relocations, positions, lengths):
    starts = subprocess.check_output(['llvm-objdump-20', '--macho', '--function-starts', '-'], input=binary)
    boundaries = [int(line, 16) for line in starts.splitlines()[1:]]
    sizes = {first: last - first for first, last in zip(boundaries, boundaries[1:])}
    counts = {}
    for name, (start, size) in receipt['layout'].items():
        require(sizes.get(start) == size == lengths[name], '链接后函数边界变化')
        checked = PC['match'](binary[start:start + size], text, positions[name], relocations)
        require(checked, '非重定位指令变化 ' + name)
        counts[name] = checked
    return counts


def replay(root, archive, labels):
    measure.root = root.resolve(strict=True)
    measure.RUNS = measure.root / '.local/gfx-hil'
    folder, _, result, session = measure.session_inputs('door73at')
    require(session['image'] == PC['IMAGE'], '历史镜像不匹配')
    formal = measure.formal(folder, 'door-samples.jsonl', False, None, None, None)
    events = measure.read(folder / 'door-state/profile.json')
    require(all(row['pid'] == formal['pid'] for row in events), '进程变化')
    _, _, addresses = PC['worker'](events, formal['start_us'], formal['end_us'])
    manifest = measure.read(measure.root / Path(result['image']['path']).with_name('door-73reuse.manifest.json'))
    historical, member = PC['binaries'](manifest, archive)
    raw = symbols(member)
    demangled = symbols(member, True)
    names = (ROOT / PAIR['ORDER']).read_text().splitlines()
    require(len(set(names)) == len(names) == 8, '热函数清单变化')
    ordered = {raw[name]: name for name in names}
    text, relocations = PC['text_section'](member)
    offsets, lengths = {}, {}
    for row in PC['resolve'](historical, member, addresses):
        name = ordered.get(demangled[row['name']])
        if not name:
            continue
        start = int(row['pc'], 16)
        lengths[name] = row['bytes']
        offsets[name] = [pc - start for pc in addresses if start <= pc < start + row['bytes']]
        require(len(offsets[name]) == row['hits'], '历史 PC 计数变化')
    require(offsets.keys() == set(names), '历史热函数不全')
    report = dict(page_bytes=PAGE, historical_hits=sum(map(len, offsets.values())), code_bytes=sum(lengths.values()))
    receipts = []
    edges = []
    for label, mode in zip(labels, ('offset', 'hotorder'), strict=True):
        folder = PAIR['WORK'] / label
        require(folder.parent == PAIR['WORK'] and folder.resolve(strict=True) == folder, '场次目录无效')
        receipt = measure.read(folder / 'build.json')
        bundle = folder / 'NativeAdrenoMetal.bundle'
        require(receipt['mode'] == mode and verify_metal(bundle) == (receipt['main'], receipt['driver']), '签名不符')
        binary = (bundle / 'NativeAdrenoMetal').read_bytes()
        require(PC['digest'](binary) == receipt['files']['NativeAdrenoMetal'], '驱动摘要不符')
        require(receipt['rust'] == measure.read(ROOT / PC['RUST'])['sha256'], 'Rust 库变化')
        require(receipt['layout'].keys() == set(names), '链接符号清单变化')
        checked = check_layout(receipt, binary, text, relocations, raw, lengths)
        edges.append(direct_edges(binary, receipt['layout']))
        report[mode] = dict(**footprint(receipt['layout'], offsets), instructions=sum(checked.values()))
        receipts.append(receipt)
    PAIR['compare'](*receipts, PAIR['ORDER'])
    require(edges[0] and edges[0] == edges[1], '热函数间直接跳转目标变化')
    report['direct_sites'] = len(edges[0])
    require(receipts[1]['inputs'][PAIR['ORDER']] == measure.digest(ROOT / PAIR['ORDER']), '布局输入变化')
    require(report['hotorder']['span_bytes'] == report['code_bytes'], '函数之间有空隙')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('labels', nargs=2)
    args = parser.parse_args()
    print(json.dumps(replay(args.root, args.archive, args.labels), indent=2))

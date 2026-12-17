import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sprints/20261217/door-profile'))
import measure
from measure import require

IMAGE = '5670d5fd95c5af43027fcf399d36ac12405886218adf24cd7c55697cc9fde9c4'
RECEIPT = '.local/gfx-work/yuanshen/profile73reuse/readback/build.json'
RUST = '.local/gfx-work/rust-3f789dc633b279cc/result.json'
OBJECT = '223411909406d9e7ca034b16fe9e11fbdfd60f93ca3d56265a2d323076a47a3c'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def binaries(manifest, archive):
    require(manifest['image_sha256'] == IMAGE and measure.digest(ROOT / RECEIPT) == manifest['inputs'][RECEIPT]
            == 'bdcbe3660add00c8df6aa5183efd9a3dc4089b243000982678eb8fcbd677b432', '不是 door73at 构建')
    receipt = measure.read(ROOT / RECEIPT)
    delta = receipt['delta']
    name = 'NativeAdrenoMetal'
    base = ROOT / delta['base'] / 'readback/NativeAdrenoMetal.bundle' / name
    patch = (ROOT / RECEIPT).with_name(name + '.zst')
    require(measure.digest(base) == delta['base_files'][name] and
            measure.digest(patch) == delta['patches'][name] == manifest['inputs'][str(patch.relative_to(ROOT))], '组件输入变化')
    binary = subprocess.check_output(['zstd', '-q', '--patch-from=' + str(base), '-dc', patch])
    require(digest(binary) == receipt['files'][name], '实测组件变化')
    require(measure.digest(ROOT / RUST) == manifest['inputs'][RUST] == receipt['inputs'][RUST], 'Rust 回执变化')
    rust = measure.read(ROOT / RUST)
    packed = archive.read_bytes()
    require(digest(packed) == rust['gzip_sha256'], 'Rust 压缩库变化')
    library = gzip.decompress(packed)
    require(digest(library) == rust['sha256'] and library.startswith(b'!<arch>\n'), 'Rust 库变化')
    position = 8
    while position < len(library):
        header = library[position:position + 60]
        require(header.endswith(b'`\n'), '归档成员头异常')
        size = int(header[48:58])
        prefix = int(header[3:16]) if header.startswith(b'#1/') else 0
        member = library[position + 60 + prefix:position + 60 + size]
        if digest(member) == OBJECT:
            return binary, member
        position += 60 + size + size % 2
    raise ValueError('缺少已验证的 render 目标文件')


def text_section(member):
    require(member[:4] == b'\xcf\xfa\xed\xfe', '不是 Mach-O 64')
    position = 32
    for _ in range(struct.unpack_from('<I', member, 16)[0]):
        command, size = struct.unpack_from('<II', member, position)
        if command == 25:
            section, segment, address, length, offset, _, table, count = struct.unpack_from('<16s16sQQIIII', member, position + 72)
            require(section.rstrip(b'\0') == b'__text' and segment.rstrip(b'\0') == b'__TEXT' and address == 0, '代码段变化')
            relocations = {struct.unpack_from('<I', member, table + index * 8)[0] for index in range(count)}
            return member[offset:offset + length], relocations
        position += size
    raise ValueError('缺少目标代码段')


def match(code, text, offset, relocations):
    checked = 0
    for displacement in range(0, len(code), 4):
        address = offset + displacement
        if address in relocations:
            continue
        if code[displacement:displacement + 4] != text[address:address + 4]:
            return 0
        checked += 1
    return checked if checked >= 32 else 0


def resolve(binary, member, addresses):
    starts = subprocess.check_output(['llvm-objdump-20', '--macho', '--function-starts', '-'], input=binary)
    boundaries = [int(line, 16) for line in starts.splitlines()[1:]]
    require(boundaries == sorted(set(boundaries)), '函数边界不单调')
    symbols = subprocess.check_output(['llvm-nm-20', '-n', '--demangle', '-'], input=member).decode()
    names = defaultdict(list)
    for row in symbols.splitlines():
        if row[16:19] in (' t ', ' T '):
            names[int(row[:16], 16)].append(row[19:])
    text, relocations = text_section(member)
    sizes = defaultdict(list)
    offsets = sorted(names)
    for first, last in zip(offsets, offsets[1:]):
        sizes[last - first].append(first)
    counts = Counter(bisect_right(boundaries, address) - 1 for address in addresses)
    result = []
    for index, hits in counts.most_common():
        if not 0 <= index < len(boundaries) - 1:
            continue
        start, end = boundaries[index:index + 2]
        code = binary[start:end]
        matches = [(name, checked) for offset in sizes[len(code)]
                   if (checked := match(code, text, offset, relocations)) for name in names[offset]]
        if len(matches) == 1:
            name, checked = matches[0]
            result.append(dict(pc=hex(start), name=name, hits=hits, bytes=len(code), checked_instructions=checked))
    return result


def worker(events, start, end):
    header, = [measure.fields(row['detail'][7:]) for row in events if row['detail'].startswith('detail worker ')]
    require(start <= header['start'] < header['end'] <= end and
            header['samples'] + header['idle'] + header['unavailable'] == 2048, '线程抽样窗口异常')
    parts = [row['detail'].split()[2:] for row in events if row['detail'].startswith('detail workerPC ')]
    require([part[0] for part in parts] == [f'part={index}' for index in range(header['rows'])], '线程抽样分片不连续')
    samples = [pair.split('/') for part in parts for pair in part[1:]]
    require(len(samples) == header['samples'] and all(len(pair) == 2 for pair in samples), '线程抽样数不一致')
    modules = Counter()
    addresses = []
    for pc, _ in samples:
        if pc.startswith(('m', 'v')):
            require(re.fullmatch('[mv][0-9a-f]+', pc), '模块地址无效')
            modules[pc[0]] += 1
            if pc.startswith('m'):
                addresses.append(int(pc[1:], 16))
        else:
            modules[pc] += 1
    return header, modules, addresses


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True)
    args = parser.parse_args()
    measure.root = args.root.resolve(strict=True)
    measure.RUNS = measure.root / '.local/gfx-hil'
    folder, _, result, summary = measure.session_inputs('door73at')
    require(summary['image'] == IMAGE, '实测镜像不匹配')
    formal = measure.formal(folder, 'door-samples.jsonl', False, None, None, None)
    events = measure.read(folder / 'door-state/profile.json')
    require(all(row['pid'] == formal['pid'] for row in events), '进程变化')
    header, modules, addresses = worker(events, formal['start_us'], formal['end_us'])
    manifest = measure.read(measure.root / Path(result['image']['path']).with_name('door-73reuse.manifest.json'))
    binary, member = binaries(manifest, args.archive)
    matches = resolve(binary, member, addresses)
    print(json.dumps(dict(header=header, modules=modules, matched=sum(row['hits'] for row in matches),
                          functions=matches), indent=2))

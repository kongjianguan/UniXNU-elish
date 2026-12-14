import argparse
import base64
from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import zlib


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT / '.local'
IMAGES = LOCAL / 'images'
SCRIPTS = ROOT / 'scripts'
MIB = 1 << 20
PAGE = 4096
SYSTEM = 'com.apple.Preferences'
GAME = 'com.bilibili.star'
sys.path[:0] = [str(SCRIPTS / 'elish-performance-app'), str(LOCAL / 'dag-bangdream/passlog-pack'),
                str(LOCAL / 'elish-display/b14-work/UniXNU/scripts')]
from analyze import analyze, distribution, verify
from unixnu.devicetree import read_fdt, registers
from unpack_bootimg import unpack_boot_image

METRICS = runpy.run_path(str(SCRIPTS / 'elish-run-metrics.py'))


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def memory_table(image):
    quota = SCRIPTS / 'elish_disk.py'
    with quota.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        subprocess.run([sys.executable, '-B', quota, '--dry-run', '--peak-mib', '256'], cwd=ROOT,
                       check=True, stdout=subprocess.DEVNULL)
        with tempfile.TemporaryDirectory(dir=LOCAL / 'gfx-work') as folder, image.open('rb') as stream:
            unpack_boot_image(stream, folder)
            decoder = zlib.decompressobj(31)
            decoder.decompress((Path(folder) / 'kernel').read_bytes())
            assert decoder.eof
    tree = decoder.unused_data
    dtb_sha = hashlib.sha256(tree).hexdigest()
    assert dtb_sha == read(IMAGES / 'p2-v11/p2-v11.manifest.json')['loader']['dtb_sha256']
    dtb = read_fdt(tree)
    banks = sorted((base, base + size) for node in dtb.children if node.strings('device_type') == ['memory']
                   for base, size in registers(node))
    reserved, = [node for node in dtb.children if node.name == 'reserved-memory']
    fixed = sorted((base, base + size) for child in reserved.children if child.enabled()
                   for base, size in registers(child) if size)
    assert len(fixed) == 22 and banks == [(0x80000000, 0xbcc00000), (0xc0000000, 0x200000000)]
    return dtb_sha, banks, fixed


def describe(ranges):
    return [dict(start=hex(a), end_exclusive=hex(b), mib=(b - a) / MIB) for a, b in ranges]


def size_of(ranges):
    return sum(b - a for a, b in ranges)


def boot_memory(device, console, image):
    props = {key: base64.b64decode(data, validate=True) for key, data in device['boot_memory_base64'].items()}
    dtb_sha, banks, fixed = memory_table(image)
    assert struct.unpack('<Q', props['dram-base'])[0] == banks[0][0]
    assert struct.unpack('<Q', props['dram-size'])[0] == size_of(banks)
    firmware = [(base, base + count) for base, count in struct.iter_unpack('<QQ', props['darwinboot-memory-outside']) if count]
    kept = [(base, base + count) for base, count in struct.iter_unpack('<QQ', props['darwinboot-memory-outside-kept']) if count]
    spans = []
    for a, b, pages in re.findall(r'\[elish-ram\] memory-outside start=(0x\w+) end=(0x\w+) adopted=(\d+)', console):
        start, end = int(a, 16), int(b, 16)
        assert end - start == PAGE * int(pages)
        spans.append((start, end))
    assert spans == firmware and all(end <= a or start >= b for start, end in spans for a, b in kept)
    summary, = re.findall(r'\[elish-ram\] memory-outside phys_base=(0x\w+) window=(\d+) managed=(\d+) '
                          r'max_mem=(\d+) adopted=(\d+) refused=0', console)
    base, window, managed, maximum, count = (int(x, 0) for x in summary)
    assert window == struct.unpack('<Q', props['darwinboot-memory-size'])[0] == 3584 * MIB
    assert managed == maximum == window + size_of(spans) == window + count * PAGE
    assert f'[elish-ram] watchdog=1 verified={count} page_bytes={PAGE}' in console
    occupied = sorted(fixed + spans + [(base, base + window)])
    unused = []
    for left, right in banks:
        cursor = left
        for start, end in occupied:
            if left <= start < right:
                assert cursor <= start < end <= right and start % PAGE == end % PAGE == 0
                if cursor != start:
                    unused.append((cursor, start))
                cursor = end
        if cursor < right:
            unused.append((cursor, right))
    assert size_of(fixed) + managed + size_of(unused) == size_of(banks)
    return dict(dtb_sha256=dtb_sha, banks=describe(banks), fixed=describe(fixed), other=describe(unused),
                fixed_mib=size_of(fixed) / MIB, other_mib=size_of(unused) / MIB, boot_base=hex(base),
                boot_window=window, managed=managed, verified_pages=count, adopted=describe(spans))


def samples_summary(samples):
    keys = ('free_bytes', 'file_backed_bytes', 'compressor_bytes', 'footprint_bytes', 'cpu_pct',
            'gpu_pct', 'gpu_mhz', 'temp_c', 'app_cpu_pct')
    values = {key: [s[key] for s in samples if key in s] for key in keys}
    counters = ('compressions', 'decompressions', 'pageins', 'pageouts', 'swapins', 'swapouts')
    return dict(count=len(samples), pressure=dict(Counter(s['memory_pressure'] for s in samples)),
                metrics={key: dict(minimum=min(data), **distribution(data)) for key, data in values.items() if data},
                deltas={key: samples[-1][key] - samples[0][key] for key in counters})


def title(recording, origin, samples, window):
    start, end = window['start_us'], window['end_us']
    game = [s for s in samples if s.get('bundle') == GAME]
    selected = [s for s in game if start <= s['t_us'] < end]
    assert len({s['pid'] for s in game}) == 1 and window['name'] == 'musictitle'
    summary = analyze(recording, GAME, (start - origin) / 1e6, (end - origin) / 1e6, None, target_fps=120)
    assert (summary['start_us'], summary['end_us']) == (start, end)
    gaps = []
    for gap in window['retirement_gaps']:
        first, last = gap['start_us'], gap['end_us']
        overlap = [s for s in game if first < s['t_us'] and s['t_us'] - s.get('span_us', 0) < last]
        events = [t for s in game for t, _ in s.get('app_frames', []) if first < t <= last]
        inside = [s for s in overlap if first <= s['t_us'] - s.get('span_us', 0) and s['t_us'] <= last]
        gaps.append(dict(start_us=first, end_us=last, app_completions=len(events), samples=samples_summary(overlap),
                         full_samples=[{key: s[key] for key in ('seq', 't_us', 'span_us', 'memory_pressure',
                                       'free_bytes', 'compressor_bytes', 'gpu_pct', 'app_cpu_pct', 'temp_c')}
                                       for s in inside]))
    return dict(game=samples_summary(game), window=window, in_window=samples_summary(selected),
                frames=summary['frames'], gaps=gaps)


def pressure(folder, requests, samples, window):
    checks = [r for r in requests if r['argv'] == ['memory-check']]
    assert len(checks) == 20 and all(r['status'] == 'OK' for r in checks)
    fields = [read(folder / r['file']) for r in requests if r['argv'][:2] == ['ax', 'find'] and 'SearchField' in r['argv']]
    pid = int((folder / 'pid.txt').read_text())
    for field in fields[-2:]:
        assert field['bundle'] == SYSTEM and field['pid'] == pid and field['count'] == 1
        assert field['nodes'][0]['visible'] and field['nodes'][0]['editing']
    assert len(fields) >= 2 and window['name'] == 'memorycheck'
    cycles = []
    for request in checks:
        status, data = (folder / request['file']).read_text().split('\n', 1)
        result = json.loads(data)
        assert status == 'exit=0' and result['bytes'] == 640 * MIB == result['page_bytes'] * result['pages_checked']
        a, b = result['start_us'], result['end_us']
        assert window['start_us'] < a < b < window['end_us']
        during = [s for s in samples if a <= s['t_us'] < b]
        assert len(during) >= 2 and all(s.get('pid') == pid and s.get('bundle') == SYSTEM for s in during)
        before = max((s for s in samples if s['t_us'] < a), key=lambda s: s['t_us'])
        after = min((s for s in samples if s['t_us'] >= b + 1000000), key=lambda s: s['t_us'])
        assert a - before['t_us'] < 500000 and after['t_us'] - b < 1500000
        floor = min(s['free_bytes'] for s in during)
        cycles.append(dict(**result, elapsed_us=b - a, free_before=before['free_bytes'], free_minimum=floor,
                           free_after=after['free_bytes'], released_mib=(after['free_bytes'] - floor) / MIB))
    assert len({row['pid'] for row in cycles}) == len(cycles)
    return dict(editor_pid=pid, cycles=cycles, elapsed_us=distribution([c['elapsed_us'] for c in cycles]),
                released_mib=distribution([c['released_mib'] for c in cycles]),
                all_pages=sum(c['pages_checked'] for c in cycles), start_us=window['start_us'], end_us=window['end_us'])


def inspect(name, tag):
    folder = LOCAL / 'gfx-hil' / name
    build = IMAGES / tag
    gate = read(build / name / 'pregate.json')
    manifest = read(build / f'{tag}.manifest.json')
    image = build / f'{tag}-debug-hil.img'
    report = read(build / 'report.json')
    boot = (folder / 'boot.log').read_text()
    assert digest(image) == manifest['image_sha256'] == gate['artifacts']['candidate']
    assert manifest['image_sha256'] in boot and 'elish-gui-probe-seconds=480' in manifest['args']
    assert gate['stage3_status'] == gate['pregate_status'] == report['verdict'] == 'PASS'
    assert all(item['returncode'] == 0 for item in gate['checks']) and gate['verified_patch_count'] == gate['closed_inventory_count']
    assert boot.count('fastboot 551038f4 product: elish') == boot.count("['18d1:d00d']") == 2
    assert 'returned' in boot.splitlines()[-1]
    console = folder / 'console.log'
    text = console.read_text(errors='replace')
    assert text.count('[c3-gui] watchdog deadline reached') == 1
    metrics = METRICS['measure'](console.relative_to(ROOT), text)
    metrics['budget_violations'] = METRICS['check_budgets'](metrics, ['gpu_faults=0'])
    assert metrics == read(folder / 'metrics.json') and not metrics['budget_violations']
    assert all(metrics['gpu'][key] == 0 for key in ('faults', 'restarts', 'smmu_fault_samples', 'vm_failures'))
    request_log = folder / 'requests.jsonl'
    requests = list(map(json.loads, request_log.read_text().splitlines()))
    for seq, row in enumerate(requests, 1):
        assert row['seq'] == seq and digest(folder / row['file']) == row['sha256']
    recording = folder / (folder / 'active-name.txt').read_text()
    proof = verify(recording)
    assert proof['lost_total'] == proof['breaks'] == 0
    with recording.open() as stream:
        header = json.loads(next(stream))
        samples = [row['sample'] for row in map(json.loads, stream) if row['record'] == 'sample']
    assert header['session']['id'] == recording.stem
    physical, = {s['physical_bytes'] for s in samples}
    assert all(b['seq'] == a['seq'] + 1 and b['t_us'] > a['t_us'] for a, b in zip(samples, samples[1:]))
    adt = 'EFI/UniXNU/Payloads/kernel.macho.adt'
    assert manifest['payload'][adt] == manifest['before'][adt] == '2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b'
    evidence = dict(image_sha256=manifest['image_sha256'], adt_sha256=manifest['payload'][adt], stage1=len(report['checks']),
                    kernel_sha256=manifest['kernel_sha256'], recording_sha256=digest(recording), proof=proof,
                    boot_sha256=digest(folder / 'boot.log'), console_sha256=digest(console), requests_sha256=digest(request_log),
                    physical_bytes=physical, gpu=metrics['gpu'], swaps=metrics['swaps'], errors=metrics['errors'],
                    return_time=boot.splitlines()[-1].split()[0])
    if name == 'ui28-ram':
        previous = (ROOT / 'sprints/20261212/p1-v7-probe/console.log').read_text(errors='replace')
        assert f'managed={physical} max_mem={physical} adopted=308704 refused=0' in previous
        return evidence
    assert not metrics['errors'] and all(row['status'] == 'OK' for row in requests)
    kernel = IMAGES / manifest['kernel_tag']
    assert kernel.name == 'perf-k32' and digest(kernel / 'kernel.macho') == manifest['kernel_sha256']
    patch = SCRIPTS / 'wsl/patches/elish-managed-ram.patch'
    assert f'{digest(patch)}  patches/xnu/{patch.name}' in (kernel / 'perf-k32.source.sha256').read_text().splitlines()
    evidence['patch_sha256'] = digest(patch)
    evidence['memory'] = boot_memory(header['device'], text, image)
    assert evidence['memory']['managed'] == physical
    evidence['samples'] = samples_summary(samples)
    windows = {w['name']: w for w in metrics['windows']}
    if name == 'ram32-title':
        evidence['title'] = title(recording, header['session']['started_us'], samples, windows['musictitle'])
    else:
        evidence['pressure'] = pressure(folder, requests, samples, windows['memorycheck'])
        assert digest(folder / '215.png') == digest(HERE / 'overview.png')
        evidence['overview_sha256'] = digest(HERE / 'overview.png')
    return evidence


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    before = inspect('ui28-ram', 'gfx-ram28')
    game = inspect('ram32-title', 'gfx-ram32')
    stress = inspect('ui34-pressure', 'gfx-ram33')
    assert game['memory'] == stress['memory'] and game['kernel_sha256'] == stress['kernel_sha256']
    result = dict(before=before, game=game, stress=stress, extra_mib=(game['physical_bytes'] - before['physical_bytes']) / MIB)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        assert result == read(HERE / 'results.json')
        print('已核对三次启动、内存映射、游戏标题和 20 轮内存读写。')


if __name__ == '__main__':
    main()

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'door-draw'))
import hotspots
from hotspots import measure
from measure import require

PAIR = runpy.run_path(str(HERE.parent / 'door-draw/local-pair.py'))
WORKER = runpy.run_path(str(HERE.parent / 'door-index/worker-pc.py'))
HOST = runpy.run_path(str(hotspots.PROFILE / 'host-cost.py'))
PACK = re.compile(r'detail passPack packed=(\d+) fallback=(\d+)( inplace=1)?(?: dual=(\d+) triple=(\d+))?'
                  r'(?: filled=(\d+) kept=(\d+))?')
STAGES = ('passpack', 'emplace', 'mrt', 'blankcache')
OFFSET = 'drivers/AdrenoMetal/bridge/metal-render-offset.patch'
REUSE = 'drivers/AdrenoMetal/bridge/metal-render-reuse.patch'
SLOTS = 2 * (31 + 32 + 16)


def bindings(window, mode, counters):
    patterns = [re.compile(r'detail reuse checked=(?P<checked>\d+) buffers=(?P<buffers>\d+) '
                           r'textures=(?P<textures>\d+) samplers=(?P<samplers>\d+) states=(?P<states>\d+)')]
    if mode != 'reuse':
        patterns.append(re.compile(r'detail offset moves=(?P<moves>\d+)'))
    sparse = mode in ('sparse', 'tablecell')
    if sparse:
        suffix = r' cell=(?P<cell>\d+)' if mode == 'tablecell' else ''
        patterns.append(re.compile(r'detail sparse tables=(?P<tables>\d+) slots=(?P<slots>\d+)' + suffix))
    rows = []
    pending = None
    for event in window:
        text = event['detail']
        if text.startswith('detail occlusion '):
            require(pending is None, '缺少绑定分片')
            pending = dict(ticks=event['ticks'], passes=measure.fields(text[7:])['passes'])
            index = 0
        elif text.startswith(('detail reuse ', 'detail offset ', 'detail sparse ')):
            require(pending and 0 <= event['ticks'] - pending['ticks'] <= 1_920_000, '绑定分片未配对')
            match = patterns[index].fullmatch(text)
            require(match, '绑定分片顺序或字段变化')
            pending.update({key: int(value) for key, value in match.groupdict().items()})
            if 'cell' in pending:
                require(pending['cell'] <= pending['tables'] + 2, '存储槽累计命中超过表数')
            index += 1
            if index == len(patterns):
                rows.append(pending)
                pending = None
    require(pending is None and len(rows) == counters['snapshots'] >= 3, '绑定统计不完整')
    for left, right in zip(rows, rows[1:]):
        change = HOST['delta'](left, right)
        require(change['ticks'] > 0 and sum(change[key] for key in ('buffers', 'textures', 'samplers', 'states'))
                <= change['checked'], '绑定命中超过检查数')
        if sparse:
            require(change['slots'] <= SLOTS * change['tables'] and
                    abs(change['tables'] - change['passes']) <= 2, '阶段槽位或表数异常')
            if mode == 'tablecell':
                require(change['cell'] <= change['tables'] + 2, '存储槽区间命中超过表数')
    delta = HOST['delta'](rows[0], rows[-1])
    require(delta['passes'] == counters['passes'] and delta['checked'] > 0, '绑定窗口变化')
    if sparse:
        require(delta['tables'] and abs(delta['tables'] - delta['passes']) <= 2 and
                0 < delta['slots'] <= SLOTS * delta['tables'], '没有有效绑定表')
        delta.update(slots_per_table=round(delta['slots'] / delta['tables'], 3),
                     untouched=SLOTS * delta['tables'] - delta['slots'])
        if mode == 'tablecell':
            require(0 < delta['cell'] <= delta['tables'], '没有有效存储槽命中')
            delta.update(heap_tables=delta['tables'] - delta['cell'],
                         cell_pct=round(100 * delta['cell'] / delta['tables'], 3))
    return delta


def snapshots(events, packed, inplace=False, mrt=False, cached=False):
    require(not cached or mrt, '空槽复用需要多目标快照')
    require(not mrt or (packed and inplace), '多目标需要原位快照')
    rows = []
    pending = None
    for event in events:
        text = event['detail']
        if text.startswith('detail occlusion '):
            require(pending is None, '缺少快照统计')
            pending = dict(ticks=event['ticks'], **measure.fields(text[7:]))
            if not packed:
                rows.append(pending)
                pending = None
        elif text.startswith('detail passPack'):
            match = PACK.fullmatch(text)
            require(packed and pending and match and bool(match[3]) == inplace and (match[4] is not None) == mrt and
                    (match[6] is not None) == cached and
                    0 <= event['ticks'] - pending['ticks'] <= 1_920_000,
                    '快照计数来源或时间不匹配')
            if mrt:
                pending.update(dual=int(match[4]), triple=int(match[5]))
                require(pending['dual'] + pending['triple'] <= int(match[1]) + 2, '多目标累计超过快照数')
            if cached:
                pending.update(filled=int(match[6]), kept=int(match[7]))
                issued = 7 * int(match[1]) - 2 * (pending['dual'] + pending['triple'])
                require(pending['filled'] + pending['kept'] <= issued + 14, '消费空槽超过累计入队数')
            rows.append(dict(**pending, packed=int(match[1]), fallback=int(match[2])))
            pending = None
    require(len(rows) >= 3 and pending is None, '配对统计不足')
    for left, right in zip(rows, rows[1:]):
        require(left['ticks'] < right['ticks'], '快照时间不递增')
        change = HOST['delta'](left, right)
        if packed:
            require(abs(change['packed'] + change['fallback'] - change['passes']) <= 2, '区间计数不守恒')
        if mrt:
            require(change['dual'] + change['triple'] <= change['packed'] + 2, '多目标区间超过快照数')
    delta = HOST['delta'](rows[0], rows[-1])
    require(delta['passes'] > 0, '无渲染编码器')
    result = dict(snapshots=len(rows), range_us=[round(row['ticks'] / 19.2) for row in (rows[0], rows[-1])], **delta)
    if packed:
        attempts = delta['packed'] + delta['fallback']
        require(delta['packed'] > 0 and abs(attempts - delta['passes']) <= 2, '命中缺失或计数不守恒')
        result['packed_pct'] = round(100 * delta['packed'] / attempts, 3)
        result['inplace'] = inplace
        if mrt:
            require(min(delta['dual'], delta['triple']) > 0 and delta['dual'] + delta['triple'] <= delta['packed'] + 2,
                    '双、三目标命中不足或超出总量')
        if cached:
            consumed = delta['kept'] + delta['filled']
            require(delta['kept'] > 0, '无空槽复用命中')
            result.update(kept_pct=round(100 * delta['kept'] / consumed, 3), avoided_bytes=120 * delta['kept'],
                          issued_slots=7 * delta['packed'] - 2 * (delta['dual'] + delta['triple']))
    return result


def advice(events, start, end):
    header, modules, _ = WORKER['worker'](events, start, end)
    callers = Counter()
    for row in events:
        if row['detail'].startswith('detail workerPC '):
            for pair in row['detail'].split()[3:]:
                current, link = pair.split('/')
                if current == 'k.madvise':
                    callers[link[0] if link.startswith(('m', 'v')) else link] += 1
    require(sum(callers.values()) == modules['k.madvise'], '系统调用样本数不符')
    return dict(samples=header['samples'], madvise=modules['k.madvise'], returns=callers)


def attachment_limits(steps):
    slots = {step['index']: sorted(item['slot'] for item in step['attachments']) for step in steps}
    require(list(slots) == list(range(1, len(steps) + 1)) and
            all(row and len(row) == len(set(row)) and all(0 <= slot <= 9 for slot in row) for row in slots.values()),
            '附件槽位异常')
    blocked = [index for index, row in slots.items() if any(1 <= slot < 8 for slot in row)]
    colors = {index: [slot for slot in slots[index] if slot < 8] for index in blocked}
    dual = [index for index in blocked if colors[index] == [0, 1]]
    triple = [index for index in blocked if colors[index] == [0, 1, 2]]
    other = sorted(set(blocked) - set(dual) - set(triple))
    blank_slots = 7 * (len(steps) - len(blocked)) + 5 * (len(dual) + len(triple))
    return dict(slots=slots, forced_fallback=blocked, max_eligible=len(steps) - len(blocked),
                blank_slots=blank_slots, blank_bytes=blank_slots * 120,
                dual=dual, triple=triple, mrt_fallback=other, mrt_max_eligible=len(steps) - len(other))


def mrt_cost(frames, excluded, limits):
    indices = limits['dual'] + limits['triple']
    totals = []
    for frame in frames:
        if any(step['seq'] in excluded for step in frame):
            continue
        require(len(frame) == len(limits['slots']), '帧与附件布局步数不符')
        totals.append(sum(frame[index-1]['end'] - frame[index-1]['begin'] for index in indices))
    require(totals, '无完整多目标采样帧')
    return measure.median(totals)


def analyze(name, expected):
    measured = measure.run(name)
    formal = measured['formal']
    start, end = formal['start_us'], formal['end_us']
    require(formal['counter_span_s'] >= 300 and formal['zero_draws'] == 0 and
            formal['screen_count'] == formal['distinct_images'] == 21 and
            not formal['animation_interrupted'] and measured['scene']['motion_detected'], '运动窗口不完整')
    folder = measure.RUNS / name
    image = Path(measure.read(folder / 'result.json')['image']['path'])
    inputs = measure.read(measure.root / image.with_name(image.parent.name + '.manifest.json'))['inputs']
    variants = set(inputs).intersection(PAIR['EXPERIMENTS'].values())
    stages = STAGES[:STAGES.index(expected)+1] if expected in STAGES else ()
    wanted = {PAIR['EXPERIMENTS'][stage] for stage in stages}
    if expected in ('sparse', 'tablecell'):
        wanted.add(PAIR['EXPERIMENTS']['sparse'])
    if expected == 'tablecell':
        wanted.add(PAIR['EXPERIMENTS']['tablecell'])
    require(variants == wanted, '混入其他实验')
    if expected:
        for path in variants | {OFFSET, REUSE}:
            require(inputs.get(path) == measure.digest(ROOT / path), '缺少同版本补丁 ' + path)
        require(not measured['reports'] and not measured['memory_refusals'], '对照存在新增报告或图形内存拒绝')
    host = hotspots.host_cost(folder, 'door-window.json', 'door-state')
    events = measure.read(folder / 'door-state/profile.json')
    profile = measured['runs'][0]
    require(host['profile_sha256'] == profile['input'] and host['pid'] == profile['pid'] and
            all(row['pid'] == formal['pid'] == host['pid'] for row in events), '来源或 PID 不匹配')
    draws = hotspots.draw_report(name)
    require(not draws['interrupted'] and draws['window_us'] == [start, end], '渲染时间窗口变化')
    hotspots.draw_groups(draws['slices'])
    frames, meters, probes = hotspots.frame_samples(events, start, end)
    excluded = probes | {item['seq'] for item in draws['slices']}
    gpu = hotspots.gpu_budget(frames, meters, excluded)
    limits = attachment_limits(profile['stages'][0]['steps'])
    window = [row for row in events if start <= row['ticks'] / 19.2 < end]
    counters = snapshots(window, 'passpack' in stages, 'emplace' in stages, 'mrt' in stages, 'blankcache' in stages)
    require(counters['snapshots'] == host['snapshots'], '编码与渲染计数采样不完整')
    mode = expected or ('offset' if OFFSET in inputs else 'reuse')
    usage = bindings(window, mode, counters) if REUSE in inputs else None
    cpu = profile['queue']['cpu_us_per_completion']
    full = measured['full_window']
    return dict(run=name, image=measured['image'], pid=host['pid'], host_frames=host['frames'],
                profile=host['profile_sha256'], seconds=formal['counter_span_s'], frames=full['n'],
                fps=formal['completion_rate'], same_throttle=full['same_throttle'], frame_us=full['frame_us'],
                low_1=full['low_1'], low_01=full['low_01'], gpu_mean_us=formal['gpu_us']['mean'],
                gpu_clean=gpu['clean'], hot_gpu_us=gpu['medians']['hot_us'],
                encoder_cpu_us=cpu['encoder']['mean'], graphics_cpu_us=cpu['graphics']['mean'], bindings=usage,
                reports=measured['reports'], memory_refusals=measured['memory_refusals'],
                attachment_limits=limits, mrt_gpu_us=mrt_cost(frames, excluded, limits),
                make=host['methods']['make'], end=host['methods']['end'], counters=counters,
                worker=advice(events, start, end))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=ROOT)
    pair = parser.add_mutually_exclusive_group()
    pair.add_argument('--pair', dest='experiment', action='store_const', const='passpack', help='offset 对 passpack')
    pair.add_argument('--sparse-pair', dest='experiment', action='store_const', const='sparse', help='offset 对 sparse')
    pair.add_argument('--tablecell-pair', dest='experiment', action='store_const', const='tablecell', help='sparse 对 tablecell')
    pair.add_argument('--emplace-pair', dest='experiment', action='store_const', const='emplace', help='passpack 对 emplace')
    pair.add_argument('--mrt-pair', dest='experiment', action='store_const', const='mrt', help='emplace 对 mrt')
    pair.add_argument('--blankcache-pair', dest='experiment', action='store_const', const='blankcache', help='mrt 对 blankcache')
    parser.add_argument('runs', nargs='+')
    args = parser.parse_args()
    measure.root = args.root.resolve(strict=True)
    measure.RUNS = measure.root / '.local/gfx-hil'
    if args.experiment and len(args.runs) != 2:
        parser.error('对照需要两个场次')
    baseline = PAIR['BASELINES'].get(args.experiment, 'offset')
    modes = (baseline, args.experiment) if args.experiment else [None] * len(args.runs)
    runs = [analyze(name, mode) for name, mode in zip(args.runs, modes)]
    require(len(set(row['image'] for row in runs)) == len(runs), '镜像重复')
    if args.experiment:
        require(runs[0]['attachment_limits'] == runs[1]['attachment_limits'], '对照附件布局变化')
    levels = sorted(set.intersection(*(set(row['same_throttle']) for row in runs)))
    require(levels, '无共同温控档位')
    print(json.dumps(dict(shared_throttle=levels, runs=runs), indent=2, allow_nan=False))

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import numpy as np

from measure import HERE, ROOT, TRACE, WORK, measure, pacing


PATCH = ROOT / 'drivers/AdrenoMetal/bridge/metal-encoding.patch'
DIRECTIONS = ('from_home', 'to_home')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stats(values):
    array = np.asarray(values, dtype=np.float64)
    if not len(array):
        return None
    p50, p95, p99 = np.percentile(array, [50, 95, 99])
    return dict(count=len(array), mean=round(float(array.mean()), 3), p50=round(float(p50), 3),
                p95=round(float(p95), 3), p99=round(float(p99), 3), max=round(float(array.max()), 3))


def image_identity(result):
    directory = ROOT / result['directory']
    boot = (directory / 'boot.log').read_text()
    matches = re.findall(r'(\S+-debug-hil\.img) ([0-9a-f]{64})', boot)
    image, digest = [(Path(path), value) for path, value in matches if value == result['image_sha256']][0]
    require(image.name == result['image'], f"镜像名称不一致 {directory.name}")
    manifest_path = image.parent / (image.parent.name + '.manifest.json')
    require(manifest_path.is_file(), f"缺少镜像清单 {manifest_path}")
    manifest = json.loads(manifest_path.read_text())
    require(manifest.get('image_sha256') == result['image_sha256'], f"镜像摘要与清单不一致 {manifest_path.name}")
    inputs = manifest.get('metal', {}).get('inputs', {})
    relative = str(PATCH.relative_to(ROOT))
    return dict(image=image.name, image_sha256=digest, manifest=str(manifest_path.relative_to(ROOT)),
                encoding_patch_sha256=inputs.get(relative))


def clean_drags(result, cutoff=True):
    prefix = result['uninterrupted_prefix'] if cutoff else None
    stop = prefix['until_us'] if prefix else None
    return {
        direction: [
            drag for drag in result['gestures']
            if drag['direction'] == direction and (stop is None or drag['lift_us'] < stop)
            and drag['desktop_covered'] and drag['hid_complete'] and not drag['other_contact']
        ]
        for direction in DIRECTIONS
    }


def aligned_drags(result, limits):
    groups = clean_drags(result)
    for direction in DIRECTIONS:
        count = limits.get(direction)
        if count is not None:
            require(len(groups[direction]) >= count, f"候选手势数不足 {result['directory']} {direction}")
            groups[direction] = groups[direction][:count]
    return groups


def motion(drags):
    motion_gaps = [dt for drag in drags for dt in drag['motion_us']]
    thirds = [[], [], []]
    for drag in drags:
        span = drag['last_move_us'] - drag['down_us']
        for offset, dt in zip(drag['motion_offsets_us'], drag['motion_us']):
            thirds[(2 * offset + dt) * 3 // (2 * span)].append(dt)
    return dict(gestures=len(drags), motion_seconds=round(sum(d['last_move_us'] - d['down_us'] for d in drags) / 1e6, 6),
                dpu_motion=pacing(motion_gaps), thirds=[pacing(part) for part in thirds],
                swap_done=pacing([dt for drag in drags for dt in drag['swap_done_us']]))


def slices(events, submits):
    ordered = events[np.argsort(events.t0, kind='stable')]
    bounds = np.searchsorted(ordered.t0, submits.t0, side='right')
    return [ordered[i:j] for i, j in zip([0, *bounds[:-1]], bounds)]


def anchor_links(commands, submits, batches, width, height):
    matches = []
    for command in commands:
        lo = np.searchsorted(submits.t0, max(int(command.t1), int(command.t2) - 2000))
        hi = np.searchsorted(submits.t0, min(int(command.t3), int(command.t2) + 2000), side='right')
        valid = [i for i in range(lo, hi)
                 if len(batches[i]) and np.all(batches[i].a == width + (height << 16))
                 and sum(int(p.c) & 65535 for p in batches[i]) == int(command.tid2)
                 and np.all(batches[i].t0 >= command.t0)]
        if len(valid) == 1:
            matches.append((command, valid[0]))
    uses = Counter(index for _, index in matches)
    return [(command, index) for command, index in matches if uses[index] == 1]


def measured_fields(entries):
    names = ('encode_us', 'submit_call_us', 'commit_to_first_us', 'first_to_submit_us',
             'last_to_submit_us', 'gpu_busy_us', 'gpu_span_us', 'draws')
    return dict(
        commands=len(entries),
        pass_count_mix={str(k): v for k, v in sorted(Counter(e['passes'] for e in entries).items())},
        metrics={name: stats([entry[name] for entry in entries]) for name in names},
        gpu_gaps_us=stats([value for entry in entries for value in entry['gpu_gaps_us']]),
        between_passes_us=stats([value for entry in entries for value in entry['between_passes_us']]),
    )


def trace_profile(trace, selected, layout):
    width, height, rotation = (1600, 2560, 0) if layout == 'portrait' else (2560, 1600, 3)
    rows = np.memmap(trace, dtype=TRACE, mode='r').view(np.recarray)
    header = rows[rows.type == 0]
    require(len(header) == 1 and header.d[0] == 2 and TRACE.itemsize == 72, 'Metal 跟踪头异常')
    require(not np.any((rows.type != 1) & (rows.idx != np.arange(len(rows), dtype=np.uint32))), 'Metal 跟踪序号不连续')
    submits = rows[rows.type == 8]
    require(np.all(submits.t0[1:] >= submits.t0[:-1]), '提交序号异常')
    batches = slices(rows[rows.type == 7], submits)
    turns = slices(rows[rows.type == 31], submits)
    command_rows = {int(row.idx): row for row in rows[rows.type == 1]}
    frames = rows[(rows.type == 23) & (rows.cpu1 == 4) & (rows.c == width) & (rows.d == height) & (rows.tid == rotation)]
    ids = {int(row.t1): index for index, row in enumerate(submits)}
    require(len(ids) == len(submits), '提交时间重复')
    result = {}
    for direction, drags in selected.items():
        ranges = [(drag['down_us'], drag['last_move_us']) for drag in drags]
        if not ranges:
            result[direction] = dict(commands=0, linked=0, anchors=0, metrics={})
            continue
        starts, ends = np.array(ranges).T
        idx = np.searchsorted(starts, frames.t0, side='right') - 1
        valid = (idx >= 0) & (frames.t0 <= ends[idx])
        group = frames[valid]
        singles = [frame for frame in group if int(command_rows[int(frame.a)].a) == 1]
        anchors = anchor_links(singles, submits, batches, width, height)
        require(anchors, f"{direction}: 缺少 Metal 命令校准")
        offset, = {int(submits[index].t1) - int(frame.a) for frame, index in anchors}
        matches = []
        for frame in group:
            index = ids.get(int(frame.a) + offset)
            if index is None:
                continue
            batch = batches[index]
            turn = turns[index]
            if (len(batch) and int((batch.c & 65535).sum()) == int(frame.tid2)
                    and batch.t0[0] >= frame.t0 and frame.t1 <= submits[index].t0 <= frame.t3
                    and abs(int(submits[index].t0) - int(frame.t2)) <= 2000):
                matches.append((frame, index))
        require(len({index for _, index in matches}) == len(matches), f'{direction}: 提交重复关联')
        entries = []
        for frame, index in matches:
            command = command_rows[int(frame.a)]
            batch = batches[index]
            turn = turns[index]
            require(int(command.a) == len(batch) and int(command.t0) == int(frame.t0)
                    and int(command.t1) == int(frame.t1), f'{direction}: 命令与完成记录不符')
            require(np.all(batch.t3 >= batch.t2) and np.all(batch.t2 > 0), f'{direction}: 绘制时间戳异常')
            ordered = sorted([*batch, *turn], key=lambda item: item.t1)
            require(all(int(a.t1) + 1 == int(b.t1) and int(a.t3) <= int(b.t2)
                        for a, b in zip(ordered, ordered[1:])), f'{direction}: 绘制与旋转顺序异常')
            gpu_start = int(turn[0].t2) if len(turn) else int(batch[0].t2)
            gpu_end = int(max(batch[-1].t3, turn[-1].t3 if len(turn) else 0))
            require(gpu_end >= gpu_start, f'{direction}: GPU 区间异常')
            entries.append(dict(
                passes=len(batch),
                encode_us=int(command.t1) - int(command.t0),
                submit_call_us=int(submits[index].c),
                commit_to_first_us=int(batch[0].t0) - int(command.t1),
                first_to_submit_us=int(submits[index].t0) - int(batch[0].t0),
                last_to_submit_us=int(submits[index].t0) - int(batch[-1].t0),
                gpu_busy_us=sum(int(row.t3) - int(row.t2) for row in [*batch, *turn]),
                gpu_span_us=gpu_end - gpu_start,
                gpu_gaps_us=[int(b.t2) - int(a.t3) for a, b in zip(ordered, ordered[1:])],
                between_passes_us=[int(b.t0) - int(a.t0) for a, b in zip(batch, batch[1:])],
                draws=int(frame.tid2),
            ))
        by_passes = {}
        for passes in sorted({entry['passes'] for entry in entries}):
            by_passes[str(passes)] = measured_fields([entry for entry in entries if entry['passes'] == passes])
        result[direction] = dict(
            commands=len(group), linked=len(matches), anchors=len(anchors),
            linked_pct=round(100 * len(matches) / len(group), 3) if len(group) else None,
            all=measured_fields(entries), by_passes=by_passes,
        )
    return result


def analyze_run(name):
    result = measure(name)
    return result


def public_run(result, groups):
    identity = image_identity(result)
    layout = result['layout']
    trace = trace_profile(ROOT / result['directory'] / 'display.trace', groups, layout)
    directions = {}
    for direction in DIRECTIONS:
        directions[direction] = dict(
            motion=motion(groups[direction]),
            trace=trace[direction],
        )
    return dict(
        run=Path(result['directory']).name,
        layout=layout,
        image=identity['image'],
        image_sha256=identity['image_sha256'],
        manifest=identity['manifest'],
        encoding_patch_sha256=identity['encoding_patch_sha256'],
        recording=result['recording'],
        gpu_health=result['gpu_health'],
        scanout=result['scanout'],
        returned=result['returned'],
        coverage={key: result['coverage'][key] for key in
                  ('hz', 'orientation', 'excluded_seconds', 'missing_updates', 'other_reports', 'irq_downs')},
        directions=directions,
    )


def delta(before, after):
    if before is None or after is None:
        return None
    return dict(baseline=before, candidate=after, delta=round(after - before, 3),
                pct=round(100 * (after - before) / before, 3) if before else None)


def compare_metric(before, after, *path):
    left = before
    right = after
    for key in path:
        left = left.get(key) if left is not None else None
        right = right.get(key) if right is not None else None
    return delta(left, right)


def compare_runs(names, baseline, candidate):
    patch_digest = sha(PATCH)
    reasons = []
    for layout in ('portrait', 'landscape'):
        base = baseline[layout][0]
        cand = candidate[layout][0]
        if base['image_sha256'] == cand['image_sha256']:
            reasons.append(f'{layout}: 基线与候选镜像相同')
        if base['layout'] != cand['layout'] or base['coverage']['orientation'] != cand['coverage']['orientation']:
            reasons.append(f'{layout}: 横竖屏条件不同')
        if base['scanout']['hz'] != 120 or cand['scanout']['hz'] != 120:
            reasons.append(f'{layout}: 刷新率不是 120 Hz')
        if not base['returned'] or not cand['returned']:
            reasons.append(f'{layout}: 未确认返回 fastboot')
        for label, row in [('baseline', base), ('candidate', cand)]:
            health = row['gpu_health']
            if any(health.get(key) for key in ('faults', 'restarts', 'smmu_fault_samples', 'vm_failures')):
                reasons.append(f'{layout}: {label} GPU 健康计数非零')
            if row['recording'].get('breaks') or row['recording'].get('lost_total'):
                reasons.append(f'{layout}: {label} 录制存在中断或丢失')
        if cand['encoding_patch_sha256'] is None:
            reasons.append(f'{layout}: 候选镜像清单未包含 metal-encoding.patch')
        elif cand['encoding_patch_sha256'] != patch_digest:
            reasons.append(f'{layout}: 候选补丁摘要与当前 metal-encoding.patch 不一致')
    rows = {}
    for layout in ('portrait', 'landscape'):
        base = baseline[layout][0]
        cand = candidate[layout][0]
        directions = {}
        for direction in DIRECTIONS:
            b = base['directions'][direction]
            c = cand['directions'][direction]
            btrace = b['trace']['all']
            ctrace = c['trace']['all']
            directions[direction] = dict(
                paired_gestures=dict(baseline=b['motion']['gestures'], candidate=c['motion']['gestures']),
                dpu_motion={
                    key: delta(b['motion']['dpu_motion'].get(key), c['motion']['dpu_motion'].get(key))
                    for key in ('mean_us', 'p99_us', 'on_time_pct', 'missed_pct')
                },
                thirds=[
                    {key: delta(b['motion']['thirds'][i].get(key), c['motion']['thirds'][i].get(key))
                     for key in ('mean_us', 'p99_us', 'on_time_pct', 'missed_pct')}
                    for i in range(3)
                ],
                trace_commands=dict(
                    baseline=dict(commands=b['trace']['commands'], linked=b['trace']['linked']),
                    candidate=dict(commands=c['trace']['commands'], linked=c['trace']['linked']),
                ),
                trace={
                    name: {
                        stat: compare_metric(btrace, ctrace, 'metrics', name, stat)
                        for stat in ('mean', 'p95', 'p99')
                    }
                    for name in ('encode_us', 'submit_call_us', 'commit_to_first_us',
                                 'first_to_submit_us', 'last_to_submit_us', 'gpu_busy_us', 'gpu_span_us')
                },
                gpu_gaps_us=compare_metric(btrace, ctrace, 'gpu_gaps_us', 'mean'),
                between_passes_us=compare_metric(btrace, ctrace, 'between_passes_us', 'mean'),
                by_passes={
                    passes: dict(
                        count=dict(baseline=b['trace']['by_passes'][passes]['commands'],
                                   candidate=c['trace']['by_passes'][passes]['commands']),
                        encode_us_mean=compare_metric(b['trace']['by_passes'][passes], c['trace']['by_passes'][passes],
                                                      'metrics', 'encode_us', 'mean'),
                        submit_call_us_mean=compare_metric(b['trace']['by_passes'][passes],
                                                           c['trace']['by_passes'][passes],
                                                           'metrics', 'submit_call_us', 'mean'),
                        gpu_busy_us_mean=compare_metric(b['trace']['by_passes'][passes],
                                                        c['trace']['by_passes'][passes],
                                                        'metrics', 'gpu_busy_us', 'mean'),
                    )
                    for passes in sorted(set(b['trace']['by_passes']) & set(c['trace']['by_passes']))
                },
            )
        rows[layout] = dict(
            baseline_image=base['image'], candidate_image=cand['image'],
            baseline_image_sha256=base['image_sha256'], candidate_image_sha256=cand['image_sha256'],
            baseline_encoding_patch_sha256=base['encoding_patch_sha256'],
            candidate_encoding_patch_sha256=cand['encoding_patch_sha256'],
            directions=directions,
        )
    return dict(
        valid=not reasons,
        reasons=reasons,
        expected_encoding_patch_sha256=patch_digest,
        pairs=dict(zip(('portrait', 'landscape'), names)),
        runs=rows,
    )


def main():
    parser = argparse.ArgumentParser(description='复算 UI48 桌面运动与 Metal 编码阶段，可选同条件双录制比较')
    parser.add_argument('--baseline', nargs=2, metavar=('PORTRAIT', 'LANDSCAPE'),
                        default=['ui48-p2-portrait', 'ui48-p2-landscape'])
    parser.add_argument('--candidate', nargs=2, metavar=('PORTRAIT', 'LANDSCAPE'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    measured = {name: analyze_run(name) for name in [*args.baseline, *(args.candidate or [])]}
    baseline = {}
    for name, layout in zip(args.baseline, ('portrait', 'landscape')):
        result = measured[name]
        require(result['layout'] == layout, f'{name} 方向与位置不符')
        limits = {direction: len(clean_drags(result)[direction]) for direction in DIRECTIONS}
        baseline[layout] = (public_run(result, aligned_drags(result, limits)), limits)
    candidate = None
    if args.candidate:
        candidate = {}
        for name, layout in zip(args.candidate, ('portrait', 'landscape')):
            result = measured[name]
            require(result['layout'] == layout, f'{name} 方向与位置不符')
            limits = baseline[layout][1]
            candidate[layout] = (public_run(result, aligned_drags(result, limits)), limits)
        comparison = compare_runs(args.candidate, baseline, candidate)
    else:
        comparison = None
    output = dict(
        methodology=dict(
            patch=str(PATCH.relative_to(ROOT)),
            patch_sha256=sha(PATCH),
            dpu='与 measure.py 相同，使用完整落在手指运动起止内且桌面可用的 DPU 更新时间差。',
            trace='完整落在相同运动区间内、可唯一关联到 Metal 提交与绘制批次的整屏完成记录；编码为命令 t1-t0，提交为提交记录 c。',
            pairing='候选按方向截取与基线相同数量的可用手势，避免竖屏中断后的额外手势改变样本量。',
        ),
        baseline={layout: baseline[layout][0] for layout in ('portrait', 'landscape')},
        candidate={layout: candidate[layout][0] for layout in ('portrait', 'landscape')} if candidate else None,
        comparison=comparison,
    )
    target = args.output or HERE / ('encoding_comparison.json' if candidate else 'encoding_baseline.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    WORK.mkdir(parents=True, exist_ok=True)
    copy = WORK / ('encoding-recalc-' + ('comparison' if candidate else 'baseline') + '.json')
    copy.write_text(target.read_text())
    print(target)
    for layout in ('portrait', 'landscape'):
        run = output['baseline'][layout]
        print('baseline', layout, run['image'], run['image_sha256'][:12])
        for direction in DIRECTIONS:
            row = run['directions'][direction]
            dpu = row['motion']['dpu_motion']
            enc = row['trace']['all']['metrics']['encode_us']
            print(' ', direction, row['motion']['gestures'], round(dpu['mean_us'], 2), enc['mean'],
                  row['trace']['linked'], '/', row['trace']['commands'])
    if comparison:
        print('comparison valid', comparison['valid'], comparison['reasons'])


if __name__ == '__main__':
    main()

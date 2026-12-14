import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

fields = 'type idx t0 t1 t2 t3 a b c d tid cpu0 cpu1 tid2'.split()
record = np.dtype([(name, '<u8' if name in ('t0', 't1', 't2', 't3') else '<u4') for name in fields])
symbol_record = np.dtype([('type', '<u4'), ('idx', '<u4'), ('id', '<u4'), ('offset', '<u4'),
                          ('image', 'S24'), ('symbol', 'S32')])


def describe(samples):
    if not len(samples):
        return None
    values = np.asarray(samples, dtype=np.float64)
    median, p90, p99 = np.percentile(values, [50, 90, 99])
    return dict(count=len(values), mean=round(float(values.mean()), 2), p50=float(median),
                p90=round(float(p90), 2), p99=round(float(p99), 2), max=int(values.max()))


def render_modes(passes):
    names = {0: 'gmem', 1: 'sysmem_autotune', 2: 'sysmem_other'}
    modes = passes.b & 0xff
    results = {}
    for mode in np.unique(modes):
        group = passes[modes == mode]
        timed = group[(group.t2 > 0) & (group.t3 >= group.t2)]
        flags = group.b >> 16
        results[names.get(int(mode), f'unknown_{mode}')] = dict(
            count=len(group), gpu_us=describe(timed.t3 - timed.t2),
            ubwc=int(np.count_nonzero(flags & 64)), single_prim=int(np.count_nonzero(flags & 128)))
    return results


def wait_sites(rows, samples):
    symbols = {}
    for entry in rows[rows.type == 33].view(symbol_record):
        image = entry['image'].decode('utf-8', errors='replace')
        name = entry['symbol'].decode('utf-8', errors='replace')
        symbols[int(entry['id'])] = f"{image}+0x{entry['offset']:x} {name}".rstrip()
    resolved = []
    for point in samples:
        ids = [int(point.t2) & 0xffffffff, int(point.t2) >> 32, int(point.t3) & 0xffffffff,
               int(point.t3) >> 32, int(point.cpu0), int(point.cpu1), int(point.tid2)]
        resolved.append(dict(time_us=int(point.t0), state=int(point.a), flags=int(point.b),
                             state_result=int(point.c), cost_us=int(point.d),
                             calls=[symbols[key] for key in ids if key]))
    return resolved


def longest_gap(rows, frames, delta):
    index = int(np.argmax(delta))
    previous, following = frames[index:index + 2]
    result = dict(start_us=int(previous.t3), interval_us=int(delta[index]),
                  next_created_us=int(following.t0), previous_commit_us=int(previous.t1),
                  after_completion_us=int(following.t0) - int(previous.t3))
    commands = rows[(rows.type == 1) & ((rows.idx == previous.a) | (rows.idx == following.a))]
    first = commands[(commands.idx == previous.a) & (commands.t1 == previous.t1)]
    second = commands[(commands.idx == following.a) & (commands.t0 == following.t0)]
    if len(first) != 1 or len(second) != 1:
        return result
    last, current = first[0], second[0]
    result.update(commit_tid=int(last.tid2), next_create_tid=int(current.tid))
    if not last.tid2 or last.tid2 != current.tid or current.t0 < last.t1:
        return result
    result['commit_to_create_us'] = int(current.t0 - last.t1)
    if last.cpu1 and current.cpu0:
        result['thread_cpu_us'] = (int(current.cpu0) - int(last.cpu1)) % 2**32
    probes = rows[(rows.type == 32) & (rows.tid == last.tid2) & (rows.t1 == last.t1) &
                  (rows.t0 >= last.t1) & (rows.t0 < current.t0)]
    result['thread_samples'] = wait_sites(rows, probes) if len(probes) else []
    waits = rows[((rows.type == 2) | (rows.type == 3)) & (rows.tid == last.tid2) &
                 (rows.t1 > last.t1) & (rows.t0 < current.t0)]
    result['metal_waits'] = [dict(kind='completed' if w.type == 2 else 'scheduled',
                                  start_us=int(w.t0), end_us=int(w.t1)) for w in waits]
    return result


def sample(rows, spec):
    start, end = spec['begin_ms'] * 1000, spec['end_ms'] * 1000
    if not 0 < start < end:
        raise ValueError(spec)
    width, height = spec['width'], spec['height']
    targets = rows[(rows.type == 23) & (rows.c == width) & (rows.d == height) & (rows.tid == spec['rotation'])]
    targets = targets[(targets.t3 >= start) & (targets.t3 < end)]
    frames = targets[targets.cpu1 == 4]
    frames = frames[np.argsort(frames.t3, kind='stable')]
    if len(frames) < 2 or len(np.unique(frames.a)) != len(frames):
        raise ValueError(f'Insufficient or duplicate completions in {spec}')
    if np.any((frames.t0 > frames.t1) | (frames.t1 > frames.t3)):
        raise ValueError('Invalid completion timestamps')
    scheduled = frames[(frames.t2 >= frames.t1) & (frames.t2 <= frames.t3)]
    delta = np.diff(frames.t3)
    timed = rows[(rows.t0 >= start) & (rows.t0 < end)]
    submits = timed[timed.type == 8]
    counters = timed[(timed.type == 24) & np.isin(timed.t1, frames.a)]
    copies = None
    if len(counters) >= 2:
        copies = dict(samples=len(counters), loads=int(counters.a[-1]) - int(counters.a[0]),
                      stores=int(counters.b[-1]) - int(counters.b[0]))
    passes = timed[(timed.type == 7) & (timed.a == (width | (height << 16)))]
    measured = passes[(passes.t2 > 0) & (passes.t3 >= passes.t2)]
    moves = timed[(timed.type == 31) & (timed.a == (width | (height << 16))) &
                  ((timed.b >> 24) == spec['rotation']) & (timed.t2 > 0) & (timed.t3 >= timed.t2)]
    load = moves[(moves.b & 255) == 3]
    store = moves[(moves.b & 255) == 4]
    return dict(window=spec, completions=len(frames), unsuccessful=len(targets) - len(frames), hardware_rotation=copies,
                longest_gap=longest_gap(rows, frames, delta),
                distinct_surfaces=len(np.unique(frames.b)), drawable=int(np.count_nonzero(frames.cpu0)),
                completions_per_second=round(len(frames) * 1e6 / (end - start), 3),
                completed_span_us=int(frames.t3[-1] - frames.t3[0]), completion_interval_us=describe(delta),
                create_to_commit_us=describe(frames.t1 - frames.t0), commit_to_complete_us=describe(frames.t3 - frames.t1),
                commit_to_schedule_us=describe(scheduled.t2 - scheduled.t1),
                schedule_to_complete_us=describe(scheduled.t3 - scheduled.t2),
                submission_sync_wait_us=describe(submits.b), submission_call_us=describe(submits.c),
                submission_space_wait_us=describe(submits.d), matching_passes=len(passes), render_modes=render_modes(passes),
                rotation_load_gpu_us=describe(load.t3 - load.t2), rotation_store_gpu_us=describe(store.t3 - store.t2),
                matching_pass_gpu_us=describe(measured.t3 - measured.t2), draws=describe(frames.tid2))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('trace', type=Path)
    parser.add_argument('windows', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    args = parser.parse_args()
    data = args.trace.read_bytes()
    rows = np.frombuffer(data, dtype=record).view(np.recarray)
    header = rows[rows.type == 0]
    if len(header) != 1 or header.d[0] != 2 or record.itemsize != 72:
        raise ValueError('Expected one v2 TraceRec header')
    indices = np.arange(len(rows), dtype=np.uint32)
    if np.any((rows.type != 1) & (rows.idx != indices)):
        raise ValueError('Trace records missing or out of order')
    windows = json.loads(args.windows.read_text())
    if not windows:
        raise ValueError('No windows')
    report = dict(source=args.trace.name, sha256=hashlib.sha256(data).hexdigest(), records=len(rows),
                  pid=int(header.b[0]), start_us=int(header.t0[0]), metric='Metal command buffer completions',
                  windows=[sample(rows, spec) for spec in windows])
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()

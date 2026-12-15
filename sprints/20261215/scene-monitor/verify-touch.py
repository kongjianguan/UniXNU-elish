import argparse
from collections import Counter
from itertools import groupby, pairwise
import json
from pathlib import Path
import runpy
from statistics import median, quantiles


HERE = Path(__file__).resolve().parent
LOAD = runpy.run_path(str(HERE / 'verify-load.py'))
read, small, require, digest = (LOAD[key] for key in ('read', 'small', 'require', 'digest'))
RESULT = HERE / 'touch-results.json'


def timings(values):
    if not values:
        return dict(count=0)
    points = quantiles(values, n=100, method='inclusive') if len(values) > 1 else values * 99
    return dict(count=len(values), median_us=median(values), p95_us=points[94], p99_us=points[98],
                max_us=max(values), over_12500_us=sum(value > 12500 for value in values))


def consecutive_irq(rows):
    delays = [e['irq_to_hid_us'] for e in rows]
    same = [(a, b) for a, b in pairwise(rows) if a['active'] and a['active'] == b['active'] and not b['began']]
    hid = [b['t_us'] - a['t_us'] for a, b in same]
    irq = [dt - b['irq_to_hid_us'] + a['irq_to_hid_us'] for dt, (a, b) in zip(hid, same, strict=True)]
    require(all(dt > 0 for dt in irq), '硬件中断时间顺序异常')
    return dict(start_us=rows[0]['t_us'], end_us=rows[-1]['t_us'], reports=len(rows),
                pressed=sum(e['began'].bit_count() for e in rows), released=sum(not e['active'] for e in rows),
                irq_to_hid=timings(delays), hid_intervals=timings(hid), irq_intervals=timings(irq),
                median_interval_hz=round(1e6 / median(irq), 3) if irq else None)


def changes(events):
    prior, repeats, presses, reports = {}, Counter(), Counter(), Counter()
    previous = None
    for event in events:
        src = event['source']
        reports[src] += 1
        presses[src] += event['began'].bit_count()
        same = prior.get(src)
        if same and previous['source'] != src:
            repeats[src] += (same['active'] & event['began']).bit_count()
        prior[src] = event
        previous = event
    return dict(reports=dict(reports), pressed=dict(presses),
                repeated_after_switch={src:repeats[src] for src in reports},
                simultaneous=sum(e['active'].bit_count() > 1 for e in events))


def inspect(name, expected, slot):
    folder = LOAD['LOCAL'] / 'gfx-hil' / name
    pid = int(small(folder / 'pid.txt').read_text())
    samples, proof = LOAD['recording'](folder, pid)
    require(proof['sha256'] == expected, '录制文件身份不符')
    states = [s['touch'] for s in samples]
    events = [e for state in states for e in state.get('changes', [])]
    totals = {k:states[-1][k]-v for k, v in states[0].items() if type(v) is int and k not in ('active','polling_reason')}
    require(all(not b.get('discontinuity') and b['sequence']-a['sequence'] == len(b.get('changes', []))
                for a, b in pairwise(states)), '触控记录存在缺口')
    require(all(a['t_us'] < b['t_us'] for a, b in pairwise(events)), 'HID 报告时间倒序')
    require(totals['reports'] == totals['sequence'] == len(events) and
            totals['injected_reports'] == sum(e['source'] == 'injected' for e in events), 'HID 报告数不符')
    require(all(not totals[k] for k in ('hid_errors','forced_releases','signal_read_errors','overflows',
                                        'coalesced_moves','firmware_resets','irq_gaps')) and
            totals['read_errors'] == totals['idle_read_errors'], '存在驱动异常')
    require(all(e['source'] in ('injected','irq') and e['began'] & ~e['active'] == 0 for e in events), '来源或掩码无效')
    bit = 1 << (slot-1)
    require(all(e['active'] in (0, bit) and 'inject_to_hid_us' in e for e in events if e['source'] == 'injected'),
            '本次调试触点编号或时间不符')
    require(all(1 <= e['single_path'] <= 29 and e['single_path'] != 11 for e in events if e['active']),
            '单个触点编号无效')
    metrics = folder / 'metrics.json'
    markers = read(metrics)['windows']
    require([w['name'] for w in markers] == [f'{prefix}{i}' for prefix,n in
            (('before',4),('stress0drag',12),('stress1drag',12)) for i in range(n)], '手势时间窗口不完整')
    groups = {}
    for label, windows in [('idle',markers[:4]),('two_threads',markers[4:16]),('one_thread',markers[16:])]:
        start, end = windows[0]['start_us'], windows[-1]['end_us']
        selected = [e for e in events if start <= e['t_us'] <= end]
        for w in windows:
            injected = [e for e in selected if w['start_us'] <= e['t_us'] <= w['end_us'] and e['source']=='injected']
            require(len(injected) == 60 and injected[0]['began'] == bit and not injected[-1]['active'] and
                    all(e['active'] == bit for e in injected[:-1]), '单次滑动调试报告不符 '+w['name'])
        heat = [s['temp_c'] for s in samples if start <= s['t_us'] <= end and 'temp_c' in s]
        groups[label] = dict(start_us=start, end_us=end, windows=len(windows),
                             temperature_c=[min(heat),max(heat)], **changes(selected))
    runs = [list(group) for src,group in groupby(events, key=lambda e:e['source']) if src == 'irq']
    physical = [e for group in runs for e in group]
    result = dict(recording_sha256=expected, metrics_sha256=digest(metrics), debug_slot=slot, counters=totals,
                  total=changes(events), gesture_windows=groups,
                  irq_to_hid=timings([e['irq_to_hid_us'] for e in physical]),
                  injected_to_hid=timings([e['inject_to_hid_us'] for e in events if e['source']=='injected']))
    if runs:
        longest = max(runs, key=len)
        require(longest[0]['t_us'] > max(e['t_us'] for e in selected if e['source']=='injected'), '纯手指时段不符')
        result['longest_irq_run'] = consecutive_irq(longest)
    return result


def verify():
    mixed = inspect('ui45-library','a1bbf43a03030972d2918509f61b7f449403e7ac1dd894199422d33f88c90e87',9)
    debug = inspect('ui46-library','3feefb90bd6fa3b8e0ae604e13b38644e703681b82bc1a0f772019cd44b62597',12)
    require(mixed['total']['repeated_after_switch'] == {'irq':137,'injected':131} and
            mixed['longest_irq_run']['reports'] == 901 and mixed['total']['simultaneous'] == 0,
            '切换来源后的重新按下次数不符')
    require(debug['total']['reports'] == {'injected':1791} and debug['total']['pressed'] == {'injected':54},
            '修订后的调试触控样本不符')
    for group in debug['gesture_windows'].values():
        require(group['pressed']['injected'] == group['windows'], '调试手势按下次数不符')
    return {'ui45-library':mixed, 'ui46-library':debug}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    data = (json.dumps(verify(), ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if args.write:
        require(not RESULT.is_symlink(), '输出路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes() == data, '原始触摸记录复算结果不符')
    print(RESULT.name, digest(RESULT))

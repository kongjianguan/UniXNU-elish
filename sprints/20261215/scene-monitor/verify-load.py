import argparse
from collections import Counter
import json
from pathlib import Path
import re
import runpy


HERE = Path(__file__).resolve().parent
PROCESS = runpy.run_path(str(HERE / 'verify-processes.py'))
UI = PROCESS['UI']
LOCAL, BUNDLE, ANALYZER = UI['LOCAL'], UI['BUNDLE'], UI['ANALYZER']
read, lines, digest, small, require = (UI[key] for key in ('read', 'lines', 'digest', 'small', 'require'))
RUN = LOCAL / 'gfx-hil/ui40-final'
RESULT = HERE / 'load-results.json'


def receipts(folder, pid, ledger_hash):
    ledger = folder / 'requests.jsonl'
    require(digest(ledger) == ledger_hash, '请求清单已变化')
    rows = list(lines(ledger))
    files, screenshots = set(), {}
    for seq, row in enumerate(rows, 1):
        args = row['argv']
        operation = args[0]
        suffix = {'ax': 'json', 'screenshot': 'png'}.get(operation, 'txt')
        path = folder / row['file']
        require(row['seq'] == seq and row['status'] == 'OK' and row['file'] == f'{seq:03d}.{suffix}' and
                row['transport'] in ('usb', 'tcp') and digest(path) == row['sha256'], f'回执不匹配 {seq}')
        files.add(path.name)
        if operation == 'screenshot':
            require(args[1:3] == ['--scale', '2'], '截图缩放不匹配')
            screenshots[path.name] = UI['screenshot'](path, False)['rgb_sha256']
        elif operation == 'tap':
            x, y, duration = args[1:]
            require(path.read_text().strip() == f'tap ok x={x} y={y} hold_ms={duration}', '触点回执不符')
        elif operation in ('window-start', 'window-end'):
            require(path.read_text().strip() == ' '.join(args), '窗口回执不符')
        elif operation == 'ax':
            result = read(path)
            if args[1] == 'close':
                require(not result['owned'] and not result['automation'], 'AX 自动化状态未恢复')
                continue
            if args[1] in ('find', 'tree'):
                require(result['pid'] == pid and result['bundle'] == BUNDLE and
                        result['count'] == len(result['nodes']), 'AX 前台或节点计数异常')
    require(files == {p.name for p in folder.glob('[0-9][0-9][0-9].*')}, '存在未登记的回执')
    return rows, dict(count=len(rows), transports=dict(Counter(row['transport'] for row in rows)),
                      ledger_sha256=ledger_hash, screenshots_rgb_sha256=screenshots)


def recording(folder, pid):
    path, = folder.glob('*.elishperf')
    require(path.name == small(folder / 'active-name.txt').read_text().strip(), '录制文件名不一致')
    proof = ANALYZER['verify'](path)
    rows = list(lines(path))
    samples = [r['sample'] for r in rows if r['record'] == 'sample']
    require(rows[0]['session']['id'] == path.stem and proof['samples'] == len(samples) and
            proof['breaks'] == proof['lost_total'] == 0 and rows[0]['device']['period_us'] == 250000,
            '采样周期、样本数或文件完整性异常')
    require(all(b['seq'] == a['seq']+1 and b['t_us']-b['span_us'] == a['t_us'] < b['t_us']
                for a, b in zip(samples, samples[1:])) and
            all(not s.get('gap_us') and not s.get('screen_overrun') and not s['touch'].get('overrun') for s in samples),
            '采样时间、序号或连续性异常')
    report = path.with_suffix('.elishperf.screen.json')
    measured = ANALYZER['analyze'](path, None, 0, None, None, pid=pid, source='screen', target_fps=120)
    require(json.loads(json.dumps(dict(recording=proof, **measured))) == read(report), '屏幕分析重算不符')
    return samples, dict(proof=proof, sha256=digest(path), report_sha256=digest(report),
                         pid=pid, screen_samples=measured['selected_samples'], segments=measured['segments'])


def verify_swipes(rows, samples, serial, trace, pid):
    counts, groups = UI['touch_data'](samples)
    inputs = [row for row in rows if 5 < row['seq'] < 112 and row['argv'][0] in ('tap', 'swipe')]
    windows = serial['windows']
    require([w['name'] for w in windows] == [f'{phase}{n}' for phase, count in [('idle', 4), ('load', 12)]
                                             for n in range(count)], '滑动窗口不完整')
    drags = []
    for row, events in zip(inputs, groups, strict=True):
        if row['argv'][0] == 'tap':
            require(len(events) == 2, '点击触点不完整')
            continue
        index = len(drags)
        marker = windows[index]
        seq = row['seq']
        require(rows[seq-2]['argv'] == ['window-start', marker['name']] and
                rows[seq]['argv'] == ['window-end', marker['name']] and row['transport'] == 'usb', '窗口或协议不匹配')
        coords = [465, 1530, 1040, 800] if index % 2 == 0 else [1040, 800, 465, 1530]
        duration, moves = (530, 64) if index < 4 else (480, 58)
        drags.append(PROCESS['measure_drag'](RUN, pid, row, marker, events, samples, trace, True,
                                             'down' if index % 2 else 'up', coords, duration, moves))
    require(len(drags) == 16 and counts['injected_reports'] == 1030, 'HID 报告或滑动次数不符')
    result = dict(hid=counts, record_button_taps_outside_samples=[5,112], gestures=[d[0] for d in drags])
    for key, part, size in [('idle', drags[:4], 264), ('load', drags[4:], 720)]:
        require(sum(d[0]['moves']+2 for d in part) == size, '触点数不符')
        result[key] = dict(PROCESS['combine'](part), samples=size)
    return result


def labels(seq):
    return [' '.join(node['label'].split()) for node in read(RUN / f'{seq:03d}.json')['nodes']]


def monitor(seq):
    status, raw = small(RUN / f'{seq:03d}.txt').read_text().splitlines()
    data = json.loads(raw)
    require(status == 'exit=0' and data['ok'], '监测服务自检失败')
    return data


def bench():
    active, reset, stopped = map(monitor, [21, 60, 113])
    hud = active['hud']
    require(active['recording'] and hud['stage'] == 'submitted' and hud['options']['mode'] == 'threads' and
            hud['options']['scale_pct'] == 120 and hud['options']['line_spacing'] == 4 and
            hud['context_options']['ignoresHitTest'] and reset['recording'] and reset['hud']['stage'] == 'off' and
            reset['hud']['options']['mode'] == 'dashboard' and not stopped['recording'], '录制、浮窗或触摸穿透异常')
    final, history = labels(103), labels(107)
    require('峰值 1 指 · 984 个样本' in final and '已到设定时长 · CPU 62580 次 · GPU 900 批 · 跳过 0 批' in final,
            '负载结束读数不符')
    require('持续 15.00 秒 CPU 2 线程 × 50% SHA-256 62580 次 GPU 每批 8 MiB 完成 900 批 跳过 0 批 调度迟到 0 批 '
            '队列等待超时 0 批 平均 60.0 批/秒 提交 0.11 ms 提交至回调 1.50 ms GPU 平均执行 0.597 ms 有效 900 批' in history and
            any('放电覆盖 0.0 秒 / 0.0 秒' in s for s in history), '历史记录与运行负载不符')
    pattern = re.compile(r'(\d+) 次按下 (\d+) 个触点样本 派发延时 平均 ([.\d]+) ms P95 ([.\d]+) ms P99 ([.\d]+) ms 最长 ([.\d]+) ms 事件间隔达到 25 ms (\d+) 次')
    dispatch = {}
    data = [match.groups() for text in history if (match := pattern.fullmatch(text))]
    for key, values in zip(('idle', 'load'), data, strict=True):
        count, samples, mean, p95, p99, peak, gaps = values
        dispatch[key] = dict(contacts=int(count), samples=int(samples), mean_ms=float(mean), p95_ms=float(p95),
                             p99_ms=float(p99), maximum_ms=float(peak), gaps_ge_25ms=int(gaps))
    return dict(hud=hud['options'], seconds=15, cpu_threads=2, duty_pct=50, cpu_sha256_blocks=62580,
                gpu_copy_mib=8, gpu_completed=900, skipped=0, late=0, queue_timeouts=0, commit_ms=.11,
                callback_ms=1.5, metal_reported_ms=.597, discharge_coverage_s=0, dispatch=dispatch)


def replay(rows, info):
    previous, = (LOCAL / 'gfx-hil/ui38-scene').glob('*.elishperf')
    current, = RUN.glob('*.elishperf')
    for seq in (122, 149):
        require(any(previous.stem in s for s in labels(seq)), '电池或对照录制选择不一致')
    require(any(node['value'] == current.stem for node in read(RUN / '133.json')['nodes']), '本次记录缺失')
    power, recent, comparison = map(labels, [125, 141, 152])
    require('时段功率覆盖 240.44 / 243.10 秒（98.9%）' in power and
            any('混合区间' in label and '有效 20.00 秒' in label for label in power) and
            any('com.bilibili.star' in label and '有效 20.00 秒' in label for label in power) and
            '时段功率覆盖 63.75 / 63.94 秒（99.7%）' in recent, '时段或前台分组异常')
    a, b = [ANALYZER['analyze'](path, None, 0, None, None, source='primary')['frames'] for path in (current, previous)]
    require('app' not in a and f"平均帧率（FPS），当前 —，对照 {b['app']['fps']:.3f}，差值 —" in comparison and
            any(f"已选 {info['proof']['samples']} / 257 个样本" in s for s in comparison), '回看来源异常')
    for metric, title in [('intervals', '有效帧间隔'), ('slow_frames', '物理慢帧'), ('missed_refreshes', '错过刷新')]:
        left, right = a['screen'][metric], b['screen'][metric]
        require(f'{title}，当前 {left}，对照 {right}，差值 {right-left:+d}' in comparison, '对照列不符 ' + metric)
    for seq in (160, 167, 175, 182):
        require(rows[seq-1]['argv'] == ['tap', '1523', '135', '91'], '系统文件存储操作缺失')
    return dict(power_coverage_s=63.75, prior_coverage_s=240.44, prior_mixed_s=20, prior_game_s=20,
                current_screen_intervals=a['screen']['intervals'], prior_screen_intervals=b['screen']['intervals'],
                local_exports=['comparison.json', 'comparison.png', 'samples.csv', 'charts.png'],
                directory_screenshot=188, verified_by='系统文件面板目录回读')


def verify():
    gate = PROCESS['verify_gate']('gfx-scene40', RUN, '179057677752d16ee5d571c0d6a5478caa179eacec31a4643cb9f8ca08aaa99f')
    require('scene devices finished' in small(LOCAL / 'gfx-work/ui40-final.gate.log').read_text(), '自动流程未结束')
    serial = UI['serial_metrics'](RUN)
    trace, display = UI['gpu_trace'](RUN)
    require(not any(serial['gpu'][key] for key in ('faults', 'smmu_fault_samples', 'restarts', 'vm_failures')) and
            not serial['metal']['bad'], '图形处理错误')
    pid = int(small(RUN / 'pid.txt').read_text())
    rows, protocol = receipts(RUN, pid, 'c6642e83ad386623b19ece1d4ee7c454a73d8240de32c6c87ea18e4b89cd4f66')
    samples, info = recording(RUN, pid)
    require(info['proof']['duration_us'] == 63940577 and info['proof']['samples'] == 257, '测试时段不符')
    tests = bench()
    swipes = verify_swipes(rows, samples, serial, trace, pid)
    for key in ('idle', 'load'):
        require(swipes[key]['samples'] == tests['dispatch'][key]['samples'] and
                swipes[key]['gestures'] == tests['dispatch'][key]['contacts'], 'HID 与应用滑动数不符')
    files = ('boot.log', 'console.log', 'metrics.json', 'frames.jsonl', 'scene.json', 'step.json', 'active-name.txt', 'pid.txt')
    return dict(gate=gate, sha256={name:digest(RUN / name) for name in files}, protocol=protocol, display=display,
                gpu=serial['gpu'], recording=info, bench=tests, swipes=swipes, replay=replay(rows, info))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    result = verify()
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if parser.parse_args().write:
        require(not RESULT.is_symlink(), '输出路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes() == data, '存档与复算结果不符')
    for key in ('idle', 'load'):
        item = result['swipes'][key]
        print(key, item['gestures'], item['samples'], item['over_12500_pct'], item['interval_us']['p99'])
    print(RESULT.name, digest(RESULT))

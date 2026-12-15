import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
PROCESS = runpy.run_path(str(HERE / 'verify-processes.py'))
UI = PROCESS['UI']
LOCAL, BUNDLE, ANALYZER = UI['LOCAL'], UI['BUNDLE'], UI['ANALYZER']
require, read, lines, digest, small = (UI[k] for k in ('require', 'read', 'lines', 'digest', 'small'))
RUN = LOCAL / 'gfx-hil/ui39-devices'
WORK = LOCAL / 'gfx-work'
RESULT = HERE / 'devices-results.json'
IMAGE_SHA = '44f7c3a6d252dc92266ea005e96c7f7e0dc25d88e5dfd1fe81214933906a47d9'
LEDGER_SHA = 'e754ad2748de0e9052ebe04e0fa1863a37250331d8a26b46c6b0dc282308c245'
RESUME_SHA = '39de72b2e42414b6e75e61d70a46228350ea0b09a2e42eda928f98b174aeb955'
PAGES = {
    5: 'inspect', 11: 'settings', 16: 'duration', 20: 'timed', 26: 'overlay', 31: 'compact', 35: 'default',
    42: 'hardware', 45: 'prime', 48: 'gpu', 51: 'memory', 54: 'thermal', 59: 'power', 65: 'diagnostics',
    68: 'display', 73: 'touch', 86: 'idle-drag', 99: 'load-ready', 103: 'load', 140: 'load-drag',
    141: 'load-finish', 146: 'processes', 149: 'filtered', 151: 'clear', 155: 'scope', 158: 'all',
    162: 'library', 165: 'replay', 167: 'extras', 170: 'compare', 173: 'pick', 176: 'compared', 180: 'data', 183: 'csv',
}
CONTROLS = {
    12: '录制时长', 14: '1 分钟', 17: '开始录制', 21: '开启悬浮窗', 24: '悬浮窗设置', 27: '精简帧率',
    29: '左下', 33: '恢复默认', 37: '关闭悬浮窗', 40: '硬件监测', 43: '核心 7', 46: 'GPU', 49: '内存',
    52: '温度', 57: '电池统计', 63: '显示与触控测试', 66: '屏幕测试', 69: '完成', 71: '触控测试',
    87: 'CPU 工作线程', 89: 'CPU 2 线程', 91: 'GPU 每批复制量', 93: 'GPU 8 MiB', 95: '负载时长',
    97: '15 秒', 100: '开始负载', 156: '所有进程', 168: '线程与对比', 171: '选择对照录制', 178: '导出数据', 181: '样本 CSV',
}


def requests(pid):
    ledger = RUN / 'requests.jsonl'
    require(digest(ledger) == LEDGER_SHA, '实测请求清单与读图时的清单不同')
    rows = dict(enumerate(lines(ledger), 1))
    require(len(rows) == 184, '请求数不符')
    marks = read(RUN / 'scene.json') | read(RUN / 'step.json')
    files, ax, shots = set(), {}, {}
    for seq, row in rows.items():
        args = row['argv']
        op = args[0]
        suffix = {'ax': 'json', 'screenshot': 'png'}.get(op, 'txt')
        require(row['seq'] == seq and row['file'] == f'{seq:03d}.{suffix}' and row['status'] == 'OK' and
                row['transport'] == ('usb' if seq <= 4 else 'tcp') and row['ms'] >= 0, f'请求元数据不符 {seq}')
        path = RUN / row['file']
        require(digest(path) == row['sha256'], f'回执 SHA-256 不符 {seq}')
        files.add(path.name)
        if op == 'screenshot':
            require(seq in PAGES and marks[PAGES[seq]] == path.name and args[1:3] == ['--scale', '2'],
                    f'截图索引或缩放不符 {seq}')
            shots[seq] = UI['screenshot'](path, False)['rgb_sha256']
        elif op == 'tap':
            x, y, ms = args[1:]
            require(path.read_text().strip() == f'tap ok x={x} y={y} hold_ms={ms}', f'点击回执不符 {seq}')
        elif op in ('window-start', 'window-end'):
            require(path.read_text().strip() == ' '.join(args), f'窗口回执不符 {seq}')
        elif op == 'ax':
            result = read(path)
            ax[seq] = result
            if args[1] in ('close', 'press'):
                UI['ax_reply'](row, path, pid, None)
                continue
            require(result['bundle'] == BUNDLE and result['pid'] == pid, f'AX 前台进程不符 {seq}')
            if args[1] == 'input':
                continue
            nodes = result['nodes']
            require(args[2:4] == ['--bundle', BUNDLE] and result['count'] == len(nodes) > 0, f'AX 节点不符 {seq}')
            if seq in CONTROLS:
                node, = nodes
                require(args[1] == 'find' and args[4:8] == ['--label', CONTROLS[seq], '--visible', 'true'] and
                        node['type'] == 'Button' and node['label'] == CONTROLS[seq], f'AX 控件不符 {seq}')
                PROCESS['tapped'](rows[seq + 1], node)
    require(files == {p.name for p in RUN.glob('[0-9][0-9][0-9].*')} and set(marks.values()) <= files and
            shots.keys() == PAGES.keys() and len(set(shots.values())) == len(shots), '存在遗漏或重复截图、未登记回执')
    require(ax.keys() == CONTROLS.keys() | {4, 6, 9, 102, 142, 148, 150, 160, 161, 163, 174, 184} and
            [seq for seq in ax if rows[seq]['argv'][1] == 'tree'] == [6, 142, 163, 174] and
            [seq for seq in ax if rows[seq]['argv'][1] == 'close'] == [102, 160, 184], 'AX 操作序列不符')
    require(rows[3]['argv'] == ['open-app', BUNDLE] and (RUN / '003.txt').read_text().strip() ==
            'opened via FBSSystemService(unlock): ' + BUNDLE, '监测应用启动回执不符')
    protocol = dict(requests_sha256=LEDGER_SHA, verified_replies=len(files), successful_requests=len(rows),
                    transports=dict(Counter(row['transport'] for row in rows.values())), ax_requests=len(ax),
                    verified_button_taps=len(CONTROLS), screenshot_count=len(shots), screenshots=PAGES,
                    visual_method='截图内容由本地人工读取，以固定清单逐份校验原图 SHA-256、尺寸和像素。')
    return rows, ax, protocol


def automation(rows, ax, trace, proof, path):
    gate = small(WORK / 'ui39-devices.gate.log').read_text()
    boot = small(RUN / 'boot.log').read_text()
    live = small(WORK / 'ui39-devices.live.log').read_text()
    require(live.endswith(boot) and boot.count(' USB ready') == boot.count('Booting ') == 1 and
            re.findall(r'^\S+ (\d{3}) usb ', boot, re.M) == ['001', '002', '003', '004'] and
            'capture failed AssertionError()' in gate and 'scene-devices.py' in gate and 'fastboot returned' in gate,
            '首次采集退出或本次启动记录不符')
    require(rows[4]['argv'][4:6] == ['--label', '开始录制'] and '--type' not in rows[4]['argv'] and
            [(n['type'], n['label'], n['visible']) for n in ax[4]['nodes']] ==
            [('Button', '开始录制', True), ('StaticText', '开始录制', False)], '首次匹配歧义不符')
    match, = ax[9]['nodes']
    require(rows[9]['argv'][4:8] == ['--type', 'Button', '--label', '开始录制'] and match['visible'] and
            match['enabled'] and match['frame'] == ax[4]['nodes'][0]['frame'] == ax[17]['nodes'][0]['frame'] and
            match['type'] == 'Button' and match['label'] == '开始录制' and
            any(n['type'] == 'Button' and n['visible'] and n['frame'] == match['frame'] and
                n['label'] == match['label'] for n in ax[6]['nodes']), '恢复后的按钮或前台不符')
    resume = WORK / 'devices39.resume.log'
    require(digest(resume) == RESUME_SHA, '恢复日志摘要不符')
    text = resume.read_text()
    headers = re.findall(r'^\d{3} tcp \[.*?\] \d+ OK', text, re.M)
    expected = [f"{i:03d} tcp {rows[i]['argv'][:2]} {rows[i]['ms']} OK" for i in range(8, 161)]
    require(headers == expected and text.rstrip().endswith('scene devices finished') and
            all(f'{key} {file}\n' in text for key, file in read(RUN / 'scene.json').items()) and
            f"display {trace['sha256']}\n" in text and f'bytes {path.stat().st_size}\n' in text and
            str(proof) in text and f"screen {path.with_suffix('.elishperf.screen.json').stat().st_size}\n" in text,
            '恢复日志与操作顺序、录制或追踪文件不匹配')
    return dict(first_script_completed=False, stopped_after=4, exit='AssertionError',
                matches=['visible Button', 'hidden StaticText'], inspection=[5, 7], same_boot=True,
                resumed_range=[8, 160], resume_log_sha256=RESUME_SHA, typed_button_matches=len(ax[9]['nodes']),
                resume_completed=True, replay_and_export_range=[161, 184],
                evidence='首次按标签返回两个结果后脚本退出。同一进程按 Button 查询返回一个结果。恢复日志截至 160。')


def monitor_checks(pid):
    results = []
    for seq in (7, 32, 60):
        status, payload = small(RUN / f'{seq:03d}.txt').read_text().splitlines()
        reply = json.loads(payload)
        health, hud = reply['health'], reply['hud']
        active = seq == 32
        options = hud['options']
        require(status == 'exit=0' and all(reply[k] for k in ('ok', 'capture', 'registered', 'progress')) and
                reply['registration'] == reply['container_error'] == 0 and health['pid'] == pid and
                health['bundle'] == BUNDLE and health['kernel'] and health['monitor'] and health['cpu_valid'] == 255 and
                health['gpu_valid'] == health['thermal_valid'] == 1 and health['io_return'] == health['thread_errno'] ==
                health['thread_list_errno'] == 0 and health['thread_info_count'] == health['pmu_thread_count'] > 0,
                f'监测服务或硬件采样状态异常 {seq}')
        require(reply['recording'] is active and hud['active'] is hud['enabled'] is active and
                not hud['pending'] and not hud['hidden'] and not hud['error'] and options['interval_ms'] == 500 and
                (hud['stage'], options['mode'], options['position']) ==
                (('submitted', 'fps', 'bottom_left') if active else ('off', 'dashboard', 'top_right')) and
                (not active or (hud['orientation'] == 1 and hud['display_id'] > 0 and hud['commit_id'] > 0)),
                f'悬浮窗、定时录制状态不符 {seq}')
        results.append(dict(request=seq, recording=active, hud_active=active, stage=hud['stage'], mode=options['mode'],
                            position=options['position'], interval_ms=options['interval_ms'],
                            pmu_threads=health['pmu_thread_count']))
    return results


def recording(pid):
    path, = RUN.glob('*.elishperf')
    small(path)
    before, resumed, after = [set(small(RUN / f'{seq:03d}.txt').read_text().splitlines()) for seq in (2, 8, 19)]
    require(before == resumed and after - resumed == {path.name} and not resumed - after and
            small(RUN / 'active-name.txt').read_text().strip() == path.name, '新增录制文件身份异常')
    proof = ANALYZER['verify'](path)
    raw = list(lines(path))
    session, footer = raw[0]['session'], raw[-1]
    samples = [row['sample'] for row in raw if row['record'] == 'sample']
    require(session['id'] == path.stem and raw[0]['device']['period_us'] == 250000 and
            proof['samples'] == len(samples) == 241 and proof['checkpoints'] == 51 and
            proof['lost_total'] == proof['breaks'] == 0 and 60_000_000 <= proof['duration_us'] < 60_250_000,
            '定时录制标识、时长或完整性不符')
    require(all(b['seq'] == a['seq'] + 1 and b['t_us'] - b['span_us'] == a['t_us'] < b['t_us']
                for a, b in zip(samples, samples[1:])) and
            all(not s.get('gap_us') and not s.get('screen_overrun') and not s['touch'].get('overrun') for s in samples),
            '录制时钟、序号或触控采样不连续')
    require(not samples[0].get('pid') and all(s['pid'] == pid and s['bundle'] == BUNDLE and s['hz'] == 120 and
            s['foreground_source'] == 'layout' and s['orientation'] == 1 and not s.get('app_frames') for s in samples[1:]),
            '录制前台或帧来源不符')
    _, groups = UI['touch_data'](samples)
    require(len(groups) == 17 and all(len(group) == 2 for group in groups), '录制期间触控操作不符')
    report = path.with_suffix('.elishperf.screen.json')
    measured = ANALYZER['analyze'](path, None, 0, None, None, pid=pid, source='screen', target_fps=120)
    require(json.loads(json.dumps(dict(recording=proof, **measured))) == read(report) and
            measured['selected_samples'] == 239 and measured['segments'] == 1 and
            measured['metrics']['cycles']['count'] == 220 and
            measured['cycles_missing'] == {'threads_changed': 13, 'pmu_incomplete': 6}, '屏幕报告或周期覆盖复算不符')
    keys = ['cpu_pct', 'app_cpu_pct', 'cycles', 'gpu_pct', 'gpu_mhz', 'temp_c'] + [f'cpu{i}_mhz' for i in range(8)]
    metrics = {k: {field: measured['metrics'][k][field] for field in ('count', 'mean', 'maximum')} for k in keys}
    info = dict(file_sha256=digest(path), file_bytes=path.stat().st_size, body=proof, timer_s=60,
                started_us=session['started_us'], ended_us=footer['ended_us'], injected_taps=len(groups),
                screen_report_sha256=digest(report), selected_screen_samples=measured['selected_samples'],
                screen_metrics=metrics, cycles_missing=measured['cycles_missing'],
                coverage='定时录制仅覆盖监测应用操作，含静止画面。触控和负载测试均在录制结束之后。')
    return path, {s['seq']: s for s in samples}, footer, info


def hardware(samples, started_us):
    hud = []
    for shot, seq, expected in [(26, 296, (36.9, 53)), (31, 308, (4.1, 50)), (35, 320, (4.1, 47))]:
        sample = samples[seq]
        durations = [dt for s in (samples[seq - 1], sample) for _, dt in s['screen_frames']]
        fps = round(len(durations) * 1e6 / sum(durations), 1)
        # Overlay.mm 允许在 500 ms 汇总周期内单独更新倒计时。
        clock = samples[seq + 1]
        remaining = 60 - (clock['t_us'] - started_us) // 1_000_000
        require((fps, remaining) == expected and clock['span_us'] < 450000 and
                60 - (sample['t_us'] - started_us) // 1_000_000 == remaining + 1, f'悬浮窗帧率或倒计时不符 {shot}')
        item = dict(screenshot=shot, sequences=[seq - 1, seq], screen_fps=fps, clock_sequence=seq + 1,
                    remaining_s=remaining)
        if shot != 31:
            values = [round(sample[k]) for k in ('cpu_pct', 'gpu_pct', 'temp_c')]
            require(values == ([18, 4, 68] if shot == 26 else [23, 1, 67]), '悬浮窗硬件读数不符')
            item.update(cpu_pct=values[0], gpu_pct=values[1], temp_c=values[2])
        hud.append(item)
    points = []
    for shot, seq, core, expected in [(42, 340, 0, (249.7, 3.5, 3.8)), (45, 348, 7, (250.9, 17.6, 4.0))]:
        sample = samples[seq]
        cpu = sample['cores'][core]
        values = round(sample['span_us'] / 1000, 1), round(sample['cpu_pct'], 1), round(cpu['pct'], 1)
        require(cpu['id'] == core and values == expected, 'CPU 页面与采样不符')
        points.append(dict(screenshot=shot, sequence=seq, core=core, interval_ms=values[0], system_pct=values[1],
                           core_pct=values[2], mhz=cpu['mhz'], cycles=cpu['cycles']))
    require(points[1]['mhz'] == 2841 and points[1]['cycles'] == 14165806, '核心 7 周期或频率不符')
    gpu, mem, temp = samples[356], samples[364], samples[372]
    require([round(s['span_us'] / 1000, 1) for s in (gpu, mem, temp)] == [255.3, 249.5, 255.7] and
            gpu['gpu_mhz'] == 670 and gpu['gpu_pct'] == 0 and round(mem['footprint_bytes'] / 2**20, 1) == 28.4 and
            round(100 * (1 - mem['free_bytes'] / mem['physical_bytes']), 1) == 66.9 and
            [round(v, 1) for v in temp['thermal_c']] == [66.6, 54.3], 'GPU、内存或温度页面与采样不符')
    require(any(s['battery_voltage_mv'] == 4391 and s['battery_current_ma'] == -5 and
                round(s['battery_power_mw'] / 1000, 3) == -0.022 and round(s['battery_temp_c'], 1) == 31.8
                for seq, s in samples.items() if seq > 372), '电池页未找到对应读数')
    return dict(hud=hud, cpu=points, gpu=dict(screenshot=48, sequence=356, mhz=670, system_pct=0.0,
                app_execution_samples_available=False), memory=dict(screenshot=51, sequence=364, system_pct=66.9,
                footprint_mib=28.4), thermal=dict(screenshot=54, sequence=372, sensors_c=[66.6, 54.3]),
                power=dict(screenshot=59, voltage_mv=4391, current_ma=-5, net_w=-0.022, temperature_c=31.8),
                method='按读数匹配样本。悬浮窗按两个相邻样本的屏幕间隔复算，下一次采样单独更新倒计时。')


def pixels(seq, box):
    with Image.open(RUN / f'{seq:03d}.png') as image:
        return np.asarray(image.crop(box).convert('RGB'))


def search(rows, ax):
    for seq, term in [(148, 'ElishPerformance'), (150, '')]:
        reply = ax[seq]
        require(rows[seq]['argv'] == ['ax', 'input', term, '--bundle', BUNDLE, '--type', 'SearchField',
                '--editing', 'true'] and reply['action'] == 'input' and reply['verified'] and reply['dispatched'] and
                reply['ref'] == ax[148]['ref'] and reply['ref'], f'搜索输入或清空未读回 {seq}')
    # 菜单展开时底部文字变暗，比较字形中仍然明亮的像素位置。
    original, menu, selected = [pixels(seq, (634, 1217, 751, 1253))[:, :, 1] > 180 for seq in (146, 155, 158)]
    require(rows[154]['argv'] == ['tap', '1395', '2478', '93'] and menu.any() and
            original[menu].all() and not selected[menu].all() and (selected & ~original).any(),
            '筛选菜单切换与底部标签不符')
    require(not np.array_equal(pixels(149, (78, 901, 207, 935)), pixels(151, (78, 901, 207, 935))),
            '搜索文本区域未变化')
    return dict(verified_input=148, verified_clear=150, same_search_field=True, all_processes_button=156,
                scope_tap=157, visual_counts=dict(initial_146=18, filtered_149=1, cleared_151=19, all_158=308),
                method='输入与清空由同一 SearchField 读回。列表数量按截图读取，筛选范围由按钮位置和标签变化核实。')


def replay(rows, ax, path, samples, footer, recording_info):
    require(rows[161]['argv'] == ['ax', 'press', '--bundle', BUNDLE, '--type', 'Button', '--label', '录制记录'] and
            rows[184]['argv'] == ['ax', 'close'], '回看或结束操作不符')
    updated = datetime.fromisoformat(footer['ended_utc']).astimezone(timezone(timedelta(hours=8)))
    stamp = updated.strftime('本机服务，更新于 %Y年%m月%d日 %H:%M:%S')
    candidate, = [n for n in ax[163]['nodes'] if n['type'] == 'Button' and n['label'].startswith(stamp) and
                  f'{path.stat().st_size / 1024:.1f} KiB' in n['label']]
    # 录制行的 AX 可见标记为 false，按坐标、文件时间、大小及回看统计交叉核实。
    x, y, w, h = candidate['frame']
    px, py = map(int, rows[164]['argv'][1:3])
    require(candidate['enabled'] and not candidate['visible'] and x <= px / 2 < x + w and y <= py / 2 < y + h,
            '回看录制行不符')
    choices = ax[174]['nodes']
    require(any(n['visible'] and n['type'] == 'Header' and n['label'] == '选择本地录制' for n in choices),
            '对照录制面板缺失')
    first = min((n for n in choices if n['visible'] and n['type'] == 'Scrollable'), key=lambda n: n['frame'][1])
    PROCESS['tapped'](rows[175], first)
    report = ANALYZER['analyze'](path, None, 0, None, None, source='primary')
    with path.open('rb') as stream:
        next(stream)
        windows = ANALYZER['sample_windows'](stream, recording_info['started_us'], 'primary')
        valid = sum(any(boundary <= t - dt < t <= sample['t_us'] for pairs, boundary, _, _ in sources.values()
                        for t, dt in pairs) for _, sample, sources, _ in windows)
    frames = report['frames']['screen']
    fields = ['fps', 'intervals', 'slow_frames', 'missed_refreshes', 'recovery_intervals']
    require(report['selected_samples'] == 241 and report['segments'] == 3 and valid == 125 and
            [frames[k] for k in fields] == [13.465, 797, 288, 6306, 43], '截图 165 回看数字复算不符')
    groups = [s.get('threads', []) for s in samples.values() if s.get('pid')]
    require(all(len(group) == len({t['tid'] for t in group}) for group in groups), '单个样本内出现重复线程')
    threads = [t for group in groups for t in group]
    count = len({t['tid'] for t in threads})
    cpu_us = sum(t.get('cpu_us', 0) for t in threads)
    cycles = sum(t.get('cycles', 0) for t in threads)
    require(count == 24 and cpu_us == 5565012 and cycles == 13220889863 and
            all(sum(any(k in t for t in group) for group in groups) == 239 for k in ('cpu_us', 'cycles')),
            '截图 176 当前录制的线程统计复算不符')
    return dict(replay_screenshot=165, primary_samples=report['selected_samples'], segments=report['segments'],
                valid_fps_samples=valid, screen={k: frames[k] for k in fields}, library_row_ax_visible=False,
                comparison=dict(screenshot=176, current_threads=count, current_thread_samples=239,
                                current_thread_cpu_us=cpu_us, current_thread_cycles=cycles,
                                scope='核实对照选择与当前录制的线程合计。线程合计按各线程可用字段累加，进程周期仅覆盖 220 个完整样本。'),
                export=dict(menu=180, sample_csv_button=181, tap=182, system_save_panel=183, saved_file_verified=False,
                            scope='截图显示样本 CSV 菜单和系统存储面板。面板之后仅有 AX 关闭回执。'))


def load_test(nodes):
    values = {n['label']: n['value'] for n in nodes if n['visible'] and n['type'] == 'Button' and n['value']}
    require(values == {'CPU 工作线程': 'CPU 2 线程', '每线程目标占空比': '占空比 50%', 'GPU 每批复制量': 'GPU 8 MiB',
                       '负载时长': '15 秒'} and any(n['visible'] and n['enabled'] and n['type'] == 'Button' and
                       n['label'] == '开始负载' for n in nodes), '负载配置或完成后按钮状态不符')
    labels = [n['label'] for n in nodes if n['visible'] and n['type'] == 'StaticText']
    require('CPU 每 20 ms 按占空比计算 SHA-256，每次 64 KiB。GPU 使用 Metal 复制，每秒目标 60 批，最多一批在途。' in labels,
            '本次负载单位或在途批数不符')
    summary, = [s for s in labels if s.startswith('已到设定时长')]
    matched = re.fullmatch(r'已到设定时长 · CPU (\d+) 次 · GPU (\d+) 批 · 跳过 (\d+) 批', summary)
    require(matched, '缺少定时负载结果')
    cpu, gpu, skipped = map(int, matched.groups())
    require((cpu, gpu, skipped) == (67814, 458, 440), '负载结果与截图 141 不符')
    start = labels.index('当前触点')
    require(labels[start:start+12] == ['当前触点', '0 指', '峰值 1 指 · 984 个样本', '平均事件间隔', '8.58 ms',
            '最长 17.69 ms', '平均派发延时', '5.29 ms', '最长 10.36 ms', '长空档 ≥ 25 ms', '0 次', '含合并样本 0 次'],
            '触控累计读数与截图 141 不符')
    require(any(' '.join(s.split()) == '全机 CPU 29.0% GPU 0.2% 芯片 74.8 °C' for s in labels), '完成后硬件读数不符')
    strip = (16, 84, 785, 169)
    require(np.array_equal(pixels(86, strip), pixels(99, strip)) and np.array_equal(pixels(99, strip), pixels(103, strip))
            and np.array_equal(pixels(140, strip), pixels(141, strip)), '触控统计区与截图中的起止状态不符')
    before = dict(samples=264, interval_mean_ms=8.52, interval_max_ms=16.25, dispatch_mean_ms=5.07, dispatch_max_ms=9.54)
    final = dict(samples=984, interval_mean_ms=8.58, interval_max_ms=17.69, dispatch_mean_ms=5.29, dispatch_max_ms=10.36)
    return dict(display=dict(screenshot=68, callback_hz=120.0, last_second_mean_ms=8.33,
                             scope='屏幕测试页刷新回调的单次读数。'),
                touch=dict(before_086=before, cumulative_142=final, added_samples=final['samples']-before['samples'],
                           peak_contacts=1, gaps_ge_25ms=0, coalesced_events=0,
                           scope='系统注入单指滑动，最终平均值包含空闲阶段。未取得逐触点导出，无法据此判断硬件丢触。'),
                duration_s=15, cpu_threads=2, target_duty_pct=50, duty_period_ms=20, sha256_kib=64,
                gpu_mib_per_batch=8, gpu_target_batches_s=60, gpu_max_inflight=1, finished_by_timer=True,
                cpu_blocks=cpu, gpu_completed=gpu, gpu_skipped=skipped, accounted_batches=gpu+skipped,
                nominal_batches=15*60, copied_mib=gpu*8, batches_per_configured_s=round(gpu/15, 3),
                mib_per_configured_s=round(gpu*8/15, 3),
                snapshots=[dict(request=99, cpu_pct=29.0, gpu_pct=4.0, chip_c=70.1),
                           dict(request=103, cpu_pct=20.9, gpu_pct=1.3, chip_c=67.4, remaining_s=13,
                                displayed_cpu_blocks_s=3576, displayed_mib_s=208.7),
                           dict(request=140, cpu_pct=24.4, gpu_pct=6.9, chip_c=77.1, remaining_s=5,
                                displayed_cpu_blocks_s=4911, displayed_mib_s=262.7),
                           dict(request=141, cpu_pct=16.8, gpu_pct=0.0, chip_c=73.2),
                           dict(request=142, cpu_pct=29.0, gpu_pct=0.2, chip_c=74.8)],
                scope='百分比和温度为各次界面读数。吞吐量按设定 15 秒折算，跳过原因和实际 GPU 耗时无法拆分。')


def swipe(row):
    _, x, y, u, v, duration = row['argv']
    prefix = f'swipe ok ({x},{y})->({u},{v}) dur_ms={duration} '
    match = re.fullmatch(re.escape(prefix) + r'steps=(\d+) planned=(\d+) start_us=(\d+) end_us=(\d+) worst_us=(\d+)',
                         small(RUN / row['file']).read_text().strip())
    require(match, f"滑动回执异常 {row['seq']}")
    steps, planned, start, end, worst = map(int, match.groups())
    require(steps == planned == round(int(duration)*120/1000) and start < end and worst > 0, '滑动步数或时间异常')
    return steps, start, end


def drag_windows(rows, serial, trace, console, ended_us):
    swaps = runpy.run_path(str(UI['ROOT'] / 'scripts/bangdream-offline.py'))['swap_pattern']
    stamps = [tuple(map(int, m.groups())) for m in swaps.finditer(console)]
    require(len(stamps) == console.count('[c3-swap-us]') == serial['swaps']['retired'] and
            all(b[0] == a[0]+1 and b[3] > a[3] for a, b in zip(stamps, stamps[1:])) and
            '[c3-swap-unmatched]' not in console and '[c3-swap-cancel]' not in console, '显示时间记录缺失或序号中断')
    windows = serial['windows']
    require(len(windows) == 16 and ended_us < windows[0]['start_us'] and
            all(a['end_us'] < b['start_us'] for a, b in zip(windows, windows[1:])), '录制和滑动测试时间范围不符')
    result = dict(clock='CLOCK_UPTIME_RAW', recording_end_to_idle_us=windows[0]['start_us']-ended_us,
                  recording_end_to_load_window_us=windows[4]['start_us']-ended_us,
                  method='按各滑动的完整内核窗口独立计算，跨窗口不连帧。done 为显示提交完成时间，retire 来自内核窗口。Metal 统计使用合成命令 t3。三者均无法确认屏幕像素变化。')
    for key, subset, first, duration in [('idle', windows[:4], 75, 530), ('load', windows[4:], 105, 480)]:
        gaps, commands, moves, gestures = [], [], 0, []
        for i, window in enumerate(subset):
            name = f'{key}{i}'
            seq = first + 3*i
            coords = ['465', '1530', '1040', '800']
            if i % 2:
                coords = coords[2:] + coords[:2]
            require(window['name'] == name and window['hz'] == 120 and
                    rows[seq-1]['argv'] == ['window-start', name] and rows[seq+1]['argv'] == ['window-end', name] and
                    rows[seq]['argv'] == ['swipe', *coords, str(duration)], f'滑动窗口或方向不符 {name}')
            steps, start, end = swipe(rows[seq])
            moves += steps
            left, right = window['start_us'], window['end_us']
            done = [item[3] for item in stamps if left <= item[3] < right]
            require(left < start < end < right and len(done) == window['retires'] == window['intervals']+1,
                    f'显示窗口时钟或次数不符 {name}')
            gaps.extend(b - a for a, b in zip(done, done[1:]))
            frames = trace[(trace.t3 >= left) & (trace.t3 < right)]
            require(len(frames) > 0 and len(np.unique(frames.a)) == len(frames) and
                    np.all((frames.c == 1600) & (frames.d == 2560) & (frames.tid == 0)), f'合成命令或方向异常 {name}')
            commands.extend((frames.t3 - frames.t1).tolist())
            gestures.append(dict(request=seq, name=name, start_us=left, end_us=right, retires=len(done),
                                 missed_refreshes=window['missed_refreshes'], metal_completions=len(frames)))
        result[key] = dict(gestures=gestures, swipe_ms=duration, injected_moves=moves,
                           retires=sum(w['retires'] for w in subset), intervals=len(gaps),
                           missed_refreshes=sum(w['missed_refreshes'] for w in subset),
                           on_time=sum(w['on_time'] for w in subset), longest_retire_us=max(w['longest_us'] for w in subset),
                           swap_done_fps=round(len(gaps)*1e6/sum(gaps), 3), swap_done_interval_us=PROCESS['distribution'](gaps),
                           metal_commit_to_completed_us=PROCESS['distribution'](commands))
    require(rows[166]['argv'] == ['swipe', '155', '1960', '155', '640', '590'] and
            swipe(rows[166])[1] > windows[-1]['end_us'], '回看滑动与触控测试的顺序不符')
    return result


def verify():
    gate = PROCESS['verify_gate']('gfx-scene39', RUN, IMAGE_SHA)
    gate = {k: gate[k] for k in ('image', 'image_sha256', 'image_bytes', 'image_rehashed', 'signatures', 'kernel',
            'kernel_sha256', 'tier', 'phase', 'pregate', 'stage3', 'steps', 'build_checks', 'invariant_checks',
            'patches', 'inputs', 'receipts', 'gate_log_sha256', 'watchdog_s', 'elapsed_s')}
    serial = UI['serial_metrics'](RUN)
    trace, trace_info = UI['gpu_trace'](RUN)
    console = small(RUN / 'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console and console.index('[elish-ram] watchdog=1 ') <
            console.index('[c3-window]') < console.index('[c3-gui] watchdog deadline reached'), '运行时看门狗记录不符')
    gate.update(fastboot_identity_verified_before_and_after=True,
                watchdog_deadline_line=console[:console.index('[c3-gui] watchdog deadline reached')].count('\n')+1)
    require(serial['metal']['bad'] == serial['metal']['inflight'] == serial['gpu']['faults'] ==
            serial['gpu']['smmu_fault_samples'] == serial['gpu']['restarts'] == serial['gpu']['vm_failures'] ==
            serial['scanout']['gpu_failures'] == serial['scanout']['cpu_failures'] == serial['swaps']['rejected'] == 0 and
            serial['swaps']['accepted'] == serial['swaps']['retired'], '图形故障或未完成的显示请求')
    graphics = {k: serial[k] for k in ('gpu', 'scanout', 'retirement_paths')}
    graphics.update(metal={k: serial['metal'][k] for k in ('bad', 'inflight', 'calls')},
                    swaps={k: serial['swaps'][k] for k in ('accepted', 'retired', 'rejected', 'copied')},
                    display_trace=dict(trace_info, completion_status=4))
    pid = int(small(RUN / 'pid.txt').read_text())
    rows, ax, protocol = requests(pid)
    path, samples, footer, info = recording(pid)
    protocol['automation'] = automation(rows, ax, trace_info, info['body'], path)
    evidence = {file: digest(RUN / file) for file in ('console.log', 'boot.log', 'metrics.json', 'frames.jsonl',
                                                      'scene.json', 'step.json')}
    evidence['ui39-devices.live.log'] = digest(WORK / 'ui39-devices.live.log')
    return dict(run=RUN.name, gate=gate, sha256=evidence, protocol=protocol, monitor_checks=monitor_checks(pid),
                recording=info, hardware=hardware(samples, info['started_us']), load=load_test(ax[142]['nodes']),
                windows=drag_windows(rows, serial, trace, console, info['ended_us']), graphics=graphics,
                search=search(rows, ax), replay=replay(rows, ax, path, samples, footer, info))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true', help='重新生成 devices-results.json')
    args = parser.parse_args()
    result = verify()
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    if args.write:
        require(not RESULT.is_symlink() and (not RESULT.exists() or RESULT.stat().st_nlink == 1), '结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes() == data, '脱敏存档与本次复算不一致')
    print('ui39-devices 离线复核一致。首次脚本在 004 退出，008 至 160 恢复，161 至 184 核查回看和导出面板。')
    print('回执', result['protocol']['verified_replies'], '份，录制', result['recording']['body']['samples'],
          '个样本，录制结束后执行负载。GPU 完成', result['load']['gpu_completed'], '批，跳过', result['load']['gpu_skipped'], '批。')
    print(RESULT.name, digest(RESULT))


if __name__ == '__main__':
    main()

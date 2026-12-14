import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import statistics
import sys
import tomllib

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'scripts/elish-performance-app/analyze.py').is_file())
LOCAL = ROOT / '.local'
APP = ROOT / 'scripts/elish-performance-app'
BUNDLE = 'local.elish.Performance'
HISTORY = '/private/var/db/elish-performance'
RUNS = {'ui24-base': 'gfx-window24', 'ui26-glass': 'gfx-glass26', 'ui27-glass': 'gfx-glass27'}
GATE_STEPS = ['status_age', 'status_gate', 'verify_invariants', 'stage3', 'check_docs', 'validate_dag', 'test_gates']
PAGES = ('portrait', 'portraitthread', 'landscape', 'widethread')
SHOTS = {
    'ui24-base': [10, 14, 18, 33, 37, 41],
    'ui26-glass': [10, 14, 18, 33, 36, 37, 41, 45, 60, 62, 65, 68, 72, 76, 91, 94, 95, 99, 103, 118, 124],
    'ui27-glass': [10, 14, 18, 33, 36, 37, 41, 45, 60, 62, 65, 67, 70, 73, 76, 79, 83, 87, 102, 105, 106,
                   110, 114, 129, 135, 138],
}
FIELDS = ('cpu_pct', 'app_cpu_pct', 'gpu_pct', 'gpu_mhz', 'rss_mb', 'collector_peak_bytes',
          'physical_bytes', 'free_bytes', 'wired_bytes', 'battery_pct', 'battery_voltage_mv',
          'battery_power_mw', 'battery_temp_c', 'cycles', 'collector_us')
sys.path.insert(0, str(APP))
ANALYZER = runpy.run_path(str(APP / 'analyze.py'))
sys.path.pop(0)
METRICS = runpy.run_path(str(ROOT / 'scripts/elish-run-metrics.py'))
RECORD = runpy.run_path(str(ROOT / 'drivers/AdrenoMetal/bridge/frame-window.py'))['record']


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def small(path):
    require(path.resolve() == path and path.is_relative_to(ROOT) and path.is_file() and
            path.stat().st_size <= 8 * 1024 * 1024, f'文件路径或大小超出离线范围 {path.name}')
    return path


def digest(path):
    with small(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(small(path).read_bytes())


def lines(path):
    with small(path).open('rb') as stream:
        yield from map(json.loads, stream)


def gate_evidence(name, tag, boot):
    folder = LOCAL / 'images' / tag
    manifest = tag + '.manifest.json'
    files = [manifest, 'build-receipt.json', 'invariants-receipt.json', 'report.json', 'release-recipe.toml',
             name + '/pregate.json', name + '/status.json']
    hashes = {file: digest(folder / file) for file in files}
    meta, build, invariants, report = (read(folder / file) for file in files[:4])
    gate, status = (read(folder / file) for file in files[-2:])
    recipe = tomllib.loads((folder / 'release-recipe.toml').read_text())
    target = report['target']
    candidate = gate['artifacts']['candidate']
    require(re.fullmatch('[0-9a-f]{64}', candidate) and candidate == meta['image_sha256'] == build['image_sha256']
            == target['image_sha256'] == invariants['candidate_sha256'], '候选镜像摘要不一致')
    require(meta['tag'] == tag and meta['image'] == target['image'] == tag + '-debug-hil.img'
            and meta['watchdog_image_suffix'] is True and meta['image_bytes'] == target['image_bytes'], '临时镜像身份不一致')
    require(gate['artifacts']['baseline'] == build['baseline_sha256'] == invariants['baseline_sha256']
            == meta['baseline_sha256'], '基线摘要不一致')
    require(hashes['release-recipe.toml'] == gate['artifacts']['recipe'] == build['recipe_sha256']
            == invariants['recipe_sha256'] == report['recipe_sha256'], '构建配置摘要不一致')
    require(gate['status_sha256'] == hashes[name + '/status.json'] and gate['status_ts'] == status['ts']
            and status['device']['serial'] == '551038f4' and status['device']['mac_fb'] == 'fastboot', '预检状态不一致')
    require(gate['tier'] == 'tier_2' and gate['phase'] == 'pre_review' and
            gate['status'] == gate['pregate_status'] == gate['stage3_status'] == 'PASS', '启动机器门禁未通过')
    require([r['step'] for r in gate['checks']] == GATE_STEPS and
            all(r['status'] == 'PASS' and r['returncode'] == 0 for r in gate['checks']), '门禁步骤缺失')
    for receipt in (report, invariants):
        require(receipt['verdict'] == 'PASS' and receipt['blocks'] == 0 and receipt['checks'] and
                all(row['verdict'] == 'PASS' for row in receipt['checks']), '构建检查未全部通过')
    inputs = {key: item['sha256'] for key, item in recipe['input'].items()}
    require(inputs == dict(meta['inputs'], baseline=meta['baseline_sha256']), '构建输入清单不一致')
    patches = {}
    require(build['components'].keys() == recipe['component'].keys(), '组件不完整')
    for component, info in build['components'].items():
        require(info['sha256'] == target['artifacts'][component], '组件哈希与读回不一致')
        for section in ('scripts', 'patches'):
            refs = info[section]
            require([r['id'] for r in refs] == recipe['component'][component].get(section, []), '组件依赖不一致')
            for ref in refs:
                require(inputs[ref['id']] == ref['sha256'], '依赖摘要不一致')
                if section == 'patches':
                    patches[ref['id']] = ref['sha256']
    require(invariants['partial_patches_allowed'] is False and invariants['verified_patch_sha256'] == patches and
            len(patches) == gate['verified_patch_count'] == gate['closed_inventory_count'] ==
            invariants['verified_patch_count'] == invariants['closed_inventory_count'] == 53, '补丁清单不完整')
    require(meta['kernel_sha256'] == build['kernel_sha256'] == target['artifacts']['EFI/UniXNU/Payloads/kernel.macho'],
            '内核不匹配')
    monitor = meta['monitor']['sha256']
    require(all(inputs['.local/scene-app/' + key] == value for key, value in monitor.items()), '监测程序输入不匹配')
    config = meta['boot_configuration']
    require(config == target['boot_configuration'] and config['boot']['default'] == 'xnu', '默认启动配置不匹配')
    entry, = [row for row in config['entry'] if row['id'] == 'xnu']
    watchdog = recipe['boot_args']['variant']['-debug-hil.img']['elish-gui-probe-seconds']
    require(meta['args'] == entry['args'].split() and watchdog == 'elish-gui-probe-seconds=480' and
            [arg for arg in meta['args'] if arg.startswith('elish-gui-probe-seconds=')] == [watchdog] and
            {'vsync=120', 'dpu-scanout=2'} <= set(meta['args']), '看门狗或刷新参数不一致')
    log = LOCAL / 'gfx-work' / (name + '.gate.log')
    text = small(log).read_text(errors='replace')
    require('ELISH_GATE PASS' in text and 'PREGATE_STATUS=PASS tier=tier_2 phase=pre_review' in text, '门禁日志缺失')
    if name == 'ui24-base':
        require('ValueError: 指定范围内没有样本' in text and 'capture failed CalledProcessError' in text, '缺少应用帧分析失败记录')
        outcome = 'app_source_empty'
    elif name == 'ui27-glass':
        require('capture failed AssertionError' in text and "assert items['count']==1" in text, '缺少回看查询失败记录')
        outcome = 'recording_identifier_no_match'
    else:
        require('UI recording validated' in text, '缺少采集成功记录')
        outcome = 'completed'
    boot_lines = boot.splitlines()
    device = 'fastboot 551038f4 product: elish'
    identifier = "['18d1:d00d']"
    require(boot.count(device) == boot.count(identifier) == 2 and boot_lines[0].endswith(device)
            and boot_lines[1].endswith(identifier) and boot_lines[-3].endswith(device)
            and boot_lines[-2].endswith(identifier), '启动前后 fastboot 身份不一致')
    require(boot_lines[2].endswith(f"/{tag}/{meta['image']} {candidate}") and
            f"Sending 'boot.img' ({meta['image_bytes']//1024} KB)" in boot_lines[3] and 'OKAY' in boot_lines[3]
            and re.fullmatch(r'Booting\s+OKAY .*', boot_lines[4]) and boot.count(' USB ready') == 1, '启动记录不匹配')
    returned = re.fullmatch(r'(\d\d:\d\d:\d\d) returned (\d+\.\d+)', boot_lines[-1])
    require(returned and returned[1] == boot_lines[-3][:8] and float(returned[2]) > 480, '恢复时间不足')
    return dict(image=meta['image'], candidate_sha256=candidate, image_digest_source='archived_receipts_and_boot_log',
                image_rehashed=False, kernel=meta['kernel_tag'], kernel_sha256=meta['kernel_sha256'],
                app_sha256=monitor['ElishPerformance.app/ElishPerformance'], service_sha256=monitor['elish-performanced'],
                head=gate['git_head'], tier=gate['tier'], phase=gate['phase'], status=gate['pregate_status'],
                stage3=gate['stage3_status'], gate_steps=GATE_STEPS, patches=len(patches), stage1_checks=len(report['checks']),
                invariant_checks=len(invariants['checks']), inputs=len(inputs), receipts=hashes, gate_log_sha256=digest(log),
                capture_outcome=outcome, watchdog_s=480, before=boot_lines[0][:8], returned=returned[1],
                elapsed_s=float(returned[2]), fastboot='551038f4 elish 18d1:d00d')


def serial_metrics(folder):
    console = small(folder / 'console.log')
    text = console.read_text(errors='replace')
    require(text.count('[c3-gui] watchdog deadline reached') == 1 and
            text.rfind('[c3-window]') < text.index('[c3-gui] watchdog deadline reached'), '看门狗到期记录无效')
    result = METRICS['measure'](console.relative_to(ROOT), text)
    result['budget_violations'] = METRICS['check_budgets'](result, ['gpu_faults=0'])
    require(result == read(folder / 'metrics.json') and not result['errors'] and not result['budget_violations'],
            '串口重算与原始指标不一致')
    require(result['swaps']['t'] == 480 and result['scanout']['hz'] == 120, '串口显示参数不匹配')
    return result


def gpu_trace(folder):
    receipt = read(folder / 'frames.jsonl')
    path = small(folder / 'display.trace')
    require(receipt['name'] == 'display' and receipt['sha256'] == digest(path) and
            receipt['bytes'] == path.stat().st_size and path.stat().st_size % RECORD.itemsize == 0, '显示追踪校验失败')
    data = np.fromfile(path, dtype=RECORD).view(np.recarray)
    header, = data[data.type == 0]
    require(header.d == 2 and RECORD.itemsize == 72 and
            np.all((data.type == 1) | (data.idx == np.arange(len(data)))), '显示追踪序号或版本错误')
    frames = data[data.type == 23]
    require(len(frames) and np.all(frames.cpu1 == 4) and np.all(frames.t0 <= frames.t1)
            and np.all(frames.t1 <= frames.t3), '合成命令状态或时间错误')
    return frames, dict(sha256=receipt['sha256'], records=len(data), metal_completions=len(frames))


def record_data(folder):
    name = folder.name
    recording, = folder.glob('*.elishperf')
    require(re.fullmatch(r'[A-F0-9-]{36}\.elishperf', recording.name) and
            small(folder / 'active-name.txt').read_text().strip() == recording.name, '录制名称不一致')
    proof = ANALYZER['verify'](small(recording))
    require(proof['lost_total'] == proof['breaks'] == 0, '录制存在缺失')
    pid = int(small(folder / 'pid.txt').read_text())
    records = lines(recording)
    session = next(records)['session']
    require(session['id'] == recording.stem, '录制会话不匹配')
    samples = [r['sample'] for r in records if r['record'] == 'sample']
    require(len(samples) == proof['samples'] and all(b['seq'] == a['seq'] + 1 and b['t_us'] > a['t_us']
            for a, b in zip(samples, samples[1:])), '采样序号或时钟不连续')
    foreground = [s for s in samples if s.get('bundle') == BUNDLE and s.get('pid') == pid]
    require(foreground and all(s['foreground_source'] == 'layout' and s['hz'] == 120 and not s.get('screen_overrun')
            and not s.get('app_frames') and s.get('fps_source') in ('screen', None) for s in foreground), '前台来源不匹配')
    require(all(not s.get('gap_us') and 'touch' in s and not s['touch'].get('overrun') for s in samples), '触控采样缺失')
    report = recording.with_suffix('.elishperf.screen.json')
    if name == 'ui24-base':
        require(small(recording.with_suffix('.elishperf.app.json')).stat().st_size == 0, 'UI24 应用分析状态变化')
        report = LOCAL / 'gfx-work/ui24-base.screen.json'
    measured = ANALYZER['analyze'](recording, None, 0, None, None, pid=pid, source='screen', target_fps=120)
    require(json.loads(json.dumps(dict(recording=proof, **measured))) == read(report), '屏幕分析重算不一致')
    require(set(measured['samples']) == {BUNDLE} and measured['segments'] == 2 and
            measured['selected_samples'] == sum('screen_frames' in s for s in foreground), '屏幕采样范围不一致')
    timing = dict(recording=recording.name, sha256=digest(recording), started_utc=session['started_utc'],
                  proof=proof, pid=pid, foreground_samples=len(foreground), screen_samples=measured['selected_samples'],
                  screen_report=str(report.relative_to(ROOT)), screen_report_sha256=digest(report),
                  app_frame_pairs=sum(len(s.get('app_frames', [])) for s in foreground))
    return timing, samples, foreground


def hardware(samples):
    summary = {}
    for key in FIELDS:
        values = [s[key] for s in samples if key in s]
        require(all(type(v) in (int, float) and math.isfinite(v) for v in values), '无效硬件读数 ' + key)
        summary[key] = None if not values else dict(count=len(values), minimum=min(values), maximum=max(values),
                                                    mean=round(statistics.fmean(values), 3), median=statistics.median(values))
    for sample in samples:
        require(0 <= sample['gpu_pct'] <= 100 and sample['gpu_mhz'] > 0 and sample['rss_mb'] > 0, 'GPU 或内存读数无效')
        if 'physical_bytes' in sample:
            total, free, wired = (sample[k] for k in ('physical_bytes', 'free_bytes', 'wired_bytes'))
            require(total > 0 and 0 <= free <= total and 0 <= wired <= total-free, '系统内存计数不一致')
    return summary


def touch_data(samples):
    states = [s['touch'] for s in samples]
    totals = {k: states[-1][k]-v for k, v in states[0].items() if type(v) is int and k != 'active'}
    events = [e for state in states for e in state.get('changes', [])]
    require(all(e['source'] == 'injected' and 'irq_to_hid_us' not in e for e in events), '触摸来源异常')
    require(all(a['t_us'] < b['t_us'] for a, b in zip(events, events[1:])), '触控时间异常')
    require(totals['reports'] == totals['sequence'] == totals['injected_reports'] == len(events), 'HID 报告数量不匹配')
    require(all(totals[k] == 0 for k in ('irq', 'overflows', 'hid_errors', 'forced_releases', 'signal_read_errors'))
            and totals['read_errors'] == totals['idle_read_errors'], 'HID 异常或存在其他输入')
    groups = []
    active = []
    for event in events:
        if not active:
            require(event['began'] == event['active'] != 0, '缺少触摸起点')
        else:
            require(event['began'] == 0 and event['active'] in (0, active[0]['active']), '触点状态不连续')
        active.append(event)
        if not event['active']:
            groups.append(active)
            active = []
    require(not active, '缺少抬起')
    return totals, groups


def screenshot(path, landscape):
    with Image.open(path) as image:
        require(image.format == 'PNG' and image.size == (800, 1280), '截图尺寸不匹配')
        image.verify()
    with Image.open(path) as image:
        pixels = image.convert('RGB')
        if landscape:
            pixels = pixels.transpose(Image.Transpose.ROTATE_90)
        luma = np.asarray(pixels.convert('L'))
        require(np.ptp(luma) > 100 and np.std(luma) > 5, '截图内容不足')
        return dict(sha256=digest(path), rotate_ccw=90 if landscape else 0,
                    rgb_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(), size=list(pixels.size))


def ax_reply(row, path, pid, recording):
    words = row['argv']
    result = read(path)
    if words[1] == 'close':
        require(result['automation'] is False, 'AX 会话状态不一致')
        return None
    require(words[2:4] == ['--bundle', BUNDLE] and result['bundle'] == BUNDLE and result['pid'] == pid,
            'AX 前台身份不一致')
    item = dict(seq=row['seq'], action=words[1])
    if words[1] == 'press':
        require(words[4:7] == ['--type', 'Button', '--label'] and result['action'] == 'press' and
                result['dispatched'] is True, 'AX 按钮未派发')
        return dict(item, label=words[7], dispatched=True)
    require(words[1] == 'find' and result['count'] == len(result['nodes']), 'AX 结果数量异常')
    if words[4] == '--identifier':
        require(row['seq'] == 139 and path.parent.name == 'ui27-glass' and
                words[5] == 'recording.service.' + Path(recording).stem and result['nodes'] == [], '回看查询不符')
        return dict(item, current_recording_identifier=True, count=0, detail_view_verified=False)
    require(words[4:6] == ['--type', 'Button'] and result['nodes'], '按钮查询结果为空')
    if '--label' in words:
        node, = result['nodes']
        require(node['visible'] and node['enabled'] and node['label'] == words[7], '录制状态未确认')
        item['label'] = words[7]
    return dict(item, count=len(result['nodes']))


def requests(folder, boot, timing, groups):
    rows = list(lines(folder / 'requests.jsonl'))
    name = folder.name
    require(len(rows) == {'ui24-base': 58, 'ui26-glass': 124, 'ui27-glass': 139}[name], '请求数量不匹配')
    recording = timing['recording']
    before = set(small(folder / '002.txt').read_text().splitlines())
    after = set(small(folder / '007.txt').read_text().splitlines())
    require(after-before == {recording}, '新增录制不匹配')
    shots, gestures, controls, extra = {}, [], [], []
    window = None
    group_index = 0
    for seq, row in enumerate(rows, 1):
        words = row['argv']
        action = words[0]
        suffix = {'ax': 'json', 'screenshot': 'png'}.get(action, 'txt')
        require(row['seq'] == seq and row['file'] == f'{seq:03d}.{suffix}' and row['status'] == 'OK', '无效请求序号或状态')
        path = folder / row['file']
        require(row['sha256'] == digest(path) and
                f"{seq:03d} {row['transport']} {words[:2]} {row['ms']} OK" in boot, f'请求记录不一致 {seq}')
        if action == 'ax':
            reply = ax_reply(row, path, timing['pid'], recording)
            if reply:
                controls.append(reply)
        elif action == 'screenshot':
            require(words[1:3] == ['--scale', '2'], '截图比例不一致')
            shots[path.name] = screenshot(path, seq >= {'ui24-base': 33, 'ui26-glass': 68, 'ui27-glass': 79}[name])
        elif action == 'stat':
            require(words[1] == HISTORY + '/' + recording and
                    f" size={(folder / recording).stat().st_size} " in path.read_text(), '录制长度不一致')
        elif action in ('window-start', 'window-end'):
            require(path.read_text().strip() == ' '.join(words), '串口窗口回复异常')
            if action == 'window-start':
                require(window is None and rows[seq]['argv'][0] == 'swipe', '滑动起点缺失')
                window = words[1]
            else:
                require(window == words[1] and rows[seq-2]['argv'][0] == 'swipe', '滑动终点缺失')
                window = None
        elif action in ('swipe', 'tap'):
            events = groups[group_index]
            group_index += 1
            item = dict(request=seq, hid=len(events), down_us=events[0]['t_us'], lift_us=events[-1]['t_us'])
            if action == 'tap':
                x, y, ms = words[1:]
                require(window is None and len(events) == 2 and
                        path.read_text().strip() == f'tap ok x={x} y={y} hold_ms={ms}', '点击报告异常')
                extra.append(dict(item, action='tap', position=[int(x), int(y)]))
                continue
            x1, y1, x2, y2, ms = words[1:]
            prefix = f'swipe ok ({x1},{y1})->({x2},{y2}) dur_ms={ms} '
            match = re.fullmatch(re.escape(prefix) + r'steps=(\d+) planned=(\d+) start_us=(\d+) end_us=(\d+) worst_us=(\d+)',
                                 path.read_text().strip())
            require(match, '滑动回复格式异常')
            sent, planned, begin, end, worst = map(int, match.groups())
            require(len(events) == sent + 2 and 0 < sent <= planned and begin < end and
                    begin-5000 <= item['down_us'] < item['lift_us'] <= end+15000 and
                    abs(item['down_us']-begin) < 5000 and abs(item['lift_us']-end) < 15000, '滑动 HID 数量或时间不匹配')
            item.update(sent=sent, planned=planned, begin=begin, end=end, worst_us=worst,
                        path_px=list(map(int, words[1:5])), requested_ms=int(ms))
            if window:
                gestures.append(dict(item, key=window))
            else:
                require(name == 'ui27-glass' and seq == 66 and ms == '370', '意外的窗口外滑动')
                extra.append(dict(item, action='swipe'))
    require(window is None and group_index == len(groups), '触控记录和请求数量不一致')
    require(list(shots) == [f'{n:03d}.png' for n in SHOTS[name]], '截图清单不一致')
    require([c.get('label') for c in controls[:2]] == ['开始录制', '停止录制'] and
            [c.get('label') for c in controls if c['action'] == 'find' and 'label' in c] == ['停止录制', '开始录制'],
            '录制起止状态不匹配')
    require([r['argv'][1] for r in rows if r['argv'][0] == 'open-app'] == [BUNDLE, 'com.bilibili.star', BUNDLE, BUNDLE],
            '前台切换顺序不匹配')
    labels = ['开始录制']
    if name != 'ui24-base':
        labels += ['趋势', '线程', '概览', '概览']
        if name == 'ui27-glass':
            labels += ['概览', '开启悬浮窗', '关闭悬浮窗']
        labels += ['趋势', '线程', '概览']
    labels.append('停止录制')
    if name == 'ui27-glass':
        labels.append('录制记录')
        require(controls[-1].get('current_recording_identifier') and controls[-1]['count'] == 0, '回看结果缺失')
    require([c['label'] for c in controls if c['action'] == 'press'] == labels, '页面操作顺序不一致')
    return gestures, dict(count=len(rows), controls=controls, screenshots=shots, outside_windows=extra)


def window_data(item, marker, samples, pid, trace, frame_times):
    key = item['key']
    match = re.fullmatch(r'(portrait|portraitthread|landscape|widethread)(up|down)([0-2])', key)
    require(match and marker['name'] == key and marker['hz'] == 120, '窗口名称或刷新率不匹配')
    page, direction, index = match.groups()
    portrait = page.startswith('portrait')
    coords = [530, 1880, 530, 810] if portrait else [360, 880, 1160, 880]
    if direction == 'down':
        coords = coords[2:] + coords[:2]
    begin, end = item['begin'], item['end']
    require(item['path_px'] == coords and item['requested_ms'] == 590 and
            marker['start_us'] < begin <= item['down_us'] < end <= item['lift_us'] < marker['end_us'],
            '拖动与内核窗口边界不匹配 ' + key)
    covering = [s for s in samples if s['t_us'] >= begin and s['t_us']-s.get('span_us', 0) <= end]
    require(covering and covering[0]['t_us']-covering[0]['span_us'] <= begin and covering[-1]['t_us'] >= end,
            '滑动采样不足 ' + key)
    require(all(s.get('pid') == pid and s.get('bundle') == BUNDLE and s.get('fps_source') == 'screen' and
                s['orientation'] == (1 if portrait else 3) and not s.get('frame_break') for s in covering),
            '滑动跨前台进程、方向或分段 ' + key)
    require(all(b['seq'] == a['seq']+1 and b['t_us']-b['span_us'] == a['t_us'] for a, b in zip(covering, covering[1:])),
            '时间范围内采样不连续 ' + key)
    timed = [s for s in covering if begin <= s['t_us'] <= end]
    require(timed, '拖动内没有采样 ' + key)
    pairs = [p for s in covering for p in s['screen_frames'] if begin <= p[0] <= end]
    times = [p[0] for p in pairs]
    gaps = [b-a for a, b in zip(times, times[1:])]
    require(all(gap > 0 and gap == pair[1] for gap, pair in zip(gaps, pairs[1:], strict=True)), '显示间隔不一致 ' + key)
    edges = [b-a for a, b in zip([begin]+times, times+[end])]
    # 触摸窗口只比较两端都在手势内的相邻显示完成，边界空白单列。
    slow = sum(gap > 12500 for gap in gaps)
    require(times == [t for t in frame_times if begin <= t <= end], '采样归属异常 ' + key)
    window_updates = sum(marker['start_us'] <= t <= marker['end_us'] for t in frame_times)
    delta = window_updates - marker['retires']
    w, h, rotation = (1600, 2560, 0) if portrait else (2560, 1600, 3)
    commands = trace[(trace.c == w) & (trace.d == h) & (trace.tid == rotation) & (trace.t3 >= begin) & (trace.t3 <= end)]
    require(len(commands) > 0 and len(np.unique(commands.a)) == len(commands), '缺失或重复的合成命令 ' + key)
    durations = [int(r.t3)-int(r.t1) for r in commands]
    markers = {k: marker[k] for k in ('start_us', 'end_us', 'retires', 'intervals', 'longest_us')}
    markers.update(recorded_updates=window_updates, recorded_minus_retires=delta)
    item.update(page=page, direction=direction, cycle=int(index), window=markers,
                sample_sequences=[s['seq'] for s in timed], updates=len(times), intervals=len(gaps),
                first_us=times[0]-begin if times else None, last_to_end_us=end-times[-1] if times else None,
                longest_within_drag_us=max(edges), longest_adjacent_us=max(gaps, default=None),
                over_12500_us=slow, adjacent_us=gaps, cpu_pct=round(statistics.mean(s['cpu_pct'] for s in timed), 2),
                gpu_pct=round(statistics.mean(s['gpu_pct'] for s in timed), 3), metal_commands=len(commands),
                max_commit_to_complete_us=max(durations))
    return timed


def combine(items):
    gaps = [gap for item in items for gap in item['adjacent_us']]
    updates = sum(g['updates'] for g in items)
    slow = sum(g['over_12500_us'] for g in items)
    result = dict(count=len(items), updates=updates, intervals=len(gaps), over_12500_us=slow,
                  peak_gap_us=max(g['longest_within_drag_us'] for g in items),
                  longest_first_wait_us=max((g['first_us'] for g in items if g['first_us'] is not None), default=None),
                  longest_tail_us=max((g['last_to_end_us'] for g in items if g['last_to_end_us'] is not None), default=None),
                  longest_adjacent_us=max(gaps, default=None), single_or_no_update=sum(g['updates'] <= 1 for g in items),
                  cpu_pct=round(statistics.mean(g['cpu_pct'] for g in items), 2),
                  touch_reports=sum(g['hid'] for g in items), metal_commands=sum(g['metal_commands'] for g in items),
                  samples=sum(len(g['sample_sequences']) for g in items))
    if all(g['page'] in ('portraitthread', 'widethread') for g in items):
        require(gaps, '线程页没有实际可比较的显示间隔')
        result['thread_scroll'] = dict(slow_intervals=slow, slow_pct=round(100*slow/len(gaps), 3),
                                       missed_periods=sum(ANALYZER['missed_periods'](d, 120) for d in gaps),
                                       timing_us=ANALYZER['distribution'](gaps, pacing=True))
    else:
        result['thread_scroll'] = None
    return result


def inspect(name, tag):
    folder = LOCAL / 'gfx-hil' / name
    files = ['boot.log', 'console.log', 'requests.jsonl', 'metrics.json', 'frames.jsonl', 'pid.txt', 'active-name.txt']
    hashes = {f: digest(folder / f) for f in files}
    boot = (folder / 'boot.log').read_text()
    gate = gate_evidence(name, tag, boot)
    serial = serial_metrics(folder)
    trace, trace_info = gpu_trace(folder)
    timing, samples, app = record_data(folder)
    totals, groups = touch_data(samples)
    gestures, actions = requests(folder, boot, timing, groups)
    pages = ('portrait', 'landscape') if name == 'ui24-base' else PAGES
    expected = [page + direction + str(i) for page in pages for i in range(3) for direction in ('up', 'down')]
    require([item['key'] for item in gestures] == expected, '窗口缺失或顺序不一致')
    frame_times = [t for sample in app for t, _ in sample.get('screen_frames', [])]
    require(frame_times and frame_times == sorted(set(frame_times)), '前台显示完成时间重复或倒退')
    by_page = {}
    sampled = {page: [] for page in pages}
    for item, marker in zip(gestures, serial['windows'], strict=True):
        timed = window_data(item, marker, samples, timing['pid'], trace, frame_times)
        sampled[item['page']].extend(timed)
    selected = [s for batch in sampled.values() for s in batch]
    require(len({s['seq'] for s in selected}) == len(selected), '滑动区间存在重复采样')
    for page in pages:
        items = [g for g in gestures if g['page'] == page]
        by_page[page] = combine(items)
        by_page[page]['directions'] = {direction: combine([g for g in items if g['direction'] == direction])
                                       for direction in ('up', 'down')}
        by_page[page]['hardware'] = hardware(sampled[page])
    thread = [g for g in gestures if g['page'].endswith('thread')]
    return dict(tag=tag, sha256=hashes, gate=gate, gpu=serial['gpu'], swaps=serial['swaps'], scanout=serial['scanout'],
                timing_source='screen_frames', touch_source='injected', window_clock='CLOCK_UPTIME_RAW',
                observation='Both screen timestamps inside one swipe. No continuous-motion assumption for overview pages.',
                screen_count_differences=sum(g['window']['recorded_minus_retires'] != 0 for g in gestures),
                display_trace=trace_info, recording=timing, foreground=hardware(app), touch_deltas=totals,
                contacts=len(groups), requests=actions, drag=combine(gestures), drag_hardware=hardware(selected),
                thread_only=combine(thread) if thread else None, by_page=by_page, gestures=gestures)


def replay():
    folder = LOCAL / 'gfx-hil/ui28-ram'
    recording, = folder.glob('*.elishperf')
    proof = ANALYZER['verify'](recording)
    require(proof['breaks'] == proof['lost_total'] == 0, '回看文件存在缺失')
    rows = {row['seq']: row for row in lines(folder / 'requests.jsonl')}
    for seq in range(140, 145):
        row = rows[seq]
        require(row['status'] == 'OK' and digest(folder / row['file']) == row['sha256'], '回看请求校验失败')
    listing, pressed, page = (read(folder / f'{seq}.json') for seq in (140, 141, 143))
    require(all(item['bundle'] == BUNDLE and item['pid'] == listing['pid'] for item in (listing, pressed, page)),
            '回看前台进程不一致')
    item, = [node for node in listing['nodes'] if node['visible'] and node['type'] == 'Button'
             and node['value'] == recording.stem]
    require(pressed['dispatched'] and item['ref'] == pressed['ref'] == rows[141]['argv'][-1], '录制未选中')
    controls = {(node['type'], node['label']) for node in page['nodes'] if node['visible']}
    require({('Header', '录制回看'), ('Button', '存到文件'), ('Button', '导出分析报告')} <= controls,
            '回看详情缺少必要控件')
    with Image.open(folder / '142.png') as raw, Image.open(HERE / 'replay.png') as preview:
        require(raw.transpose(Image.Transpose.ROTATE_270).tobytes() == preview.tobytes(), '回看截图不匹配')
    return dict(sha256=digest(recording), proof=proof, request_sha256=digest(folder / 'requests.jsonl'),
                pid=listing['pid'], nodes=page['count'], visible_nodes=sum(node['visible'] for node in page['nodes']),
                screenshot_sha256=digest(HERE / 'replay.png'))


def main():
    parser = argparse.ArgumentParser(description='只读复算帧率监测三次真机录制和屏幕更新窗口。')
    parser.add_argument('--json', action='store_true', help='输出完整复算 JSON')
    args = parser.parse_args()
    results = {name: inspect(name, tag) for name, tag in RUNS.items()}
    require(len({r['gate']['kernel_sha256'] for r in results.values()}) == 1, '内核基线不同')
    require(len({r['gate']['app_sha256'] for r in results.values()}) == len(RUNS), '应用构建重复')
    results['replay'] = replay()
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        require(results == read(HERE / 'results.json'), '复算结果与归档不一致')
        print('三次滑动录制、60 个滑动窗口、53 张截图、门禁与看门狗记录一致。另核对了 UI28 回看页面和录制文件。')


if __name__ == '__main__':
    main()

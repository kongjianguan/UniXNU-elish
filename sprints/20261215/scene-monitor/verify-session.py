import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from itertools import groupby, pairwise
import json
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
FLOW = runpy.run_path(str(HERE / 'verify-flow.py'))
LOAD, PROCESS, UI = (FLOW[key] for key in ('LOAD', 'PROCESS', 'UI'))
small, digest, read, lines, require = (UI[k] for k in ('small', 'digest', 'read', 'lines', 'require'))
LOCAL, BUNDLE, GAME = UI['LOCAL'], UI['BUNDLE'], PROCESS['GAME']
RUN = LOCAL / 'gfx-hil/ui43-flow'
LOG = LOCAL / 'gfx-work/ui43-flow.gate.log'
IMAGE_SHA = '6bba9dc74f1d755643ad6d2388d1a19923706426e7a87246a96e602659f1d36b'
LEDGER_SHA = 'ad1f732c305f29d6fa5d5126e54313fc67c868e4b1d4fe9d78a1acb0b72d6e9a'
RECORD_SHA = 'd5dcfc2d25ded38e08c6122cbea353f9fa5e360d96e6e85b799e9b20ccdc1e48'
BASELINE_SHA = '33153f2b4a4675c795dd6b18f4a6e88e27cb090cd31ae4a99ca728b2d2b85aa0'
RESULT = HERE / 'session-results.json'


def receipts(pid):
    ledger = RUN / 'requests.jsonl'
    require(digest(ledger) == LEDGER_SHA, '请求清单已变化')
    rows = list(lines(ledger))
    require(len(rows) == 144 and [r['seq'] for r in rows if r['status'] != 'OK'] == [141], '回执数量或失败位置变化')
    by_file = {r['file']: r for r in rows}
    require({p.name for p in RUN.glob('[0-9][0-9][0-9].*')} == set(by_file), '回执文件不完整')
    marks = {k:by_file[v] for k,v in read(RUN / 'scene.json').items()}
    extra = {k:by_file[v] for k,v in read(RUN / 'step.json').items()}
    log = small(LOG).read_text(errors='replace')
    require('scene devices finished' in log and 'capture failed' not in log, '主流程完成记录不符')
    taps, pressed, images, opened, closed = {}, {}, {}, [], []
    for seq, row in enumerate(rows, 1):
        args = row['argv']
        action = args[0]
        suffix = 'txt' if seq == 141 else {'ax':'json', 'screenshot':'png'}.get(action, 'txt')
        path = RUN / row['file']
        require(row['seq'] == seq and row['file'] == f'{seq:03d}.{suffix}' and row['transport'] in ('usb','tcp')
                and digest(path) == row['sha256'], f'回执 SHA 或序号不符 {seq}')
        if seq == 141:
            require(row['status'] == 'ERR' and path.read_text().strip() == 'AX expected one match, got 2', '搜索错误变化')
            continue
        if action == 'screenshot':
            require(args[1:3] == ['--scale','2'], '截图缩放不符')
            images[path.name] = UI['screenshot'](path, False)['rgb_sha256']
        elif action == 'tap':
            x, y, ms = args[1:]
            require(path.read_text().strip() == f'tap ok x={x} y={y} hold_ms={ms}', '点击回执不符')
        elif action in ('window-start','window-end'):
            require(path.read_text().strip() == ' '.join(args), '窗口标记不符')
        elif action == 'open-app':
            require(path.read_text().strip() == 'opened via FBSSystemService(unlock): ' + args[1], '应用切换失败')
            opened.append(args[1])
        elif action == 'swipe' and seq > 104:
            x, y, u, v, ms = args[1:]
            require(path.read_text().startswith(f'swipe ok ({x},{y})->({u},{v}) dur_ms={ms} '), '回看滑动回执不符')
        if action != 'ax':
            continue
        result = read(path)
        if args[1] == 'close':
            require(not result['automation'] and not result['owned'], 'AX 会话未关闭')
            closed.append(seq)
            continue
        require(result['bundle'] == BUNDLE and result['pid'] == pid, 'AX 前台身份不一致')
        if args[1] in ('find','tree'):
            require(len(result['nodes']) == result['count'] > 0, 'AX 计数不符')
        if args[1] == 'find':
            label = args[args.index('--label')+1]
            target, = [n for n in result['nodes'] if n['enabled'] and n['visible'] and n['label'] == label and n['type']=='Button']
            if rows[seq]['argv'][0] == 'tap':
                PROCESS['tapped'](rows[seq], target)
                taps[label] = seq+1
        elif args[1] == 'press':
            pressed[UI['ax_reply'](row,path,pid,'')['label']] = seq
    require(opened == [BUNDLE,GAME,BUNDLE] and closed[-2:] == [126,144], '前台顺序或会话结束不符')
    require(set(images) == {r['file'] for group in (marks,extra) for r in group.values() if r['file'].endswith('.png')},
            '截图与页面标记不符')
    proof = dict(count=len(rows), ledger_sha256=LEDGER_SHA, verified_reply_sha256=len(rows),
                 transports=dict(Counter(r['transport'] for r in rows)), statuses=dict(Counter(r['status'] for r in rows)),
                 main=dict(requests=[1,126], completed=True, ok=126), supplementary=dict(requests=[127,144], ok=17,
                 failed_requests=[141]), closed=closed, controls=taps, presses=pressed, screenshots_rgb_sha256=images,
                 page_requests={k:r['seq'] for k,r in marks.items() if k.isascii()},
                 library_requests={k:r['seq'] for k,r in extra.items() if k.isascii() and ' ' not in k})
    return rows, marks, extra, proof


def nodes(mark, folder=RUN):
    require(mark['argv'][:2] == ['ax','tree'] and mark['status'] == 'OK', '页面缺少无障碍树')
    tree = read(folder / mark['file'])
    require(len(tree['nodes']) == tree['count'], 'AX 节点数不一致')
    return tree['nodes']


def ax_page(mark, pid, folder=RUN):
    tree = nodes(mark, folder)
    count, = [int(n['label'].split()[0]) for n in tree if n['visible'] and re.fullmatch(r'\d+ 个进程', n['label'])]
    items = FLOW['pid_nodes'](tree)
    def stats(group):
        counts = Counter(FLOW['pid_of'](n) for n in group)
        return dict(rows=len(group), unique_pids=len(counts), excess_rows=len(group)-len(counts),
                    duplicate_pids=sum(n>1 for n in counts.values()), target=counts[pid])
    visible = [n for n in items if n['visible']]
    hidden = [n for n in items if not n['visible']]
    frames = {(FLOW['pid_of'](n),tuple(n['frame'])) for n in hidden}
    return dict(request=mark['seq'], traversal_ms=mark['ms'], title_count=count, all=stats(items), visible=stats(visible),
                hidden=stats(hidden), unique=count == len(items) == len(set(map(FLOW['pid_of'],items))) > 0,
                same_pid_and_frame_pairs=sum((FLOW['pid_of'](n),tuple(n['frame'])) in frames for n in visible))


def process_pages(rows, marks, pid, folder=RUN):
    result = {key: ax_page(marks[key],pid,folder) for key in ('process-list','process-search')}
    require(all(page['unique'] and page['all']['target']==1 for page in result.values()), '进程 PID 缺失或重复')
    shots = ('processes','processup0','processdown0')
    bands = {key: FLOW['bands'](folder,marks[key]['seq']) for key in shots}
    result['bands_y_half_open'] = bands
    result['additional_bands_y_half_open'] = {key:[pair for pair in bands[key] if pair not in bands['processes']]
                                              for key in shots[1:]}
    field, = [n for n in nodes(marks['process-list'],folder) if n['visible'] and n['type']=='SearchField']
    PROCESS['tapped'](rows[marks['process-list']['seq']],field)
    result['inputs'] = []
    for row in rows:
        if row['argv'][:2] != ['ax','input'] or row['status'] != 'OK':
            continue
        reply = read(folder / row['file'])
        require(row['argv'][2] in ('ElishPerformance','') and 'SearchField' in row['argv'] and
                reply['action'] == 'input' and reply['verified'] and reply['dispatched'], '搜索框读回异常')
        result['inputs'].append(dict(request=row['seq'], clear=not row['argv'][2]))
    search = nodes(marks['process-search'],folder)
    require(result['inputs']==[dict(request=42,clear=False),dict(request=50,clear=True)] and
            any(n['visible'] and n['type']=='SearchField' and n['value']=='ElishPerformance' for n in search),
            '筛选词或清空回执不匹配')
    target, = FLOW['pid_nodes'](search)
    PROCESS['tapped'](rows[marks['process-search']['seq']],target)
    details = nodes(marks['details'],folder)
    start, = [i for i,n in enumerate(details) if n['visible'] and n['label']=='进程快照']
    fields = [n['label'] for n in details[start+1:] if n['type']=='StaticText' and n['label']]
    snapshot = {key:fields[fields.index(key)+1] for key in ('PID','应用标识','常驻内存','物理内存足迹','全部线程')}
    require(snapshot['PID']==str(pid) and snapshot['应用标识']==BUNDLE, '详情与本机 PID 不符')
    result.update(search_text_verified=True, detail=snapshot)
    return result


def library(rows, extra, controls, path):
    label = '搜索备注、应用或日期'
    error = rows[140]
    require(error['argv'] == ['ax','input',GAME,'--bundle',BUNDLE,'--type','TextEntry','--editing','true','--label',label]
            and all(r['transport']=='tcp' for r in rows[126:]), '录制库查询或协议不符')
    trees = [nodes(extra[key]) for key in ('library-controls','filtered-game-nodes')]
    fields = []
    for tree, editing, order in zip(trees, (False,True), ('录制时间，最新在前','文件大小，最大在前'), strict=True):
        matches = [n for n in tree if n['type']=='TextEntry' and n['label']==label and n['enabled'] and n['visible']]
        require(len(matches)==2 and matches[0]['frame']==matches[1]['frame'] and matches[0]['parent']!=matches[1]['parent']
                and all(n['editing']==editing and n['value']==label for n in matches), '搜索输入框状态变化')
        sort = [n for n in tree if n['visible'] and n['type']=='Button' and n['label']=='记录排序']
        require(sort and all(n['value']==order for n in sort), '排序状态不符')
        fields.append(dict(editing=editing, count=len(matches), frame=matches[0]['frame'],
                           parents=[n['parent'] for n in matches], indexes=[n['index'] for n in matches]))
    PROCESS['tapped'](rows[139],matches[0])
    require(controls['最长在前']==134 and controls['最大在前']==138 and extra['duration']['seq']==135
            and extra['largest']['seq']==139 and extra['filtered-game']['seq']==142, '排序或搜索截图顺序异常')
    groups = {}
    for name, prefixes in [('service',('本机服务，',)),('local',('已取回的录制，','本地录制，'))]:
        before, after = [[n for n in tree if n['type']=='Button' and n['label'].startswith(prefixes)] for tree in trees]
        sizes = []
        for item in after:
            magnitude, unit = re.search(r'([0-9.]+) ([KM]iB)',item['label']).groups()
            sizes.append(float(magnitude)*(1024 if unit=='MiB' else 1))
        require(len(sizes)>1 and sizes==sorted(sizes,reverse=True) and
                Counter(n['value'] for n in before)==Counter(n['value'] for n in after), '录制库成员或文件大小排序不符')
        groups[name] = len(after)
    current, = [n for n in trees[1] if n['type']=='Button' and n['value']==path.stem]
    require(current['label'].startswith('已取回的录制，') and f'{path.stat().st_size/2**20:.1f} MiB' in current['label'],
            '本次录制大小不符')
    return dict(duration=dict(tap=134, screenshot=135, evidence='截图显示时长降序按钮，本机服务按更新时间排列。缺少逐项时长读回。'),
                size=dict(tap=138, screenshot=139, readback=143, descending_displayed_sizes=groups, current_present=True),
                search=dict(status='ERR', request=141, error=small(RUN/error['file']).read_text().strip(),
                            reply_sha256=error['sha256'], before_130=fields[0], diagnostic_143=fields[1],
                            label=label, query_read_back=False, screenshot=142, closed=144))


def swipes(rows, samples, serial, trace, pid, start, stop, folder=RUN):
    counts, groups = UI['touch_data'](samples)
    actions = [r for r in rows if start < r['seq'] < stop and r['status']=='OK' and r['argv'][0] in ('tap','swipe')]
    windows = serial['windows']
    require([w['name'] for w in windows] == FLOW['NAMES'], '手势窗口未覆盖完整 6+6 次拖动')
    drags = []
    for row, events in zip(actions, groups, strict=True):
        seq = row['seq']
        if row['argv'][0] == 'tap':
            require(len(events)==2, f'点击报告数量异常 {seq}')
            continue
        marker = windows[len(drags)]
        name = marker['name']
        require(rows[seq-2]['argv']==['window-start',name] and rows[seq]['argv']==['window-end',name], '手势边界不符')
        portrait = name.startswith('process')
        direction = 'up' if 'up' in name else 'down'
        coords = [530,1880,530,810] if portrait else [360,880,1160,880]
        if direction == 'down':
            coords = coords[2:] + coords[:2]
        drag = PROCESS['measure_drag'](folder,pid,row,marker,events,samples,trace,portrait,direction,coords,590,71)
        item = drag[0]
        item['transport'] = row['transport']
        item['draws_per_command'] = FLOW['frame_summary'](trace,[item])['draws_per_command']
        item['window']['retirement_gaps'] = marker['retirement_gaps']
        drags.append(drag)
    require(len(drags)==12 and counts['injected_reports']==876+2*(len(actions)-12), 'HID 与窗口不匹配')
    result = dict(hid=counts, taps=len(actions)-12, gestures=[g[0] for g in drags], all=PROCESS['combine'](drags))
    for name, part in [('portrait',drags[:6]),('landscape',drags[6:])]:
        result[name] = PROCESS['combine'](part)
        result[name]['directions'] = {d:PROCESS['combine']([g for g in part if g[0]['direction']==d]) for d in ('up','down')}
    return result


def session():
    pid = int(small(RUN/'pid.txt').read_text())
    rows, marks, extra, protocol = receipts(pid)
    process = process_pages(rows, marks, pid)
    path, = RUN.glob('*.elishperf')
    before, after = [set(small(RUN/r['file']).read_text().splitlines()) for r in rows if r['argv']==['ls',UI['HISTORY']]]
    require(after-before == {path.name} and not before-after and digest(path)==RECORD_SHA, '本次录制身份异常')
    samples, info = LOAD['recording'](RUN,pid)
    records = list(lines(path))
    header, footer = records[0]['session'], records[-1]
    info.update(started_utc=header['started_utc'], ended_utc=footer['ended_utc'], started_us=header['started_us'],
                ended_us=footer['ended_us'], first_seq=samples[0]['seq'], last_seq=samples[-1]['seq'])
    require(info['proof']['duration_us']==info['ended_us']-info['started_us'] and
            info['started_us'] <= samples[0]['t_us'] < samples[-1]['t_us'] <= info['ended_us'], '录制边界异常')
    game = [s for s in samples if s.get('bundle')==GAME]
    require(game and all(s.get('orientation')==3 and s['pid']==game[0]['pid'] for s in game) and
            game[-1]['seq']-game[0]['seq']+1==len(game) and all(s['hz']==120 for s in samples), '横屏游戏前台异常')
    info['game'] = dict(pid=game[0]['pid'], samples=len(game), first_us=game[0]['t_us'], last_us=game[-1]['t_us'])
    serial = UI['serial_metrics'](RUN)
    trace, display = UI['gpu_trace'](RUN)
    stats = swipes(rows,samples,serial,trace,pid,protocol['controls']['手动停止'],protocol['presses']['停止并回看'])
    require(stats['gestures'][5]['lift_us'] < game[0]['t_us'] < game[-1]['t_us'] < stats['gestures'][6]['down_us'],
            '游戏切换与两组拖动时序不符')
    graphics = dict(display_trace=display, **{k:serial[k] for k in ('gpu','metal','scanout','swaps')})
    require(all(serial['gpu'][k]==0 for k in ('faults','smmu_fault_samples','restarts','vm_failures')) and
            serial['metal']['inflight']==serial['metal']['bad']==serial['scanout']['cpu_failures']==
            serial['scanout']['gpu_failures']==serial['swaps']['rejected']==0, '图形故障或未完成命令')
    result = dict(protocol=protocol, recording=info, process=process, swipes=stats, graphics=graphics,
                  library=library(rows,extra,protocol['controls'],path), timeline=FLOW['timeline'](RUN,samples,stats,trace,pid))
    return result, rows, marks, path, samples, trace


def elapsed(us):
    minutes, fraction = divmod(us//1000, 60000)
    return f'{minutes:02d}:{fraction//1000:02d}.{fraction%1000:03d}'


def replay(path, marks, samples, info):
    report = [' '.join(n['label'].split()) for n in nodes(marks['report']) if n['visible']]
    summary, = [text for text in report if 'SHA-256 校验通过' in text]
    times = [datetime.fromisoformat(info[key]).astimezone(timezone(timedelta(hours=8))).strftime('%Y年%m月%d日 %H:%M:%S')
             for key in ('started_utc','ended_utc')]
    duration = elapsed(info['proof']['duration_us']+500000).split('.')[0]
    analysis = FLOW['ANALYZER']['analyze'](path,None,0,None,None,source='primary')
    selected, segments = analysis['selected_samples'], analysis['segments']
    slow = sum(item['slow_frames'] for item in analysis['frames'].values())
    require('录制回看' in report and f'开始 {times[0]} 结束 {times[1]} 时长 {duration}' in summary and
            selected==len(samples) and f'选中 {selected} / {len(samples)} 个样本 {segments} 个分段 录制丢失 0 '
            f'按刷新率计慢帧 {slow}' in summary, '回看与全程录制不符')
    result = dict(samples=selected, segments=segments, slow_frames=slow)
    for key, title in [('app','应用完成'),('screen','屏幕呈现')]:
        stats = analysis['frames'][key]
        require(f"{title} {stats['fps']:.3f} FPS {stats['intervals']} 个间隔 慢帧 {stats['slow_frames']} "
                f"错过刷新 {stats['missed_refreshes']} 恢复 {stats['recovery_intervals']}" in summary, '帧统计读回不符')
        result[key] = {k:stats[k] for k in ('fps','intervals','slow_frames','missed_refreshes','recovery_intervals')}
    entries = [n for n in nodes(marks['transitions']) if n['type']=='Button' and re.match(r'前台变化 \d+，',n['label'])]
    changes = [next(group) for _,group in groupby(samples,lambda s:(s.get('bundle'),s.get('pid')))]
    require([s.get('bundle') for s in changes]==[None,BUNDLE,GAME,BUNDLE], '录制前台顺序变化')
    result['transitions'] = []
    for index,(sample,node) in enumerate(zip(changes,entries,strict=True),1):
        offset = sample['t_us']-info['started_us']
        name = sample.get('process','前台不可用')
        stage = '起始前台' if index==1 else '前台变化'
        expected = (f"前台变化 {index}，{elapsed(offset)} {stage} {name}，PID {sample.get('pid','—')} "
                    f"前台识别 {sample['foreground_source']} 进程识别 {sample.get('pid_source','—')}")
        require(' '.join(node['label'].split())==expected, '前台变化与原始样本不一致')
        result['transitions'].append(dict(seq=sample['seq'], offset_us=offset, pid=sample.get('pid'),
                                          bundle=sample.get('bundle'), visible=node['visible']))
    return result


def monitor(marks, samples, pid):
    status, reply = small(RUN/marks['thermal-check']['file']).read_text().splitlines()
    data = json.loads(reply)
    hud = data['hud']
    require(status=='exit=0' and data['ok'] and data['health']['pid']==pid and data['recording'] and
            hud['enabled'] and hud['active'] and hud['valid'] and hud['stage']=='submitted' and
            hud['options']['mode']=='thermal' and not hud['hidden'] and not hud['error'], '温度悬浮窗状态异常')
    tree = nodes(marks['io-values'])
    require(any(n['label']=='I/O' and n['selected'] for n in tree), 'I/O 页面未选中')
    labels = [n['label'] for n in tree if n['visible'] and n['label'].startswith(('Wi-Fi 接收，','Wi-Fi 发送，',
                                                                              '前台磁盘读取，','前台磁盘写入，'))]
    require(len(labels)==4, 'I/O 读回不完整')
    return dict(thermal=hud['stage'], io_readback=labels, io_samples={key:sum(key in s for s in samples) for key in
                ('net_rx_bps','net_tx_bps','app_disk_read_bps','app_disk_write_bps')})


def battery_periods(samples):
    readings = [list(group) for _,group in groupby(samples,lambda s:s['battery_read_us'])]
    keys = ('battery_update_s','battery_power_mw','battery_temp_c','battery_voltage_mv','battery_current_ma',
            'battery_pct','battery_charging','battery_external')
    require(all(0 <= s['t_us']-s['battery_read_us'] <= 25000000 and s.get('span_us',0)<=3000000 for s in samples),
            '电池读数超出时效或采样中断')
    require(all(a[0]['battery_read_us'] < b[0]['battery_read_us'] and a[0]['battery_update_s']!=b[0]['battery_update_s']
                for a,b in pairwise(readings)), '电池读数顺序或更新周期异常')
    periods = []
    for i, group in enumerate(readings):
        start = group[0]
        require(all(s[k]==start[k] for s in group for k in keys), '同次电池更新字段不一致')
        # 电流方向、供电和充电状态持续时，前台身份也须包含终点样本。
        if i+1 < len(readings):
            following = readings[i+1][0]
            if np.sign(start['battery_power_mw'])==np.sign(following['battery_power_mw']) and all(
                    start[key]==following[key] for key in ('battery_charging','battery_external')):
                group.append(following)
        end = group[-1]['t_us']
        periods.append(dict(start=start['t_us'], end=end, seconds=(end-start['t_us'])/1e6,
                            game=all(s.get('bundle')==GAME for s in group), watts=start['battery_power_mw']/1000,
                            temp=start['battery_temp_c'], seq=start['seq']))
    return periods


def chart_cursors(shot, readings, anchor):
    # 游标竖线为灰白色。功率曲线的蓝色竖段也可能横跨整个绘图区。
    with Image.open(small(RUN/shot['file'])) as image:
        rotated = image.transpose(Image.Transpose.ROTATE_90)
        rgb = np.asarray(rotated.convert('RGB'))
    first, last = readings[0]['start'], readings[-1]['end']
    expected_x = 93+516*(anchor['start']-first)/(last-first)
    result = dict(request=shot['seq'], rotate_ccw=90, expected_x=round(expected_x,3))
    for key, metric, top in [('power','watts',110),('temperature','temp',380)]:
        strength = (rgb[top:top+122,93:609].min(axis=2)>120).sum(axis=0)
        x, = (np.flatnonzero(strength>=100)+93).tolist()
        values = [0]+[p[metric] for p in readings]
        y = top+3+116*(max(values)-anchor[metric])/(max(values)-min(values))
        r,g,b = rgb[round(y)-2:round(y)+3,x-2:x+3].mean(axis=(0,1))
        require(abs(x+.5-expected_x)<=1 and (b-r>75 if key=='power' else r-b>75), '图表游标位置或圆点颜色异常')
        result[key] = dict(x=x, expected_y=round(y,3), guide_rows=int(strength[x-93]),
                           dot_rgb_mean=[round(float(c),1) for c in (r,g,b)])
    require(result['power']['x']==result['temperature']['x'], '两图游标未同步')
    return result


def battery(rows, marks, samples, info):
    periods = battery_periods(samples)
    game = [p for p in periods if p['game']]
    require(game and all(a['end']==b['start'] for a,b in pairwise(game)), '游戏纯前台电池时段不连续')
    first, last = game[0], game[-1]
    span = info['proof']['duration_us']/1e6
    coverage = sum(p['seconds'] for p in periods)
    seconds = sum(p['seconds'] for p in game)
    energy = sum(p['seconds']*p['watts'] for p in game)
    temperature = sum(p['seconds']*p['temp'] for p in game)/seconds
    start, end = first['start']-info['started_us'], last['end']-info['started_us']
    interval = f'{elapsed(start)} 至 {elapsed(end)}'
    summary = (f'1 段 有效 {seconds:.2f} 秒 功率覆盖 {seconds:.2f} 秒 整机均值 {energy/seconds:.3f} W '
               f'净能量 {energy/3.6:+.2f} mWh 平均温度 {temperature:.1f} °C')
    title = 'BanGDream · '+GAME
    for key, state in [('power-groups','已收起'), ('group-intervals','已展开'), ('power-cursor','已展开')]:
        mark = marks[key]
        tree = nodes(mark)
        labels = [' '.join(n['label'].split()) for n in tree]
        require(any(info['started_utc'] in label for label in labels) and
                f'时段功率覆盖 {coverage:.2f} / {span:.2f} 秒（{100*coverage/span:.1f}%）' in labels, '电池记录或功率覆盖不符')
        buttons = [n for n in tree if n['type']=='Button' and n['visible'] and n['enabled']]
        group, = [n for n in buttons if n['label']==title]
        require(' '.join(group['value'].split())==state+'，'+summary, '电池分组状态或测量值不一致')
        if key=='power-groups':
            PROCESS['tapped'](rows[mark['seq']],group)
        elif key=='group-intervals':
            segment, = [n for n in buttons if n['label']==f'{title}，第 1 段，{interval}']
            PROCESS['tapped'](rows[mark['seq']],segment)
    cursor = f"{interval} · 起点 功率 {first['watts']:.3f} W 温度 {first['temp']:.1f} °C {title}"
    require(any(n['visible'] and ' '.join(n['label'].split())==cursor for n in tree) and
            [n['label'] for n in buttons if n['selected'] and n['label'] in ('功率','温度')]==['功率','温度'],
            '电池游标读回不一致')
    return dict(readings=len(periods), coverage_s=round(coverage,6), coverage_pct=round(100*coverage/span,3),
                game_interval=dict(start_offset_us=start,end_offset_us=end,anchor_seq=first['seq'],
                                   seconds=round(seconds,6), mean_w=round(energy/seconds,6), net_mwh=round(energy/3.6,6),
                                   mean_temp_c=round(temperature,6), cursor=cursor),
                charts=chart_cursors(marks['linked-charts'],periods,first),
                scope='仅计前台始终为游戏的完整读数区间。功率和净能量来自整机电池端，包含后台活动。')


def encoded(result):
    return (json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()


def compare(result, trace):
    require(digest(FLOW['RESULT'])==BASELINE_SHA, 'ui41 存档摘要变化')
    old = FLOW['verify']()
    require(encoded(old)==small(FLOW['RESULT']).read_bytes(), 'ui41 复算不一致')
    old_trace, _ = UI['gpu_trace'](FLOW['RUN'])
    pairs = FLOW['compare'](old['swipes'],result['swipes'],old_trace,trace)
    comparison = {}
    for key, pair in pairs.items():
        # verify-flow 的两个键固定表示前后两批手势。
        previous, current = pair['ui38'], pair['ui41']
        require(previous==old['comparison'][key]['ui41'], 'ui41 比较基准不符')
        comparison[key] = dict(ui41=previous, ui43=current, ui43_minus_ui41=pair['ui41_minus_ui38'])
    result['comparison'] = comparison
    result['baseline'] = dict(run=old['run'], sha256=BASELINE_SHA, image_sha256=old['gate']['image_sha256'],
                              recording_sha256=old['recording']['sha256'], ax=old['ax']['ui41'],
                              process_source_sha256=old['gate']['process_source_sha256'],
                              phases={k:item['phases'] for k,item in old['timeline']['ui41'].items()})
    result['rules'] = {k:old['rules'][k] for k in ('intervals','timing','association','cadence','bands')}
    result['rules'].update(draws='统计各次拖动期间完成的 type 23 合成命令的 tid2。两次录制的进程数量和运行负载有差异。',
                           gestures='两组各三次上滑和三次下滑，使用调试注入。注入至下一次更新仅表示时间间隔。',
                           ax='040 和 044 是竖屏进程页及筛选树。横屏进程页使用截图、前台样本、内核窗口和合成方向核对。',
                           bands_reference='按截图 019 排除列表底部固定间隙，另记 023 和 027 新出现的暗带。')


def verify():
    gate = PROCESS['verify_gate']('gfx-scene43',RUN,IMAGE_SHA)
    console = small(RUN/'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console, '缺少运行时看门狗记录')
    gate['watchdog_deadline_line'] = console[:console.index('[c3-gui] watchdog deadline reached')].count('\n')+1
    inputs = read(LOCAL/'images/gfx-scene43/gfx-scene43.manifest.json')['inputs']
    gate['process_source_sha256'] = inputs['scripts/elish-performance-app/EPProcessList.m']
    gate['power_source_sha256'] = inputs['scripts/elish-performance-app/EPPower.m']
    files = ('boot.log','console.log','metrics.json','frames.jsonl','scene.json','step.json','pid.txt','active-name.txt')
    result, rows, marks, path, samples, trace = session()
    info = result['recording']
    result.update(run=RUN.name, gate=gate, sha256={name:digest(RUN/name) for name in files},
                  replay=replay(path,marks,samples,info), monitor=monitor(marks,samples,info['pid']),
                  battery=battery(rows,marks,samples,info))
    compare(result, trace)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = verify()
    data = encoded(result)
    if args.write:
        require(not RESULT.is_symlink(), '结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes()==data, '存档与离线复算不一致')
    print('主流程 126 条成功。录制库补测 17 条成功，第 141 条失败。',result['library']['search']['error'])
    for name, pair in result['comparison'].items():
        for run in ('ui41','ui43'):
            item = pair[run]
            print(name,run,'慢间隔',f"{item['over_12500_us']}/{item['intervals']}",f"{item['over_12500_pct']}%",
                  'P99',item['interval_us']['p99'],'us','每次合成绘制中位数',item['draws_per_command']['median'])
    print(RESULT.name, digest(RESULT))

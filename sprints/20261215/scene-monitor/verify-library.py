import argparse
from itertools import pairwise
import json
from pathlib import Path
import re
import runpy

from PIL import Image, ImageChops, ImageStat


HERE = Path(__file__).resolve().parent
SESSION = runpy.run_path(str(HERE / 'verify-session.py'))
LOAD, PROCESS, UI = (SESSION[k] for k in ('LOAD', 'PROCESS', 'UI'))
LOCAL, BUNDLE, GAME = (SESSION[k] for k in ('LOCAL', 'BUNDLE', 'GAME'))
small, digest, read, lines, require = (UI[k] for k in ('small', 'digest', 'read', 'lines', 'require'))
RUN = LOCAL / 'gfx-hil/ui44-library'
RESULT = HERE / 'library-results.json'
IMAGE_SHA = 'b79b35c9ee26ab2ac49943a6f847e47cf4b1231c5ca6e787ada46b70b6d91699'
LEDGER_SHA = 'd3d076518699302da0b4a7d39fbb9c65c4529a0350181ce6d4cbf9149d8f63f8'
RECORD_SHA = '090f66d701df41e5f5fc2e6184ac4a01935944068566de85c45c93b0b785a05c'


def nodes(seq):
    return read(RUN / f'{seq:03d}.json')['nodes']


def labels(seq):
    return [' '.join(n['label'].split()) for n in nodes(seq) if n['label']]


def gate():
    result = PROCESS['verify_gate']('gfx-scene44', RUN, IMAGE_SHA)
    result.pop('fastboot')
    log = small(LOCAL / 'gfx-work/ui44-library.gate.log').read_text(errors='replace')
    require("capture failed ValueError('not enough values to unpack (expected 1, got 0)')" in log and
            "choose('录制记录')" in log and 'fastboot returned' in log, '自动化中断位置或恢复记录变化')
    console = small(RUN / 'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console, '运行时看门狗缺失')
    result.update(watchdog_deadline_line=console[:console.index('[c3-gui] watchdog deadline reached')].count('\n')+1,
                  automatic_return='fastboot', same_device=True)
    return result


def dispatch_stats(text):
    if text=='0 次按下 0 个触点样本 派发延时 无有效触点 事件间隔达到 25 ms 无连续移动':
        return dict(contacts=0, samples=0, mean_ms=None, p95_ms=None, p99_ms=None, maximum_ms=None, gaps_ge_25ms=None)
    match = re.fullmatch(r'(\d+) 次按下 (\d+) 个触点样本 派发延时 平均 ([\d.]+) ms P95 ([\d.]+) ms '
                         r'P99 ([\d.]+) ms 最长 ([\d.]+) ms 事件间隔达到 25 ms (\d+) 次', text)
    require(match, '触点统计字段不完整')
    contacts, samples, mean, p95, p99, peak, gaps = match.groups()
    return dict(contacts=int(contacts), samples=int(samples), mean_ms=float(mean), p95_ms=float(p95),
                p99_ms=float(p99), maximum_ms=float(peak), gaps_ge_25ms=int(gaps))


def bench(rows, gestures):
    history = labels(130)
    entries = [i for i,text in enumerate(history) if text=='实际负载']
    require(len(entries)==3 and [history[i+1] for i in entries]==[t for t in labels(132) if t.startswith('持续 ')],
            '负载历史不完整')
    result = {}
    for key,threads,seq,index,total in [('two_threads',2,80,entries[1],960),('one_thread',1,126,entries[0],1680)]:
        controls = {n['label']:n['value'] for n in nodes(seq) if n['type']=='Button' and n['visible']}
        require(controls['CPU 工作线程']==f'CPU {threads} 线程' and controls['每线程目标占空比']=='占空比 50%' and
                controls['GPU 每批复制量']=='GPU 8 MiB' and controls['负载时长']=='15 秒', '负载参数不符')
        detail = history[index+1]
        match = re.fullmatch(rf'持续 15.00 秒 CPU {threads} 线程 × 50% SHA-256 (\d+) 次 GPU 每批 8 MiB 完成 (\d+) 批 '
                             r'跳过 (\d+) 批 调度迟到 (\d+) 批 队列等待超时 (\d+) 批 平均 ([\d.]+) 批/秒 '
                             r'提交 ([\d.]+) ms 提交至回调 ([\d.]+) ms GPU 平均执行 ([\d.]+) ms 有效 (\d+) 批',detail)
        require(match and '放电覆盖 0.0 秒 / 0.0 秒' in history[index+7], '负载详情或放电覆盖变化')
        cpu, completed, skipped, late, waits, rate, commit, callback, execution, valid = match.groups()
        require(int(completed)+int(skipped)==900 and completed==valid and skipped==late and waits=='0' and
                int(completed)==(899 if threads==2 else 900) and f'峰值 1 指 · {total} 个样本' in labels(seq) and
                f'已到设定时长 · CPU {cpu} 次 · GPU {completed} 批 · 跳过 {skipped} 批' in labels(seq), '负载结束读数不符')
        idle, load = (dispatch_stats(history[index+i]) for i in (3,5))
        require(load['samples']==gestures[key]['samples']==720 and load['contacts']==gestures[key]['gestures']==12,
                '触控统计与滑动报告不符')
        result[key] = dict(request=seq, seconds=15, cpu_threads=threads, duty_pct=50, cpu_sha256_blocks=int(cpu),
                           gpu_copy_mib=8, gpu_completed=int(completed), skipped=int(skipped), late=int(late),
                           queue_timeouts=int(waits), batches_per_s=float(rate), commit_ms=float(commit),
                           callback_ms=float(callback), metal_reported_ms=float(execution), discharge_coverage_s=0,
                           dispatch=dict(idle=idle,load=load))
    one, two = result['one_thread'], result['two_threads']
    require(two['dispatch']['idle']['samples']==gestures['idle']['samples']==240 and
            two['dispatch']['idle']['contacts']==gestures['idle']['gestures']==4 and one['dispatch']['idle']['samples']==0,
            '负载前触控统计不符')
    result['one_minus_two'] = dict(cpu_sha256_blocks=one['cpu_sha256_blocks']-two['cpu_sha256_blocks'],
                                    gpu_completed=one['gpu_completed']-two['gpu_completed'],
                                    displayed_dispatch_ms={k:round(one['dispatch']['load'][k]-two['dispatch']['load'][k],2)
                                                           for k in ('mean_ms','p95_ms','p99_ms','maximum_ms')})
    prior = LOAD['bench']()
    old = LOAD['labels'](107)
    base, reference = history[entries[0]-1],history[entries[2]-1]
    require(prior==read(LOAD['RESULT'])['bench'] and reference in old and history[entries[2]+1] in old and
            history[entries[2]+5] in old and '基准 '+base in labels(132), '历史对照与 ui40 不符')
    for seq in (135,154):
        texts = labels(seq)
        require({'负载对比','基准 '+base,'对照 '+reference,'CPU 工作线程，基准 1 个，对照 2 个，差值 +1 个',
                 'GPU 完成，基准 900 批，对照 900 批，差值 0 批','有效延时样本，基准 681 个，对照 673 个，差值 -8 个',
                 '负载期间，基准 无放电覆盖，对照 无放电覆盖，差值 —',
                 f"SHA-256 完成，基准 {one['cpu_sha256_blocks']} 次，对照 {prior['cpu_sha256_blocks']} 次，差值 +30453 次"}
                <= set(texts), '界面选中的负载对比异常')
        displayed = {}
        for title,key in [('平均派发延时','mean_ms'),('派发延时 P95','p95_ms'),('派发延时 P99','p99_ms'),('最长派发延时','maximum_ms')]:
            a,b = one['dispatch']['load'][key],prior['dispatch']['load'][key]
            prefix = f'{title}，基准 {a:.2f} ms，对照 {b:.2f} ms，差值 '
            delta, = [float(text[len(prefix):-3]) for text in texts if text.startswith(prefix)]
            require(abs(delta-(b-a))<=.01001, '界面派发差值超出显示精度')
            displayed[key] = delta
    require(rows[140]['argv']==['tap','1523','135','93'] and rows[145]['argv']==['tap','78','137','93'], '存储操作不符')
    result['displayed_comparison'] = dict(baseline='ui44_one_thread', reference='ui40_two_threads',
        reference_sha256=digest(LOAD['RESULT']), reference_cpu_sha256_blocks=prior['cpu_sha256_blocks'],
        reference_gpu_completed=prior['gpu_completed'], reference_dispatch=prior['dispatch']['load'],
        displayed_reference_minus_baseline_ms=displayed, ax=[135,154], screenshots=[134,137,153])
    result['export'] = dict(format='JSON', picker=140, save=141, returned=142, reopened=145, cancelled=146,
                            evidence='系统文件面板截图显示目录从 7 项增至 8 项，新增负载对比 JSON 显示为 8 KB。',
                            payload_verified=False)
    return result


def receipts(pid):
    rows, proof = LOAD['receipts'](RUN, pid, LEDGER_SHA)
    require(len(rows) == 186 and all(r['transport']=='tcp' for r in rows[152:]), '回执数量或续测协议不符')
    files = {r['file']:r for r in rows}
    shots = {}
    for name, sha, first, last in [('scene', '2b036980b55a522a89b52bd204d52a1cb929c349644e424a4bbb576e41732ac3', 1, 152),
                                   ('step', 'b6f3b85b8be75d971661d46bb97859eaeb2f5289a52e532468600bac4174a203', 153, 186)]:
        path = RUN / (name+'.json')
        require(digest(path)==sha, '页面标记变化')
        for key, filename in read(path).items():
            row = files[filename]
            require(first <= row['seq'] <= last, '页面标记越界')
            if row['argv'][0]=='screenshot':
                shots[key] = row['seq']
    require(set(shots.values())=={r['seq'] for r in rows if r['argv'][0]=='screenshot'} and len(shots)==21,
            '截图未完整登记')
    taps, empty, closed = {}, [], []
    for row in rows:
        seq, args = row['seq'], row['argv']
        if args[:2]==['ax','close']:
            closed.append(seq)
        if args[:2]!=['ax','find']:
            continue
        label = args[args.index('--label')+1]
        matches = nodes(seq)
        if not matches:
            empty.append((seq,label))
            continue
        target, = [n for n in matches if n['visible'] and n['enabled'] and n['type']=='Button' and n['label']==label]
        if seq != 4:
            PROCESS['tapped'](rows[seq],target)
            taps.setdefault(label,[]).append(seq+1)
    require(empty==[(151,'录制记录'),(152,'录制记录'),(169,'多选')] and closed==[41,87,165,179,186] and
            taps['开始录制']==[7] and taps['开始负载']==[40,86] and taps['导出 JSON']==[139,144] and
            taps['录制记录']==[161] and taps['停止并回看']==[164] and taps['对比两份录制']==[184], '控件回执异常')
    status, raw = small(RUN/'166.txt').read_text().splitlines()
    check = json.loads(raw)
    require(status=='exit=0' and check['ok'] and not check['recording'] and check['health']['pid']==pid and
            check['health']['bundle']==BUNDLE, '停止后服务状态异常')
    proof.update(ok=len(rows), screenshots=shots, closed=closed, controls=taps, empty_find=empty,
                 automation=dict(requests=[1,152], completed=False, reason='两次查询录制记录均无匹配控件'),
                 resumed=dict(requests=[153,186], transport='EDB2/TCP', same_app_pid=True, stopped_check=166))
    return rows, proof


def recording(rows, pid):
    path, = RUN.glob('*.elishperf')
    before, initial, after = [set(small(RUN/r['file']).read_text().splitlines()) for r in rows
                              if r['argv']==['ls',UI['HISTORY']]]
    require(before==initial and after-before=={path.name} and not before-after, '录制目录变化不符')
    samples, info = LOAD['recording'](RUN,pid)
    info.pop('pid')
    records = list(lines(path))
    start, end = records[0]['session']['started_us'], records[-1]['ended_us']
    require(info['sha256']==RECORD_SHA and info['proof']['samples']==799 and
            end-start==info['proof']['duration_us']==199372602 and start<=samples[0]['t_us']<samples[-1]['t_us']<=end,
            '录制边界或摘要不符')
    info.update(first_seq=samples[0]['seq'], last_seq=samples[-1]['seq'], first_offset_us=samples[0]['t_us']-start,
                last_offset_us=samples[-1]['t_us']-start)
    return path, samples, info


def swipes(rows, samples, windows, trace, pid):
    states = [s['touch'] for s in samples]
    counts = {k:states[-1][k]-v for k,v in states[0].items() if type(v) is int and k!='active'}
    error, = [i for i,(a,b) in enumerate(pairwise(states),1) if b['signal_read_errors']!=a['signal_read_errors']]
    require(all(states[error][k]-states[error-1][k]==counts[k]==10 for k in ('signal_read_errors','irq','firmware_resets')) and
            counts['read_errors']==counts['idle_read_errors']+10 and not states[error].get('changes') and
            not states[error]['active'] and samples[error]['t_us']<windows[0]['start_us'], '负载前触控异常位置变化')
    # 信号读取错误发生在两次点击之间，停止按钮的抬起在录制边界之外。
    left, first = UI['touch_data'](samples[:error])
    right, second = UI['touch_data'](samples[error:-1])
    final, = states[-1]['changes']
    require(final['source']=='injected' and final['began']==final['active']==states[-1]['active']!=0 and
            counts['reports']==counts['sequence']==counts['injected_reports']==1800==
            left['reports']+right['reports']+1 and all(counts[k]==0 for k in ('overflows','hid_errors','forced_releases')),
            '录制末尾按下或触控报告计数不符')
    phases = [('before',4),('stress0drag',12),('stress1drag',12)]
    require([w['name'] for w in windows]==[prefix+str(i) for prefix,n in phases for i in range(n)], '滑动窗口顺序异常')
    actions = [r for r in rows if 7<r['seq']<164 and r['argv'][0] in ('tap','swipe')]
    drags, starts = [], []
    for row, events in zip(actions,first+second,strict=True):
        seq = row['seq']
        if row['argv'][0]=='tap':
            require(len(events)==2, f'点击不完整 {seq}')
            if seq in (40,86):
                starts.append(events[-1]['t_us'])
            continue
        if seq==136:
            require(len(events)==61 and small(RUN/'136.txt').read_text().startswith(
                'swipe ok (190,1930)->(190,830) dur_ms=490 steps=59 planned=59 '), '对比页滑动回执异常')
            continue
        i = len(drags)
        marker = windows[i]
        require(rows[seq-2]['argv']==['window-start',marker['name']] and rows[seq]['argv']==['window-end',marker['name']]
                and row['transport']=='usb', '滑动窗口边界异常')
        coords = [1040,800,465,1530] if i%2 else [465,1530,1040,800]
        drags.append(PROCESS['measure_drag'](RUN,pid,row,marker,events,samples,trace,True,
                                             'down' if i%2 else 'up',coords,480,58))
    require(len(drags)==28 and windows[3]['end_us']<starts[0] and all(
            start<windows[i]['start_us']<windows[i+11]['end_us']<start+15000000
            for start,i in zip(starts,(4,16),strict=True)), '负载窗口与开始按钮时间不符')
    result = dict(hid=counts, signal_error_seq=samples[error]['seq'], error_before_first_window=True,
                  last_down_only=164, comparison_scroll=136, taps=len(actions)-29,
                  association='调试注入至下一次屏幕更新的时距，画面响应归属未知。')
    for key,part in [('idle',drags[:4]),('two_threads',drags[4:16]),('one_thread',drags[16:])]:
        result[key] = dict(PROCESS['combine'](part), samples=sum(x[0]['moves']+2 for x in part),
                           requests=[x[0]['request'] for x in part])
    return result


def region_change(first, second, box):
    with Image.open(small(RUN/f'{first}.png')) as a, Image.open(small(RUN/f'{second}.png')) as b:
        diff = ImageChops.difference(a.crop(box).convert('RGB'),b.crop(box).convert('RGB'))
        return max(ImageStat.Stat(diff).mean)


def search(rows, pid):
    require(rows[170]['argv']==['tap','795','1383','93'] and rows[171]['argv']==['tap','1473','201','93'] and
            region_change(167,170,(265,588,535,714))<.01 and region_change(170,173,(265,588,535,714))>5,
            '错误提示或关闭操作异常')
    inputs = []
    for seq,value in [(175,GAME),(177,'')]:
        row = rows[seq-1]
        reply = read(RUN/row['file'])
        require(row['argv']==['ax','input',value,'--bundle',BUNDLE,'--type','SearchField','--editing','true'] and
                reply['bundle']==BUNDLE and reply['pid']==pid and reply['action']=='input' and reply['dispatched'] and
                reply['verified'], '搜索词或清空操作未确认')
        inputs.append(reply['ref'])
    area = (16,224,784,900)
    require(inputs[0]==inputs[1] and region_change(173,178,area)<.01 and region_change(176,178,area)>1 and
            region_change(176,178,(50,80,300,120))>1, '筛选结果或清空后列表异常')
    for seq,y in ((180,248),(181,323)):
        x,py = map(int,rows[seq-1]['argv'][1:3])
        require(rows[seq-1]['argv'][0]=='tap' and 16<x/2<784 and y-25<py/2<y+50 and
                region_change(178,182,(70,y,300,y+46))==0 and region_change(178,182,(32,y,56,y+24))>10,
                '选中行与清空后的录制不一致')
    return dict(stop_and_replay=dict(tap=164, stopped=True, replay_opened=False, error='记录已变化，请重新打开',
                                     screenshots=[167,170], dismissed=171),
                multi_select=172, unfiltered=173, query_verified=175, filtered=176, clear_verified=177, restored=178,
                screenshot_readback='筛选后显示 9 项，首项为 ui43，ui44 未显示。清空后 ui44 恢复到首项。',
                selected=[180,181], selection_screenshot=182, compare=184, comparison_screenshot=185)


def summary(path, samples):
    analysis = LOAD['ANALYZER']['analyze'](path,None,0,None,None,source='primary')
    require(analysis['selected_samples']==len(samples), '对比未覆盖全部样本')
    threads = [(s['pid'],t) for s in samples for t in s.get('threads',[])]
    frames = analysis['frames']
    screen = frames['screen']
    return dict(samples=len(samples),segments=analysis['segments'],processes=len({pid for pid,t in threads}),
                threads=len({(pid,t['tid']) for pid,t in threads}),
                valid_samples=sum(any('cpu_us' in t for t in s.get('threads',[])) for s in samples),
                cpu_ms=round(sum(t['cpu_us'] for pid,t in threads if 'cpu_us' in t)/1000,3),
                app_fps=frames.get('app',{}).get('fps'),screen_fps=screen['fps'],intervals=screen['intervals'],
                duration_s=round(screen['duration_us']/1e6,3),rated_intervals=screen['rated_intervals'],
                slow_frames=screen['slow_frames'],slow_pct=round(100*screen['slow_frames']/screen['rated_intervals'],2),
                missed_refreshes=screen['missed_refreshes'],recovery_intervals=screen['recovery_intervals'])


def compare(path, samples):
    previous, = SESSION['RUN'].glob('*.elishperf')
    require(digest(previous)==SESSION['RECORD_SHA'], 'ui43 录制摘要不匹配')
    prior_samples, info = LOAD['recording'](SESSION['RUN'],int(small(SESSION['RUN']/'pid.txt').read_text()))
    require(info['proof']==read(SESSION['RESULT'])['recording']['proof'] and
            any(s.get('bundle')==GAME for s in prior_samples) and all(s.get('bundle')!=GAME for s in samples),
            '历史录制校验或搜索命中条件异常')
    current, reference = summary(path,samples), summary(previous,prior_samples)
    # 185 只有截图，按已绑定摘要的画面逐列核验原始录制复算值。
    visible = dict(samples=(799,485), segments=(3,8), processes=(1,2), threads=(46,122), valid_samples=(797,481),
                   cpu_ms=(59629.567,66123.977), app_fps=(None,47.770), screen_fps=(16.068,38.199),
                   intervals=(3201,3734), duration_s=(199.220,97.751), rated_intervals=(3201,3734),
                   slow_frames=(846,998), slow_pct=(26.43,26.73), missed_refreshes=(20705,7996), recovery_intervals=(58,63))
    require({k:(current[k],reference[k]) for k in current}==visible, '双录制复算与第 185 张截图不符')
    displayed = dict(valid_samples=-316, cpu_ms=6494.410, app_fps=None, screen_fps=22.131, intervals=533,
                     duration_s=-101.469, rated_intervals=533, slow_frames=152, slow_pct=.30,
                     missed_refreshes=-12709, recovery_intervals=5)
    differences = {key:round(reference[key]-current[key],3) if current[key] is not None else None for key in displayed}
    require(differences==displayed, '截图对照减当前的差值不符')
    return dict(current_ui44=current, reference_ui43=reference, reference_sha256=info['sha256'],
                reference_minus_current=differences, evidence='截图 182 的选择顺序和 185 的可见数值经人工读取，使用两份完整录制复算。')


def verify():
    verified_gate = gate()
    pid = int(small(RUN/'pid.txt').read_text())
    rows, protocol = receipts(pid)
    path, samples, info = recording(rows,pid)
    serial = UI['serial_metrics'](RUN)
    trace, display = UI['gpu_trace'](RUN)
    require(all(serial['gpu'][k]==0 for k in ('faults','smmu_fault_samples','restarts','vm_failures')) and
            serial['metal']['bad']==serial['metal']['inflight']==serial['scanout']['gpu_failures']==
            serial['scanout']['cpu_failures']==serial['swaps']['rejected']==0, '图形故障或未完成命令')
    gestures = swipes(rows,samples,serial['windows'],trace,pid)
    files = ('boot.log','console.log','metrics.json','frames.jsonl','scene.json','step.json')
    return dict(run=RUN.name, gate=verified_gate, sha256={name:digest(RUN/name) for name in files},
                protocol=protocol, recording=info, display=display, gpu=serial['gpu'], swipes=gestures,
                bench=bench(rows,gestures), library=search(rows,pid), comparison=compare(path,samples))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = verify()
    data = SESSION['encoded'](result)
    if args.write:
        require(not RESULT.is_symlink(), '结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes()==data, '存档与离线复算不一致')
    print(RESULT.name,digest(RESULT))

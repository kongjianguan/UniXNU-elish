import argparse
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timedelta, timezone
from itertools import pairwise
import json
from pathlib import Path
import re
import runpy
import statistics

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
LIB = runpy.run_path(str(HERE / 'verify-library.py'))
SESSION, LOAD, PROCESS, UI = (LIB[k] for k in ('SESSION', 'LOAD', 'PROCESS', 'UI'))
LOCAL, BUNDLE, GAME, small, read, lines, digest, require = (
    LIB[k] for k in ('LOCAL', 'BUNDLE', 'GAME', 'small', 'read', 'lines', 'digest', 'require'))
ANALYZER = LOAD['ANALYZER']
RUN = LOCAL / 'gfx-hil/ui45-library'
RESULT = HERE / 'replay-results.json'
IMAGE_SHA = '223470952e3666648607d1542a0247dcb23c6a825ddee4358fdebbae42d41368'
LEDGER_SHA = 'a03edebcca6c7c1fd25f5213784ebbcb9bd29197d084a609e01c8b2a750ec190'
RECORD_SHA = 'a1bbf43a03030972d2918509f61b7f449403e7ac1dd894199422d33f88c90e87'


def nodes(seq):
    return read(RUN / f'{seq:03d}.json')['nodes']


def labels(seq):
    return [' '.join(n['label'].split()) for n in nodes(seq) if n['label']]


def gate():
    result = PROCESS['verify_gate']('gfx-scene45', RUN, IMAGE_SHA)
    earlier = PROCESS['verify_gate']('gfx-scene45', RUN.parent / 'ui45-flow', IMAGE_SHA)
    require(all(result[k] == earlier[k] for k in ('image_sha256', 'kernel_sha256', 'signatures', 'fastboot')) and
            earlier['returned'] < result['before'], '两次启动镜像、设备或顺序异常')
    log = small(LOCAL / 'gfx-work/ui45-library.gate.log').read_text(errors='replace')
    require('capture failed' not in log and 'scene devices finished' in log and 'fastboot returned' in log,
            '采集结束或恢复记录不完整')
    console = small(RUN / 'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console, '运行看门狗未确认')
    result.pop('fastboot')
    result.update(automatic_return='fastboot', same_device=True,
                  deadline_line=console[:console.index('[c3-gui] watchdog deadline reached')].count('\n')+1,
                  ui45_flow={k:earlier[k] for k in ('image_sha256','before','returned','gate_log_sha256','pregate','stage3')})
    inputs = read(LOCAL / 'images/gfx-scene45/gfx-scene45.manifest.json')['inputs']
    result['sources'] = {name:inputs['scripts/elish-performance-app/'+name] for name in
                         ('EPCoreReplay.m','EPRecorder.m','EPComparison.m','EPInputBench.m','main.m')}
    return result


def bench(rows):
    history, chosen, comparison = map(labels,(130,132,135))
    indexes = [i for i,text in enumerate(history) if text=='实际负载']
    require(len(indexes)>=2 and [history[i+1] for i in indexes]==[t for t in chosen if t.startswith('持续 ')],
            '负载历史在选择期间发生变化')
    result = {}
    for key,threads,seq,index,total in [('two_threads',2,80,indexes[1],960),('one_thread',1,126,indexes[0],2918)]:
        controls = {n['label']:n['value'] for n in nodes(seq) if n['type']=='Button' and n['visible']}
        require(controls['CPU 工作线程']==f'CPU {threads} 线程' and controls['每线程目标占空比']=='占空比 50%' and
                controls['GPU 每批复制量']=='GPU 8 MiB' and controls['负载时长']=='15 秒', '负载设置异常')
        match = re.fullmatch(rf'持续 15.00 秒 CPU {threads} 线程 × 50% SHA-256 (\d+) 次 GPU 每批 8 MiB 完成 (\d+) 批 '
                             r'跳过 (\d+) 批 调度迟到 (\d+) 批 队列等待超时 (\d+) 批 平均 ([\d.]+) 批/秒 '
                             r'提交 ([\d.]+) ms 提交至回调 ([\d.]+) ms GPU 平均执行 ([\d.]+) ms 有效 (\d+) 批', history[index+1])
        require(match and '放电覆盖 0.0 秒 / 0.0 秒' in history[index+7], '负载记录字段或放电覆盖异常')
        cpu, completed, skipped, late, waits, rate, commit, callback, execution, valid = match.groups()
        require(completed==valid and int(completed)+int(skipped)==900 and skipped==late and waits=='0' and
                f'峰值 1 指 · {total} 个样本' in labels(seq) and
                f'已到设定时长 · CPU {cpu} 次 · GPU {completed} 批 · 跳过 {skipped} 批' in labels(seq), '负载完成回执不符')
        idle, load = (LIB['dispatch_stats'](history[index+i]) for i in (3,5))
        result[key] = dict(request=seq, seconds=15, cpu_threads=threads, duty_pct=50, cpu_sha256_blocks=int(cpu),
                           gpu_copy_mib=8, gpu_completed=int(completed), skipped=int(skipped), late=int(late),
                           queue_timeouts=int(waits), batches_per_s=float(rate), commit_ms=float(commit),
                           callback_ms=float(callback), metal_reported_ms=float(execution), discharge_coverage_s=0,
                           page_cumulative_samples=total, dispatch=dict(idle=idle, load=load))
    one, two = result['one_thread'], result['two_threads']
    require([(d['contacts'],d['samples']) for run in (two,one) for d in run['dispatch'].values()]==
            [(4,240),(12,720),(0,0),(282,1727)], '触控测试页历史记录不符')
    one['input_scope'] = '实体与调试注入混合。按下及触点样本来自应用负载历史，派发延时仅覆盖其中有计时的样本。'
    base, ref = (history[i-1] for i in indexes[:2])
    for seq, title in [(130,base),(132,ref)]:
        heading, = [n for n in nodes(seq) if n['type']=='Header' and n['visible'] and ' '.join(n['label'].split())==title]
        x,y,w,h = heading['frame']
        tap = rows[seq]['argv']
        require(tap[0]=='tap' and abs(int(tap[1])-2*x-w)<=1 and abs(int(tap[2])-2*(y+h+28))<=1, '负载选择位置异常')
    require('基准 '+base in chosen and {'负载对比','基准 '+base,'对照 '+ref,'CPU 工作线程，基准 1 个，对照 2 个，差值 +1 个',
            '有效延时样本，基准 1151 个，对照 683 个，差值 -468 个','按下次数，基准 282 次，对照 12 次，差值 -270 次',
            '触点样本，基准 1727 个，对照 720 个，差值 -1007 个','负载期间，基准 无放电覆盖，对照 无放电覆盖，差值 —',
            '实际复制量，基准 7200.0 MiB，对照 7192.0 MiB，差值 -8.0 MiB'} <= set(comparison), '负载对照列不符')
    deltas = {}
    for label,key,unit in [('SHA-256 完成','cpu_sha256_blocks','次'),('GPU 完成','gpu_completed','批'),
                           ('调度迟到','late','批'),('跳过','skipped','批'),('队列等待超时','queue_timeouts','批')]:
        a,b = one[key],two[key]
        delta = f'{b-a:+d}' if b!=a else '0'
        require(f'{label}，基准 {a} {unit}，对照 {b} {unit}，差值 {delta} {unit}' in comparison, '负载差值异常 '+label)
        deltas[key] = b-a
    for label,key in [('平均派发延时','mean_ms'),('派发延时 P95','p95_ms'),('派发延时 P99','p99_ms'),('最长派发延时','maximum_ms')]:
        a,b = one['dispatch']['load'][key],two['dispatch']['load'][key]
        prefix = f'{label}，基准 {a:.2f} ms，对照 {b:.2f} ms，差值 '
        delta, = [float(t[len(prefix):-3]) for t in comparison if t.startswith(prefix)]
        require(abs(delta-(b-a))<=.01001, '派发差异超过显示精度')
        deltas[key] = delta
    result['comparison'] = dict(ax=135, baseline='one_thread', reference='two_threads',
                                timed_samples=[1151,683], displayed_reference_minus_baseline=deltas)
    require(rows[140]['argv']==['tap','1523','135','93'] and rows[145]['argv']==['tap','78','137','93'], '文件面板操作不符')
    result['export'] = dict(format='JSON', picker=140, save=141, returned=142, reopened=145, cancelled=146,
                            evidence='人工核对文件面板截图，目录由 8 项增至 9 项。新增负载对比文件显示 14:20、8 KB。',
                            payload_verified=False)
    return result


def screen(seq):
    with Image.open(small(RUN/f'{seq:03d}.png')) as image:
        return np.asarray(image.convert('RGB')).astype(np.int16)


def curve_matches(image, points, bounds, channel, maximum):
    left,top,right,bottom = bounds
    rgb = image[top-3:bottom+4,left-3:right+4]
    r,g,b = rgb.transpose(2,0,1)
    ink = {'blue':(b-r>85)&(b-g>35), 'orange':(r-b>85)&(r-g>35), 'green':(g-r>75)&(g-b>25)}[channel]
    first, last = points[0][0],points[-1][0]
    hits = count = 0
    for time,value in points:
        if value is None:
            continue
        x = round((time-first)*(right-left)/(last-first))
        y = round((1-value/maximum)*(bottom-top))
        count += 1
        hits += int(ink[y:y+7,x:x+7].any())
    require(count>0 and hits==count, f'{channel} 曲线与录制坐标不符 {hits}/{count}')
    return dict(valid_points=count, nearby_pixels=hits, radius_px=3, color=channel, plot=bounds)


def cores(samples, start):
    for s in samples:
        require(sorted(c['id'] for c in s['cores'])==list(range(8)), '逐核编号缺失或重复')
    readings = [{c['id']:c for c in s['cores']} for s in samples]
    spans = [0]+[b['span_us'] if not ANALYZER['split'](a,b) and not b.get('screen_overrun') and
                 b['t_us']-a['t_us']==b['span_us']<1000000 else 0 for a,b in pairwise(samples)]
    total = sum(spans)
    require(len(spans)-spans.count(0)==495 and len(samples)==498, '逐核采样分段异常')
    result = dict(samples=len(samples), valid_intervals=sum(bool(dt) for dt in spans), continuous_us=total,
                  cursor_seq=samples[0]['seq'], cursor_us=samples[0]['t_us']-start,
                  method='逐核负载和周期取同段连续区间终点的计数。频率按起始读数加权，要求两端有效。',
                  evidence='161、164 的数值经人工读取。169、171 用 172 的无障碍树交叉核对。三个页面均核对曲线像素。')
    tree = nodes(172)
    report = labels(172)
    require({'逐核回看','核心 5 · 负载','核心 4–6 · 频率','核心 5 · 区间周期数',
             f'全部前台 · 录制主来源 00:00.000 至 02:04.314 498 个样本 · 3 段 · 连续 {total/1e6:.3f} 秒',
             f"00:00.011 · 序号 {result['cursor_seq']} · 区间 — · 前台不可用"} <= set(report) and
            {n['label'] for n in tree if n['type']=='Button' and n['selected']}=={'核心 4–6','核心 5'}, '逐核选择或时段异常')
    for key,seq,ids,domain in [('domain_0_3',161,range(4),range(4)),('core_7',164,[7],[7]),('core_5',169,[5],range(4,7))]:
        frequencies, bins = Counter(), [0]*5
        cycles = weighted = 0
        load_points, mhz_points, cycle_points = [], [], []
        for sample,values,dt in zip(samples,readings,spans,strict=True):
            t = sample['t_us']
            mhz, = {values[c]['mhz'] for c in domain}
            require(mhz>0, '频率读数无效')
            pct = count = None
            if dt:
                pct = sum(values[c]['pct'] for c in ids)/len(ids)
                count = sum(values[c]['cycles'] for c in ids)
                require(0<=pct<=100 and count>=0, '逐核计数超界')
                bins[min(4,int(pct/20))] += dt
                cycles += count
                weighted += pct*dt
                frequencies[mhz_points[-1][1]] += dt
            load_points.append((t,pct))
            cycle_points.append((t,count))
            mhz_points.append((t,mhz))
        require(sum(bins)==sum(frequencies.values())==total, '时间分布合计异常')
        bands = sorted(frequencies.items(),reverse=True)
        average = weighted/total
        image = screen(seq)
        plots = dict(load=curve_matches(image,load_points,(89,238,368,334),'blue',100),
                     mhz=curve_matches(image,mhz_points,(89,466,368,562),'orange',max(frequencies)),
                     cycles=curve_matches(image,cycle_points,(89,694,368,790),'green',max(v or 0 for _,v in cycle_points)))
        if seq==169:
            require(f'负载 — 频率 {mhz_points[0][1]} MHz 周期数 —' in report and
                    f'按时长加权平均 {average:.1f}%' in report and
                    ' '.join(f'{metric}有效 {total/1e6:.3f} 秒 · 缺测 0.000 秒' for metric in ('负载','频率','周期'))+
                    f' 累计 {cycles} 周期 · 仅计同段连续区间' in report, '核心 5 周期或有效时长异常')
            actual = [(n['label'],' '.join(n['value'].split())) for n in tree if n['label'].endswith(' MHz')]
            require(actual==[(f'{mhz} MHz', f'{dt/1e6:.2f} 秒 {100*dt/total:.1f}%') for mhz,dt in bands], '频率分布不符')
            titles = ['0 至不足 20%','20 至不足 40%','40 至不足 60%','60 至不足 80%','80 至 100%']
            require(all(f'{name} {dt/1e6:.3f} 秒 {100*dt/total:.1f}%' in report
                        for name,dt in zip(titles,bins,strict=True)), '负载分布不符')
        else:
            expected = {161:(1420,259288662787,31.6,[56.232,35.746,9.028,5.265,17.478],
                             [(1804,99.49),(1708,5.50),(1612,8.25),(1516,2.24),(1420,8.26)]),
                        164:(2553,46638390963,14.0,[92.722,19.264,5.509,3.763,2.490],
                             [(2841,105.00),(2745,8.25),(2649,2.24),(2553,8.26)])}
            require((mhz_points[0][1],cycles,round(average,1),[round(dt/1e6,3) for dt in bins],
                     [(mhz,round(dt/1e6,2)) for mhz,dt in bands])==expected[seq], f'逐核截图与复算不符 {seq}')
        result[key] = dict(screenshot=seq, first_mhz=mhz_points[0][1], cycles=cycles, weighted_load_pct=round(average,6),
                           load_20pct_bins_us=bins, frequency=[dict(mhz=f,us=dt,pct=round(100*dt/total,5)) for f,dt in bands],
                           plots=plots)
    return result


def receipts(pid):
    rows, proof = LOAD['receipts'](RUN, pid, LEDGER_SHA)
    require(len(rows)==221 and digest(RUN/'scene.json')=='2d52989aabbfa99db3ec239640eda78ea70d6efd0b3c9dd5c426fdebb37be35d',
            '回执数量或页面索引变化')
    indexed = {r['file']:r['seq'] for r in rows}
    pages = {name:indexed[file] for name,file in read(RUN/'scene.json').items() if name.isascii()}
    shots = {r['seq'] for r in rows if r['argv'][0]=='screenshot'}
    require(len(shots)==27 and shots <= set(pages.values()), '截图登记不全')
    controls, closed, drags = {}, [], {}
    for row in rows:
        seq, args = row['seq'], row['argv']
        path = RUN/row['file']
        if args[0]=='open-app':
            require(args[1]==BUNDLE and path.read_text().strip()=='opened via FBSSystemService(unlock): '+BUNDLE,
                    '应用启动回执不符')
        elif args[:2]==['ax','close']:
            closed.append(seq)
        elif args[:2]==['ax','find']:
            label = args[args.index('--label')+1]
            kind = 'SearchField' if seq in (202,207) else 'Button'
            target, = [n for n in nodes(seq) if n['visible'] and n['enabled'] and n['label']==label and n['type']==kind]
            if seq not in (4,207):
                PROCESS['tapped'](rows[seq],target)
                controls.setdefault(label,[]).append(seq+1)
        elif args[0]=='swipe':
            x,y,u,v,duration = args[1:]
            prefix = f'swipe ok ({x},{y})->({u},{v}) dur_ms={duration} '
            match = re.fullmatch(re.escape(prefix)+r'steps=(\d+) planned=(\d+) start_us=(\d+) end_us=(\d+) worst_us=(\d+)',
                                 path.read_text().strip())
            require(match and match[1]==match[2] and int(match[3])<int(match[4]), f'滑动回执不完整 {seq}')
            drags[seq] = (int(match[3]),int(match[4]),int(match[1]))
    require(closed==[41,87,157,221] and controls['开始录制']==[7] and controls['停止并回看']==[155] and
            controls['开始负载']==[40,86] and controls['导出 JSON']==[139,144] and controls['核心分析']==[160] and
            controls['对比两份录制']==[218] and len(drags)==30, '录制或页面操作不完整')
    status, raw = small(RUN/'156.txt').read_text().splitlines()
    check = json.loads(raw)
    require(status=='exit=0' and check['ok'] and check['health']['pid']==pid and check['health']['bundle']==BUNDLE
            and not check['recording'], '录制停止状态不符')
    proof.update(verified_reply_sha256=len(rows), ok=len(rows), closed=closed, controls=controls, pages=pages,
                 monitor_stopped=156, other_swipes=[136,170], automation_completed=True)
    return rows, proof, drags


def recording(rows, pid):
    path, = RUN.glob('*.elishperf')
    before, initial, after = [set(small(RUN/r['file']).read_text().splitlines()) for r in rows
                              if r['argv']==['ls',UI['HISTORY']]]
    require(before==initial and after-before=={path.name} and not before-after, '录制目录变化不符')
    samples, info = LOAD['recording'](RUN,pid)
    records = list(lines(path))
    header, footer = records[0]['session'], records[-1]
    start, end = header['started_us'], footer['ended_us']
    require(info['sha256']==RECORD_SHA and info['proof']['samples']==498 and info['proof']['checkpoints']==109
            and end-start==info['proof']['duration_us']==124314674 and start<=samples[0]['t_us']<samples[-1]['t_us']<=end,
            '录制时钟、检查点或摘要不符')
    info.pop('pid')
    info.update(first_seq=samples[0]['seq'], last_seq=samples[-1]['seq'], first_offset_us=samples[0]['t_us']-start,
                last_offset_us=samples[-1]['t_us']-start, file_bytes=path.stat().st_size,
                started_utc=header['started_utc'], ended_utc=footer['ended_utc'])
    return path, samples, info, start


def windows(rows, drags, serial, trace, samples, pid):
    markers = serial['windows']
    actions = [(seq, span) for seq,span in drags.items() if seq not in (136,170)]
    require(len(markers)==len(actions)==28, '负载窗口数量不符')
    result = {}
    for key, prefix, offset, size in [('idle','before',0,4), ('two_threads','stress0drag',4,12),
                                     ('one_thread','stress1drag',16,12)]:
        intervals, commands, details = [], [], []
        for i in range(size):
            marker = markers[offset+i]
            seq, (start, end, steps) = actions[offset+i]
            name = prefix+str(i)
            coords = ['465','1530','1040','800'] if i%2==0 else ['1040','800','465','1530']
            require(rows[seq-2]['argv']==['window-start',name] and rows[seq]['argv']==['window-end',name] and
                    rows[seq-1]['argv']==['swipe',*coords,'480'] and marker['name']==name and steps==58 and
                    marker['hz']==120 and marker['start_us']<start<end<marker['end_us'], '滑动与窗口不符 '+name)
            chain = [s for s in samples if s['t_us']>=start and s['t_us']-s.get('span_us',0)<=end]
            require(chain and chain[0]['t_us']-chain[0]['span_us']<=start and chain[-1]['t_us']>=end and
                    all(s.get('pid')==pid and s.get('bundle')==BUNDLE and s.get('orientation')==1 and
                        s.get('fps_source')=='screen' and not s.get('frame_break') for s in chain) and
                    all(not ANALYZER['split'](a,b) and b['screen_sequence']-a['screen_sequence']==len(b['screen_frames'])
                        for a,b in pairwise(chain)), '滑动期间屏幕样本不连续 '+name)
            pairs = [(t,dt) for s in chain for t,dt in s['screen_frames'] if start<=t<=end]
            require(len(pairs)>1 and all(b-a==dt>0 for (a,_),(b,dt) in pairwise(pairs)), '相邻屏幕更新不符 '+name)
            gaps = [dt for _,dt in pairs[1:]]
            metal = trace[(trace.t3>=start)&(trace.t3<=end)]
            require(len(metal) and np.all((metal.c==1600)&(metal.d==2560)&(metal.tid==0)), '窗口合成方向不符')
            intervals.extend(gaps)
            commands.extend((metal.t3-metal.t1).tolist())
            details.append(dict(request=seq, name=name, start_us=start, end_us=end, updates=len(pairs),
                                first_wait_us=pairs[0][0]-start, over_12500_us=sum(dt>12500 for dt in gaps),
                                longest_us=max(gaps), window_retires=marker['retires'], metal_completions=len(metal)))
        sources = {event['source'] for s in samples for event in s['touch'].get('changes',[])
                   if details[0]['start_us']<=event['t_us']<=details[-1]['end_us']}
        if key=='one_thread':
            require({'injected','irq'}<=sources, '单线程负载时段缺少混合输入证据')
        result[key] = dict(windows=details, sources_across_window_group=sorted(sources), **PROCESS['pacing'](intervals),
                           metal_commit_to_complete_us=PROCESS['distribution'](commands))
    result['scope'] = ('每条调试滑动回执起止时间内相邻的屏幕更新，严格超过 12.5 毫秒计慢间隔。'
                       '单线程负载期间存在实体与注入触控，窗口仅标记时间，无法据此分配触控来源或归因延迟。')
    return result


def recordings(seq):
    return [n for n in nodes(seq) if n['type']=='Button' and n['label'].startswith(('已取回的录制，','本地录制，'))]


def library(rows, pid, path, reference):
    search = '搜索备注、应用或日期'
    for seq, value in [(204,GAME),(208,'')]:
        reply = read(RUN/rows[seq-1]['file'])
        require(rows[seq-1]['argv']==['ax','input',value,'--bundle',BUNDLE,'--label',search,'--editing','true'] and
                reply['action']=='input' and reply['pid']==pid and reply['bundle']==BUNDLE and
                reply['dispatched'] and reply['verified'], '搜索或清空输入未核实')
    for seq, value, editing in [(202,search,False),(206,GAME,True),(207,GAME,True),(210,search,True)]:
        field, = [n for n in nodes(seq) if n['label']==search and n['type']=='SearchField']
        require(field['enabled'] and field['visible'] and field['editing']==editing and field['value']==value,
                '搜索框或输入值读回不符')
    for seq, name in [(191,'时长，最长在前'), (197,'文件大小，最大在前'), (206,'录制时间，最新在前'),(210,'录制时间，最新在前')]:
        sort, = [n for n in nodes(seq) if n['type']=='Button' and n['visible'] and n['label']=='记录排序']
        require(sort['value']==name, '录制库排序状态不符')
    longest, largest, filtered, restored = map(recordings,(191,197,206,210))
    identities = Counter(n['value'] for n in restored)
    require(len(restored)==len(identities)==14 and len(filtered)==10 and
            all(Counter(n['value'] for n in group)==identities for group in (longest,largest)) and
            [n['value'] for n in filtered]==[n['value'] for n in restored if 'BanGDream' in n['label']] and
            reference.stem in {n['value'] for n in filtered} and path.stem not in {n['value'] for n in filtered} and
            restored[0]['value']==path.stem, '录制筛选或重置后成员不符')
    durations, sizes, dates = [], [], []
    for item in longest:
        minutes, seconds = re.search(r'·\s+(\d+):(\d+)，',item['label']).groups()
        durations.append(int(minutes)*60+int(seconds))
    for item in largest:
        value, unit = re.search(r'([\d.]+) ([KM]iB)',item['label']).groups()
        sizes.append(float(value)*(1024 if unit=='MiB' else 1))
    for item in restored:
        dates.append(re.search(r'\d{4}年\d\d月\d\d日 \d\d:\d\d:\d\d',item['label'])[0])
    require(all(values==sorted(values,reverse=True) for values in (durations,sizes,dates)), '录制库显示顺序异常')
    selected = []
    for seq,record,role in [(211,path,'当前录制'),(213,reference,'对照录制')]:
        items = recordings(seq)
        require([n['value'] for n in items if n['selected']]==selected,'选择前状态不一致')
        target, = [n for n in items if n['value']==record.stem]
        PROCESS['tapped'](rows[seq],target)
        selected.append(record.stem)
        chosen, = [n for n in recordings(215) if n['value']==record.stem]
        require(chosen['selected'] and role in chosen['label'] and f'{record.stat().st_size/2**20:.1f} MiB' in chosen['label'],
                '当前或对照录制的身份与大小不符')
    require([n['value'] for n in recordings(215) if n['selected']]==selected, '对照录制选择数量异常')
    return dict(entries=len(restored), descending=dict(duration=191,size=197,date=210, precision='按页面显示精度核对'),
                search=dict(field_count=1, input=204, result=206, matches=len(filtered), reference_included=True,
                            current_included=False, clear=208, reset=210, restored=len(restored)),
                selection=dict(current_tap=212, reference_tap=214, confirmed=215, compare=218, comparison=220))


def screen_series(path, samples):
    summary = LIB['summary'](path,samples)
    fps, slow, rates, intervals, buckets = [], [], [], [], [0]*4
    with path.open('rb') as stream:
        header = json.loads(next(stream))['session']
        origin = header['started_us']
        sources = segments = missed = 0
        for _,s,streams,reset in ANALYZER['sample_windows'](stream,origin,'primary'):
            t = s['t_us']
            rate = count = None
            if 'screen' in streams:
                sources += 1
                segments += int(reset)
                pairs,boundary,_,_ = streams['screen']
                gaps = [dt for end,dt in pairs if dt>0 and boundary<=end-dt<end<=t]
                if gaps:
                    intervals.extend(gaps)
                    rate = len(gaps)*1e6/sum(gaps)
                    rates.append(rate)
                    count = 0
                    for dt in gaps:
                        lost = ANALYZER['missed_periods'](dt,s['hz'])
                        if lost:
                            missed += lost
                            count += 1
                            buckets[bisect_left((33333,50000,100000),dt)] += 1
            fps.append((t,rate))
            slow.append((t,count))
    require(len(intervals)==summary['intervals'] and sum(buckets)==summary['slow_frames'] and
            missed==summary['missed_refreshes'] and len(fps)==summary['samples'], '屏幕曲线与主来源复算不符')
    duration = sum(intervals)/1e6
    sd = statistics.pstdev(rates)
    low = sorted(rates)[:(len(rates)+19)//20]
    summary.update(screen_fps=len(intervals)/duration, duration_s=duration, slow_pct=100*sum(buckets)/len(intervals),
                   fps_samples=len(rates), screen_samples=sources, screen_segments=segments, fps_sd=sd,
                   fps_cv_pct=100*sd/statistics.fmean(rates), low5=statistics.fmean(low), highest=max(rates),
                   lowest=min(rates), longest_ms=max(intervals)/1000, slow_bins=buckets,
                   first_us=samples[0]['t_us']-origin, last_us=samples[-1]['t_us']-origin, started_utc=header['started_utc'])
    return summary,fps,slow


def replay(current, fps, slow, info):
    texts = labels(180)
    report, = [text for text in texts if 'SHA-256 校验通过' in text]
    times = [datetime.fromisoformat(info[key]).astimezone(timezone(timedelta(hours=8))).strftime('%Y年%m月%d日 %H:%M:%S')
             for key in ('started_utc','ended_utc')]
    require(f'开始 {times[0]} 结束 {times[1]} 时长 02:04' in report and
            f"选中 {current['samples']} / {current['samples']} 个样本 {current['segments']} 个分段 录制丢失 0 "
            f"按刷新率计慢帧 {current['slow_frames']}" in report and
            f"屏幕呈现 {current['screen_fps']:.3f} FPS {current['intervals']} 个间隔 慢帧 {current['slow_frames']} "
            f"错过刷新 {current['missed_refreshes']} 恢复 {current['recovery_intervals']}" in report, '录制报告与复算不符')
    buttons = {n['label']:n['value'] for n in nodes(180) if n['type']=='Button'}
    require(buttons['对照曲线']=='区间慢帧' and '帧率 区间慢帧 本页全部慢帧' in texts and
            any(t.startswith('00:00.011 帧率 不可用 区间慢帧 不可用') for t in texts), '曲线或起始样本不符')
    names = ('不超过 33.333 毫秒','超过 33.333 至 50 毫秒','超过 50 至 100 毫秒','超过 100 毫秒')
    require(all(buttons[k]==f'{v} 个间隔' for k,v in zip(names,current['slow_bins'],strict=True)), '慢帧分布不符')
    image = screen(179)
    counts = [v for _,v in slow if v is not None]
    require(max(counts)==14 and fps[0][1] is None and slow[0][1] is None, '慢帧曲线极值或缺测不符')
    return dict(summary_ax=180, screenshot=179, bins_upper_us=[33333,50000,100000,None],
                slow_counts=current['slow_bins'], peak_per_sample=max(counts),
                fps=curve_matches(image,fps,(93,900,756,1048),'blue',current['highest']),
                slow=curve_matches(image,slow,(93,1118,756,1196),'green',max(counts)),
                scope='主来源全程，包含静止和恢复间隔。截图核对有效点邻域颜色，缺测点不参与。')


def compare(current, reference, proof):
    texts = set(labels(220))
    def relative(us):
        return f'{us//60000000:02d}:{us//1000000%60:02d}.{us%1000000:06d}'
    for data,role in [(current,'当前录制'),(reference,'对照录制')]:
        require(role+' '+data['started_utc'] in texts and
                f"实际 {relative(data['first_us'])} 至 {relative(data['last_us'])} · {data['segments']} 段 "
                f"已选 {data['samples']} / {data['samples']} 个样本 · 有效 {data['valid_samples']} · "
                f"{data['processes']} 个进程 · {data['threads']} 个线程 · CPU 用时 {data['cpu_ms']:.3f} ms" in texts,
                '两份录制的线程汇总或时钟异常')
    require(current['app_fps'] is None and f"平均帧率（FPS），当前 —，对照 {reference['app_fps']:.3f}，差值 —" in texts,
            '应用来源缺测处理异常')
    metrics = [('用时有效样本','valid_samples',0),('累计用时（ms）','cpu_ms',3),('平均帧率（FPS）','screen_fps',3),
               ('最低 5% 均值（FPS）','low5',3),('最高帧率（FPS）','highest',3),('最低帧率（FPS）','lowest',3),
               ('帧率标准差（FPS）','fps_sd',3),('变异系数（%）','fps_cv_pct',3),('最长帧间隔（ms）','longest_ms',3),
               ('帧率有效样本','fps_samples',0),('来源样本','screen_samples',0),('来源分段','screen_segments',0),
               ('有效帧间隔','intervals',0),('间隔总时长（秒）','duration_s',3),('有刷新率的间隔','rated_intervals',0),
               ('物理慢帧','slow_frames',0),('物理慢帧占比（%）','slow_pct',2),('错过刷新','missed_refreshes',0),
               ('恢复间隔','recovery_intervals',0)]
    differences = {}
    for label,key,digits in metrics:
        a,b = current[key],reference[key]
        require(f'{label}，当前 {a:.{digits}f}，对照 {b:.{digits}f}，差值 {b-a:+.{digits}f}' in texts, '对照差值不符 '+label)
        differences[key] = round(b-a,digits)
    return dict(current_ui45=current, reference_ui43=reference, reference_sha256=proof['sha256'],
                reference_minus_current=differences, verified_rows=len(metrics)+1, ax=220)


def verify():
    signed = gate()
    pid = int(small(RUN/'pid.txt').read_text())
    rows, protocol, drags = receipts(pid)
    path, samples, info, start = recording(rows,pid)
    serial = UI['serial_metrics'](RUN)
    trace, display = UI['gpu_trace'](RUN)
    require(all(serial['gpu'][k]==0 for k in ('faults','smmu_fault_samples','restarts','vm_failures')) and
            serial['metal']['bad']==serial['metal']['inflight']==serial['scanout']['gpu_failures']==
            serial['scanout']['cpu_failures']==serial['swaps']['rejected']==0, '图形故障或未完成命令')
    graphics = dict(display_trace=display, **{k:serial[k] for k in ('gpu','metal','scanout','swaps')})
    current,fps,slow = screen_series(path,samples)
    previous, = SESSION['RUN'].glob('*.elishperf')
    earlier, proof = LOAD['recording'](SESSION['RUN'],int(small(SESSION['RUN']/'pid.txt').read_text()))
    require(proof['sha256']==SESSION['RECORD_SHA'] and proof['proof']==read(SESSION['RESULT'])['recording']['proof'] and
            any(s.get('bundle')==GAME for s in earlier) and not any(s.get('bundle')==GAME for s in samples),
            '历史录制或筛选目标不符')
    reference,_,_ = screen_series(previous,earlier)
    files = ('boot.log','console.log','metrics.json','frames.jsonl','scene.json','active-name.txt','pid.txt')
    return dict(run=RUN.name, gate=signed, sha256={name:digest(RUN/name) for name in files}, protocol=protocol,
                recording=info, graphics=graphics, bench=bench(rows), swipes=windows(rows,drags,serial,trace,samples,pid),
                cores=cores(samples,start), replay=replay(current,fps,slow,info), library=library(rows,pid,path,previous),
                comparison=compare(current,reference,proof))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = verify()
    data = SESSION['encoded'](result)
    if args.write:
        require(not RESULT.is_symlink(), '结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes()==data, '存档与离线复算不一致')
    print('回执',result['protocol']['ok'],'逐核连续微秒',result['cores']['continuous_us'],'单线程包含实体与注入触控')
    print(RESULT.name,digest(RESULT))

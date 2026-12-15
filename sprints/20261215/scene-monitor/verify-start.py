import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import runpy

from PIL import Image


HERE = Path(__file__).resolve().parent
REPLAY = runpy.run_path(str(HERE / 'verify-replay.py'))
SESSION, LOAD, PROCESS, UI = (REPLAY[k] for k in ('SESSION','LOAD','PROCESS','UI'))
LOCAL, BUNDLE, small, read, lines, digest, require = (
    REPLAY[k] for k in ('LOCAL','BUNDLE','small','read','lines','digest','require'))
RUN = LOCAL / 'gfx-hil/ui46-library'
RESULT = HERE / 'start-results.json'
IMAGE_SHA = 'ba8b1f24719e2d1e96a04d8b04c2ed12c31adbd57aa9ae4ecd753596db17aded'
BENCH_SHA = '9834bcc3e5e413d9d0a9f733a59e5f9566efdb2f6e48dbb87dc072dfc8ef362c'
RECORD_SHA = '3feefb90bd6fa3b8e0ae604e13b38644e703681b82bc1a0f772019cd44b62597'
LEDGER_SHA = '52b59bc3250237b657e390b0f001bccd52e5b7cbf212f7b01e8cf0535b879fea'


def nodes(seq):
    return read(RUN/f'{seq:03d}.json')['nodes']


def labels(seq):
    return [' '.join(n['label'].split()) for n in nodes(seq) if n['label']]


def gate():
    result = PROCESS['verify_gate']('gfx-scene46',RUN,IMAGE_SHA)
    result.pop('fastboot')
    manifest = read(LOCAL/'images/gfx-scene46/gfx-scene46.manifest.json')
    require(manifest['inputs']['scripts/elish-performance-app/EPInputBench.m']==BENCH_SHA, '计时源码摘要变化')
    log = small(LOCAL/'gfx-work/ui46-library.gate.log').read_text(errors='replace')
    require('scene devices finished' in log and 'capture failed' not in log and 'fastboot returned' in log,
            '缺少采集结束或恢复记录')
    console = small(RUN/'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console, '看门狗运行记录缺失')
    result.update(same_device=True, automatic_return='fastboot', bench_source_sha256=BENCH_SHA,
                  deadline_line=console[:console.index('[c3-gui] watchdog deadline reached')].count('\n')+1)
    return result


def recording(rows, pid):
    path, = RUN.glob('*.elishperf')
    before, initial, after = [set(small(RUN/r['file']).read_text().splitlines()) for r in rows
                              if r['argv']==['ls',UI['HISTORY']]]
    require(before==initial and after-before=={path.name} and not before-after, '本次新增录制不符')
    samples, info = LOAD['recording'](RUN,pid)
    records = list(lines(path))
    header, footer = records[0]['session'], records[-1]
    start, end = header['started_us'], footer['ended_us']
    proof = info['proof']
    require(info['sha256']==RECORD_SHA and proof['samples']==517 and proof['checkpoints']==112 and
            end-start==proof['duration_us']==129122069 and start<=samples[0]['t_us']<samples[-1]['t_us']<=end,
            '录制时钟、检查点或摘要不符')
    info.pop('pid')
    summary,_,_ = REPLAY['screen_series'](path,samples)
    report, = [text for text in labels(180) if 'SHA-256 校验通过' in text]
    stamps = [datetime.fromisoformat(s).astimezone(timezone(timedelta(hours=8))).strftime('%Y年%m月%d日 %H:%M:%S')
              for s in (header['started_utc'],footer['ended_utc'])]
    require(f'开始 {stamps[0]} 结束 {stamps[1]} 时长 02:09' in report and
            f"选中 {summary['samples']} / {proof['samples']} 个样本 {summary['segments']} 个分段 录制丢失 0 "
            f"按刷新率计慢帧 {summary['slow_frames']}" in report and
            f"屏幕呈现 {summary['screen_fps']:.3f} FPS {summary['intervals']} 个间隔 慢帧 {summary['slow_frames']} "
            f"错过刷新 {summary['missed_refreshes']} 恢复 {summary['recovery_intervals']}" in report, '录制回看与原始样本不符')
    info.update(started_utc=header['started_utc'],ended_utc=footer['ended_utc'], file_bytes=path.stat().st_size,
                first_seq=samples[0]['seq'], last_seq=samples[-1]['seq'], first_offset_us=samples[0]['t_us']-start,
                last_offset_us=samples[-1]['t_us']-start, replay_ax=180, primary=summary)
    return samples,info,start


def sensor(samples, pid, cpu, gpu, temperature):
    match, = [s for s in samples if s.get('pid')==pid and s.get('bundle')==BUNDLE and
              all(k in s and f'{s[k]:.1f}'==f'{expected:.1f}' for k,expected in
                  [('cpu_pct',cpu),('gpu_pct',gpu),('temp_c',temperature)])]
    require(max(match['thermal_c'])==match['temp_c'], '温度读数与传感器不一致')
    return dict(seq=match['seq'], t_us=match['t_us'], system_cpu_pct=cpu, system_gpu_pct=gpu, chip_c=temperature)


def progress(samples, pid, threads):
    # 对照原始截图人工读取，完整图片摘要由 requests.jsonl 固定。
    if threads==2:
        active, finished, cpu_rate, copy_rate = 42,79,3551,479.1
        during, after = (22.1,3.5,75.2),(16.6,0.0,74.8)
    else:
        active, finished, cpu_rate, copy_rate = 88,125,1690,480.5
        during, after = (30.6,3.7,76.3),(23.6,0.0,74.4)
    for seq,running in [(active,True),(finished,False)]:
        with Image.open(small(RUN/f'{seq:03d}.png')) as image:
            r,g,b = image.convert('RGB').getpixel((667,1241))
            require((r>b+80 if running else b>r+80), f'负载按钮颜色异常 {seq}')
    first, last = sensor(samples,pid,*during),sensor(samples,pid,*after)
    require(first['t_us']<last['t_us'] and first['system_gpu_pct']>0, '运行及完成页的传感器时序异常')
    return dict(active=active, finished=finished, remaining_s=14, cpu_blocks_per_s=cpu_rate, copy_mib_per_s=copy_rate,
                active_button='停止负载', finished_button='开始负载', active_sensor=first, finished_sensor=last)


def comparison():
    values = {}
    for text in labels(135):
        match = re.fullmatch(r'(.+?)，基准 ([\d.]+) (\S+)，对照 ([\d.]+) \3，差值 ([+\-\d.]+) \3',text)
        if not match:
            continue
        title,left,unit,right,delta = match.groups()
        if title not in ('CPU 工作线程','实际时长','SHA-256 完成','CPU 计算速率','GPU 提交','GPU 完成','有效执行计时',
                         '实际复制量','完成速率','复制速率','跳过','调度迟到','队列等待超时','平均提交耗时','提交至回调','平均执行耗时'):
            continue
        precision = len(left.partition('.')[2])
        a,b,d = map(float,(left,right,delta))
        tolerance = 10**-precision+1e-8 if precision else 0
        require(abs(b-a-d)<=tolerance, '对照差值与显示精度不符 '+title)
        values[title] = dict(one_thread=a, two_threads=b, difference=d, unit=unit)
    require(len(values)==16 and '1 项参数不同 0 项参数缺失' in labels(135), '负载比较项不完整')
    return values


def duration_bounds(seconds, blocks, batches, rates):
    # 对各个显示值按末位半个单位扩展，求三个速率与实际时长共同允许的范围。
    low, high = seconds-.005, seconds+.005
    for quantity,rate,step in [(blocks,rates['CPU 计算速率'],.1),(batches,rates['完成速率'],.01),
                               (8*batches,rates['复制速率'],.01)]:
        low = max(low,quantity/(rate+step/2))
        high = min(high,quantity/(rate-step/2))
    require(0<low<=high, 'CPU 和 GPU 速率与共同计时时长不符')
    return [round(low,7),round(high,7)]


def receipts(pid):
    rows, proof = LOAD['receipts'](RUN,pid,LEDGER_SHA)
    require(len(rows)==221 and digest(RUN/'scene.json')=='2d52989aabbfa99db3ec239640eda78ea70d6efd0b3c9dd5c426fdebb37be35d',
            '采集流程与页面序号不符')
    files = {row['file']:row['seq'] for row in rows}
    marks = {key:files[file] for key,file in read(RUN/'scene.json').items()}
    shots = {seq for seq in marks.values() if rows[seq-1]['argv'][0]=='screenshot'}
    require(len(shots)==len(proof['screenshots_rgb_sha256'])==27, '截图标记不完整')
    controls, closed = {}, []
    for row in rows:
        seq, args = row['seq'], row['argv']
        if args[:2]==['ax','close']:
            closed.append(seq)
        elif args[:2]==['ax','find']:
            title = args[args.index('--label')+1]
            target, = [n for n in nodes(seq) if n['label']==title and n['visible'] and n['enabled'] and
                       n['type']==('SearchField' if seq in (202,207) else 'Button')]
            if rows[seq]['argv'][0]=='tap':
                PROCESS['tapped'](rows[seq],target)
                controls.setdefault(title,[]).append(seq+1)
        elif args[:2]==['ax','input']:
            reply = read(RUN/row['file'])
            require(reply['bundle']==BUNDLE and reply['pid']==pid and reply['verified'] and reply['dispatched'], '输入未确认')
    require(closed==[41,87,157,221] and controls['开始负载']==[40,86] and controls['开始录制']==[7] and
            controls['停止并回看']==[155] and controls['负载记录']==[128], '录制、负载或历史操作顺序异常')
    status, raw = small(RUN/'156.txt').read_text().splitlines()
    check = json.loads(raw)
    require(status=='exit=0' and check['ok'] and not check['recording'] and check['health']['pid']==pid and
            check['health']['bundle']==BUNDLE, '停止录制后服务状态异常')
    proof.update(verified_reply_sha256=len(rows), ok=len(rows), controls=controls, closed=closed, stopped_check=156,
                 pages={key:seq for key,seq in marks.items() if key.isascii()})
    return rows,proof


def bench(samples, info, start, pid):
    history, chosen, compared = map(labels,(130,132,135))
    entries = [i for i,t in enumerate(history) if t=='实际负载'][:2]
    require(len(entries)==2 and [history[i+1] for i in entries]==[t for t in chosen if t.startswith('持续 ')][:2],
            '两份负载记录发生变化')
    columns = comparison()
    result = dict(comparison_ax=135, history_ax=[130,132], comparison=columns,
                  start_rule='镜像对应的 EPInputBench.m 使用 Metal 准备命令的完成回调，确认执行成功后建立共同起点和截止时间，再派发 CPU 工作并安排 GPU 批次。',
                  timing_evidence='实际时长范围由 CPU 计算速率、GPU 批速率、复制速率和时长的显示精度共同约束。录制未提供首个 CPU 计算与首批 GPU 执行的独立时戳。',
                  progress_evidence='运行及结束文字由人工逐张核对。另检查按钮颜色，将全机 CPU、GPU、芯片温度与录制中唯一匹配的样本关联。')
    origin = datetime.fromisoformat(info['started_utc'])
    for key,threads,seq,index in [('two_threads',2,80,entries[1]),('one_thread',1,126,entries[0])]:
        ui = progress(samples,pid,threads)
        data = {name:v[key] for name,v in columns.items()}
        settings = {n['label']:n['value'] for n in nodes(seq) if n['visible'] and n['enabled'] and n['type']=='Button'}
        require(settings['CPU 工作线程']==f'CPU {threads} 线程' and data['CPU 工作线程']==threads and
                settings['每线程目标占空比']=='占空比 50%' and settings['GPU 每批复制量']=='GPU 8 MiB' and
                settings['负载时长']=='15 秒' and '开始负载' in settings, '设置或完成后的按钮不符')
        reason = '已到设定时长' if threads==2 else '芯片温度达到 80 °C'
        duration, blocks, batches = (15.00,61515,900) if threads==2 else (4.10,9117,246)
        heading = history[index-1]
        role = '对照 ' if threads==2 else '基准 '
        require(heading.endswith(' · '+reason) and role+heading in compared and
                (threads==2 or role+heading in chosen), '停止原因或对照顺序不符')
        final = f'{reason} · CPU {blocks} 次 · GPU {batches} 批 · 跳过 0 批'
        require(any(n['visible'] and n['label']==final for n in nodes(seq)), '完成界面与历史记录不符')
        require(data['实际时长']==duration and data['SHA-256 完成']==blocks and data['实际复制量']==8*batches and
                data['GPU 完成']==data['GPU 提交']==data['有效执行计时']==batches and
                data['跳过']==data['调度迟到']==data['队列等待超时']==0, '提交、计时或完成计数不匹配')
        detail = re.fullmatch(rf'持续 {duration:.2f} 秒 CPU {threads} 线程 × 50% SHA-256 {blocks} 次 GPU 每批 8 MiB '
                              rf'完成 {batches} 批 跳过 0 批 调度迟到 0 批 队列等待超时 0 批 平均 ([\d.]+) 批/秒 '
                              rf'提交 ([\d.]+) ms 提交至回调 ([\d.]+) ms GPU 平均执行 ([\d.]+) ms 有效 {batches} 批',
                              history[index+1])
        require(detail and all(abs(float(value)-data[metric])<=tol for value,metric,tol in zip(detail.groups(),
                ('完成速率','平均提交耗时','提交至回调','平均执行耗时'),(.0551,.00551,.00551,.00101),strict=True)),
                '负载历史与对照页面不符')
        low,high = duration_bounds(duration,blocks,batches,data)
        require(low>=15 if threads==2 else high<15, '实际时长与停止原因不符')
        sensors, = [re.fullmatch(r'全机 CPU ([\d.]+)% GPU ([\d.]+)% 芯片 ([\d.]+) °C',text)
                    for text in labels(seq) if text.startswith('全机 CPU ')]
        ui['result_ax'] = seq
        ui['result_sensor'] = sensor(samples,pid,*map(float,sensors.groups()))
        stamp = datetime.strptime(heading.split(' · ')[0],'%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone(timedelta(hours=8)))
        end_second = (stamp-origin).total_seconds()
        active_s = (ui['active_sensor']['t_us']-start)/1e6
        finished_s = (ui['finished_sensor']['t_us']-start)/1e6
        require(end_second-high<=active_s<end_second<finished_s and
                ui['finished_sensor']['t_us']<ui['result_sensor']['t_us'], '运行中及结束的传感器时序异常')
        nearby = [s for s in samples if end_second-high<=(s['t_us']-start)/1e6<end_second+1]
        require(nearby and all(s.get('pid')==pid and s.get('bundle')==BUNDLE and s['temp_c']==max(s['thermal_c'])
                              for s in nearby), '前台或温度覆盖不完整')
        hot = [s for s in nearby if s['temp_c']>=80]
        require(not hot if threads==2 else len(hot)==1 and hot[0]['seq']==260 and hot[0]['temp_c']==80.2,
                '历史结束时间附近的温度与停止原因不符')
        result[key] = dict(requested_seconds=15, duration_display_s=duration, duration_bounds_s=[low,high],
                           completed_requested_duration=threads==2, stop_reason=reason, cpu_threads=threads,
                           duty_pct=50, cpu_sha256_blocks=blocks, batch_mib=8, gpu_completed=batches,
                           gpu_measured=batches, gpu_skipped=0, copied_mib=8*batches, ui=ui,
                           history_end_local=heading.split(' · ')[0], nearby_peak_chip_c=max(s['temp_c'] for s in nearby),
                           thermal_threshold_samples=[dict(seq=s['seq'],offset_us=s['t_us']-start,chip_c=s['temp_c'],
                                                           battery_c=s['battery_temp_c']) for s in hot])
    result['temperature_scope'] = '历史时间精确到秒，按录制起点换算。附近温度取结束秒起点向前覆盖实际时长、向后至该秒末的样本。'
    return result


def verify():
    signed = gate()
    pid = int(small(RUN/'pid.txt').read_text())
    rows, protocol = receipts(pid)
    samples, info, start = recording(rows,pid)
    tests = bench(samples,info,start,pid)
    serial = UI['serial_metrics'](RUN)
    _,display = UI['gpu_trace'](RUN)
    require(all(serial['gpu'][k]==0 for k in ('faults','smmu_fault_samples','restarts','vm_failures')) and
            serial['metal']['bad']==serial['metal']['inflight']==serial['scanout']['gpu_failures']==
            serial['scanout']['cpu_failures']==serial['swaps']['rejected']==0, '图形异常或未完成命令')
    files = ('boot.log','console.log','metrics.json','frames.jsonl','scene.json','active-name.txt','pid.txt')
    return dict(run=RUN.name, gate=signed, sha256={f:digest(RUN/f) for f in files}, protocol=protocol,
                recording=info, bench=tests, display_trace=display,
                graphics={k:serial[k] for k in ('gpu','metal','scanout','swaps')})


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = verify()
    data = SESSION['encoded'](result)
    if args.write:
        require(not RESULT.is_symlink(),'结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes()==data,'存档与离线复算不一致')
    for key in ('two_threads','one_thread'):
        run = result['bench'][key]
        print(key,run['stop_reason'],f"{run['duration_display_s']:.2f} 秒",'CPU',run['cpu_sha256_blocks'],'GPU',run['gpu_completed'])
    print('回执',result['protocol']['ok'],'返回 fastboot',result['gate']['returned'])
    print(RESULT.name,digest(RESULT))

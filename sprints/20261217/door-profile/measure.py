import csv
import json
import math
from pathlib import Path
import re
import runpy
import statistics
import subprocess
import sys
from collections import Counter,defaultdict
from itertools import groupby

root=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root/'scripts/elish-hil'),str(root/'scripts/elish-performance-app')]
from device import RUNS,digest,read,require,watchdog
from analyze import FrameStats,distribution
formal=runpy.run_path(str(root/'sprints/20261216/r45-watchdog-900/frames.py'))['measure']

game=re.compile(r'\[elish-game-frame\] pid=(\d+) seq=(\d+) us=(\d+) schedule=(\d+) gpu=(\d+) draws=(\d+) flags=(\d+)')
thermal=re.compile(r'\[elish-cpufreq\] tsens_deci_c=(-?\d+),(-?\d+) thermal_valid=(\d+) throttle=(\d+) ')
cpu=re.compile(r' d([012])=\d+/(\d+)MHz')
swap=re.compile(r'\[c3-swap-us\] n=(\d+) submit=(\d+) offer=(\d+) done=(\d+) ')
bytes_per_pixel={10:1,11:1,25:2,55:4,80:4,81:4,90:4,92:4,115:8,250:2,252:4,253:1}

def mean(v):
    return round(statistics.mean(v),3)

def median(v):
    return round(statistics.median(v),3)

def fields(line):
    result={}
    for pair in line.split()[1:]:
        key,val=pair.split('=',1)
        result[key]=int(val) if key!='hash' and val.lstrip('-').isdecimal() else val
    return result

def work_cost(logs,passes,meters,start,end):
    records=defaultdict(dict)
    for line in logs:
        if not line.startswith(('detail alu ','detail traffic ')):continue
        v=fields(line[7:])
        row=records[v['seq']]
        require(row.setdefault(line.split()[1],v)==v,'硬件计数快照不一致')
    if not records:return None
    grouped=defaultdict(dict)
    incomplete=set()
    for p in passes:
        seq=p['seq']
        if seq not in records or not start<=p['time']<end:continue
        row=records[seq]
        if seq not in meters or len(row)!=2:
            incomplete.add(seq)
            continue
        w=row['alu']|row['traffic']
        require(not seq&224 and p['draws']>=10 and p['end']>p['begin']>0,'计数抽样步骤异常')
        meter=meters[seq]
        x,y=map(int,meter['cycles'].split('/'))
        a,b=map(int,meter['ticks'].split('/'))
        if y<=x or b<=a or not w['quads'] or not w['busy'] or max(w.values())>=1<<48:
            incomplete.add(seq)
            continue
        area=math.prod(map(int,p['size'].split('x')))
        # Mesa fd_pps_a6xx.cc 按四个片段一组计数，UCHE 每个总线传输单位为 32 字节。
        pixels=w['quads']*4
        v=dict(us=p['end']-p['begin'],mhz=19.2*(y-x)/(b-a),draws=p['draws'],per_sample=meter['perSample'],
               fragments=pixels,fragments_per_pixel=pixels/area,texels_per_fragment=w['out']/pixels,
               alu_per_quad=(w['full']+w['half']/2)/w['quads'],tp_read_bytes=w['tpBeats']*32,
               **{k:n for k,n in w.items() if k!='seq'})
        if 'ordered' in meter:
            require(0<=meter['ordered']<=p['draws'],'管线顺序计数异常')
            v['ordered']=meter['ordered']
        key=(p['size'],p['samples'],p['hash'],p['color'])
        require(grouped[key].setdefault(seq,v)==v,'同一步骤出现多组硬件读数')
    groups=[]
    for (size,samples,shader,color),rows in sorted(grouped.items()):
        values=list(rows.values())
        groups.append(dict(size=size,samples=samples,shader=shader,color=color,sequence=sorted(rows),
                           median={k:median(v[k] for v in values) for k in values[0]}))
    return dict(groups=groups,incomplete=sorted(incomplete))

def queue_cost(events,completions,start,end):
    flow=[]
    times=defaultdict(list)
    for r in events:
        line=r['detail']
        if not start<=r['ticks']/19.2<end:continue
        if line.startswith('detail flow '):
            flow.append(fields(line[7:]))
        if not line.startswith('detail threads '):continue
        words=line.split()
        info=fields(' '.join(words[1:5]))
        t=info['time']
        a=t-info['span']
        if a<start or t>end:continue
        n=sum(a<=c<t for c in completions)
        if not n:continue
        times['process'].append(info['total']/n)
        for name in ('encoder','graphics','main','runtime','worker','encoderSystem','graphicsSystem'):
            values=[int(v.split('=')[1]) for v in words[5:] if v.startswith(name+'=')]
            if values:times[name].append(sum(values)/n)
    if not flow:return None
    require(len(flow)>1 and all(b['time']>a['time'] for a,b in zip(flow,flow[1:])),'提交快照序列异常')
    counters=('submit','done','failed','exits','blocks','returns','batches','drained','waitUs','schedUs','resUs')
    counts={}
    for key in counters:
        rows=[v[key] for v in flow if key not in ('batches','drained') or v['batches']]
        if not rows:continue
        require(all(b>=a for a,b in zip(rows,rows[1:])),'累计值不连续 '+key)
        counts[key]=rows[-1]-rows[0]
    pairs=[('submit','done'),('done','exits'),('blocks','returns'),('batches','drained')]
    return dict(samples=len(flow),window_us=[flow[0]['time'],flow[-1]['time']],delta=counts,
                outstanding={a:max(v[a]-v[b] for v in flow) for a,b in pairs},
                cpu_us_per_completion={k:distribution(v,pacing=True) for k,v in times.items()})

def attachment_cost(rows):
    costs=Counter()
    for a in rows:
        require(a['format'] in bytes_per_pixel and a['level']==0 and a['load'] in range(3)
                and a['store'] in range(4) and a['samples'] in (1,2,4),'未知附件操作')
        w,h=map(int,a['size'].split('x'))
        footprint=w*h*bytes_per_pixel[a['format']]
        costs[['discard','load','clear'][a['load']]]+=1
        costs['memoryless']+=int(a['memory']==3)
        costs['load_bytes']+=footprint*a['samples']*(a['load']==1)
        costs['store_bytes']+=footprint*a['samples']*(a['store'] in (1,3))
        costs['store']+=int(a['store'] in (1,3))
        if a['store'] in (2,3):
            require(a['resolve'] and a['target']==a['size'] and a['rlevel']==0,'未知解析目标')
            costs['resolve_bytes']+=footprint
            costs['resolve']+=1
    return {k:costs[k] for k in ('discard','load','clear','store','resolve','memoryless','load_bytes','store_bytes','resolve_bytes')}

def pass_meters(cluster,meters):
    matching=[(p,meters[p['seq']]) for p in cluster if p['seq'] in meters]
    if not matching:return {}
    clocks=[]
    skipped=0
    for p,v in matching:
        require(0<=v['perSample']<=p['draws'] and not v['linear']&v['ubwc'],'附件或逐采样计数异常')
        if p['draws']<10:continue
        x,y=map(int,v['cycles'].split('/'))
        a,b=map(int,v['ticks'].split('/'))
        # 命令处理器先后读取两个计数器，只取参考时钟跨度至少 1 毫秒的区间。
        if not (0<x<y and 0<a<b and b-a>=19200):
            skipped+=1
            continue
        clocks.append(((b-a)/19.2,19.2*(y-x)/(b-a)))
    stats=dict(n=len(matching),short_or_invalid=skipped,
               **{k:sorted({v[k] for _,v in matching}) for k in ('linear','ubwc','perSample')})
    if any('ordered' in v for _,v in matching):
        require(all(0<=v['ordered']<=p['draws'] for p,v in matching),'管线顺序计数异常')
        stats.update(ordered_draws=sum(v['ordered'] for _,v in matching),
                     total_draws=sum(p['draws'] for p,_ in matching))
    if any('lateZ' in v for _,v in matching):
        require(all(0<=v['lateZ']<=p['draws'] for p,v in matching),'深度状态计数异常')
        stats['late_z_changes']=sum(v['lateZ'] for _,v in matching)
    if clocks:
        stats['cp_mhz']=distribution([f for t,f in clocks],pacing=True)
        stats['cp_span_us']=distribution([t for t,f in clocks],pacing=True)
    return {'meter':stats}

def per_pass(rows,targets,meters):
    steps=defaultdict(list)
    for a in targets:steps[a['pass']].append(a)
    count=len(steps)
    require(count and sorted(steps)==list(range(1,count+1)) and len({a['cb'] for a in targets})==1,'附件记录缺失')
    sizes=[v[0]['size'] for _,v in sorted(steps.items())]
    require([a['pass'] for a in targets if a['screen']]==[count] and steps[count][0]['screen']==1,'显示目标异常')
    for j,items in steps.items():
        require(len({a['slot'] for a in items})==len(items) and
                all(a['size']==sizes[j-1] and a['samples']==items[0]['samples'] for a in items),'附件大小或采样数不一致')
    frames=[]
    between=[]
    # 并行编码时记录顺序可以跨帧，只在序号连续的区间内按 GPU 时间还原执行顺序。
    ordered=sorted(rows.values(),key=lambda r:r['seq'])
    groups=groupby(enumerate(ordered),key=lambda x:x[1]['seq']-x[0])
    for _,group in groups:
        batch=sorted((r for i,r in group),key=lambda r:r['begin'])
        require(all(b['begin']>=a['end'] for a,b in zip(batch,batch[1:])),'步骤计时重叠')
        prev=None
        for pos,start in enumerate(batch):
            if start['size']!=sizes[0] or (prev is not None and pos<prev+count):continue
            frame=batch[pos:pos+count]
            if [r['size'] for r in frame]!=sizes:continue
            if prev is not None and pos==prev+count:between.append(frame[0]['begin']-batch[pos-1]['end'])
            frames.append(frame)
            prev=pos
    for frame in frames:
        require(all(p['mode'] in (0,1,2) and p['end']>p['begin']>0 for p in frame),'步骤时间错误')
        for j,p in enumerate(frame,1):
            colors=[a for a in steps[j] if a['slot']<8]
            require(p['color']==len(colors) and (not colors or p['samples']==colors[0]['samples']),'颜色附件或采样数变化')
    require(frames,'没有完整的 Turnip 帧')
    out=[]
    extra=('tiles','bin') if 'tiles' in frames[0][0] else ()
    for i,cluster in enumerate(zip(*frames)):
        gaps=[f[i]['begin']-f[i-1]['end'] for f in frames] if i else [0]
        host=[f[i]['time']-f[i-1]['time'] for f in frames] if i else [0]
        out.append(dict(index=i+1,size=sizes[i],modes=Counter(p['mode'] for p in cluster),
                        gpu_median_us=median(p['end']-p['begin'] for p in cluster),
                        gap_before_median_us=median(gaps),host_before_median_us=median(host),
                        **{k:sorted({p[k] for p in cluster}) for k in
                        ('samples','flags','hash','fs','tex','sy','ss','waves','regs','draws','verts','fmt','bw','ds',*extra)},
                        attachments=steps[i+1],cost=attachment_cost(steps[i+1]),**pass_meters(cluster,meters)))
    modes=[Counter(p['mode'] for p in frame) for frame in frames]
    gaps=[sum(b['begin']-a['end'] for a,b in zip(f,f[1:])) for f in frames]
    require(between and min(between)>=0,'缺少相邻完整帧')
    require(count==26 and sizes[8]==sizes[7] and sizes[3]==sizes[12]==sizes[13],'渲染顺序变化')
    costs=[sorted((p['end']-p['begin'] for p in f),reverse=True) for f in frames]
    return dict(canvas=sizes[-1],pass_count=count,complete=len(frames),sequence=[f[0]['seq'] for f in frames],
                canvas_steps=[i+1 for i,s in enumerate(sizes) if s==sizes[-1]],
                gmem=sorted({m[0] for m in modes}),sysmem=sorted({m[1]+m[2] for m in modes}),
                pass_span_median_us=median(f[-1]['end']-f[0]['begin'] for f in frames),
                pass_sum_median_us=median(sum(p['end']-p['begin'] for p in f) for f in frames),
                remaining_after_top3_us=median(sum(c[3:]) for c in costs),
                remaining_after_largest_us=median(sum(c[1:]) for c in costs),
                copy_gaps_us=median(sum(f[i]['begin']-f[i-1]['end'] for i in (4,12,13)) for f in frames),
                host_span_median_us=median(f[-1]['time']-f[0]['time'] for f in frames),
                between_frames_us=between,between_median_us=median(between),
                gap_median_us=median(gaps),attachment_cost=attachment_cost(targets),steps=out)

def totals(frames):
    delta=[b[1]-a[1] for a,b in zip(frames,frames[1:])]
    require(all(b[0]==a[0]+1 and b[1]>a[1] for a,b in zip(frames,frames[1:])),'完成序号或时钟不连续')
    require(all(r[-1]==7 and r[3]>0 and r[4]>0 for r in frames),'调度、GPU 或绘制数据不完整')
    stats=FrameStats()
    for i,t in enumerate(delta):stats.add(t,0,60,False,i>0)
    slow=sorted(delta,reverse=True)
    def low(f):return round(1e6/statistics.mean(slow[:math.ceil(len(delta)*f)]),3)
    return dict(n=len(frames),seq=[frames[0][0],frames[-1][0]],fps=round(1e6*len(delta)/sum(delta),3),
                low_1=low(.01),low_01=low(.001),frame_us=distribution(delta,pacing=True),
                completion=stats.report(60),gpu_us=distribution([r[3] for r in frames],pacing=True),
                schedule_us=distribution([r[2] for r in frames],pacing=True),draws=mean(r[4] for r in frames))

def segment(raw,pid,start,end,*,idle_tail_us=0):
    frames=[]
    sensors=[]
    pending=[]
    swaps=[]
    prev=None
    for line in raw.splitlines():
        m=game.fullmatch(line)
        if m:
            row=tuple(map(int,m.groups()[1:])) if int(m[1])==pid else None
            if prev and row and row[0]==prev[0]+1 and 0<row[1]-prev[1]<500000:
                sensors.extend((prev[1],row[1],*s) for s in pending)
            pending.clear()
            prev=row
            if row and start<=row[1]<end:frames.append(row)
        t=thermal.match(line)
        if prev and t:
            mhz=dict(cpu.findall(line))
            pending.append((*map(int,t.groups()),[int(mhz[str(i)]) for i in range(3)]))
        s=swap.match(line)
        if s and start<=int(s[4])<end:swaps.append(int(s[1]))
    require(len(frames)>2 and frames[0][1]-start<500000 and end-frames[-1][1]-idle_tail_us<500000,'计时时段内缺少游戏完成事件')
    if idle_tail_us:require(end-frames[-1][1]==idle_tail_us,'停帧时长与串口不符')
    result=totals(frames)
    require(swaps and swaps==list(range(swaps[0],swaps[-1]+1)),'合成事件有缺失')
    matched=defaultdict(list)
    for x,y in zip(sensors,sensors[1:]):
        if x[1]>end or y[0]<start:continue
        if x[4]==y[4]==1 and x[5]==y[5] and y[1]-x[0]<=4_000_000:
            matched[x[5]].extend((b[1]-a[1],b[3],b[2]) for a,b in zip(frames,frames[1:])
                                 if x[1]<=a[1]<b[1]<=y[0])
    sample=[s for s in sensors if start<=s[0]<s[1]<end and s[4]]
    require(sample,'缺少有效温度')
    result.update(window_us=[start,end],last_to_end_us=end-frames[-1][1],completion_rate=round(len(frames)*1e6/(end-start),3),
                  compositor_count=len(swaps),compositor_rate=round(len(swaps)*1e6/(end-start),3),
                  tsens_c=[[min(s[i] for s in sample)/10,max(s[i] for s in sample)/10] for i in (2,3)],
                  cpu_mhz=[sorted({s[6][i] for s in sample}) for i in range(3)],
                  throttle_samples=Counter(s[5] for s in sample),same_throttle={k:dict(n=len(v),gpu_us=mean(x[1] for x in v),
                  fps=round(1e6/statistics.mean(x[0] for x in v),3),schedule_us=mean(x[2] for x in v)) for k,v in matched.items() if v})
    return result

def analyze(folder,raw,window,profile,stages):
    pid=window['pid']
    start,=[int(m) for m in re.findall(r'\[c3-window\] event=start name='+re.escape(window['window'])+r' us=(\d+) ',raw)]
    end,=[int(m) for m in re.findall(r'\[c3-window\] event=end name='+re.escape(window['window'])+r' us=(\d+) start_us='+str(start)+r' ',raw)]
    completions=[int(m[3]) for line in raw.splitlines() if (m:=game.fullmatch(line)) and int(m[1])==pid and start<=int(m[3])<=end]
    tail=end-completions[-1]
    interrupted=tail>=1_000_000
    for shot in window['samples']:
        require(shot['pid']==pid and shot['sha256']==digest(folder/shot['file']),'截图或进程变化')
    events=[r for r in read(profile) if r['pid']==pid]
    logs=[r['detail'] for r in events]
    calibration=[r['ticks']/19.2-fields(r['detail'])['uptime'] for r in events if r['detail'].startswith('pacing time=')]
    require(calibration and abs(median(calibration))<2000,'设备时钟不一致')
    failures=[round(r['ticks']/19.2) for r in events if 'OutOfMemory(Device)' in r['detail']]
    pacing=[fields(s) for s in logs if s.startswith('pacing time=')]
    passes=[fields(s) for s in logs if s.startswith('render seq=')]
    meters={}
    for line in logs:
        if not line.startswith('detail meter '):continue
        v=fields(line[7:])
        require(meters.setdefault(v['seq'],v)==v,'同一渲染步骤的计数器读数不一致')
    target=[fields(s) for s in logs if s.startswith('attachment cb=')]
    result=[]
    for stage in stages:
        ticks=[r['uptime'] for r in pacing if r['state']==stage]
        require(ticks,'缺少阶段时间')
        if interrupted and window['window']=='door-samples2':
            b=completions[-1]+1
            a=b-32000000
            require(start<=a and max(ticks)<b,'停帧前区间异常')
        elif window['window']=='door-repeat4':
            b=max(ticks)
            a=b-32000000
            require(start<=min(ticks)<=a-4000000 and b<=end,'热启动采样时长不足')
        else:
            a=max(min(ticks)+10000000,start+1000000)
            b=a+32000000
            require(b<=end and max(ticks)>=b and not any(a<=r['uptime']<b and r['state']!=stage for r in pacing),'阶段不连续')
        rows={p['seq']:p for p in passes if p['stage']==stage and a<=p['time']<b}
        attachments=[r for r in target if r['stage']==stage]
        shots=[r for r in window['samples'] if a<=start+(r['host_ns']-window['start_ns'])//1000<b]
        proof=[r['file'] for r in shots]
        require(len({r['sha256'] for r in shots})>=2,'缺少动态画面')
        if window['window']=='door-repeat4' and any(not r['matched'] for r in shots):
            return dict(input=digest(profile),pid=pid,window=[start,end],completions=len(completions),
                        rejected_screens=[r['file'] for r in shots if not r['matched']],stages=[])
        if window['window'].startswith(('door-samples','door-repeat')):
            require(all(r['matched'] for r in shots),'画面匹配失败')
        stats=dict(stage=stage,screens=proof,oom_us=[t for t in failures if a<=t<b],
                   **segment(raw,pid,a,b),**per_pass(rows,attachments,meters))
        require(all(r['requested']==60 and r['view']=='1280x800' for r in pacing if a<=r['uptime']<b),
                '帧率请求或视图变化')
        require(stats['steps'][-1]['samples']==[1],'输出目标采样数变化')
        hosts=[fields(r['detail'][7:]) for r in events if a<=r['ticks']/19.2<b and r['detail'].startswith('detail host ')]
        if hosts:
            valid=[h for h in hosts if h['same']==1 and 0<h['cpu']<=h['age']+1000]
            stats['host_invalid']=[h for h in hosts if h not in valid]
            require(valid,'无有效的同线程 CPU 记录')
            stats['host_us']={k:distribution([h[k] for h in valid],pacing=True) for k in ('age','cpu','scheduled','gpu')}
        result.append(stats)
    summary=dict(input=digest(profile),pid=pid,window=[start,end],idle_tail_us=tail,interrupted=interrupted,
                 completions=len(completions),oom_us=failures,stages=result)
    queue=queue_cost(events,completions,start,end)
    if queue:summary['queue']=queue
    work=work_cost(logs,passes,meters,start,end)
    if work:summary['work']=work
    lowering=[fields(r['detail'][7:]) for r in events if start<=r['ticks']/19.2<end and r['detail'].startswith('detail lowering ')]
    if lowering:summary['lowering']=dict(count=len(lowering),first=lowering[0],last=lowering[-1])
    refusals=[int(n) for n in re.findall(r'\[c3-gpu-memory\].*? refused=(\d+)',raw.split('event=start name='+window['window']+' ')[0])]
    during=raw.split('event=start name='+window['window']+' ')[1].split('event=end name='+window['window']+' ')[0]
    summary['refused_before']=refusals[-1]
    summary['refused_end']=max(map(int,re.findall(r'\[c3-gpu-memory\].*? refused=(\d+)',during)))
    if interrupted:
        quiet=[fields(r['detail']) for r in events if r['detail'].startswith('sample ms=')
               and completions[-1]+1_000_000<r['ticks']/19.2<end]
        require(len(quiet)>=2,'停帧后的线程采样不足')
        summary['stopped']=dict(count=len(quiet),**{k:sorted({r[k] for r in quiet})
            for k in ('pc','pending','submit','done','failed','draw')})
        cursor=[r['detail'] for r in events if r['detail'].startswith('detail cursor')
                and completions[-1]+1_000_000<r['ticks']/19.2<end]
        if cursor:summary['stopped']['cursor']=cursor
    return summary

def scene(folder,window,reference=RUNS/'door73i/117.png'):
    original,=[json.loads(s) for s in (reference.parent/'door-samples.jsonl').read_text().splitlines()
               if json.loads(s)['file']==reference.name]
    require(digest(reference)==original['sha256'],'参照截图变化')
    def distance(a,b,roi):
        return float(subprocess.check_output(['magick',a,b,'-crop',roi,'+repage','-metric','RMSE',
                                             '-compare','-format','%[distortion]','info:']))
    scores=[]
    movement=[]
    last=None
    for r in window['samples']:
        path=folder/r['file']
        scores.append([distance(path,reference,roi) for roi in ('100x128+150+256','190x38+24+580','48x106+8+265','400x640+0+0')])
        if last:movement.append(distance(path,last,'370x200+15+46'))
        last=path
    maximum=list(map(max,zip(*scores)))
    return dict(reference=original['sha256'],worst_rmse=maximum,motion=[min(movement),max(movement)],
                motion_detected=all(.005<m<.16 for m in movement))

def direct(profile,pid,start,end):
    rows=[fields(r['detail'][7:]) for r in profile if r['pid']==pid and start<=r['ticks']/19.2<end
          and r['detail'].startswith('detail direct ')]
    require(len(rows)>=2,'直接复制读数不足')
    diffs={k:rows[-1][k]-rows[0][k] for k in ('depth','stencil','bytes','commit')}
    require(all(n>0 for n in diffs.values()),'未确认直接复制')
    return dict(count=len(rows),delta=diffs,per_commit={k:round(v/diffs['commit'],3) for k,v in diffs.items() if k!='commit'})

def image_digest(path):
    receipt=path.parent/'artifact.json'
    archive=path.parent/'archive.json'
    if not archive.exists() and not receipt.exists():return digest(path)
    require(archive.exists()!=receipt.exists(),'镜像归档记录重复')
    import hashlib
    sys.path.insert(0,str(root/'.local/elish-display/sprint-20261130/hil-run10/audit-tools/python'))
    if archive.exists():
        import compact
        data,spec=compact.restored(path)
    else:
        import artifact
        spec=read(receipt)
        data=artifact.restored(path,spec['image'])
    manifest=read(path.parent/(path.parent.name+'.manifest.json'))
    require(manifest['image']==path.name and manifest['image_sha256']==spec['image']
            and read(path.parent/'invariants-receipt.json')['candidate_sha256']==spec['image'],'镜像归档身份异常')
    require(len(data)==manifest['image_bytes'],'镜像归档长度异常')
    return hashlib.sha256(data).hexdigest()

def session_inputs(name):
    require(Path(name).name==name and name not in ('','.','..'),'场次名无效')
    folder=RUNS/name
    raw=(folder/'console.log').read_text(errors='replace')
    require(raw.count('[gpu] GX on perf 7 freq 670000000 Hz vote 0 ')==raw.count('[gpu] GX on perf ')==1,'GPU 启动频率变化')
    watchdog.check_serial(raw,900)
    result=read(folder/'result.json')
    require(result['returned'] and result['watchdog'],'设备未正常恢复')
    info=result['image']
    gate=read(root/Path(info['path']).parent/name/'pregate.json')
    require(gate['status']==gate['stage3_status']=='PASS' and gate['closed_inventory_count']==gate['verified_patch_count']
            and info['sha256']==image_digest(root/info['path']) and info['watchdog_seconds']==900,'镜像或门禁异常')
    session,=root.glob('sprints/*/live-upstream-'+name+'/session.json')
    record=read(session)
    require(record['image']==info and record['commit']==gate['git_head'],'门禁和真机会话不匹配')
    boot=(folder/'boot.log').read_text().splitlines()
    require('reboot_request_ns' not in read(folder/'timing.json') and 'fastboot 551038f4 product: elish' in boot[-3]
            and '18d1:d00d' in boot[-2] and 'returned boot_ok_ns' in boot[-1],'缺少自动返回凭据')
    for file,sha in result['files'].items():
        require(digest(folder/file)==sha,'采集文件摘要变化 '+file)
    app=read(folder/'app.json')
    require((app['version'],app['build'])==('7.3.0','1277'),'应用版本变化')
    refused=max(map(int,re.findall(r'\[c3-gpu-memory\].*? refused=(\d+)',raw)))
    out=dict(image=info['sha256'],commit=gate['git_head'],verified_patches=gate['verified_patch_count'],
             log=digest(folder/'console.log'),problem=result['problem'],gpu_request_mhz=670,
             receipt=digest(folder/'result.json'),session=digest(session),
             reports=read(folder/'door-state/new-reports.json'),
             gpu=read(folder/'metrics.json')['gpu'],memory_refusals=refused,runs=[])
    return folder,raw,result,out

def run(name):
    folder,raw,result,out=session_inputs(name)
    require(not result['faults'] and out['gpu']['restarts']==0,'设备记录了故障或 GPU 重启')
    info=result['image']
    if (folder/'door-window.json').exists():
        require(not result['problem'],'观测异常')
        w=read(folder/'door-window.json')
        actual=formal(folder,'door-samples.jsonl',False,None,None,None)
        start,end=actual['start_us'],actual['end_us']
        out['formal']=actual
        image=Path(info['path']).parent
        manifest=read(root/image/(image.name+'.manifest.json'))
        require(manifest['image_sha256']==info['sha256'] and manifest['commit']==out['commit'],'构建清单变化')
        patches={Path(p).name for p in manifest['inputs'] if p.endswith('.patch')}
        reference='door73p/110.png' if 'metal-door-flow.patch' in patches else 'door73i/117.png'
        out['scene']=scene(folder,w,RUNS/reference)
        out['full_window']=segment(raw,w['pid'],start,end,idle_tail_us=actual['last_completion_to_end_us'])
        require(actual['completions']==out['full_window']['n'] and actual['panel_hz']==120,'计数或刷新率变化')
        profile=folder/'door-state/profile.json'
        events=read(profile)
        if 'metal-door-aspect.patch' in patches:
            out['direct']=direct(events,w['pid'],start,end)
            data=analyze(folder,raw,w,profile,[1])
            frame,=data['stages']
            require(frame['canvas']=='2560x1600' and frame['steps'][8]['samples']==[4],'原生配置变化')
            require('tiles' in frame['steps'][8] and 'host_us' in frame,'缺少分块或线程记录')
            out['runs'].append(data)
            if (folder/'repeat4-window.json').exists():
                warm=read(folder/'repeat4-window.json')
                require(warm['pid']!=w['pid'] and warm['window']=='door-repeat4','复测进程异常')
                repeat=analyze(folder,raw,warm,folder/'repeat4/profile.json',[1])
                if 'rejected_screens' in repeat:out['rejected_repeat']=repeat
                else:out['runs'].append(repeat)
    elif (folder/'repeat4-window.json').exists() and not (folder/'door-ready.json').exists():
        require(result['problem'] and (folder/'observe-error.txt').exists(),'缺少异常窗口记录')
        warm=read(folder/'repeat4-window.json')
        matches=[json.loads(line) for line in (folder/'ui-match.jsonl').read_text().splitlines()]
        failed=[r for r in matches if r['stage']=='door']
        require(failed and not any(r['matched'] for r in failed),'开门阶段已匹配')
        cold=read(folder/'door-state/profile.json')
        pid,={e['pid'] for e in cold if 'OutOfMemory(Device)' in e['detail']}
        require(pid!=warm['pid'] and warm['window']=='door-repeat4','诊断复测进程异常')
        out['rejected_launch']=dict(pid=pid,unmatched=len(failed),input=digest(folder/'door-state/profile.json'),
            oom_messages=sum('OutOfMemory(Device)' in e['detail'] for e in cold if e['pid']==pid))
        out['runs'].append(analyze(folder,raw,warm,folder/'repeat4/profile.json',[1]))
    elif (folder/'sweep-window.json').exists():
        w=read(folder/'sweep-window.json')
        require(not result['problem'] and w['window']=='door-sweep' and len(w['samples'])==21 and w['duration_s']>=300,'画布诊断窗口不完整')
        out['runs'].append(analyze(folder,raw,w,folder/'door-state/profile.json',[1,2,3,4]))
        require([(s['canvas'],s['steps'][8]['samples']) for s in out['runs'][0]['stages']]==
                [(canvas,[4]) for canvas in ('2560x1600','1280x800','640x400','2560x1600')],'画布阶梯不符')
    else:
        require(result['problem'] and (folder/'observe-error.txt').exists(),'缺少中断记录')
        for tag,step in [('samples2',2),('samples1',1),('repeat2',2)]:
            w=read(folder/(tag+'-window.json'))
            require(w['window']=='door-'+tag,'采样诊断窗口不完整')
            data=analyze(folder,raw,w,folder/tag/'profile.json',[step])
            frame,=data['stages']
            require(frame['canvas']=='2560x1600' and frame['steps'][8]['samples']==[step],'采样配置不符')
            out['runs'].append(data)
    return out

def export_passes():
    writer=csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['run','pid','stage','canvas','complete_frames','pass','target','samples','mode',
                     'tiles','hw_binning','median_gpu_us','median_gap_before_us','draws_min','draws_max',
                     'verts_min','verts_max','max_fs_instr','fs_tex','max_waves','max_gpr','shader_hash',
                     'load','store','clear','resolve','memoryless','load_bytes','store_bytes','resolve_bytes'])
    for name in ('door73m','door73n','door73o'):
        for session in run(name)['runs']:
            for s in session['stages']:
                for p in s['steps']:
                    modes={'GMEM' if m==0 else 'Sysmem' for m in p['modes']}
                    def entries(key):
                        return '|'.join(map(str,p.get(key,[])))
                    writer.writerow([name,session['pid'],s['stage'],s['canvas'],s['complete'],p['index'],p['size'],
                        p['attachments'][0]['samples'],'|'.join(sorted(modes)),entries('tiles'),entries('bin'),
                        p['gpu_median_us'],p['gap_before_median_us'],min(p['draws']),max(p['draws']),
                        min(p['verts']),max(p['verts']),*[entries(k) for k in ('fs','tex','waves','regs','hash')],
                        *[p['cost'][k] for k in ('load','store','clear','resolve','memoryless','load_bytes','store_bytes','resolve_bytes')]])

if __name__=='__main__':
    arg,=sys.argv[1:]
    if arg=='--passes':export_passes()
    else:print(json.dumps(run(arg),ensure_ascii=False,indent=2,allow_nan=False))

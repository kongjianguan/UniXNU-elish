import json
import sys
from pathlib import Path

import measure as m
from device import digest,metrics,read,require

def restart_events(lines,pid,*additional):
    last=None
    frames=[]
    events=[]
    pids={pid,*additional}
    current=None
    for i,line in enumerate(lines):
        if (p:=m.game.fullmatch(line)) and int(p[1]) in pids:
            if current!=int(p[1]):
                current=int(p[1])
                frames=[]
            frames.append((int(p[2]),int(p[3])))
        error=metrics['FAULT'].fullmatch(line)
        if not error:continue
        n=int(error[2])
        if n>len(events):
            stall=metrics['STALL'].fullmatch(lines[i-1])
            require(stall and n==len(events)+1 and last is not None,'缺少相邻重启采样')
            first=next(((j,(int(p[2]),int(p[3]))) for j in range(i+1,len(lines))
                        if (p:=m.game.fullmatch(lines[j])) and int(p[1])==current),None)
            nearby=frames+[first[1]] if first else frames
            require(len(nearby)>=2,'缺少同一进程的相邻出帧记录')
            gap=max((b[1]-a[1],a,b) for a,b in zip(nearby,nearby[1:]))
            require(gap[1][0]+1==gap[2][0] and gap[0]>0,'采样间隔异常')
            end=first[0]+1 if first and gap[2]==first[1] else i+1
            events.append(dict(pid=current,lines=[last+1,end],restart_line=i+1,fence=int(stall[1]),gap_us=gap[0],
                               before=gap[1],after=gap[2],status=lines[i-1:i+1]))
        last=i
        frames=frames[-1:]
    return events

def recovered_range(active,after=0):
    timing=[m.fields(e['detail']) for e in active if e['detail'].startswith('pacing time=')]
    i=next(j for j,p in enumerate(timing) if p['state']==1)
    require(all(p['state']==0 for p in timing[:i]),'准备阶段异常')
    require(all(p['state']==1 and p['requested']==60 and p['view']=='1280x800' for p in timing[i:]),'画布或帧率请求变化')
    samples=[p['uptime'] for p in timing[i:] if p['uptime']>after]
    require(len(samples)>1 and all(a<b for a,b in zip(samples,samples[1:])),'缺少恢复后连续计时')
    return samples[0],samples[-1]

def during_launch(folder,raw,result,out):
    require(result['problem'] and (folder/'observe-error.txt').exists(),'缺少启动故障凭据')
    shots=[json.loads(s) for s in (folder/'diagnostic.jsonl').read_text().splitlines()]
    pid,=shots[0]['pids']
    require(not (folder/'door-ready.json').exists() and not (folder/'door-window.json').exists(),'已有正式窗口')
    require(shots[-1]['pids']==[] and all(s['pids']==[pid] for s in shots[:-1]),'进程变化')
    require(all(digest(folder/s['file'])==s['sha256'] for s in shots),'故障采集截图变化')
    extra=[]
    if (folder/'noubwc.jsonl').exists():
        cases=[json.loads(row) for row in (folder/'noubwc.jsonl').read_text().splitlines()]
        second,={row['pid'] for row in cases}
        require(second!=pid and all(row['tag']=='noubwc' and digest(folder/row['file'])==row['sha256'] for row in cases),'独立复测截图异常')
        extra.append(second)
    rows=restart_events(raw.splitlines(),pid,*extra)
    require(len(rows)==out['gpu']['restarts'] and rows,'重启采样数不匹配')
    cold=read(folder/'door-state/profile.json')
    active=read(folder/'active/profile.json')
    require(all(r['pid']==pid for r in cold+active),'诊断进程变化')
    logs=[e['detail'] for e in active]
    start,end=recovered_range(active,rows[0]['after'][1])
    require(start>rows[0]['after'][1] and end-start>32_000_000,'恢复后诊断窗口不足')
    frames=m.segment(raw,pid,start,end)
    done=[int(p[3]) for line in raw.splitlines() if (p:=m.game.fullmatch(line)) and int(p[1])==pid and start<=int(p[3])<end]
    queue=m.queue_cost(active,done,start,end)
    targets=[m.fields(e['detail']) for e in cold if e['detail'].startswith('attachment cb=')]
    passes=[m.fields(line) for line in logs if line.startswith('render seq=')]
    meters=[m.fields(line[7:]) for line in logs if line.startswith('detail meter ')]
    samples={p['seq']:p for p in passes if start<=p['time']<end}
    work=m.per_pass(samples,targets,{v['seq']:v for v in meters})
    require(work['canvas']=='2560x1600' and work['steps'][8]['samples']==[4],'原生配置变化')
    out.update(verdict='FAIL',startup_restart=dict(pid=pid,frames=frames,queue=queue,passes=work,
               meters=len(meters),late_z_changes=sum(v['lateZ'] for v in meters),
               input=digest(folder/'active/profile.json'),restarts=rows))
    if extra:
        path=folder/'noubwc/profile.json'
        warm=read(path)
        require(all(e['pid']==second for e in warm),'复测进程变化')
        detail=[e['detail'] for e in warm]
        driver,=[v for v in detail if v.startswith('proc=Yuanshen ')]
        require('tu_debug= source=none ' in driver,'复测驱动选项变化')
        begin,finish=recovered_range(warm)
        samples={p['seq']:p for line in detail if line.startswith('render seq=') and begin<=(p:=m.fields(line))['time']<finish}
        meters={p['seq']:p for line in detail if line.startswith('detail meter ') and (p:=m.fields(line[7:]))}
        attachments=[m.fields(line) for line in detail if line.startswith('attachment cb=')]
        passes=m.per_pass(samples,attachments,meters)
        require(passes['canvas']=='2560x1600' and passes['steps'][8]['samples']==[4] and passes['steps'][8]['meter']['ubwc']==[1],'复测画布或压缩状态变化')
        out['launch_repeat']=dict(pid=second,input=digest(path),frames=m.segment(raw,second,begin,finish),passes=passes,
                                  screenshots=[row['file'] for row in cases[-3:]],option_applied=False)
    return out

def interrupted(folder,raw,result,out):
    require(result['problem'] and (folder/'observe-error.txt').exists(),'缺少故障中断凭据')
    lines=raw.splitlines()
    window='yuanshen-door'
    start,=[int(p['start_us']) for line in lines if (p:=metrics['WINDOW_START'].fullmatch(line)) and p['name']==window]
    end,=[int(p['end_us']) for line in lines if (p:=metrics['WINDOW_END'].fullmatch(line)) and p['name']==window and int(p['start_us'])==start]
    ready=read(folder/'door-ready.json')
    pid=ready['pid']
    shots=[json.loads(s) for s in (folder/'door-samples.jsonl').read_text().splitlines()]
    require(ready in shots and all(s['pid']==pid and digest(folder/s['file'])==s['sha256'] for s in shots),'进程或截图异常')
    rows=restart_events(lines,pid)
    require(len(rows)==out['gpu']['restarts'] and start<rows[0]['before'][1]<rows[0]['after'][1]<end,'缺少观测期重启')
    data=m.segment(raw,pid,start,end)
    out.update(verdict='FAIL',interrupted_window=dict(pid=pid,window_us=[start,end],duration_s=(end-start)/1e6,
               completions=data['n'],completion_rate=data['n']*1e6/(end-start),frames=data,
               screenshots=[ready['file'],shots[-1]['file']],restarts=rows))
    profile=folder/'door-state/profile.json'
    events=read(profile)
    logs=[e['detail'] for e in events if e['pid']==pid]
    targets=[m.fields(s) for s in logs if s.startswith('attachment cb=')]
    passes=[m.fields(s) for s in logs if s.startswith('render seq=')]
    meters=[m.fields(s[7:]) for s in logs if s.startswith('detail meter ')]
    samples={p['seq']:p for p in passes if start<=p['time']<end}
    if targets and samples:
        work=m.per_pass(samples,targets,{r['seq']:r for r in meters})
        require(work['canvas']=='2560x1600' and work['steps'][8]['samples']==[4],'原生配置变化')
        out['interrupted_window']['passes']=work
    done=[int(p[3]) for line in lines if (p:=m.game.fullmatch(line)) and int(p[1])==pid and start<=int(p[3])<end]
    out['interrupted_window']['queue']=m.queue_cost([e for e in events if e['pid']==pid],done,start,end)
    return out

def completed_with_restart(folder,raw,result,out,cold):
    pid=cold['pid']
    f=m.formal(folder,'door-samples.jsonl',False,None,None,None)
    start,end=f['start_us'],f['end_us']
    profile=folder/'door-state/profile.json'
    events=read(profile)
    rows=restart_events(raw.splitlines(),pid)
    require(len(rows)==out['gpu']['restarts'] and rows,'缺少重启记录')
    for event in rows:
        before,after=event['before'][1],event['after'][1]
        event['inside']=start<=before<after<=end
        progress=[m.fields(e['detail'][7:]) for e in events if e['pid']==pid and e['detail'].startswith('detail progress ')]
        event['polls']=[p for p in progress if before<=p['time']<=after]
    record=dict(restarts=rows)
    if (folder/'fresh-door.json').exists():
        proof=read(folder/'fresh-door.json')
        require(result['problem'] and proof['reference']==read(folder/'door-ready.json'),'原始画面凭据异常')
        shot=proof['proof']
        require(shot['file']==cold['confirmed'] and shot['pid']==pid and digest(folder/shot['file'])==shot['sha256']
                and 0<=cold['start_ns']-shot['host_ns']<=30000000000 and .005<proof['motion']<.16,'重新采集的画面异常')
        extras=[json.loads(s) for s in (folder/'diagnostic.jsonl').read_text().splitlines()]
        require(all(digest(folder/r['file'])==r['sha256'] for r in extras),'诊断截图变化')
        record.update(resumed=proof,extra_screens=sum(cold['start_ns']<=r['host_ns']<=cold['samples'][-1]['host_ns'] for r in extras))
    d=m.analyze(folder,raw,cold,profile,[1])
    stage=d['stages'][0]
    require(stage['canvas']=='2560x1600' and stage['steps'][8]['samples']==[4] and
            stage['steps'][8]['size']=='819x512' and stage['steps'][3]['size']=='1638x1024','原生配置变化')
    out.update(verdict='FAIL',formal=f,runs=[d],direct=m.direct(events,pid,start,end),
               scene=m.scene(folder,cold,m.RUNS/'door73p/110.png'),failed_window=record,
               full_window=m.segment(raw,pid,start,end,idle_tail_us=f['last_completion_to_end_us']))
    return out

def failure(name):
    folder,raw,result,out=m.session_inputs(name)
    require(result['faults'] and out['gpu']['restarts']>0,'缺少重启记录')
    report=metrics['measure'](folder/'console.log',raw)
    require(report['gpu']==out['gpu'],'GPU 计数变化')
    image=m.root/Path(result['image']['path']).parent
    manifest=read(image/(image.name+'.manifest.json'))
    require(manifest['image_sha256']==out['image'] and manifest['commit']==out['commit'],'构建清单变化')
    out['metrics_errors']=report['errors']
    if not (folder/'door-ready.json').exists():return during_launch(folder,raw,result,out)
    if not (folder/'door-window.json').exists():return interrupted(folder,raw,result,out)
    cold=read(folder/'door-window.json')
    if not (folder/'repeat4-window.json').exists():return completed_with_restart(folder,raw,result,out,cold)
    warm=read(folder/'repeat4-window.json')
    require(warm['pid']!=cold['pid'] and warm['window']=='door-repeat4','复测进程异常')
    f=m.formal(folder,'door-samples.jsonl',False,None,None,None)
    start,end=f['start_us'],f['end_us']
    profile=folder/'door-state/profile.json'
    d=m.analyze(folder,raw,cold,profile,[1])
    require(d['stages'][0]['canvas']=='2560x1600' and d['stages'][0]['steps'][8]['samples']==[4],'原生配置变化')
    lines=raw.splitlines()
    restart=next(i for i,s in enumerate(lines) if (p:=metrics['FAULT'].fullmatch(s)) and int(p[2]))
    opening,=[i for i,s in enumerate(lines) if (p:=metrics['WINDOW_START'].fullmatch(s)) and p['name']==warm['window']]
    closing,=[i for i,s in enumerate(lines) if (p:=metrics['WINDOW_END'].fullmatch(s)) and p['name']==warm['window']]
    require(opening<restart<closing,'首次重启发生在热启动观测之外')
    previous=max(i for i in range(opening,restart) if (p:=metrics['FAULT'].fullmatch(lines[i])) and int(p[2])==0)
    window=metrics['WINDOW_END'].fullmatch(lines[closing])
    a,b=int(window['start_us']),int(window['end_us'])
    require(a>end and b>a,'热启动计时异常')
    frames=[(i,int(p[2]),int(p[3])) for i,line in enumerate(lines) if opening<i<closing
            and (p:=m.game.fullmatch(line)) and int(p[1])==warm['pid']]
    before=max(row for row in frames if row[0]<restart)
    after=min(row for row in frames if row[0]>restart)
    intervals=[(v[2]-u[2],u[1],v[1]) for u,v in zip(frames,frames[1:])]
    gap=max((v[2]-u[2],u[1],v[1],u[2],v[2]) for u,v in zip(frames,frames[1:]) if previous<u[0]<v[0]<restart)
    require(gap[1]+1==gap[2] and gap[0]>0,'重启区间帧序号异常')
    out.update(verdict='FAIL',formal=f,runs=[d],
               direct=m.direct(read(profile),cold['pid'],start,end),
               scene=m.scene(folder,cold,m.RUNS/'door73p/110.png'),
               full_window=m.segment(raw,cold['pid'],start,end,idle_tail_us=f['last_completion_to_end_us']),
               rejected_repeat=dict(pid=warm['pid'],window=[a,b],completions=len(frames),restart_line=restart+1,
                                    last_before=before[1:],first_after=after[1:],longest_gap_us=max(intervals)[0],
                                    longest_gap_seq=max(intervals)[1:],previous_normal_line=previous+1,
                                    restart_interval_gap_us=gap[0],restart_interval_seq=gap[1:3],restart_interval_us=gap[3:],
                                    events=lines[restart-1:restart+1]))
    return out

if __name__=='__main__':
    name,=sys.argv[1:]
    print(json.dumps(failure(name),indent=2,ensure_ascii=False,allow_nan=False))

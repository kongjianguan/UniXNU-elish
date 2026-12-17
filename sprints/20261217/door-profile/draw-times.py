from collections import defaultdict
import json,re,sys
import measure as m
import restart

def report(name):
    root,raw,result,summary=m.session_inputs(name)
    interrupted=not (root/'door-window.json').exists()
    profile='door-state/profile.json'
    if interrupted:
        failure=restart.failure(name)
        if 'startup_restart' in failure:
            window=failure['startup_restart']
            profile='late/profile.json'
            m.require(profile in result['files'],'缺少恢复后的完整绘制采样')
            late=m.read(root/profile)
            active=m.read(root/'active/profile.json')
            start,end=restart.recovered_range(late,window['restarts'][0]['after'][1])
            m.require(late[:len(active)]==active and start>window['restarts'][0]['after'][1]
                      and end>start+32_000_000,'恢复区间和原始采样不一致')
        else:
            window=failure['interrupted_window']
            start,end=window['window_us']
    else:
        window=m.read(root/'door-window.json')
        start,end=[int(n) for n in re.findall(r'\[c3-window\] event=(?:start|end) name='+re.escape(window['window'])+r' us=(\d+) ',raw)]
        m.require(end>=start+300000000 and window['watchdog_s']==900,'观测未满 300 秒')
    rows=m.read(root/profile)
    m.require(profile in result['files'] and all(r['pid']==window['pid'] for r in rows),'诊断来源变化')
    table=defaultdict(list)
    slots=defaultdict(list)
    steps={}
    captured={}
    codes={}
    status=[]
    extra=('secondary','inline','transfer','backing','backingBuffer','repeat','uncached','rebuild','setZero','graphics')
    categories=tuple('detail '+key+' ' for key in ('pages','memory','slice','slicePass','sliceStatus','code','occlusion','pushStorage','vkHeap',*extra))
    for r in rows:
        text=r['detail']
        if text.startswith('render seq='):
            v=m.fields(text)
            if v['stage']==1:m.require(steps.setdefault(v['seq'],v)==v,'计时变化')
        if not text.startswith(categories):continue
        v=m.fields(text[7:])
        if text.startswith('detail code '):
            key=v['slot'],v['draw']
            m.require(key not in codes,'程序记录重复')
            codes[key]=v
        elif text.startswith('detail slicePass '):
            m.require(v['slot'] not in captured,'采样槽重复')
            captured[v['slot']]=v
        elif text.startswith('detail sliceStatus '):
            status.append(v)
        elif 'slot' in v:
            slots[v['slot']].append(v)
        elif start<=r['ticks']/19.2<end:
            table[text.split()[1]].append(v)
    m.require(len(table['pages'])==len(table['memory'])>=2,'统计记录缺失')
    data=dict(interrupted=interrupted,window_us=[start,end])
    if profile=='late/profile.json':
        data.update(recovered=True,profile_sha256=result['files'][profile])
    for kind,series in table.items():
        data[kind]={k:[min(r[k] for r in series),max(r[k] for r in series),series[-1][k]-series[0][k]] for k in series[0]}
    data['snapshots']=len(table['pages'])
    if 'transfer' in table:
        if 'occlusion' in table:extra+=('occlusion',)
        if 'pushStorage' in table:extra+=('pushStorage',)
        if 'vkHeap' in table:extra+=('vkHeap',)
        for kind in extra:
            series=table[kind]
            m.require(len(series)==data['snapshots'] and all(all(a[k]<=b[k] for k in a) for a,b in zip(series,series[1:])),'累计值不完整 '+kind)
        commits=data['pages']['commits'][2]
        m.require(commits>0,'未提交')
        data['per_commit']={kind:{k:round(v[2]/commits,4) for k,v in data[kind].items()} for kind in extra}
    if status:
        m.require(status[-1]==dict(claimed=4095,published=4095,emitted=4095) and set(slots)==set(captured)==set(range(12)),'分块采样不全')
        m.require(len({r['seq'] for r in captured.values()})==12,'采样步骤重复')
    data['status']=status[-1] if status else None
    data['slices']=[]
    if 'occlusion' in table:m.require(len(codes)==sum(map(len,slots.values())) and len(codes)>0,'程序统计缺失')
    for slot,draws in sorted(slots.items()):
        first=draws[0]
        seq=first['seq']
        count=first['count']
        tiles=first['tiles']
        m.require(0<=slot<12 and 0<tiles<=48 and 0<count<=80 and [r['draw'] for r in draws]==list(range(count)),'绘制顺序或数量异常')
        m.require(all(r['seq']==seq and r['count']==count and r['seen']==r['tiles']==tiles and 0<=r['peak']<=r['ns']<tiles*(r['peak']+1) for r in draws),'部分分块计时无效')
        step=steps.get(seq)
        ns=sum(r['ns'] for r in draws)
        capture=captured[slot]
        target=((819,512),(2560,1600),(1638,1024),(1638,1024))[slot%4]
        m.require(capture['seq']==seq and (capture['width'],capture['height'])==target and 0<ns<=capture['ns']+count,'计时与目标步骤不符')
        if step:
            m.require(step['draws']==count and ns<=(step['end']-step['begin']+2)*1000,'绘制与步骤时间不符')
        groups=defaultdict(list)
        for r in draws:groups[(r['hash'],r['flags'])].append(r)
        shaders=[]
        for (shader,flags),group in groups.items():
            program={}
            for r in group:
                if not codes:break
                entry=codes[slot,r['draw']]
                m.require(entry['seq']==seq and entry['hash']==shader,'程序与绘制不符')
                body={k:v for k,v in entry.items() if k not in ('slot','draw','hash','seq')}
                m.require(not program or program==body,'同一程序统计变化')
                program=body
            shaders.append(dict(hash=shader,flags=flags,draws=[r['draw'] for r in group],us=sum(r['ns'] for r in group)/1000,
                                vertices=sum(r['vertices'] for r in group),peak_us=max(r['peak'] for r in group)/1000,
                                program=program,
                                **{k:group[0][k] for k in ('fs','regs','tex','sy','ss')}))
        data['slices'].append(dict(slot=slot,seq=seq,count=count,tiles=tiles,us=ns/1000,step=step,capture=capture,
                                  shaders=sorted(shaders,key=lambda row:-row['us'])))
    return data
if __name__=='__main__':print(json.dumps(report(sys.argv[1]),ensure_ascii=False,indent=2))

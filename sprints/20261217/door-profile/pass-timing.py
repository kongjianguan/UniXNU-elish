from collections import defaultdict
import sys,re,statistics,itertools
import measure as m
def inspect(name,area):
    root,raw,result,summary=m.session_inputs(name)
    data=root/area/'profile.json'
    window=m.read(root/'door-window.json')
    for p in (data,root/'console.log',root/'door-window.json'):
        m.require(result['files'][str(p.relative_to(root))]==m.digest(p),'观测输入变化')
    start,end=[int(n) for n in re.findall(r'\[c3-window\] event=(?:start|end) name='+re.escape(window['window'])+r' us=(\d+) ',raw)]
    m.require(end>=start+300000000 and window['watchdog_s']==900,'观测未满 300 秒')
    events=m.read(data)
    m.require(all(e['pid']==window['pid'] for e in events),'诊断进程变化')
    frames,meters,counters=frame_samples(events,start,end)
    print_samples(name,frames,meters,counters,raw,window,start,end)

def frame_samples(events,start,end):
    lines=[r['detail'] for r in events]
    planes={}
    for text in lines:
        if not text.startswith('attachment cb='):continue
        v=m.fields(text)
        if v['stage']!=1:continue
        m.require(planes.setdefault(v['pass'],v['size'])==v['size'],'渲染目标尺寸变化')
    order=[planes[k] for k in range(1,len(planes)+1)]
    m.require(len(order)==26 and order[-1]=='2560x1600' and order[8]=='819x512'
              and order[3]==order[12]=='1638x1024','渲染顺序变化')
    samples={}
    meters={}
    counters=set()
    for text in lines:
        if text.startswith('detail meter '):
            r=m.fields(text[7:])
            m.require(meters.setdefault(r['seq'],r)==r,'同一渲染步骤的计数变化')
        if text.startswith(('detail alu ','detail traffic ')):
            counters.add(m.fields(text[7:])['seq'])
        if not text.startswith('render seq='):continue
        r=m.fields(text)
        if r['stage']==1 and start<=r['time']<end:
            m.require(samples.setdefault(r['seq'],r)==r,'渲染计时变化')
    frames=[]
    for _,part in itertools.groupby(enumerate(sorted(samples)),key=lambda i:i[1]-i[0]):
        batch=sorted((samples[seq] for idx,seq in part),key=lambda r:r['begin'])
        for pos,row in enumerate(batch):
            if row['size']!=order[0]:continue
            f=batch[pos:pos+len(order)]
            if [p['size'] for p in f]!=order:continue
            if any(p['end']<=p['begin'] or p['begin']<=0 for p in f):raise ValueError(row)
            if any(a['end']>b['begin'] for a,b in zip(f,f[1:])):raise ValueError('overlap')
            frames.append(f)
    m.require(frames and len({p['seq'] for f in frames for p in f})==len(frames)*26 and all(f[8]['samples']==4 for f in frames),'完整帧不足或采样变化')
    return frames,meters,counters

def print_samples(name,frames,meters,counters,raw,window,start,end):
    order=[step['size'] for step in frames[0]]
    stat=lambda v:[len(v),round(statistics.median(v),1),round(statistics.mean(v),1)]
    print(name,'frames',len(frames))
    total=defaultdict(list)
    for f in frames:
        metered=sum(p['seq'] in counters for p in f)
        total[metered].append(f[-1]['end']-f[0]['begin'])
    print('frame by metered steps',{k:stat(v) for k,v in sorted(total.items())})
    for i,step in enumerate(order):
        groups=defaultdict(list)
        bins=[]
        after=[]
        clock=[]
        for f in frames:
            p=f[i]
            duration=p['end']-p['begin']
            active=p['seq'] in counters
            groups[active].append(duration)
            meter=meters.get(p['seq'])
            if active or not meter:continue
            if meter.get('binUs',0)>0:
                m.require(meter['binUs']<=duration+1 and p['mode']==0,'分块时间超出范围')
                bins.append(meter['binUs'])
                after.append(duration-meter['binUs'])
            lo,hi=map(int,meter['cycles'].split('/'))
            start_tick,end_tick=map(int,meter['ticks'].split('/'))
            if hi>lo and end_tick>start_tick:
                clock.append((hi-lo)*19.2/(end_tick-start_tick))
        a=groups[False]
        b=groups[True]
        print(i+1,step,stat(a) if a else None,stat(b) if b else None,round(statistics.median(b)-statistics.median(a),2) if a and b else '')
        if bins:print('  begin to bin end us',stat(bins),'remaining us',stat(after))
        if clock:print('  CP MHz',stat(clock))
    gaps=[[b['begin']-a['end'] for a,b in zip(f,f[1:])] for f in frames]
    print('gap total',stat(list(map(sum,gaps))),'biggest',sorted([(stat([f[i] for f in gaps])[1],i+1) for i in range(25)],reverse=True)[:6])
    rows=[tuple(map(int,r.groups()[1:])) for line in raw.splitlines() if (r:=m.game.fullmatch(line))
          and int(r[1])==window['pid'] and start<=int(r[3])<end]
    m.totals(rows)
    intervals=[(b[1]-a[1],a[0],b[0],b[1],b[2],b[3]) for a,b in zip(rows,rows[1:])]
    print('longest gaps us, previous, next, time, schedule, gpu',sorted(intervals,reverse=True)[:5])
if __name__=='__main__':
    for v in sys.argv[1:]:inspect(v,'door-state')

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
    lines=[r['detail'] for r in events]
    planes={}
    for text in lines:
        if not text.startswith('attachment cb='):continue
        v=m.fields(text)
        if v['stage']!=1:continue
        m.require(planes.setdefault(v['pass'],v['size'])==v['size'],'渲染目标尺寸变化')
    order=[planes[k] for k in range(1,len(planes)+1)]
    m.require(len(order)==26 and order[-1]=='2560x1600' and order[8]=='819x512','渲染顺序变化')
    samples={}
    for text in lines:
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
    stat=lambda v:[len(v),round(statistics.median(v),1),round(statistics.mean(v),1)]
    print(name,'frames',len(frames))
    total=defaultdict(list)
    for f in frames:
        metered=sum(1 for p in f if not p['seq']&224 and p['draws']>=10)
        total[metered].append(f[-1]['end']-f[0]['begin'])
    print('frame by metered steps',{k:stat(v) for k,v in sorted(total.items())})
    for i,step in enumerate(order):
        groups=defaultdict(list)
        for f in frames:
            p=f[i]
            groups[not p['seq']&224 and p['draws']>=10].append(p['end']-p['begin'])
        a=groups[False]
        b=groups[True]
        print(i+1,step,stat(a) if a else None,stat(b) if b else None,round(statistics.median(b)-statistics.median(a),2) if a and b else '')
    gaps=[[b['begin']-a['end'] for a,b in zip(f,f[1:])] for f in frames]
    print('gap total',stat(list(map(sum,gaps))),'biggest',sorted([(stat([f[i] for f in gaps])[1],i+1) for i in range(25)],reverse=True)[:6])
if __name__=='__main__':
    for v in sys.argv[1:]:inspect(v,'door-state')

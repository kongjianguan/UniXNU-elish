from collections import Counter
import json,re,sys
import measure as m
from restart import recovered_range,restart_events

methods=('state_and_other','make','end','indexed','draw','submit')
bins=('1-64','65-256','257-1024','1025-16384','16385+')

def series(events):
    batch={}
    for event in events:
        text=event['detail']
        if not text.startswith(('detail pools ','detail sample ','detail method ','detail heap ')):continue
        name=text.split()[1]
        values=m.fields(text[7:])
        if name=='pools':batch=dict(time=event['ticks']/19.2,pools=values,method={},heap={})
        if not batch or event['ticks']/19.2-batch['time']>100000:continue
        if name=='sample':batch[name]=values
        if name in ('method','heap'):
            i=values.pop('kind' if name=='method' else 'bucket')
            m.require(i not in batch[name],'采集项重复')
            batch[name][i]=values
        if set(batch['method'])==set(range(6)) and set(batch['heap'])==set(range(5)) and 'sample' in batch:
            batch['end']=event['ticks']/19.2
            yield batch
            batch={}

def delta(a,b):
    m.require(a.keys()==b.keys() and all(a[k]<=b[k] for k in a),'累计计数器变化异常')
    return {k:b[k]-v for k,v in a.items()}

def analyze(folder,window,profile,*,profile_path=None):
    source=profile_path if profile_path is not None else folder/profile/'profile.json'
    event=m.read(source)
    raw=(folder/'console.log').read_text(errors='replace')
    if profile=='active':
        pid,={row['pid'] for row in event}
        events=restart_events(raw.splitlines(),pid)
        m.require(events,'缺少重启记录')
        a,b=recovered_range(event,events[0]['after'][1])
        m.require((folder/'observe-error.txt').exists() and b-a>32_000_000,'缺少故障诊断窗口')
    elif profile=='door-state' and not (folder/window).exists():
        pid=m.read(folder/'door-ready.json')['pid']
        a,b=[int(t) for t in re.findall(r'\[c3-window\] event=(?:start|end) name=yuanshen-door us=(\d+) ',raw)]
        interrupted=restart_events(raw.splitlines(),pid)
        m.require((folder/'observe-error.txt').exists() and interrupted and
                  a<interrupted[0]['before'][1]<interrupted[0]['after'][1]<b,'缺少故障中断窗口')
    else:
        w=m.read(folder/window)
        pid=w['pid']
        a,b=[int(t) for t in re.findall(r'\[c3-window\] event=(?:start|end) name='+re.escape(w['window'])+r' us=(\d+) ',raw)]
    data=[e for e in event if e['pid']==pid and a<=e['ticks']/19.2<b]
    offsets=[e['ticks']/19.2-m.fields(e['detail'])['uptime'] for e in data if e['detail'].startswith('pacing time=')]
    m.require(offsets and abs(m.median(offsets))<2000,'统一日志的时钟偏差过大')
    rows=list(series(data))
    m.require(len(rows)>=3,'完整编码样本不足')
    left,right=rows[0],rows[-1]
    start,end=left['time'],right['time']
    seen=[r for line in raw.splitlines() if (r:=m.game.fullmatch(line)) and int(r[1])==pid and start<=int(r[3])<end]
    m.require(seen and int(seen[-1][2])-int(seen[0][2])+1==len(seen),'游戏完成帧不连续')
    for key in ('num','den'):
        m.require(len({r['sample'][key] for r in rows})==1 and rows[0]['sample'][key]>0,'计时基准变化')
    def counters(row):
        return {k:v for k,v in row['sample'].items() if k not in ('held','cpu')}
    sample=delta(counters(left),counters(right))
    scale=32/len(seen)
    unit=left['sample']['num']/left['sample']['den']/1000
    total=sample['ticks']
    m.require(total>0 and sample['batches']>0,'没有抽样记录')
    def portion(n):
        return round(100*n/total,3)
    def us(n):
        return round(n*scale*unit,3)
    result=dict(pid=pid,profile_sha256=m.digest(source),snapshots=len(rows),
                range_us=[round(start),round(end)],frames=len(seen),sampled_batches=sample['batches'],
                sampled_elapsed_us=round(total*unit,3),estimated_elapsed_us=us(total),
                pools=delta(left['pools'],right['pools']),methods={},sizes={})
    if 'requests' in sample:
        n,h=sample['requests'],sample['hits']
        peak=right['sample']['peak']
        m.require(n>0 and 0<=h<=n and all(0<=row['sample']['held']<=row['sample']['peak']<=524288 for row in rows),
                  '编码缓存计数异常')
        result['worker_cache']=dict(requests=n,hits=h,hit_percent=round(100*h/n,3),kept=sample['kept'],
            held_bytes=right['sample']['held'],lifetime_peak_bytes=peak,flushes=sample['flushes'])
        if 'trimmed' in sample:result['worker_cache']['trimmed']=sample['trimmed']
    counts=Counter()
    for i,name in enumerate(methods):
        row=delta(left['method'][i],right['method'][i])
        result['methods'][name]=dict(calls=row['calls'],estimated_calls_per_frame=round(row['calls']*scale,2),
            mean_us=round(row['ticks']*unit/row['calls'],3) if row['calls'] else None,
            estimated_us=us(row['ticks']),percent=portion(row['ticks']))
        counts['method_ticks']+=row['ticks']
    for i,name in enumerate(bins):
        row=delta(left['heap'][i],right['heap'][i])
        ticks=row['ticks']+row['freeTicks']
        counts.update(row)
        result['sizes'][name]=dict(allocs=row['count'],frees=row['frees'],estimated_bytes=round(row['bytes']*scale),
            estimated_alloc_us=us(row['ticks']),estimated_free_us=us(row['freeTicks']),percent=portion(ticks))
    heap=counts['ticks']+counts['freeTicks']
    result.update(estimated_allocs=round(counts['count']*scale,2),estimated_bytes=round(counts['bytes']*scale),
                  estimated_heap_us=us(heap),heap_percent=portion(heap),methods_percent=portion(counts['method_ticks']),
                  actual_draws=m.mean(int(r[6]) for r in seen))
    return result

if __name__=='__main__':
    folder=m.RUNS/sys.argv[1]
    files={'door-state':'door-window.json','repeat4':'repeat4-window.json','active':None}
    areas=sys.argv[2:] or ['door-state']
    print(json.dumps({key:analyze(folder,files[key],key) for key in areas},indent=2))

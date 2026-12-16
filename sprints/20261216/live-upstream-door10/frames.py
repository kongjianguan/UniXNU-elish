import json
import math
import statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]/'.local/gfx-hil'

def load(name):
    frames={}
    for path in sorted((ROOT/name).glob('*/profile.json')):
        for event in json.loads(path.read_bytes()):
            row=event['detail']
            if not row.startswith('frames seq='):continue
            fields=row.split()
            if len(fields)!=15:raise ValueError((name,event['ticks']))
            meta=dict(field.split('=') for field in fields[1:5])
            t=int(meta['time'])
            for index,entry in enumerate(fields[5:]):
                interval,wait,gpu,draws,age,area,flags=map(int,entry.split(','))
                if index:t+=interval
                seq=int(meta['seq'])+index
                value=t,interval,wait,gpu,draws,age,area,flags,int(meta['phase'])
                if frames.setdefault(seq,value)!=value:raise ValueError((name,seq))
    return frames

def window(frames,lo,hi,phase):
    t0=frames[min(frames)][0]
    ids=sorted(i for i,r in frames.items() if lo*1e6<=r[0]-t0<hi*1e6)
    if not ids or ids[-1]-ids[0]+1!=len(ids):raise ValueError('序号不连续')
    for i in ids:
        t,interval,*_=frames[i]
        if frames[i][-1]!=phase or interval<=0 or frames[i-1][0]+interval!=t:raise ValueError(i)
    rows=[frames[i] for i in ids]
    dt=sorted(r[1] for r in rows)
    def low(p):
        return round(1e6/statistics.mean(dt[-math.ceil(len(dt)*p):]),2)
    def cost(k,flag):
        values=[r[k] for r in rows if r[7]&flag]
        return dict(count=len(values),mean_ms=round(statistics.mean(values)/1000,3))
    return dict(window_s=[lo,hi],phase=phase,first=ids[0],last=ids[-1],count=len(dt),
                fps=low(1),low_1=low(.01),low_0_1=low(.001),
                p50_p95_p99_max_ms=[dt[math.ceil(len(dt)*p)-1]/1000 for p in (.5,.95,.99,1)],
                over_60hz_budget=sum(x*60>1000000 for x in dt),
                scheduled=cost(2,1),gpu=cost(3,2))

if __name__=='__main__':
    a,b=load('door10'),load('door11')
    print(json.dumps(dict(native=window(a,50,90,1),reduced=window(a,100,140,2),
                          sysmem=window(b,50,90,1)),indent=2))

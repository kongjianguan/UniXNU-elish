import json
import sys
import measure as m

def analyze(name):
    folder,raw,result,info=m.session_inputs(name)
    window=m.read(folder/'door-window.json')
    profile=folder/'door-state/profile.json'
    m.require(result['files']['door-state/profile.json']==m.digest(profile),'采样文件已变化')
    m.require(not result['faults'] and not result['problem'] and not info['gpu']['restarts'],'会话发生故障')
    timing=m.formal(folder,'door-samples.jsonl',False,None,None,None)
    start,end=timing['start_us'],timing['end_us']
    pid=window['pid']
    points=[(row['ticks']/19.2,m.fields(row['detail'][7:])) for row in m.read(profile)
            if row['pid']==pid and row['detail'].startswith('detail reuse ') and start<=row['ticks']/19.2<end]
    keys={'checked','buffers','textures','samplers','states'}
    m.require(len(points)>=2 and all(v.keys()==keys for _,v in points),'缺少设置计数')
    for (a,x),(b,y) in zip(points,points[1:]):
        m.require(b>a and all(y[k]>=x[k] for k in keys),'计数回退')
    (a,x),(b,y)=points[0],points[-1]
    delta={k:y[k]-x[k] for k in sorted(keys)}
    skips=sum(delta[k] for k in keys-{'checked'})
    frames=[int(row[2]) for line in raw.splitlines() if (row:=m.game.fullmatch(line))
            and int(row[1])==pid and a<=int(row[3])<b]
    m.require(0<skips<=delta['checked'] and frames and frames[-1]-frames[0]+1==len(frames),'设置或完成计数异常')
    return dict(run=name,profile=m.digest(profile),pid=pid,points=len(points),duration_s=round((b-a)/1e6,6),
                frames=len(frames),counters=delta,skipped=skips,per_frame=round(skips/len(frames),3),
                percent=round(100*skips/delta['checked'],3))

if __name__=='__main__':
    name,=sys.argv[1:]
    print(json.dumps(analyze(name),indent=2))

from collections import defaultdict
import json,re,sys
import measure as m

def report(name):
    root,raw,result,summary=m.session_inputs(name)
    window=m.read(root/'door-window.json')
    start,end=[int(n) for n in re.findall(r'\[c3-window\] event=(?:start|end) name='+re.escape(window['window'])+r' us=(\d+) ',raw)]
    m.require(end>=start+300000000 and window['watchdog_s']==900,'观测未满 300 秒')
    rows=m.read(root/'door-state/profile.json')
    m.require('door-state/profile.json' in result['files'] and all(r['pid']==window['pid'] for r in rows),'诊断来源变化')
    table=defaultdict(list)
    slots=defaultdict(list)
    steps={}
    for r in rows:
        text=r['detail']
        if text.startswith('render seq='):
            v=m.fields(text)
            if v['stage']==1:m.require(steps.setdefault(v['seq'],v)==v,'计时变化')
        if not text.startswith(('detail pages ','detail memory ','detail slice ')):continue
        v=m.fields(text[7:])
        if 'slot' in v:
            slots[v['slot']].append(v)
        elif start<=r['ticks']/19.2<end:
            table[text.split()[1]].append(v)
    m.require(len(table['pages'])==len(table['memory'])>=2,'统计记录缺失')
    data={}
    for kind,series in table.items():
        data[kind]={k:[min(r[k] for r in series),max(r[k] for r in series),series[-1][k]-series[0][k]] for k in series[0]}
    data['snapshots']=len(table['pages'])
    data['slices']=[]
    for slot,draws in sorted(slots.items()):
        first=draws[0]
        seq=first['seq']
        count=first['count']
        tiles=first['tiles']
        m.require(0<=slot<12 and 0<tiles<=48 and 0<count<=80 and [r['draw'] for r in draws]==list(range(count)),'绘制顺序或数量异常')
        m.require(all(r['seq']==seq and r['count']==count and r['seen']==r['tiles']==tiles and 0<=r['peak']<=r['ns']<=tiles*r['peak'] for r in draws),'部分分块计时无效')
        step=steps.get(seq)
        ns=sum(r['ns'] for r in draws)
        if step:
            m.require(step['draws']==count and ns<=(step['end']-step['begin']+2)*1000,'绘制与步骤时间不符')
        groups=defaultdict(list)
        for r in draws:groups[(r['hash'],r['flags'])].append(r)
        shaders=[]
        for (shader,flags),group in groups.items():
            shaders.append(dict(hash=shader,flags=flags,draws=[r['draw'] for r in group],us=sum(r['ns'] for r in group)/1000,
                                vertices=sum(r['vertices'] for r in group),peak_us=max(r['peak'] for r in group)/1000,
                                **{k:group[0][k] for k in ('fs','regs','tex','sy','ss')}))
        data['slices'].append(dict(slot=slot,seq=seq,count=count,tiles=tiles,us=ns/1000,step=step,
                                  shaders=sorted(shaders,key=lambda row:-row['us'])))
    print(json.dumps(data,ensure_ascii=False,indent=2))
if __name__=='__main__':report(sys.argv[1])

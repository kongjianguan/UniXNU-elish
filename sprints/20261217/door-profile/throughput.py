from collections import Counter,defaultdict
from pathlib import Path
import json,runpy,sys
import measure as m

here=Path(__file__).resolve().parent
draws=runpy.run_path(str(here/'draw-times.py'))['report']
host=runpy.run_path(str(here/'host-cost.py'))['analyze']
budget_us=1_000_000/60

def programs(data):
    counts=defaultdict(Counter)
    times=defaultdict(list)
    programs=defaultdict(list)
    for capture in data['slices']:
        step=(9,26,13,4)[capture['slot']%4]
        times[step].append(capture['capture']['ns']/1000)
        for row in capture['shaders']:
            body=row['program']
            counts[step][body['group']]+=len(row['draws'])
            key=(step,row['hash'],row['flags'])
            programs[key].append((len(row['draws']),row['us'],body['group'],body['waves']))
    out={}
    for step in sorted(times):
        ranked=[]
        for (i,shader,flags),rows in programs.items():
            if i!=step:continue
            calls,cost,group,waves=zip(*rows)
            m.require(len(set(group))==len(set(waves))==1,'程序调度信息不一致')
            ranked.append(dict(shader=shader,flags=flags,captures=len(rows),calls=m.median(calls),
                               draw_us=m.median(cost),group=group[0],max_waves=waves[0]))
        out[step]=dict(samples=len(times[step]),sampled_pass_us=m.median(times[step]),
                       draws_by_group=counts[step],programs=sorted(ranked,key=lambda v:-v['draw_us']))
    return out

def window(name):
    result=m.run(name)
    f=result['formal']
    run=result['runs'][0]
    stage,=run['stages']
    m.require(f['pid']==run['pid'] and f['counter_span_s']>=300 and f['zero_draws']==0
              and f['screen_count']==f['distinct_images']==21 and not f['animation_interrupted'],'完成事件或画面变化')
    m.require(stage['canvas']=='2560x1600' and stage['pass_count']==26
              and stage['steps'][3]['size']==stage['steps'][12]['size']=='1638x1024'
              and stage['steps'][8]['size']=='819x512' and stage['steps'][8]['samples']==[4],'场景规格变化')
    placement=draws(name)
    m.require(not placement['interrupted'] and placement['window_us']==[f['start_us'],f['end_us']],'采样区间变化')
    measured=host(m.RUNS/name,'door-window.json','door-state')
    m.require(measured['pid']==f['pid'] and measured['profile_sha256']==run['input'],'编码采样来源变化')
    full=result['full_window']
    cpu=run['queue']['cpu_us_per_completion']
    gpu=f['gpu_us']
    m.require(gpu['count']==f['completions']==full['n'] and gpu['mean']>0,'GPU 时间缺失')
    stages={}
    for step in stage['steps']:
        meter=step.get('meter',{})
        stages[step['index']]=dict(size=step['size'],samples=step['samples'],draws=step['draws'],
             us=step['gpu_median_us'],tiles=step['tiles'],mhz=meter.get('cp_mhz',{}).get('median'),
             linear=meter.get('linear'),ubwc=meter.get('ubwc'))
    return dict(run=name,commit=result['commit'],image=result['image'],log=result['log'],reports=result['reports'],
        gpu_faults=result['gpu'],memory_refusals=result['memory_refusals'],seconds=f['counter_span_s'],
        pid=f['pid'],completions=f['completions'],game_fps=f['completion_rate'],compositor_fps=f['compositor_rate'],
        panel_hz=f['panel_hz'],low_1=f['low_1pct'],low_01=f['low_01pct'],frame_us=f['completion_stats']['interval_us'],
        gpu_us=gpu,encoder_us=cpu['encoder'],graphics_us=cpu['graphics'],
        gpu_mean_over_budget_us=round(gpu['mean']-budget_us,3),
        encoder_mean_over_budget_us=round(cpu['encoder']['mean']-budget_us,3),
        sampled_passes=stage['complete'],pass_sum_us=stage['pass_sum_median_us'],
        remaining_after_largest_us=stage['remaining_after_largest_us'],
        remaining_after_top3_us=stage['remaining_after_top3_us'],
        inline=placement['per_commit']['inline'],steps=stages,programs=programs(placement),
        host_method_estimate_us={key:v['estimated_us'] for key,v in measured['methods'].items()},
        same_throttle=full['same_throttle'],tsens_c=full['tsens_c'],cpu_mhz=full['cpu_mhz'])

def compare(names):
    rows=list(map(window,names))
    m.require(len(set(names))==len(rows)>=2 and len({r['image'] for r in rows})==len(rows),'至少需要两个不同版本')
    levels=sorted(set.intersection(*(set(r['same_throttle']) for r in rows)))
    matched=[]
    for level in levels:
        series=[r['same_throttle'][level] for r in rows]
        if min(item['n'] for item in series)>0:matched.append(dict(level=level,intervals=series))
    return dict(target_fps=60,budget_us=round(budget_us,3),shared_throttle=matched,runs=rows)

if __name__=='__main__':print(json.dumps(compare(sys.argv[1:]),ensure_ascii=False,indent=2))

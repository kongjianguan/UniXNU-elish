import argparse
import json
import math
from pathlib import Path
import re
import statistics
import sys

root=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root/'scripts/elish-hil'),str(root/'scripts/elish-performance-app')]
from device import RUNS,digest,metrics,read,require,watchdog
from analyze import FrameStats,distribution

pattern=re.compile(r'\[elish-game-frame\] pid=(\d+) seq=(\d+) us=(\d+) schedule=(\d+) gpu=(\d+) draws=(\d+) flags=(\d+)')
gui=re.compile(r'\[c3-gui\] t=(\d+) .* retired=(\d+)')


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def diagnostic(folder,source,first,last,raw,seconds):
    samples=lines(folder/source)
    if source=='door-samples.jsonl' and (folder/'diagnostic.jsonl').is_file():
        for row in lines(folder/'diagnostic.jsonl'):
            samples.append(dict(row,pid=row['pids'][0] if len(row['pids'])==1 else None))
    left,=[i for i,row in enumerate(samples) if row['file']==first]
    right,=[i for i,row in enumerate(samples) if row['file']==last]
    require(left<right,'截图范围无效')
    samples=samples[left:right+1]
    pid=samples[0]['pid']
    require(pid and all(a['host_ns']<b['host_ns'] for a,b in zip(samples,samples[1:])),'进程缺失或截图时间倒序')
    for row in samples:
        require(Path(row['file']).name==row['file'],'截图文件名无效')
        require(row['pid']==pid and row['sha256']==digest((folder/source).parent/row['file']),'进程或截图变化')
    events=[e for e in lines(folder/'events.jsonl') if
            samples[0]['host_ns']<e['host_ns']<samples[-1]['host_ns'] and gui.fullmatch(e['line'])]
    require(len(events)>=2,'截图之间没有完整的合成计数周期')
    if seconds:
        stop=int(gui.fullmatch(events[0]['line'])[1])+seconds
        index,=[i for i,event in enumerate(events) if int(gui.fullmatch(event['line'])[1])==stop]
        events=events[:index+1]
        require(samples[-2]['host_ns']<=events[-1]['host_ns'],'末张截图应为计时后首张')
        require(max(b['host_ns']-a['host_ns'] for a,b in zip(samples,samples[1:]))<=16_000_000_000,'截图间隔过长')
    require(all(a['host_ns']<b['host_ns'] and int(gui.fullmatch(a['line'])[1])<int(gui.fullmatch(b['line'])[1])
                for a,b in zip(events,events[1:])),'合成计数时间倒序')
    start,end=events[0]['line'],events[-1]['line']
    require(raw.count(start)==raw.count(end)==1,'合成事件重复或缺失')
    data=raw.split(start)[1].split(end)[0]
    a,b=gui.fullmatch(start),gui.fullmatch(end)
    return pid,data,dict(mode='diagnostic',screenshots=[first,last],screen_count=len(samples),
        distinct_images=len({row['sha256'] for row in samples}),compositor_delta=int(b[2])-int(a[2]),
        counter_span_s=int(b[1])-int(a[1]),timer_s=[int(a[1]),int(b[1])],
        serial_arrival_span_s=(events[-1]['host_ns']-events[0]['host_ns'])/1e9)


def observation(folder,raw,black):
    if black:
        folder=folder/'diagnostic-window'
        session=read(folder/'timing.json')
        require(session['name']=='door-black','诊断名称错误')
        window=dict(pid=session['pid'],window=session['name'],samples=lines(folder/'samples.jsonl'))
    else:
        window=read(folder/'door-window.json')
        require(window['duration_s']>=300 and window['watchdog_s']==900 and window['window']=='yuanshen-door','开门观测不完整')
    require(len(window['samples'])==21,'截图不完整')
    pid=window['pid']
    for row in window['samples']:
        require(row['pid']==pid and digest(folder/row['file'])==row['sha256'],'观测截图或进程变化')
    started,=[m for line in raw.splitlines() if (m:=metrics['WINDOW_START'].fullmatch(line)) and m['name']==window['window']]
    ended,=[m for line in raw.splitlines() if (m:=metrics['WINDOW_END'].fullmatch(line)) and m['name']==window['window']]
    a,b=int(started['start_us']),int(ended['end_us'])
    require(a==int(ended['start_us']) and b-a>=300_000_000,'串口窗口不完整')
    data=raw.split(started[0])[1].split(ended[0])[0]
    samples=window['samples']
    repeats=[y['file'] for x,y in zip(samples,samples[1:]) if x['sha256']==y['sha256']]
    return pid,data,dict(mode=window['window'],start_us=a,end_us=b,compositor_delta=int(ended['global_retires'])-int(started['global_retires']),
        repeated_screens=repeats,
        screen_count=len(window['samples']),distinct_images=len({r['sha256'] for r in window['samples']}),
        panel_hz=int(ended['hz']),counter_span_s=(b-a)/1e6)


def measure(folder,source,black,first,last,seconds):
    log=folder/'console.log'
    raw=log.read_text(errors='replace')
    watchdog.check_serial(raw,900)
    require(read(folder/'timing.json')['returned_ns']>0,'设备未返回')
    pid,data,out=diagnostic(folder,source,first,last,raw,seconds) if first else observation(folder,raw,black)
    frames=[]
    for line in data.splitlines():
        if not line.startswith('[elish-game-frame]'):continue
        match=pattern.fullmatch(line)
        require(match,'损坏的游戏完成记录')
        owner,seq,t,schedule,gpu,draws,flags=map(int,match.groups())
        require(owner==pid and flags&4,'窗口内进程发生变化或命令未完成')
        if not first:require(out['start_us']<=t<=out['end_us'],'时间超出观测范围')
        frames.append((seq,t,schedule,gpu,draws,flags))
    require(len(frames)>1,'完成记录不足')
    if not first:
        out['first_completion_delay_us']=frames[0][1]-out['start_us']
        out['last_completion_to_end_us']=out['end_us']-frames[-1][1]
        out['longest_silence_us']=max(b-a for a,b in zip([out['start_us'],*(f[1] for f in frames)],
            [*(f[1] for f in frames),out['end_us']]))
        seconds={(f[1]-out['start_us'])//1_000_000 for f in frames}
        out['missing_seconds']=[i for i in range((out['end_us']-out['start_us'])//1_000_000) if i not in seconds]
        out['animation_interrupted']=bool(out['repeated_screens'] or out['longest_silence_us']>=1_000_000)
    stats=FrameStats()
    for i,(a,b) in enumerate(zip(frames,frames[1:])):
        require(b[0]==a[0]+1 and b[1]>a[1],'序号断开或时钟倒序')
        stats.add(b[1]-a[1],0,60,False,i>0)
    slow=sorted(stats.intervals,reverse=True)
    def low(fraction):
        return round(1e6/statistics.mean(slow[:math.ceil(len(slow)*fraction)]),3)
    out.update(log_sha256=digest(log),pid=pid,seq=[frames[0][0],frames[-1][0]],completions=len(frames),
               zero_draws=sum(not f[4] for f in frames),completion_stats=stats.report(60),
               low_1pct=low(.01),low_01pct=low(.001),schedule_us=distribution([f[2] for f in frames if f[5]&1],pacing=True),
               gpu_us=distribution([f[3] for f in frames if f[5]&2],pacing=True),
               completion_rate=round(len(frames)/out['counter_span_s'],3),
               compositor_rate=round(out['compositor_delta']/out['counter_span_s'],3))
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='统计原神完成记录。截图区间仅供诊断，所有结果都需要核对实际画面。')
    parser.add_argument('run')
    parser.add_argument('--samples',default='door-samples.jsonl')
    parser.add_argument('--seconds',type=int,help='从首张截图之后的首个合成计数点开始，限定诊断区间秒数')
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--between',nargs=2,metavar=('FIRST','LAST'))
    group.add_argument('--black',action='store_true',help='仅分析黑屏诊断时段')
    args=parser.parse_args()
    require(args.seconds is None or args.between and args.seconds>0,'限定秒数仅用于截图诊断')
    require(Path(args.run).name==args.run and args.run not in ('','..'),'场次无效')
    folder=RUNS/args.run
    require((folder/args.samples).resolve().is_relative_to(folder),'采样路径超出本场目录')
    print(json.dumps(measure(folder,args.samples,args.black,*(args.between or (None,None)),args.seconds),indent=2,allow_nan=False))

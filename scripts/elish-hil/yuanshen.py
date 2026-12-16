import argparse
import json
from pathlib import Path
import time

from device import RUNS,append,digest,live,read,require,save,watchdog

BUNDLE='com.miHoYo.Yuanshen'
WINDOW='yuanshen-door'
DURATION=300
RESERVE=100


def desktop(device,app):
    request=device.request
    folder=device.folder
    stop=min(time.monotonic()+155,device.probe_deadline-DURATION-RESERVE)
    before=None
    history=[]
    while time.monotonic()<stop:
        require(not device.usb.problems and not device.usb.watchdog.is_set(),'启动期间设备异常')
        rows=request('ps',timeout=10).splitlines()
        pids=[int(row.split()[0]) for row in rows if row.endswith('/SpringBoard.app/SpringBoard')]
        require(len(pids)<=1,'桌面进程不唯一')
        pid=pids[0] if pids else None
        history.append(pid)
        append(folder/'springboard.jsonl',dict(host_ns=time.monotonic_ns(),pid=pid))
        if pid and history[-6:]==[pid]*6:
            if before is not None:
                after=sorted(request('ls-apps',timeout=40).splitlines())
                require(before==after and json.loads(request('ls-info',BUNDLE))==app,'刷新后应用登记变化')
            request('swipe','800','2450','800','1100','350')
            time.sleep(2)
            request('screenshot','--scale','4','-o','desktop.png',network=bool(device.endpoint))
            return
        if before is None and len(history)>=9 and (len(set(history))>1 or not pid):
            before=sorted(request('ls-apps',timeout=40).splitlines())
            require(len(before)>20 and sum(r.startswith(BUNDLE+'\t') for r in before)==1,'应用清单异常')
            reply=request('ls-rebuild-uid','501',timeout=36)
            require(reply in ('rebuild_uid=1','rebuild_uid=async_in_progress'),'桌面应用索引未能刷新')
        time.sleep(2)
    raise TimeoutError('桌面进程尚未稳定')


def confirm(run,file):
    require(live['RUN_ID'].fullmatch(run) and file==Path(file).name,'场次或文件名无效')
    folder=RUNS/run
    samples=[json.loads(line) for line in (folder/'door-samples.jsonl').read_text().splitlines()]
    sample,=(row for row in samples if row['file']==file)
    require(0<=time.monotonic_ns()-sample['host_ns']<=30_000_000_000,'画面已过期，请核对最新截图')
    require(sample['sha256']==digest(folder/file) and not (folder/'door-ready.json').exists(),'画面已变化或已经确认')
    save(folder/'door-ready.json',sample)


def observe(device):
    request=device.request
    folder=device.folder
    require(device.seconds==watchdog.SECONDS and device.timing['watchdog_seconds']==device.seconds,'缺少 R45 启动凭据')
    app=json.loads(request('ls-info',BUNDLE))
    require((app['identifier'],app['version'],app['build'],app['executable'])==(BUNDLE,'7.3.0','1277','Yuanshen'),
            '原神安装身份变化')
    exe=app['path']+'/'+app['executable']
    def processes():
        return [int(r.split()[0]) for r in request('ps',timeout=10).splitlines() if r.endswith(' '+exe)]
    def remaining():
        return device.probe_deadline-time.monotonic()
    require(remaining()>DURATION+RESERVE and not processes(),'剩余窗口不足或原神已运行')
    desktop(device,app)
    require(remaining()>DURATION+RESERVE and not processes(),'桌面就绪后观测窗口不足或原神已运行')
    save(folder/'door-application.json',{key:app[key] for key in ('identifier','version','build','executable')})
    request('open-app',BUNDLE)
    launch=time.monotonic()
    pid=None
    evidence=[]
    def sample():
        nonlocal pid
        require(not device.usb.problems and not device.usb.watchdog.is_set(),'设备故障或窗口结束')
        running=processes()
        require(len(running)==1 and pid in (None,running[0]),'原神进程退出或重新启动')
        pid=running[0]
        shot=request('screenshot','--scale','4','-o','door.png',network=bool(device.endpoint),timeout=15)
        row=dict(host_ns=time.monotonic_ns(),pid=pid,file=shot.name,sha256=digest(shot))
        append(folder/'door-samples.jsonl',row)
        evidence.append(row)
        print(shot.name,round(time.monotonic()-launch,2),pid,flush=True)
    ready=folder/'door-ready.json'
    time.sleep(3)
    while not ready.exists():
        require(remaining()>DURATION+RESERVE,'未确认开门画面，剩余时间不足以完成连续观测')
        sample()
        time.sleep(5)
    proof=read(ready)
    require(proof in evidence and proof['sha256']==digest(folder/proof['file']) and
            0<=time.monotonic_ns()-proof['host_ns']<=30_000_000_000,'开门画面与当前采集不一致')
    require(remaining()>DURATION+RESERVE and processes()==[pid],'开门窗口不足或进程变化')
    request('window-start',WINDOW)
    try:
        start=time.monotonic_ns()
        require(remaining()>=DURATION+RESERVE,'启动采集后剩余时间不足')
        for offset in range(0,DURATION+1,15):
            time.sleep(max(0,(start+offset*10**9-time.monotonic_ns())/1e9))
            sample()
            require(remaining()>0 and time.monotonic_ns()-start<(offset+15)*10**9,'画面采样超时')
        elapsed=(evidence[-1]['host_ns']-start)/1e9
        require(elapsed>=DURATION and processes()==[pid],'连续观测不足或进程变化')
    finally:
        request('window-end',WINDOW)
    save(folder/'door-window.json',dict(window=WINDOW,pid=pid,start_ns=start,duration_s=elapsed,
         confirmed=proof['file'],remaining_s=remaining(),watchdog_s=device.seconds,
         samples=[r for r in evidence if r['host_ns']>=start]))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='核对当前场次的开门画面后开始计时')
    parser.add_argument('run')
    parser.add_argument('screenshot')
    args=parser.parse_args()
    confirm(args.run,args.screenshot)

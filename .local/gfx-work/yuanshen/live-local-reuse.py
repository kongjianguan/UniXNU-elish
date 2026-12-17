import json,re,sys,runpy,time,traceback,subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
gate=runpy.run_path(str(here/'gate-local-reuse.py'))
from device import connected,Device,live,read,save,require,exclusive,board_lock,digest,append,metrics,watchdog,LOCAL,edb,token
from contextlib import ExitStack
import compact as artifact
import yuanshen
import update73 as u
folder=gate['folder']
name=folder.name
prior=read(LOCAL/'gfx-hil/update73b/application73.json')
crash='/private/var/mobile/Library/Logs/CrashReporter/'
def left(d):return d.probe_deadline-time.monotonic()
def observe(d):
    start=time.monotonic()
    while not d.endpoint and time.monotonic()-start<48:
        time.sleep(1)
        d.request('ping')
    info=json.loads(d.request('ls-info',u.identifier))
    save(folder/'app.json',info)
    require(info==prior,'原神登记变化')
    d.request('ioreg','IOAcceleratorES')
    require(not d.request('tu-get').strip(),'图形驱动有额外的选项')
    d.request('ls',crash)
    try:
        yuanshen.observe(d)
    except (RuntimeError,ValueError,TimeoutError) as error:
        print(type(error).__name__,str(error)[:115],flush=True)
        (folder/'observe-error.txt').write_text(traceback.format_exc())
        exe=info['path']+'/Yuanshen'
        while left(d)>80 and not d.usb.watchdog.is_set():
            if any(not line.startswith('[c3-gpu-fault2]') for line in d.usb.problems):break
            text=d.request('ps',network=bool(d.endpoint),timeout=10)
            ids=[int(row.split()[0]) for row in text.splitlines() if row.endswith(' '+exe)]
            shot=d.request('screenshot','--scale','4','-o','state.png',network=bool(d.endpoint),timeout=12)
            append(folder/'diagnostic.jsonl',dict(host_ns=time.monotonic_ns(),pids=ids,file=shot.name,sha256=digest(shot)))
            if not ids:break
            time.sleep(12)
        raise
    finally:
        if left(d)>50 and not d.usb.watchdog.is_set() and not connected():
            d.request('ioreg','IOAcceleratorES')
            d.request('ls',crash)
            d.request('klog','65536')
def main():
    with gate['disk'](181),ExitStack() as temporary:
        temporary.enter_context(artifact.stage(gate['candidate']))
        image=gate['prerequisites']()
        gate['ready'](image)
        state,errors=live['probe']()
        require(not errors and state['fastboot_host']=='mac',str(errors))
        save(gate['out']/'before-boot.json',state)
        with exclusive(board_lock):
            folder.mkdir(exist_ok=False)
            d=Device(folder,image['watchdog_seconds'])
            problem=None
            with d.usb:
                try:
                    d.start(gate['candidate'],image['sha256'])
                    temporary.close()
                    require(d.usb.visible.wait(88) and not d.usb.problems,'设备显示未就绪')
                    print('visible',round(left(d)),flush=True)
                    observe(d)
                except Exception as error:
                    problem=str(error)
                    (folder/'failure.log').write_text(traceback.format_exc())
                    print('problem',type(error).__name__,flush=True)
                finally:
                    if 'boot_start_ns' in d.timing:d.recover(False)
            log=folder/'console.log'
            raw=log.read_text(errors='replace')
            save(folder/'metrics.json',metrics['measure'](log,raw))
            result=dict(image=image,problem=problem,watchdog=d.usb.watchdog.is_set(),returned='returned_ns' in d.timing,faults=d.usb.problems,files={str(p.relative_to(folder)):digest(p) for p in folder.rglob('*') if p.is_file()})
            save(folder/'result.json',result)
            print('returned',result['returned'],'watchdog',result['watchdog'],'problem',bool(problem))
            watchdog.check_serial(raw,900)
            require(not problem and not result['faults'] and result['watchdog'] and result['returned'],'采集或恢复异常')
            require((folder/'door-window.json').is_file() and '[elish-game-frame] pid=' in raw,'缺少采集凭据')
if __name__=='__main__':main()

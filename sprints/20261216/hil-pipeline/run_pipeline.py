from pathlib import Path
import hashlib,json,runpy,sys,subprocess,threading,time,tomllib,traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager,ExitStack

root=Path.cwd()
work=root/'.local/hot-live'
tree=work/'tree-queue'
sys.path[:0]=[str(root/'sprints/20261216/hotupdate'),str(tree/'scripts/elish-hil')]
import capture,device
from device import save,read,require,exclusive,board_lock,digest,metrics

tag,name="hotapp02",sys.argv[1]
here=Path(__file__).resolve().parent
records=work/'tree-session'
tool=tree/'scripts/elish-live-test.py'
live=device.live
sys.path.insert(0,str(root/'scripts'))
host=runpy.run_path(str(root/'scripts/elish-live-test.py'))
require(tag.isalnum() and tag.startswith('hotapp') and live['RUN_ID'].fullmatch(name),'无效场次')
stage=root/'.local/images'/tag
firmware=work/('tree-'+tag)
collector=work/'tree-hotapp01/.local/scene-app'
candidate=stage/(tag+'-debug-hil.img')
baseline=root/'.local/images/p2-v11/p2-v11-debug-hil.img'
plan=live['Plan'](records)
node=plan.nodes['P0-HIL-PIPELINE']
out=stage/name
py=[sys.executable,'-B']
driver=[*py,tool,'--root',records]
session_args=['upstream','--img',candidate.relative_to(root),'--json']
def queue_idle():
    entries=[read(p) for p in (root/'.local/hil-queue').glob('*.json')]
    require(not any(e['state'] in ('pending','checking','ready','running') for e in entries),'有其他设备任务')
def git(folder,*args):
    return subprocess.check_output(['git','-C',folder,*args],text=True).strip()
def gates():
    queue_idle()
    plan.synchronized()
    commit=git(records,'rev-parse','HEAD')
    require(commit==git(tree,'rev-parse','HEAD')==git(root,'rev-parse','main') and git(firmware,'rev-parse','HEAD')==read(stage/'build-receipt.json')['commit'] and
            git(tree,'merge-base','HEAD',git(firmware,'rev-parse','HEAD'))==git(firmware,'rev-parse','HEAD') and
            not git(firmware,'status','--porcelain') and
            not git(tree,'status','--porcelain'),'冻结源码不符')
    require(read(stage/'invariants-receipt.json')['blocks']==0,'镜像不变量')
    for row in tomllib.loads((stage/'release-recipe.toml').read_text())['input'].values():
        path=Path(row['path'])
        require(digest((root if path.parts[0]=='.local' else firmware)/path)==row['sha256'],str(path))
    require(candidate.samefile(records/candidate.relative_to(root)) and
            board_lock.samefile(tree/'.local/p2-work/board.lock'),'镜像或设备锁不符')
    pre=json.loads(subprocess.check_output([*driver,'preflight',*session_args]))
    require(pre['go'] and not pre['missing'] and node['id'] in pre['ready'],str(pre['missing']))
    require(pre['status']['fastboot_host']=='mac' and pre['image']['watchdog_seconds']==300,'设备或看门狗')
    save(out/'preflight.json',pre)
    scaffold=json.loads(subprocess.check_output([*driver,'scaffold',*session_args,
                                                '--date','20261216','--run-id',name]))
    save(out/'scaffold.json',scaffold)
    session=read(records/scaffold['session'])
    require(session['commit']==commit and session['image']==pre['image'] and not session['attended_no_watchdog'],'建档变化')
    status=out/'status.json'
    with status.open('xb') as stream:
        subprocess.run(['scripts/elish-status.sh','--json'],check=True,stdout=stream)
    subprocess.run(['scripts/elish-status.sh','--gate','--require-clean-hil','--from-json',status],check=True)
    gate=out/'pregate.json'
    command=[*py,tree/'scripts/elish-pregate.py','--repo-root',tree,'--tier','tier_2','--phase','pre_review',
             '--status-json',status,'--patch-root',firmware,'--candidate',candidate,'--baseline',baseline,
             '--diff-base',git(tree,'rev-parse','433dab4^'),'--recipe',stage/'release-recipe.toml',
             '--provenance',stage/'build-receipt.json','--stage1-report',stage/'report.json','--out',gate]
    with (out/'gate.log').open('x') as log:
        subprocess.run(command,cwd=tree,check=True,stdout=log,stderr=subprocess.STDOUT)
    receipt=read(gate)
    live['check_gate'](node,session,receipt)
    require(receipt['tier']=='tier_2' and receipt['phase']=='pre_review','机器门禁未通过')
    print('gate',receipt['status'],receipt['stage3_status'],receipt['verified_patch_count'],flush=True)
    return session

clock=time.monotonic_ns
bundle='local.elish.Performance'
build=tree/'.local'/('client-'+name)
package=out/'package'
jobs=[name+'early',name]
runs=root/'.local/gfx-hil'
queue_lock=threading.Lock()
def mark(task,state,**extra):
    with queue_lock:
        row=dict(host_ns=clock(),wall_ns=time.time_ns(),task=task,state=state,**extra)
        device.append(out/'queue.jsonl',row)
        print(task,state,extra,flush=True)

@contextmanager
def task(key):
    mark(key,'started')
    try:yield
    except BaseException as exc:
        mark(key,'failed',error=str(exc))
        raise
    mark(key,'finished')

def background(task_name,cmd,path,cwd=root):
    with task(task_name),(out/path).open('xb') as log:
        subprocess.run(cmd,cwd=cwd,check=True,stdout=log,stderr=subprocess.STDOUT,timeout=100)
    return digest(out/path)

def check_sources():
    client=Path(device.edb.__file__).resolve().relative_to(root)
    frozen=(tree/client).read_text().split('class SerialFrames:',1)[1].split('def run_commands(',1)[0]
    require(frozen==(root/client).read_text().split('class SerialFrames:',1)[1].split('def run_commands(',1)[0],'串口客户端已变化')
    files=[Path(f.__file__) for f in (device.edb,device,capture,capture.transfer,capture.common,device.serial.serialposix)]
    require(files[1]==tree/'scripts/elish-hil/device.py','设备客户端来源不符')
    for f in files[2:5]:
        require(digest(f)==digest(tree/f.relative_to(root)),f'运行源码与提交不符 {f}')
    files.extend([here/'audit_cdc.py',here.parent/'hotupdate/verify_hil.py',tool])
    return dict(scripts={str(f.relative_to(root)):digest(f) for f in files},pyserial=device.serial.VERSION,
                host=git(tree,'rev-parse','HEAD'),firmware=git(firmware,'rev-parse','HEAD'),
                client=digest(tree/client),driver=digest(Path(__file__)))

def confirm(session,job):
    queue_idle()
    state,errors=host['probe']()
    require(not errors and state['fastboot_host']=='mac',str(errors))
    require(live['inspect_image'](root,candidate,False)==session['image'] and not git(tree,'status','--porcelain') and
            git(tree,'rev-parse','HEAD')==session['commit']==git(records,'rev-parse','HEAD') and
            git(root,'merge-base','main',session['commit'])==session['commit'],'启动前来源变化')
    require(read(out/'sources.json')==check_sources(),'执行脚本变化')
    live['check_gate'](node,session,read(out/'pregate.json'))
    live['stage3']()['check_status_time'](read(out/'status.json'),600)
    save(out/(job+'-before-boot.json'),state)

def online(d):
    require(d.usb.visible.wait(75) and not d.usb.problems,'显示未就绪')
    d.request('swipe','800','2450','800','1100','350')
    deadline=time.monotonic()+55
    while not d.endpoint and time.monotonic()<deadline:
        time.sleep(1)
        d.request('ping')
    require(d.endpoint and d.end-time.monotonic()>220,'网络或剩余时间不足')
    for _ in range(3):
        d.request('ping',network=True)
        if json.loads((d.folder/'requests.jsonl').read_text().splitlines()[-1])['transport']=='tcp':break
        time.sleep(1)
    else:raise RuntimeError('TCP 探测未成功')
    for _ in range(10):
        status=json.loads(d.request('hotupdate-status'))
        if all(status['components'][c]['installed'] for c in (capture.app,capture.service)):
            return status
        time.sleep(1)
    raise RuntimeError('服务尚未注册')

def shot(d,title):
    d.request('screenshot','--scale','4','-o',title+'.png',network=True)

def sample(d,key):
    rc,body=d.request('monitor-check',network=True).split('\n',1)
    require(rc=='exit=0',rc)
    data=json.loads(body)
    save(d.folder/(key+'.json'),dict(seq=d.seq,sample=data))
    require(data['ok'] and data['progress'] and data['health']['kernel'] and data['health']['bundle']==bundle and
            data['client']['pid']==data['health']['pid'],'采样异常 '+key)
    print(key,d.seq,data['client']['pid'],data['acknowledged'],data['hud']['options']['interval_ms'],flush=True)
    return data


def springboard(d):
    found=[line.split()[0] for line in d.request('ps',network=True).splitlines()
           if line.endswith('/SpringBoard.app/SpringBoard')]
    return found[0] if len(found)==1 else None

def inventory(d,key):
    text=d.request('ls-apps',network=True)
    names=text.splitlines()
    require(len(names)>20,'应用清单为空')
    result=dict(seq=d.seq,rows=len(names),ordered_sha256=hashlib.sha256('\n'.join(sorted(names)).encode()).hexdigest(),
                identifiers=sum(bool(line.partition('\t')[0]) for line in names),
                performance=[line for line in names if line.startswith(bundle+'\t')])
    save(d.folder/(key+'.json'),result)
    print(key,result,flush=True)
    return result

def desktop(d):
    health=[]
    start=time.monotonic()
    before=inventory(d,'inventory-before')
    refreshed=False
    while time.monotonic()-start<122:
        pid=springboard(d)
        health.append(dict(host_ns=clock(),seq=d.seq,pid=pid))
        save(d.folder/'springboard.json',health)
        if len(health)>=6 and pid and all(t['pid']==pid for t in health[-6:]):
            if refreshed:
                after=inventory(d,'inventory-after')
                require(set((d.folder/f"{before['seq']:03d}.txt").read_text().splitlines())==
                        set((d.folder/f"{after['seq']:03d}.txt").read_text().splitlines()),'应用索引变化')
            print('SpringBoard',pid,'elapsed',round(time.monotonic()-start,2),flush=True)
            return
        if not refreshed and len(health)>=6 and (len(set(t['pid'] for t in health))>=2 or len(health)>=9):
            shot(d,'startup')
            reply=d.request('ls-rebuild-uid','501',timeout=36)
            require(reply in ('rebuild_uid=1','rebuild_uid=async_in_progress'),'桌面用户应用索引没有开始重建')
            refreshed=True
            print('uid501',reply,flush=True)
        time.sleep(2)
    raise RuntimeError('SpringBoard 持续退出')

def registration(d):
    with task('registration'):
        limit=time.monotonic()+80
        while time.monotonic()<limit:
            ps=d.request('ps',network=True)
            if 'SpringBoard.app/SpringBoard' in ps:
                try:
                    raw=d.request('monitor-check',network=True,timeout=22)
                except RuntimeError:
                    raw=(d.folder/f'{d.seq:03d}.txt').read_text()
                    if raw.startswith('exit=3\n') and 'images=1' in raw and '未收到完整的 XPC 回复' in raw:
                        time.sleep(2)
                        continue
                    if not raw.startswith('exit=4\n'):raise
                report=json.loads(raw.split('\n',1)[1])
                require(report['images'] and report['container_error']==0,'镜像或容器校验异常')
                if report['registration']==0 and report['registered'] and report['installation']:
                    if not report['health']['screen_sequence']:
                        time.sleep(2)
                        continue
                    save(d.folder/'registration.json',dict(seq=d.seq,sample=report))
                    return
            time.sleep(2)
        raise RuntimeError('应用或服务未完成注册')

def launch(d):
    with task('launch'):
        initial=d.request('ps',network=True)
        require('ElishPerformance' not in initial and len(initial)>100,'应用已运行或进程列表异常')
        processes=[dict(seq=d.seq,app_lines=[])]
        for label in ('cold','warm'):
            if label=='warm':
                d.request('swipe','780','2558','780','1990','70')
                time.sleep(1.5)
                shot(d,'home')
                ps=d.request('ps',network=True)
                processes.append(dict(seq=d.seq,app_lines=[line for line in ps.splitlines() if 'ElishPerformance.app/' in line]))
                require(len(processes[1]['app_lines'])==1,'热启动前应用进程异常')
                save(d.folder/'processes.json',processes)
            d.request('window-start',label)
            try:
                d.request('open-app',bundle)
                time.sleep(2)
            finally:d.request('window-end',label)
            sample(d,label)
            shot(d,label)

def control(d,label):
    found=d.request('ax','find','--bundle',bundle,'--label',label,'--visible','true','-o','control.json',network=True)
    require(found['count']==1 and found['nodes'][0]['enabled'],label+' 控件无效')
    x,y,w,h=found['nodes'][0]['frame']
    d.request('tap',str(round(2*x+w)),str(round(2*y+h)),'93')
    time.sleep(.8)

def tuning(d):
    with task('tuning'):
        initial=sample(d,'initial')['hud']
        require(not initial['enabled'] and initial['options']['interval_ms']==500,'需要已关闭且默认间隔的悬浮窗')
        d.request('ax','status')
        try:
            control(d,'开启悬浮窗')
            d.request('tap','66','87','93')
            time.sleep(.8)
            control(d,'悬浮窗设置')
            shot(d,'settings')
            start=sample(d,'active')['hud']
            require(start['active'],'悬浮窗未开启')
            try:
                control(d,'0.25 秒')
                changed=sample(d,'changed')['hud']
                shot(d,'changed')
                require(changed['options']==dict(initial['options'],interval_ms=250),'刷新间隔读回失败')
            finally:
                control(d,'0.5 秒')
            restored=sample(d,'reset')['hud']
            shot(d,'reset')
            require(restored['options']==initial['options'],'刷新间隔未还原')
            d.request('tap','58','89','93')
            time.sleep(.8)
            control(d,'关闭悬浮窗')
            off=sample(d,'off')['hud']
            require(not off['enabled'] and off['options']==initial['options'],'悬浮窗未恢复')
        finally:
            d.request('ax','close')
            d.request('ax','status')

def update(d):
    with task('update'):
        d.request('window-start','hotupdate')
        args=capture.transfer.parser().parse_args(['--tcp',d.endpoint,'apply',str(package),
             '--companion-build',str(collector/'build.json'),'--companion-binary',str(collector/'elish-performanced')])
        print('transaction',capture.capture(args,d.folder/'transaction'),flush=True)
        d.request('window-end','hotupdate')
        shot(d,'restored')
        d.request('hotupdate-status')

def analyze(job):
    with task('analyze-'+job):
        folder=runs/job
        log=folder/'console.log'
        measured=metrics['measure'](log,log.read_text(errors='replace'))
        save(folder/'metrics.json',measured)
        require(not measured['errors'] and not metrics['check_budgets'](measured,['gpu_faults=0']),str(measured['errors']))
        print('sample',job,measured['swaps']['t'],measured['gpu'],flush=True)

def run_job(pool,session,job):
    early=job!=name
    with task('confirm-'+job):
        confirm(session,job)
    folder=runs/job
    image=session['image']
    with exclusive(board_lock):
        folder.mkdir()
        d=device.Device(folder,image['watchdog_seconds'])
        ready=False
        with d.usb:
            try:
                mark(job,'running')
                def during_boot(fn,*args):
                    until=time.monotonic()+55
                    while 'boot_ok_ns' not in d.timing:
                        require(time.monotonic()<until,'临时启动未成功')
                        time.sleep(.02)
                    return fn(*args)
                if early:
                    compiler=pool.submit(during_boot,background,'compile', [*py,'scripts/elish-performance-app/build.py',
                        '--app-only','--output',build,'--version','1.1','--build','2'],'build.log',tree)
                    checks=pool.submit(during_boot,background,'validate', [*py,'scripts/validate-dag.py'],'dag.log',tree)
                    previous=pool.submit(during_boot,background,'analyze-recovery', [*py,'sprints/20261216/hotupdate/verify_hil.py'],
                                         'recovery.json')
                else:
                    previous=pool.submit(during_boot,analyze,jobs[0])
                    audit=pool.submit(during_boot,background,'component-check',
                                      [*py,here/'audit_cdc.py',name],'component.log')
                d.start(candidate,image['sha256'])
                save(folder/'first-open.json',d.usb.first_open)
                print('CDC',d.usb.first_open,flush=True)
                d.request('window-start','inventory')
                with task('connect-'+job):
                    status=online(d)
                    save(folder/'online.json',status)
                if early:
                    with task('check-early'):
                        inventory(d,'inventory-before')
                        shot(d,'early')
                        d.request('ls-info',bundle)
                        checks.result()
                        previous.result()
                        compiler.result()
                        appdir=build/'ElishPerformance.app'
                        receipt=capture.common.pack_package(capture.app,appdir,'1.1',package,build='2')
                        save(out/'packed.json',receipt)
                        save(out/'verified.json',capture.common.verify_package(package))
                        d.request('ping')
                        d.request('window-end','inventory')
                        time.sleep(3.2)
                else:
                    require(status['boot_session']!=read(runs/jobs[0]/'online.json')['boot_session'],'未重新启动')
                    audit.result()
                    with task('desktop'):
                        desktop(d)
                    d.request('window-end','inventory')
                    registration(d)
                    d.request('swipe','780','2558','780','1990','70')
                    time.sleep(2)
                    launch(d)
                    remaining=d.usb.first_open['host_ns']/1e9+300-time.monotonic()
                    require(remaining>83,'看门狗剩余时间不足以完成更新和恢复')
                    update(d)
                    tuning(d)
                    previous.result()
                    with task('stability'):
                        stop=min(time.monotonic()+25,d.usb.first_open['host_ns']/1e9+272)
                        while not d.usb.watchdog.is_set() and time.monotonic()<stop:
                            require(not d.usb.problems,'硬件故障')
                            d.request('ping')
                            sample(d,'steady-'+str(d.seq))
                            if d.usb.watchdog.wait(7):break
                ready=True
            except BaseException as error:
                (folder/'failure.log').write_text(traceback.format_exc())
                print('problem',str(error),flush=True)
                if d.usb.ready.is_set() and d.end-time.monotonic()>175:
                    shot(d,'failure')
                raise
            finally:
                if 'boot_start_ns' in d.timing:d.recover(early and ready)
                mark(job,'returned',timing=d.timing.get('returned_ns'),early=early and ready,deadline=d.usb.watchdog.is_set())
    require(not d.usb.problems and 'returned_ns' in d.timing and d.usb.watchdog.is_set()!=early,'归还异常')
    log=folder/'console.log'
    text=log.read_text(errors='replace')
    require('[c3-gui] watchdog start duration=300' in text and '[c3-gui] APSS handoff ' in text,'开头日志缺失')
    if early:
        require('orderly reboot' in (folder/'boot.log').read_text(),'受控重启回执缺失')
    else:
        analyze(job)
        live['check_telemetry'](node,log,session)
        print('check_telemetry PASS',flush=True)
        print(capture.verify(folder/'transaction'),flush=True)

def main():
    out.mkdir()
    save(out/'sources.json',check_sources())
    mark(name,'submitted',jobs=jobs)
    with task('pregate'):
        session=gates()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for job in jobs:run_job(pool,session,job)
    mark(name,'complete')
if __name__=='__main__':
    with ExitStack() as resources:
        while True:
            try:
                quota=resources.enter_context(capture.common.disk_reservation(72))
                break
            except BlockingIOError:
                time.sleep(.25)
        print(quota['quotas']['mac'],flush=True)
        main()

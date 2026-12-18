import json
import plistlib
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time
from zipfile import ZipFile

from device import ROOT,append,digest,edb,exclusive,require,save

SPRINT=ROOT/'sprints/20261215'
P2=SPRINT/'p2-display-120hz'
MONITOR=ROOT/'scripts/elish-performance-app'
REMOTE='/private/var/db/elish-performance/'
GAME='com.bilibili.star'
PREFS='com.apple.Preferences'
SCENARIOS={
    'boot':('BOOT-STABILITY',SPRINT/'boot-stability/capture.py'),
    'unity':('UNITY-DATA',SPRINT/'unity-data/capture.py'),
    'game':('P0-UPSTREAM-GFX',P2/'encoding.py'),
    'game-launch':('P0-UPSTREAM-GFX',None),
    'yuanshen-door':('P0-UPSTREAM-GFX',ROOT/'scripts/elish-hil/yuanshen.py'),
    'textures':('P0-UPSTREAM-GFX',None),
    'gpu-reports':('P0-UPSTREAM-GFX',None),
    'weather':('P0-UPSTREAM-GFX',None),
    'install':('P0-HIL-PIPELINE',ROOT/'scripts/elish-install.py'),
    'install-staged':('P0-HIL-PIPELINE',None),
    'app-store':('P0-HIL-PIPELINE',ROOT/'scripts/elish-hil/app_store.py'),
    'store-product':('P0-HIL-PIPELINE',ROOT/'scripts/elish-hil/app_store.py'),
    'hotupdate-status':('P0-HIL-PIPELINE',ROOT/'scripts/elish-hotupdate/common.py'),
    'hotupdate-inventory':('P0-HIL-PIPELINE',ROOT/'scripts/elish-hil/hotupdate_inventory.py'),
    'package-digest':('P0-HIL-PIPELINE',None),
    'portrait':('P2-DISPLAY-120HZ',P2/'capture.py'),
    'landscape':('P2-DISPLAY-120HZ',P2/'capture.py'),
    'storage':('STORAGE-FS-MEM',SPRINT/'storage-settings/capture.py'),
    'settings':('P0-HIL-PIPELINE',None),
    'inventory':('STORAGE-FS-MEM',None),
}


def transfer(device,path,destination):
    request=device.request
    info=request('stat',path)
    size=int(re.search(r'\bsize=(\d+)\b',info)[1])
    require(0<size<=128*1024**2,'文件大小越界')
    temp=destination.with_suffix(destination.suffix+'.partial')
    with device.download(),temp.open('xb') as out:
        while out.tell()<size:
            take=min(65536,size-out.tell())
            data=request('cat',path,str(out.tell()),str(take),network=True)
            require(len(data)==take,'读取数据不完整')
            out.write(data)
    if destination.suffix=='.elishperf':
        require(request('stat',path)==info,'录制尚未停止')
        report=runpy.run_path(str(MONITOR/'verify.py'))['verify'](temp)
        save(device.folder/'recording.json',report)
    temp.rename(destination)
    return dict(observed=info,remote=path,bytes=size,sha256=digest(destination))


def export(device,script,run,*args):
    require(run==device.folder.name,'采集目录不一致')
    if script=='play-export.py':
        name,pid=args
        require(re.fullmatch(r'[A-F0-9-]{36}\.elishperf',name) and pid.isdecimal(),'录制身份异常')
        item=transfer(device,REMOTE+name,device.folder/name)
        save(device.folder/'recording-source.json',dict(**item,pid=int(pid)))
        return
    require(script=='pull.py','未知采集接口')
    path,label=args
    require(label in ('display','game') and path.endswith('/m2v/elish-'+label+'.trace'),'图形追踪路径错误')
    item=transfer(device,path,device.folder/(label+'.trace'))
    append(device.folder/'frames.jsonl',dict(name=label,**item))


def analyze(folder):
    if (folder/'door-application.json').exists():
        require((folder/'door-window.json').is_file(),'原神开门观测没有完成')
        frames=runpy.run_path(str(ROOT/'sprints/20261216/r45-watchdog-900/frames.py'))
        report=frames['measure'](folder,'door-samples.jsonl',False,None,None,None)
        save(folder/'door-frames.json',report)
        require(not report['animation_interrupted'],
                f"开门动画连续性检查失败，最长无完成帧时间 {report['longest_silence_us']/1e6:.3f} 秒，连续重复截图 {len(report['repeated_screens'])} 张")
        return
    source=folder/'recording-source.json'
    if not source.exists():return
    file,=folder.glob('*.elishperf')
    metadata=json.loads(source.read_bytes())
    require(digest(file)==metadata['sha256'],'录制摘要不一致')
    for kind in ('app','screen') if (folder/'game-pid.txt').exists() else ('screen',):
        args=[sys.executable,'-B',MONITOR/'analyze.py',file,'--pid',str(metadata['pid']),
              '--target-fps','120','--source',kind]
        report=json.loads(subprocess.check_output(args,cwd=ROOT))
        save(folder/(file.name+'.'+kind+'.json'),report)


def foreground(request,bundle):
    request('open-app',bundle)
    deadline=time.monotonic()+22
    while time.monotonic()<deadline:
        try:
            info=request('ax','find','--bundle',bundle,'--visible','true','-o','foreground.json')
            if info.get('bundle')==bundle and info['count']:return info
        except RuntimeError as error:
            if not any(s in str(error) for s in ('AX bundle mismatch','AX foreground changed','AX primaryApp unavailable','AX stale reference')):raise
        time.sleep(.4)
    raise TimeoutError(bundle+' 尚未进入前台')


def weather(request):
    bundle='com.apple.weather'
    request('screenshot','--scale','4','-o','widgets.png')
    request('window-start','weather')
    try:
        start=foreground(request,bundle)
        for label in ('cold','settled'):
            time.sleep(3 if label=='cold' else 12)
            request('screenshot','--scale','4','-o',label+'.png')
            tree=request('ax','tree','--bundle',bundle,'-o',label+'.json')
            require(tree['pid']==start['pid'] and tree['nodes'],'天气前台进程变化或控件树为空')
        request('ps')
    finally:
        request('window-end','weather')
        request('ax','close')


def settings(request):
    foreground(request,PREFS)
    try:
        first=request('ax','find','--bundle',PREFS,'--type','Button','--visible','true','-o','controls.json')
        require(first['count']>0,'未读取到设置控件')
        request('screenshot','--scale','4','-o','settings.png')
        request('window-start','scroll')
        try:
            for a,b in [(1950,650),(650,1950)]*4:
                request('swipe','300',str(a),'300',str(b),'470')
                time.sleep(.38)
        finally:request('window-end','scroll')
        request('screenshot','--scale','4','-o','settings.png')
        last=request('ax','status')
        require(last.get('bundle')==PREFS and last['pid']==first['pid'],'设置进程发生变化')
    finally:request('ax','close')


def inventory(request):
    request('window-start','inventory')
    try:
        request('ping')
        request('ps')
        request('storage-info')
        request('screenshot','--scale','4','-o','home.png')
        request('ax','status')
        request('ax','close')
        request('ping')
    finally:request('window-end','inventory')


def game_launch(request,folder):
    request('window-start','game-launch')
    try:
        info=json.loads(request('ls-info',GAME))
        require(info['identifier']==GAME and info['version']=='10.1.3','邦多利版本不符')
        executable=info['path']+'/'+info['executable']
        def process():
            return [int(line.split()[0]) for line in request('ps').splitlines() if line.endswith(' '+executable)]
        require(not process(),'游戏已经启动，无法测量冷启动')
        request('ping')
        start=time.monotonic()
        try:
            request('open-app',GAME)
        except RuntimeError:
            request('ps')
            request('screenshot','--scale','4','-o','launch-error.png')
            request('ls','/private/var/mobile/Library/Logs/CrashReporter')
            raise
        deadline=start+35
        while time.monotonic()<deadline:
            running=process()
            if running:break
            time.sleep(.5)
        require(len(running)==1,'启动后未找到唯一的游戏进程')
        pid,=running
        observed=time.monotonic()-start
        samples=[]
        for offset in (12,32,70,110):
            while time.monotonic()<start+offset:
                time.sleep(min(5,max(0,start+offset-time.monotonic())))
            require(process()==[pid],'游戏进程已退出或发生变化')
            shot=request('screenshot','--scale','4','-o',f'launch-{offset}.png')
            state=request('ax','status') if samples else request('ax','find','--bundle',GAME,'--type','Application')
            require(state.get('pid')==pid and state.get('bundle')==GAME,'游戏前台进程发生变化')
            samples.append(dict(elapsed_s=round(time.monotonic()-start,3),file=shot.name,sha256=digest(shot)))
            save(folder/'game-launch.json',dict(pid=pid,version=info['version'],build=info['build'],
                                                process_observed_s=round(observed,3),samples=samples))
        request('ping')
    finally:
        request('window-end','game-launch')
        request('ax','close')


def install_staged(request,folder,job):
    ipa=Path(job['ipa'])
    expected=job['ipa_sha256']
    require(digest(ipa)==expected,'安装包身份变化')
    with ZipFile(ipa) as archive:
        member,=[name for name in archive.namelist() if re.fullmatch(r'Payload/[^/]+[.]app/Info[.]plist',name)]
        bundle=plistlib.loads(archive.read(member))
        expanded=sum(entry.file_size for entry in archive.infolist())
    identifier=bundle['CFBundleIdentifier']
    version=bundle['CFBundleShortVersionString']
    build=bundle['CFBundleVersion']
    require(bundle['CFBundlePackageType']=='APPL' and re.fullmatch('[A-Za-z0-9.-]+',identifier),'应用标识无效')
    request('window-start','install-staged')
    try:
        try:
            info=json.loads(request('ls-info',identifier))
        except RuntimeError as error:
            if 'application: No such file or directory' not in str(error):raise
            info=None
        directory='/private/var/mobile/Library/Logs/CrashReporter'
        listing=request('ls',directory).splitlines()
        names=[name for name in listing if name.startswith(('installd','JetsamEvent','panic-','SpringBoard-',bundle['CFBundleExecutable']+'-'))]
        save(folder/'install-state.json',dict(application=info,diagnostics=sorted(names)[-20:]))
        if info is None or (info['version'],info['build'])!=(version,build):
            path='/private/var/ngpu/install-'+expected+'.ipa'
            before=request('stat',path)
            require(before.startswith('mode=0100') and ' uid=0 ' in before and
                    int(re.search(r'\bsize=(\d+)',before)[1])==ipa.stat().st_size,'暂存包身份或大小不符')
            storage=json.loads(request('storage-info'))
            require(storage['volumes']['/private/var']['free']>=expanded,'解包空间不足')
            request('open-app',PREFS)
            actual=request('sha256',path,timeout=150)
            require(actual==expected and before==request('stat',path),'安装包摘要或文件状态不符')
            save(folder/'package-digest.json',dict(stat=before,sha256=actual))
            request('ping')
            command=('ls-install',path,'Developer',identifier)
            result=request(*command,timeout=edb.command_timeout(command))
            require(result.strip()=='installed=1',result)
            info=json.loads(request('ls-info',identifier))
        require((info['identifier'],info['version'],info['build'])==(identifier,version,build),'已安装版本不符')
        request('screenshot','--scale','4','-o','before-launch.png')
        request('open-app',identifier)
        process=info['path']+'/'+info['executable']
        samples=[]
        for delay in (6,15,25):
            time.sleep(delay)
            pids=[int(line.split()[0]) for line in request('ps').splitlines() if line.endswith(' '+process)]
            image=request('screenshot','--scale','4','-o','game.png')
            samples.append(dict(pids=pids,image=image.name,sha256=digest(image)))
            save(folder/'installation.json',dict(application=info,samples=samples))
            require(len(pids)==1 and pids==samples[0]['pids'],'应用进程中断')
    except (RuntimeError,ValueError):
        request('klog','65536')
        request('oslog-query','180','process=installd')
        raise
    finally:
        request('window-end','install-staged')


def execute(device,task,job):
    _,script=SCENARIOS[task]
    folder=device.folder
    request=device.request
    if task=='install-staged':
        with exclusive(ROOT/'.local/elish-install.lock'):
            return install_staged(request,folder,job)
    if task=='app-store':return runpy.run_path(str(script))['inspect_store'](request,folder)
    if task=='store-product':return runpy.run_path(str(script))['product_link'](request,folder)
    if task=='hotupdate-inventory':
        tag=job['tag']
        manifest=json.loads((ROOT/'.local/images'/tag/(tag+'.manifest.json')).read_text())
        policy=json.loads((ROOT/'tools/adrenoprobed/hotupdate-policy.json').read_text())
        request('window-start',task)
        try:return runpy.run_path(str(script))['collect'](request,folder,manifest,policy)
        finally:request('window-end',task)
    if task=='hotupdate-status':
        common=runpy.run_path(str(script))
        policy=common['load_policy']()
        request('window-start',task)
        try:
            status=json.loads(request(task,timeout=80))
            common['validate_status'](status,policy)
            for component in policy['components']:
                common['component_state'](status,component['id'])
            save(folder/'hotupdate-status.json',status)
        finally:request('window-end',task)
        return
    if task=='game-launch':return game_launch(request,folder)
    if task=='yuanshen-door':return runpy.run_path(str(script))['observe'](device,trace=job.get('door_trace',False))
    if task=='gpu-reports':
        directory='/private/var/mobile/Library/Logs/CrashReporter'
        listing=request('ls',directory).splitlines()
        selected=sorted(name for name in listing if re.fullmatch(r'adrenoprobed-[0-9-]+(?:[.]\d+)?[.]ips',name))
        for name in selected[-2:]:
            path=directory+'/'+name
            info=request('stat',path)
            length=int(re.search(r'\bsize=(\d+)',info)[1])
            require(0<length<=2**20,'异常报告大小超限')
            with (folder/name).open('xb') as out:
                for pos in range(0,length,65536):
                    size=min(65536,length-pos)
                    data=request('cat',path,str(pos),str(size))
                    require(len(data)==size,'异常报告传输中断')
                    out.write(data)
        request('ping')
        return
    if task=='package-digest':
        expected=job['package_digest']
        path='/private/var/ngpu/install-'+expected+'.ipa'
        request('window-start','package-digest')
        try:
            before=request('stat',path)
            actual=request('sha256',path,timeout=150)
            require(actual==expected and before==request('stat',path),'安装包摘要或文件状态不符')
            save(folder/'package-digest.json',dict(sha256=actual,stat=before))
        finally:
            request('window-end','package-digest')
        return
    if task=='textures':
        monitor='local.elish.Performance'
        app=foreground(request,monitor)
        for label in ('监测设置','显示与触控测试'):
            pressed=request('ax','press','--bundle',monitor,'--label',label)
            require(pressed['dispatched'],'无法打开'+label)
            time.sleep(.8)
        request('screenshot','--scale','4','-o','before-textures.png')
        request('window-start','textures')
        try:
            pressed=request('ax','press','--bundle',monitor,'--type','Button','--label','纹理测试')
            require(pressed['dispatched'],'纹理测试未启动')
            deadline=time.monotonic()+50
            while time.monotonic()<deadline:
                time.sleep(1)
                result=request('ax','find','--bundle',monitor,'--identifier','ep.textures.result','-o','result.json')
                require(result['pid']==app['pid'] and result['count']==1,'纹理测试进程或结果数量异常')
                node=result['nodes'][0]
                if '正在写入' not in node['label'] and '将同时保留' not in node['label']:break
            else:raise TimeoutError('纹理测试超时')
            save(folder/'textures.json',result)
            request('screenshot','--scale','4','-o','after-textures.png')
            require('36 张纹理像素全部一致' in node['label'] and '576 MiB' in node['label'],'纹理像素核对失败')
            request('ping')
            request('klog','65536')
        finally:
            request('window-end','textures')
            request('ax','close')
        return
    if task=='install':
        ipa=Path(job['ipa'])
        require(digest(ipa)==job['ipa_sha256'],'安装包身份变化')
        with ZipFile(ipa) as archive:
            expanded=sum(member.file_size for member in archive.infolist())
        info=json.loads(request('storage-info'))
        require(info['volumes']['/private/var']['free']>=ipa.stat().st_size+expanded,'安装空间不足')
        request('ls','/private/var/mobile/Library/Logs/CrashReporter')
        request('klog','65536')
        for _ in range(45):
            request('ping')
            if device.endpoint:break
            time.sleep(1)
        require(device.endpoint,'尚未连接无线网络')
        request('window-start','install')
        try:
            with (folder/'install.log').open('x') as log:
                result=subprocess.run([sys.executable,'-Bu',script,ipa,'--tcp',device.endpoint,'--launch'],
                                      cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:
                if device.usb.ready.is_set():
                    request('klog','65536')
                    request('oslog-query','90','process=installd')
                result.check_returncode()
            request('screenshot','--scale','4','-o','game.png')
        finally:
            if device.usb.ready.is_set():request('window-end','install')
        return
    if task=='weather':return weather(request)
    if task=='settings':return settings(request)
    if task=='inventory':return inventory(request)
    entry=runpy.run_path(str(script))['exercise']
    if task in ('portrait','landscape','game'):
        return entry(request,folder,lambda *words:export(device,*words))
    return entry(request,folder)

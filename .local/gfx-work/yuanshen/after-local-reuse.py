import sys,json,time,subprocess,re
from pathlib import Path
sys.path.insert(0,'scripts/elish-hil')
from device import LOCAL,require,edb,token,connected,watchdog,read,save,exclusive,board_lock,digest
import update73 as u
here=Path(__file__).resolve().parent
name,label=sys.argv[1:]
folder=LOCAL/'gfx-hil'/name
window=folder/'door-window.json'
until=time.monotonic()+801
while not window.exists():
    if (folder/'observe-error.txt').exists() or (folder/'failure.log').exists() or (folder/'result.json').exists():raise RuntimeError('未完成观测')
    if time.monotonic()>until:raise TimeoutError(name)
    time.sleep(1)
report=read(window)
require(report['duration_s']>=300 and report['watchdog_s']==900 and len(report['samples'])==21,'观测时段不完整')
pid=report['pid']
def check():
    owners=subprocess.check_output(['lsof','-t',board_lock],text=True).strip().splitlines()
    require(len(owners)==1 and 'live-'+label+'.py '+name in subprocess.check_output(['ps','-p',owners[0],'-o','command='],text=True),'会话所有者变化')
    raw=(folder/'console.log').read_text(errors='replace')
    watchdog.check_serial(raw,900,finished=False)
    require(not connected() and 'watchdog deadline reached' not in raw and not (folder/'result.json').exists(),'看门狗状态变化')
    require(int(re.findall(r'\[c3-gui\] t=(\d+)',raw)[-1])<840,'剩余时间不足')
    return raw
check()
for r in report['samples']:
    require(r['pid']==pid and digest(folder/r['file'])==r['sha256'],'进程或截图变化')
subprocess.run([sys.executable,'-Bu',here/'door-state.py',name],check=True)
s=folder
app=read(folder/'app.json')
ops=[json.loads(l) for l in (folder/'requests.jsonl').read_text().splitlines()]
addr=re.search(r'\bip=(\d+\.\d+\.\d+\.\d+)',(folder/[r['file'] for r in ops if r['argv']==['ping']][-1]).read_text())[1]+':4822'
(folder/'settings').mkdir(exist_ok=True)
raw=check()
with exclusive(folder/'settings/controls.lock'),edb.EncryptedTcpClient(addr,token) as tcp:
    dev=u.host_type(tcp)
    require(json.loads(dev.call('ls-info',u.identifier))==app,'应用登记变化')
    def ids():
        return [int(row.split()[0]) for row in dev.call('ps').splitlines() if row.endswith(' '+app['path']+'/Yuanshen')]
    require(ids()==[pid],'进程变化')
    snap=s/'after-door.png'
    snap.write_bytes(edb.decode_escr_to_png(dev.read('screenshot','4'))[-1])
    criterion=[('100x128+150+256',.025),('48x106+8+265',.011),('400x640+0+0',.16)]
    ref=s/'after-door.png'
    for index in range(6):
        check()
        snap=s/('verify-after-'+str(time.monotonic_ns())+'.png')
        snap.write_bytes(edb.decode_escr_to_png(dev.read('screenshot','4'))[-1])
        distances=[float(subprocess.check_output(['magick',ref,snap,'-crop',roi,'+repage','-metric','RMSE','-compare','-format','%[distortion]','info:'])) for roi,limit in criterion]
        print(ref.name,snap.name,distances)
        if all(a<b for a,(_,b) in zip(distances,criterion)):break
        ref=snap
    else:raise ValueError('连续画面变化')
    require(ids()==[pid],'进程变化')
    dev.call('kill',str(pid),'15')
    time.sleep(3)
    require(not ids(),'游戏进程未退出')
    (s/'home.png').write_bytes(edb.decode_escr_to_png(dev.read('screenshot','4'))[-1])
    print('closed',pid,'thermal',re.findall(r'throttle=(\d+)',raw)[-1])
with (here/('end'+name[-3:]+'.log')).open('x') as f:subprocess.run([sys.executable,'-B',here/(label+'-stats.py'),name,'door-state'],stdout=f,check=True)
print('window',report['duration_s'],'remaining',report['remaining_s'])

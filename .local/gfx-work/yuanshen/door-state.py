from pathlib import Path
import json,hashlib,re,runpy,subprocess,sys,time
sys.path.insert(0,'scripts/elish-hil')
from device import LOCAL,edb,require,save,token,read,connected,append
host_type=runpy.run_path('scripts/elish-install.py')['Device']
folder=LOCAL/'gfx-hil'/sys.argv[1]
require(not connected() and not (folder/'result.json').exists() and (folder/'door-samples.jsonl').is_file(),'测试状态')
ops=[json.loads(l) for l in (folder/'requests.jsonl').read_text().splitlines()]
reply=(folder/[r['file'] for r in ops if r['argv']==['ping']][-1]).read_text()
endpoint=re.search(r'\bip=(\d+\.\d+\.\d+\.\d+)',reply)[1]+':4822'
reference=read(folder/'app.json')
root=folder/'door-state'
root.mkdir(exist_ok=False)
base='/private/var/db/diagnostics/'
budget=25<<20
def op(*args):
    with edb.EncryptedTcpClient(endpoint,token) as tcp:
        return host_type(tcp).call(*args)
require(json.loads(op('ls-info',reference['identifier']))==reference,'设备或应用不匹配')
crash='/private/var/mobile/Library/Logs/CrashReporter/'
previous=set((folder/[r['file'] for r in ops if r['argv']==['ls',crash]][0]).read_text().splitlines())
names=set(op('ls',crash).splitlines())-previous
selected=sorted(n for n in names if re.fullmatch('(Yuanshen|JetsamEvent|panic-full|SpringBoard|backboardd|ReportCrash)-[0-9-]+[.]ips',n))
print('reports',selected)
save(root/'new-reports.json',selected)
with edb.EncryptedTcpClient(endpoint,token) as tcp:
    host=host_type(tcp)
    (root/'klog.txt').write_bytes(host.read('klog','65536'))
    for n in selected:
        size=int(re.search(r'\bsize=(\d+)',host.call('stat',crash+n))[1])
        if not 0<size<=min(budget,3000000):continue
        data=b''.join(host.read('cat',crash+n,str(i),str(min(size-i,65536))) for i in range(0,size,65536))
        require(len(data)==size,'长度异常')
        (root/n).write_bytes(data)
        budget-=size
for sub,count in [('timesync',1),('Persist',3),('Special',1)]:
    path=base+sub+'/'
    names=sorted(n for n in op('ls',path).splitlines() if re.fullmatch('[a-f0-9]+[.](tracev3|timesync)',n))
    for name in reversed(names[-count:]):
        target=root/sub/name
        target.parent.mkdir(exist_ok=True)
        f=path+name
        size=int(re.search(r'\bsize=(\d+)',op('stat',f))[1])
        if not 0<size<=budget:continue
        data=bytearray()
        while len(data)<size:
            with edb.EncryptedTcpClient(endpoint,token) as tcp:
                host=host_type(tcp)
                for i in range(12):
                    if len(data)==size:break
                    chunk=host.read('cat',f,str(len(data)),str(min(size-len(data),65536)))
                    require(chunk,'空数据')
                    data.extend(chunk)
        require(len(data)==size,'长度异常')
        target.write_bytes(data)
        budget-=size
        print(sub,name,size)

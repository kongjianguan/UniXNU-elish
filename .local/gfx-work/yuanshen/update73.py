from pathlib import Path
import hashlib,sys,time,runpy,json,mmap,re,os
sys.path.insert(0,'scripts/elish-hil')
from device import LOCAL,edb,require,save,token,read,connected,append,exclusive
base=Path(__file__).resolve().parent
pkg=read(base/'inspection73.json')
prev=read(LOCAL/'gfx-hil/door11/app.json')
identifier=prev['identifier']
ipa,=(Path.home()/'Downloads/yuanshen_7.3.0.ipa').glob('*.ipa')
remote='/private/var/ngpu/install-'+pkg['sha256']+'.ipa'
host_type=runpy.run_path('scripts/elish-install.py')['Device']
def upload(endpoint,folder):
    require(not connected() and not (folder/'result.json').exists(),'设备状态')
    with exclusive(LOCAL/'elish-install.lock'),edb.EncryptedTcpClient(endpoint,token) as tcp:
        h=host_type(tcp)
        require(h.info(identifier)==prev,'应用登记变化')
        storage=json.loads(h.call('storage-info'))
        free=storage['volumes']['/private/var']['free']
        print('available',free,flush=True)
        save(folder/'pre73.json',dict(storage=storage,app=prev,time=time.time()))
        require(free>pkg['size']+pkg['unpacked']+1073741824,'设备可用空间')
        with ipa.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
            require(ipa.stat().st_mtime_ns==pkg['mtime_ns'] and hashlib.sha256(data).hexdigest()==pkg['sha256'],'源包变化')
            stage=h.upload(remote,data)
            require(stage['size']==pkg['size'],'暂存长度')
            save(folder/'staged73.json',dict(stage=stage,sha256=pkg['sha256']))
if __name__=='__main__':
    folder=LOCAL/'gfx-hil'/sys.argv[1]
    ops=[json.loads(l) for l in (folder/'requests.jsonl').read_text().splitlines()]
    reply=(folder/[r['file'] for r in ops if r['argv']==['ping']][-1]).read_text()
    endpoint=re.search(r'\bip=(\d+\.\d+\.\d+\.\d+)',reply)[1]+':4822'
    upload(endpoint,folder)

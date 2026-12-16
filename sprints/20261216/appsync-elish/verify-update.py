import argparse
import hashlib
import json
import plistlib
import re
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
RUNS=ROOT/'.local/gfx-hil'

def require(value,reason):
    if not value:raise ValueError(reason)

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()

def receipt(folder,package):
    run=read(folder/'result.json')
    image=run['image']
    binary=ROOT/image['path']
    inputs=read(binary.parent/folder.name/'inputs.json')
    gate=read(binary.parent/folder.name/'pregate.json')
    require(inputs['image']==image and inputs['ipa']==package and gate['git_head']==inputs['commit'],'构建输入')
    require(gate['status']==gate['stage3_status']=='PASS' and gate['artifacts']==image['artifacts'],'镜像预检')
    require(digest(binary)==image['sha256'],'镜像摘要')
    require(run['watchdog'] and run['returned'] and not run['faults'],'设备恢复')
    require('watchdog deadline reached' in (folder/'console.log').read_text(errors='replace'),'看门狗返回')
    require('returned boot_ok_ns' in (folder/'boot.log').read_text(),'未确认 fastboot')
    for key,value in run['files'].items():
        path=folder/key
        require(path.resolve().is_relative_to(folder) and digest(path)==value,key)
    requests=[json.loads(line) for line in (folder/'requests.jsonl').read_bytes().splitlines()]
    failures=[]
    for row in requests:
        require(run['files'][row['file']]==row['sha256'],row['file'])
        if row['status']=='OK':continue
        require(row['argv']==['open-app','com.apple.Preferences'] and row['status']=='ERR','设备请求失败')
        detail=(folder/row['file']).read_text()
        require('BSServiceConnectionErrorDomain Code=3' in detail and detail[:110] in run['problem'],'前台服务异常')
        failures.append(dict(file=row['file'],operation=row['argv'],status=row['status']))
    require(bool(run['problem'])==bool(failures),'未说明的采集错误')
    stage=read(folder/'staged73.json')
    require(stage['sha256']==package,'暂存摘要')
    rows=[json.loads(line) for line in (folder/'transfer.log').read_bytes().splitlines() if line.startswith(b'{')]
    require(rows[-1]['event']=='verified' and rows[-1]['method']=='sha256' and rows[-1]['sha256']==package and
            rows[-1]['bytes']==stage['stage']['size'],'设备校验')
    return requests,stage,dict(receipt=digest(folder/'result.json'),files=len(run['files']),image=image['sha256'],
                               auxiliary_errors=failures)

def container_identity(path,app):
    log=path.read_text(errors='replace')
    label='appData:'+app['identifier']+':'
    match,=[line for line in log.splitlines() if label in line and 'path='+app['container'] in line]
    require('Data container for '+app['identifier']+' is now at '+app['container'] in log,'数据目录登记')
    require('Install Successful for (Developer:'+app['identifier']+')' in log,'系统安装日志')
    identity,=re.findall(r'container=\[(appData:[^\]]+)\]',match)
    return identity

def verify(ipa):
    package=digest(ipa)
    with zipfile.ZipFile(ipa) as archive:
        app,=[entry for entry in (zipfile.Path(archive)/'Payload').iterdir() if entry.is_dir() and entry.name.endswith('.app')]
        plist=(app/'Info.plist').read_bytes()
        info=plistlib.loads(plist)
        exe=info['CFBundleExecutable']
        binary=(app/exe).read_bytes()
        raw=hashlib.sha256(binary).hexdigest()
        require(archive.testzip() is None,'IPA CRC')
        entries=len(archive.infolist())
    start,end=[RUNS/name for name in ('update73a','update73b')]
    upload,first,a=receipt(start,package)
    install,last,b=receipt(end,package)
    require(a['image']==b['image'] and first==last and first['stage']['size']==ipa.stat().st_size,'暂存连续性')
    require(not any(row['argv'][0]=='ls-install' for row in upload),'重复安装')
    old=read(start/'old.json')
    new=read(end/'application73.json')
    require(old==read(end/'old.json') and old['version']=='7.2.0' and old['build']=='1257','旧版本信息')
    require(old['identifier']==new['identifier']==info['CFBundleIdentifier'] and exe==new['executable'],'应用身份')
    require(new['version']==info['CFBundleShortVersionString']=='7.3.0' and new['build']==info['CFBundleVersion']=='1277','版本信息')
    prior=RUNS/'ipa32'
    history=prior/'039.txt'
    require(digest(history)==read(prior/'result.json')['files'][history.name],'旧版安装日志')
    journal=end/'019.txt'
    require(old['container'] and new['container'] and container_identity(history,old)==container_identity(journal,new),'数据容器身份')
    require(read(end/'system73.json')['record'] in journal.read_text(errors='replace'),'系统回执')
    row,=[r for r in install if r['argv'][0]=='ls-install']
    require(row['argv'][1:]==['/private/var/ngpu/install-'+package+'.ipa','Developer',new['identifier']],'提交到系统的文件')
    require((end/row['file']).read_text().strip()==read(end/'install73.json')['reply'].strip()=='installed=1','安装回执')
    reads=[r for r in install if r['argv']==['ls-info',new['identifier']]]
    before=[read(end/r['file']) for r in reads if r['seq']<row['seq']]
    after=[read(end/r['file']) for r in reads if r['seq']>row['seq']]
    require(before and all(r==old for r in before) and len(after)>=2 and all(r==new for r in after),'登记读回')
    installed=read(end/'Yuanshen.json')
    signatures=read(end/'code73.json')
    require(signatures['observed']==signatures['expected'] and signatures['observed']['__text']['length']>0,'代码段')
    require(set(signatures['observed'])=={'__text','__const','__cstring'},'主程序分区')
    for name,entry in signatures['observed'].items():
        first_byte=entry['offset']
        last_byte=first_byte+entry['length']
        require(0<first_byte<last_byte<=len(binary) and
                hashlib.sha256(memoryview(binary)[first_byte:last_byte]).hexdigest()==entry['sha256'],name)
    actual=read(end/'digest73.json')
    measured={r['argv'][1]:(end/r['file']).read_text().strip() for r in install if r['argv'][0]=='sha256'}
    require(measured=={new['path']+'/'+exe:actual['executable'],new['path']+'/Info.plist':actual['plist']},'设备摘要')
    require(actual['executable']==installed['sha256'] and actual['package_match']==(raw==installed['sha256']),'主程序摘要')
    require(all(installed[k]==new[k] for k in ('version','build','identifier','executable')),'主程序身份')
    require(installed['page_hashes_verified'] and len(installed['cdhash'])==40,'已安装签名分页')
    return dict(version=new['version'],build=new['build'],same_container_identity=True,
                same_container_path=old['container']==new['container'],archive_bytes=ipa.stat().st_size,
                archive_sha256=package,entries=entries,source_executable=raw,installed_executable=installed['sha256'],
                code=signatures['observed'],plist_equal=hashlib.sha256(plist).hexdigest()==actual['plist'],
                system_install_ms=row['ms'],upload=a,installation=b)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('ipa',type=Path)
    args=parser.parse_args()
    ipa=args.ipa
    if ipa.is_dir():ipa,=ipa.glob('*.ipa')
    print(json.dumps(verify(ipa),indent=2))

import hashlib
import json
import re

from device import save


def _component(policy,identifier):
    for component in policy['components']:
        if component['id']==identifier:return component
    raise ValueError(f'policy 缺少组件 {identifier}')


def _sha_check(request,path,expected):
    item=dict(path=path,expected=expected,actual=None,ok=False,error=None)
    if not isinstance(expected,str) or len(expected)!=64 or any(ch not in '0123456789abcdef' for ch in expected):
        item['error']='manifest 缺少有效的期望 SHA-256'
        return item
    try:
        actual=request('sha256',path,timeout=45).strip()
        item['actual']=actual
        if actual!=expected:raise ValueError(f'SHA-256 不一致 expected={expected} actual={actual}')
        item['ok']=True
    except Exception as error:
        item['error']=str(error)
    return item


def _metal(request,folder,manifest,policy):
    component=_component(policy,'metal-bundle')
    target=component['target']
    prefix=component['artifact_root']+'/'
    expected_files=manifest['metal']['files']
    files={}
    for row in component['files']:
        relative=row['path']
        if not relative.startswith(prefix):
            files[relative]=dict(path=relative,expected=None,actual=None,ok=False,error='策略路径不在 artifact_root 目录内')
            continue
        key=relative[len(prefix):]
        files[key]=_sha_check(request,target+'/'+key,expected_files.get(key))
    signature_path=target+'/_CodeSignature'
    signature=dict(path=signature_path,entries=[],ok=False,error=None)
    try:
        listing=request('ls',signature_path)
        entries=[line.strip() for line in listing.splitlines() if line.strip()]
        signature['entries']=entries
        if 'CodeResources' not in entries:raise ValueError('签名目录缺少 CodeResources')
        unexpected=sorted(set(entries)-{'CodeResources'})
        if unexpected:raise ValueError('签名目录存在白名单外条目: '+' '.join(unexpected))
        signature['ok']=True
    except Exception as error:
        signature['error']=str(error)
    entries=sorted(request('ls',target).splitlines())
    expected=sorted({path.split('/')[0] for path in expected_files})
    sidecar='._NativeAdrenoMetal'
    if sidecar in entries:
        path=target+'/'+sidecar
        stat=request('stat',path)
        length=int(re.search(r'\bsize=(\d+)',stat)[1])
        if stat.startswith('mode=0100') and ' uid=0 ' in stat and 0<length<=65536:
            data=request('cat',path,'0',str(length))
            if len(data)!=length or hashlib.sha256(data).hexdigest()!=request('sha256',path).strip():
                raise RuntimeError('Metal 资源附加文件核验失败')
            (folder/'metal-sidecar.bin').write_bytes(data)
    return dict(target=target,signature=signature,files=files,expected=expected,entries=entries)


def _application(request,manifest,policy):
    component=_component(policy,'elish-performance-app')
    bundle=component['identifier']
    root=component['artifact_root']
    allowed={row['path'] for row in component['files']}
    item=dict(bundle=bundle,path=None,executable_path=None,expected=None,actual=None,info=None,ok=False,error=None)
    try:
        info=json.loads(request('ls-info',bundle))
        if not isinstance(info,dict):raise ValueError('ls-info 返回格式异常')
        item['info']=info
        path=info.get('path')
        executable=info.get('executable')
        if info.get('identifier')!=bundle:raise ValueError('ls-info 标识不一致')
        if not isinstance(path,str) or not path.startswith('/private/var/containers/Bundle/Application/') or not path.endswith('/'+root):
            raise ValueError(f'应用安装路径异常: {path}')
        if not isinstance(executable,str) or not executable or '/' in executable or executable in ('.','..'):
            raise ValueError(f'应用可执行文件名称异常: {executable}')
        key=root+'/'+executable
        if key not in allowed:raise ValueError(f'应用可执行文件不在策略白名单内: {key}')
        expected=manifest['monitor']['sha256'].get(key)
        item['path']=path
        item['executable_path']=path+'/'+executable
        if not isinstance(expected,str) or len(expected)!=64 or any(ch not in '0123456789abcdef' for ch in expected):
            raise ValueError(f'manifest 缺少 {key} 的有效期望 SHA-256')
        item['expected']=expected
        actual=request('sha256',path+'/'+executable,timeout=45).strip()
        item['actual']=actual
        if actual!=expected:raise ValueError(f'SHA-256 不一致 expected={expected} actual={actual}')
        item['ok']=True
    except Exception as error:
        item['error']=str(error)
    return item


def _service(request,manifest,policy):
    component=_component(policy,'elish-performanced')
    key=component['files'][0]['path']
    expected=manifest['monitor']['sha256'].get(key)
    item=_sha_check(request,component['target'],expected)
    item.update(component=component['id'],policy_path=key)
    return item


def collect(request,folder,manifest,policy):
    metal=_metal(request,folder,manifest,policy)
    application=_application(request,manifest,policy)
    service=_service(request,manifest,policy)
    problems=[]
    if metal['entries']!=metal['expected']:problems.append('Metal 根目录清单与已签名构建不同')
    if not metal['signature']['ok']:problems.append('metal._CodeSignature: '+str(metal['signature']['error']))
    for name,row in metal['files'].items():
        if not row['ok']:problems.append('metal.'+name+': '+str(row['error']))
    if not application['ok']:problems.append('application: '+str(application['error']))
    if not service['ok']:problems.append('service: '+str(service['error']))
    report=dict(format='elish-hotupdate-inventory/1',ok=not problems,issues=problems,metal=metal,
                application=application,service=service)
    save(folder/'hotupdate-inventory.json',report)
    if problems:raise RuntimeError('hotupdate 现场清点失败: '+' | '.join(problems))
    return report

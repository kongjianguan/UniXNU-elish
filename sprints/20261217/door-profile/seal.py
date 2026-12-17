from pathlib import Path
import hashlib,json,subprocess,sys
import artifact

sys.path.insert(0,str(artifact.root/'drivers/AdrenoMetal/bridge'))
import remote_rust

def seal(image):
    with remote_rust.reservation(32) as check:
        expected=artifact.proof(image)
        size=image.stat().st_size
        if size>192*artifact.mib or image.stat().st_nlink!=1 or artifact.sha(artifact.origin)!=artifact.origin_sha:
            raise ValueError('本机构建暂存文件或基准变化')
        dest=artifact.remote/expected
        target=dest/image.name
        if target.name!=image.parent.name+'-debug-hil.img':raise ValueError(target)
        wsl=check['quotas']['wsl_build']
        if wsl['limit']-wsl['used']-wsl['peak']<size:raise ValueError('保留完整副本后构建预留不足')
        delta=image.with_suffix('.img.zst')
        receipt=image.parent/'artifact.json'
        raw=subprocess.check_output(['zstd','-q','-5','--long=28','--patch-from='+str(artifact.origin),'-c',image])
        if len(raw)>check['quotas']['mac']['peak']-4*artifact.mib:raise ValueError('差分文件超出预留')
        info=dict(image=expected,reference=artifact.origin_sha,delta=hashlib.sha256(raw).hexdigest(),bytes=len(raw),copy=str(target))
        if not delta.exists():
            with delta.open('xb') as output:output.write(raw)
        if artifact.sha(delta)!=info['delta']:raise ValueError(delta)
        if not receipt.exists():
            with receipt.open('x') as output:output.write(json.dumps(info,sort_keys=True)+'\n')
        if receipt.resolve()!=receipt or json.loads(receipt.read_bytes())!=info:raise ValueError(receipt)
        if artifact.restored(image,expected)!=image.read_bytes():raise ValueError('差分还原内容变化')
        state=subprocess.check_output([artifact.ssh,'wsl-run',f'if test -e {target} || test -L {target}; then echo exists; else echo absent; fi'],text=True).strip()
        if state=='absent':subprocess.run([artifact.ssh,'wsl-push',image,dest],check=True)
        elif state!='exists':raise ValueError(state)
        artifact.verify_remote(image,expected)
        if image.stat().st_nlink!=1 or artifact.proof(image)!=expected or artifact.sha(delta)!=info['delta']:
            raise ValueError('暂存内容变化')
        image.unlink()
        print('verified',expected,len(raw),target)

if __name__=='__main__':
    name,=sys.argv[1:]
    if not name.startswith('door-73') or not name[7:].isalpha() or not name.isascii():raise ValueError(name)
    seal(artifact.images/name/(name+'-debug-hil.img'))

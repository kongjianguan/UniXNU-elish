from compression import zstd
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import artifact

sys.path.insert(0,str(artifact.root/'drivers/AdrenoMetal/bridge'))
import door_profile
import remote_rust

reference='be310a2e0b72ba18b7cece2d6ac9713af3ff061a5d2b6e321b2de1d6f9b3475c'
source=artifact.images/'door-73waves/door-73waves-debug-hil.img'
reader=Path(__file__).resolve().with_name('verify-delta.py')

def digest(data):return hashlib.sha256(data).hexdigest()

def prefix():
    return zstd.ZstdDict(artifact.restored(source,reference),is_raw=True).as_prefix

def remote_check(info,write=False):
    expected=info['image']
    if len(expected)!=64 or bytes.fromhex(expected).hex()!=expected:raise ValueError('镜像标识')
    target=artifact.remote/expected
    patch=target/'image.zst'
    script=target/reader.name
    original=artifact.remote/reference/source.name
    if info['reference']!=reference or info['copy']!=str(patch) or info['reader']!=artifact.sha(reader):raise ValueError('副本来源')
    def remote(command):
        return subprocess.check_output([artifact.ssh,'wsl-run',command],text=True).strip()
    if write:
        state=remote(f'if test -e {target} || test -L {target}; then echo exists; else echo absent; fi')
        if state=='absent':
            with tempfile.TemporaryDirectory(dir=write.parent) as folder:
                upload=Path(folder)/expected
                upload.mkdir()
                os.link(write,upload/patch.name)
                os.link(reader,upload/script.name)
                subprocess.run([artifact.ssh,'wsl-push',upload,artifact.remote],check=True)
        elif state!='exists':raise ValueError('无法检查远程副本')
    command=f'test "$(realpath {script})" = {script} && test "$(sha256sum < {script} | cut -d " " -f1)" = {info["reader"]}'
    command+=f' && python3 -B {script} {original} {reference} {patch} {info["delta"]} {expected}'
    if remote(command+' 2>&1')!=expected:raise ValueError('远程副本还原失败')

def restored(image):
    receipt=image.parent/'archive.json'
    delta=image.with_suffix('.img.zst')
    if receipt.resolve()!=receipt or image.resolve()!=image:raise ValueError(receipt)
    info=json.loads(receipt.read_bytes())
    if not 0<info['bytes']==delta.stat().st_size<=24<<20 or info['delta']!=artifact.sha(delta):raise ValueError(delta)
    if info['reference']!=reference:raise ValueError('基准变化')
    raw=zstd.decompress(delta.read_bytes(),zstd_dict=prefix(),options={zstd.DecompressionParameter.window_log_max:28})
    if len(raw)!=source_size() or digest(raw)!=info['image']:raise ValueError('本机副本还原失败')
    return raw,info

def source_size():
    return json.loads((source.parent/'door-73waves.manifest.json').read_bytes())['image_bytes']

def verify_staging(image,upload=False):
    expected=artifact.proof(image)
    raw,info=restored(image)
    if raw!=image.read_bytes() or expected!=info['image']:raise ValueError('本机副本变化')
    remote_check(info,image.with_suffix('.img.zst') if upload else False)
    if image.stat().st_nlink!=1 or artifact.proof(image)!=expected or restored(image)!=(raw,info):
        raise ValueError('暂存文件变化')
    image.unlink()
    print('verified',expected,info['bytes'],info['copy'])

def store(image):
    if (image.parent/'archive.json').exists() and image.with_suffix('.img.zst').exists():
        with door_profile.reserve(4):verify_staging(image)
        return
    with remote_rust.reservation(24) as budget:
        expected=artifact.proof(image)
        if image.stat().st_nlink!=1 or image.stat().st_size!=source_size():raise ValueError('镜像暂存身份')
        delta=image.with_suffix('.img.zst')
        receipt=image.parent/'archive.json'
        options=zstd.CompressionParameter
        data=zstd.compress(image.read_bytes(),zstd_dict=prefix(),options={
            options.compression_level:5,options.window_log:28,options.enable_long_distance_matching:1,options.checksum_flag:1})
        wsl=budget['quotas']['wsl_build']
        if len(data)+(1<<20)>min(24<<20,wsl['limit']-wsl['used']-wsl['peak']):raise ValueError('差分超过预留')
        info=dict(image=expected,reference=reference,delta=digest(data),bytes=len(data),
                  copy=str(artifact.remote/expected/'image.zst'),reader=artifact.sha(reader))
        if not delta.exists():
            with delta.open('xb') as dest:dest.write(data)
        if not receipt.exists():
            with receipt.open('x') as dest:dest.write(json.dumps(info,sort_keys=True)+'\n')
        if json.loads(receipt.read_bytes())!=info:raise ValueError(receipt)
        verify_staging(image,True)

@contextmanager
def stage(image):
    if image.exists() or image.is_symlink():raise FileExistsError(image)
    raw,info=restored(image)
    remote_check(info)
    with tempfile.TemporaryDirectory(dir=image.parent) as folder:
        copy=Path(folder)/image.name
        artifact.sparse(copy,raw)
        os.link(copy,image)
        try:
            if artifact.proof(image)!=info['image']:raise ValueError('暂存镜像身份变化')
            yield image
        finally:
            if not image.samefile(copy) or artifact.proof(image)!=info['image']:raise ValueError('镜像发生变化')
            image.unlink()

if __name__=='__main__':
    name,=sys.argv[1:]
    if not name.startswith('door-73') or not name[7:].isalpha() or not name.isascii():raise ValueError(name)
    store(artifact.images/name/(name+'-debug-hil.img'))

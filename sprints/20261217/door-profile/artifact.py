from contextlib import contextmanager
from pathlib import Path
import fcntl
import hashlib
import io
import json
import os
import struct
import subprocess
import tempfile

from pyfatfs.PyFatFS import PyFatBytesIOFS

root=Path(__file__).resolve().parents[3]
images=root/'.local/images'
origin=images/'door-73depth/door-73depth-debug-hil.img'
origin_sha='237a84b69a92a6c191e9cc5997e4ca7bf5c33673f2dbfb239ea62219f9538482'
ssh=root/'scripts/elish-ssh.sh'
remote=Path('/home/misaka/workspace/unixnu-elish-build/build/hil-images')
mib=1<<20
F_PUNCHHOLE=99

def sha(path):
    if path.resolve()!=path:raise ValueError(path)
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def sparse(path,data):
    size=4096
    span=memoryview(data)
    zero=bytes(size)
    runs=[]
    for off in range(0,len(span),size):
        block=span[off:off+size]
        if block==zero:continue
        if runs and runs[-1][1]==off:runs[-1][1]+=len(block)
        else:runs.append([off,off+len(block)])
    used=sum(end-start for start,end in runs)
    if used>172*mib or len(span)>192*mib:raise ValueError((used,len(span)))
    if path.resolve()!=path:raise ValueError(path)
    with path.open('xb',buffering=0) as target:
        target.truncate(len(span))
        if os.fstat(target.fileno()).st_blocks:raise ValueError('sparse allocation required')
        previous=0
        for start,end in runs:
            if os.pwrite(target.fileno(),span[start:end],start)!=end-start:raise OSError('short write')
            if start>previous:
                fcntl.fcntl(target,F_PUNCHHOLE,struct.pack('@IIqq',0,0,previous,start-previous))
            previous=end
        if previous<len(span):
            fcntl.fcntl(target,F_PUNCHHOLE,struct.pack('@IIqq',0,0,previous,len(span)-previous))
        os.fsync(target.fileno())
    blocks=path.stat().st_blocks*512
    print('stored',path.name,'logical',len(span),'data',used,'allocated',blocks,flush=True)
    if blocks>172*mib or sha(path)!=hashlib.sha256(span).hexdigest():raise ValueError(path)

class FatBuffer(io.BytesIO):
    def close(self):
        if not self.closed:self.result=self.getvalue()
        super().close()

def edit_fat(work,original,replacements):
    stream=FatBuffer(original)
    with PyFatBytesIOFS(stream,utc=True) as fs:
        for name,content in replacements.items():
            info=fs.getinfo(name,namespaces=['details'])
            fs.create(name,wipe=True)
            fs.writebytes(name,content)
            fs.setinfo(name,{'details':{k:info.raw['details'][k] for k in ('modified','accessed')}})
    if len(stream.result)!=len(original):raise ValueError('ESP length')
    with tempfile.TemporaryDirectory(dir=work) as folder:
        fat=Path(folder)/'ramdisk'
        sparse(fat,stream.result)
        for mode in ('-y','-n'):subprocess.run(['/sbin/fsck_msdos',mode,fat],check=True)
        if fat.stat().st_size!=len(original):raise ValueError('ESP size')
        return fat.read_bytes()

def proof(image):
    manifest=json.loads((image.parent/(image.parent.name+'.manifest.json')).read_bytes())
    if not manifest['watchdog_image_suffix'] or not {'elish-gui-probe-seconds=900','elish-r45-watchdog=1'}<=set(manifest['args']):
        raise ValueError('watchdog')
    if image.name!=manifest['image'] or not image.name.endswith('-debug-hil.img'):raise ValueError(image)
    if image.parent.parent!=images or not image.parent.name.replace('-','').isalnum():
        raise ValueError(image.parent)
    if image.stat().st_size!=manifest['image_bytes'] or sha(image)!=manifest['image_sha256']:raise ValueError('image identity')
    for path in ['build-receipt.json','report.json','invariants-receipt.json']:
        doc=json.loads((image.parent/path).read_bytes())
        if path=='report.json' and (doc['verdict']!='PASS' or doc['target']['image_sha256']!=manifest['image_sha256']):raise ValueError(path)
        if path=='build-receipt.json' and doc['image_sha256']!=manifest['image_sha256']:raise ValueError(path)
        if path=='invariants-receipt.json' and (doc['candidate_sha256']!=manifest['image_sha256'] or doc['blocks']):raise ValueError(path)
        if doc.get('blocks',0):raise ValueError(path)
    return manifest['image_sha256']

def restored(image,expected):
    delta=image.with_suffix('.img.zst')
    info=json.loads((image.parent/'artifact.json').read_bytes())
    if sha(origin)!=origin_sha or info['reference']!=origin_sha or sha(delta)!=info['delta']:raise ValueError('archive')
    data=subprocess.check_output(['zstd','-q','-d','-M512MB','--patch-from='+str(origin),'-c',delta])
    if hashlib.sha256(data).hexdigest()!=expected or info['image']!=expected:raise ValueError('restored bytes')
    return data

def verify_remote(image,expected):
    dest=remote/expected/image.name
    lines=subprocess.check_output([ssh,'wsl-run',f'test -f {dest} && test ! -L {dest} && sha256sum {dest}'],text=True).split()
    if lines!=[expected,str(dest)]:raise ValueError('independent readback')

def store(image):
    expected=proof(image)
    if sha(origin)!=origin_sha or image.stat().st_nlink!=1:raise ValueError('staging')
    dest=remote/expected
    raw=subprocess.check_output(['zstd','-q','-5','--long=28','--patch-from='+str(origin),'-c',image])
    if len(raw)>14*mib:raise ValueError(len(raw))
    with image.with_suffix('.img.zst').open('xb') as target:target.write(raw)
    receipt=dict(image=expected,reference=origin_sha,delta=hashlib.sha256(raw).hexdigest(),bytes=len(raw),copy=str(dest/image.name))
    with (image.parent/'artifact.json').open('x') as target:target.write(json.dumps(receipt,sort_keys=True)+'\n')
    if restored(image,expected)!=image.read_bytes():raise ValueError('delta readback')
    exists=subprocess.check_output([ssh,'wsl-run',f'if [ -e {dest}/{image.name} ];then echo yes;else echo no;fi'],text=True).strip()
    if exists=='no':subprocess.run([ssh,'wsl-push',image,dest],check=True)
    verify_remote(image,expected)
    if proof(image)!=expected or image.stat().st_nlink!=1:raise ValueError('staging changed')
    print('verified archive',len(raw),expected,flush=True)

@contextmanager
def stage(image):
    if image.exists() or image.is_symlink():raise FileExistsError(image)
    receipt=json.loads((image.parent/'artifact.json').read_bytes())
    expected=receipt['image']
    verify_remote(image,expected)
    with tempfile.TemporaryDirectory(dir=image.parent) as folder:
        copy=Path(folder)/image.name
        sparse(copy,restored(image,expected))
        os.link(copy,image)
        try:
            if proof(image)!=expected:raise ValueError('staging identity')
            yield image
        finally:
            if not image.samefile(copy) or proof(image)!=expected:raise ValueError('staging changed')
            image.unlink()

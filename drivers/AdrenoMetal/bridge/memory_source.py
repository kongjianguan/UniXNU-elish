from pathlib import Path
import hashlib
import os
import subprocess
import tarfile
import tempfile

root=Path(__file__).resolve().parents[3]
revision='d152301e379fd5040408a9a1f60b4b0db9811ab4'
expected='8be39ceb19198426d24cb9acaa42a79059c6e2d61098836e83e331bf99b3d696'
cache=root/'.local/upstream'/('mimalloc-'+revision+'.tar.gz')
url='https://codeload.github.com/microsoft/mimalloc/tar.gz/'+revision

def check(path):
    if path.resolve()!=path or not path.is_file() or path.stat().st_size>8<<20:raise ValueError(path)
    with path.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!=expected:raise ValueError(path)

def prepare(work):
    if not cache.exists():
        cache.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache.parent) as folder:
            new=Path(folder)/cache.name
            subprocess.run(['curl','-fsSL','--proto','=https','--max-time','60','--max-filesize',str(8<<20),
                            '--output',new,url],check=True)
            check(new)
            os.link(new,cache)
    check(cache)
    name='mimalloc-'+revision
    with tarfile.open(cache,'r:gz') as src:
        files=[p for p in src if p.name.startswith((name+'/src/',name+'/include/')) or p.name==name+'/LICENSE']
        if not files or sum(p.size for p in files)>12<<20 or any(not (p.isfile() or p.isdir()) for p in files):
            raise ValueError(cache)
        src.extractall(work,members=files,filter='data')
    source=work/name
    if not (source/'LICENSE').is_file():raise ValueError(source)
    return source/'src/static.c',['-DNDEBUG','-DMI_STATIC_LIB','-fvisibility=hidden','-I'+str(source/'include'),
                                  '-ffile-prefix-map='+str(source)+'=mimalloc']

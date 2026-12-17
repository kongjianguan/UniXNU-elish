import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tarfile
import tempfile

import turnip


def inputs():
    patches,hashes=turnip.inputs()
    log=turnip.here/'turnip-startup-log.patch'
    for source in (Path(__file__).resolve(),log):
        hashes[str(source.relative_to(turnip.root))]=turnip.digest(source)
    key=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    return [*patches,log],hashes,key


def compile_source(patches,folder):
    name=Path('src/freedreno/vulkan/tu_util.cc')
    source=folder/name
    source.parent.mkdir(parents=True)
    with tarfile.open(turnip.archive,'r|gz') as tar:
        for entry in tar:
            if entry.isfile() and entry.name.endswith('/'+str(name)):
                source.write_bytes(tar.extractfile(entry).read())
                break
    original=turnip.base/'mesa-source'/name
    if source.read_bytes()!=original.read_bytes():
        raise ValueError('Mesa 归档中的 tu_util.cc 与编译目录不一致')
    for patch in patches[:-1]:
        files=subprocess.check_output(['git','apply','--numstat','-z',patch],cwd=turnip.root)
        if str(name).encode() in [row.split(b'\t',2)[-1] for row in files.split(b'\0')]:
            raise ValueError(f'前置补丁已修改 tu_util.cc，需要复核编译输入 {patch}')
    cmd=['git','apply','--directory='+str(folder.relative_to(turnip.root)),patches[-1]]
    subprocess.run([*cmd,'--check'],cwd=turnip.root,check=True)
    subprocess.run(cmd,cwd=turnip.root,check=True)
    commands=turnip.base/'ios-build/compile_commands.json'
    item,=[r for r in json.loads(commands.read_text()) if r['file'].endswith('/'+str(name))]
    cc=shlex.split(item['command'])
    obj=folder/'tu_util.cc.o'
    subprocess.run([*cc[:cc.index('-MD')],'-I',original.parent,'-c',source,'-o',obj],cwd=item['directory'],check=True)
    arch=subprocess.check_output(['file','-b',obj],text=True).strip()
    symbols=subprocess.check_output(['nm','-u',obj],text=True)
    formats=subprocess.check_output(['strings',obj],text=True)
    if 'arm64' not in arch or '_os_log_error_impl' not in symbols or 'ElishTurnip init' not in formats:
        raise ValueError('缺少 arm64 诊断日志')
    return dict(architecture=arch,commands=turnip.digest(commands),source=turnip.digest(source),
                object=turnip.digest(obj),bytes=obj.stat().st_size)


def build_driver(patches,hashes,key):
    dest=turnip.work/('turnip-'+key[:16])
    if not dest.exists():
        turnip.compile_turnip(dest,patches,hashes)
    meta=json.loads((dest/'turnip.json').read_bytes())
    lib=dest/turnip.name
    if meta['inputs']!=hashes or meta['binary']!=turnip.identity(lib) or meta['symbols']!=turnip.digest(dest/'turnip-symbols.dylib'):
        raise ValueError('诊断库构建摘要不匹配')
    if b'ElishTurnip init' not in subprocess.check_output(['strings',lib]):
        raise ValueError('诊断库缺少日志')
    return dict(binary=meta['binary'],library=str(lib.relative_to(turnip.root)))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--build-driver',action='store_true')
    args=parser.parse_args()
    disk=runpy.run_path(str(turnip.root/'scripts/elish-hotupdate/common.py'))['disk_reservation']
    with disk(896 if args.build_driver else 3):
        turnip.work.mkdir(exist_ok=True)
        os.environ['TMPDIR']=str(turnip.work)
        patches,hashes,key=inputs()
        with tempfile.TemporaryDirectory(dir=turnip.work) as work:
            receipt=compile_source(patches,Path(work))
        if args.build_driver:
            receipt.update(build_driver(patches,hashes,key))
        receipt.update(key=key,mesa=turnip.digest(turnip.archive),patch=turnip.digest(patches[-1]))
        print(json.dumps(receipt,indent=2))

import argparse
import concurrent.futures
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import tomllib

ROOT=Path(__file__).resolve().parents[2]
BRIDGE=ROOT/'drivers/AdrenoMetal/bridge'
sys.path.insert(0,str(BRIDGE))
import metal_bundle as metal
import rust_bridge as rust
import turnip

STORE=ROOT/'.local/upstream/objects'
AUDIT=ROOT/'.local/upstream/source-audit'
RECIPE=ROOT/'sprints/20261130/hil-run44-os-stability-perf/evidence/release-recipe.toml'


def sha_bytes(content):
    return hashlib.sha256(content).hexdigest()


def api(endpoint):
    name=hashlib.sha256(endpoint.encode()).hexdigest()
    path=STORE/(name+'.json')
    if path.is_file():return json.loads(path.read_bytes())
    data=subprocess.check_output(['gh','api',endpoint],timeout=150)
    doc=json.loads(data)
    if doc.get('truncated'):raise ValueError(endpoint)
    return doc


def git_tree(repository,commit):
    base='repos/'+repository+'/git/'
    info=api(base+'commits/'+commit)
    tree=api(base+'trees/'+info['tree']['sha']+'?recursive=1')
    if info['sha']!=commit or info['tree']['sha']!=tree['sha'] or tree['truncated']:
        raise ValueError(repository)
    return {entry['path']:entry['sha'] for entry in tree['tree'] if entry['type']=='blob'}


def inspect(repository,commit,latest,files):
    original=git_tree(repository,commit)
    updated=git_tree(repository,latest)
    diff=api(f'repos/{repository}/compare/{commit}...{latest}?per_page=1')
    if diff['base_commit']['sha']!=commit:raise ValueError(repository)
    counts=dict(identical=0,modified=0,added=0,upstream_equivalent=0)
    changes={}
    for name,path in sorted(files.items()):
        content=path.read_bytes()
        blob=hashlib.sha1(f'blob {len(content)}\0'.encode()+content,usedforsecurity=False).hexdigest()
        if blob==original.get(name):
            counts['identical']+=1
            continue
        status='modified' if name in original else 'added'
        counts[status]+=1
        if blob==updated.get(name):counts['upstream_equivalent']+=1
        changes[name]=dict(status=status,base=original.get(name),upstream=updated.get(name),local=blob,
                           sha256=sha_bytes(content),input=str(path.relative_to(ROOT)))
    return dict(repository='https://github.com/'+repository,reference=commit,target=latest,
                merge_base=diff['merge_base_commit']['sha'],ahead=diff['ahead_by'],behind=diff['behind_by'],
                upstream_changed_files=sum(original.get(p)!=updated.get(p) for p in original.keys()|updated.keys()),
                build_files=len(files),counts=counts,changes=changes)


def build_sources(receipt_inputs=None):
    files=rust.sources()
    translator={str(key.relative_to('translator')):path for key,path in files.items() if key.parts[0]=='translator'}
    adreno={str(key.relative_to('drivers/AdrenoMetal')):path for key,path in files.items() if key.parts[0]=='drivers'}
    adreno.update({path.name:path for path in (metal.base/'drivers/AdrenoMetal').glob('*.h')})
    adreno.update({metal.frontend.name:metal.frontend,metal.plugin.name:metal.plugin})
    if receipt_inputs is None:
        receipt_inputs=json.loads((ROOT/'.local/images/gfx-upstream01/readback/build.json').read_bytes())['inputs']
    external={}
    for name in sorted(receipt_inputs):
        path=ROOT/name
        if path.is_relative_to(metal.base):
            rel=str(path.relative_to(metal.base))
            if path.parent==metal.base/'drivers/AdrenoMetal' and path.name in adreno:continue
            external['metal-input/'+rel]=path
        elif path.parent==metal.original and path.name in ('Info.plist','gpu-build.json'):
            external['bundle-template/'+path.name]=path
    for key,path in sorted(files.items()):
        if key.parts[0]=='build' and key.parts[1]=='adreno-metal-bridge':
            external['rust-build/'+path.name]=path
        elif key.parts[0]=='probe':
            external['rust-probe/'+path.name]=path
    for name in sorted(turnip.inputs()[1]):
        path=ROOT/name
        if not path.resolve().is_relative_to(turnip.base.resolve()):continue
        if path.resolve()==turnip.archive.resolve() or path.suffix=='.patch':continue
        external['turnip-build/'+str(path.relative_to(turnip.base))]=path
    return dict(translator=translator,adrenometal=adreno,external=external)


@contextmanager
def disk_reservation(peak_mib,profile='local'):
    disk=ROOT/'scripts/elish_disk.py'
    with disk.open('rb') as lock:
        for attempt in range(8):
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if attempt==7:raise RuntimeError('磁盘构建锁已被占用')
                time.sleep(0.25)
        result=subprocess.run([sys.executable,'-B',str(disk),'--dry-run','--profile',profile,'--peak-mib',str(peak_mib)],
                              check=True,capture_output=True,text=True)
        yield json.loads(result.stdout)


def verify_image(image):
    stage=ROOT/'.local/images'/image
    manifest_path=stage/(image+'.manifest.json')
    receipt_path=stage/'readback/build.json'
    manifest=json.loads(manifest_path.read_bytes())
    receipt=json.loads(receipt_path.read_bytes())
    source=stage/manifest['image']
    image_sha=metal.digest(source)
    if manifest['image_sha256']!=image_sha:raise ValueError('镜像摘要错误')
    if manifest['metal']['files']!=receipt['files']:raise ValueError('图形产物记录不一致')
    bundle=stage/'readback/NativeAdrenoMetal.bundle'
    for name,checksum in receipt['files'].items():
        if checksum!=metal.digest(bundle/name):raise ValueError(name)
    for name,checksum in receipt['inputs'].items():
        path=ROOT/name
        if not path.is_file() or metal.digest(path)!=checksum:raise ValueError(name)
    gpu_path=bundle/'gpu-build.json'
    gpu=json.loads(gpu_path.read_bytes())
    source_digest=sha_bytes(json.dumps([receipt['sources'],receipt['inputs']],sort_keys=True).encode())
    if gpu['metal_source_sha256']!=source_digest:raise ValueError('Metal source digest')
    patches={'readback':metal.readback_patch,'drawable':metal.drawable_patch,'surface':metal.store_patch}
    matched=[name for name,path in patches.items() if path.is_file() and metal.digest(path)==gpu['metal_patch_sha256']]
    if len(matched)!=1:raise ValueError('Metal patch digest')
    rust_receipts=[Path(name) for name in receipt['inputs']
                   if re.fullmatch(r'\.local/gfx-work/rust-[0-9a-f]+/sources\.json',name)]
    if len(rust_receipts)!=1:raise ValueError('Rust 构建收据缺失')
    rust_receipt=ROOT/rust_receipts[0]
    rust_record=json.loads(rust_receipt.read_bytes())
    actual_rust={str(path.relative_to(ROOT)):metal.digest(path) for path in rust.sources().values()}
    if rust_record['sources']!=actual_rust:raise ValueError('转译器源码与构建清单不符')
    for name,checksum in rust_record['inputs'].items():
        if not (ROOT/name).is_file() or metal.digest(ROOT/name)!=checksum:raise ValueError(name)
    key=hashlib.sha256(json.dumps(rust_record,sort_keys=True).encode()).hexdigest()
    archive=rust_receipt.parent/rust.library
    if rust_receipt.parent.name!='rust-'+key[:16] or gpu['runtime']!=key[:32] or gpu['component']!=key[:40]:
        raise ValueError('Rust 组件标识')
    if metal.digest(archive)!=gpu['rust_bridge_sha256']:raise ValueError('Rust bridge 摘要')
    turnip_libs=[Path(name) for name in receipt['inputs']
                 if re.fullmatch(r'\.local/gfx-work/turnip-[0-9a-f]+/'+re.escape(turnip.name),name)]
    if len(turnip_libs)!=1:raise ValueError('Turnip 构建收据缺失')
    turnip_lib=ROOT/turnip_libs[0]
    turnip_record=json.loads((turnip_lib.parent/'turnip.json').read_bytes())
    if metal.digest(turnip_lib)!=turnip_record['binary']['sha256']:raise ValueError('Turnip 二进制摘要')
    if turnip_record['binary']['uuid']!=gpu['turnip_uuid']:raise ValueError('Turnip UUID')
    for name,checksum in turnip_record['inputs'].items():
        if not (ROOT/name).is_file() or metal.digest(ROOT/name)!=checksum:raise ValueError(name)
    if gpu['cache_build']!=gpu['runtime']+'-'+gpu['turnip_uuid']:raise ValueError('缓存标识')
    metadata=dict(manifest=dict(path=str(manifest_path.relative_to(ROOT)),sha256=metal.digest(manifest_path)),
                  receipt=dict(path=str(receipt_path.relative_to(ROOT)),sha256=metal.digest(receipt_path)),
                  gpu_build=dict(path=str(gpu_path.relative_to(ROOT)),sha256=metal.digest(gpu_path),
                                 metal_source_sha256=source_digest,metal_patch=matched[0],
                                 rust_bridge_sha256=gpu.get('rust_bridge_sha256'),turnip_uuid=gpu.get('turnip_uuid')),
                  rust_receipt=str(rust_receipt.relative_to(ROOT)),turnip_receipt=str(turnip_lib.parent.relative_to(ROOT)))
    return dict(image=image,sha256=image_sha,files=receipt['files'],sources=receipt['sources'],
                patches={name:checksum for name,checksum in receipt['inputs'].items() if name.endswith('.patch')},
                inputs=receipt['inputs'],checks=dict(image=True,bundle=True,inputs=True,sources=True,
                rust=True,turnip=True,metal_source=True),metadata=metadata,receipt=receipt,gpu=gpu)


inventory=verify_image


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('image',nargs='?',default='gfx-upstream01')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if Path(args.image).name!=args.image or not args.image.startswith('gfx-'):parser.error('镜像标签无效')
    report=inventory(args.image)
    output=args.output or AUDIT/(args.image+'.graphics.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print(args.image,report['sha256'],len(report['files']),'files',len(report['patches']),'patches',output)


if __name__=='__main__':
    main()

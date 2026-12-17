from contextlib import contextmanager
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

here=Path(__file__).resolve()
remote=Path('/home/misaka/workspace/unixnu-elish-build/build')
seed=remote/'elish-metal-eca43ba46477c8f7'
seed_digest='8b7d2b4703cf118714599f3903749120b0f042c0f68121d20e65c905f0433288'
library='libadreno_metal_bridge.a'
target='aarch64-apple-ios'
toolchain='+1.100.0'
flags=dict(CARGO_PROFILE_RELEASE_CODEGEN_UNITS='8',CARGO_PROFILE_RELEASE_LTO='thin',
           CARGO_PROFILE_RELEASE_DEBUG='0',CC_aarch64_apple_ios='clang-20',
           AR_aarch64_apple_ios='llvm-ar',CFLAGS_aarch64_apple_ios='--target=arm64-apple-ios17.0',
           IPHONEOS_DEPLOYMENT_TARGET='17.0')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def identity(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def checked(path,sha):
    if path.resolve()!=path or not path.is_file() or digest(path)!=sha:raise ValueError(path)

def versions():
    commands=dict(cargo=['cargo',toolchain,'-Vv'],rustc=['rustc',toolchain,'-Vv'],
                  clang=['clang-20','--version'],ar=['llvm-ar','--version'])
    return {key:subprocess.check_output(cmd,text=True) for key,cmd in commands.items()}

def report(folder,key):
    receipt=json.loads((folder/'result.json').read_bytes())
    if receipt['key']!=key:raise ValueError(folder)
    checked(folder/(library+'.gz'),receipt['gzip_sha256'])
    with gzip.open(folder/(library+'.gz'),'rb') as stream:
        if hashlib.sha256(stream.read()).hexdigest()!=receipt['sha256']:raise ValueError(library)
    print(json.dumps(receipt),flush=True)

def materialize(folder,cache,inputs):
    name='ios-sources-'+identity(sorted(inputs))[:16]
    work=cache/name
    index=cache/(name+'.json')
    if work.is_symlink() or index.is_symlink():raise ValueError(work)
    previous={}
    if work.exists():
        previous=json.loads(index.read_bytes())
        if previous.keys()!=inputs.keys():raise ValueError(index)
        actual={str(p.relative_to(work)) for p in work.rglob('*') if p.is_file() or p.is_symlink()}
        if actual!=inputs.keys():raise ValueError('cached inputs')
    work.mkdir(exist_ok=True)
    changed=0
    for name,sha in inputs.items():
        path=Path(name)
        if path.is_absolute() or '..' in path.parts:raise ValueError(path)
        src=(folder/'delta' if (folder/'delta'/name).exists() else seed)/path
        dst=work/path
        checked(src,sha)
        if previous:
            checked(dst,previous[name])
            if previous[name]==sha:continue
        dst.parent.mkdir(parents=True,exist_ok=True)
        if dst.resolve()!=dst:raise ValueError(dst)
        shutil.copyfile(src,dst)
        checked(dst,sha)
        changed+=1
    index.write_text(json.dumps(inputs,sort_keys=True)+'\n')
    print('source changes',changed,'of',len(inputs),flush=True)
    return work

def compile_remote(key):
    folder=here.parent
    spec=json.loads((folder/'sources.json').read_bytes())
    if identity(spec)!=key or folder!=remote/('elish-rust-'+key[:16]):raise ValueError(folder)
    checked(here,spec['inputs']['drivers/AdrenoMetal/bridge/remote_rust.py'])
    if spec['tools']!=versions() or flags!=spec['env'] or spec['target']!=target:raise ValueError('toolchain')
    if (folder/'result.json').exists():return report(folder,key)
    checked(seed/'build.json',seed_digest)
    previous=json.loads((seed/'build.json').read_bytes())
    if previous['manifest']['sources']!=spec['sources']:raise ValueError('sources')
    for name,sha in previous['files'].items():checked(seed/name,sha)
    inputs=spec['compiled_sources']
    if set(inputs)!=previous['files'].keys()-{'cross.py'}:raise ValueError('source file set')
    cache=remote/('elish-cargo-'+identity([spec['tools'],flags,target])[:16])
    cache.mkdir(exist_ok=True)
    if cache.resolve()!=cache:raise ValueError(cache)
    with tempfile.TemporaryDirectory(dir=folder) as staging,(cache/'.elish.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        work=materialize(folder,cache,inputs)
        air=work/'build/adreno-metal-bridge'
        env={k:os.environ[k] for k in ('HOME','PATH','USER')}
        env.update(flags,TMPDIR=staging,CARGO_TARGET_DIR=str(cache),NMB_COMPONENT_ID=key[:40],
                   NMB_RUNTIME_ID=key[:32],NMB_FIXTURE_AIR=str(air/'runtime_examples.air'),
                   NMB_SCANOUT_AIR=str(air/'scanout_convert.air'),NMB_FC_AIR=str(air/'function_constant.air'))
        cmd=['cargo',toolchain,'build','--release','--frozen','--target',target]
        subprocess.run(cmd,cwd=work/'probe',env=env,check=True)
        for name,sha in inputs.items():checked(work/name,sha)
        archive=cache/target/'release'/library
        symbols=subprocess.check_output(['llvm-nm-20','--no-llvm-bc','-u',archive],env=env,text=True)
        if '_nmb_turn_plane_region' not in symbols.split():raise ValueError('rotation')
        shapes=subprocess.check_output(['llvm-objdump-20','--macho','--private-header',archive],env=env,text=True)
        objects=[line.split()[1] for line in shapes.splitlines() if line.startswith('MH_MAGIC')]
        if set(objects)!={'ARM64'}:raise ValueError('target')
        data=archive.read_bytes()
        if key[:32].encode() not in data:raise ValueError('runtime')
        compressed=Path(staging)/(library+'.gz')
        with compressed.open('xb') as stream:subprocess.run(['gzip','-n','-3','-c',archive],stdout=stream,check=True)
        receipt=dict(key=key,sha256=digest(archive),gzip_sha256=digest(compressed),bytes=len(data),
                     files=len(inputs),arm64_objects=len(objects),reused=sum(not (folder/'delta'/k).exists() for k in inputs))
        compressed.rename(folder/compressed.name)
        (Path(staging)/'result.json').write_text(json.dumps(receipt,sort_keys=True)+'\n')
        (Path(staging)/'result.json').rename(folder/'result.json')
    report(folder,key)

def assemble(staging):
    import rust_bridge as rust
    files=rust.sources()
    paths=[here,Path(rust.__file__).resolve(),*rust.patches]
    src={str(p.relative_to(rust.root)):digest(p) for p in files.values()}
    patches=[str(p.relative_to(rust.root)) for p in rust.patches]
    sources={str(rel):src[str(p.relative_to(rust.root))] for rel,p in files.items()}
    changed=set()
    for patch in rust.patches:
        records=subprocess.check_output(['git','apply','--numstat','-z',patch],cwd=rust.root)
        for entry in records.decode().split('\0')[:-1]:changed.add(Path(entry.split('\t',2)[2]))
    delta=staging/'delta'
    for rel in changed:
        dest=delta/rel
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(files[rel],dest)
        checked(dest,sources[str(rel)])
    subprocess.run(['git','apply','--directory='+str(delta.relative_to(rust.root)),*rust.patches],
                   cwd=rust.root,check=True)
    for rel in changed:sources[str(rel)]=digest(delta/rel)
    shutil.copyfile(here,staging/here.name)
    if sum(p.stat().st_size for p in delta.rglob('*') if p.is_file())>8<<20:raise ValueError('delta')
    return dict(sources=src,compiled_sources=sources,patches=patches,env=flags,target=target,
                inputs={str(p.relative_to(rust.root)):digest(p) for p in paths})

@contextmanager
def reservation(peak_mib=16):
    guard=here.parents[3]/'scripts/elish_disk.py'
    with guard.open() as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        data=json.loads(subprocess.check_output([sys.executable,'-B',guard,'--dry-run','--profile','no-pull',
                                                '--peak-mib',str(peak_mib)]))
        if data['blocked_by'] or not all(row['allowed'] for row in data['quotas'].values()):raise ValueError('quota')
        print(json.dumps({k:v['used'] for k,v in data['quotas'].items()}),flush=True)
        yield data

def build():
    import door_profile as door
    root=door.root
    ssh=root/'scripts/elish-ssh.sh'
    def call(command):
        return subprocess.check_output([ssh,'wsl-run',command],text=True).strip()
    with tempfile.TemporaryDirectory(dir=door.rust_bridge.work) as folder:
        staging=Path(folder)/'upload'
        staging.mkdir()
        spec=assemble(staging)
        base=json.loads((door.rust_bridge.work/'rust-eca43ba46477c8f7/sources.json').read_bytes())
        if identity(base)!='eca43ba46477c8f75d0b03b2794a592bc4163a67b010b4ab22d858079c53d764' or base['sources']!=spec['sources']:
            raise ValueError('seed')
        spec['tools']=dict(cargo=base['cargo'],rustc=base['rustc'],clang=call('clang-20 --version')+'\n',
                           ar=call('llvm-ar --version')+'\n')
        key=identity(spec)
        out=remote/('elish-rust-'+key[:16])
        print('remote',out,key,flush=True)
        (staging/'sources.json').write_text(json.dumps(spec,sort_keys=True)+'\n')
        if call(f'test -e {out} && echo present || echo absent')=='absent':
            staging=staging.rename(staging.parent/out.name)
            subprocess.run([ssh,'wsl-push',staging,remote],check=True)
        if call(f'cd {out} && sha256sum {here.name} sources.json').split()!=[digest(here),here.name,digest(staging/'sources.json'),'sources.json']:
            raise ValueError('remote input')
        subprocess.run([ssh,'wsl-run',f'cd {out} && python3 -Bu {here.name} compile {key} 2>&1'],check=True)
        result=json.loads(call(f'cd {out} && cat result.json'))
        if result['key']!=key:raise ValueError('receipt')
        return spec,result

if __name__=='__main__':
    operation,arg=sys.argv[1:]
    if operation=='compile':compile_remote(arg)
    elif operation=='build':
        import door_profile as door
        door.configure(arg)
        with reservation():build()
    else:raise ValueError(operation)

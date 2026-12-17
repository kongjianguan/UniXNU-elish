import hashlib,io,os,plistlib,runpy,subprocess,sys,tempfile,tomllib
from datetime import timezone
from pathlib import Path
import tomli_w

audit=runpy.run_path('.local/gfx-work/check-hil-artifacts.py')
root,tree,pack,reader=(audit[k] for k in ('root','tree','pack','reader'))
read,save,digest,check,inspect=(audit[k] for k in ('read','save','digest','check','inspect'))
kernel,addon,trust,config=(audit[k] for k in ('kernel','addon','trust','configuration'))
here=Path(__file__).resolve().parent
spec=read(here/'frozen.json')
current=Path(spec['tree'])
tag='door-gpu01'
parent=root/'.local/images/ipa-service01'
source=parent/'ipa-service01-debug-hil.img'
metadata=read(parent/'ipa-service01.manifest.json')
base=audit['baseline']
dest=parent.parent/tag
build=parent.parent/'door-k01'
template=parent/'release-recipe.toml'
recipe=tomllib.loads(template.read_text())
inputs=recipe['input']
def git(path,*args):
    return subprocess.check_output(['git','-C',path,*args],text=True).strip()
def local(p):
    return str(p.relative_to(root))
def records(p):
    lines=[line.split('  ',1) for line in p.read_text().splitlines()]
    r={name:v for v,name in lines}
    check('unique '+p.name,len(r)==len(lines))
    return r
def verify_inputs(stage):
    check('candidate',git(current,'rev-parse','HEAD')==spec['commit'] and not git(current,'status','--porcelain'))
    check('common parent',git(root,'merge-base',spec['commit'],'HEAD')==git(tree,'rev-parse','HEAD')==metadata['commit']==spec['base']==git(current,'rev-parse','HEAD^'))
    check('original boot',digest(source)==metadata['image_sha256']=='7f9fded4fc698709b1cd626257fce0e7307df1b2ec0a539ec9e838d1fc098a4f')
    check('base',digest(base)==metadata['baseline_sha256']==audit['report']['baseline_sha256'])
    check('recipe receipt',digest(template)==read(parent/'build-receipt.json')['recipe_sha256'])
    check('inputs',metadata['inputs']=={k:v['sha256'] for k,v in inputs.items()})
    patch='scripts/wsl/patches/elish-gpu-application.patch'
    changed={'scripts/elish_disk.py','scripts/elish_status_gate.py','scripts/wsl/verify-elish-source.sh'}
    scope=changed|{'AGENTS.md','drivers/AdrenoMetal/bridge/performance_payload.py','scripts/build-performance-kernel.sh','scripts/simulate-elish-disk.py',patch}
    check('scope',set(git(current,'diff','--name-only',spec['base'],'HEAD').splitlines())==scope)
    files={Path(ref).name:ref for ref in [*inputs,patch] if not ref.startswith('.local/')}
    original={}
    for ref,entry in list(inputs.items()):
        p=(root if ref.startswith('.local/') else tree)/ref
        check('previous '+ref,entry['path']==ref and digest(p)==entry['sha256'])
        if ref not in changed:continue
        copy=stage/'verified-inputs/parent'/p.name
        copy.parent.mkdir(parents=True,exist_ok=True)
        copy.write_bytes(p.read_bytes())
        alt=local(dest/copy.relative_to(stage))
        check('previous copy '+ref,digest(copy)==entry['sha256'])
        original[ref]=alt
        inputs[alt]=dict(path=alt,sha256=digest(copy))
        del inputs[ref]
    check('original source paths',set(original)==changed)
    for c in recipe['component'].values():
        c['scripts']=[original.get(k,k) for k in c.get('scripts',[])]
    kc=recipe['component'][kernel]
    for seq in (kc['patches'],recipe['patches']['closed_inventory']):
        seq.insert(seq.index('scripts/wsl/patches/elish-gpu-budget.patch')+1,patch)
    check('patch count',len(recipe['patches']['closed_inventory'])==96)
    extra=[]
    def include(ref,sha):
        check('build '+ref,ref not in inputs or inputs[ref]==dict(path=ref,sha256=sha))
        inputs[ref]=dict(path=ref,sha256=sha)
        if ref.endswith('.patch'):check('applied '+ref,ref in kc['patches'])
        else:extra.append(ref)
    hashes=records(build/'inputs.sha256')
    check('build inventory',len(hashes)==28)
    for path,sha in hashes.items():
        ref=files[Path(path).name]
        check(path,ref.endswith('/'+path) and pack['INVARIANTS']['sha256_file'](current/ref)==sha)
        include(ref,sha)
    shell='scripts/build-performance-kernel.sh'
    include(shell,pack['INVARIANTS']['sha256_file'](current/shell))
    before=records(audit['target']/'as1.source.verify.txt')
    after=records(build/'door-k01.source.sha256')
    check('source agreement',len(before)==337 and before.keys()==after.keys() and {k for k in after if before[k]!=after[k]}=={'drivers/Adreno650/NativeAdrenoPublish.cpp','package/GpuProbe.cpp'})
    k=read(build/'door-k01.manifest.json')
    x=read(build/'door-k01.xnu.json')
    prev=audit['verify']
    check('XNU',x['common_order_matches'] and len(x['patches'])==81 and {key for key in prev if prev[key]!=x[key]}=={'display','kernel_sha256','image_sha256'})
    check('display',x['display']['sources']==prev['display']['sources'] and x['display']['reference_kernel']==prev['kernel_sha256']==metadata['kernel_sha256'])
    check('kernel',digest(build/'kernel.macho')==x['kernel_sha256']==k['kernel_sha256']=='762e159e2a2c6099fb020bb8152127477c4a38347240f4c80edb466baadc6aa8')
    check('WSL',k['image_sha256']==x['image_sha256'] and k['baseline_sha256']==digest(base) and k['watchdog_image_suffix'] and k['kernel_bytes']==(build/'kernel.macho').stat().st_size)
    for p in [source,template,parent/'build-receipt.json',parent/'ipa-service01.manifest.json',parent/'report.json',here/'frozen.json',Path(__file__).resolve(),*sorted(build.iterdir())]:
        include(local(p),digest(p))
    kc['scripts']=sorted(set(kc['scripts']+extra))
    recipe['component'][config]['scripts']=sorted(set(recipe['component'][config]['scripts']+[local(Path(__file__).resolve()),local(template)]))
    print('verified',len(inputs),len(hashes),len(after),len(x['patches']))

def create_image(work,image,replacements):
    info=pack['boot'](source)
    parts=info['sections']
    check('boot sections',info['version']==1 and set(parts)=={'kernel','ramdisk'})
    raw=bytearray(source.read_bytes())
    part=parts['ramdisk']
    start=part['offset']
    stop=start+part['bytes']
    fat=work/'ramdisk'
    fat.write_bytes(memoryview(raw)[start:stop])
    with pack['PyFatFS'](str(fat),utc=True) as fs:
        for name,content in replacements.items():
            entry=fs.fs.root_dir.get_entry(name)
            modified=entry.get_mtime().replace(tzinfo=timezone.utc).timestamp()
            accessed=entry.get_atime().replace(tzinfo=timezone.utc).timestamp()
            fs.create(name,wipe=True)
            fs.writebytes(name,content)
            fs.setinfo(name,{'details':{'modified':modified,'accessed':accessed}})
    for mode in ('-y','-n'):subprocess.run(['/sbin/fsck_msdos',mode,fat],check=True)
    check('ESP size',fat.stat().st_size==part['bytes'])
    raw[start:stop]=fat.read_bytes()
    fat.unlink()
    update=pack['parser']('mkbootimg.py')['update_sha']
    update.__globals__['filesize']=lambda f:f.getbuffer().nbytes
    signature=hashlib.sha1()
    for name in ('kernel','ramdisk','second','recovery_dtbo'):
        span=parts.get(name)
        update(signature,io.BytesIO(memoryview(raw)[span['offset']:span['offset']+span['bytes']]) if span else None)
    i=info['id_offset']
    raw[i:i+signature.digest_size]=signature.digest()
    image.write_bytes(raw)
    check('image size',image.stat().st_size==metadata['image_bytes']<=pack['INVARIANTS']['MAX_IMAGE_BYTES'])

def build_service(stage):
    verify_inputs(stage)
    image=stage/(tag+'-debug-hil.img')
    _,_,before=inspect(base)
    original,payload,old=inspect(source)
    check('parent inventory',old==metadata['payload'] and before==metadata['before'])
    timer='elish-gui-probe-seconds'
    orig=timer+'=420'
    new=timer+'=600'
    check('previous config',payload[config].count(orig.encode())==1 and tomllib.loads(payload[config].decode())==metadata['boot_configuration'])
    replacements={kernel:(build/'kernel.macho').read_bytes(),config:payload[config].replace(orig.encode(),new.encode())}
    check('kernel size',len(payload[kernel])==len(replacements[kernel]))
    recipe['boot_args']['variant']['-debug-hil.img'][timer]=new
    with tempfile.TemporaryDirectory(dir=stage) as folder:create_image(Path(folder),image,replacements)
    parts,after_data,after=inspect(image)
    check('readback',parts['kernel']==original['kernel'] and after_data==payload|replacements)
    check('changed payload',{k for k in old if after[k]!=old[k]}=={kernel,config})
    changes=sorted(k for k in before if after[k]!=before[k])
    check('baseline changes',changes==sorted(recipe['component']))
    boot=tomllib.loads(after_data[config].decode())
    flags=boot['entry'][0]['args'].split()
    check('boot options',flags==[new if f==orig else f for f in metadata['args']] and flags.count(new)==1 and len(boot['entry'][0]['args'].encode())<=recipe['safety']['boot_args_max'])
    keys=[new if m==orig else m for m in read(parent/'report.json')['target']['binary_markers']]
    keys+=['[elish-gpu-app] verified Yuanshen 1257','[elish-gpu-app] rejected identity']
    markers={m:m.encode() in after_data[kernel] or m.encode() in after_data[config] for m in keys}
    check('watchdog',all(markers.values()))
    path=stage/'release-recipe.toml'
    path.write_bytes(tomli_w.dumps(recipe).encode())
    components={}
    for name,c in recipe['component'].items():
        components[name]={field:[dict(id=k,sha256=inputs[k]['sha256']) for k in c.get(field,[])] for field in ('scripts','patches')}
        components[name]['sha256']=after[name]
    sha=digest(image)
    save(stage/'build-receipt.json',dict(components=components,commit=spec['commit'],recipe_sha256=digest(path),image_sha256=sha,
         kernel_sha256=after[kernel],baseline_sha256=digest(base),parent_sha256=digest(source)))
    manifest=dict(tag=tag,image=image.name,image_sha256=sha,image_bytes=image.stat().st_size,baseline=base.name,baseline_sha256=digest(base),
        before=before,payload=after,boot_configuration=boot,args=flags,watchdog_image_suffix=True,kernel_sha256=after[kernel],
        parent=source.name,parent_sha256=digest(source),kernel_tag=build.name,service=metadata['service'],cdhash=metadata['cdhash'],commit=spec['commit'],
        inputs={k:v['sha256'] for k,v in inputs.items()})
    save(stage/(tag+'.manifest.json'),manifest)
    checks=audit['checks']
    blocks=sum(c['verdict']!='PASS' for c in checks)
    verdict='BLOCK' if blocks else 'PASS'
    save(stage/'report.json',dict(target=dict(image=image.name,image_sha256=sha,boot_configuration=boot,artifacts=after,binary_markers=markers,image_bytes=image.stat().st_size),
         baseline=dict(image=base.name,image_sha256=digest(base),artifacts=before),recipe_sha256=digest(path),changes=changes,checks=checks,
         touch_surface='kernel_and_userspace',blocks=blocks,verdict=verdict,summary=f'{verdict} ({blocks} blocks)'))
    print('image',sha,'checks',len(checks),flush=True)

with audit['fetch']['disk_reservation'](512) as quota:
    print('used',quota['quotas']['mac']['used'],flush=True)
    if dest.exists():raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temporary:
        stage=Path(temporary)/tag
        stage.mkdir()
        build_service(stage)
        stage.rename(dest)
    result=pack['INVARIANTS']['verify_release_invariants'](dest/'release-recipe.toml',candidate_path=dest/(tag+'-debug-hil.img'),
        baseline_path=base,patch_roots=[root],stage1_report_path=dest/'report.json',provenance_path=dest/'build-receipt.json')
    save(dest/'invariants-receipt.json',result)
    if result['blocks']:raise ValueError(result['block_details'][:3])
    print(result['summary'])

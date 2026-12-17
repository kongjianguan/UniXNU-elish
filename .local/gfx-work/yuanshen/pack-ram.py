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
tag='door-ram02'
tools=runpy.run_path(str(here/'ram-input.py'))
inspect=tools['load_image']
source=tools['p2']
base=source
parent=tools['d1']
dest=source.parent.parent/tag
template=parent.parent/'release-recipe.toml'
recipe=tomllib.loads(template.read_text())
inputs=recipe['input']
metadata=read(parent.parent/'door-gpu01.manifest.json')
ref=read(source.parent/'p2-v11.manifest.json')
def verify_inputs():
    check('P2',digest(base)==ref['image_sha256']=='ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42')
    check('parent',digest(parent)==metadata['image_sha256']=='b853a73aeb1aa858bdc67a90ad933fc408858b1456f8a26f9d9f0eb214bc122a')
    check('build',metadata['commit']==spec['commit'] and digest(template)==read(parent.parent/'build-receipt.json')['recipe_sha256'])
    check('inputs',metadata['inputs']=={k:v['sha256'] for k,v in inputs.items()})
    for key,item in inputs.items():
        p=(root if key.startswith('.local/') else current)/key
        check(key,p.is_file() and p.resolve()==p and item['path']==key and pack['INVARIANTS']['sha256_file'](p)==item['sha256'])
    files=[source,source.parent/'p2-v11.manifest.json',parent,template,parent.parent/'door-gpu01.manifest.json',parent.parent/'build-receipt.json',parent.parent/'report.json',Path(__file__).resolve(),here/'ram-input.py']
    for file in files:
        path=str(file.relative_to(root))
        check('new input '+path,path not in inputs)
        inputs[path]=dict(path=path,sha256=digest(file))
        for c in recipe['component'].values():c['scripts'].append(path)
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
    check('image size',image.stat().st_size==ref['image_bytes']<=pack['INVARIANTS']['MAX_IMAGE_BYTES'])

def build_service(stage):
    verify_inputs()
    image=stage/(tag+'-debug-hil.img')
    sections,previous,before=inspect(base)
    _,payload,old=inspect(parent)
    check('P2 inventory',before==ref['payload'] and ref['loader']['preserved_modules']==111)
    check('P2 loader',sections['kernel']['sha256']=='a01387f3a61c150696b2ae7d410dea80e27ddff76720c9df3e994cfc7d050bab' and sections['ramdisk']['bytes']==recipe['payload']['esp_bytes'])
    check('P2 device tree',before[kernel+'.adt']=='2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b')
    check('parent inventory',old==metadata['payload'] and set(old)==set(before))
    original='memory-outside-floor=0xb1400000'
    replacement='memory-outside-floor=0x85e00000'
    check('boot memory flag',payload[config].count(original.encode())==1 and 'memory-outside=1' in metadata['args'])
    replacements={k:payload[k] for k in (config,kernel,addon,trust)}
    replacements[config]=payload[config].replace(original.encode(),replacement.encode())
    with tempfile.TemporaryDirectory(dir=stage) as folder:create_image(Path(folder),image,replacements)
    parts,after_data,after=inspect(image)
    check('readback',parts['kernel']==sections['kernel'] and after_data==previous|replacements)
    check('changed payload',{k for k in old if after[k]!=old[k]}=={kernel+'.adt',config})
    changes=sorted(k for k in before if after[k]!=before[k])
    check('baseline changes',changes==sorted(recipe['component']))
    boot=tomllib.loads(after_data[config].decode())
    flags=boot['entry'][0]['args'].split()
    check('boot options',flags==[replacement if f==original else f for f in metadata['args']] and flags.count('elish-gui-probe-seconds=600')==1 and len(boot['entry'][0]['args'].encode())<=recipe['safety']['boot_args_max'])
    keys=read(parent.parent/'report.json')['target']['binary_markers']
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
         kernel_sha256=after[kernel],baseline_sha256=digest(base),parent_sha256=digest(parent)))
    manifest=dict(tag=tag,image=image.name,image_sha256=sha,image_bytes=image.stat().st_size,baseline=base.name,baseline_sha256=digest(base),
        before=before,payload=after,boot_configuration=boot,args=flags,watchdog_image_suffix=True,kernel_sha256=after[kernel],
        parent=parent.name,parent_sha256=digest(parent),kernel_tag=metadata['kernel_tag'],service=metadata['service'],cdhash=metadata['cdhash'],commit=spec['commit'],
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

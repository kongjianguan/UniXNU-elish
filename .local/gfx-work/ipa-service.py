import hashlib,io,os,plistlib,runpy,subprocess,sys,tempfile,tomllib
from datetime import timezone
from pathlib import Path
import tomli_w

audit=runpy.run_path('.local/gfx-work/check-hil-artifacts.py')
root,tree,pack,reader=(audit[k] for k in ('root','tree','pack','reader'))
read,save,digest,check,inspect=(audit[k] for k in ('read','save','digest','check','inspect'))
kernel,addon,trust,config=(audit[k] for k in ('kernel','addon','trust','configuration'))
source=audit['candidate']
base=audit['baseline']
tag='ipa-service01'
dest=source.parent.parent/tag
tools=root/'.local/dag-bangdream/passlog-pack'
daily=runpy.run_path(str(tools/'pack-b2-daily-addon.py'))
service=root/'.local/images/gfx-budget03/service'
debugger=service/'adrenoprobed'
build=read(service/'build.json')
metadata=read(source.parent/'as1-appsync.manifest.json')
template=source.parent/'release-recipe.toml'
recipe=tomllib.loads(template.read_text())
inputs=recipe['input']
key='bin/adrenoprobed'

def verify_inputs(stage):
    git=lambda *args:subprocess.check_output(['git','-C',tree,*args],text=True).strip()
    check('tree',git('rev-parse','HEAD')==metadata['commit'] and not git('status','--porcelain'))
    check('source',digest(source)==metadata['image_sha256']=='6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be')
    check('baseline',digest(base)==metadata['baseline_sha256']==audit['report']['baseline_sha256'])
    check('input receipt',digest(template)==read(source.parent/'build-receipt.json')['recipe_sha256'])
    for name,entry in inputs.items():
        path=Path(entry['path'])
        check(name,digest((root if path.parts[0]=='.local' else tree)/path)==entry['sha256'])
    check('service',digest(debugger)==build['sha256']=='47b3b6342c013ba48e83f5837f758c4a6d7c18d4d1d29a48f5340b21350a16a7')
    subprocess.run(['codesign','--verify','--strict',debugger],check=True)
    ent=plistlib.loads(subprocess.check_output(['codesign','-d','--entitlements',':-',debugger]))
    check('system installer',any(isinstance(v,list) and 'InstallForLaunchServices' in v for v in ent.values()))
    extra=[]
    for name,sha in build['inputs'].items():
        file=(root if name.startswith('.local/') else tree)/name
        check(name,digest(file)==sha)
        ref=name
        if name.endswith('.patch'):
            copy=stage/'verified-inputs'/file.name
            copy.parent.mkdir(exist_ok=True)
            copy.write_bytes(file.read_bytes())
            check('patch source',digest(copy)==sha)
            ref=str((dest/'verified-inputs'/file.name).relative_to(root))
            recipe['patches']['closed_inventory'].append(ref)
            recipe['component'][addon]['patches']=[ref]
        else:extra.append(ref)
        inputs[ref]=dict(path=ref,sha256=sha)
    for path in (source,template,source.parent/'build-receipt.json',source.parent/'as1-appsync.manifest.json',service/'build.json',debugger,
                 root/'scripts/elish-cache-pack.py',Path(__file__).resolve(),root/'.local/gfx-work/check-hil-artifacts.py',
                 tools/'pack-b2-daily-addon.py',tools/'trust-append-module.py',*(tools/name for name in pack['TOOLS'])):
        ref=str(path.relative_to(root))
        inputs[ref]=dict(path=ref,sha256=digest(path))
        extra.append(ref)
    for name in (addon,trust):
        recipe['component'][name]['scripts']=sorted(set(recipe['component'][name]['scripts']+extra))
    print('inputs',len(inputs),'patches',len(recipe['patches']['closed_inventory']),flush=True)

def replace_diagnostic(work,payload):
    entries=reader['parse_addon'](payload[addon])
    old,=[item for item in entries if item['name']==key]
    check('old daemon',old['sha256']==build['original'] and old['mode']==0o755)
    binary=debugger.read_bytes()
    cdhash=daily['executable_cdhash'](binary,expected_shift=12)
    previous=work/'old.bundle'
    current=work/'new.bundle'
    previous.write_bytes(payload[trust])
    modules,hashes=daily['trust_hashes'](previous)
    check('signed service identity',cdhash not in hashes)
    subprocess.run([sys.executable,tools/'trust-append-module.py',previous,current,cdhash],check=True)
    added,actual=daily['trust_hashes'](current)
    check('signed service only',added[:-1]==modules and actual==hashes|{cdhash} and daily['trust_module_hashes'](added[-1])=={cdhash})
    metadata['cdhash']=cdhash
    originals=[entry.copy() for entry in entries if not entry['name'].startswith('appsync/')]
    runtime={entry['name']:(entry['mode'],entry['body']) for entry in entries[len(originals):]}
    for entry in originals:
        if entry['name']==key:entry['raw']=reader['addon_entry'](key,entry['mode'],binary)
    merged,files=reader['build_addon'](originals,runtime)
    check('existing system components',read(audit['runtime'])['payload_files']==files)
    after=reader['parse_addon'](merged)
    check('service readback',len(after)==len(entries) and all((a['body']==binary and a['name']==key and a['mode']==b['mode']) if b['name']==key else a==b for a,b in zip(after,entries)))
    return {addon:merged,trust:current.read_bytes()}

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
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        work=Path(folder)
        replacements=replace_diagnostic(work,payload)
        create_image(work,image,replacements)
    parts,after_data,after=inspect(image)
    check('measured readback',parts['kernel']==original['kernel'] and after_data==payload|replacements)
    check('diagnostic components only',{k for k in old if after[k]!=old[k]}=={addon,trust})
    changes=sorted(k for k in before if after[k]!=before[k])
    check('baseline changes',changes==sorted(recipe['component']))
    boot=tomllib.loads(after_data[config].decode())
    flags=boot['entry'][0]['args'].split()
    check('boot configuration',boot==metadata['boot_configuration'] and flags==metadata['args'] and 'elish-gui-probe-seconds=420' in flags)
    markers={m:m.encode() in after_data[kernel] or m.encode() in after_data[config] for m in read(source.parent/'report.json')['target']['binary_markers']}
    check('watchdog',all(markers.values()))
    path=stage/'release-recipe.toml'
    path.write_bytes(tomli_w.dumps(recipe).encode())
    components={}
    for name,c in recipe['component'].items():
        components[name]={field:[dict(id=k,sha256=inputs[k]['sha256']) for k in c.get(field,[])] for field in ('scripts','patches')}
        components[name]['sha256']=after[name]
    sha=digest(image)
    save(stage/'build-receipt.json',dict(components=components,commit=metadata['commit'],recipe_sha256=digest(path),image_sha256=sha,
         kernel_sha256=after[kernel],baseline_sha256=digest(base),parent_sha256=digest(source)))
    manifest=dict(tag=tag,image=image.name,image_sha256=sha,image_bytes=image.stat().st_size,baseline=base.name,baseline_sha256=digest(base),
        before=before,payload=after,boot_configuration=boot,args=flags,watchdog_image_suffix=True,kernel_sha256=after[kernel],
        parent=source.name,parent_sha256=digest(source),service=build,cdhash=metadata['cdhash'],commit=metadata['commit'],
        inputs={k:v['sha256'] for k,v in inputs.items()})
    save(stage/(tag+'.manifest.json'),manifest)
    checks=audit['checks']
    blocks=sum(c['verdict']!='PASS' for c in checks)
    verdict='BLOCK' if blocks else 'PASS'
    save(stage/'report.json',dict(target=dict(image=image.name,image_sha256=sha,boot_configuration=boot,artifacts=after,binary_markers=markers,image_bytes=image.stat().st_size),
         baseline=dict(image=base.name,image_sha256=digest(base),artifacts=before),recipe_sha256=digest(path),changes=changes,checks=checks,
         touch_surface='kernel_and_userspace',blocks=blocks,verdict=verdict,summary=f'{verdict} ({blocks} blocks)'))
    print('image',sha,'checks',len(checks),flush=True)

with audit['fetch']['disk_reservation'](208) as quota:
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

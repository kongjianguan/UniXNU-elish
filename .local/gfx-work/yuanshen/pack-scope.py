import hashlib,io,os,plistlib,runpy,subprocess,sys,tempfile,tomllib
from datetime import timezone
from pathlib import Path
import tomli_w
sys.path[:0]=[str(Path.cwd()/'drivers/AdrenoMetal/bridge'),str(Path.cwd()/'sprints/20261217/door-profile')]
import artifact
import door_profile,remote_rust

audit=runpy.run_path('.local/gfx-work/check-hil-artifacts.py')
root,tree,pack,reader=(audit[k] for k in ('root','tree','pack','reader'))
read,save,digest,check,inspect=(audit[k] for k in ('read','save','digest','check','inspect'))
kernel,addon,trust,config=(audit[k] for k in ('kernel','addon','trust','configuration'))
here=Path(__file__).resolve().parent
prior=read(here/'frozen.json')
from wsl import elish_watchdog as watchdog
frozen=read(here/'canvas22-src.json')
archive=Path(frozen['tree'])
spec=read(here/'scope-src.json')
current=Path(spec['tree'])
tag='door-73scope'
ktag='door-k73ledger'
build=root/'.local/images'/ktag
sha=pack['INVARIANTS']['sha256_file']
tools=runpy.run_path(str(here/'ram-input.py'))
inspect=tools['load_image']
source=tools['p2']
base=source
parent=root/'.local/images/door-ram02/door-ram02-debug-hil.img'
dest=source.parent.parent/tag
template=parent.parent/'release-recipe.toml'
recipe=tomllib.loads(template.read_text())
inputs=recipe['input']
metadata=read(parent.parent/'door-ram02.manifest.json')
ref=read(source.parent/'p2-v11.manifest.json')
def verify_inputs():
    check('P2',digest(base)==ref['image_sha256']=='ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42')
    check('parent',digest(parent)==metadata['image_sha256']=='3917a849cdd6ef484e016aa884c5bdbb9188f690a39c2f43b9133ff230d19a4d')
    check('build',metadata['commit']==prior['commit'] and prior['base']==frozen['base'] and digest(template)==read(parent.parent/'build-receipt.json')['recipe_sha256'])
    check('inputs',metadata['inputs']=={k:v['sha256'] for k,v in inputs.items()})
    for key,item in inputs.items():
        p=(root if key.startswith('.local/') else archive)/key
        check(key,p.is_file() and p.resolve()==p and item['path']==key and pack['INVARIANTS']['sha256_file'](p)==item['sha256'])
    files=[source,source.parent/'p2-v11.manifest.json',parent,template,parent.parent/'door-ram02.manifest.json',parent.parent/'build-receipt.json',parent.parent/'report.json',Path(__file__).resolve(),here/'ram-input.py']
    for file in files:
        path=str(file.relative_to(root))
        if path in inputs:
            check(path,digest(file)==inputs[path]['sha256'])
            continue
        inputs[path]=dict(path=path,sha256=digest(file))
        for c in recipe['component'].values():c['scripts'].append(path)
def records(path):
    entries=path.read_text().splitlines()
    result={k:v for v,k in (line.split('  ',1) for line in entries)}
    check('unique '+path.name,len(result)==len(entries))
    return result
def bind(stage,payload):
    check('commit',subprocess.check_output(['git','-C',current,'rev-parse','HEAD'],text=True).strip()==spec['commit'])
    check('clean',not subprocess.check_output(['git','-C',current,'status','--porcelain']))
    app='scripts/wsl/patches/elish-gpu-application.patch'
    files={Path(k).name:k for k in [*inputs,watchdog.PATCH,'scripts/wsl/elish_watchdog.py'] if not k.startswith('.local/')}
    previous=build.parent/'door-k73own'
    a=records(previous/'door-k73own.source.sha256')
    b=records(build/(ktag+'.source.sha256'))
    check('driver delta',len(a)==337 and a.keys()==b.keys() and {k for k in a if a[k]!=b[k]}=={'drivers/Adreno650/'+f for f in ('NativeAdrenoUserClient.cpp','NativeAdrenoMemory.cpp')})
    check('R45 source',b['drivers/ElishUfs/ElishUfs.cpp']==watchdog.SOURCE_SHA)
    prev=read(previous/'door-k73own.xnu.json')
    x=read(build/(ktag+'.xnu.json'))
    k=read(build/(ktag+'.manifest.json'))
    check('XNU',x['common_order_matches'] and len(x['patches'])==81 and {key for key in prev if prev[key]!=x[key]}=={'display','kernel_sha256','image_sha256'})
    check('display',x['display']['sources']==prev['display']['sources'] and x['display']['reference_kernel']==prev['kernel_sha256']=='71580b876d1ef23e6b6942fa925d9f6014373c4094ac461cc36967a8dcc863a2')
    check('WSL',k['image_sha256']==x['image_sha256'] and k['baseline_sha256']==digest(audit['baseline']) and k['watchdog_image_suffix'] and k['kernel_bytes']==(build/'kernel.macho').stat().st_size)
    check('kernel',digest(build/'kernel.macho')==x['kernel_sha256']==k['kernel_sha256']=='ff0b763720ef74a78d2a89486247c85e113d6fc7bf1efd865f6660c7f172edbe')
    watchdog.check_args(k['args'])
    rename={}
    for key,entry in list(inputs.items()):
        if key.startswith('.local/images/door-k01/'):
            del inputs[key]
            continue
        if key.startswith('.local/') or sha(current/key)==entry['sha256']:continue
        del inputs[key]
        if key in (app,'scripts/wsl/patches/elish-gpu-budget.patch','scripts/wsl/performance/PerformanceDriver.inc'):continue
        copy=stage/'verified-inputs/parent'/key
        copy.parent.mkdir(parents=True,exist_ok=True)
        copy.write_bytes((archive/key).read_bytes())
        check('retained '+key,digest(copy)==entry['sha256'])
        alt=str((dest/copy.relative_to(stage)).relative_to(root))
        inputs[alt]=dict(path=alt,sha256=digest(copy))
        rename[key]=alt
    for c in recipe['component'].values():
        c['scripts']=[rename.get(key,key) for key in c.get('scripts',[]) if not key.startswith('.local/images/door-k01/')]
    kc=recipe['component'][kernel]
    for seq in (kc['patches'],recipe['patches']['closed_inventory']):
        seq.insert(seq.index(app)+1,watchdog.PATCH)
    def include(key,value):
        check('input '+key,key not in inputs or inputs[key]['sha256']==value)
        inputs[key]=dict(path=key,sha256=value)
        if key.endswith('.patch'):check('applied '+key,key in kc['patches'])
        else:kc['scripts'].append(key)
    hashes=records(build/'inputs.sha256')
    check('30 inputs',len(hashes)==30)
    for name,value in hashes.items():
        ref=files[Path(name).name]
        check(name,ref.endswith('/'+name))
        if ref=='scripts/elish_disk.py':
            check('quota script',sha(root/ref)==value and inputs[rename[ref]]['sha256']==value)
            ref=rename[ref]
        else:check('source '+ref,sha(current/ref)==value)
        include(ref,value)
    for key in ['scripts/build-performance-kernel.sh','scripts/elish-cache-pack.py']:
        check(key,sha(current/key)==digest(root/key))
        include(key,sha(current/key))
    for path in [*sorted(build.iterdir()),here/'scope-src.json',here/'tree-scope.py']:
        include(str(path.relative_to(root)),digest(path))
    kc['scripts']=sorted(set(kc['scripts']))
    cfg=tomllib.loads(payload[config].decode())
    args=cfg['entry'][0]['args']
    check('original config',args.split()==metadata['args'] and cfg==metadata['boot_configuration'])
    watchdog.check_args(args.split(),600)
    updated=args.replace('elish-gui-probe-seconds=600','elish-gui-probe-seconds=900')+' elish-r45-watchdog=1 elish-game-frames=1'
    watchdog.check_args(updated.split())
    cfg['entry'][0]['args']=updated
    recipe['boot_args']['variant']['-debug-hil.img']=watchdog.variant()
    new=payload[config].replace(args.encode(),updated.encode())
    check('config',tomllib.loads(new.decode())==cfg and len(updated.encode())<=1000)
    print('verified inputs',len(inputs),len(hashes),len(b),len(x['patches']),'args',len(updated))
    return {config:new,kernel:(build/'kernel.macho').read_bytes()}
def create_image(work,image,replacements):
    info=pack['boot'](source)
    parts=info['sections']
    check('boot sections',info['version']==1 and set(parts)=={'kernel','ramdisk'})
    raw=bytearray(source.read_bytes())
    part=parts['ramdisk']
    start=part['offset']
    stop=start+part['bytes']
    raw[start:stop]=artifact.edit_fat(work,memoryview(raw)[start:stop],replacements)
    update=pack['parser']('mkbootimg.py')['update_sha']
    update.__globals__['filesize']=lambda f:f.getbuffer().nbytes
    signature=hashlib.sha1()
    for name in ('kernel','ramdisk','second','recovery_dtbo'):
        span=parts.get(name)
        update(signature,io.BytesIO(memoryview(raw)[span['offset']:span['offset']+span['bytes']]) if span else None)
    i=info['id_offset']
    raw[i:i+signature.digest_size]=signature.digest()
    artifact.sparse(image,raw)
    check('image size',image.stat().st_size==ref['image_bytes']<=pack['INVARIANTS']['MAX_IMAGE_BYTES'])

def graphics(work,payload):
    info=runpy.run_path(str(here/'metal-input.py'))
    folder,g=(info[k] for k in ('folder','g'))
    donor=folder/g['image']
    check('signed graphics source',digest(donor)==g['image_sha256']=='a7052e2c6db696bfa36e0cb398be02fc72de96c3f9ff1a77f9172fcafe557493')
    check('previous loader',digest(base)==g['baseline_sha256'])
    _,data,hashes=inspect(donor)
    check('graphics inventory',hashes==g['payload'])
    check('graphics receipt',read(folder/'build-receipt.json')['recipe_sha256']==digest(folder/'release-recipe.toml'))
    localdir=here/'profile73scope'
    driver_build=read(localdir/'readback/build.json')
    extra=dict(driver_build['inputs'])
    bridge='drivers/AdrenoMetal/bridge/'
    patch=bridge+'metal-yuanshen-profile.patch'
    sweep=bridge+'metal-door-aspect.patch'
    direct=bridge+'turnip-aspect-copy.patch'
    rust_copy=bridge+'translator-aspect-copy.patch'
    added=[bridge+k for k in ['metal-door-flow.patch', 'translator-tiled-targets.patch', 'turnip-pass-clocks.patch', 'metal-door-tiled.patch', 'metal-door-worker.patch']+['turnip-pass-work.patch', 'metal-door-work.patch', 'metal-door-cursor.patch', 'metal-door-atcall.patch', 'turnip-ordered-inputs.patch', 'metal-door-ordered.patch', 'turnip-a650-depth.patch', 'metal-door-depth.patch','translator-ordered-inputs.patch','translator-encoder-parts.patch']]
    air=bridge+'translator-metallib-22.patch'
    changed={bridge+'metal_bundle.py',bridge+'turnip.py',bridge+'rust_bridge.py',bridge+'metal-layer-light.patch',bridge+'translator-elish-resources.patch'}
    original=g['metal']['inputs']
    oldlib='.local/gfx-work/rust-8cc2c5ca480a3c66/'
    oldset={oldlib+p for p in ('sources.json','libadreno_metal_bridge.a')}
    oldset.add('.local/gfx-work/turnip-1fc6684885039f3e/libvulkan_freedreno.dylib')
    driver_path,=[k for k in extra if k.startswith('.local/gfx-work/turnip-') and k.endswith('/libvulkan_freedreno.dylib')]
    driver_info=read(Path(driver_path).parent/'turnip.json')
    check('turnip dependencies',all(extra[k]==v for k,v in driver_info['inputs'].items()) and extra[driver_path]==driver_info['binary']['sha256'])
    check('donor dependencies',set(original)-set(extra)==oldset and {k for k in extra.keys()&original.keys() if original[k]!=extra[k]}==changed)
    receipt,=[k for k in extra if k.startswith('.local/gfx-work/rust-') and k.endswith('/sources.json')]
    archive=str(Path(receipt).parent/'result.json')
    header=bridge+'StorageUsage.h'
    check('addition',set(extra)-set(original)=={*added,patch,sweep,direct,rust_copy,driver_path,air,header,bridge+'NativeCanvas.h',receipt,archive,bridge+'remote_rust.py'})
    values=read(root/receipt)
    check('unchanged Rust sources',values['sources']==read(root/oldlib/'sources.json')['sources'])
    for key,sha in values['sources'].items():check('rust source '+key,sha==digest(root/key))
    for key,sha in values['inputs'].items():check('rust input '+key,extra[key]==sha)
    bundle=door_profile.expand(localdir,work)
    gpu=read(bundle/'gpu-build.json')
    encoded=driver_build['delta']
    for k,v in encoded['patches'].items():
        file=localdir/'readback'/(k+'.zst')
        check('delta '+k,digest(file)==v)
        extra[str(file.relative_to(root))]=v
    for k,v in encoded['base_files'].items():
        file=root/encoded['base']/'readback'/bundle.name/k
        check('reference '+k,digest(file)==v)
        extra[str(file.relative_to(root))]=v
    remote=read(root/archive)
    check('target',values['target']==remote_rust.target and values['env']==remote_rust.flags)
    check('remote inputs',len(values['compiled_sources'])==remote['files']==6073 and remote['arm64_objects']>0)
    import json
    key=hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()
    check('binary provenance',remote['key']==key and gpu['rust_bridge_sha256']==remote['sha256'] and gpu['bridge_component']==key[:40] and Path(archive).parent.name=='rust-'+key[:16])
    check('storage header',digest(root/header)==extra[header])
    retained=localdir/'StorageUsage.h'
    if not retained.exists():retained.write_bytes((root/header).read_bytes())
    extra[str(retained.relative_to(root))]=extra.pop(header)
    for f in (localdir/'readback/build.json',here/'profile73scope.log',root/bridge/'door_profile.py',here/'canvas22-src.json',here/'prepare-run.py',here/'stage-ledger.py',here/'stage-driver.py',here/'stage-fetch.py',Path(artifact.__file__).resolve()):
        extra[str(f.relative_to(root))]=digest(f)
    launcher='drivers/AdrenoMetal/bridge/metal_bundle.py'
    check('component launcher',(current/launcher).resolve()==current/launcher and digest(root/launcher)==info['sha'](current/launcher))
    extra[launcher]=digest(root/launcher)
    for p in [donor,folder/'release-recipe.toml',folder/'build-receipt.json',folder/'gfx-budget03.manifest.json',here/'metal-input.py']:
        extra[str(p.relative_to(root))]=digest(p)
    addon_patches=info['recipe']['component'][addon]['patches']
    patches=[k for k in addon_patches if k in extra]+[air,rust_copy,direct,patch,sweep]+added
    check('all driver patches',set(patches)=={k for k in extra if k.endswith('.patch')})
    for k,sha in extra.items():
        p=(root if k.startswith('.local/') else current)/k
        check('graphics '+k,p.resolve()==p and info['sha'](p)==sha and (k not in inputs or inputs[k]['sha256']==sha))
        inputs[k]=dict(path=k,sha256=sha)
    for k in patches:
        if k not in recipe['patches']['closed_inventory']:recipe['patches']['closed_inventory'].append(k)
        if k not in recipe['component'][addon]['patches']:recipe['component'][addon]['patches'].append(k)
    for k in (addon,trust):
        recipe['component'][k]['scripts']=sorted(set(recipe['component'][k]['scripts'])|(extra.keys()-set(patches)))
    print('inventory',len(inputs),len(patches),len(recipe['patches']['closed_inventory']))
    allold=reader['parse_addon'](payload[addon])
    old={v['name']:v for v in allold}
    new={v['name']:v for v in reader['parse_addon'](data[addon])}
    daily=runpy.run_path('.local/dag-bangdream/passlog-pack/pack-b2-daily-addon.py')
    prefix=daily['METAL_BUNDLE']
    for file in (bundle,bundle/'libvulkan_freedreno.dylib'):
        subprocess.run(['codesign','--verify','--strict',file],check=True)
    files=driver_build['files']
    check('metal inventory',{prefix+k for k in files}=={k for k in old if k.startswith(prefix)}=={k for k in new if k.startswith(prefix)})
    for k,sha in files.items():
        name=prefix+k
        check(k,digest(bundle/k)==sha and new[name]['sha256']==g['metal']['files'][k] and old[name]['mode']==new[name]['mode'])
        if sha!=new[name]['sha256']:
            check('modified file '+k,k in ('NativeAdrenoMetal','libvulkan_freedreno.dylib','gpu-build.json','_CodeSignature/CodeResources'))
            new[name]=dict(new[name],body=(bundle/k).read_bytes(),sha256=sha)
            new[name]['raw']=reader['addon_entry'](name,new[name]['mode'],new[name]['body'])
    selected=[new[v['name']] if v['name'].startswith(prefix) else v for v in allold]
    contents={item['name']:item['body'] for item in selected}
    cdhash=daily['verify_metal_bundle'](contents,expect_frontend_publish=False)
    driver=daily['executable_cdhash'](contents[prefix+'libvulkan_freedreno.dylib'],expected_shift=12)
    proof=subprocess.check_output(['codesign','-dvvv',bundle],stderr=subprocess.STDOUT,text=True)
    check('signed pair','CDHash='+cdhash in proof.splitlines() and driver!=g['turnip_cdhash'] and files['libvulkan_freedreno.dylib']==extra[driver_path] and cdhash!=driver and cdhash!=g['cdhash'])
    previous=[v for v in selected if not v['name'].startswith('appsync/')]
    runtime={v['name']:(v['mode'],v['body']) for v in selected[len(previous):]}
    merged,entries=reader['build_addon'](previous,runtime)
    check('service unmodified',entries==read(audit['runtime'])['payload_files'] and [r['raw'] for r in reader['parse_addon'](merged)]==[r['raw'] for r in selected])
    left=work/'previous.bundle'
    right=work/'next.bundle'
    src=work/'source.bundle'
    left.write_bytes(payload[trust])
    src.write_bytes(data[trust])
    modules,oldset=daily['trust_hashes'](left)
    pair={cdhash,driver}
    check('original signed pair',{g['cdhash'],g['turnip_cdhash']}<=daily['trust_hashes'](src)[1] and not pair&oldset)
    subprocess.run([sys.executable,'.local/dag-bangdream/passlog-pack/trust-append-module.py',left,right,cdhash,driver],check=True)
    mods,actual=daily['trust_hashes'](right)
    check('only driver pair',mods[:-1]==modules and actual==oldset|pair and daily['trust_module_hashes'](mods[-1])==pair)
    return {addon:merged,trust:right.read_bytes()}
def build_service(stage):
    verify_inputs()
    image=stage/(tag+'-debug-hil.img')
    sections,previous,before=inspect(base)
    _,payload,old=inspect(parent)
    check('P2 inventory',before==ref['payload'] and ref['loader']['preserved_modules']==111)
    check('P2 loader',sections['kernel']['sha256']=='a01387f3a61c150696b2ae7d410dea80e27ddff76720c9df3e994cfc7d050bab' and sections['ramdisk']['bytes']==recipe['payload']['esp_bytes'])
    check('P2 device tree',before[kernel+'.adt']=='2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b')
    check('parent inventory',old==metadata['payload'] and set(old)==set(before))
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        work=Path(folder)
        replacements=bind(stage,payload)
        replacements.update(graphics(work,payload))
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        create_image(Path(folder),image,replacements)
    parts,after_data,after=inspect(image)
    check('readback',parts['kernel']==sections['kernel'] and after_data==previous|replacements)
    check('changed payload',{k for k in old if after[k]!=old[k]}=={kernel,config,addon,trust})
    changes=sorted(k for k in before if after[k]!=before[k])
    check('baseline changes',changes==sorted(recipe['component']))
    control=read(root/'.local/images/door-73ledger/door-73ledger.manifest.json')
    check('graphics only',{name for name in after if after[name]!=control['payload'][name]}=={addon,trust})
    boot=tomllib.loads(after_data[config].decode())
    flags=boot['entry'][0]['args'].split()
    watchdog.check_args(flags)
    watchdog.check_kernel(after_data[kernel])
    check('boot options',len(boot['entry'][0]['args'].encode())<=recipe['safety']['boot_args_max'] and 'vsync=120' in flags and 'memory-outside-floor=0x85e00000' in flags)
    keys=sorted(set(watchdog.MARKERS)|set(watchdog.variant().values())|{'elish-debug=1','elish-game-frames=1','[elish-game-frame] pid=','[c3-fence]','[elish-gpu-app] verified Yuanshen 1277','[elish-gpu-app] rejected identity'})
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
        parent=parent.name,parent_sha256=digest(parent),kernel_tag=ktag,service=metadata['service'],cdhash=metadata['cdhash'],commit=spec['commit'],
        inputs={k:v['sha256'] for k,v in inputs.items()})
    save(stage/(tag+'.manifest.json'),manifest)
    checks=audit['checks']
    blocks=sum(c['verdict']!='PASS' for c in checks)
    verdict='BLOCK' if blocks else 'PASS'
    save(stage/'report.json',dict(target=dict(image=image.name,image_sha256=sha,boot_configuration=boot,artifacts=after,binary_markers=markers,image_bytes=image.stat().st_size),
         baseline=dict(image=base.name,image_sha256=digest(base),artifacts=before),recipe_sha256=digest(path),changes=changes,checks=checks,
         touch_surface='kernel_and_userspace',blocks=blocks,verdict=verdict,summary=f'{verdict} ({blocks} blocks)'))
    print('image',sha,'checks',len(checks),flush=True)

mib=1<<20
check('local fixed image length',ref['image_bytes']==base.stat().st_size==parent.stat().st_size and recipe['payload']['esp_bytes']<ref['image_bytes'])
peak=194
with remote_rust.reservation(peak) as quota:
    print('local image peak MiB',peak,flush=True)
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
    image=dest/(tag+'-debug-hil.img')
    artifact.store(image)
    if artifact.proof(image)!=read(dest/'artifact.json')['image'] or image.stat().st_nlink!=1:raise ValueError('staging receipt')
    image.unlink()

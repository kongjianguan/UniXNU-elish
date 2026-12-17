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
spec=read(here/'reuse-src.json')
current=Path(spec['tree'])
tag='door-73reuse'
ktag='door-k73ledger'
build=root/'.local/images'/ktag
sha=pack['INVARIANTS']['sha256_file']
tools=runpy.run_path(str(here/'ram-input.py'))
inspect=tools['load_image']
source=tools['p2']
base=source
parent=root/'.local/images/door-73depth/door-73depth-debug-hil.img'
dest=source.parent.parent/tag
template=parent.parent/'release-recipe.toml'
recipe=tomllib.loads(template.read_text())
inputs=recipe['input']
metadata=read(parent.parent/'door-73depth.manifest.json')
ref=read(source.parent/'p2-v11.manifest.json')
older=Path(prior['tree'])
depth=Path(read(here/'depth-src.json')['tree'])
def use(file,names):
    path=str(file.relative_to(root))
    value=digest(file)
    if path in inputs:check('input '+path,inputs[path]==dict(path=path,sha256=value))
    inputs[path]=dict(path=path,sha256=value)
    for name in names:
        seq=recipe['component'][name]['scripts']
        if path not in seq:seq.append(path)
def verify_inputs(stage):
    check('P2',digest(base)==ref['image_sha256']=='ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42')
    check('parent',artifact.proof(parent)==artifact.origin_sha==metadata['image_sha256']==digest(parent))
    check('parent recipe',digest(template)==read(parent.parent/'build-receipt.json')['recipe_sha256']=='23ba47af2a737706663ac42c409dcdacb4f01c0ce29e48cf3f7645730f222a75')
    check('parent inventory',digest(parent.parent/'door-73depth.manifest.json')=='d62f78ea7087951814823d26c63a2662723e7df0f0bd43c109a4c7a1586c65a5')
    for name,expected in [('report.json','f9b624b8a9745aafef7c531432c3f906f9ab61418cc0ff8f21b68d4efcfbd093'),('build-receipt.json','47e99846cddde9ef2770520249cf100a0db35c61a2412b15bb75c33608d9b5e7'),('invariants-receipt.json','5ae211e7481378e67981b039de0060c4d0bb84617acc39bb7282937800fc45c9')]:
        check('parent '+name,digest(parent.parent/name)==expected)
    check('inputs',metadata['inputs']=={k:v['sha256'] for k,v in inputs.items()})
    check('commit',subprocess.check_output(['git','-C',current,'rev-parse','HEAD'],text=True).strip()==spec['commit'])
    check('clean',not subprocess.check_output(['git','-C',current,'status','--porcelain']))
    check('kernel',digest(build/'kernel.macho')==metadata['kernel_sha256']=='ff0b763720ef74a78d2a89486247c85e113d6fc7bf1efd865f6660c7f172edbe')
    watchdog.check_args(metadata['args'])
    k=read(build/(ktag+'.xnu.json'))
    check('XNU',k['common_order_matches'] and len(k['patches'])==81 and k['kernel_sha256']==metadata['kernel_sha256'])
    check('driver inventory',len((build/(ktag+'.source.sha256')).read_text().splitlines())==337)
    previous={'.local/images/'+a+'/'+b for a in ('door-ram02','door-gpu01') for b in (a+'-debug-hil.img',a+'.manifest.json','build-receipt.json','report.json','release-recipe.toml')}
    archive_scripts={'elish_status_gate.py':'scripts/elish_status_gate.py','elish_disk.py':'scripts/elish_disk.py','verify-elish-source.sh':'scripts/wsl/verify-elish-source.sh'}
    guarded={'.local/images/door-gpu01/verified-inputs/parent/'+k:v for k,v in archive_scripts.items()}
    retained={'scripts/wsl/pack-appsync.py','scripts/wsl/debug-hil-build.sh','scripts/build-performance-kernel.sh'}
    guarded.update({p:p for p in retained})
    check('ancestor inventory',previous|guarded.keys()<=inputs.keys())
    changes={'drivers/AdrenoMetal/bridge/'+k for k in ['door_profile.py','turnip.py','metal-door-ordered.patch','metal_bundle.py']}
    changes.add('scripts/elish-cache-pack.py')
    for key,val in list(inputs.items()):
        check('id '+key,val['path']==key)
        if key in previous:
            if Path(key).name not in ('build-receipt.json','release-recipe.toml'):
                check('independent historical file '+key,sha(older/key)==val['sha256'])
            del inputs[key]
        elif key in guarded:
            copy=stage/'verified-inputs/parent'/guarded[key]
            copy.parent.mkdir(exist_ok=True,parents=True)
            origin=depth if key in retained else tree
            copy.write_bytes((origin/guarded[key]).read_bytes())
            check('retained '+key,digest(copy)==val['sha256'])
            alt=str((dest/copy.relative_to(stage)).relative_to(root))
            inputs[alt]=dict(path=alt,sha256=val['sha256'])
            guarded[key]=alt
            del inputs[key]
        else:
            path=(root if key.startswith('.local/') else depth)/key
            check('donor '+key,path.resolve()==path and sha(path)==val['sha256'])
            if key in changes:inputs[key]['sha256']=sha(current/key)
            if not key.startswith('.local/'):check('source '+key,sha(current/key)==inputs[key]['sha256'])
    for c in recipe['component'].values():
        c['scripts']=[guarded.get(k,k) for k in c['scripts'] if k not in previous]
    for file in [source,source.parent/'p2-v11.manifest.json',parent,template,parent.parent/'door-73depth.manifest.json',parent.parent/'build-receipt.json',parent.parent/'report.json',parent.parent/'invariants-receipt.json',Path(__file__).resolve(),here/'ram-input.py',here/'source-reuse.py',here/'reuse-src.json',here/'tree-local-reuse.py',root/'sprints/20261217/door-profile/compact.py',root/'sprints/20261217/door-profile/verify-delta.py',root/'scripts/elish-live-test.py']:
        use(file,recipe['component'])
    print('verified donor inputs',len(inputs))
def bind(stage,payload):
    check('kernel readback',payload[kernel]==(build/'kernel.macho').read_bytes())
    check('watchdog',tomllib.loads(payload[config].decode())==metadata['boot_configuration'])
    return {kernel:payload[kernel],config:payload[config]}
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
    localdir=here/'profile73reuse'
    driver_build=read(localdir/'readback/build.json')
    extra=dict(driver_build['inputs'])
    bridge='drivers/AdrenoMetal/bridge/'
    patch=bridge+'metal-yuanshen-profile.patch'
    sweep=bridge+'metal-door-aspect.patch'
    direct=bridge+'turnip-aspect-copy.patch'
    rust_copy=bridge+'translator-aspect-copy.patch'
    added=[bridge+k for k in ['metal-door-flow.patch', 'translator-tiled-targets.patch', 'turnip-pass-clocks.patch', 'metal-door-tiled.patch', 'metal-door-worker.patch']+['turnip-pass-work.patch', 'metal-door-work.patch', 'metal-door-cursor.patch', 'metal-door-atcall.patch', 'turnip-ordered-inputs.patch', 'metal-door-ordered.patch', 'turnip-a650-depth.patch', 'metal-door-depth.patch','translator-ordered-inputs.patch','translator-encoder-parts.patch','turnip-bindless-invalidate.patch','turnip-a650-filter.patch','turnip-inferred-feedback.patch','metal-door-routing.patch','translator-encode-meter.patch','turnip-linear-load.patch','turnip-ir3-jump-sync.patch','metal-door-lanes.patch','translator-encode-cache.patch','turnip-a650-cache-waits.patch','turnip-sampled-clock.patch','translator-encode-trim.patch','metal-door-trim.patch','turnip-pass-progress.patch','metal-door-progress.patch','turnip-a650-fragment.patch','metal-door-fragment.patch','metal-door-pages.patch','turnip-draw-times.patch','metal-door-slices.patch','translator-render-costs.patch','metal-render-costs.patch','turnip-depth-sync.patch','metal-door-code.patch','turnip-a6xx-preload.patch','turnip-guarded-descriptors.patch','metal-closed-queries.patch','metal-door-preamble.patch','turnip-push-storage.patch','metal-push-storage.patch','translator-encode-heap.patch','translator-vulkan-host.patch','metal-vulkan-host.patch','translator-inline-color.patch','metal-inline-color.patch','metal-render-reuse.patch']]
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
    check('addition',set(extra)-set(original)=={*added,patch,sweep,direct,rust_copy,driver_path,air,header,bridge+'NativeCanvas.h',receipt,archive,bridge+'remote_rust.py',bridge+'memory_source.py','.local/upstream/mimalloc-d152301e379fd5040408a9a1f60b4b0db9811ab4.tar.gz'})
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
    for f in (localdir/'readback/build.json',here/'profile73reuse.log',root/bridge/'door_profile.py',here/'canvas22-src.json',here/'prepare-run.py',here/'stage-ledger.py',here/'stage-driver.py',here/'stage-fetch.py',Path(artifact.__file__).resolve()):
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
    p=older/'.local/images/door-ram02/door-ram02-debug-hil.img'
    check('trust base',artifact.sha(p)==metadata['parent_sha256']=='3917a849cdd6ef484e016aa884c5bdbb9188f690a39c2f43b9133ff230d19a4d')
    oldtrust=inspect(p)[1][trust]
    check('original trust',reader['parse_trust'](oldtrust)==reader['parse_trust'](payload[trust])[:-1])
    previous_hashes={daily['executable_cdhash'](old[prefix+k]['body'],expected_shift=12) for k in ('NativeAdrenoMetal','libvulkan_freedreno.dylib')}
    check('parent pair',daily['trust_module_hashes'](reader['parse_trust'](payload[trust])[-1])==previous_hashes)
    left.write_bytes(oldtrust)
    src.write_bytes(data[trust])
    modules,oldset=daily['trust_hashes'](left)
    pair={cdhash,driver}
    check('original signed pair',{g['cdhash'],g['turnip_cdhash']}<=daily['trust_hashes'](src)[1] and not pair&oldset)
    subprocess.run([sys.executable,'.local/dag-bangdream/passlog-pack/trust-append-module.py',left,right,cdhash,driver],check=True)
    mods,actual=daily['trust_hashes'](right)
    check('only driver pair',mods[:-1]==modules and actual==oldset|pair and daily['trust_module_hashes'](mods[-1])==pair)
    return {addon:merged,trust:right.read_bytes()}
def build_service(stage):
    verify_inputs(stage)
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
    check('changed payload',{k for k in old if after[k]!=old[k]}=={addon,trust})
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
peak=190
with audit['fetch']['disk_reservation'](peak) as quota:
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
    if artifact.proof(image)!=digest(image):raise ValueError('image receipt')

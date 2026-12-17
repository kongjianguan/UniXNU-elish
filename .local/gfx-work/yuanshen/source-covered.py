from pathlib import Path
import json,sys,subprocess
here=Path(__file__).resolve().parent
mode=sys.argv[1]
if not mode.isalpha():raise ValueError(mode)
def write(name,s):
    p=here/name
    if p.exists() and p.read_text()!=s:raise FileExistsError(p)
    if not p.exists():p.write_text(s)
def load(kind):
    return (here/(kind+'-scope.py')).read_text().replace('73scope','73'+mode).replace('scope-src.json',mode+'-src.json').replace('tree-scope.py','tree-'+mode+'.py')
def change(s,a,b):
    if s.count(a)!=1:raise ValueError((a,s.count(a)))
    return s.replace(a,b)
def segment(s,a,b,v):
    i=s.index(a)
    return s[:i]+v+s[s.index(b,i+len(a)):]
rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
base=json.loads((here/'scope-src.json').read_bytes())['commit']
tree=load('tree').replace(base,rev)
tree=tree[:tree.index('    prev=')]+'    print("source",rev,wt)\n'
write('tree-local-'+mode+'.py',tree)
s=load('pack')
s=s.replace('door-ram02','door-73depth')
s=segment(s,'def verify_inputs():','def create_image(','''older=Path(prior['tree'])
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
    for file in [source,source.parent/'p2-v11.manifest.json',parent,template,parent.parent/'door-73depth.manifest.json',parent.parent/'build-receipt.json',parent.parent/'report.json',parent.parent/'invariants-receipt.json',Path(__file__).resolve(),here/'ram-input.py',here/'source-covered.py',here/'@MODE@-src.json',here/'tree-local-@MODE@.py']:
        use(file,recipe['component'])
    print('verified donor inputs',len(inputs))
def bind(stage,payload):
    check('kernel readback',payload[kernel]==(build/'kernel.macho').read_bytes())
    check('watchdog',tomllib.loads(payload[config].decode())==metadata['boot_configuration'])
    return {kernel:payload[kernel],config:payload[config]}
'''.replace('@MODE@',mode))
s=change(s,'    verify_inputs()','    verify_inputs(stage)')
s=change(s,'    left.write_bytes(payload[trust])',"""    p=older/'.local/images/door-ram02/door-ram02-debug-hil.img'
    check('trust base',artifact.sha(p)==metadata['parent_sha256']=='3917a849cdd6ef484e016aa884c5bdbb9188f690a39c2f43b9133ff230d19a4d')
    oldtrust=inspect(p)[1][trust]
    check('original trust',reader['parse_trust'](oldtrust)==reader['parse_trust'](payload[trust])[:-1])
    previous_hashes={daily['executable_cdhash'](old[prefix+k]['body'],expected_shift=12) for k in ('NativeAdrenoMetal','libvulkan_freedreno.dylib')}
    check('parent pair',daily['trust_module_hashes'](reader['parse_trust'](payload[trust])[-1])==previous_hashes)
    left.write_bytes(oldtrust)""")
s=change(s,"    check('changed payload',{k for k in old if after[k]!=old[k]}=={kernel,config,addon,trust})","    check('changed payload',{k for k in old if after[k]!=old[k]}=={addon,trust})")
s=change(s,"    for k in patches:\n", "    for k in patches:\n")
s=change(s,"    peak=194" if "    peak=194" in s else "peak=194","peak=512")
s=s[:s.index('    artifact.store(image)')]+"""    if artifact.proof(image)!=digest(image):raise ValueError('image receipt')
"""
s=change(s,'with remote_rust.reservation(peak) as quota:',"with audit['fetch']['disk_reservation'](peak) as quota:")
s=change(s,"'translator-encoder-parts.patch']]","'translator-encoder-parts.patch','turnip-bindless-invalidate.patch','turnip-a650-filter.patch','turnip-inferred-feedback.patch','metal-door-routing.patch','translator-encode-meter.patch','turnip-linear-load.patch','turnip-ir3-jump-sync.patch','metal-door-lanes.patch','translator-encode-cache.patch','turnip-a650-cache-waits.patch','turnip-sampled-clock.patch','translator-encode-trim.patch','metal-door-trim.patch','turnip-pass-progress.patch','metal-door-progress.patch','turnip-a650-fragment.patch','metal-door-fragment.patch','metal-door-pages.patch','turnip-draw-times.patch','metal-door-slices.patch','translator-render-costs.patch','metal-render-costs.patch','turnip-depth-sync.patch','metal-door-code.patch','turnip-a6xx-preload.patch','turnip-guarded-descriptors.patch','metal-closed-queries.patch','metal-door-preamble.patch','turnip-push-storage.patch','metal-push-storage.patch','translator-encode-heap.patch','translator-vulkan-host.patch','metal-vulkan-host.patch','translator-inline-color.patch','metal-inline-color.patch']]")
s=change(s,"archive,bridge+'remote_rust.py'})","archive,bridge+'remote_rust.py',bridge+'memory_source.py','.local/upstream/mimalloc-d152301e379fd5040408a9a1f60b4b0db9811ab4.tar.gz'})")
write('pack-local-'+mode+'.py',s)
gate=load('gate').replace('with disk(181) as quota,artifact.stage(candidate):','with disk(12) as quota:')
gate=gate[:gate.index('        link=tree/relative')]+gate[gate.index("if __name__=='__main__'"):]
gate=change(gate,'count==162','count==197')
write('gate-local-'+mode+'.py',gate)
live=load('live').replace('gate-scope.py','gate-local-'+mode+'.py').replace("        temporary.enter_context(artifact.stage(gate['candidate']))","        require(artifact.proof(gate['candidate'])==gate['manifest']['image_sha256'],'镜像摘要变化')")
write('live-local-'+mode+'.py',live)
after=load('after')
review=(here/'review-after.py').read_text()
i=after.index("    ref=s/report['samples']")
after=after[:i]+review[review.index('    criterion='):]
write('after-local-'+mode+'.py',after)
write('local-'+mode+'-stats.py',(here/'scope-stats.py').read_text())
print(mode,rev)

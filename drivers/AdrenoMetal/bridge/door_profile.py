from pathlib import Path
import base64
import gzip
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

import metal_bundle
import remote_rust
import rust_bridge
import turnip

bridge=Path(__file__).resolve().parent
root=bridge.parents[2]
reserve=runpy.run_path(str(root/'scripts/elish-hotupdate/common.py'))['disk_reservation']

def rust_component():
    with reserve(16):
        manifest=rust_bridge.build_inputs(rust_bridge.sources())
        key=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
        directory=rust_bridge.work/('rust-'+key[:16])
        if directory.exists():
            receipt=directory/'sources.json'
            archive=directory/rust_bridge.library
            if directory.resolve()!=directory or any(not p.is_file() or p.is_symlink() for p in (archive,receipt,directory/'sha256')):
                raise ValueError(directory)
            if json.loads(receipt.read_bytes())!=manifest or metal_bundle.digest(archive)!=(directory/'sha256').read_text().strip():
                raise ValueError(archive)
            symbols=subprocess.check_output(['/opt/homebrew/opt/llvm/bin/llvm-nm','-u',archive],text=True)
            if '_nmb_turn_plane_region' not in symbols.split():raise ValueError(archive)
            return archive,key,[Path(rust_bridge.__file__).resolve(),*rust_bridge.patches,receipt]
        with reserve(1792):
            return rust_bridge.rust_bridge()

def turnip_component(patches):
    with reserve(16):
        directory,ordered,inputs=turnip.build_inputs(patches)
        if not directory.exists():
            reuse=(turnip.base/'mesa-source').is_dir()
            with reserve(512 if reuse else 896):
                turnip.compile_turnip(directory,ordered,inputs,reuse=reuse)
        return turnip.verified_driver(directory,inputs)

def aspect_inputs(additions):
    patches=[bridge/'turnip-aspect-copy.patch']
    names=['tu_darwin_copy_aspect','tu_darwin_pass_tiles']
    if 'tiled' in additions:
        patches.append(bridge/'turnip-pass-clocks.patch')
        names.append('tu_darwin_pass_stats')
    if 'work' in additions:
        patches.append(bridge/'turnip-pass-work.patch')
        names.append('tu_darwin_pass_work')
    if 'ordered' in additions:
        patches.append(bridge/'turnip-ordered-inputs.patch')
    if 'depth' in additions:
        patches.append(bridge/'turnip-a650-depth.patch')
    if 'bindings' in additions:
        patches.extend([bridge/'turnip-bindless-invalidate.patch',bridge/'turnip-a650-filter.patch'])
    if 'routing' in additions:
        patches.append(bridge/'turnip-inferred-feedback.patch')
    if 'lanes' in additions:
        patches.extend([bridge/'turnip-linear-load.patch',bridge/'turnip-ir3-jump-sync.patch'])
    if 'steady' in additions:
        patches.extend([bridge/'turnip-a650-cache-waits.patch',bridge/'turnip-sampled-clock.patch'])
    if 'progress' in additions:
        patches.append(bridge/'turnip-pass-progress.patch')
        names.extend(['tu_darwin_pass_progress','tu_darwin_bin_us'])
    if 'fragment' in additions:patches.append(bridge/'turnip-a650-fragment.patch')
    if 'slices' in additions:
        patches.append(bridge/'turnip-draw-times.patch')
        if 'depthsync' in additions:
            patches.append(bridge/'turnip-depth-sync.patch')
            names.append('tu_darwin_draw_code')
        else:names.append('tu_darwin_draw_times')
    if 'preload' in additions:patches.append(bridge/'turnip-a6xx-preload.patch')
    if 'guarded' in additions:patches.append(bridge/'turnip-guarded-descriptors.patch')
    if 'push' in additions:
        patches.append(bridge/'turnip-push-storage.patch')
        names.append('tu_darwin_push_stats')
    return patches,names

def aspect_driver(additions):
    patches,names=aspect_inputs(additions)
    driver=turnip_component(patches)
    exports=subprocess.check_output(['nm','-gU',driver[0]],text=True)
    for name in names:
        if ' T _'+name+'\n' not in exports:raise ValueError(name)
    return driver

def configure(mode):
    if mode=='slotmask':
        additions,patches=configure('offset')
        rust_bridge.patches.append(bridge/'translator-slotmask.patch')
        return [*additions,mode],patches
    if mode=='unsafeoff':
        additions,patches=configure('offset')
        rust_bridge.patches.append(bridge/'translator-unsafeoff.patch')
        return [*additions,mode],patches
    if mode=='fp16':
        additions,patches=configure('offset')
        rust_bridge.patches.append(bridge/'translator-a650-fp16.patch')
        rust_bridge.patches.append(bridge/'translator-a650-fp16-runtime.patch')
        return [*additions,mode],patches
    if mode=='batch1':
        additions,patches=configure('offset')
        rust_bridge.patches.append(bridge/'translator-batch1.patch')
        return [*additions,mode],[*patches,bridge/'metal-render-batch1.patch']
    if mode=='gpuv1':
        additions,patches=configure('offset')
        rust_bridge.patches.append(bridge/'translator-gpu-v1.patch')
        return [*additions,mode],patches
    if mode=='cpuv2':
        additions,patches=configure('gpuv1')
        rust_bridge.patches.append(bridge/'translator-cpuv2.patch')
        return [*additions,mode],[*patches,bridge/'metal-render-cpu-v2.patch']
    if mode=='gpuv2':
        additions,patches=configure('cpuv2')
        rust_bridge.patches.append(bridge/'translator-gpu-v2.patch')
        return [*additions,mode],patches
    if mode=='gpuv3':
        additions,patches=configure('cpuv2')
        rust_bridge.patches.append(bridge/'translator-gpu-v3.patch')
        return [*additions,mode],patches
    if mode=='gpuv4':
        additions,patches=configure('cpuv2')
        rust_bridge.patches.append(bridge/'translator-gpu-v4.patch')
        return [*additions,mode],patches
    if mode=='cpuv3':
        additions,patches=configure('gpuv1')
        rust_bridge.patches.append(bridge/'translator-cpuv2.patch')
        rust_bridge.patches.append(bridge/'translator-cpuv3.patch')
        return [*additions,mode],[*patches,bridge/'metal-render-cpu-v3.patch']
    if mode in ('offset','nohoist','indexfast','noubo','passpack','sparse','emplace','mrt','blankcache','tablecell'):
        parent={'offset':'reuse','emplace':'passpack','mrt':'emplace','blankcache':'mrt','tablecell':'sparse'}.get(mode,'offset')
        additions,patches=configure(parent)
        return [*additions,mode],[*patches,bridge/f'metal-render-{mode}.patch']
    stages=('bindings','routing','lanes','steady','progress','fragment','pages')
    stage={'heap':'progress','slices':'pages','sections':'pages','depthsync':'pages','preload':'pages','guarded':'pages','closed':'pages','preamble':'pages','push':'pages','hostmem':'pages','covered':'pages','waves':'pages','reuse':'pages'}.get(mode,mode)
    additions={'sweep':['sweep'],'samples':['sweep','samples'],'aspect':['aspect'],
               'flow':['aspect','flow'],'tiled':['aspect','flow','tiled','worker'],
               'counts':['aspect','flow','tiled','worker','work','cursor'],
               'atcall':['aspect','flow','tiled','worker','work','cursor','atcall'],
               'ordered':['aspect','flow','tiled','worker','work','cursor','atcall','ordered'],
               'depth':['aspect','flow','tiled','worker','work','cursor','atcall','ordered','depth']}['depth' if stage in stages else stage]
    names=['frame-profile','metal-turn-plane','metal-game-metrics','metal-app-frames','metal-layer-light',
           'metal-display-pass','metal-encoding','metal-yuanshen-profile']+['metal-door-'+n for n in additions]
    patches=[bridge/(n+'.patch') for n in names]
    if mode=='samples':rust_bridge.patches.append(bridge/'translator-door-samples.patch')
    if 'aspect' in additions:rust_bridge.patches.append(bridge/'translator-aspect-copy.patch')
    if 'tiled' in additions:rust_bridge.patches.append(bridge/'translator-tiled-targets.patch')
    if 'ordered' in additions:rust_bridge.patches.append(bridge/'translator-ordered-inputs.patch')
    if 'depth' in additions:rust_bridge.patches.append(bridge/'translator-encoder-parts.patch')
    if stage in stages:additions.extend(stages[:stages.index(stage)+1])
    if mode!=stage:additions.append(mode)
    if mode in ('waves','reuse'):additions.append('covered')
    if 'covered' in additions:additions.append('hostmem')
    if 'hostmem' in additions:additions.extend(['push','heap'])
    if 'push' in additions:additions.append('preamble')
    if 'preamble' in additions:additions.append('closed')
    if 'closed' in additions:additions.append('guarded')
    if 'guarded' in additions:additions.extend(['depthsync','preload'])
    if 'depthsync' in additions or 'preload' in additions:additions.append('sections')
    if 'sections' in additions:additions.append('slices')
    if 'routing' in additions:
        patches.append(bridge/'metal-door-routing.patch')
        rust_bridge.patches.append(bridge/'translator-encode-meter.patch')
    if 'lanes' in additions:
        patches.append(bridge/'metal-door-lanes.patch')
        rust_bridge.patches.append(bridge/'translator-encode-cache.patch')
    if 'steady' in additions:
        patches.append(bridge/'metal-door-trim.patch')
        rust_bridge.patches.append(bridge/'translator-encode-trim.patch')
    if 'progress' in additions:patches.append(bridge/'metal-door-progress.patch')
    if 'fragment' in additions:patches.append(bridge/'metal-door-fragment.patch')
    if 'pages' in additions:patches.append(bridge/'metal-door-pages.patch')
    if 'slices' in additions:patches.append(bridge/'metal-door-slices.patch')
    if 'sections' in additions:
        rust_bridge.patches.append(bridge/'translator-render-costs.patch')
        patches.append(bridge/'metal-render-costs.patch')
    if 'depthsync' in additions:patches.append(bridge/'metal-door-code.patch')
    if 'closed' in additions:patches.append(bridge/'metal-closed-queries.patch')
    if 'preamble' in additions:patches.append(bridge/'metal-door-preamble.patch')
    if 'push' in additions:patches.append(bridge/'metal-push-storage.patch')
    if 'heap' in additions:rust_bridge.patches.append(bridge/'translator-encode-heap.patch')
    if 'hostmem' in additions:
        rust_bridge.patches.append(bridge/'translator-vulkan-host.patch')
        patches.append(bridge/'metal-vulkan-host.patch')
    if 'covered' in additions:
        rust_bridge.patches.append(bridge/'translator-inline-color.patch')
        patches.append(bridge/'metal-inline-color.patch')
    if 'waves' in additions:patches.append(bridge/'metal-door-waves.patch')
    if 'reuse' in additions:patches.append(bridge/'metal-render-reuse.patch')
    return additions,patches

def build(mode,output):
    additions,patches=configure(mode)
    if output.exists():raise FileExistsError(output)
    rust=rust_component()
    driver=aspect_driver(additions) if 'aspect' in additions else turnip_component([])
    with reserve(512):
        output.mkdir(exist_ok=False)
        return metal_bundle.build(output,drawable_store=True,vulkan=driver,rust=rust,extra_patches=patches)

def remote_component(stage):
    spec,result=remote_rust.build()
    key=remote_rust.identity(spec)
    if result['key']!=key or not 0<result['bytes']<=75<<20:raise ValueError('archive')
    folder=remote_rust.remote/('elish-rust-'+key[:16])
    archive=stage/rust_bridge.library
    raw=subprocess.check_output([root/'scripts/elish-ssh.sh','wsl-run',f'base64 -w0 {folder}/{archive.name}.gz'])
    data=base64.b64decode(raw,validate=True)
    if hashlib.sha256(data).hexdigest()!=result['gzip_sha256']:raise ValueError('cross archive')
    contents=gzip.decompress(data)
    if len(contents)!=result['bytes'] or hashlib.sha256(contents).hexdigest()!=result['sha256']:raise ValueError('archive bytes')
    archive.write_bytes(contents)
    remote_rust.checked(archive,result['sha256'])
    symbols=subprocess.check_output(['/opt/homebrew/opt/llvm/bin/llvm-nm','-u',archive],text=True)
    if '_nmb_turn_plane_region' not in symbols.split() or key[:32].encode() not in contents:raise ValueError('cross runtime')
    cache=rust_bridge.work/('rust-'+key[:16])
    if cache.resolve()!=cache:raise ValueError(cache)
    cache.mkdir(exist_ok=True)
    sources=cache/'sources.json'
    receipt=cache/'result.json'
    for path,record in [(sources,spec),(receipt,result)]:
        if not path.exists():
            with path.open('x') as output:output.write(json.dumps(record,sort_keys=True)+'\n')
        if path.resolve()!=path or json.loads(path.read_bytes())!=record:raise ValueError(path)
    return (archive,key,[root/k for k in spec['inputs']]+[sources]),receipt

def build_cross(mode,output,reference):
    additions,patches=configure(mode)
    if output.exists() or output.resolve()!=output or not output.is_relative_to(turnip.work):raise ValueError(output)
    driver=aspect_driver(additions)
    with remote_rust.reservation(196),tempfile.TemporaryDirectory(dir=turnip.work) as tmp:
        stage=Path(tmp)
        rust,receipt=remote_component(stage)
        result=metal_bundle.build(stage,drawable_store=True,vulkan=driver,rust=rust,
                                  extra_patches=patches,remote_receipt=receipt)
        built=stage/'readback'
        bundle=built/metal_bundle.original.name
        base=reference/'readback'/bundle.name
        base_files=json.loads((reference/'readback/build.json').read_bytes())['files']
        for name,sha in base_files.items():remote_rust.checked(base/name,sha)
        if result['files'].keys()!=base_files.keys():raise ValueError('bundle inventory')
        small=stage/'compact/readback'
        small.mkdir(parents=True)
        patches={}
        for name,sha in result['files'].items():
            if base_files[name]==sha:continue
            delta=subprocess.check_output(['zstd','-q','-7','--patch-from='+str(base/name),'-c',bundle/name])
            restored=subprocess.check_output(['zstd','-q','-d','--patch-from='+str(base/name),'-c'],input=delta)
            if hashlib.sha256(restored).hexdigest()!=sha:raise ValueError(name)
            patches[name]=delta
        size=sum(map(len,patches.values()))
        if size>16<<20:raise ValueError(size)
        for name,delta in patches.items():
            dest=small/(name+'.zst')
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes(delta)
            remote_rust.checked(dest,hashlib.sha256(delta).hexdigest())
        result['delta']=dict(base=str(reference.relative_to(root)),base_files=base_files,
            patches={name:hashlib.sha256(data).hexdigest() for name,data in patches.items()})
        (small/'build.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
        small.parent.rename(output)
        print('signed bundle delta',size,flush=True)
        return result

def expand(profile,work):
    report=json.loads((profile/'readback/build.json').read_bytes())
    patch=report['delta']
    original=root/patch['base']/'readback'/metal_bundle.original.name
    bundle=work/original.name
    bundle.mkdir()
    for name,sha in report['files'].items():
        source=original/name
        remote_rust.checked(source,patch['base_files'][name])
        path=bundle/name
        path.parent.mkdir(parents=True,exist_ok=True)
        if name in patch['patches']:
            delta=profile/'readback'/(name+'.zst')
            remote_rust.checked(delta,patch['patches'][name])
            with path.open('xb') as output:
                subprocess.run(['zstd','-q','-d','--patch-from='+str(source),'-c',delta],stdout=output,check=True)
        else:shutil.copyfile(source,path)
        path.chmod(source.stat().st_mode&0o777)
        remote_rust.checked(path,sha)
    for path in (bundle,bundle/turnip.name):subprocess.run(['codesign','--verify','--strict',path],check=True)
    return bundle

if __name__=='__main__':
    mode,destination,*reference=sys.argv[1:]
    os.environ['TMPDIR']=str(turnip.work)
    if reference:
        base,=reference
        receipt=build_cross(mode,turnip.work/destination,turnip.work/base)
    else:receipt=build(mode,turnip.work/destination)
    print(receipt['files']['NativeAdrenoMetal'],receipt['files'][turnip.name])

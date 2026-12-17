from pathlib import Path
import hashlib
import json
import os
import runpy
import subprocess
import sys

import metal_bundle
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

def aspect_driver(additions):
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
    driver=turnip_component(patches)
    exports=subprocess.check_output(['nm','-gU',driver[0]],text=True)
    for name in names:
        if ' T _'+name+'\n' not in exports:raise ValueError(name)
    return driver

def build(mode,output):
    additions={'sweep':['sweep'],'samples':['sweep','samples'],'aspect':['aspect'],
               'flow':['aspect','flow'],'tiled':['aspect','flow','tiled','worker'],
               'counts':['aspect','flow','tiled','worker','work','cursor'],
               'atcall':['aspect','flow','tiled','worker','work','cursor','atcall'],
               'ordered':['aspect','flow','tiled','worker','work','cursor','atcall','ordered'],
               'depth':['aspect','flow','tiled','worker','work','cursor','atcall','ordered','depth']}[mode]
    names=['frame-profile','metal-turn-plane','metal-game-metrics','metal-app-frames','metal-layer-light',
           'metal-display-pass','metal-encoding','metal-yuanshen-profile']+['metal-door-'+n for n in additions]
    patches=[bridge/(n+'.patch') for n in names]
    if mode=='samples':rust_bridge.patches.append(bridge/'translator-door-samples.patch')
    if 'aspect' in additions:rust_bridge.patches.append(bridge/'translator-aspect-copy.patch')
    if 'tiled' in additions:rust_bridge.patches.append(bridge/'translator-tiled-targets.patch')
    if output.exists():raise FileExistsError(output)
    rust=rust_component()
    driver=aspect_driver(additions) if 'aspect' in additions else turnip_component([])
    with reserve(512):
        output.mkdir(exist_ok=False)
        return metal_bundle.build(output,drawable_store=True,vulkan=driver,rust=rust,extra_patches=patches)

if __name__=='__main__':
    mode,destination=sys.argv[1:]
    os.environ['TMPDIR']=str(turnip.work)
    receipt=build(mode,turnip.work/destination)
    print(receipt['files']['NativeAdrenoMetal'],receipt['files'][turnip.name])

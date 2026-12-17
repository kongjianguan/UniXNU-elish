from pathlib import Path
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

def aspect_driver(additions):
    patches=[bridge/'turnip-aspect-copy.patch']
    names=['tu_darwin_copy_aspect','tu_darwin_pass_tiles']
    if 'tiled' in additions:
        patches.append(bridge/'turnip-pass-clocks.patch')
        names.append('tu_darwin_pass_stats')
    if 'work' in additions:
        patches.append(bridge/'turnip-pass-work.patch')
        names.append('tu_darwin_pass_work')
    driver=turnip.turnip(patches)
    exports=subprocess.check_output(['nm','-gU',driver[0]],text=True)
    for name in names:
        if ' T _'+name+'\n' not in exports:raise ValueError(name)
    return driver

def build(mode,output):
    additions={'sweep':['sweep'],'samples':['sweep','samples'],'aspect':['aspect'],
               'flow':['aspect','flow'],'tiled':['aspect','flow','tiled','worker'],
               'counts':['aspect','flow','tiled','worker','work','cursor'],
               'atcall':['aspect','flow','tiled','worker','work','cursor','atcall']}[mode]
    names=['frame-profile','metal-turn-plane','metal-game-metrics','metal-app-frames','metal-layer-light',
           'metal-display-pass','metal-encoding','metal-yuanshen-profile']+['metal-door-'+n for n in additions]
    patches=[bridge/(n+'.patch') for n in names]
    if mode=='samples':rust_bridge.patches.append(bridge/'translator-door-samples.patch')
    if 'aspect' in additions:rust_bridge.patches.append(bridge/'translator-aspect-copy.patch')
    if 'tiled' in additions:rust_bridge.patches.append(bridge/'translator-tiled-targets.patch')
    if output.exists():raise FileExistsError(output)
    with reserve(1792):
        rust=rust_bridge.rust_bridge()
    with reserve(896):
        driver=aspect_driver(additions) if 'aspect' in additions else turnip.turnip()
    with reserve(512):
        output.mkdir(exist_ok=False)
        return metal_bundle.build(output,drawable_store=True,vulkan=driver,rust=rust,extra_patches=patches)

if __name__=='__main__':
    mode,destination=sys.argv[1:]
    os.environ['TMPDIR']=str(turnip.work)
    receipt=build(mode,turnip.work/destination)
    print(receipt['files']['NativeAdrenoMetal'],receipt['files'][turnip.name])

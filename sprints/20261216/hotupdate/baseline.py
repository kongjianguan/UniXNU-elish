import argparse,json,runpy,sys,subprocess,tomllib
from pathlib import Path
folder=Path(__file__).resolve().parent
root=folder.parents[2]
sys.path[:0]=[str(root/'scripts'),str(root/'scripts/elish-hotupdate')]
import common
from capture import verify_manifest
pack=runpy.run_path(str(root/'scripts/elish-cache-pack.py'))
reader=runpy.run_path(str(root/'scripts/wsl/pack-appsync.py'))
daily=runpy.run_path(str(root/'.local/dag-bangdream/passlog-pack/pack-b2-daily-addon.py'))
images=root/'.local/images'
reference=images/'p2-v11/p2-v11-debug-hil.img'
source=images/'gfx-budget03/gfx-budget03-debug-hil.img'
meta=pack['manifest']('gfx-budget03')
kernel=pack['KERNEL']
trust=kernel+'.trustcache'
addon=kernel+'.gpuaddon'
config='EFI/UniXNU/unixnu.toml'
read=pack['read']
digest=common.sha256_file
check=pack['require']
def git(folder,*args):
    return subprocess.check_output(['git','-C',folder,*args],text=True).strip()
def payload(path,expected):
    info=pack['boot'](path)
    offset=info['sections']['ramdisk']['offset']
    with pack['PyFatFS'](str(path),offset=offset,read_only=True) as fs:
        items={name.lstrip('/'):fs.readbytes(name) for name in fs.walk.files()}
    check({name:common.sha256_bytes(data) for name,data in items.items()}==expected,'镜像内容变化')
    return items
def verify(control):
    check(git(control,'rev-parse','HEAD')=='64fa79f9a0ca8444a693c4ba390cc71b69563bde' and
          not git(control,'status','--porcelain'),'基线源码工作树变化')
    check(digest(source)==meta['image_sha256']=='a7052e2c6db696bfa36e0cb398be02fc72de96c3f9ff1a77f9172fcafe557493','基础镜像')
    check(digest(reference)==meta['baseline_sha256']=='ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42','参考镜像')
    for path,sha in meta['inputs'].items():
        check(digest((root if path.startswith('.local/') else control)/path)==sha,path)
    receipt=read(source.parent/'build-receipt.json')
    check(receipt['recipe_sha256']==digest(source.parent/'release-recipe.toml') and
          receipt['image_sha256']==digest(source),'构建凭据')
    result=pack['INVARIANTS']['verify_release_invariants'](source.parent/'release-recipe.toml',candidate_path=source,
            baseline_path=reference,patch_roots=[control],stage1_report_path=source.parent/'report.json',
            provenance_path=source.parent/'build-receipt.json')
    check(not result['blocks'],str(result.get('block_details')))
    base=payload(reference,meta['before'])
    candidate=payload(source,meta['payload'])
    config_doc=tomllib.loads(candidate[config].decode())
    check(config_doc==meta['boot_configuration'] and config_doc['entry'][0]['args'].split()==meta['args'] and
          'elish-gui-probe-seconds=300' in meta['args'] and 'elish-usb-log=1' in meta['args'] and
          b'[elish-boot] wdt early arm' in candidate[kernel],'看门狗')
    check(candidate[kernel+'.adt']==base[kernel+'.adt'] and
          common.sha256_bytes(candidate[kernel])==digest(images/'perf-k47/kernel.macho'),'内核与设备树')
    first=reader['parse_trust'](base[trust])
    final=reader['parse_trust'](candidate[trust])
    check(first==final[:-2] and daily['trust_module_hashes'](final[-2])=={meta['audio_hal']['cdhash']},'信任模块')
    entries=reader['parse_addon'](candidate[addon])
    files={row['name']:row['body'] for row in entries}
    old=meta['monitor']
    debug=daily['executable_cdhash'](files['bin/adrenoprobed'],expected_shift=12)
    ids={debug,old['app_cdhash'],old['daemon_cdhash'],old['cache_cdhash'],meta['cdhash'],meta['turnip_cdhash'],meta['forecast_cdhash']}
    check(len(entries)==len(files)==meta['addon_files'] and daily['trust_module_hashes'](final[-1])==ids,'原签名组件')
    mac=read(folder/'macOS.json')
    policy=common.load_policy()
    app=common.component_policy(policy,'elish-performance-app')
    original=mac['phases'][0]
    binary=files['apps/ElishPerformance.app/ElishPerformance']
    check(daily['executable_cdhash'](binary,expected_shift=12)==original['cdhash']==old['app_cdhash'] and
          common.sha256_bytes(binary)==original['sha256'],'内置应用身份')
    check(all(files['apps/'+row['path']]==(root/'.local/scene-app'/row['path']).read_bytes()
              for row in app['files']),'内置应用文件')
    signed=verify_manifest(folder,mac['package'],policy)
    new=signed['code_objects'][0]['cdhash']
    check(not any(new in daily['trust_module_hashes'](m) for m in final),'基线意外包含更新版')
    return dict(image=source.name,image_sha256=meta['image_sha256'],reference_sha256=meta['baseline_sha256'],
                source_commit=git(control,'rev-parse','HEAD'),kernel_sha256=digest(images/'perf-k47/kernel.macho'),
                inputs=len(meta['inputs']),addon_files=len(entries),trust_modules=len(final),
                verified_patches=result['verified_patch_count'],invariants=result['summary'],
                watchdog_seconds=300,app_cdhash=original['cdhash'],candidate_cdhash=new,candidate_pretrusted=False)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source_tree',type=Path)
    print(json.dumps(verify(parser.parse_args().source_tree),indent=2))

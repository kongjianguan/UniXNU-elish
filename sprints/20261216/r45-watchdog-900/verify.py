from pathlib import Path
import json
import runpy
import sys
import tempfile
import tomllib

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'scripts'))
from wsl import elish_watchdog as w

local=root/'.local'
pack=runpy.run_path(str(root/'scripts/elish-cache-pack.py'))
live=runpy.run_path(str(root/'scripts/elish-live-test.py'))
read=live['read_json']
require=live['require']
digest=live['digest']
source=local/'r45-watchdog-fail-closed/.local/r45-delivery'
proof=source/'revision-diagnostics/preflight-debug-hil/report.json'
baseline=local/'dag-bangdream/images/usb-edb25-188m-boot-watchdog-debug-hil.img'


def payload(path):
    offset=pack['boot'](path)['sections']['ramdisk']['offset']
    with pack['PyFatFS'](str(path),offset=offset,read_only=True) as fs:
        return fs.readbytes('/EFI/UniXNU/unixnu.toml'),fs.readbytes('/'+pack['KERNEL'])


def verify():
    require(digest(root/w.PATCH)==w.PATCH_SHA,'R45 补丁摘要')
    manifest=read(local/'images/door-k01/door-k01.manifest.json')
    require(digest(baseline)==manifest['baseline_sha256']=='643ad5d9c60c56f321157fc62b9119347647acddc939a7792fd91c5ecf7de250','当前基础镜像')
    require(read(proof)['baseline']['image_sha256']=='72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f','R45 归档基线')
    target=read(proof)['target']
    image=proof.parents[1]/target['image']
    require(digest(image)==target['image_sha256']=='04fa713ac3668e893d16bc873ff346448492947f60e23127c0b5dbaf23054b07','R45 归档')
    cfg,data=payload(image)
    w.check_args(tomllib.loads(cfg.decode())['entry'][0]['args'].split())
    require(pack['sha256'](data).hexdigest()==target['artifacts']['Payloads/kernel.macho'],'归档内核')
    require(all(m.encode() in data for m in w.R45_MARKERS),'归档配方')
    require(b'[elish-boot] wdt early arm' not in data,'归档早期看门狗基线')
    del data
    initial,data=payload(baseline)
    require(w.PROFILE.encode() not in data,'旧内核不能选择 R45')
    del data
    with tempfile.TemporaryDirectory(dir=local) as folder:
        file=Path(folder)/'unixnu.toml'
        file.write_bytes(initial)
        flags=w.configure(file,'')
        require(flags==tomllib.loads(file.read_text())['entry'][0]['args'],'启动参数读回')
        w.check_args(flags.split())
    plan=live['Plan'](root)
    plan.synchronized()
    suites=plan.data['test_suites']
    require(all(row['max_seconds']==w.SECONDS for row in suites),'测试包窗口')
    excluded={}
    for tag in ('door-canvas05','door-sysmem07'):
        info=live['inspect_image'](root,local/f'images/{tag}/{tag}-debug-hil.img',False)
        reason=live['window_problem'](plan.describe('upstream'),plan.nodes['P0-UPSTREAM-GFX'],info)
        require('900' in reason,'旧原神镜像未被拦截')
        excluded[tag]=info['watchdog_seconds']
    truncated=[]
    for name in ('r45-diag-900-20261210t0521z/final-capture','r45-gui-20261210t0908z-evidence'):
        text=(source/name/'usb-live.log').read_text(errors='replace')
        w.check_serial(text,finished=False)
        try:w.check_serial(text)
        except ValueError:truncated.append(name)
    require(len(truncated)==2,'提前中断的串口记录被误判为正常结束')
    return dict(suites=len(suites),seconds=w.SECONDS,boot_bytes=len(flags.encode('ascii')),
                recipe_image=digest(image),excluded=excluded,incomplete=truncated)


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))

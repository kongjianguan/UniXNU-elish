import os,runpy,subprocess,sys,tomllib
from datetime import datetime,timezone
from pathlib import Path

sys.path[:0]=[str(Path.cwd()/'drivers/AdrenoMetal/bridge'),str(Path.cwd()/'sprints/20261217/door-profile')]
import compact as artifact
root=Path.cwd()
sys.path.insert(0,str(root/'scripts/elish-hil'))
import run
from device import ROOT,LOCAL,RUNS,live,digest,read,save,require,exclusive,board_lock

spec=read(LOCAL/'gfx-work/yuanshen/reuse-src.json')
tree=Path(spec['tree'])
tag='door-73reuse'
base=LOCAL/'images'/tag
ipa,=(Path.home()/'Downloads/yuanshen_7.3.0.ipa').glob('*.ipa')
package=read(LOCAL/'gfx-work/yuanshen/inspection73.json')
manifest=read(base/(tag+'.manifest.json'))
candidate=base/Path(manifest['image']).name
baseline=LOCAL/'images/p2-v11'/Path(manifest['baseline']).name
commit=read(base/'build-receipt.json')['commit']
disk=runpy.run_path('scripts/elish-hotupdate/common.py')['disk_reservation']
name=sys.argv[1]
require(live['RUN_ID'].fullmatch(name),'无效测试名称')
out=base/name
folder=RUNS/name
plan=live['Plan'](root)
node=plan.nodes['P0-UPSTREAM-GFX']

def prerequisites():
    require(not any(job['state'] in ('ready','running','pending','checking') for job in run.jobs()),'有其他任务')
    require(run.git(tree,'rev-parse','HEAD')==commit and not run.git(tree,'status','--porcelain'),'工作树变化')
    require(run.git(root,'merge-base',commit,'HEAD')==commit==spec['commit'] and spec['base']==run.git(tree,'rev-parse','HEAD^'),'提交不属于本地历史')
    plan.synchronized()
    suite=plan.describe(node['suite'])
    require(node['id'] in suite['ready'],'测试依赖不满足')
    info=live['inspect_image'](root,candidate,False)
    require(info['watchdog_seconds']==900 and not live['window_problem'](suite,node,info),'看门狗时长')
    pre=read(LOCAL/'gfx-work'/(name+'-preflight.json'))
    require(pre['go'] and not pre['missing'] and pre['image']==info,'设备预检')
    require(package['entries']==870 and package['bundle']['CFBundleVersion']=='1277' and ipa.stat().st_size==package['size'] and digest(ipa)==package['sha256'],'原包变化')
    require(not folder.exists(),'真机取证目录已存在')
    return info

def ready(info):
    gate=read(out/'pregate.json')
    session=read(root/'sprints/20261217'/('live-upstream-'+name)/'session.json')
    require(session['plan_sha256']==plan.sha256 and session['image']==info and session['commit']==commit and node['id'] in session['ready'],'测试会话变化')
    live['check_gate'](node,session,gate)
    count=len(tomllib.loads((base/'release-recipe.toml').read_text())['patches']['closed_inventory'])
    require(count==198,'补丁清单')
    require(gate['tier']=='tier_2' and gate['phase']=='pre_review' and gate['closed_inventory_count']==count,'二级门禁未通过')
    require(read(out/'inputs.json')==dict(image=info,plan=plan.sha256,ipa=package['sha256'],commit=commit),'输入变化')
    live['stage3']()['check_status_time'](read(out/'status.json'),600)
    print('pregate',gate['status'],gate['verified_patch_count'],gate['stage3_status'],flush=True)

def prepare():
    with disk(181) as quota,artifact.stage(candidate):
        pre=LOCAL/'gfx-work'/(name+'-preflight.json')
        with pre.open('xb') as output:
            subprocess.run([sys.executable,'-B','scripts/elish-live-test.py','preflight','upstream','--img',candidate,
                '--json'],stdout=output,check=True)
        print(quota['quotas']['mac'],flush=True)
        info=prerequisites()
        recipe=base/'release-recipe.toml'
        for entry in tomllib.loads(recipe.read_text())['input'].values():
            path=Path(entry['path'])
            source=(root if path.parts[0]=='.local' else tree)/path
            require(source.is_file() and digest(source)==entry['sha256'],str(path))
        out.mkdir(exist_ok=False)
        save(out/'inputs.json',dict(image=info,plan=plan.sha256,ipa=package['sha256'],commit=commit))
        status=out/'status.json'
        with status.open('xb') as output:
            subprocess.run(['scripts/elish-status.sh','--json'],stdout=output,check=True)
        subprocess.run(['scripts/elish-status.sh','--gate','--require-clean-hil','--from-json',status],check=True)
        args=[sys.executable,'-B',tree/'scripts/elish-pregate.py','--repo-root',tree,'--tier','tier_2','--phase','pre_review',
              '--status-json',status,'--diff-base',run.git(tree,'rev-parse',commit+'^'),'--patch-root',root,
              '--candidate',candidate,'--baseline',baseline,'--recipe',recipe,'--provenance',base/'build-receipt.json',
              '--stage1-report',base/'report.json','--out',out/'pregate.json']
        with (out/'gate.log').open('x') as log:
            subprocess.run(args,cwd=tree,stdout=log,stderr=subprocess.STDOUT,check=True)
        require(read(out/'pregate.json')['status']=='PASS','检查失败')
        relative=candidate.relative_to(root)
        (tree/relative).parent.mkdir(parents=True,exist_ok=True)
        for file in (candidate,base/'report.json',base/(tag+'.manifest.json')):
            match=tree/file.relative_to(root)
            if not match.exists():os.link(file,match)
            require(match.samefile(file) and digest(match)==digest(file),'镜像副本变化')
        record=Path('sprints/20261217')/('live-upstream-'+name)
        require(not (root/record).exists(),'实测记录已存在')
        py=str(LOCAL/'elish-display/sprint-20261130/hil-run10/audit-tools/python')
        subprocess.run([sys.executable,'-B','scripts/elish-live-test.py','scaffold','upstream','--img',relative,'--run-id',name,'--date','20261217','--json'],env=dict(os.environ,PYTHONPATH=py),cwd=tree,check=True,stdout=subprocess.PIPE)
        (tree/record).rename(root/record)
        ready(info)
        link=tree/relative
        require(link.samefile(candidate),'临时启动文件身份变化')
        link.unlink()

if __name__=='__main__':prepare()

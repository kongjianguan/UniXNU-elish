import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time
import traceback

from device import ROOT,LOCAL,IMAGES,RUNS,WINDOWS,Device,append,board_lock,digest,exclusive,live,metrics,read,require,save
from scenarios import SCENARIOS,execute,analyze

WORK=LOCAL/'hil-queue'
TREE=WORK/'source'
BASE='f8460f9'
GIT=['env','DEVELOPER_DIR=/Library/Developer/CommandLineTools','git']
PY=[sys.executable,'-B']


def git(repo,*args):
    return subprocess.check_output([*GIT,'-C',repo,*args],text=True).strip()


def enqueue(args):
    require(args.seconds==live['elish_watchdog'].SECONDS,'真机队列仅接受 R45 的 900 秒镜像')
    if args.door_trace:
        require(WINDOWS and ROOT.is_relative_to('/mnt/c') and args.tasks==['yuanshen-door'] and not args.commit,
                '图形日志仅用于本机 Windows 当前提交的原神独占场次')
    if 'yuanshen-door' in args.tasks:
        require(args.tasks==['yuanshen-door'] and not args.early and not args.ipa,
                '原神独占 900 秒窗口，使用系统内已安装的版本并等待看门狗返回')
    require(live['RUN_ID'].fullmatch(args.name) and re.fullmatch('gfx-[a-z0-9-]{1,41}',args.tag),'任务或镜像标签无效')
    require(not (RUNS/args.name).exists(),'任务已经执行')
    require(len(args.tasks)==len(set(args.tasks)) and args.tasks,'任务为空或重复')
    if set(args.tasks)&{'install','install-staged'}:
        require(args.ipa and args.ipa.is_file() and args.ipa.suffix.lower()=='.ipa','需要指定 --ipa 安装包')
        require(not {'install','install-staged'}<=set(args.tasks),'请选择一种安装方式')
        require(not args.kernel and not args.early,'系统内安装需要现有系统并等待看门狗结束')
    if 'package-digest' in args.tasks:
        require(re.fullmatch('[0-9a-f]{64}',args.package_digest or ''),'需要提供安装包原始 SHA-256')
    if 'boot' in args.tasks:require(args.tasks[0]=='boot' and not args.early,'启动验收必须优先执行并自动结束')
    for task in args.tasks:
        _,script=SCENARIOS[task]
        if script:require(script.is_file(),f'缺少 {script.name}')
        if task in ('portrait','landscape'):require(args.name.endswith('-p2-'+task),'桌面任务名须包含方向')
    require(len(set(args.tasks)&{'portrait','landscape','game'})<=1,'一次启动只允许一个全程性能录制')
    commit=git(ROOT,'rev-parse','HEAD')
    if args.commit:
        require(not args.kernel and re.fullmatch('[0-9a-f]{40}',args.commit),'历史对照须指定完整提交和已构建镜像')
        require(git(ROOT,'merge-base',args.commit,commit)==args.commit,'对照提交不属于当前历史')
        commit=args.commit
    job=dict(tag=args.tag,name=args.name,tasks=args.tasks,priority=args.priority,early=args.early,
             submitted=time.time_ns(),state='pending',commit=commit,
             build=args.kernel,seconds=args.seconds,door_trace=args.door_trace,ipa=str(args.ipa.resolve()) if args.ipa else None,
             ipa_sha256=digest(args.ipa) if args.ipa else None,package_digest=args.package_digest)
    with exclusive(WORK/'submit.lock'):
        path=WORK/(args.name+'.json')
        require(not path.exists(),'任务名已使用')
        save(path,job)
    print(args.name,job['state'],job['commit'])


def update(job,state,**fields):
    job.update(fields,state=state,changed_ns=time.time_ns())
    save(WORK/(job['name']+'.json'),job)
    print(job['name'],state,fields.get('problem',''),flush=True)


def jobs():
    return sorted([read(p) for p in WORK.glob('*.json')],key=lambda j:(j['priority'],j['submitted']))


def validate_inputs(doc):
    for name,expected in doc['inputs'].items():
        base=ROOT if name.startswith('.local/') else TREE
        path=base/name
        require(path.resolve().is_relative_to(base) and digest(path)==expected,'构建输入已变化 '+name)


def prepare(job):
    tag=job['tag']
    base=IMAGES/tag
    out=base/job['name']
    started=time.monotonic()
    update(job,'checking')
    require(git(ROOT,'merge-base','HEAD',job['commit'])==job['commit'],'提交不属于当前历史')
    if job['build']:require(git(ROOT,'rev-parse','HEAD')==job['commit'],'构建源码已变化，需要重新核验')
    reserve=runpy.run_path(str(ROOT/'scripts/elish-hotupdate/common.py'))['disk_reservation']
    with reserve(192):
        if not TREE.exists():
            git(ROOT,'worktree','add','--detach',str(TREE),job['commit'])
        require(Path(git(TREE,'rev-parse','--show-toplevel'))==TREE and git(TREE,'rev-parse','--abbrev-ref','HEAD')=='HEAD',
                '核验工作树未隔离')
        require(not git(TREE,'status','--porcelain'),'核验工作树已有改动')
        if git(TREE,'rev-parse','HEAD')!=job['commit']:
            git(TREE,'merge','--ff-only',job['commit'])
    require(git(TREE,'rev-parse','HEAD')==job['commit'],'核验工作树提交不符')
    if job['build']:
        args=['bash','drivers/AdrenoMetal/bridge/build-display.sh','--tag',tag,'--kernel-tag',job['build'],
              '--watchdog-seconds',str(job['seconds'])]
        if job['ipa']:args.extend(['--game-ipa',job['ipa']])
        with (WORK/(job['name']+'.build.log')).open('x') as log:
            subprocess.run(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    job['build_s']=round(time.monotonic()-started,3) if job['build'] else 0
    doc=read(base/(tag+'.manifest.json'))
    require(doc['tag']==tag and doc['image']==tag+'-debug-hil.img' and doc['watchdog_image_suffix'] is True,'看门狗镜像身份错误')
    image=base/doc['image']
    reference=IMAGES/'p2-v11'/doc['baseline']
    require(reference.name=='p2-v11-debug-hil.img' and doc['baseline_sha256']=='ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42','基础镜像不符')
    adt='EFI/UniXNU/Payloads/kernel.macho.adt'
    require(doc['payload'][adt]==doc['before'][adt]=='2f75020c0ddabd9d3ddad9432c50a91ee2897a5d212474cf34fef0315d6be49b','设备树已变化')
    require(doc['kernel_sha256']==digest(IMAGES/doc['kernel_tag']/'kernel.macho'),'内核身份不符')
    validate_inputs(doc)
    info=live['inspect_image'](ROOT,image,False)
    require(info['watchdog_seconds']==job['seconds'],'镜像看门狗时长与排队任务不符')
    check=read(base/'report.json')
    require(check['touch_surface']=='kernel_and_userspace' and check['verdict']=='PASS' and all(check['target']['binary_markers'].values()),'镜像扫描未通过')
    plan=live['Plan'](ROOT)
    plan.synchronized()
    files={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve().parent / name
           for name in ('run.py','device.py','scenarios.py'))}
    if job.get('door_trace'):
        require(WINDOWS and ROOT.is_relative_to('/mnt/c') and job['tasks']==['yuanshen-door'] and not job['early'],
                '图形采集场次不符')
        for name in ('scripts/elish-hil/door_state.py','scripts/elish-hil/door-confirm.py'):
            files[name]=digest(ROOT/name)
    for task in job['tasks']:
        key,script=SCENARIOS[task]
        node=plan.nodes[key]
        suite=plan.describe(node['suite'])
        require(key in suite['ready'],key+' 依赖不满足')
        error=live['window_problem'](suite,node,info)
        require(not error,error)
        if script:files[str(script.relative_to(ROOT))]=digest(script)
    out.mkdir(exist_ok=False)
    save(out/'preflight.json',dict(image=info,plan=plan.sha256,tasks=job['tasks'],scripts=files))
    if WINDOWS:
        require(not job['early'] and all(plan.nodes[SCENARIOS[task][0]]['suite']=='upstream' for task in job['tasks']),
                '本机只支持等待看门狗自动恢复的 upstream 测试')
        test=[*PY,ROOT/'scripts/elish-live-test.py']
        with (out/'live-preflight.json').open('xb') as stream:
            subprocess.run([*test,'preflight','upstream','--img',image,'--json'],cwd=ROOT,stdout=stream,check=True)
        preflight=read(out/'live-preflight.json')
        require(preflight['go'] and not preflight['missing'] and preflight['image']==info and
                preflight['status']['fastboot_host']=='win' and git(ROOT,'rev-parse','HEAD')==job['commit'],
                'Windows 上游实测预检未通过')
        subprocess.run([*test,'scaffold','upstream','--run-id',job['name'],'--img',image,'--json'],cwd=ROOT,check=True)
    status=out/'status.json'
    with status.open('xb') as stream:subprocess.run(['scripts/elish-status.sh','--json'],stdout=stream,check=True)
    subprocess.run(['scripts/elish-status.sh','--gate','--require-clean-hil','--from-json',status],check=True)
    args=[*PY,TREE/'scripts/elish-pregate.py','--repo-root',TREE,'--tier','tier_2','--phase','pre_review',
          '--status-json',status,'--diff-base',git(TREE,'rev-parse',BASE),'--patch-root',ROOT,'--candidate',image,
          '--baseline',reference,'--recipe',base/'release-recipe.toml','--provenance',base/'build-receipt.json',
          '--stage1-report',base/'report.json','--out',out/'pregate.json']
    with (out/'gate.log').open('x') as log:subprocess.run(args,cwd=TREE,stdout=log,stderr=subprocess.STDOUT,check=True)
    gate=read(out/'pregate.json')
    session=dict(commit=job['commit'],image=info,attended_no_watchdog=False,created_at=datetime.now(timezone.utc).isoformat())
    for task in job['tasks']:
        live['check_gate'](plan.nodes[SCENARIOS[task][0]],session,gate)
    require(gate['tier']=='tier_2' and gate['phase']=='pre_review','临时启动门禁不符')
    update(job,'ready',sha256=info['sha256'],watchdog=info['watchdog_seconds'],gate_sha256=digest(out/'pregate.json'),
           check_s=round(time.monotonic()-started-job['build_s'],3),plan=plan.sha256,scripts=files)


def verify(job):
    base=IMAGES/job['tag']
    evidence=base/job['name']
    require(git(TREE,'rev-parse','HEAD')==job['commit'] and not git(TREE,'status','--porcelain'),'已检查的提交发生变化')
    require(digest(ROOT/'NEXT_DAG_PLAN.json')==job['plan'],'计划已修改')
    require(all(digest(ROOT/path)==value for path,value in job['scripts'].items()),'执行脚本发生变化')
    require(digest(evidence/'pregate.json')==job['gate_sha256'],'门禁回执变化')
    live['stage3']()['check_status_time'](read(evidence/'status.json'),600)
    image=base/(job['tag']+'-debug-hil.img')
    info=live['inspect_image'](ROOT,image,False)
    require(info==read(evidence/'preflight.json')['image'] and info['sha256']==job['sha256'],'预检后镜像证据变化')
    status,errors=live['probe']()
    require(not errors and status['fastboot_host']==('win' if WINDOWS else 'mac'),str(errors) or '设备未接入当前控制端')
    require(not (WINDOWS and job['early']),'Windows 采集必须等待看门狗到期')
    save(evidence/'before-boot.json',status)
    return image


def collect(job,image):
    folder=RUNS/job['name']
    device=Device(folder,job['watchdog'])
    errors=[]
    stages=[]
    with exclusive(board_lock):
        folder.mkdir(parents=True,exist_ok=False)
        update(job,'running',started_ns=time.time_ns())
        with device.usb:
            try:
                device.start(image,job['sha256'])
                require(device.usb.visible.wait(90),'显示首帧超时')
                device.request('ping')
                for task in job['tasks']:
                    require(not device.usb.problems,'串口记录硬件故障')
                    require(not device.usb.watchdog.is_set(),'看门狗已经到期')
                    start=time.monotonic_ns()
                    print(job['name'],task,flush=True)
                    result='failed'
                    try:
                        execute(device,task,job)
                        result='captured'
                    except (ValueError,RuntimeError) as error:
                        if task not in ('package-digest','inventory','gpu-reports','game-launch','weather',
                                        'hotupdate-status','hotupdate-inventory','app-store','store-product'):
                            raise
                        errors.append(f'{task} {error}')
                        (folder/(task+'-failure.log')).write_text(traceback.format_exc())
                        if not device.usb.problems and not device.usb.watchdog.is_set():
                            device.request('ping',timeout=5)
                    finally:
                        stages.append(dict(task=task,start_ns=start,end_ns=time.monotonic_ns(),result=result))
                        save(folder/'stages.json',stages)
                require(not device.usb.problems,'串口记录硬件故障')
            except Exception as error:
                errors.append(str(error))
                (folder/'failure.log').write_text(traceback.format_exc())
            finally:
                if 'boot_start_ns' in device.timing:
                    device.recover(job['early'] and not errors)
        require('returned_ns' in device.timing,'缺少设备归还凭据')
    active=round((device.timing['returned_ns']-device.timing['boot_start_ns'])/1e9,3)
    useful=round(sum(row['end_ns']-row['start_ns'] for row in stages)/1e9,3)
    update(job,'analyzing',active_s=active,test_s=useful,ended_ns=time.time_ns(),problems=errors,
           recovery='watchdog' if device.usb.watchdog.is_set() else 'returned',stages=stages)


def finish(job):
    folder=RUNS/job['name']
    start=time.monotonic()
    log=folder/'console.log'
    report=metrics['measure'](log,log.read_text(errors='replace'))
    save(folder/'metrics.json',report)
    issues=job['problems']+report['errors']+metrics['check_budgets'](report,['gpu_faults=0'])
    if not job['early'] and job['recovery']!='watchdog':issues.append('缺少看门狗到期记录')
    if not job['early']:
        try:live['elish_watchdog'].check_serial(log.read_text(errors='replace'),job['watchdog'])
        except ValueError as error:issues.append(str(error))
    if report.get('gpu',{}).get('smmu_fault_samples'):issues.append('SMMU 故障')
    try:analyze(folder)
    except Exception as error:
        (folder/'analysis-error.log').write_text(traceback.format_exc())
        issues.append(str(error))
    evidence={p.name:digest(p) for p in folder.iterdir() if p.is_file() and p.name!='result.json'}
    if job.get('door_trace'):
        for path in (folder/'door-state').rglob('*'):
            if path.is_file():evidence[str(path.relative_to(folder))]=digest(path)
    update(job,'failed' if issues else 'captured',problems=issues,analysis_s=round(time.monotonic()-start,3),
           evidence=str(folder.relative_to(ROOT)),gpu=report.get('gpu'),windows=len(report['windows']))
    save(folder/'result.json',dict(job=job,files=evidence))


def prep(job):
    try:prepare(job)
    except Exception as error:
        (WORK/(job['name']+'.prepare.log')).write_text(traceback.format_exc())
        update(job,'blocked',problem=str(error))


def work():
    with exclusive(WORK/'queue.lock'),ThreadPoolExecutor(max_workers=2) as pool:
        pending=None
        analysis=[]
        while True:
            if pending:pending.result()
            items=[j for j in jobs() if j['state'] in ('ready','pending')]
            if not items:break
            job=items[0]
            if job['state']=='pending':
                prep(job)
                continue
            next_job=items[1] if len(items)>1 and items[1]['state']=='pending' else None
            try:
                image=verify(job)
                pending=pool.submit(prep,next_job) if next_job else None
                collect(job,image)
            except Exception as error:
                update(job,'blocked',problem=str(error))
                raise
            analysis.append(pool.submit(finish,job))
        for result in analysis:result.result()
    status()


def status():
    tasks=jobs()
    for j in tasks:print(j['name'],j['tag'],j['state'],j.get('problems',j.get('problem','')))
    done=[j for j in tasks if 'ended_ns' in j and 'started_ns' in j and 'active_s' in j]
    if done:
        duration=(max(j['ended_ns'] for j in done)-min(j['started_ns'] for j in done))/1e9
        active=sum(j['active_s'] for j in done)
        testing=sum(j['test_s'] for j in done)
        captured=sum(j['test_s'] for j in done if j['state']=='captured')
        print(json.dumps(dict(active_s=round(active,3),test_s=round(testing,3),captured_s=round(captured,3),
                              idle_s=round(duration-active,3),utilization_pct=round(100*active/duration,2),
                              testing_pct=round(100*testing/duration,2),captured_pct=round(100*captured/duration,2))))


def main():
    os.chdir(ROOT)
    WORK.mkdir(parents=True,exist_ok=True)
    os.environ.update(DEVELOPER_DIR='/Library/Developer/CommandLineTools',TMPDIR=str(WORK),PYTHONDONTWRITEBYTECODE='1')
    parser=argparse.ArgumentParser(allow_abbrev=False)
    commands=parser.add_subparsers(dest='action',required=True)
    add=commands.add_parser('add')
    add.add_argument('name')
    add.add_argument('tag')
    add.add_argument('tasks',nargs='+',choices=SCENARIOS)
    add.add_argument('--priority',type=int,choices=range(3),default=1)
    add.add_argument('--early',action='store_true')
    add.add_argument('--door-trace',action='store_true',help='仅在开门窗口结束后读取性能日志')
    add.add_argument('--kernel')
    add.add_argument('--commit')
    add.add_argument('--ipa',type=Path)
    add.add_argument('--package-digest')
    add.add_argument('--seconds',type=int,default=live['elish_watchdog'].SECONDS)
    commands.add_parser('run')
    commands.add_parser('status')
    args=parser.parse_args()
    if args.action=='add':enqueue(args)
    elif args.action=='run':work()
    else:status()


if __name__=='__main__':main()

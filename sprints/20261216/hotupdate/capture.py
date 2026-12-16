import argparse
import json
from pathlib import Path
import sys
import time
import uuid

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'scripts/elish-hotupdate'))
import common
import transfer

app='elish-performance-app'
service='elish-performanced'

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def save(folder,name,value):
    with (folder/(name+'.json')).open('x') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2)
        stream.write('\n')

def verify(folder):
    def read(name):
        return json.loads((folder/(name+'.json')).read_text())
    package=read('package')
    result=read('apply')
    require(result['result']=='applied' and result['transaction']==package['transaction'],'更新事务不一致')
    actions=[row['step'] for row in result['steps']]
    require(actions==['plan','begin','upload','upload','upload','prepare','activate','precommit','commit','verify'],'更新命令不完整')
    for i,state in ((1,'begun'),(5,'verified'),(6,'pending_commit'),(8,'committed')):
        require(result['steps'][i]['state']==state,'设备事务状态不符')
    require(result['steps'][7]['journal_state']=='pending_commit' and
            result['steps'][7]['journal_transaction']==package['transaction'] and
            result['steps'][7]['identity_sha256']==package['identity_sha256'],'提交前应用身份不符')
    require(read('clean')==dict(transaction=package['transaction'],state='cleaned'),'临时文件清理未确认')
    require([r['sha256'] for r in result['steps'][2:5]]==[package[name+'_sha256'] for name in
            ('manifest','signature','archive')],'上传摘要未通过')
    before,updated,after=[read(name) for name in ('before','committed','restored')]
    stages=[before,updated,after]
    states=[row['status'] for row in stages]
    for state in states:
        common.validate_status(state,common.load_policy(),app)
        for name in (app,service):
            item=state['components'][name]
            require(item['installed'] and common.canonical_identity(item['code_objects'])==item['identity_sha256'],
                    '设备代码签名身份不一致')
        require(state['components'][service]['binary_sha256']==read('companion')['build_service_sha256'] and
                state['components'][service]['identity_sha256']==read('companion')['service_identity_sha256'],
                '采集服务与构建记录不同')
    require(len({uuid.UUID(s['boot_session']) for s in states})==1,'系统启动会话改变')
    require(all(a['uptime_ms']<b['uptime_ms'] for a,b in zip(states,states[1:])),'运行时间未递增')
    require(len({s['components'][service]['identity_sha256'] for s in states})==1,'采集服务身份改变')
    require(before['app']==after['app'] and before['binary']==after['binary'],'回滚后应用有变化')
    require(len({x['app']['path'] for x in stages})==len({x['app']['container'] for x in stages})==1,'应用容器改变')
    entries=[s['components'][app] for s in states]
    original,new,restored=entries
    require(common.compare_versions(new['version'],original['version'])>0 and
            original['identity_sha256']!=new['identity_sha256']==package['identity_sha256'],'应用版本或身份未更新')
    require(updated['binary']==package['file_hashes'][package['application']['executable_path']]!=before['binary'],'应用文件不符')
    require(new['state_match'] and new['journal_state']=='committed' and new['journal_transaction']==package['transaction'] and
            new['last_good_identity_sha256']==original['identity_sha256'],'提交凭据错误')
    require(restored['state_match'] and restored['journal_state']=='rolled_back' and
            restored['identity_sha256']==original['identity_sha256'] and
            restored['last_good_identity_sha256']==new['identity_sha256'],'回滚凭据错误')
    require(read('rollback')==dict(component=app,version=original['version'],replaced_version=new['version'],
                                   state='rolled_back'),'回滚回复错误')
    pairs=[x['samples'] for x in stages]
    pairs.insert(1,result['steps'][7]['samples'])
    all_samples=[s for pair in pairs for s in pair]
    require(len({(s['daemon_pid'],s['epoch']) for s in all_samples})==1,'采集服务发生重启')
    require(all(s['daemon_pid']>1 and s['epoch'] and s['client']['pid']>1 and
                s['authority']=='elish-owner-receipt/1' and s['acknowledged']<=s['next'] and s['registered'] and
                s['images'] and s['registration']==0 and s['thread_deltas'] and s['foreground'] and
                s['bundle_path']==before['app']['path'] for s in all_samples),'采集服务自检未通过')
    require(len({row['samples'][0]['client']['pid'] for row in stages})==3,'应用未依次重启')
    for pair,index in zip(pairs,[0,1,1,2],strict=True):
        start,end=pair
        require(0<start['acknowledged']<end['acknowledged'] and start['next']<end['next'],'采样序号未递增')
        for report in pair:
            require(report['ok'] and report['capture'] and report['progress'] and report['installation'] and
                    report['health']['kernel'] and report['client']==stages[index]['samples'][0]['client'],'采集检查失败')
            require(report['client']['cdhash']==entries[index]['code_objects'][0]['cdhash'] and
                    report['client']['version']==stages[index]['app']['version'] and
                    report['client']['build']==stages[index]['app']['build'],'XPC 身份与应用不符')
    return dict(boot_session=states[0]['boot_session'],daemon_pid=all_samples[0]['daemon_pid'],
                versions=[x['app']['version'] for x in stages],pids=[x['samples'][0]['client']['pid'] for x in stages],
                acknowledged=[s['acknowledged'] for s in all_samples],transaction=package['transaction'])

def capture(args,folder):
    folder.mkdir(exist_ok=False)
    policy=common.load_policy(args.policy)
    package=common.verify_package(args.package,policy)
    require(package['component']==app and args.command=='apply','仅支持监测应用')
    save(folder,'package',package)
    component=common.component_policy(policy,app)
    build=transfer.read_companion_build(args.companion_build)
    session=transfer.Session(args)
    def observe(name):
        status=session.read_json(['hotupdate-status'])
        common.validate_status(status,policy,app)
        binding=common.check_companion_binding(package,status,app,build,args.companion_binary,policy)
        if name=='before':
            save(folder,'companion',binding)
        info=session.read_json(['ls-info',component['identifier']])
        live=common.validate_live_application_info(component,info)
        row=status['components'][app]
        require(row['installed'] and row['live_version']==live['version'] and info.get('container'),'已安装版本无效')
        binary=transfer.remote_sha256(session,live['path']+'/'+live['executable'])
        samples=transfer.application_samples(session,info,row['code_objects'][0]['cdhash'])
        save(folder,name,dict(status=status,app=info,binary=binary,samples=samples))
        return row
    try:
        session.mutate(['open-app',component['identifier']])
        time.sleep(2)
        original=observe('before')
        require(common.compare_versions(package['version'],original['version'])>0,'更新包版本必须提高')
        session.close()
        try:
            result=transfer.apply_command(args)
        except transfer.TransferFailure as failure:
            save(folder,'failure',failure.report)
            raise
        save(folder,'apply',result)
        require(result['result']=='applied','未发生更新')
        try:
            observe('committed')
        finally:
            status=session.read_json(['hotupdate-status'])
            current=status['components'][app]
            transfer.expect_fields(current,dict(journal_transaction=package['transaction'],state_match=True,
                                   journal_state='committed',identity_sha256=package['identity_sha256'],
                                   last_good_identity_sha256=original['identity_sha256']),'rollback target')
            save(folder,'rollback',session.mutate_json(['hotupdate-rollback',app]))
        observe('restored')
        save(folder,'clean',session.mutate_json(['hotupdate-clean',package['transaction']]))
    finally:
        session.close()
    evidence=verify(folder)
    save(folder,'verified',evidence)
    return evidence

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--capture',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    result=verify(args.folder) if args.capture is None else capture(transfer.parser().parse_args(args.capture),args.folder)
    print(json.dumps(result,indent=2))

import argparse
import json
from pathlib import Path
import re
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'hotupdate'))
import verify_hil as history
from verify_hil import capture,common,digest,live,node,read,records,require,root

key='P0-HIL-PIPELINE'
bundle='local.elish.Performance'

def seconds(ns):
    return round(ns/1e9,6)

def session_files(folder,local):
    session=read(folder/'session.json')
    results=read(folder/'results.json')
    manifest=read(folder/'originals.json')
    gate=read(folder/'pregate.json')
    sources=read(folder/'sources.json')
    pre=read(folder/'preflight.json')
    image=session['image']
    require(image==pre['image'] and pre['go'] and not pre['missing'] and key in pre['ready'] and
            session['commit']==sources['host']==gate['git_head'] and gate['tier']=='tier_2' and
            image==read(here.parent/'live-upstream-reload02/session.json')['image'] and
            sources['firmware']==read(here.parent/'live-upstream-reload02/session.json')['commit'] and
            not session['attended_no_watchdog'] and image['watchdog_seconds']==300,'来源或启动配置不符')
    live['check_gate'](node,session,gate)
    for state in [pre['status'],read(folder/'status.json'),*(read((folder/item['archived']).parent/'before-boot.json') for item in manifest)]:
        require(live['evaluate'](state,require_clean_hil=True)[0]==0,'状态门禁未通过')
    require(gate['status_sha256']==digest(folder/'status.json') and
            results['session_sha256']==digest(folder/'session.json') and results['recovery']=='watchdog','会话指纹不符')
    for rel,sha in results['nodes'][key]['evidence'].items():
        require(digest(folder/rel)==sha,rel)
    if local:
        require(digest(root/image['path'])==image['sha256'],'镜像文件变化')
    return session,manifest

def serial(session,folder,item,local):
    full=item['watchdog']
    path=folder/item['archived']
    area=path.parent
    first=read(area/'first-open.json')
    timing=read(area/'timing.json')
    events=records(area/'events.jsonl')
    lines=[e['line'] for e in events]
    body=path.read_bytes()
    gate=live['METRICS']
    report=gate['measure'](path,path.read_text(errors='replace'))
    require(report['errors']==item['measurement_errors'] and not gate['check_budgets'](report,['gpu_faults=0'])
            and not report['gpu']['smmu_fault_samples'],'遥测异常')
    boot=(area/'boot.log').read_text()
    require(boot.count('fastboot '+live['SERIAL']+' product: elish')==boot.count(live['USB_ID'])==2 and
            boot.count("Sending 'boot.img'")==1 and session['image']['sha256'] in boot and
            timing['boot_start_ns']<timing['boot_ok_ns']<first['host_ns']<=events[0]['host_ns']<
            timing['usb_ready_ns']<timing['returned_ns'],'启动或归还时序错误')
    markers=[]
    for pattern in (rb'^\[c3-gui\] APSS handoff [^\r\n]+ armed=1\r?\n',rb'^\[c3-gui\] watchdog start duration=300\r?\n'):
        match,=re.finditer(pattern,body,re.MULTILINE)
        index=lines.index(match[0].strip().decode())
        require(lines.count(lines[index])==1 and events[index]['host_ns']<timing['usb_ready_ns'],'早期事件异常')
        markers.append([match.start(),match.end()])
    require(markers[0][1]<=markers[1][0] and markers[1][1]<=first['pending_bytes'],'首次读取未覆盖两条日志')
    requests=records(area/'requests.jsonl')
    require(len(requests)==len(timing['requests']) and all(
        r['seq']==i and item['originals'][r['file']]==r['sha256'] and
        timing['boot_ok_ns']<=timing['requests'][str(i)][0]<=timing['requests'][str(i)][1]<timing['returned_ns']
        for i,r in enumerate(requests,1)),'指令或计时记录不符')
    ping={r['transport'] for r in requests if r['argv']==['ping'] and r['status']=='OK'}
    require('usb' in ping and any(r['status']=='OK' and r['transport']=='tcp' for r in requests),'调试连接不完整')
    power=[r for r in requests if r['argv'][0] in ('reboot','shutdown')]
    deadline='[c3-gui] watchdog deadline reached'
    if full:
        live['check_telemetry'](node,path,session)
        require(report['swaps']['t']==300 and lines.count(deadline)==body.splitlines().count(deadline.encode())==1 and
                timing['usb_ready_ns']<events[lines.index(deadline)]['host_ns']<timing['returned_ns'] and
                not power and 'reboot_request_ns' not in timing,'自动归还证据不完整')
    else:
        require(len(power)==1 and power[0]['argv']==['reboot'] and power[0]['status']=='OK' and
                'reboot response orderly reboot' in boot and deadline not in lines and
                timing['usb_ready_ns']<timing['reboot_request_ns']<timing['returned_ns']<timing['boot_start_ns']+300*10**9,
                '受控重启时序异常')
    for f in ('boot.log','requests.jsonl','first-open.json','timing.json','events.jsonl'):
        require(digest(area/f)==item['originals'][f],f)
    if local:
        raw=root/item['path']
        require(digest(raw)==item['sha256']==item['originals']['console.log'] and
                raw.stat().st_size==item['length'],'原始串口变化')
        for f,sha in item['originals'].items():
            require(digest(raw.parent/f)==sha,f)
        with raw.open('rb') as source:
            exposed=b''.join(line[len(line.rstrip(b'\r\n')):] if line.startswith((b'[c3-wifi]',b'[c3-bt]'))
                             else line for line in source)
        require(exposed==body and gate['measure'](path,raw.read_text(errors='replace'))==report,'遥测字节或度量差异')
        if full:live['check_telemetry'](node,raw,session)
    windows=[w['name'] for w in report['windows']]
    return dict(job=item['job'],pending_bytes=first['pending_bytes'],markers=markers,ping=sorted(ping),windows=windows,
                last_t=report['swaps']['t'],watchdog=full,boot_to_return_s=seconds(timing['returned_ns']-timing['boot_ok_ns']),
                active_ns=timing['returned_ns']-timing['boot_start_ns'],gpu=report['gpu'],errors=report['errors'])

def check_diagnostics(local):
    results=[]
    for name in ('cdc07','cdc08'):
        rows=records(here/'preboot'/name/'queue.jsonl')
        require(rows[0]['state']=='submitted' and rows[-1]['state']=='failed' and
                all(r['state'] not in ('running','returned') for r in rows),'开机前拒绝记录异常')
    for name in ('cdc01','cdc02','cdc03','cdc04','cdc05','cdc06','cdc09'):
        folder=here.parent/('live-upstream-'+name)
        session,items=session_files(folder,local)
        receipt=read(folder/'finalize.json')
        require(read(folder/'results.json')['nodes'][key]['verdict']=='FAIL' and not receipt['applied']
                and not receipt['pass_nodes'] and receipt['recovery']['usb_id']==live['USB_ID'],'诊断验收状态错误')
        results.extend(serial(session,folder,i,local) for i in items)
    return results

def profile(folder,items):
    requests=records(folder/'requests.jsonl')
    times=read(folder/'timing.json')['requests']
    def request(seq,command):
        entry=requests[seq-1]
        require(entry['seq']==seq and entry['status']=='OK' and entry['argv'][0]==command,entry['file'])
        return entry
    def image(name):
        picture,=[r for r in requests if r['argv'][0]=='screenshot' and r['argv'][-1]==name+'.png']
        require(picture['status']=='OK' and digest(folder/(name+'.png'))==picture['sha256'],name)
        return picture['seq']
    def sample(label):
        receipt=read(folder/'samples'/(label+'.json'))
        value=receipt['sample']
        row=requests[receipt['seq']-1]
        path=folder/'replies'/row['file']
        code,body=path.read_bytes().split(b'\n',1)
        require(digest(path)==row['sha256'] and row['argv']==['monitor-check'] and json.loads(body)==value and
                value['registration']==0 and value['images'] and value['installation'] and value['registered'],label)
        if label!='registration':
            require(code==b'exit=0' and value['capture'] and value['progress'] and value['ok'] and
                    value['health']['kernel'] and value['health']['bundle']==bundle and
                    value['client']['pid']==value['health']['pid'] and value['acknowledged']>0,label)
        return value
    registration=sample('registration')
    report=live['METRICS']['measure'](folder/'telemetry.log',(folder/'telemetry.log').read_text(errors='replace'))
    windows={w['name']:w for w in report['windows']}
    launches={}
    samples=[]
    for label in ('cold','warm'):
        start,=[r['seq'] for r in requests if r['argv']==['window-start',label]]
        end,=[r['seq'] for r in requests if r['argv']==['window-end',label]]
        command,=[r for r in requests if start<r['seq']<end and r['argv']==['open-app',bundle]]
        require(command['status']=='OK' and windows[label]['intervals']>0 and
                digest(folder/(label+'.png')) in items[-1]['originals'].values(),label)
        before,after=times[str(command['seq'])]
        s=sample(label)
        samples.append(s)
        w=windows[label]
        launches[label]=dict(pid=s['client']['pid'],open_reply_ms=round((after-before)/1e6,3),
                             window_ms=w['duration_ms'],intervals=w['intervals'],mean_us=w['mean_us'],
                             longest_us=w['longest_us'],on_time=w['on_time'],missed_refreshes=w['missed_refreshes'])
    before,after=read(folder/'samples/processes.json')
    cold=image('cold')
    warm=image('warm')
    require(request(before['seq'],'ps') and request(after['seq'],'ps') and not before['app_lines'] and
            before['seq']<cold<after['seq']<warm and samples[0]['client']==samples[1]['client'] and
            after['app_lines']==[str(launches['cold']['pid'])+' '+samples[0]['bundle_path']+'/ElishPerformance'] and
            any(r['argv']==['swipe','780','2558','780','1990','70'] and r['status']=='OK' and cold<r['seq']<after['seq']
                for r in requests),'热启动缺少返回桌面或同一进程记录')
    desktop=read(folder/'samples/springboard.json')
    require(len(desktop)>=6 and desktop[-1]['pid'] and len({s['pid'] for s in desktop[-6:]})==1,'桌面进程未稳定')
    inventories=[read(folder/'early/inventory-before.json'),read(folder/'samples/inventory-before.json')]
    if any(r['argv']==['ls-rebuild-uid','501'] for r in requests):
        inventories.append(read(folder/'samples/inventory-after.json'))
    require(len({s['ordered_sha256'] for s in inventories})==1 and all(s['rows']==s['identifiers']>0 for s in inventories),
            '应用标识符或路径清单变化')
    stages=['initial','active','changed','reset','off']
    steady=sorted((p.stem for p in (folder/'samples').glob('steady-*.json')),key=lambda k:int(k.split('-')[1]))
    require(len(steady)>=2,'持续采样不足')
    ui=[sample(k) for k in stages+steady]
    samples.extend(ui)
    require(len({(s['daemon_pid'],s['epoch']) for s in [registration,*samples]})==1 and
            all(a['acknowledged']<b['acknowledged'] for a,b in zip(samples,samples[1:])) and
            all(s['client']==ui[0]['client'] for s in ui),'采集中断或客户端变化')
    hud=[s['hud'] for s in ui[:5]]
    initial=hud[0]['options']
    require(initial['interval_ms']==500 and [s['enabled'] for s in hud]==[False,True,True,True,False] and
            all(s['active'] and not s['error'] for s in hud[1:4]) and
            [s['options'] for s in hud]==[initial,initial,dict(initial,interval_ms=250),initial,initial] and
            hud[1]['commit_id']<hud[2]['commit_id']<hud[3]['commit_id'],'动态调参或还原异常')
    require(image('settings')<image('changed')<image('reset'),'调参截图时序异常')
    return dict(launches=launches,desktop_pid=int(desktop[-1]['pid']),inventory_size=inventories[0]['rows'],
                hud_interval_ms=[v['options']['interval_ms'] for v in hud],
                hud_commits=[v['commit_id'] for v in hud],confirmed=[s['acknowledged'] for s in samples],
                restored_pid=ui[0]['client']['pid'],daemon_pid=ui[0]['daemon_pid'])

def queue(folder,session,items,readings):
    rows=records(folder/'queue.jsonl')
    jobs=[item['job'] for item in items]
    require(rows[0]['state']=='submitted' and rows[-1]['state']=='complete' and
            all(r['state']!='failed' for r in rows) and all(a['host_ns']<b['host_ns']
                for a,b in zip(rows,rows[1:])),'队列存在未完成任务或时序错误')
    requested=rows[0]['jobs']
    started=[r['task'] for r in rows if r['state']=='running']
    finished=[r for r in rows if r['state']=='returned']
    require(started==requested==jobs==[r['task'] for r in finished] and
            [r['early'] for r in finished]==[True,False] and [r['deadline'] for r in finished]==[False,True],
            '任务缺失或归还方式不符')
    timing=[read(folder/k/'timing.json') for k in ('early','.')]
    a,b=timing
    for record,t in zip(finished,timing,strict=True):
        require(record['timing']==t['returned_ns']<=record['host_ns'],'归还时刻不符')
    require(rows[0]['host_ns']<a['boot_start_ns']<a['returned_ns']<b['boot_start_ns']<
            b['returned_ns']<rows[-1]['host_ns'],'设备使用时间重叠或超出队列')
    spans={}
    for r in rows:
        if r['state'] in ('started','finished'):spans.setdefault(r['task'],[]).append(r['host_ns'])
    require(all(len(s)==2 and s[0]<s[1] for s in spans.values()),'阶段记录不完整')
    parallel=[spans[k] for k in ('compile','validate','analyze-recovery')]+[[a['boot_ok_ns'],a['returned_ns']]]
    overlap=min(t[1] for t in parallel)-max(t[0] for t in parallel)
    previous=spans['analyze-'+jobs[0]]
    require(overlap>0 and b['boot_ok_ns']<=previous[0]<previous[1]<b['returned_ns'] and
            'DAG PASS' in (folder/'dag.log').read_text() and history.verify(False)==read(folder/'recovery.json'),
            '并行构建、机器检查或恢复分析未完成')
    checks=read(folder/'parallel.json')
    require({r['task'] for r in checks}=={'policy','signing','analyze-history'} and
            all(r['returncode']==0 and b['boot_ok_ns']<r['start_ns']<r['end_ns']<b['returned_ns'] for r in checks)
            and read(folder/'analyze-history.json')['support_verdict']=='PASS','签名检查或历史恢复分析未完成')
    test_tasks=['connect-'+j for j in jobs]+['check-early','desktop','registration','launch','update','tuning','stability']
    periods=sorted(spans[k] for k in test_tasks)
    require(all(end<=next_start for (_,end),(next_start,_) in zip(periods,periods[1:])) and
            all(any(t['usb_ready_ns']<=start<end<=t['returned_ns'] for t in timing) for start,end in periods),
            '测试区间有重叠或越界')
    test=sum(end-start for start,end in periods)
    active=sum(r['active_ns'] for r in readings)
    duration=rows[-1]['host_ns']-rows[0]['host_ns']
    require(duration>active>test>0,'队列计时无效')
    return dict(duration_s=seconds(duration),active_s=seconds(active),test_s=seconds(test),idle_s=seconds(duration-active),
                active_other_s=seconds(active-test),overlap_ms=round(overlap/1e6,3),
                stages_s={k:seconds(v[1]-v[0]) for k,v in spans.items()},
                utilization_pct=round(100*active/duration,4),
                lost_runs=len(set(requested)-set(started)),return_failures=len(started)-len(finished))

def transaction(folder,local):
    package=read(folder/'verified.json')
    packed=read(folder/'packed.json')
    require(packed['format']=='elish-hotupdate-package/1' and package['receipt']=='PASS' and
            all(package[k]==v for k,v in packed.items() if k!='format'),'打包和验包结果不符')
    signed=read(folder/'signing.json')
    policy=read(folder/'policy.json')
    require(policy['result']=='PASS' and policy['owner_key_id']==common.load_policy()['owner_key']['key_id'] and
            signed['checks']==dict(codesign='PASS',path='PASS',version='PASS') and
            signed['code_objects']==package['code_objects'] and signed['identity_sha256']==package['identity_sha256'] and
            signed['code_objects'][0]['cdhash'] in (folder/'build.log').read_text() and
            package['file_hashes'][package['application']['executable_path']] in (folder/'build.log').read_text() and
            package==read(folder/'transaction/package.json'),'更新包与并行构建或签名核验结果不符')
    target=folder/'transaction'
    updates=capture.verify(target)
    require(updates==read(target/'verified.json') and updates['versions']==['1.0','1.1','1.0'],'更新确认失败')
    early=read(folder/'early/online.json')
    current=read(folder/'online.json')
    require(early['boot_session']!=current['boot_session']==updates['boot_session'],'开机标识不符')
    for info in (early,current):
        common.validate_status(info,common.load_policy())
        require(set(info['components'])=={component['id'] for component in policy['components']},'设备组件清单不符')
        for component in policy['components']:
            name=component['id']
            row=info['components'][name]
            require(row['restart_modes']==component['restart_modes'],'重启要求不符')
            if name in (capture.app,capture.service):
                require(row['installed'] and row['code_objects'][0]['identifier']==component['identifier'] and
                        row['identity_sha256']==common.canonical_identity(row['code_objects'])==
                        read(target/'before-status.json')['components'][name]['identity_sha256'],'组件身份不符')
            else:
                require(not row['installed'] and not row['identity_sha256'] and not row['code_objects']
                        and 'signature' in row['error'],'签名未验证的组件没有被拒绝')
    if local:
        manifest=read(here.parent/'live-upstream-reload02/hotapp02.manifest.json')
        history.check_image(manifest,package)
        payload=root/'.local/images/hotapp02'/folder.name.removeprefix('live-upstream-')/'package/payload.tar.gz'
        require(digest(payload)==package['archive_sha256'],'归档被改变')
    return updates

def calculate(folder,local):
    session,items=session_files(folder,local)
    sources=read(folder/'sources.json')
    require(sources['driver']==digest(here/'run_pipeline.py') and sources['pyserial']=='3.5' and
            all(sources['scripts'][str(f.relative_to(root))]==digest(f)
                for f in (here/'audit_cdc.py',here.parent/'hotupdate/verify_hil.py')),'实测工具摘要不同')
    readings=[serial(session,folder,i,local) for i in items]
    require(all(not r['errors'] and r['ping']==['tcp','usb'] for r in readings),'采样窗口、连接或遥测错误')
    require([r['windows'] for r in readings]==[['inventory'],['inventory','cold','warm','hotupdate']],'串口窗口不完整')
    timing=queue(folder,session,items,readings)
    updated=transaction(folder,local)
    performance=profile(folder,items)
    require(performance['daemon_pid']==updated['daemon_pid'] and
            performance['launches']['cold']['pid']==updated['pids'][0] and
            performance['restored_pid']==updated['pids'][2] and
            performance['confirmed'][1]<updated['acknowledged'][0] and
            updated['acknowledged'][-1]<performance['confirmed'][2] and
            read(folder/'samples/registration.json')['sample']['epoch']==
            read(folder/'transaction/restored.json')['samples'][1]['epoch'],'采集服务或前台进程不一致')
    operations=[read(folder/'transaction/apply.json')]
    unsafe=sum(op['component']!=capture.app or op['transaction']!=updated['transaction'] or
               op['result']!='applied' or op['restart']!='app' for op in operations)
    metrics=dict(device_utilization=timing['utilization_pct'],lost_runs=timing['lost_runs'],
                 unsafe_updates=unsafe,return_failures=timing['return_failures'])
    for name,rule in node['metric_rules'].items():live['check_rule'](name,metrics[name],rule)
    return dict(log_sha256=[digest(folder/i['archived']) for i in items],metrics=metrics,serial=readings,queue=timing,
                sources_sha256=digest(folder/'sources.json'),preflight_sha256=digest(folder/'preflight.json'),
                performance=performance,transaction=updated)

def finalized(folder,result):
    data=read(folder/'results.json')
    session=read(folder/'session.json')
    row=data['nodes'][key]
    report=(folder/'REPORT.md').read_text()
    require(row['verdict']=='PASS' and list(data['nodes'])==[key] and
            row['metrics']==result['metrics'] and read(folder/'measurement.json')==result,'复算与归档指标不一致')
    live['check_observation'](row['observation'],report,key)
    evidence=live['raw_evidence'](folder,row,report,session,{})
    live['check_measurements'](node,row,evidence)
    prefix=str(folder.relative_to(root))
    expected=[prefix+'/'+name for name in ['session.json','REPORT.md','results.json',*row['evidence']]]
    for name,applied in [('checked.json',False),('finalize.json',True)]:
        record=read(folder/name)
        recovery=record['recovery']
        require(record['applied'] is applied and record['pass_nodes']==[key] and record['run_dir']==prefix and
                record['evidence']=={key:expected} and recovery['usb_id']==live['USB_ID'] and
                recovery['fastboot_host']=='mac' and recovery['device']['serial']==live['SERIAL'],'正式核验结果不符')
    require(node['status']=='done' and node['report']==expected[1] and node['evidence']==expected,'节点未写回')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--local',action='store_true')
    args=parser.parse_args()
    diagnostics=check_diagnostics(args.local)
    folder=here.parent/'live-upstream-cdc10'
    result=calculate(folder,args.local)
    finalized(folder,result)
    print(json.dumps(dict(diagnostics=diagnostics,acceptance=result),ensure_ascii=False,indent=2))

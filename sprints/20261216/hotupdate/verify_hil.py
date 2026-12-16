import argparse
import json
from pathlib import Path
import plistlib
import runpy
import sys

import capture
from capture import app,common,require,root,service

here=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'scripts'))
live=runpy.run_path(str(root/'scripts/elish-live-test.py'))
node=live['Plan'](root).nodes['P0-HIL-PIPELINE']
digest=common.sha256_file
policy=common.load_policy()

def read(path):
    return json.loads(path.read_bytes())

def records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]

def session(number,local):
    run='reload'+number
    tag='hotapp'+number
    folder=here.parent/('live-upstream-'+run)
    raw=root/'.local/gfx-hil'/run
    session=read(folder/'session.json')
    image=session['image']
    gate=read(folder/'pregate.json')
    pre=read(folder/'preflight.json')
    results=read(folder/'results.json')
    final=read(folder/'finalize.json')
    receipt=read(folder/'result.json')
    manifest=folder/(tag+'.manifest.json')
    meta=read(manifest)
    require(session['run_id']==run and not session['attended_no_watchdog'] and
            image==receipt['image']==pre['image'] and image['watchdog_seconds']==300 and
            image['path']==f'.local/images/{tag}/{tag}-debug-hil.img' and
            digest(manifest)==image['manifest_sha256'] and digest(folder/'image-report.json')==image['report_sha256'] and
            meta['image_sha256']==image['sha256']==gate['artifacts']['candidate'] and
            meta['commit']==session['commit'] and pre['go'] and not pre['missing'] and
            node['id'] in pre['ready'] and gate['tier']=='tier_2' and gate['phase']=='pre_review','镜像或会话无效')
    live['check_gate'](node,session,gate)
    require(digest(folder/'status.json')==gate['status_sha256'],'门禁状态摘要不同')
    for status in (pre['status'],read(folder/'status.json'),read(folder/'before-boot.json')):
        require(live['evaluate'](status,require_clean_hil=True)[0]==0,'设备或磁盘预检失败')
    require(results['session_sha256']==digest(folder/'session.json') and results['recovery']=='watchdog' and
            final['run_dir']==str(folder.relative_to(root)) and not final['applied'] and not final['pass_nodes'] and
            final['recovery']['device']['serial']==live['SERIAL'] and final['recovery']['fastboot_host']=='mac' and
            final['recovery']['usb_id']==live['USB_ID'],'自动归还记录无效')
    for name,sha in results['nodes'][node['id']]['evidence'].items():
        if name!='pregate.json':
            require(receipt['files'][name]==sha,'实测摘要不一致 '+name)
        if name!='console.log':
            require(digest(folder/name)==sha,'会话证据变化 '+name)
    require(digest(folder/'requests.jsonl')==receipt['files']['requests.jsonl'],'请求记录变化')
    requests=records(folder/'requests.jsonl')
    require(all(r['argv'][0] not in ('reboot','shutdown') and r['sha256']==receipt['files'][r['file']]
                for r in requests),'主机请求记录不符')
    timing=read(folder/'timing.json')
    boot=(folder/'boot.log').read_text()
    events=records(folder/'events.jsonl')
    lines=[e['line'] for e in events]
    elapsed=(timing['returned_ns']-timing['boot_ok_ns'])/1e9
    require(receipt['watchdog'] and receipt['returned'] and not receipt['faults'] and
            'reboot_request_ns' not in timing and 300<elapsed<460 and
            boot.count("Sending 'boot.img'")==1 and image['sha256'] in boot and
            boot.count("fastboot "+live['SERIAL']+" product: elish")==2 and
            any(s.startswith('[elish-ram] watchdog=1 ') for s in lines) and
            any(s.startswith('[c3-gui] t=300 ') for s in lines) and
            lines.count('[c3-gui] watchdog deadline reached')==1 and
            timing['boot_ok_ns']<events[lines.index('[c3-gui] watchdog deadline reached')]['host_ns']<timing['returned_ns'],
            '看门狗截止或设备返回证据缺失')
    row=dict(run=run,patches=gate['verified_patch_count'],image=image['sha256'],
             returned_seconds=round(elapsed,3),watchdog_deadline=True)
    if local:
        for name,sha in receipt['files'].items():
            require(digest(raw/name)==sha,'原始文件变化 '+name)
        require(digest(root/image['path'])==image['sha256'],'本地镜像变化')
        try:
            live['check_telemetry'](node,raw/'console.log',session)
        except ValueError as error:
            log=raw/'console.log'
            text=log.read_text(errors='replace')
            report=live['METRICS']['measure'](log,text)
            if (report['errors'] or live['METRICS']['check_budgets'](report,['gpu_faults=0']) or
                report['swaps']['t']!=image['watchdog_seconds'] or
                '[c3-gui] APSS handoff' in text or '[c3-gui] watchdog start' in text):
                raise
            row['check_telemetry']=dict(verdict='FAIL',reason=str(error))
        else:
            row['check_telemetry']=dict(verdict='PASS')
    return folder,meta,row

def check_image(meta,package):
    from baseline import addon,daily,kernel,pack,payload,reader,reference,trust
    image=root/'.local/images'/meta['tag']/meta['image']
    tree=root/'.local/hot-live'/('tree-'+meta['tag'])
    inv=pack['INVARIANTS']['verify_release_invariants'](image.parent/'release-recipe.toml',candidate_path=image,
            baseline_path=reference,patch_roots=[tree],stage1_report_path=image.parent/'report.json',
            provenance_path=image.parent/'build-receipt.json')
    require(not inv['blocks'],str(inv['block_details'][:3]))
    data=payload(image,meta['payload'])
    require(common.sha256_bytes(data[kernel])==meta['kernel_sha256'],'内核不同')
    modules=reader['parse_trust'](data[trust])
    hashes=set().union(*(daily['trust_module_hashes'](m) for m in modules))
    factory=meta['monitor']
    require({factory['app_cdhash'],factory['daemon_cdhash']}<=hashes and
            package['code_objects'][0]['cdhash'] not in hashes,'初始应用、服务或更新版的预装信任状态不符')
    files={e['name']:e['body'] for e in reader['parse_addon'](data[addon])}
    for name,sha in (('bin/adrenoprobed',meta['service']['sha256']),
                     ('bin/elish-performanced',factory['sha256'][service]),
                     ('apps/ElishPerformance.receipt',factory['sha256']['ElishPerformance.receipt'])):
        require(common.sha256_bytes(files[name])==sha,name)
    for item in factory_record(factory)['files']:
        require(common.sha256_bytes(files['apps/'+item['path']])==item['sha256'],item['path'])
    return dict(modules=len(modules),candidate_pretrusted=False,
                appsync_files=sum(name.startswith('appsync/') for name in files))

def factory_record(monitor):
    receipt=here/'ElishPerformance.receipt'
    require(digest(receipt)==monitor['sha256'][receipt.name],'初始授权摘要不符')
    signed=plistlib.loads(receipt.read_bytes())
    common.verify_signature_bytes(signed['manifest'],signed['signature'],policy)
    factory=json.loads(signed['manifest'])
    require(factory['key_id']==monitor['owner_key_id']==policy['owner_key']['key_id'] and
            factory['format']=='elish-factory/1' and factory['component']==app and
            factory['code_objects'][0]['cdhash']==monitor['app_cdhash'],'初始授权不符')
    return factory

def verify(local):
    a,original,first=session('01',local)
    b,updated,second=session('02',local)
    require(original['monitor']==updated['monitor'] and original['service']==updated['service'] and
            original['image_sha256']==updated['parent_sha256'] and
            'appsync=1' not in original['args'] and 'appsync=1' in updated['args'],'两场运行组件或配置不符')
    t=b/'transaction'
    actual=capture.verify(t)
    require(actual==read(t/'verified.json'),'现场与复算结果不同')
    package=read(t/'package.json')
    monitor=updated['monitor']
    factory=factory_record(monitor)
    before=read(t/'before.json')
    require(before['binary']==monitor['sha256']['ElishPerformance.app/ElishPerformance'] and
            before['status']['components'][app]['code_objects']==factory['code_objects'] and
            before['status']['components'][service]['code_objects'][0]['cdhash']==monitor['daemon_cdhash'] and
            before['status']['components'][service]['binary_sha256']==monitor['sha256'][service] and
            all(before['app'][k]==factory[k] for k in ('version','build')),'内置应用或服务与现场不符')
    failure=read(a/'verify01/failure.json')
    previous=read(a/'verify01/before.json')
    code,body=(a/'recovered.txt').read_bytes().split(b'\n',1)
    recovered=json.loads(body)
    require(failure['stage']=='activate' and failure['steps'][-1]['state']=='verified' and
            failure['transaction']==actual['transaction'] and failure['recovery']['journal_state']=='rolled_back' and
            failure['cleanup']['state']=='cleaned' and [x['sha256'] for x in failure['steps'][2:5]]==
            [package[k+'_sha256'] for k in ('manifest','signature','archive')],'首场失败恢复记录不符')
    require(code==b'exit=0' and recovered['capture'] and recovered['ok'] and
            recovered['client']['cdhash']==monitor['app_cdhash'] and
            recovered['client']['pid']!=previous['samples'][0]['client']['pid'] and
            all(recovered[k]==previous['samples'][0][k] for k in ('epoch','daemon_pid')) and
            recovered['acknowledged']>previous['samples'][-1]['acknowledged'],'首场应用未恢复')
    if local:
        require(digest(root/'.local/hot-live/candidate/payload.tar.gz')==package['archive_sha256'],'本地归档不同')
        for meta,row in ((original,first),(updated,second)):
            row.update(check_image(meta,package))
    return dict(support_verdict='PASS',runs=[first,second],hotupdate=actual,local_files_checked=local)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--local',action='store_true')
    print(json.dumps(verify(parser.parse_args().local),indent=2))

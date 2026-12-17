from pathlib import Path
import argparse
import json
import re
import runpy
import subprocess
import uuid

HERE=Path(__file__).resolve().parent
install=runpy.run_path(str(HERE.parent/'appsync-elish/verify-install.py'))
ROOT,RUNS,read,sha,require=(install[k] for k in ('ROOT','RUNS','read','sha','require'))
previous=read(install['REPORT'])


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def replay(folder,pid,events):
    data=folder/'diagnostics'
    clock=subprocess.check_output(['/usr/bin/log','raw-dump','--no-pager','--timesync',data/'timesync'],text=True)
    boot=uuid.UUID(re.search(r'uuid:\s+(\S+)',clock.rsplit('== boot',1)[1])[1]).hex.upper()
    tool=ROOT/'.local/gfx-work/weather-trace/target/debug/bangdream-trace'
    logs=sorted(data.glob('*/*.tracev3'))
    require(logs,'缺少统一日志')
    raw=subprocess.check_output([tool,boot,str(pid),*logs])
    records=[json.loads(line) for line in raw.splitlines()]
    for event in events:
        require(any(row['pid']==pid and row['ticks']==event['ticks'] and row['pc']==event['pc']
                    and event['detail'] in row['public'] for row in records),'统一日志复核失败')
    return dict(decoder=sha(tool),files=len(logs),events=len(records))


def capture(name):
    folder=RUNS/name
    report=HERE.parent/('live-upstream-'+name)
    session=read(report/'session.json')
    result=read(folder/'result.json')
    image=result['image']
    candidate=ROOT/image['path']
    gate_file=candidate.parent/name/'pregate.json'
    gate=read(gate_file)
    require(session['image']==image and sha(candidate)==image['sha256'],name)
    require(gate['artifacts']==image['artifacts'] and gate['status']==gate['stage3_status']=='PASS',name)
    require(gate['verified_patch_count']==gate['closed_inventory_count']>0,name)
    build=read(candidate.parent/'build-receipt.json')
    inputs=read(gate_file.parent/'inputs.json')
    require(gate['git_head']==inputs['commit'] and image==inputs['image'],name)
    require(build['image_sha256']==image['sha256'] and build['recipe_sha256']==image['artifacts']['recipe'],name)
    require(result['returned'] and not result['faults'] and not result['problem'],name)
    for file,digest in result['files'].items():
        target=(folder/file).resolve(strict=True)
        require(target.is_relative_to(folder) and sha(target)==digest,file)
    timing=read(folder/'timing.json')
    console=(folder/'console.log').read_bytes()
    deadline=b'[c3-gui] watchdog deadline reached' in console
    require(result['watchdog']==deadline and b'[elish-ram] watchdog=1 ' in console,name)
    starts=re.findall(rb'\[c3-gui\] watchdog start duration=(\d+)',console)
    boot=(folder/'boot.log').read_text()
    require(boot.count('product: elish')>=2 and boot.count('18d1:d00d')>=2 and 'returned boot_ok_ns' in boot,name)
    metrics=read(folder/'metrics.json')
    gpu={key:metrics['gpu'][key] for key in ('faults','smmu_fault_samples','vm_failures','restarts')}
    return dict(result=sha(folder/'result.json'),gate=sha(gate_file),gate_commit=gate['git_head'],session=session['commit'],
                image=image['sha256'],files=len(result['files']),configured_watchdog_s=image['watchdog_seconds'],
                watchdog_start_records=[int(s) for s in starts],deadline_reached=deadline,
                return_s=round((timing['returned_ns']-timing['boot_ok_ns'])/1e9,3),gpu=gpu,
                telemetry_errors=metrics['errors'])


def verify_run(name,app):
    record=capture(name)
    folder=RUNS/name
    require(record['deadline_reached'] and record['return_s']>=record['configured_watchdog_s'],name)
    require(read(folder/'app.json')==app,name)
    samples=lines(folder/'samples.jsonl')
    require(samples and all(sha(folder/s['file'])==s['sha256'] for s in samples),name)
    record['samples']=samples
    return record,samples


def profiles(app):
    data=capture('door03')
    folder=RUNS/'door03'
    require(not data['deadline_reached'] and data['return_s']<data['configured_watchdog_s'],'提前返回记录')
    requests=lines(folder/'requests.jsonl')
    require(not any(row['argv'][0] in ('open-app','reboot','shutdown') for row in requests),'采集命令不匹配')
    require(read(folder/'008.txt')==read(folder/'015.txt')==app,'应用登记变化')
    console=(folder/'console.log').read_text(errors='replace')
    supplied,=re.findall(r'\[gpu\].*?NativeSandboxGrantEntitlement=(\S+)',console)
    keys=supplied.split(',')
    verified=read(folder/'graphics-profiles.json')
    for name,meta,digest in [('BanGDream','009.txt','013.txt'),('Yuanshen','008.txt','014.txt')]:
        signed=read(folder/(name+'.json'))
        reference=read(folder/meta)
        require(all(signed[key]==reference[key] for key in ('version','build','identifier','executable')),name)
        require(signed['sha256']==(folder/digest).read_text().strip(),name)
        require(signed['xml'] and signed['der'] and signed['graphics']==verified[name]['graphics'],name)
        require(all(k in keys for k in signed['graphics']),name)
        verified[name].update(version=signed['version'],build=signed['build'],executable_sha256=signed['sha256'],
                              signature_sha256=signed['signature_sha256'])
    require(verified['BanGDream']['graphics'] and not verified['Yuanshen']['graphics'],'图形权限差异')
    data.update(driver_graphics_keys=keys,profiles=verified)
    return data


def confirm_crash(ips,log,app,pid):
    crash=install['crash'](ips.resolve(),pid,log,app)
    incident=json.loads(ips.read_bytes().split(b'\n',1)[1])
    info=incident['bundleInfo']
    require(incident['codeSigningID']==info['CFBundleIdentifier']==app['identifier'],ips.name)
    require((info['CFBundleShortVersionString'],info['CFBundleVersion'])==(app['version'],app['build']),ips.name)
    marker=f"IOUC AGXDeviceUserClient failed MACF in process pid {pid}, {app['executable']}"
    count=log.read_text(errors='replace').count(marker)
    return dict(**crash,open_denials=count,drivers={row['name']:row['uuid'] for row in incident['usedImages']
                if row.get('name') in ('NativeAdrenoMetal','libvulkan_freedreno.dylib')})


def verify():
    a,b=RUNS/'door01',RUNS/'door02'
    app=read(RUNS/'ipa35/registered-after.json')
    require(all(app[k]==v for k,v in previous['application'].items()),'安装登记不一致')
    first,samples=verify_run('door01',app)
    second,control=verify_run('door02',app)
    pid,=samples[0]['pids']
    require(not samples[-1]['pids'] and all(s['pids']==[pid] for s in samples[:-1]),'启动采样不完整')
    ips,=a.glob('Yuanshen-*.ips')
    crashes=[]
    for expected,log in zip(previous['crashes'],[RUNS/'ipa32/049.txt',RUNS/'ipa33/028.txt'],strict=True):
        source,=[p for p in (RUNS/'ipa33').glob('Yuanshen-*.ips') if sha(p)==expected['incident']]
        found=confirm_crash(source,log,app,expected['pid'])
        require(all(found[k]==v for k,v in expected.items()),source.name)
        crashes.append(found)
    crashes.append(confirm_crash(ips,a/'033.txt',app,pid))
    events=[r for r in read(a/'graphics.json') if r['pid']==pid]
    vk,=[r for r in events if f'proc=Yuanshen pid={pid} ' in r['detail'] and
         'device=refused failure=device: Vulkan(VkResultCode(-3))' in r['detail']]
    exception,=[r for r in events if 'NSInternalInconsistencyException' in r['detail'] and
                'called before [UnityAppController selectRenderingApi]' in r['detail']]
    require(vk['ticks']<exception['ticks'],'Vulkan 和 Unity 日志顺序')
    require(not re.search(rb'\[elish-gpu-budget\][^\n]*pid='+str(pid).encode()+rb'\b',(a/'console.log').read_bytes()),'游戏内存拒绝')
    comparison=read(a/'comparison-state.json')
    require(any('proc=BanGDream ' in row and 'device=open ' in row for row in comparison['state']),'同场图形对照')
    require(all(s['pids']==[comparison['pid']] for s in read(a/'comparison.json')),'对照进程变化')
    first.update(crashes=crashes,replay=replay(a,pid,[vk,exception]),vulkan_result=-3,
                 device_refused_ticks=vk['ticks'],unity_exception_ticks=exception['ticks'],
                 open_control_pid=comparison['pid'],graphics_log=sha(a/'graphics.json'))
    launch=read(b/'launch.json')
    require(launch['status']=='ERR' and launch['reply'].endswith('rc=12'),'系统启动结果')
    require(read(b/'013.txt')==app and all(not s['pids'] for s in control),'对照启动状态')
    klog=(b/'011.txt').read_text(errors='replace')
    errors=klog.count('load code signature error 4 for file "Yuanshen"')
    require(errors and 'AMFI: code signature validation failed.' in klog,'签名记录')
    second.update(launch_return=12,load_errors=errors)
    return dict(app=previous['application'],door01=first,door02=second,door03=profiles(app),door_observed_s=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    result=verify()
    path=HERE/'startup.json'
    if parser.parse_args().write:
        path.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    require(result==read(path),'原始记录发生变化')
    print('已核实启动失败',[(c['pid'],c['seconds'],c['open_denials']) for c in result['door01']['crashes']])
    print('对照镜像未加载应用',result['door02']['load_errors'],'条签名错误')

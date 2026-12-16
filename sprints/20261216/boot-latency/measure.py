import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/elish-hil'))
from device import DEBUG_OPEN,digest,metrics,read,require

RUNS="""cdc01 cdc01early door01 door02 door03 door04 door05 door06 door07 door08 door09 door10 door11
ipa29-check ipa30 ipa31 ipa32 ipa33 ipa34 ipa35 queue03-enc-p2-landscape queue04-enc-p2-portrait
queue05-upstream-before queue07-upstream-after queue08-up-p2-landscape queue09-up-p2-portrait
queue11-system-install queue12-system-install queue13-system-install queue15-textures queue16-reports
queue17-textures queue18-archive-weather queue19-budget-game queue20-ready-game queue21-ipa-reload
queue22-apple-product queue23-product-identity queue24-component-verify queue26-yuanshen-install
queue27-yuanshen-install queue28-yuanshen-state reload01 reload02 update73a""".split()


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def measure(folder):
    timing=read(folder/'timing.json')
    start=timing['boot_start_ns']
    calls=records(folder/'requests.jsonl')
    events=records(folder/'events.jsonl')
    raw=(folder/'console.log').read_text(errors='replace')
    bootlog=(folder/'boot.log').read_text()
    require(bootlog.count("Sending 'boot.img'")==1 and '-debug-hil.img ' in bootlog,folder.name)
    require(all(a['host_ns']<=b['host_ns'] for a,b in zip(events,events[1:])),f'{folder.name} 主机时钟')

    def seconds(ns):
        return (ns-start)/1e9

    def response(seq,op):
        call=calls[seq-1]
        path=folder/call['file']
        require(call['seq']==seq and call['argv'][0]==op and call['status']=='OK'
                and digest(path)==call['sha256'],f'{folder.name} {seq} {op}')
        return path

    ping=response(1,'ping').read_text().strip()
    pong=re.fullmatch(r'pong pid=(\d+) uid=0 uptime_ms=(\d+) ip=\S+',ping)
    sent,received=timing['requests']['1']
    require(pong and calls[0]['transport']=='usb' and start<timing['boot_ok_ns']<sent<received
            <=timing['usb_ready_ns']<timing['returned_ns'],f'{folder.name} USB')
    offset=seconds((sent+received)/2)-int(pong[2])/1000
    frames=[(e['host_ns'],m) for e in events if (m:=metrics['BOOT'].fullmatch(e['line'])) and int(m['first_frame'])]
    receipt,boot=frames[0]
    stamps={key:offset+int(boot[key])/1000 for key in metrics['BOOT_FIELDS']}
    require(len({m['probe'] for _,m in frames})==1 and boot[0] in raw
            and seconds(timing['boot_ok_ns'])<stamps['display_start']<=stamps['probe']
            <stamps['first_client']<=stamps['first_swap']<=stamps['first_frame']<=seconds(receipt)+.05,
            f'{folder.name} 显示时标')
    gui={int(m['t']):seconds(e['host_ns']) for e in events if (m:=metrics['GUI'].fullmatch(e['line']))}
    lines=raw.splitlines()

    def bracket(index):
        before=next(int(m['t']) for line in reversed(lines[:index]) if (m:=metrics['GUI'].fullmatch(line)))
        after=next(int(m['t']) for line in lines[index+1:] if (m:=metrics['GUI'].fullmatch(line)))
        require(gui[before]<gui[after] and after-before==3,f'{folder.name} 采样间隔')
        return gui[before],gui[after]

    opened=next(i for i,line in enumerate(lines) if DEBUG_OPEN.fullmatch(line))
    require(lines[opened]==f'[elish-debug] open pid={pong[1]} rc=0',f'{folder.name} 调试进程')
    low,high=bracket(opened)
    first_user=next(i for i,line in enumerate(lines) if 'unixnu-wpa_suppl[' in line and ' connected to Wi-Fi control unit' in line)
    user_low,user_high=bracket(first_user)
    gaps=[(int(m['start']),int(m['end'])) for m in metrics['GAP'].finditer(raw)
          if 0<=int(m['start'])-1000*int(boot['first_frame'])<5000000 and int(m['end'])-int(m['start'])>=10000000]
    usb=seconds(timing['usb_ready_ns'])
    require(high<seconds(sent),f'{folder.name} 已在打开设备前发送首个请求')
    result=dict(boot_ok=seconds(timing['boot_ok_ns']),**stamps,user_before=user_low,user_after=user_high,
                open_before=low,open_after=high,usb_ready=usb,first_request=seconds(sent),
                open_to_request_low=seconds(sent)-high,open_to_request_high=seconds(sent)-low,
                ping_rtt=(received-sent)/1e9,frame_received=seconds(receipt),
                frame_notice_delay=seconds(receipt)-stamps['first_frame'],returned=seconds(timing['returned_ns']))
    if gaps:
        a,b=gaps[0]
        result.update(gap_start=offset+a/1e6,gap_end=offset+b/1e6,gap=(b-a)/1e6)
    for event in events:
        if event['line'].startswith('[c3-window] event=start '):result.setdefault('window_start',seconds(event['host_ns']))
        if event['line'].startswith('[c3-window] event=end '):result.setdefault('window_end',seconds(event['host_ns']))
        if event['line']=='[c3-gui] watchdog deadline reached':result['deadline']=seconds(event['host_ns'])
    if 'reboot_request_ns' in timing:result['reboot_request']=seconds(timing['reboot_request_ns'])
    if folder.name in ('ipa33','queue23-product-identity'):
        lock,swipe,ax=(13,14,15) if folder.name=='ipa33' else (10,11,12)
        locked=read(response(lock-1,'ax'))
        response(lock,'screenshot')
        response(swipe,'swipe')
        status=read(response(ax,'ax'))
        unlocked=read(response(ax+1,'ax'))
        require(locked['locked'] is True and unlocked['locked'] is False and unlocked['visibleElements']>0
                and locked['bundle']==status['bundle']==unlocked['bundle']=='com.apple.springboard'
                and locked['pid']==status['pid']==unlocked['pid']
                and any(node['visible'] and node['enabled'] for node in status['nodes']),folder.name)
        require(raw.index('[c3] ElishUfs OS APFS volume')<raw.index('[c3-gui] t=3 '),folder.name)
        result.update(apfs_observed_by=gui[3],lock=seconds(timing['requests'][str(lock)][1]),
                      swipe=seconds(timing['requests'][str(swipe)][0]),springboard_ax=seconds(timing['requests'][str(ax)][1]),
                      unlocked=seconds(timing['requests'][str(ax+1)][1]))
        failed=[timing['requests'][str(call['seq'])] for call in calls[:lock-1]
                if call['argv'][:2]==['ax','find'] and call['status']=='ERR']
        result['ax_failed_time']=sum(end-begin for begin,end in failed)/1e9
        if folder.name=='ipa33':
            response(18,'screenshot')
            node=read(response(20,'ax'))
            action=read(response(21,'ax'))
            require(action['dispatched'] and action['action']=='press' and action['pid']==node['pid']==status['pid']
                    and action['ref']==node['nodes'][0]['ref'] and node['bundle']==action['bundle']==status['bundle'],folder.name)
            result.update(home=seconds(timing['requests']['18'][1]),press=seconds(timing['requests']['21'][1]))
    return {k:round(v,4) for k,v in result.items()}


def main(root):
    samples={name:measure(root/name) for name in RUNS}
    starts={read(root/name/'timing.json')['boot_start_ns'] for name in RUNS}
    require(len(starts)==len(RUNS),'启动记录重复')
    summary={}
    for key in ('boot_ok','probe','user_after','first_client','first_frame','frame_received','frame_notice_delay','usb_ready',
                'open_to_request_low','open_to_request_high','gap','gap_end','window_start','returned'):
        values=sorted(row[key] for row in samples.values() if key in row)
        summary[key]=dict(n=len(values),minimum=values[0],median=round(statistics.median(values),4),
                          p95=values[math.ceil(.95*len(values))-1],maximum=values[-1])
    case=samples['ipa33']
    stages={}
    prev=0
    for key in ('boot_ok','probe','apfs_observed_by','user_after','first_client','usb_ready','first_frame',
                'gap_start','gap_end','lock','unlocked'):
        delta=case[key]-prev
        require(delta>0,key)
        stages[key]=dict(seconds=round(delta,4),percent=round(100*delta/case['unlocked'],2))
        prev=case[key]
    print(json.dumps(dict(runs=len(samples),summary_s=summary,ipa33_stages=stages,samples_s=samples),indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]))

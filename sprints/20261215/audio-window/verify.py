import hashlib
import json
import os
import re
import statistics as st
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT / '.local'
WORK = LOCAL / 'audio-1412/window24'
SCRIPT = ROOT / 'scripts/elish-performance-app/verify.py'
PATCH = 'scripts/wsl/patches/elish-performance.patch'
RUNS = {'audio19-title': ('gfx-audio19', 'perf-k19', '7ed03222d62b8b8246319acfec4fbbeebec94398'),
        'audio24-title': ('gfx-window24', 'perf-k24', 'bbe3bf15fea313ed8b8989a9c216689cb24c3c12')}
STREAM = re.compile(r'\[c3-audio-stream\] stream\[3\]=(\d+) stream\[4\]=(\d+) out_late=(\d+) peak=(\d+)/(\d+)')
FLOW = re.compile(r'\[c3-audio-flow\] behind_frames=(\d+) busy=(\d+) reordered=(\d+) pending=(\d+) mask=([0-9a-f]+)')


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def require(ok, subject):
    if not ok:
        raise ValueError(str(subject))


def provenance(name, boot):
    tag, kernel, commit = RUNS[name]
    folder = LOCAL / 'images' / tag
    inputs = LOCAL / 'images' / kernel
    manifest = folder / f'{tag}.manifest.json'
    meta = json.loads(manifest.read_text())
    gate = json.loads((folder / name / 'pregate.json').read_text())
    stage = json.loads((folder / 'report.json').read_text())
    receipt = json.loads((folder / 'build-receipt.json').read_text())
    image = sha(folder / f'{tag}-debug-hil.img')
    require(f'{tag}-debug-hil.img {image}' in boot and image == meta['image_sha256'] == gate['artifacts']['candidate']
            == stage['target']['image_sha256'] == receipt['image_sha256'], tag)
    require(stage['verdict'] == gate['stage3_status'] == gate['pregate_status'] == 'PASS' and stage['blocks'] == 0, tag)
    require(meta['kernel_tag'] == kernel and meta['watchdog_image_suffix'] and 'elish-gui-probe-seconds=480' in meta['args']
            and 't970-audio=32' in meta['args'] and meta['game']['version'] == '10.1.3', tag)
    src = inputs / f'{kernel}.source.sha256'
    binary = inputs / 'kernel.macho'
    hal = LOCAL / 't970-hal-src/hal/T970AudioPlugIn.c'
    for f in (src, binary, inputs / 'inputs.sha256', hal):
        require(sha(f) == meta['inputs'][str(f.relative_to(ROOT))], f)
    require(sha(binary) == meta['kernel_sha256'] == receipt['kernel_sha256'], binary)
    patch = subprocess.check_output(['git', 'show', f'{commit}:{PATCH}'], cwd=ROOT)
    patch_sha = hashlib.sha256(patch).hexdigest()
    require(patch_sha == meta['inputs'][PATCH] and patch_sha+'  elish-performance.patch' in (inputs/'inputs.sha256').read_text().splitlines(), commit)
    part = patch[patch.index(b'diff --git a/package/T970Audio.cpp '):]
    WORK.mkdir(parents=True,exist_ok=True)
    source = subprocess.check_output(['patch','--posix','-F0','-f','-s','-o','-',LOCAL/'p2-work/T970Audio.cpp'],
                                     input=part, cwd=WORK, env=dict(os.environ, TMPDIR=str(WORK)))
    driver = hashlib.sha256(source).hexdigest()
    listing = src.read_text().splitlines()
    require(driver+'  package/T970Audio.cpp' in listing and sha(hal)+'  hal/T970AudioPlugIn.c' in listing, src)
    return dict(tag=tag, kernel=kernel, commit=commit, image=image, manifest=sha(manifest), driver=driver,
                kernel_sha256=meta['kernel_sha256'], patch=patch_sha, hal=meta['audio_hal']['sha256'])


def histogram(seq):
    return dict(sorted(Counter(str(n) for n in seq).items()))


def dist(values):
    return [round(v,3) for v in (min(values), st.median(values), st.quantiles(values,n=100,method='inclusive')[94], max(values))]


def active_stats(points):
    require(all(0 < b['t_us']-a['t_us'] < 500000 for a,b in pairwise(points)), '采样间断')
    return dict(n=len(points), interval_us=[points[0]['t_us'],points[-1]['t_us']],
                queue_ms=dist([(a['written']-a['taken'])/48 for a in points]),
                write_lead_ms=dist([(a['written']-a['timeline'])/48 for a in points]),
                send_lead_ms=dist([(a['taken']-a['timeline'])/48 for a in points]),
                unacknowledged=histogram(a['sent']-a['returned'] for a in points),
                delta={k:points[-1][k]-points[0][k] for k in ('sent','returned','errors','late','holes')})


def cold_start(rows, i, running):
    before = rows[:i]
    previous = before[-1]['sent']
    require(previous == before[-1]['returned'] and len({a['sent'] for a in before}) == 1, '起播前提交')
    first, = {a['taken']-(a['sent']-previous)*480 for a in running}
    require(first%480 == 0, '起播位置')
    # 19.2 MHz，每个主机微秒取整后的时间区间与整帧区间求交集。
    def ticks(us):
        return (us*96+4)//5
    lo = max(ticks(a['t_us'])-(a['timeline']+1)*400+1 for a in rows)
    hi = min(ticks(a['t_us']+1)-1-a['timeline']*400 for a in rows)
    require(0 <= lo <= hi, '主机时钟锚点')
    start = lo+(first-479)*400, hi+(first+1)*400-1
    prior = []
    for a in before:
        w = a.get('write_us',0)
        if w and 0 <= a['t_us']-w <= 100000:
            bounds = [(start[0]-ticks(w+1)+1)/19200,(start[1]-ticks(w))/19200]
            prior.append(dict(write_us=w,written=a['written'],first_minus_written_ms=round((first-a['written'])/48,3),
                              write_to_choice_ms=[round(v,3) for v in bounds]))
    return dict(previous_sent=previous,first_frame=first,first_active_us=running[0]['t_us'],
                choice_us=[round(v/19.2,2) for v in start],pre_running_writes=prior)


def serial(text, has_flow, base):
    groups = []
    lines = text.splitlines()
    begin,end_marker = [i for i,line in enumerate(lines,1) if line.startswith('[c3-window] event=')]
    for line_no,line in enumerate(lines,1):
        if line.startswith('[c3-audio] TERT_TDM '):
            groups.append([])
        if line.startswith('[c3-audio-stream]'):
            sent,returned,late,peak,current = map(int,STREAM.fullmatch(line).groups())
            groups[-1].append(dict(line=line_no,sent=sent,returned=returned,late=late,peak=peak,current=current))
        if line.startswith('[c3-audio-flow]'):
            row = groups[-1][-1]
            require(has_flow and 'pending' not in row, line_no)
            behind,busy,reordered,pending,mask = FLOW.fullmatch(line).groups()
            row.update(behind=int(behind), busy=int(busy), reordered=int(reordered),pending=int(pending),mask=int(mask,16))
    require(len(groups)==2 and groups[0][-1]['sent']==groups[0][-1]['returned']==base, '串口播放分段')
    sessions = []
    for previous,group in zip((0,base),groups):
        end = group[-1]
        require(all(x[k]<=y[k] for x,y in pairwise(group) for k in ('sent','returned')), '串口计数倒退')
        session = dict(n=len(group), first_line=group[0]['line'],last_line=end['line'],
                       sent=end['sent']-previous,returned=end['returned']-previous,late_max=max(r['late'] for r in group),
                       first_positive_peak_sent=next((r['sent']-previous for r in group if r['current']),None),
                       last_peak=end['current'],flow=None)
        if has_flow:
            for r in group:
                p,m = r['pending'],r['mask']
                require(p<=4 and not (m>>p) and not (m&1), r['line'])
                require(r['sent']-r['returned']==p-m.bit_count(), r['line'])
            require(all(x[k]<=y[k] for x,y in pairwise(group) for k in ('busy','reordered','behind')), '会话计数')
            session['flow'] = dict(behind_frames=end['behind'],behind_ms=round(end['behind']/48,3),
                                   first_max_line=next(r['line'] for r in group if r['behind']==end['behind']),
                                   busy=end['busy'],reordered=end['reordered'],pending=histogram(r['pending'] for r in group),
                                   masks=histogram(r['mask'] for r in group),
                                   last_two=[dict(line=r['line'],sent=r['sent'],returned=r['returned'],pending=r['pending'],
                                                  mask=r['mask'],retired_inferred=r['sent']-previous-r['pending']) for r in group[-2:]])
        sessions.append(session)
    marked = [r for r in groups[-1] if begin<r['line']<end_marker]
    errors = [n for n,line in enumerate(text.splitlines(),1) if line.startswith('[c3-audio]') and
              (' failed ' in line or 'APR command=' in line or 'configured=0' in line or 'timed out' in line)]
    return dict(pre_game=sessions[0],game_session=sessions[1],sent=end['sent'],returned=end['returned'],
                title_rows=len(marked), title_first_last_sent=[marked[0]['sent'],marked[-1]['sent']],
                title_first_last_returned=[marked[0]['returned'],marked[-1]['returned']],
                configured=len(set(re.findall(r'^\[c3-audio\] CS35L41 (\w+) .* configured=1 ',text,re.M))),
                failure_lines=errors)


def measure(name):
    folder = LOCAL/'gfx-hil'/name
    pid = int((folder/'pid.txt').read_text())
    recording, = folder.glob('*.elishperf')
    require(recording.name==(folder/'active-name.txt').read_text().strip(), name)
    proof = json.loads(subprocess.check_output([sys.executable,'-B',SCRIPT,recording]))
    require(proof['breaks']==proof['lost_total']==0, name)
    with recording.open() as f:
        header = json.loads(next(f))['session']
        samples = [r['sample'] for r in map(json.loads,f) if r['record']=='sample']
    rows = [s['audio'] for s in samples]
    on = [i for i,a in enumerate(rows) if a['state']&1]
    require(on==list(range(on[0],on[-1]+1)), '输出会话间断')
    cold = cold_start(rows,on[0],rows[on[0]:on[-1]+1])
    game = [rows[i] for i in on if samples[i].get('pid')==pid and samples[i].get('bundle')=='com.bilibili.star']
    active = [a for a in game if a['t_us']>=game[0]['t_us']+2000000 and a.get('write_us') and 0<=a['t_us']-a['write_us']<=100000]
    require(all((a['rate'],a['period_frames'],a['io_frames'],a['lead_frames'])==(48000,480,128,960) for a in active), name)
    console = folder/'console.log'
    text = console.read_text(errors='replace')
    boot = (folder/'boot.log').read_text()
    image = provenance(name,boot)
    stats = serial(text,name=='audio24-title',cold['previous_sent'])
    require('[c3-gui] watchdog deadline reached' in text and '[c3-audio] HAL union mount stage=5 status=0' in text, '看门狗或 HAL')
    recovery = boot[boot.rindex('fastboot '):]
    require(boot.count('fastboot 551038f4 product: elish')>=2 and '18d1:d00d' in recovery, '回归凭据')
    returned, = re.findall(r'^(\d\d:\d\d:\d\d) returned ',recovery,re.M)
    started = datetime.fromisoformat(header['started_utc']).astimezone(timezone(timedelta(hours=8)))
    ended = datetime.combine(started.date(),datetime.strptime(returned,'%H:%M:%S').time(),started.tzinfo)
    if ended < started:
        ended += timedelta(days=1)
    metrics = json.loads(subprocess.check_output([sys.executable,'-B','scripts/elish-run-metrics.py',console.relative_to(ROOT),
                                                 '--budget','gpu_faults=0'], cwd=ROOT))
    require(metrics==json.loads((folder/'metrics.json').read_text()), '串口指标复算')
    window, = metrics['windows']
    require(not metrics['errors'] and metrics['swaps']['t']==480 and window['name']=='musictitle', '标题窗口')
    title = [a for a in active if window['start_us']<=a['t_us']<window['end_us']]
    return dict(image=image,pid=pid,recording_us=proof['duration_us'],samples=proof['samples'],start=started.isoformat(),
                fastboot=ended.isoformat(),sha256=dict(recording=sha(recording),console=sha(console),boot=sha(folder/'boot.log')),
                counters={k:max(a[k] for a in rows) for k in ('errors','late','holes','resyncs')},
                counter_changes=[dict(start_us=a['t_us'],end_us=b['t_us'],errors=b['errors'],late=b['late'],holes=b['holes'],
                                      sent_delta=b['sent']-a['sent'],returned_delta=b['returned']-a['returned']) for a,b in pairwise(rows)
                                 if any(a[k]!=b[k] for k in ('errors','late','holes'))],
                cold=cold,active=active_stats(active),title=active_stats(title),serial=stats,
                window_us=[window['start_us'],window['end_us']], display_retires=window['retires'],
                measured_out_frames=None,acoustic_latency_ms=None)


if __name__=='__main__':
    data = {name:measure(name) for name in RUNS}
    require(len({r['image']['hal'] for r in data.values()})==1, 'HAL 变化')
    if sys.argv[1:]==['--print']:
        print(json.dumps(data,indent=2,ensure_ascii=False))
    else:
        require(data==json.loads((HERE/'measurements.json').read_text()), '实测数据不匹配')
        print('两份录制、串口、源码、镜像、回归和测量结果一致')

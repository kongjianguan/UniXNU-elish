import argparse
from collections import Counter
from datetime import datetime
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import re
import runpy
import sys

from PIL import Image, ImageStat

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HIL = ROOT / '.local/gfx-hil'
IMAGES = ROOT / '.local/images'
sys.path.insert(0, str(ROOT / 'scripts'))
LIVE = runpy.run_path(str(ROOT / 'scripts/elish-live-test.py'))
CAPTURE = runpy.run_path(str(HERE / 'capture.py'))
METRICS = LIVE['METRICS']
read = LIVE['read_json']
require = LIVE['require']
unique = LIVE['DAG']['read_unique_object']
NODE, = [node for node in read(ROOT/'NEXT_DAG_PLAN.json')['nodes'] if node['id'] == 'BOOT-STABILITY']
SPRING = 'com.apple.springboard'
OUT = HERE / 'evidence'
WATCHDOG_PATTERNS = {
    'armed': re.compile(r'^\[c3-gui\] APSS handoff .* armed=1$'),
    'start': re.compile(r'^\[c3-gui\] watchdog start duration=([0-9]+)$'),
    'deadline': re.compile(r'^\[c3-gui\] watchdog deadline reached$'),
}
KERNEL_STAMP = re.compile(r'^\[\s*([0-9]+(?:\.[0-9]+)?)\]:\s*')


def digest(path):
    require(path.resolve() == path and path.is_file(), '路径或文件类型异常 ' + path.name)
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    require(bool(re.fullmatch(r'[A-Za-z0-9_.-]+', name)) and name not in ('.', '..'), '输出路径')
    path = OUT / name
    require(path.resolve() == path and path.parent == OUT, '输出路径')
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + '\n'
    if not path.exists() or path.read_text() != text:
        pending = OUT / ('.' + name + '.pending')
        pending.write_text(text)
        pending.replace(path)
    return digest(path)


def lines(text, pattern):
    regex = re.compile(pattern)
    return [n for n, row in enumerate(text.splitlines(), 1) if regex.search(row)]


def watchdog_evidence(folder, records, console_text):
    sources = [('console', 'console.log', console_text.splitlines(), None)]
    for row in records:
        if row['status'] == 'OK' and row['argv'] and row['argv'][0] == 'klog':
            raw = (folder / row['file']).read_text(errors='replace')
            sources.append(('klog', row['file'], raw.splitlines(), row['seq']))
    grouped = {key: {} for key in WATCHDOG_PATTERNS}
    console = {key: [] for key in WATCHDOG_PATTERNS}
    for kind, name, raw_lines, seq in sources:
        for number, line in enumerate(raw_lines, 1):
            stamp = KERNEL_STAMP.match(line)
            canonical = line[stamp.end():] if stamp else line
            for key, pattern in WATCHDOG_PATTERNS.items():
                if pattern.fullmatch(canonical):
                    grouped[key].setdefault(canonical, []).append({
                        'source': kind,
                        'file': name,
                        'seq': seq,
                        'line': number,
                        'raw': line,
                    })
                    if kind == 'console':
                        console[key].append(number)
    unique = {key: sorted(lines) for key, lines in grouped.items()}
    references = {
        key: [
            {'canonical': canonical, 'references': refs}
            for canonical, refs in sorted(lines.items())
        ]
        for key, lines in grouped.items()
    }
    return sources, unique, references, console


def machine():
    source = HERE / 'hardware-sources.json'
    doc = read(source)
    require(doc.get('schema_version') == 1, '硬件来源摘要版本')
    expected = {
        'board': {'radio': 'qcom,qca6390', 'soc': 'qcom,sm8250'},
        'camera': {'cci_controllers': 2, 'sensor_nodes': 3},
        'cpu': {'architecture_nodes': 8, 'family': 'qcom,kryo', 'soc': 'sm8250', 'valid_mask': 255},
        'memory': {'managed_bytes': 5641994240},
        'panel': {'configuration': 'k81_42_02_0a', 'interfaces': 2, 'phy': 'CPHY'},
        'radio': {'chip': 'QCA6390', 'revision': 'hw2.0'},
        'sensors': {'configured_chip': 'LSM6DSO', 'identity_independently_read': False},
    }
    require(doc.get('facts') == expected, '硬件来源事实摘要')
    sources = doc.get('sources')
    require(isinstance(sources, dict) and set(sources) == {'active_tree', 'board', 'cpu_mask', 'managed_memory'},
            '硬件来源文件集合')
    for item in sources.values():
        require(isinstance(item.get('path'), str) and not Path(item['path']).is_absolute()
                and bool(re.fullmatch(r'[0-9a-f]{64}', item.get('sha256', ''))), '硬件来源记录')
    return dict(sha256=digest(source), facts=doc['facts'], sources=sources)


def verify_source_files(hardware):
    for name, item in hardware['sources'].items():
        path = ROOT / item['path']
        require(path.is_file() and path.resolve() == path, '硬件来源文件缺失 ' + name)
        require(digest(path) == item['sha256'], '硬件来源文件摘要变化 ' + name)


def requests(folder):
    records = []
    for index, line in enumerate((folder/'requests.jsonl').read_text().splitlines(), 1):
        row = json.loads(line, object_pairs_hook=unique)
        require(row['seq'] == index and isinstance(row['argv'], list) and row['argv'], '请求序号或命令缺失')
        name = row['file']
        require(Path(name).name == name and Path(name).stem == f'{index:03}', '回执文件名')
        path = folder / name
        require(digest(path) == row['sha256'], '请求内容摘要 ' + name)
        records.append(row)
    return records


def samples(folder, records):
    pings, monitors, volumes, screens, states = {}, {}, {}, {}, {}
    for record in records:
        file = folder / record['file']
        seq = record['seq']
        cmd = record['argv']
        if cmd == ['monitor-check']:
            text = file.read_text(errors='replace')
            status_line, separator, body = text.partition('\n')
            if record['status'] == 'OK':
                require(status_line in ('exit=0', 'exit=4') and separator, '监测服务诊断状态')
            elif not (status_line in ('exit=0', 'exit=4') and separator):
                continue
            doc = json.loads(body, object_pairs_hook=unique)
            health = doc.get('health') or {}
            if (doc.get('images') is True and doc.get('progress') is True
                    and doc.get('registered') is True and doc.get('registration') == 0
                    and doc.get('samples', 0) >= 2 and health.get('kernel') is True):
                monitors[seq] = {k: health.get(k) for k in CAPTURE['PRIVATE_HEALTH_KEYS']}
            continue
        if record['status'] != 'OK':
            continue
        if cmd == ['ping']:
            pings[seq] = int(re.search(r'\buptime_ms=(\d+)', file.read_text())[1])
        if cmd == ['storage-info']:
            raw = read(file)
            volume = raw['volumes']['/private/var']
            size = volume['size']
            media = [item for item in raw['media'] if item['Whole'] and item['Size'] == size and item['Writable']]
            if (raw['media_status'] == 0 and volume['filesystem'] == 'apfs' and not volume['readonly'] and media
                    and size == volume['block_size'] * volume['blocks'] == volume['volume_size'] and size > 0):
                volumes[seq] = dict(size=size, uptime_us=raw['uptime_us'])
        if cmd[0] == 'screenshot':
            scale = int(cmd[cmd.index('--scale') + 1])
            with Image.open(file) as image:
                image.load()
                require(image.format == 'PNG' and scale in (2,4), '截图格式')
                dims = sorted([side*scale for side in image.size])
                screens[seq] = dict(size=dims, contrast=round(ImageStat.Stat(image.convert('L')).stddev[0], 3),
                                    sha256=record['sha256'])
        if cmd[:2] == ['ax','status'] or cmd[:2] == ['ax','tree']:
            info = read(file)
            states[seq] = {key:info.get(key) for key in ('bundle','pid','locked','enabled','count')}
    return pings, monitors, volumes, screens, states


def inventory(text, data, metrics, image, device):
    _, monitors, volumes, screens, _ = data
    table = {}

    def item(label, model, detail, anchors, valid=True, **facts):
        positions = {name: lines(text, pattern)[:1] for name, pattern in anchors.items()}
        table[label] = dict(model=model, detail=detail, console_lines=positions, verified=bool(valid and all(positions.values())),
                            **facts)

    cpus = [n for n,h in monitors.items() if h['cpu_valid'] == 255]
    item('cpu','SM8250 系列，板级资料','设备树八个 Kryo 节点，监测服务 cpu_valid 各位对应周期计数有效的核心。',
         {'platform':'sm8250_lsm6dso_0.json'},bool(cpus), monitor_requests=cpus, expected_mask=255)
    spans = [(int(start,16),int(end,16),int(pages)) for start,end,pages in re.findall(
        r'\[elish-ram\] memory-outside start=(0x\w+) end=(0x\w+) adopted=(\d+)', text)]
    totals = re.findall(r'\[elish-ram\] memory-outside phys_base=0x\w+ window=(\d+) managed=(\d+) max_mem=(\d+) adopted=(\d+) refused=(\d+)', text)
    ram = {}
    if len(totals) == 1:
        window, managed, maximum, adopted, refused = map(int, totals[0])
        ram = dict(window=window, managed=managed, pages=adopted, refused=refused)
        valid_ram = (managed == maximum == 5641994240 == window + adopted*4096 and refused == 0
                     and sum(n for _,_,n in spans) == adopted and all(end-start == n*4096 for start,end,n in spans)
                     and all(a[1] <= b[0] for a,b in zip(sorted(spans), sorted(spans)[1:]))
                     and f'[elish-ram] watchdog=1 verified={adopted} page_bytes=4096' in text)
    else:
        valid_ram = False
    item('memory','颗粒型号未知，来源为内核页验收','容量口径为 XNU 管理字节。',
         {'summary':r'\[elish-ram\] memory-outside phys_base=', 'pages':r'\[elish-ram\] watchdog=1 verified='},valid_ram,**ram)
    item('ufs','设备型号未知，来源为 ElishUfs 与 storage-info','报告 APFS 数据卷容量，未读取 UFS 料号。',
         {'io':r'\[c3-ufs-persist\] sync-ok writes=[1-9]\d* flushes=[1-9]',
          'data':r'\[c3-ufs-persist\] data=\d+/0 .*errors=0\b'},
         bool(volumes) and len({v['size'] for v in volumes.values()}) == 1,
         volume_bytes=next((v['size'] for v in volumes.values()),None), requests=list(volumes))
    valid_shots = [i for i,v in screens.items() if v['size'] == [1600,2560] and v['contrast'] > 0]
    item('panel','K81 42 02 0a 双 DSI CPHY，来源为上游启动参数','实际核对截图尺寸与显示时钟，面板供应商未知。',
         {'clock':r'\[c3-display\].*vsync hz=120\b'}, bool(valid_shots) and metrics['swaps'].get('retired',0)>0,
         requests=valid_shots, pixels=[1600,2560], vsync_hz=metrics['scanout'].get('hz'))
    cells = {}
    for role in ('master','slave'):
        rows = re.findall(r'\[c3-battery\] '+role+r' .*? (\d+) mV .*?SoC=(\d+)% .*?DesignCap=(\d+) mAh',text)
        if rows:
            voltage, percent, capacity = map(int, rows[0])
            cells[role] = dict(mv=voltage,percent=percent,design_mah=capacity)
    item('battery','电芯型号未知，来源为两路电量计','分别列出主、副读数。',
         {'master':r'\[c3-battery\] master ', 'slave':r'\[c3-battery\] slave ', 'published':'IOPMPowerSource published'},
         len(cells)==2 and all(v['mv']>0 and 0<=v['percent']<=100 and v['design_mah']==4300 for v in cells.values()),cells=cells)
    item('radio','QCA6390 hw2.0','Wi-Fi PCIe 标识及蓝牙控制器就绪，未检查联网或配对能力。',
         {'pci':'PCIe endpoint vendor=0x17cb device=0x1101', 'wifi':r'\[c3-wifi\] qca6390 hw2\.0',
          'bt':r'\[c3-bt\] controller ready', 'soc':'QCA SOC Version  :0x400a0200'})
    item('camera','模组型号未知，来源为上游 elish 设备树','两个 CCI 控制器，三个 cam-sensor 配置节点。只核对板型与配置，未验证模组在位或拍摄能力。',
         {}, device and image['watchdog_image_suffix'], scope='board_configuration',
         runtime_probe_lines=lines(text,r'\[elish-camera\]')[:3],sensor_nodes=[0,1,2],capture_verified=False)
    item('sensors','LSM6DSO 配置，芯片身份未直接读取','配置文件、加速度和角速度实际 HID 报告。',
         {'config':'sm8250_lsm6dso_0.json', 'accel':r'SSC accel #[1-9]\d* .*HID=1', 'gyro':r'SSC gyro #[1-9]\d* .*HID=1'})
    return table


def host_seconds(value):
    stamp = datetime.strptime(value, '%H:%M:%S')
    return (stamp.hour * 60 + stamp.minute) * 60 + stamp.second


def host_log(text, manifest, rows):
    candidate = manifest['image_sha256']
    clocks = {}
    devices = []
    boots, commands, returns = [], [], []
    previous = None
    day = 0
    for line in text.splitlines():
        start = re.match(r'^(\d\d:\d\d:\d\d) (.*)', line)
        if not start:
            continue
        seconds = host_seconds(start[1])
        if previous is not None and seconds < previous:
            day += 86400
        previous = seconds
        now = (day + seconds)*1000
        body = start[2].strip()
        if body.endswith(manifest['image'] + ' ' + candidate):
            commands.append(now)
        if body.startswith("Sending 'boot.img'"):
            boots.append(now)
        if body.startswith('fastboot ' + LIVE['SERIAL'] + ' product: elish'):
            devices.append(now)
        if body.startswith('returned '):
            returns.append((now,float(body.split()[1])))
        req = re.match(r"^(\d+) (usb|tcp) \['([^']+)'(?:, '[^']+')?\] (\d+) (\w+)\b",body)
        if req:
            seq = int(req[1])
            require(seq not in clocks and 1<=seq<=len(rows), '主机请求编号')
            row = rows[seq-1]
            require((row['transport'],row['argv'][0],row['ms'],row['status']) ==
                    (req[2],req[3],int(req[4]),req[5]), '请求与主机日志不符')
            clocks[seq] = now
    require(len(commands)==len(boots)==1 and text.count("Sending 'boot.img'")==1
            and len(re.findall(r'^Booting\s+OKAY',text,re.M))==1, '启动次数或启动成功凭据缺失')
    require(len(devices)==2 and text.count("['18d1:d00d']")==2 and len(returns)==1,
            '缺少两次产品、USB 及返回确认')
    start, ok = commands[0], boots[0]
    end, elapsed = returns[0]
    require(devices[0]<=start<=ok<devices[1]<=end and abs(end-ok-elapsed*1000)<=1150,
            '自动返回时间不符')
    require(not any(q['argv'][0] in ('reboot','shutdown') for q in rows), '发现主动重启命令')
    return dict(start=start,ok=ok,end=end,elapsed_ms=round(elapsed*1000),clocks=clocks)


def timing(folder, host, records):
    path = folder/'timing.json'
    if not path.exists():
        return None
    item = read(path)
    begin, ok, end = [item[name] for name in ('boot_start_ns','boot_ok_ns','returned_ns')]
    require(all(type(x) is int and x>0 for x in (begin,ok,end)) and begin<ok<end, '单调时钟顺序')
    require(abs((end-ok)/1e6-host['elapsed_ms'])<=1500, '返回时间与单调时钟不符')
    previous = ok
    for row in records:
        seq = row['seq']
        sent, done = item['requests'][str(seq)]
        require(type(sent) is int and type(done) is int and previous<=sent<=done<=end,
                '主机命令时间顺序')
        require((done-sent)/1e6 + 2 >= row['ms'], '命令采集时段不足')
        require(abs((done-begin)/1e6 - (host['clocks'][seq]-host['start'])) <= 1500, '请求主机时标不符')
        previous = done
    return item


def desktop(data, marks, host, clock, records):
    pings, monitors, _, screens, states = data
    allowed = {'ping','monitor-check','klog','ax','screenshot','window-start','window-end','storage-info','ps','ioreg'}
    candidates = []
    for m, health in monitors.items():
        if not (health['bundle'] in (None, '', SPRING) and health['screen_sequence'] > 0
                and health['cpu_valid'] == 255):
            continue
        ax = [i for i,s in states.items() if s['bundle']==SPRING and s.get('pid',0)>1 and
              (s['locked'] is False or records[i-1]['argv'][:2]==['ax','tree'])]
        for s, shot in screens.items():
            if shot['size'] != [1600,2560] or shot['contrast']<=0:
                continue
            for unlocked in ax:
                start, stop = min(m,s,unlocked),max(m,s,unlocked)
                if any(q['argv'][0] not in allowed or q['argv'][0]=='ax' and q['argv'][1] not in ('tree','status','close')
                       for q in records[start-1:stop]):
                    continue
                if any(state.get('locked') or state.get('bundle') not in (None,SPRING)
                       for i,state in states.items() if start<=i<=stop):
                    continue
                if any(not ((h['bundle'] in (None,SPRING) and h.get('home_covered') is not True)
                            and h.get('screen_sequence',0) > 0 and h.get('cpu_valid') == 255)
                       for i,h in monitors.items() if start<=i<=stop):
                    continue
                before = max((q for q in pings if q<start),default=None)
                after = min((q for q in pings if q>stop),default=None)
                if not before or not after or any(q not in host['clocks'] for q in (before,after,stop)):
                    continue
                low, high = pings[before],pings[after]
                if not (marks['display_start']<=marks['first_frame']<=high and high>low):
                    continue
                candidate = dict(monitor=m, screenshot=s, ax=unlocked, sha256=shot['sha256'],
                                 ping_before=before, ping_after=after, uptime_ms=[low,high],
                                 display_relative_ms=[low-marks['display_start'],high-marks['display_start']])
                if clock:
                    def span(seq):
                        return [(value-clock['boot_start_ns'])/1e6 for value in clock['requests'][str(seq)]]
                    offset_min = max(pings[i]-span(i)[1] for i in (before,after))
                    offset_max = min(pings[i]+1-span(i)[0] for i in (before,after))
                    require(offset_min<=offset_max+5, '设备和主机时钟增量不一致')
                    require(offset_max>=0 and marks['first_frame']>=offset_min-5, '采样来自错误启动周期')
                    elapsed = math.ceil(span(stop)[1])
                    require(elapsed>=marks['first_frame']-offset_max-5, '桌面确认早于显示首帧')
                    candidate.update(desktop_ms=elapsed, basis='host_monotonic_boot_command',
                                     uptime_origin_range_ms=[round(offset_min,3),round(offset_max,3)],
                                     after_boot_ok_ms=math.ceil((clock['requests'][str(stop)][1]-clock['boot_ok_ns'])/1e6))
                else:
                    # boot.log 仅保留整秒，取误差上界。
                    ms = host['clocks'][stop]-host['start']+1000
                    require(abs(high-low-(host['clocks'][after]-host['clocks'][before]))<=
                            1001+records[before-1]['ms']+records[after-1]['ms'], '主机与设备时间增量不一致')
                    candidate.update(desktop_ms=ms,basis='host_log_upper_bound',
                                     after_boot_ok_ms=host['clocks'][stop]-host['ok']+1000)
                require(0<candidate['desktop_ms']<=host['end']-host['start']+1000,'桌面时标越界')
                candidates.append(candidate)
    return min(candidates,key=lambda c:c['desktop_ms'],default=None)


def evidence(name, tag, session=None):
    require(all(re.fullmatch(r'[a-zA-Z0-9_-]+',token) for token in [name,tag]), '标签')
    folder = HIL/name
    image_dir = IMAGES/tag
    manifest = read(image_dir/(tag+'.manifest.json'))
    require(manifest['image']==tag+'-debug-hil.img' and manifest['watchdog_image_suffix'] is True,
            '需要带看门狗的候选')
    image = image_dir/manifest['image']
    require(digest(image)==manifest['image_sha256'],'候选文件摘要')
    duration, = [int(a.split('=')[1]) for a in manifest['args'] if a.startswith('elish-gui-probe-seconds=')]
    require(duration>0, '看门狗时长')
    gate_path = image_dir/name/'pregate.json'
    gate = read(gate_path)
    require(gate['artifacts']['candidate']==manifest['image_sha256'] and gate['status']=='PASS','启动门禁候选')
    console = folder/'console.log'
    text = console.read_text(errors='replace')
    raw = (folder/'boot.log').read_text(errors='replace')
    rows = requests(folder)
    data = samples(folder,rows)
    host = host_log(raw,manifest,rows)
    clock = timing(folder,host,rows)
    if clock is None:
        issues = ['缺少主机单调时钟 timing.json，不能定稿精确桌面耗时']
    else:
        issues = []
    metrics = METRICS['measure'](console,text)
    issues.extend(metrics['errors'])
    issues.extend(METRICS['check_budgets'](metrics,['gpu_faults=0']))
    marks = metrics['boot_ms']
    inventory_rows = inventory(text,data,metrics,manifest,True)
    missing = [name for name,item in inventory_rows.items() if not item['verified']]
    if missing:
        issues.append('缺少硬件读取 ' + ', '.join(missing))
    ready = desktop(data,marks,host,clock,rows)
    if not ready:
        issues.append('缺少同一桌面的监测、解锁、截图与前后时标')
    wd_sources, wd_unique, wd_references, wd_console = watchdog_evidence(folder, rows, text)
    markers_ok = all(len(wd_unique[key]) == 1 for key in WATCHDOG_PATTERNS)
    if markers_ok and wd_unique['start'] and int(
            WATCHDOG_PATTERNS['start'].fullmatch(wd_unique['start'][0])[1]) != duration:
        markers_ok = False
    if markers_ok:
        canonical = {key: wd_unique[key][0] for key in WATCHDOG_PATTERNS}
        armed_start_same_source = False
        for kind, name, raw_lines, seq in wd_sources:
            positions = {}
            for number, line in enumerate(raw_lines, 1):
                stamp = KERNEL_STAMP.match(line)
                body = line[stamp.end():] if stamp else line
                for key in WATCHDOG_PATTERNS:
                    if body == canonical[key]:
                        positions.setdefault(key, number)
            if 'armed' in positions and 'start' in positions and positions['armed'] < positions['start']:
                armed_start_same_source = True
            for first, second in (('armed', 'start'), ('start', 'deadline'), ('armed', 'deadline')):
                if first in positions and second in positions and positions[first] >= positions[second]:
                    markers_ok = False
        markers_ok = markers_ok and armed_start_same_source and bool(wd_unique['deadline'])
    if not markers_ok:
        issues.append('需要完整且顺序正确的看门狗交接、启动和截止行')
    if metrics['swaps'].get('t',0)<duration-3 or host['elapsed_ms']<duration*1000:
        issues.append('自动恢复时间覆盖不足')
    if session:
        LIVE['check_gate'](NODE,session,gate)
        report = METRICS['measure'](console,text)
        violations = METRICS['check_budgets'](report,['gpu_faults=0'])
        require(not report['errors'] and not violations,
                f'{console.name} 指标异常 {report["errors"][:3] + violations}')
        if wd_console['armed'] and wd_console['start']:
            LIVE['check_telemetry'](NODE,console,session)
        else:
            require(markers_ok, '串口与已验证 klog 都未确认看门狗启用或时长与镜像配置不符')
            require(report['swaps']['t'] >= duration - 3, '串口没有覆盖看门狗截止前的最后一个采样周期')
        require(session['image']['artifacts']['candidate']==manifest['image_sha256'] and
                session['image']['watchdog_seconds']==duration, '会话镜像或时长不符')
        require(datetime.fromisoformat(session['created_at']).timestamp() <= (folder/'boot.log').stat().st_birthtime,
                '启动早于会话')
    else:
        issues.append('历史资料，未绑定正式启动会话')
    files = {f.name:digest(f) for f in [console,folder/'boot.log',folder/'requests.jsonl',gate_path]}
    for kind, name, raw_lines, seq in wd_sources:
        if kind == 'klog':
            files[f'klog_{seq:03}_{name}'] = digest(folder / name)
    if clock:
        files['timing.json'] = digest(folder/'timing.json')
    return dict(run=name,tag=tag,image_sha256=manifest['image_sha256'],raw_sha256=files,invalid=issues,
                inventory=inventory_rows,verified_categories=8-len(missing),boot_ms=marks,
                first_frame_from_display_ms=metrics['derived_ms']['display_start_to_first_frame'],
                ping_from_display_ms={str(k):v-marks['display_start'] for k,v in data[0].items()},
                watchdog=dict(seconds=duration,console_lines=wd_console,
                              evidence_lines=wd_unique,evidence_references=wd_references,
                              klog_sources=[f'klog_{seq:03}_{fname}' for kind,fname,_,seq in wd_sources if kind=='klog'],
                              last_sample=metrics['swaps']['t'],returned_ms=host['elapsed_ms']),
                desktop=ready,requests=len(rows),host_range_ns=[clock['boot_start_ns'],clock['returned_ns']] if clock else None)


def aggregate(session_path, session, rows, hardware):
    require(len(rows)>=20 and all(not row['invalid'] for row in rows),'需要至少 20 个完整连续轮次')
    require(len({row['image_sha256'] for row in rows})==1,'镜像不一致')
    for k in ('console.log','boot.log','requests.jsonl'):
        require(len({row['raw_sha256'][k] for row in rows})==len(rows),'重复证据 '+k)
    require(all(row['host_range_ns'] for row in rows),'完整复算需要主机单调时钟')
    require(all(a['host_range_ns'][1] < b['host_range_ns'][0] for a,b in zip(rows,rows[1:])), '顺序或时段异常')
    require(len({row['inventory']['ufs']['volume_bytes'] for row in rows})==1,'数据卷容量变化')
    elapsed = sorted(row['desktop']['desktop_ms'] for row in rows)
    rank = math.ceil(0.95*len(rows))
    metrics = dict(consecutive_boots=len(rows), automatic_returns=sum(bool(r['watchdog']['evidence_lines']['deadline']) for r in rows),
                   inventory_categories=min(r['verified_categories'] for r in rows),desktop_p95_ms=elapsed[rank-1],
                   boot_failures=sum(bool(r['invalid']) for r in rows),
                   false_capabilities=sum(not item['verified'] for r in rows for item in r['inventory'].values()))
    failures = []
    for key, rule in NODE['metric_rules'].items():
        try:
            LIVE['check_rule'](key,metrics[key],rule)
        except ValueError as exc:
            failures.append(str(exc))
    label = session['run_id'] + '-audit'
    logs = save(label+'.log',dict(session_sha256=digest(session_path),hardware=hardware,rounds=rows,
                                  sorted_desktop_ms=elapsed,rank=rank,failures=failures))
    save(label+'.json',dict(log_sha256=logs,metrics=metrics,failures=failures))
    print(metrics)
    require(not failures, '指标未达到验收要求')


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--tag',required=True)
    parser.add_argument('--session',type=Path)
    parser.add_argument('--series',help='连续编号的公共前缀，从 01 开始')
    parser.add_argument('--verify-sources',action='store_true',help='额外核对当前工作区中的上游硬件来源文件摘要')
    parser.add_argument('runs',nargs='*')
    args = parser.parse_args()
    session = None
    session_file = None
    if args.session:
        session_file = args.session.absolute()/'session.json'
        session = read(session_file)
        require(session['suite_id']=='release-gate' and 'BOOT-STABILITY' in session['ready'] and
                not session['attended_no_watchdog'] and session['image'], '会话未就绪')
    names = args.runs
    if args.series:
        require(session and not names and re.fullmatch('[a-zA-Z0-9_-]+',args.series), '序列需要会话与前缀')
        names = sorted(x.name for x in HIL.iterdir() if x.is_dir() and x.name.startswith(args.series))
        require(names==[f'{args.series}{i:02d}' for i in range(1,len(names)+1)], '轮次缺失或存在额外尝试')
    require(names,'请指定轮次')
    hardware = machine()
    if args.verify_sources:
        verify_source_files(hardware)
    rows = []
    for name in names:
        row = evidence(name,args.tag,session)
        rows.append(row)
        save(name+'.json',row)
        print(name,'verified',row['verified_categories'],'desktop',row['desktop'],'issues',row['invalid'])
    if args.series:
        aggregate(session_file,session,rows,hardware)
    require(not any(row['invalid'] for row in rows),'核验未通过')


if __name__ == '__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError,IndexError) as error:
        print('BLOCK',error)
        sys.exit(2)

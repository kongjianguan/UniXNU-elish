import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import runpy
import sys
import tomllib

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
UI = runpy.run_path(str(HERE.parent / 'elish-performance-ui/verify.py'))
LOCAL, BUNDLE, ANALYZER = UI['LOCAL'], UI['BUNDLE'], UI['ANALYZER']
require, read, lines, digest, small = (UI[k] for k in ('require', 'read', 'lines', 'digest', 'small'))
TAG = 'gfx-scene38'
RUN = LOCAL / 'gfx-hil/ui38-scene'
GAME = 'com.bilibili.star'
PID = 285
RESULT = HERE / 'process-results.json'
ERRORS = {45: 'AX input value not confirmed: Input/output error', 47: 'AX expected one match, got 0',
          106: 'AX target unavailable'}
PAGES = {
    'overview': [11], 'process_list': [14, 18, 22], 'search': [38, 46], 'detail': [41],
    'memory_sort': [52, 54], 'filter_menu': [56, 58], 'uid_group': [60], 'trend': [67], 'cursor': [69],
    'hud': [72], 'game': [75], 'landscape_apps': [77, 80], 'replay': [104, 108],
}


def signed_payload(image, meta):
    tools = LOCAL / 'dag-bangdream/passlog-pack'
    scripts = [tools / file for file in ('unpack_bootimg.py', 'addon-add-dir.py', 'pack-b2-daily-addon.py')]
    for script in scripts:
        require(digest(script) == meta['inputs'][str(script.relative_to(UI['ROOT']))], '镜像读取工具摘要不一致')
    boot, addon, daily = (runpy.run_path(str(script)) for script in scripts)
    sys.path.insert(0, str(LOCAL / 'elish-display/sprint-20261130/hil-run10/audit-tools/python'))
    from pyfatfs.PyFatFS import PyFatFS
    sys.path.pop(0)

    # 复用打包时的解析器，只记录区段位置，直接从原镜像以只读方式访问 FAT。
    offsets = {}

    def section(offset, size, stream, filename):
        require(0 < offset < offset + size <= image.stat().st_size, '镜像区段越界')
        offsets[Path(filename).name] = offset

    unpack = boot['unpack_boot_image']
    unpack.__globals__['extract_image'] = section
    with image.open('rb') as stream:
        header = unpack(stream, str(image.parent))
    require(header.boot_magic == 'ANDROID!' and 'ramdisk' in offsets, '启动镜像格式异常')
    kernel = 'EFI/UniXNU/Payloads/kernel.macho'
    with PyFatFS(str(image), offset=offsets['ramdisk'], read_only=True) as fs:
        class PayloadPath(PurePosixPath):
            def read_bytes(self):
                return fs.readbytes(str(self))

        artifacts = {p.removeprefix('/'): hashlib.sha256(fs.readbytes(p)).hexdigest() for p in fs.walk.files()}
        require(artifacts == meta['payload'] and b'[elish-boot] wdt early arm' in fs.readbytes(kernel),
                '镜像文件或早期看门狗不匹配')
        require(tomllib.loads(fs.readtext('EFI/UniXNU/unixnu.toml')) == meta['boot_configuration'], '启动参数读回不符')
        modules, trusted = daily['trust_hashes'](PayloadPath(kernel + '.trustcache'))
        reader = addon['read']
        reader.__globals__['Path'] = PayloadPath
        entries = reader(kernel + '.gpuaddon')
    files = {key: data for key, mode, data in entries}
    require(len(files) == len(entries) == meta['addon_files'], '镜像附加文件数量不一致')
    monitor = meta['monitor']
    app = 'ElishPerformance.app/ElishPerformance'
    daemon = 'elish-performanced'
    require(plistlib.loads(files['apps/ElishPerformance.app/Info.plist'])['CFBundleIdentifier'] == BUNDLE,
            '监测应用标识不一致')
    for key, prefix in ((app, 'apps/'), (daemon, 'bin/'), ('local.elish.performanced.plist', 'daemons/')):
        require(hashlib.sha256(files[prefix + key]).hexdigest() == monitor['sha256'][key], '监测程序读回摘要不符')
    binary_hash = daily['executable_cdhash']
    cache_directory = daily['signed_slots'](files['xpc/launchd.plist.sig'])[0]
    hashes = dict(app=binary_hash(files['apps/' + app], expected_shift=12),
                  daemon=binary_hash(files['bin/' + daemon], expected_shift=12),
                  cache=daily['cdhash'](cache_directory, files['xpc/launchd.plist']),
                  metal=daily['verify_metal_bundle'](files, expect_frontend_publish=False),
                  turnip=binary_hash(files[daily['METAL_BUNDLE'] + 'libvulkan_freedreno.dylib'], expected_shift=12))
    require(hashes == dict(app=monitor['app_cdhash'], daemon=monitor['daemon_cdhash'], cache=monitor['cache_cdhash'],
                           metal=meta['cdhash'], turnip=meta['turnip_cdhash']) and
            set(hashes.values()) <= daily['trust_module_hashes'](modules[-1]) <= trusted, '代码签名与信任模块不一致')
    return dict(cdhash=hashes, trust_modules=len(modules), payload_files=len(artifacts), addon_files=len(entries),
                app_sha256=monitor['sha256'][app], service_sha256=monitor['sha256'][daemon])


def verify_gate(tag, folder, sha):
    name = folder.name
    package = LOCAL / 'images' / tag
    files = [tag + '.manifest.json', 'build-receipt.json', 'invariants-receipt.json', 'report.json',
             name + '/pregate.json', name + '/status.json']
    meta, build, invariants, report, gate, status = (read(package / path) for path in files)
    recipe = tomllib.loads(small(package / 'release-recipe.toml').read_text())
    hashes = {path: digest(package / path) for path in files + ['release-recipe.toml']}
    target = report['target']
    image = package / (tag + '-debug-hil.img')
    require(image.resolve() == image and image.is_file() and meta['tag'] == tag and meta['watchdog_image_suffix'] and
            image.name == target['image'] == meta['image'] and
            image.stat().st_size == target['image_bytes'] == meta['image_bytes'], '镜像身份、类型或大小异常')
    with image.open('rb') as stream:
        candidate = hashlib.file_digest(stream, 'sha256').hexdigest()
    require(candidate == sha ==
            gate['artifacts']['candidate'] == meta['image_sha256'] == build['image_sha256'] == target['image_sha256']
            == invariants['candidate_sha256'], '镜像 SHA-256 与门禁记录不一致')
    require(hashes['release-recipe.toml'] == gate['artifacts']['recipe'] == build['recipe_sha256'] ==
            invariants['recipe_sha256'] == report['recipe_sha256'] and gate['artifacts']['baseline'] ==
            build['baseline_sha256'] == invariants['baseline_sha256'] == meta['baseline_sha256'] ==
            report['baseline']['image_sha256'], '基线或配方不符')
    require(gate['status_sha256'] == hashes[name + '/status.json'] and gate['status_ts'] == status['ts'] and
            status['device']['serial'] == '551038f4' and status['device']['mac_fb'] == 'fastboot' and
            gate['tier'] == 'tier_2' and gate['phase'] == 'pre_review' and
            gate['status'] == gate['pregate_status'] == gate['stage3_status'] == 'PASS', '门禁状态不符')
    require([r['step'] for r in gate['checks']] == UI['GATE_STEPS'] and
            all(r['status'] == 'PASS' and r['returncode'] == 0 for r in gate['checks']), '门禁项目未全部通过')
    for receipt in (report, invariants):
        require(receipt['verdict'] == 'PASS' and receipt['blocks'] == 0 and receipt['checks'] and
                all(r['verdict'] == 'PASS' for r in receipt['checks']), '构建或一致性检查未全部通过')
    require({'monitor trust module', 'trust readback', 'Metal readback', 'Turnip readback', 'service readback',
             'watchdog readback'} <= {row['rule'] for row in report['checks']}, '签名或读回检查缺失')
    inputs = {key: item['sha256'] for key, item in recipe['input'].items()}
    require(inputs == dict(meta['inputs'], baseline=meta['baseline_sha256']) and
            all(inputs['.local/scene-app/' + key] == value for key, value in meta['monitor']['sha256'].items()),
            '构建输入与监测组件不匹配')
    require(target['artifacts'] == meta['payload'] and meta['kernel_sha256'] == build['kernel_sha256'] ==
            target['artifacts']['EFI/UniXNU/Payloads/kernel.macho'] and
            build['components'].keys() == recipe['component'].keys(), '组件清单或内核摘要不一致')
    patches = {}
    for key, component in build['components'].items():
        require(component['sha256'] == target['artifacts'][key], '组件摘要不一致')
        for kind in ('scripts', 'patches'):
            refs = component[kind]
            require([r['id'] for r in refs] == recipe['component'][key].get(kind, []) and
                    all(inputs[r['id']] == r['sha256'] for r in refs), '组件依赖不一致')
            if kind == 'patches':
                patches.update({r['id']: r['sha256'] for r in refs})
    require(not invariants['partial_patches_allowed'] and invariants['verified_patch_sha256'] == patches and
            len(patches) == gate['verified_patch_count'] == gate['closed_inventory_count'] ==
            invariants['verified_patch_count'] == invariants['closed_inventory_count'], '补丁清单不完整')
    display = {'drivers/AdrenoMetal/bridge/metal-display-pass.patch',
               'drivers/AdrenoMetal/bridge/translator-display-pass.patch'} if tag == 'gfx-scene48' else set()
    common = sorted(patches.keys() - display)
    require(display <= patches.keys() and len(common) == 54 and
            hashlib.sha256('\n'.join(common).encode()).hexdigest() ==
            'f96ae13715f4c8b9b8278f7ef008593de1ca1e00ee8e36520efe523fb0869e93', '构建补丁集合异常')
    config = meta['boot_configuration']
    entry, = [e for e in config['entry'] if e['id'] == 'xnu']
    watchdog = recipe['boot_args']['variant']['-debug-hil.img']['elish-gui-probe-seconds']
    require(config == target['boot_configuration'] and config['boot']['default'] == 'xnu' and
            entry['args'].split() == meta['args'] and watchdog == 'elish-gui-probe-seconds=480' and
            [x for x in meta['args'] if x.startswith('elish-gui-probe-seconds=')] == [watchdog] and
            {'vsync=120', 'vsync-fixed=1', 'dpu-scanout=2'} <= set(meta['args']), '显示或看门狗配置不一致')
    log = small(LOCAL / 'gfx-work' / (name + '.gate.log'))
    text = log.read_text(errors='replace')
    require('ELISH_GATE PASS' in text and 'PREGATE_STATUS=PASS tier=tier_2 phase=pre_review' in text, '缺少机器门禁记录')
    boot = small(folder / 'boot.log').read_text().splitlines()
    device, identifier = 'fastboot 551038f4 product: elish', "['18d1:d00d']"
    require([i for i, row in enumerate(boot) if row.endswith(device)] == [0, len(boot) - 3] and
            [i for i, row in enumerate(boot) if row.endswith(identifier)] == [1, len(boot) - 2] and
            boot[2].endswith(f'/{tag}/{image.name} {candidate}') and
            f"Sending 'boot.img' ({image.stat().st_size // 1024} KB)" in boot[3] and 'OKAY' in boot[3] and
            re.fullmatch(r'Booting\s+OKAY .*', boot[4]), '启动或返回 fastboot 身份不匹配')
    ready, = [row[:8] for row in boot if row.endswith(' USB ready')]
    returned = re.fullmatch(r'(\d\d:\d\d:\d\d) returned (\d+\.\d+)', boot[-1])
    require(returned and boot[0][:8] < ready < returned[1] == boot[-3][:8] and float(returned[2]) > 480,
            '缺少启动及自动恢复时间')
    return dict(image=image.name, image_sha256=candidate, image_bytes=image.stat().st_size, image_rehashed=True,
                signatures=signed_payload(image, meta), kernel_sha256=meta['kernel_sha256'], kernel=meta['kernel_tag'],
                git_head=gate['git_head'], tier=gate['tier'], phase=gate['phase'], pregate=gate['pregate_status'],
                stage3=gate['stage3_status'], steps=UI['GATE_STEPS'], build_checks=len(report['checks']),
                invariant_checks=len(invariants['checks']), patches=len(patches), inputs=len(inputs),
                receipts=hashes, gate_log_sha256=digest(log), watchdog_s=480, fastboot='551038f4 elish 18d1:d00d',
                before=boot[0][:8], usb_ready=ready, returned=returned[1], elapsed_s=float(returned[2]))


def recording():
    path, = RUN.glob('*.elishperf')
    require(small(RUN / 'active-name.txt').read_text().strip() == path.name and
            int(small(RUN / 'pid.txt').read_text()) == PID, '本次录制或 PID 不一致')
    before, after = (set(small(RUN / name).read_text().splitlines()) for name in ('002.txt', '007.txt'))
    require(after - before == {path.name} and not before - after, '录制目录变化不一致')
    prefix = small(RUN / '008.txt').read_bytes()
    with small(path).open('rb') as stream:
        require(len(prefix) == 2048 and prefix == stream.read(len(prefix)), 'USB 读取的文件头不匹配')
    proof = ANALYZER['verify'](path)
    rows = list(lines(path))
    session, footer = rows[0]['session'], rows[-1]
    samples = [row['sample'] for row in rows if row['record'] == 'sample']
    require(session['id'] == path.stem and proof['samples'] == len(samples) == 973 and
            proof['lost_total'] == proof['breaks'] == 0 and proof['duration_us'] == 243099726 and
            rows[0]['device']['period_us'] == 250000, '录制身份、时长或完整性不匹配')
    require(all(b['seq'] == a['seq'] + 1 and b['t_us'] > a['t_us'] and b['t_us'] - b['span_us'] == a['t_us']
                for a, b in zip(samples, samples[1:])), '采样序号或时钟不连续')
    require(all(not s.get('gap_us') and not s.get('screen_overrun') and not s['touch'].get('overrun')
                for s in samples), '触摸或屏幕采样缺失')
    app = [s for s in samples if s.get('bundle') == BUNDLE]
    game = [s for s in samples if s.get('bundle') == GAME]
    require(all(s['pid'] == PID and s['foreground_source'] == 'layout' and s['hz'] == 120 and
                not s.get('app_frames') for s in app), '监测应用前台或显示来源异常')
    require(len(app) + len(game) == len(samples) - 1 and not samples[0].get('pid') and
            all(s['pid'] == 347 and s['orientation'] == 3 for s in game) and
            game[-1]['seq'] - game[0]['seq'] + 1 == len(game) and app[-1]['orientation'] == 3,
            '前台应用或横屏方向不匹配')
    report = path.with_suffix('.elishperf.screen.json')
    measured = ANALYZER['analyze'](path, None, 0, None, None, pid=PID, source='screen', target_fps=120)
    require(json.loads(json.dumps(dict(recording=proof, **measured))) == read(report) and
            measured['segments'] == 2 and measured['selected_samples'] == sum('screen_frames' in s for s in app),
            '本机监测应用的屏幕报告复算不一致')
    bounds = [{k: sample.get(k) for k in ('seq', 't_us', 'screen_sequence', 'pid', 'orientation', 'fps_source')}
              for sample in (samples[0], samples[-1])]
    info = dict(file_sha256=digest(path), file_bytes=path.stat().st_size, body=proof,
                started_us=session['started_us'], ended_us=footer['ended_us'], started_utc=session['started_utc'],
                ended_utc=footer['ended_utc'], first=bounds[0], last=bounds[1], pid=PID, foreground_samples=len(app),
                screen_samples=measured['selected_samples'], screen_segments=measured['segments'],
                screen_report_sha256=digest(report),
                game=dict(pid=game[0]['pid'], samples=len(game), first_seq=game[0]['seq'], last_seq=game[-1]['seq'],
                          first_us=game[0]['t_us'], last_us=game[-1]['t_us'], orientation=3,
                          app_samples=sum(s.get('fps_source') == 'app' for s in game)))
    return path, samples, info


def requests(record):
    ledger = RUN / 'requests.jsonl'
    # 以人工逐张核对时的清单为依据，同时约束每条命令、参数及原始回执。
    require(digest(ledger) == '37cacc84274ecdfd24e90022ac469b189de8b4c69c3c9cde1a63a9abd88ab18d', '协议清单已变化')
    rows = list(lines(ledger))
    require(len(rows) == 110, '请求总数异常')
    files, trees, buttons, failures, shots = {}, {}, {}, [], {}
    opened = []
    for seq, row in enumerate(rows, 1):
        words = row['argv']
        action = words[0]
        transport = 'usb' if seq < 35 and seq != 12 else 'tcp'
        status = 'ERR' if seq in ERRORS else 'OK'
        suffix = 'txt' if status == 'ERR' else {'ax': 'json', 'screenshot': 'png'}.get(action, 'txt')
        require(row['seq'] == seq and row['file'] == f'{seq:03d}.{suffix}' and row['status'] == status and
                row['transport'] == transport and row['ms'] >= 0, f'请求序号、协议或状态不匹配 {seq}')
        path = RUN / row['file']
        files[path.name] = digest(path)
        require(row['sha256'] == files[path.name], f'回执 SHA-256 不一致 {seq}')
        if status == 'ERR':
            error = path.read_text().strip()
            require(action == 'ax' and error == ERRORS[seq], f'失败原因变化 {seq}')
            failures.append(dict(request=seq, action=words[1], reason=error, transport=transport))
        elif action == 'ax':
            if words[1] in ('tree', 'input'):
                result = read(path)
                require(result['bundle'] == BUNDLE and result['pid'] == PID, 'AX 前台进程不符')
                if words[1] == 'tree':
                    require(result['count'] == len(result['nodes']) > 0, 'AX 节点计数不符')
                    trees[seq] = result['nodes']
                else:
                    require(seq == 37 and words[2:] == ['ElishPerformance', '--bundle', BUNDLE, '--type',
                            'TextEntry', '--editing', 'true'] and result['action'] == 'input' and
                            result['verified'] and result['dispatched'], '搜索输入缺少读回')
            else:
                reply = UI['ax_reply'](row, path, PID, record.name)
                if reply and reply['action'] == 'press':
                    buttons[seq] = reply['label']
        elif action == 'screenshot':
            require(words[1:3] == ['--scale', '2'], '截图比例变化')
            shot = UI['screenshot'](path, seq >= 75)
            shots[seq] = shot['rgb_sha256']
        elif action == 'open-app':
            require(path.read_text().strip() == 'opened via FBSSystemService(unlock): ' + words[1], '应用启动失败')
            opened.append(words[1])
        elif action == 'tap':
            x, y, ms = words[1:]
            require(path.read_text().strip() == f'tap ok x={x} y={y} hold_ms={ms}', f'点击回执不符 {seq}')
        elif action in ('window-start', 'window-end'):
            require(path.read_text().strip() == ' '.join(words), '窗口回执不符')
    require(files.keys() == {p.name for p in RUN.glob('[0-9][0-9][0-9].*')}, '存在未登记的请求回执')
    require(opened == [BUNDLE, GAME, BUNDLE] and rows[7]['argv'] == ['cat', UI['HISTORY'] + '/' + record.name,
            '0', '2048'] and buttons == {4: '开始录制', 12: '进程', 43: '完成', 71: '开启悬浮窗', 78: '进程',
            99: '概览', 100: '关闭悬浮窗', 101: '停止录制', 103: '录制记录'}, '应用切换或录制控制顺序异常')
    require(set(shots) == {seq for group in PAGES.values() for seq in group} and len(set(shots.values())) == 20,
            '截图缺失或重复')
    marks = read(RUN / 'scene.json') | read(RUN / 'step.json')
    expected = dict(overview=11, processes=14, processup0=18, processdown0=22, search=38, results=39, detail=42,
                    query=46, sort=52, resident=54, filter=56, apps=58, group=60, trend=67, cursor=69, hud=72,
                    game=75, wide=77, widelist=80, library=105, replay=108, report=109)
    expected.update({'list-ax': 35, 'monitor-check': 73})
    require(all(marks[k] == rows[n - 1]['file'] for k, n in expected.items()) and
            set(marks.values()) <= files.keys(), '页面索引与请求不匹配')
    info = dict(requests_sha256=digest(ledger), count=len(rows), verified_sha256=len(files), ok=len(rows)-len(failures),
                transports=dict(Counter(r['transport'] for r in rows)), protocols={'usb': 'USB', 'tcp': 'EDB2'},
                failed_requests=failures, replies_sha256=files, screenshots=len(shots),
                automation=dict(completed=False, stopped_after_request=35, assertion='SearchField',
                                observed_type='TextEntry', manual_request_range=[36, 110], verified_input=37,
                                clear_after_error_screenshot=46, replay_after_error_tap=107, replay_readback=109))
    return rows, trees, info


def tapped(row, node):
    x, y, width, height = node['frame']
    px, py = map(int, row['argv'][1:3])
    require(row['argv'][0] == 'tap' and node['visible'] and node['enabled'] and
            x <= px / 2 < x + width and y <= py / 2 < y + height, '点击超出对应控件')


def process_page(rows, trees):
    listing, result, detail = (trees[n] for n in (35, 39, 42))
    controls = {n['label']: n for n in listing if n['visible'] and n['enabled']}
    require(not any(n['type'] == 'SearchField' and n['visible'] for n in listing) and
            controls['搜索进程']['type'] == 'TextEntry' and controls['进程排序']['value'] == '按 CPU' and
            controls['按用户分组']['value'] == '已关闭' and controls['进程筛选']['value'] == '所有进程',
            '搜索框、排序或筛选初始状态变化')
    tapped(rows[35], controls['搜索进程'])
    tapped(rows[50], controls['进程排序'])
    tapped(rows[54], controls['进程筛选'])
    tapped(rows[58], controls['按用户分组'])
    processes = [n for n in listing if n['type'] == 'Button' and n['value'].startswith('PID ')]
    pids = [int(re.match(r'PID (\d+)，', n['value'])[1]) for n in processes]
    require(f'{len(processes)} 个进程' in controls, '列表标题与行数不一致')
    hit, = [n for n in result if n['type'] == 'Button' and n['value'].startswith('PID ')]
    require(hit['label'] == '帧率监测' and hit['value'].startswith(f'PID {PID}，常驻内存 ') and
            any(n['type'] == 'TextEntry' and n['value'] == 'ElishPerformance' for n in result) and
            any(n['label'] == '1 个进程' and n['visible'] for n in result), '搜索结果不唯一或 PID 不符')
    tapped(rows[39], hit)
    index, = [i for i, n in enumerate(detail) if n['visible'] and n['type'] == 'Header' and n['label'] == '进程快照']
    labels = [n['label'] for n in detail[index + 1:] if n['type'] == 'StaticText' and n['label']]
    fields = {k: labels[labels.index(k) + 1] for k in ('PID', '父进程 PID', '应用标识', '可执行文件', '常驻内存',
              '物理内存足迹', 'CPU 占用（单核 100%）', '进程状态', '运行中的线程', '全部线程')}
    exit_code, data = small(RUN / '073.txt').read_text().splitlines()
    check = json.loads(data)
    health, hud = check['health'], check['hud']
    require(exit_code == 'exit=0' and all(check[key] for key in ('ok', 'capture', 'foreground', 'recording',
            'installation', 'registered', 'progress', 'thread_deltas')) and health['pid_source'] == 'frontboard' and
            health['pid'] == int(fields['PID']) == PID and health['bundle'] == fields['应用标识'] == BUNDLE and
            fields['可执行文件'] == check['bundle_path'] + '/ElishPerformance', '详情与服务身份不一致')
    require(all(hud[k] for k in ('active', 'enabled', 'created', 'valid', 'layer_attached', 'displayable_entitlement'))
            and not hud['hidden'] and not hud['pending'] and not hud['error'] and hud['stage'] == 'submitted' and
            hud['display_id'] == hud['target_display_id'] == hud['main_display_id'] != 0 and
            hud['commit_id'] > 0 and hud['context_options']['ignoresHitTest'] and hud['options']['interval_ms'] == 500,
            '悬浮窗提交或透传状态异常')
    snapshot = dict(pid=PID, parent_pid=int(fields['父进程 PID']), state=fields['进程状态'],
                    resident_mib=float(fields['常驻内存'].removesuffix(' MiB')),
                    footprint_mib=float(fields['物理内存足迹'].removesuffix(' MiB')),
                    cpu_pct=float(fields['CPU 占用（单核 100%）'].removesuffix('%')),
                    threads=int(fields['全部线程']), running=int(fields['运行中的线程']))
    require(snapshot['resident_mib'] > 0 and snapshot['footprint_mib'] > 0 and
            0 <= snapshot['running'] <= snapshot['threads'], '进程快照数据异常')
    return dict(ax_list_request=35, ax_list_ms=rows[34]['ms'], ax_rows=len(processes), unique_pids=len(set(pids)),
                visible_rows=sum(n['visible'] for n in processes), search_hits=1, detail=snapshot,
                list_note='遍历中出现重复 PID，列表行数仅代表此次 AX 读取。搜索、详情及前台服务分别核验同一 PID。',
                hud=dict(check_request=73, stage=hud['stage'], mode=hud['options']['mode'],
                         interval_ms=hud['options']['interval_ms'], commit_id=hud['commit_id'],
                         ignores_hit_test=hud['context_options']['ignoresHitTest'], close_dispatched=100))


def replay(rows, trees, path, info):
    selected, = [n for n in trees[105] if n['type'] == 'Button' and n['value'] == path.stem]
    require(rows[105]['argv'][-2:] == ['--ref', selected['ref']] and selected['label'].startswith('本机服务'),
            '回看引用不属于本次录制')
    tapped(rows[106], selected)
    labels = [n['label'] for n in trees[109] if n['visible']]
    summary, = [label for label in labels if 'SHA-256 校验通过' in label]
    text = ' '.join(summary.split())
    measured = ANALYZER['analyze'](path, None, 0, None, None, source='primary')
    stamps = [datetime.fromisoformat(info[key]).astimezone(timezone(timedelta(hours=8))).strftime('%Y年%m月%d日 %H:%M:%S')
              for key in ('started_utc', 'ended_utc')]
    slow = sum(frame['slow_frames'] for frame in measured['frames'].values())
    with path.open('rb') as stream:
        next(stream)
        windows = ANALYZER['sample_windows'](stream, info['started_us'], 'primary')
        valid = sum(any(boundary <= t - dt < t <= sample['t_us'] for pairs, boundary, _, _ in sources.values()
                        for t, dt in pairs) for _, sample, sources, _ in windows)
    require('录制回看' in labels and f'开始 {stamps[0]} 结束 {stamps[1]} 时长 04:03' in text and
            measured['selected_samples'] == info['body']['samples'] and
            any(f'帧率有效样本 {valid} / 973' in label for label in labels) and
            f"选中 973 / 973 个样本 {measured['segments']} 个分段 录制丢失 0 按刷新率计慢帧 {slow}" in text,
            '回看起止时间、样本或分段不一致')
    result = dict(samples=measured['selected_samples'], valid_fps_samples=valid, segments=measured['segments'], slow_frames=slow,
                  screen_request=108, ax_request=109, linked_by_recording_id=True)
    for key, name in [('app', '应用完成'), ('screen', '屏幕呈现')]:
        stats = measured['frames'][key]
        require(f"{name} {stats['fps']:.3f} FPS {stats['intervals']} 个间隔 慢帧 {stats['slow_frames']} "
                f"错过刷新 {stats['missed_refreshes']} 恢复 {stats['recovery_intervals']}" in text, '回看复算不一致 ' + name)
        result[key] = {k: stats[k] for k in ('fps', 'intervals', 'slow_frames', 'missed_refreshes', 'recovery_intervals')}
    return result


def page_evidence(samples, info):
    def pixels(seq):
        with Image.open(RUN / f'{seq:03d}.png') as image:
            rgb = image.convert('RGB')
            if seq >= 75:
                rgb = rgb.transpose(Image.Transpose.ROTATE_90)
            return np.asarray(rgb)

    # 038 的单条结果由 AX 确认。比较相同列的 PID 字形，验证排序后该行的位置。
    reference = pixels(38)[135:160, 422:470]
    for seq, index in [(14, 6), (54, 3), (58, 3)]:
        top = 135 + index * 65
        require(np.array_equal(reference, pixels(seq)[top:top+25, 422:470]), '监测应用 PID 字形未匹配')
    labels = [pixels(seq)[1220:1256, 523:753, 1] > 150 for seq in (54, 58)]
    require(labels[0].any() and np.array_equal(*labels),
            '竖屏筛选菜单关闭后的排序或筛选标签发生变化')
    group = pixels(60)[80:105, 27:63].astype(int)
    require(np.count_nonzero(group[:, :, 2] - group[:, :, 0] > 140) > 25, '分组按钮缺少选中状态')
    for seq in (67, 69):
        chart = pixels(seq)
        for x, y in ((409, 366), (224, 693), (612, 693)):
            vertical = np.count_nonzero(chart[y:y+125, x, 0] > 125)
            require((vertical >= 110) == (seq == 69), '趋势游标位置不匹配')
    cursor, = [s for s in samples if s['t_us'] // 1000 == (37 * 60 + 54) * 1000 + 11]
    frames = cursor['screen_frames']
    point = dict(seq=cursor['seq'], t_us=cursor['t_us'], fps=round(len(frames) * 1e6 / sum(dt for t, dt in frames), 3),
                 cpu_pct=round(cursor['cpu_pct'], 2), gpu_pct=round(cursor['gpu_pct'], 2), temp_c=round(cursor['temp_c'], 1))
    require(cursor['pid'] == PID and cursor['fps_source'] == 'screen' and
            [point[k] for k in ('fps', 'cpu_pct', 'gpu_pct', 'temp_c')] == [50.234, 22.16, 47.79, 67.7],
            '游标读数与录制不一致')
    # 075 的 500 毫秒悬浮窗汇总了两个样本。间隔可以跨越此前无更新的时段。
    game = [s for s in samples if s['seq'] in (955, 956)]
    require(len(game) == 2 and (game[-1]['t_us'] - info['started_us']) // 1000000 == 220 and
            all(s['bundle'] == GAME and s['fps_source'] == 'app' for s in game), '游戏帧来源或录制时钟不符')
    durations = [dt for s in game for t, dt in s['app_frames']]
    hud = dict(sample_sequences=[s['seq'] for s in game], intervals=len(durations), duration_us=sum(durations),
               fps=round(len(durations) * 1e6 / sum(durations), 1), slow=sum(dt > 12500 for dt in durations),
               cpu_pct=round(game[-1]['cpu_pct']), gpu_pct=round(game[-1]['gpu_pct']), temp_c=round(game[-1]['temp_c']))
    require([hud[k] for k in ('fps', 'slow', 'cpu_pct', 'gpu_pct', 'temp_c')] == [14.4, 9, 43, 90, 71],
            '横屏游戏悬浮窗读数不匹配')
    bands = {}
    for seq in (14, 18, 22):
        with Image.open(RUN / f'{seq:03d}.png') as image:
            dark = np.asarray(image.convert('L'))[120:1270, 24:776].max(axis=1) < 25
        edges = np.flatnonzero(np.diff(np.r_[False, dark, False])) + 120
        bands[str(seq)] = [[int(a), int(b)] for a, b in edges.reshape(-1, 2) if b-a >= 10]
    require(not bands['14'] and bands['18'] and bands['22'], '滚动截图暗带范围变化')
    return dict(count=len(PAGES), screenshots_by_state=PAGES, portrait_last=72, landscape_rotate_ccw=90,
                method='按请求清单 SHA-256 固定逐张读图结果，辅以 AX、采样、控件点击位置及像素比对。',
                visual=dict(memory_sort_request=53, visible_resident_mib_054=[153.5, 124.3, 123.0, 95.7, 71.3,
                            65.7, 34.4, 26.4, 25.9, 24.4, 24.1, 23.4, 20.3, 18.9, 18.7, 17.9, 17.7],
                            filter_058='所有进程', group_060='UID 0 · 56 个进程', hud_shots=[72, 75, 77, 80],
                            game_075='横屏标题画面', filter_080='应用进程', processes_080=20, pid_080=PID),
                cursor_069=point, game_hud_075=hud, dark_bands_y_half_open=bands,
                band_rule='截图横坐标 [24, 776) 内每列亮度均低于 25，连续至少 10 行。018 和 022 可见横向暗带遮挡列表，成因待查。')


def distribution(values):
    return ANALYZER['distribution'](values, pacing=True)


def pacing(gaps):
    slow = sum(dt > 12500 for dt in gaps)
    return dict(intervals=len(gaps), over_12500_us=slow, over_12500_pct=round(100 * slow / len(gaps), 3),
                interval_us=distribution(gaps))


def drag(row, marker, events, samples, trace):
    name = marker['name']
    portrait = name.startswith('process')
    direction = 'up' if 'up' in name else 'down'
    coords = [530, 1880, 530, 810] if portrait else [360, 880, 1160, 880]
    if direction == 'down':
        coords = coords[2:] + coords[:2]
    require(row['transport'] == ('usb' if portrait else 'tcp'), '手势协议异常 ' + name)
    return measure_drag(RUN, PID, row, marker, events, samples, trace, portrait, direction, coords, 590, 71)


def measure_drag(folder, pid, row, marker, events, samples, trace, portrait, direction, coords, duration_ms, steps):
    name = marker['name']
    require(row['argv'] == ['swipe', *map(str, coords), str(duration_ms)] and marker['hz'] == 120,
            '手势方向或刷新率异常 ' + name)
    x, y, u, v = coords
    prefix = f'swipe ok ({x},{y})->({u},{v}) dur_ms={duration_ms} '
    match = re.fullmatch(re.escape(prefix) + r'steps=(\d+) planned=(\d+) start_us=(\d+) end_us=(\d+) worst_us=(\d+)',
                         small(folder / row['file']).read_text().strip())
    require(match, '滑动回执格式错误 ' + name)
    sent, planned, start, end, worst = map(int, match.groups())
    down, lift = events[0]['t_us'], events[-1]['t_us']
    require(len(events) == sent + 2 and sent == planned == steps and
            marker['start_us'] < start <= down < end <= lift < marker['end_us'] and
            down - start < 5000 and lift - end < 15000, '滑动时钟、窗口或报告数量异常 ' + name)
    orientation = 1 if portrait else 3
    chain = [s for s in samples if s['t_us'] >= marker['start_us'] and
             s['t_us'] - s.get('span_us', 0) <= marker['end_us']]
    require(chain and chain[0]['t_us'] - chain[0]['span_us'] <= marker['start_us'] and
            chain[-1]['t_us'] >= marker['end_us'] and all(s.get('pid') == pid and s.get('orientation') == orientation
            and s.get('fps_source') == 'screen' and not s.get('frame_break') for s in chain) and
            all(not ANALYZER['split'](a, b) and b['screen_sequence'] - a['screen_sequence'] == len(b['screen_frames'])
                for a, b in zip(chain, chain[1:])), '前台屏幕采样不连续 ' + name)
    pairs = [p for s in chain for p in s['screen_frames']]
    times = [t for t, dt in pairs]
    require(all(b > a and b - a == dt for a, (b, dt) in zip(times, pairs[1:])), '相邻更新时间不匹配 ' + name)
    inside = times[bisect_left(times, start):bisect_right(times, end)]
    held = times[bisect_left(times, down):bisect_left(times, lift)]
    require(len(inside) > 1 and len(held) > 1 and any(lift < t <= marker['end_us'] for t in times),
            '手势或后续更新记录不足 ' + name)
    updates = sum(marker['start_us'] <= t <= marker['end_us'] for t in times)
    window = {k: marker[k] for k in ('start_us', 'end_us', 'retires', 'intervals', 'longest_us')}
    window.update(recorded_updates=updates, recorded_minus_retires=updates - marker['retires'])
    gaps = np.diff(inside).tolist()
    held_gaps = np.diff(held).tolist()
    inject = [e['inject_to_hid_us'] for e in events]
    hid_next = [times[bisect_right(times, e['t_us'])] - e['t_us'] for e in events]
    total = [a + b for a, b in zip(inject, hid_next, strict=True)]
    require(all(dt >= 0 for dt in inject) and start <= down - inject[0] and
            all(marker['start_us'] < e['t_us'] < marker['end_us'] for e in events), '注入报告越界 ' + name)
    w, h, rotation = (1600, 2560, 0) if portrait else (2560, 1600, 3)
    commands = trace[(trace.t3 >= start) & (trace.t3 <= end)]
    require(len(commands) and len(np.unique(commands.a)) == len(commands) and
            np.all((commands.c == w) & (commands.d == h) & (commands.tid == rotation)), '合成方向或命令异常 ' + name)
    durations = (commands.t3 - commands.t1).tolist()
    item = dict(name=name, request=row['seq'], direction=direction, start_us=start, end_us=end, down_us=down,
                lift_us=lift, moves=sent, worst_step_us=worst, updates=len(inside), first_wait_us=inside[0] - start,
                tail_us=end - inside[-1], adjacent_us=gaps, **pacing(gaps),
                hid_contact=dict(updates=len(held), **pacing(held_gaps)),
                window=window,
                down_to_next_update_us=hid_next[0], initial_inject_to_next_update_us=total[0])
    clocks = dict(inject_to_hid_us=inject, hid_to_next_update_us=hid_next, inject_to_next_update_us=total,
                  metal_commit_to_complete_us=durations)
    item.update({key: distribution(data) for key, data in clocks.items()})
    return item, clocks, held_gaps


def combine(drags):
    items = [item for item, clocks, held in drags]
    gaps = [dt for item in items for dt in item['adjacent_us']]
    held = [dt for _, _, values in drags for dt in values]
    result = dict(gestures=len(items), updates=len(items) + len(gaps), **pacing(gaps),
                  hid_contact=dict(updates=len(items) + len(held), **pacing(held)),
                  initial_inject_to_next_update_us=distribution([g['initial_inject_to_next_update_us'] for g in items]),
                  down_to_next_update_us=distribution([g['down_to_next_update_us'] for g in items]))
    for key in drags[0][1]:
        result[key] = distribution([v for _, clocks, _ in drags for v in clocks[key]])
    return result


def swipes(rows, samples, serial, trace):
    totals, groups = UI['touch_data'](samples)
    commands = [r for r in rows if r['argv'][0] in ('swipe', 'tap') and r['seq'] < 101]
    windows = serial['windows']
    names = [p + d + str(i) for p in ('process', 'wide') for i in range(3) for d in ('up', 'down')]
    require([m['name'] for m in windows] == names, '内核窗口名称或次序不符')
    drags = []
    for row, group in zip(commands, groups, strict=True):
        if row['argv'][0] == 'tap':
            require(len(group) == 2, '录制期间点击报告数量不符')
            continue
        marker = windows[len(drags)]
        seq = row['seq']
        require(rows[seq - 2]['argv'] == ['window-start', marker['name']] and
                rows[seq]['argv'] == ['window-end', marker['name']], '手势前后窗口请求不匹配')
        drags.append(drag(row, marker, group, samples, trace))
    require(len(drags) == len(windows) == 12, '拖动数量不符')
    results = dict(clock='CLOCK_UPTIME_RAW', source='screen_frames', hid='injected', counts=totals,
                   taps_during_recording=len(commands) - len(drags), outside_recording=[107],
                   interval_rule='每次 swipe 的 start_us 至 end_us 内相邻两次屏幕更新，含端点，按间隔数汇总。',
                   contact_rule='hid_contact 按首个 HID 按下至抬起前统计，单独计算各手势。',
                   association='每条报告取同一内核窗口和前台连续区间内严格晚于 HID 的首次屏幕更新，可共用更新。仅反映时序，无法确认画面响应或实际触控延迟。',
                   percentile='inclusive', all=combine(drags), gestures=[g[0] for g in drags])
    for name, part in [('portrait', drags[:6]), ('landscape', drags[6:])]:
        results[name] = dict(combine(part), directions={d: combine([g for g in part if g[0]['direction'] == d])
                                                       for d in ('up', 'down')})
    return results


def verify():
    gate = verify_gate(TAG, RUN, '92a4e5869b5f1e33e56107469cb12567fe3e6566e0158d097f9795d0fc218a23')
    text = small(LOCAL / 'gfx-work/ui38-scene.gate.log').read_text(errors='replace')
    require("capture failed AssertionError(['TextEntry', 'Image'])" in text and 'assert fields' in text,
            '缺少搜索框断言失败记录')
    serial = UI['serial_metrics'](RUN)
    trace, trace_info = UI['gpu_trace'](RUN)
    require(serial['metal']['bad'] == serial['metal']['inflight'] == serial['gpu']['faults'] ==
            serial['gpu']['smmu_fault_samples'] == serial['gpu']['restarts'] == serial['gpu']['vm_failures'] ==
            serial['scanout']['gpu_failures'] == serial['scanout']['cpu_failures'] == 0, '图形错误或命令未完成')
    console = small(RUN / 'console.log').read_text(errors='replace')
    require('[elish-ram] watchdog=1 ' in console, '缺少运行时看门狗记录')
    gate['watchdog_deadline_line'] = console[:console.index('[c3-gui] watchdog deadline reached')].count('\n') + 1
    path, samples, info = recording()
    rows, trees, protocol = requests(path)
    gestures = swipes(rows, samples, serial, trace)
    drags = gestures['gestures']
    require(drags[5]['lift_us'] < info['game']['first_us'] < info['game']['last_us'] < drags[6]['down_us'],
            '前后台切换与竖横屏手势顺序不符')
    graphics = {k: serial[k] for k in ('gpu', 'metal', 'scanout', 'swaps')}
    graphics['display_trace'] = dict(trace_info, completion_status=4)
    files = ['boot.log', 'console.log', 'metrics.json', 'frames.jsonl', 'pid.txt', 'active-name.txt', 'scene.json', 'step.json']
    return dict(run=RUN.name, gate=gate, sha256={file: digest(RUN / file) for file in files}, requests=protocol,
                recording=info, processes=process_page(rows, trees), pages=page_evidence(samples, info),
                replay=replay(rows, trees, path, info), swipes=gestures, graphics=graphics)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true', help='重新生成 process-results.json')
    args = parser.parse_args()
    result = verify()
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    if args.write:
        require(not RESULT.is_symlink(), '结果路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes() == data, '存档与本次复算不一致')
    print('离线复核一致。自动化在请求 035 后因 SearchField 断言中止，后续为手动操作。')
    print('110 条回执摘要一致，107 条成功，045、047、106 返回错误。')
    for key in ('portrait', 'landscape', 'all'):
        item = result['swipes'][key]
        print(key, item['gestures'], '次拖动，超过 12.5 ms', f"{item['over_12500_us']}/{item['intervals']}",
              f"{item['over_12500_pct']}%", 'P99', item['interval_us']['p99'], 'us')
    print(RESULT.name, digest(RESULT))


if __name__ == '__main__':
    main()

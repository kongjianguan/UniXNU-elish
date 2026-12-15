import json
from pathlib import Path
import runpy
import time
from uuid import UUID


def exercise(request, directory, run, *, with_ranking=True):
    bundle = 'local.elish.Performance'
    remote = '/private/var/db/elish-performance'
    marks = {}

    def mark(key):
        row = json.loads((directory / 'requests.jsonl').read_text().splitlines()[-1])
        marks[key] = row['file']
        (directory / 'scene.json').write_text(json.dumps(marks, ensure_ascii=False, indent=2))
        print(key, row['file'], flush=True)

    def shot(key, delay=1):
        time.sleep(delay)
        request('screenshot', '--scale', '2', '-o', 'screen.png')
        mark(key)

    def tree(key):
        result = request('ax', 'tree', '--bundle', bundle, '-o', 'view.json', network=True)
        mark(key)
        return result['nodes']

    def tap(x, y):
        assert 0 < x < 1600 and 0 < y < 2560
        request('tap', str(round(x)), str(round(y)), '93')
        time.sleep(.85)

    def choose(label):
        result = request('ax', 'find', '--bundle', bundle, '--label', label, '--visible', 'true',
                         '-o', 'control.json', network=True)
        mark(f'{label}-{len(marks)}')
        if result['count'] == 0:
            time.sleep(1.5)
            result = request('ax', 'find', '--bundle', bundle, '--label', label, '--visible', 'true',
                             '-o', 'control.json', network=True)
            mark(f'{label}-{len(marks)}')
        matches = [n for n in result['nodes'] if n['enabled']]
        buttons = [n for n in matches if n['type'] == 'Button']
        node, = buttons or matches
        x, y, width, height = node['frame']
        tap(x*2+width, y*2+height)

    def press(label):
        result = request('ax', 'press', '--bundle', bundle, '--type', 'Button', '--label', label, network=True)
        assert result['dispatched'], label
        time.sleep(.9)

    def swipes(portrait):
        for i in range(3):
            for direction in ('up', 'down'):
                coords = ['530', '1880', '530', '810'] if portrait else ['360', '880', '1160', '880']
                if direction == 'down':
                    coords = coords[2:] + coords[:2]
                key = ('process' if portrait else 'wide') + direction + str(i)
                request('window-start', key)
                request('swipe', *coords, '590')
                request('window-end', key)
                time.sleep(1.1)
                if i == 0:
                    shot(key, .2)

    request('open-app', bundle)
    time.sleep(16)
    files = set(request('ls', remote).splitlines())
    found = request('ax', 'find', '--bundle', bundle, '--type', 'Button', '--label', '开始录制', '-o', 'start.json')
    assert found['count'] == 1
    pid = str(found['pid'])
    (directory / 'pid.txt').write_text(pid)
    if directory.name.endswith('-library'):
        library = runpy.run_path(str(Path(__file__).with_name('library.py')))
        library['inspect'](request, directory, run, mark, shot, tree, tap, choose)
        request('ax', 'close')
        print('scene devices finished', flush=True)
        return
    choose('录制记录')
    shot('library', 3)
    choose('新建录制')
    shot('duration')
    choose('手动停止')
    shot('running', 2)
    current, = [item for item in request('ls', remote).splitlines() if item not in files and item.endswith('.elishperf')]
    assert current == str(UUID(current.split('.')[0])).upper() + '.elishperf'
    (directory / 'active-name.txt').write_text(current)
    tap(58, 89)
    shot('overview')
    tap(1010, 90)
    request('ax', 'close')
    shot('processes', 2)
    if directory.name.endswith('-late-flow'):
        for _ in range(2):
            time.sleep(45)
    swipes(True)
    nodes = tree('process-list')
    pids = [n['value'].split('，')[0] for n in nodes if n['value'].startswith('PID ')]
    print('process total', len(pids), 'unique', len(set(pids)), flush=True)
    tap(403, 2478)
    result = request('ax', 'input', 'ElishPerformance', '--bundle', bundle, '--type', 'SearchField',
                     '--editing', 'true', network=True)
    assert result['verified']
    shot('filtered')
    filtered = tree('process-search')
    item, = [node for node in filtered if node['value'].startswith(f'PID {pid}，')]
    assert item['visible'] and len(pids) == len(set(pids)) > 0
    x, y, width, height = item['frame']
    tap(x*2+width, y*2+height)
    shot('detail', 2)
    tree('details')
    press('完成')
    tap(403, 2478)
    result = request('ax', 'input', '', '--bundle', bundle, '--type', 'SearchField', '--editing', 'true', network=True)
    assert result['verified']
    tap(575, 86)
    choose('开启悬浮窗')
    tap(66, 87)
    choose('悬浮窗设置')
    time.sleep(1.5)
    choose('温度监测')
    shot('thermal', 2)
    request('monitor-check')
    mark('thermal-check')
    choose('进程排行')
    shot('ranking', 4)
    request('monitor-check')
    mark('ranking-check')
    shot('ranking-update', 2)
    choose('恢复默认')
    tap(58, 89)
    choose('关闭悬浮窗')
    tap(66, 87)
    choose('硬件监测')
    time.sleep(1.5)
    choose('I/O')
    shot('io', 3)
    tree('io-values')
    tap(58, 89)
    request('ax', 'close')
    request('open-app', 'com.bilibili.star')
    time.sleep(23)
    request('open-app', bundle)
    shot('wide-overview', 6)
    press('进程')
    request('ax', 'close')
    shot('wide-list', 2)
    swipes(False)
    press('概览')
    press('录制记录')
    shot('wide-library', 2)
    press('停止并回看')
    request('ax', 'close')
    time.sleep(3)
    run('play-export.py', directory.name, current, pid)
    run('pull.py', directory.name, '/private/var/mobile/Library/Caches/com.apple.backboardd/m2v/elish-display.trace', 'display')
    shot('replay', 6)
    report = tree('report')
    assert any(n['label'] == '录制回看' for n in report)
    if with_ranking:
        choose('设置目标帧率')
        choose('120 FPS')
        shot('target', 3)
        tree('selected-target')
    choose('前台变化')
    shot('changes')
    request('swipe', '320', '149', '1260', '149', '565')
    shot('changes-detail', 2)
    transitions = tree('transitions')
    if with_ranking:
        game, = [n for n in transitions if n['type'] == 'Button' and n['visible'] and
                 n['label'].startswith('前台变化 ') and 'BanGDream' in n['label']]
        press(game['label'])
        shot('cursor',2)
        selected = tree('selected-sample')
        assert any('CPU 占用排行' in n['label'] and '单核 100%' in n['label'] for n in selected)
        press('线程与对比')
        shot('threads',5)
        rows = tree('thread-list')
        thread = next(n for n in rows if n['visible'] and 'TID ' in n['label'] and '峰值' in n['label'])
        x, y, w, h = thread['frame']
        tap(x*2+w, y*2+h)
        shot('thread-chart',2)
        tree('thread-curve')
        request('ax','close')
        print('scene devices finished',flush=True)
        return
    choose('电池统计')
    shot('power', 4)
    request('swipe', '190', '1720', '1410', '1720', '416')
    shot('groups', 2)
    group, = [n for n in tree('power-groups') if n['type'] == 'Button' and n['visible'] and
              not n['label'].startswith('从 ') and n['label'].endswith(' · com.bilibili.star')]
    x, y, width, height = group['frame']
    tap(x*2+width, y*2+height)
    shot('expanded')
    details = tree('group-intervals')
    first = next(n for n in details if n['type'] == 'Button' and n['visible'] and
                 'com.bilibili.star' in n['label'] and '第 1 段' in n['label'])
    x, y, width, height = first['frame']
    tap(x*2+width, y*2+height)
    shot('linked-charts', 2)
    tree('power-cursor')
    choose('平均电流')
    shot('battery-current', 2)
    tree('power-current')
    tap(1510, 96)
    time.sleep(1.4)
    request('swipe','1220','124','680','124','680')
    time.sleep(2)
    choose('核心分析')
    shot('core-charts', 4)
    tree('core-values')
    request('ax', 'close')
    print('scene devices finished', flush=True)

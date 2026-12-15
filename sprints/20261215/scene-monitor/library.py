import time
from uuid import UUID


def inspect(request, directory, run, mark, shot, tree, tap, choose):
    bundle = 'local.elish.Performance'
    service = '/private/var/db/elish-performance'
    pid = (directory / 'pid.txt').read_text()

    def select(node):
        x, y, w, h = node['frame']
        assert node['visible'] and node['enabled'] and min(w,h) > 0
        tap(x*2+w, y*2+h)

    def swipe(prefix, count):
        points = ['465', '1530', '1040', '800']
        for index in range(count):
            key = prefix+str(index)
            request('window-start', key)
            request('swipe', *points, '480')
            request('window-end', key)
            points = points[2:] + points[:2]

    def search(value, name):
        label = '搜索备注、应用或日期'
        field, = request('ax','find','--bundle',bundle,'--label',label,'--type','SearchField',
                         '--visible','true','-o','search.json',network=True)['nodes']
        mark(name+'-before')
        if not field['editing']:
            select(field)
        result = request('ax', 'input', value, '--bundle', bundle, '--label', field['label'],
                         '--editing', 'true', network=True)
        assert result['verified']
        mark(name+'-input')
        shot(name)
        return tree(name+'-results')

    def compare(first, second):
        for index, identifier in enumerate((first, second)):
            records = tree('selection-'+str(index))
            target, = [n for n in records if n['type'] == 'Button' and n['value'] == identifier]
            select(target)
        chosen = tree('selection-complete')
        for identifier, role in ((first, '当前录制'), (second, '对照录制')):
            assert any(n['value'] == identifier and n['selected'] and role in n['label'] for n in chosen)
        shot('selected')
        choose('对比两份录制')
        shot('compared', 5)
        tree('comparison')

    known = (directory.parent / 'ui43-flow/active-name.txt').read_text().split('.')[0]
    files = set(request('ls', service).splitlines())
    assert str(UUID(known)).upper() == known
    choose('开始录制')
    time.sleep(2)
    current, = [s for s in request('ls', service).splitlines() if s not in files and s.endswith('.elishperf')]
    identity = current.split('.')[0]
    assert current == str(UUID(identity)).upper()+'.elishperf'
    (directory / 'active-name.txt').write_text(current)
    tap(66, 87)
    choose('显示与触控测试')
    choose('触控测试')
    for label in ['CPU 工作线程','CPU 2 线程','GPU 每批复制量','GPU 8 MiB','负载时长','15 秒']:
        choose(label)
    shot('ready')
    swipe('before', 4)
    for i in range(2):
        if i:
            choose('CPU 工作线程')
            choose('CPU 1 线程')
        choose('开始负载')
        request('ax', 'close')
        shot('active-'+str(i))
        swipe('stress'+str(i)+'drag', 12)
        shot('completed-'+str(i), 9)
        tree('result-'+str(i))
    choose('负载记录')
    shot('history')
    for index in range(2):
        rows = tree('bench-'+str(index))
        headings = [n for n in rows if n['type'] == 'Header' and n['visible'] and '20' in n['label'] and ' · ' in n['label']]
        heading = sorted(headings, key=lambda n:n['frame'][1])[index]
        x, y, width, height = heading['frame']
        tap(x*2+width, 2*(y+height+28))
    shot('bench-compare', 2)
    assert any(n['label'] == '负载对比' for n in tree('bench-comparison'))
    request('swipe','190','1930','190','830','490')
    shot('bench-latency', 2)
    choose('导出 JSON')
    shot('export-bench', 4)
    tap(1523, 135)
    shot('export-back', 3)
    choose('导出 JSON')
    shot('export-confirm', 4)
    tap(78, 137)
    time.sleep(2)
    tap(84, 160)
    tap(84, 160)
    tap(58, 89)
    tap(58, 89)
    choose('录制记录')
    shot('library', 3)
    choose('停止并回看')
    time.sleep(3)
    request('monitor-check')
    mark('stopped')
    request('ax', 'close')
    run('play-export.py', directory.name, current, pid)
    run('pull.py', directory.name, '/private/var/mobile/Library/Caches/com.apple.backboardd/m2v/elish-display.trace', 'display')
    shot('replay', 5)
    choose('核心分析')
    shot('core-charts', 3)
    choose('核心 7')
    shot('prime-core')
    choose('核心 4–6')
    choose('核心 5')
    shot('cpu-five')
    request('swipe','1330','1540','1330','480','610')
    shot('frequency', 2)
    tree('frequency-report')
    tap(58, 89)
    time.sleep(1.5)
    choose('对照曲线')
    shot('chart-menu')
    choose('区间慢帧')
    shot('two-charts', 2)
    tree('chart-values')
    tap(58, 89)
    time.sleep(3)
    choose('多选')
    shot('local-recordings')
    choose('记录排序')
    shot('menu')
    choose('最长在前')
    shot('duration')
    tree('longest')
    choose('记录排序')
    choose('最大在前')
    shot('sizes')
    tree('largest')
    choose('记录排序')
    choose('最新在前')
    matched = search('com.bilibili.star','game')
    assert any(n['value'] == known for n in matched) and all(n['value'] != identity for n in matched)
    restored = search('', 'reset')
    assert any(n['value'] == identity for n in restored)
    compare(identity, known)

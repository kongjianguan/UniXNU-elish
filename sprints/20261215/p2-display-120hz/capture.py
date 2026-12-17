import json
import re
import time
from uuid import UUID


MONITOR = 'local.elish.Performance'
REMOTE = '/private/var/db/elish-performance'
AX = ('--bundle', MONITOR, '--type', 'Button', '--label')
COORDS = {'portrait': (1380, 1900, 145, 1900), 'landscape': (805, 2230, 805, 330)}
SWIPE = re.compile(r'swipe ok \((\d+),(\d+)\)->\((\d+),(\d+)\) dur_ms=(\d+) steps=(\d+) '
                   r'planned=(\d+) start_us=(\d+) end_us=(\d+) worst_us=(\d+)')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def swipe_data(argv, text):
    match = SWIPE.fullmatch(text.strip())
    require(match and list(match.groups()[:5]) == argv[1:], f'手势回执不符 {text[:200]}')
    steps, planned, begin, end, worst = map(int, match.groups()[5:])
    require(0 < steps <= planned and end > begin, '手势时序异常')
    return dict(begin=begin, end=end, steps=steps, planned=planned, worst_us=worst)


def latest_sample(request, name):
    path = REMOTE + '/' + name
    size = int(re.search(r'\bsize=(\d+)', request('stat', path))[1])
    length = min(size, 65536)
    raw = request('cat', path, str(size-length), str(length))
    lines = raw.split(b'\n')[int(size > length):-1]
    for line in reversed(lines):
        row = json.loads(line)
        require(row['record'] != 'footer', '录制已结束，请使用手动停止')
        if row['record'] == 'sample':
            return row['sample']
    raise ValueError('未取得完整前台样本')


def monitor_control(request,label):
    request('open-app', MONITOR)
    deadline=time.monotonic()+25
    while time.monotonic()<deadline:
        time.sleep(.6)
        try:
            results=request('ax','find','--bundle',MONITOR,'--type','Button','--visible','true','-o','controls.json')
        except RuntimeError as error:
            if any(text in str(error) for text in ('AX bundle mismatch','AX foreground changed','AX stale reference')):continue
            raise
        buttons=results['nodes']
        choices=[node for node in buttons if node['label']==label]
        if choices:
            require(len(choices)==1,'录制控件重复')
            return request('ax','press','--bundle',MONITOR,'--ref',choices[0]['ref'])
        if buttons and buttons[0]['label']=='帧率监测' and any(n['label']=='核心 0' for n in buttons):
            request('ax','press','--bundle',MONITOR,'--ref',buttons[0]['ref'])
    raise TimeoutError('录制控件没有就绪 '+label)


def gesture(coords,side):
    if side in (1,3):return coords
    return tuple((1599 if i%2==0 else 2559)-v for i,v in enumerate(coords))


def exercise(request, directory, run):
    orientation = directory.name.split('-')[-1]
    wide = orientation == 'landscape'
    mark = 'p2wide' if wide else 'p2tall'
    before = set(request('ls', REMOTE).splitlines())
    started = monitor_control(request,'开始录制')
    require(started['dispatched'], '启动录制失败')
    time.sleep(2)
    current, = [n for n in request('ls', REMOTE).splitlines() if n.endswith('.elishperf') and n not in before]
    require(current == str(UUID(current.split('.')[0])).upper()+'.elishperf', current)
    pid = str(started['pid'])
    print('录制', current, '监测 PID', pid, flush=True)

    def shot():
        request('screenshot', '--scale', '4', '-o', 'page.png')

    def drag(coords):
        args = ['swipe', *map(str, coords), '520']
        return swipe_data(args, request(*args))

    def desktop():
        sample = latest_sample(request, current)
        require(sample.get('bundle') == 'com.apple.springboard' and sample.get('foreground_source') == 'home_screen'
                and sample.get('orientation') == side and sample.get('hz') == 120,
                ('请核对桌面、方向和刷新率', {k: sample.get(k) for k in ('bundle','foreground_source','orientation','hz')}))
        return sample['pid']

    try:
        request('ax', 'close')
        if wide:
            request('open-app', 'com.bilibili.star')
            time.sleep(23)
        sample=latest_sample(request,current)
        side=sample.get('orientation')
        require(side in ((3,4) if wide else (1,2)),('当前方向与测试不符',side))
        require(sample.get('bundle')==('com.bilibili.star' if wide else MONITOR),'退出手势前应用已切换')
        out=gesture(COORDS[orientation],side)
        back=out[2:]+out[:2]
        if wide:
            for _ in range(2):
                request('swipe', *map(str,gesture((3,1280,720,1280),side)), '215')
                time.sleep(.24)
        else:
            request('swipe', *map(str,gesture((780,2558,780,1990),side)), '70')
        time.sleep(3)
        springboard = desktop()
        shot()
        for coords in (out, back):
            drag(coords)
            time.sleep(1.55)
            shot()
        require(desktop() == springboard, '桌面进程已变化')
        request('window-start', mark)
        try:
            first = None
            pairs = 0
            while True:
                away = drag(out)
                if first is None:
                    first = away['begin']
                time.sleep(.45)
                returned = drag(back)
                pairs += 1
                time.sleep(.45)
                elapsed = (returned['end']-first)/1e6
                if pairs % 10 == 0:
                    print('桌面往返', pairs, '设备时间', elapsed, flush=True)
                if elapsed >= 300:
                    break
        finally:
            request('window-end', mark)
        time.sleep(1)
        shot()
        require(desktop() == springboard, '长测结束时桌面进程已变化')
    finally:
        stopped = monitor_control(request,'停止录制')
        require(stopped['dispatched'], '停止录制失败')
        request('ax', 'close')
        time.sleep(2)
        run('play-export.py', directory.name, current, pid)
    run('pull.py', directory.name, '/private/var/mobile/Library/Caches/com.apple.backboardd/m2v/elish-display.trace', 'display')
    print('桌面采集完成', pairs, elapsed, flush=True)

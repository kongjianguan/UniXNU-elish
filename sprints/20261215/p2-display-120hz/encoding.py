import json
import re
import time
from uuid import UUID


MONITOR = 'local.elish.Performance'
GAME = 'com.bilibili.star'
REMOTE = '/private/var/db/elish-performance'
AX = ('--bundle', MONITOR, '--type', 'Button', '--label')
GAME_TRACE = '/Library/Caches/com.apple.metal/m2v/elish-game.trace'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def latest_sample(request, name):
    path = REMOTE + '/' + name
    size = int(re.search(r'\bsize=(\d+)', request('stat', path))[1])
    length = min(size, 65536)
    raw = request('cat', path, str(size - length), str(length))
    lines = raw.split(b'\n')[int(size > length):-1]
    for line in reversed(lines):
        row = json.loads(line)
        require(row['record'] != 'footer', '录制已结束')
        if row['record'] == 'sample':
            return row['sample']
    raise ValueError('未取得完整样本')


def telemetry(sample):
    return {key: sample.get(key) for key in
            ('t_us', 'bundle', 'pid', 'orientation', 'hz', 'fps', 'fps_source',
             'gpu_pct', 'gpu_us', 'queue_us')}


def exercise(request, directory, run):
    before = set(request('ls', REMOTE).splitlines())
    request('open-app', MONITOR)
    time.sleep(16)
    started = request('ax', 'press', *AX, '开始录制')
    require(started['dispatched'], '启动录制失败')
    time.sleep(2)
    current, = [name for name in request('ls', REMOTE).splitlines()
                if name.endswith('.elishperf') and name not in before]
    require(current == str(UUID(current.split('.')[0])).upper() + '.elishperf', current)
    app = json.loads(request('ls-info', GAME))
    require(app.get('identifier') == GAME and isinstance(app.get('container'), str)
            and app['container'].startswith('/'), '未取得游戏数据目录')
    trace_path = app['container'].rstrip('/') + GAME_TRACE
    print('录制', current, '游戏', app.get('version'), flush=True)
    start_us = end_us = None
    observed = []
    game_pid = game_orientation = game_hz = None
    try:
        request('ax', 'close')
        request('open-app', GAME)
        time.sleep(30)
        sample = latest_sample(request, current)
        require(sample.get('bundle') == GAME, ('游戏未进入前台', sample.get('bundle')))
        game_pid, game_orientation, game_hz = sample['pid'], sample['orientation'], sample['hz']
        require(game_hz == 120, ('刷新率不是 120 Hz', game_hz))
        request('screenshot', '--scale', '4', '-o', 'game-before.png')
        request('window-start', 'encgame')
        try:
            start_sample = latest_sample(request, current)
            require(start_sample.get('bundle') == GAME and start_sample.get('pid') == game_pid, '游戏进程变化')
            start_us = start_sample['t_us']
            observed.append(telemetry(start_sample))
            for _ in range(6):
                time.sleep(10)
                sample = latest_sample(request, current)
                require(sample.get('bundle') == GAME and sample.get('pid') == game_pid
                        and sample.get('orientation') == game_orientation and sample.get('hz') == 120,
                        '游戏窗口期间前台、进程、方向或刷新率变化')
                observed.append(telemetry(sample))
            time.sleep(1.2)
            end_sample = latest_sample(request, current)
            require(end_sample.get('bundle') == GAME and end_sample.get('pid') == game_pid, '游戏进程变化')
            end_us = end_sample['t_us']
            require(end_us - start_us >= 50_000_000, '游戏窗口不足 50 秒')
            observed.append(telemetry(end_sample))
        finally:
            request('window-end', 'encgame')
        time.sleep(1)
        request('screenshot', '--scale', '4', '-o', 'game-after.png')
    finally:
        request('open-app', MONITOR)
        time.sleep(5)
        stopped = request('ax', 'press', *AX, '停止录制')
        require(stopped['dispatched'], '停止录制失败')
        request('ax', 'close')
        time.sleep(2)
        if game_pid:
            (directory/'game-pid.txt').write_text(str(game_pid))
            run('play-export.py',directory.name,current,str(game_pid))
    request('stat', trace_path)
    run('pull.py', directory.name, trace_path, 'game')
    meta = dict(
        game=dict(bundle=GAME, version=app.get('version'), build=app.get('build'), pid=game_pid,
                  orientation=game_orientation, hz=game_hz),
        recording=current,
        window=dict(name='encgame', start_t_us=start_us, end_t_us=end_us,
                    seconds=(end_us - start_us) / 1e6),
        trace='game.trace',
        samples=observed,
    )
    (directory / 'encoding-game.json').write_text(json.dumps(meta, indent=2) + '\n')
    print('共享 Metal 游戏采集完成', game_orientation, game_hz, (end_us - start_us) / 1e6, flush=True)

import base64
import json
from pathlib import Path
import time


BUNDLE = 'com.bilibili.star'
PREFS = 'com.apple.Preferences'
CONTROL_SOURCE = '/private/var/ngpu/addons/audio/.elish-audio-tune'
CONTROL_VISIBLE = '/System/Library/Extensions/audio/.elish-audio-tune'
MAX_SECONDS = 120


def save(path, state):
    pending = path.with_name(path.name + '.new')
    pending.write_text(json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    pending.replace(path)


def parse_storage(reply):
    if isinstance(reply, bytes):
        reply = reply.decode('utf-8')
    try:
        value = json.loads(reply)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def device_uptime(request):
    value = parse_storage(request('storage-info'))
    uptime = value.get('uptime_us') if value else None
    return uptime if isinstance(uptime, int) and uptime >= 0 else None


def exercise(request, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    record = directory / 'audio-exercise.json'
    actions = {}
    timeline = []
    state = {
        'schema': 'elish.audio.exercise.v1',
        'status': 'running',
        'max_seconds': MAX_SECONDS,
        'foreground_bundle': BUNDLE,
        'control_path': CONTROL_VISIBLE,
        'actions': actions,
        'timeline': timeline,
        'control': {'available': None, 'commands': []},
    }
    started = time.monotonic()
    uptime_start = None

    def mark(event, **fields):
        item = {'event': event, 'host_seconds': round(time.monotonic() - started, 3)}
        item.update(fields)
        timeline.append(item)
        save(record, state)

    def wait(seconds):
        remaining = min(seconds, max(0.0, started + MAX_SECONDS - time.monotonic()))
        while remaining > 0:
            pause = min(1.0, remaining)
            time.sleep(pause)
            remaining -= pause

    def step(name, *words):
        request(*words)
        actions[name] = actions.get(name, 0) + 1
        save(record, state)

    def upload(command):
        payload = (command + '\n').encode('ascii')
        request('put-chunk', CONTROL_SOURCE, '0', base64.b64encode(payload).decode('ascii'), 'trunc')
        reply = request('cat', CONTROL_VISIBLE)
        if isinstance(reply, str):
            reply = reply.encode('utf-8')
        if reply != payload:
            raise ValueError(f'控制文件读回不符 {command}')
        item = {'command': command, 'host_seconds': round(time.monotonic() - started, 3),
                'visible_readback': True}
        state['control']['commands'].append(item)
        state['control']['available'] = True
        mark('control', command=command, readback=True)

    try:
        step('ping', 'ping')
        uptime_start = device_uptime(request)
        state['storage'] = parse_storage(request('storage-info'))
        state['uptime_start_us'] = uptime_start
        mark('start', uptime_us=uptime_start)

        step('open-game', 'open-app', BUNDLE)
        wait(4.0)
        step('loading-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-loading-04.png')
        wait(8.0)
        step('loading-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-loading-12.png')
        wait(10.0)
        step('title-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-title-22.png')
        step('title-ps', 'ps')
        step('window-start', 'window-start', 'audio-title')
        mark('title-window-start')
        wait(6.0)
        step('title-steady-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-title-steady.png')

        try:
            upload('query lead')
            wait(1.2)
            upload('lead 480')
            wait(4.0)
            step('lead-480-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-lead-480.png')
            upload('lead 1440')
            wait(4.0)
            step('lead-1440-ps', 'ps')
            upload('sched 120')
            wait(4.0)
            upload('query sched')
            wait(1.2)
            upload('reset')
            wait(2.0)
            step('reset-ps', 'ps')
        except Exception as error:
            state['control']['available'] = False
            state['control']['error'] = f'{type(error).__name__}: {error}'
            mark('control-unavailable', error=state['control']['error'])

        step('window-end', 'window-end', 'audio-title')
        mark('title-window-end')
        step('open-settings', 'open-app', PREFS)
        wait(3.0)
        step('switch-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-switch-settings.png')
        step('window-start', 'window-start', 'audio-switch')
        for cycle in range(8):
            if time.monotonic() - started > MAX_SECONDS - 18:
                break
            if cycle % 2 == 0:
                step('swipe-up', 'swipe', '800', '1900', '800', '900', '360')
            else:
                step('swipe-down', 'swipe', '800', '900', '800', '1900', '380')
            time.sleep(0.28)
            if cycle % 4 == 3:
                step('switch-ps', 'ps')
        step('window-end', 'window-end', 'audio-switch')

        step('return-game', 'open-app', BUNDLE)
        wait(6.0)
        step('return-screenshot', 'screenshot', '--scale', '2', '-o', 'audio-return-game.png')
        step('return-ps', 'ps')
        step('return-ax-status', 'ax', 'status')
        step('ax-close', 'ax', 'close')
        step('ping', 'ping')
        uptime_end = device_uptime(request)
        state['uptime_end_us'] = uptime_end
        state['device_uptime_span_us'] = (
            uptime_end - uptime_start if uptime_start is not None and uptime_end is not None else None
        )
        state['elapsed_seconds'] = round(time.monotonic() - started, 3)
        state['status'] = 'complete'
        mark('complete')
    except Exception as error:
        state['elapsed_seconds'] = round(time.monotonic() - started, 3)
        state['status'] = 'failed'
        state['error_type'] = type(error).__name__
        state['error'] = str(error)[:400]
        try:
            request('ax', 'close')
        except Exception:
            pass
        save(record, state)
        raise
    finally:
        save(record, state)
    return state

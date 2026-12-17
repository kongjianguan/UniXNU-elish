import json
from pathlib import Path
import time


TOTAL_SECONDS = 350
IDLE_SECONDS = 7
BUNDLE = 'com.apple.Preferences'


def save(path, state):
    pending = path.with_name(path.name + '.new')
    pending.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
    pending.replace(path)


def device_uptime(request):
    try:
        reply = request('storage-info')
        if isinstance(reply, bytes):
            reply = reply.decode('utf-8')
        value = json.loads(reply)
        uptime = value.get('uptime_us')
        return uptime if isinstance(uptime, int) and uptime >= 0 else None
    except Exception:
        return None


def exercise(request, directory):
    directory = Path(directory)
    record = directory / 'cpu-irq-exercise.json'
    actions = {}
    state = {
        'schema': 'elish.cpu-irq.exercise.v1',
        'status': 'running',
        'duration_seconds': TOTAL_SECONDS,
        'idle_seconds': IDLE_SECONDS,
        'foreground_bundle': BUNDLE,
        'actions': actions,
        'cycles': 0,
    }

    def step(name, *words):
        request(*words)
        actions[name] = actions.get(name, 0) + 1
        save(record, state)

    started = time.monotonic()
    uptime_start = None
    try:
        step('ping', 'ping')
        uptime_start = device_uptime(request)
        step('open-app', 'open-app', BUNDLE)
        time.sleep(2)
        deadline = started + TOTAL_SECONDS
        cycle = 0
        while time.monotonic() < deadline:
            if cycle % 4 in (0, 1):
                step('swipe', 'swipe', '800', '1900', '800', '900', '360')
                time.sleep(0.35)
                if time.monotonic() < deadline:
                    step('swipe', 'swipe', '800', '900', '800', '1900', '380')
            else:
                step('swipe', 'swipe', '1200', '1280', '400', '1280', '360')
                time.sleep(0.35)
                if time.monotonic() < deadline:
                    step('swipe', 'swipe', '400', '1280', '1200', '1280', '380')
            if cycle % 4 == 0:
                step('ps', 'ps')
            if cycle % 5 == 0 and time.monotonic() < deadline:
                step('screenshot', 'screenshot', '--scale', '2', '-o', f'cpu-irq-{cycle:02d}.png')
            if cycle % 8 == 0 and time.monotonic() < deadline:
                step('ax-tree', 'ax', 'tree', '--bundle', BUNDLE, '-o', f'cpu-irq-tree-{cycle:02d}.json')
                step('ax-close', 'ax', 'close')
            cycle += 1
            state['cycles'] = cycle
            remaining = min(IDLE_SECONDS, max(0.0, deadline - time.monotonic()))
            while remaining > 0:
                pause = min(1.0, remaining)
                time.sleep(pause)
                remaining -= pause
        step('ps', 'ps')
        step('screenshot', 'screenshot', '--scale', '2', '-o', 'cpu-irq-final.png')
        step('ax-close', 'ax', 'close')
        step('ping', 'ping')
        uptime_end = device_uptime(request)
        state['device_uptime_span_us'] = (
            uptime_end - uptime_start if uptime_start is not None and uptime_end is not None else None
        )
        state['elapsed_seconds'] = round(time.monotonic() - started, 3)
        state['status'] = 'complete'
    except Exception as error:
        state['elapsed_seconds'] = round(time.monotonic() - started, 3)
        state['status'] = 'failed'
        state['error_type'] = type(error).__name__
        try:
            request('ax', 'close')
        except Exception:
            pass
        raise
    finally:
        save(record, state)
    return state

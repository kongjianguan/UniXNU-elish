import json
import time


def exercise(request):
    bundle = 'com.apple.Preferences'
    request('open-app', bundle)
    time.sleep(10)
    request('swipe', '300', '900', '300', '1920', '470')
    time.sleep(2)

    def field():
        result = request('ax', 'find', '--bundle', bundle, '--type', 'SearchField', '--visible', 'true', '-o', 'editor.json')
        assert result['bundle'] == bundle and result['count'] == 1
        return result['pid'], result['nodes'][0]

    pid, editor = field()
    if not editor['editing']:
        response = request('ax', 'press', '--bundle', bundle, '--type', 'SearchField', '--visible', 'true')
        assert response['dispatched'] and response['pid'] == pid
        time.sleep(4)
    owner, editor = field()
    assert owner == pid and editor['editing']
    request('ax', 'close')
    time.sleep(4)
    request('window-start', 'memorycheck')
    for cycle in range(20):
        response = request('memory-check')
        exit_status, data = response.split('\n', 1)
        assert exit_status == 'exit=0'
        result = json.loads(data)
        assert result['bytes'] == 640 * 1024**2 == result['page_bytes'] * result['pages_checked']
        print('memory', cycle + 1, result, flush=True)
        time.sleep(2)
    request('window-end', 'memorycheck')
    owner, final = field()
    assert owner == pid and final['editing']
    request('ax', 'close')
    time.sleep(5)
    return str(pid)

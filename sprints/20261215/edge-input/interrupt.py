import time


def exercise(request):
    bundle = 'com.apple.Preferences'
    request('open-app', bundle)
    time.sleep(10)
    request('swipe', '300', '800', '300', '2080', '290')
    time.sleep(1.6)
    result = request('ax', 'find', '--bundle', bundle, '--type', 'SearchField', '--visible', 'true', '-o', 'top.json')
    assert result['count'] == 1 and not result['nodes'][0]['editing']
    assert result['nodes'][0]['frame'][0] < 100 and result['nodes'][0]['frame'][1] > 90
    request('ax', 'close')

    def capture():
        request('screenshot', '--scale', '4', '-o', 'list.png')

    capture()
    for cycle in range(24):
        window = f'reverse{cycle}'
        request('window-start', window)
        request('swipe', '300', '1810', '300', '910', '215')
        delay = (None, 0.02, 0.08, 0.16)[cycle % 4]
        if delay is not None:
            time.sleep(delay)
            request('swipe', '300', '750', '300', '2070', '215')
        time.sleep(1.4)
        request('window-end', window)
        capture()
        request('swipe', '300', '650', '300', '2130', '235')
        time.sleep(1.35)
        capture()
    final = request('ax', 'find', '--bundle', bundle, '--type', 'SearchField', '--visible', 'true', '-o', 'top.json')
    assert final['count'] == 1 and result['pid'] == final['pid']
    assert final['nodes'][0]['frame'] == result['nodes'][0]['frame']
    request('ax', 'close')

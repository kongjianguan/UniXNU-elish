import time


def exercise(request):
    bundle = 'local.elish.Performance'
    pages = ('概览', '趋势', '线程')

    def controls():
        result = request('ax', 'find', '--bundle', bundle, '--type', 'Button', '--visible', 'true', '-o', 'tabs.json')
        buttons = {node['label']: node for node in result['nodes'] if node['label'] in pages and node['enabled']}
        assert result['bundle'] == bundle and len(buttons) == len(pages)
        selected, = [i for i, label in enumerate(pages) if buttons[label]['selected']]
        return result['pid'], buttons, selected

    pid, buttons, selected = controls()
    assert selected == 0
    targets = []
    for label in pages:
        x, y, width, height = buttons[label]['frame']
        assert 200 < x < 500 and y < 80 and width > 70 and height >= 40
        targets.append((str(round(x * 2 + width)), str(round(y * 2 + height))))
    request('ax', 'close')
    time.sleep(1)
    request('screenshot', '--scale', '4', '-o', 'initial.png')
    for group in range(8):
        window = f'tabs{group}'
        request('window-start', window)
        for index in range(1, 30):
            number = group * 29 + index
            target = number % len(pages)
            request('tap', *targets[target], '85')
            time.sleep(.36)
            request('screenshot', '--scale', '4', '-o', 'selected.png')
            if index in (1, 28, 29):
                owner, _, selected = controls()
                assert owner == pid
                print('tab', number, 'requested', target, 'selected', selected, flush=True)
                request('ax', 'close')
        request('window-end', window)
    return str(pid)

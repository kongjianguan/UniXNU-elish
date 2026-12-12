import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parents[2]
client = root / 'sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py'
bundle = 'com.apple.Preferences'


def require(condition, name):
    if not condition:
        raise ValueError(name)


def one(nodes, **query):
    result, = (n for n in nodes if all(n[key] == value for key, value in query.items()))
    return result


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--tcp', required=True, metavar='IP:4822')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    require(out.is_relative_to(root / '.local'), 'Store raw device evidence in .local')
    out.mkdir(parents=True, mode=0o700)
    steps = []
    metrics = {}

    def call(name, *command, error=None):
        start = time.monotonic()
        request = [sys.executable, '-B', client, '--tcp', args.tcp, *command]
        if command[0] == 'screenshot':
            path = out / (name + '.png')
            request.extend(['-o', path])
        result = subprocess.run(request, capture_output=True, timeout=50)
        ms = round((time.monotonic() - start) * 1000)
        if command[0] != 'screenshot':
            path = out / (name + ('.txt' if result.returncode or command[0] != 'ax' else '.json'))
            path.write_bytes(result.stderr if result.returncode else result.stdout)
        if error:
            require(result.returncode == 1 and error in result.stderr.decode(), name)
        else:
            require(result.returncode == 0, name + ' ' + result.stderr.decode())
        step = dict(name=name, command=command, ms=ms, file=path.name,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(), exit=result.returncode)
        steps.append(step)
        print(name, ms, flush=True)
        with (out / 'requests.jsonl').open('a') as log:
            print(json.dumps(step, ensure_ascii=False), file=log)
        if path.suffix == '.json':
            return json.loads(path.read_bytes())

    def ax(name, op, *params, error=None):
        data = call(name, 'ax', op, '--bundle', bundle, *params, error=error)
        if error:
            return
        require(data['bundle'] == bundle, name)
        if op in ('tree', 'find'):
            return data['nodes']
        require(data['action'] == op and data['dispatched'], name)
        return data

    def screenshot(name):
        time.sleep(0.8)
        call(name, 'screenshot', '--scale', '4')

    def find(name, *params):
        return one(ax(name, 'find', *params))

    def field(name, ref):
        return find(name, '--ref', ref, '--type', 'SearchField', '--editing', 'true')

    status = call('initial', 'ax', 'status')
    require(not status['owned'], 'AX session already active')
    call('open', 'open-app', bundle)
    time.sleep(3)
    try:
        tree = ax('general', 'tree')
        require(call('foreground', 'ax', 'status').get('bundle') == bundle, 'Settings is not active')
        call('foreign', 'ax', 'find', '--bundle', 'com.apple.springboard', '--type', 'Button', error='AX bundle mismatch')
        metrics['general'] = len(tree)
        require(tree[0]['type'] == 'Application' and len(tree) > 2, 'application root')
        require(len(set(n['ref'] for n in tree)) == len(tree), 'duplicate references')
        one(tree, label='通用', type='Button', selected=True)
        item = one(tree, label='显示与亮度', type='Button', visible=True, selected=False)
        ax('ambiguous', 'press', '--label', '通用', error='AX expected one match, got ' +
           str(sum(n['label'] == '通用' for n in tree)))
        require(sum(n['label'] == '通用' for n in tree) > 1, 'ambiguous label')
        ax('missing', 'press', '--label', 'ElishAbsentControl', error='AX expected one match, got 0')
        picked = find('match', '--identifier', item['identifier'], '--type', 'Button', '--label', item['label'],
                      '--selected', 'false', '--enabled', 'true', '--visible', 'true')
        require(item['identifier'] and all(picked[k] == item[k] for k in
                ('identifier', 'type', 'label', 'selected', 'enabled', 'visible')), 'button changed')
        metrics['button_path_changed'] = picked['ref'] != item['ref']
        ax('activate', 'press', '--ref', picked['ref'])
        screenshot('display')
        shown = ax('selected', 'tree')
        metrics['display'] = len(shown)
        selected = one(shown, label='显示与亮度', type='Button', selected=True, visible=True)
        one(shown, label='深色', type='Button', visible=True)
        panel = shown[selected['parent']]
        ax('down', 'scroll', 'down', '--ref', selected['ref'])
        screenshot('lower')
        lower = find('lower-state', '--ref', selected['ref'])
        require(not lower['visible'] and lower['frame'][1] < selected['frame'][1], 'scroll down')
        ax('up', 'scroll', 'up', '--ref', panel['ref'])
        screenshot('higher')
        higher = find('higher-state', '--label', '显示与亮度', '--type', 'Button', '--visible', 'true')
        require(higher['frame'][1] > lower['frame'][1], 'scroll up')
        metrics['scroll_y'] = [n['frame'][1] for n in (selected, lower, higher)]
        call('reveal', 'swipe', '300', '900', '300', '1920', '470')
        time.sleep(1)
        search = find('search', '--type', 'SearchField', '--visible', 'true', '--editing', 'false')
        ax('focus', 'press', '--ref', search['ref'])
        time.sleep(1)
        editing = find('editing', '--type', 'SearchField', '--visible', 'true', '--editing', 'true')
        ref = editing['ref']
        ax('stale', 'press', '--ref', search['ref'], error='AX stale reference')
        require(ax('input', 'input', '蓝牙', '--ref', ref)['verified'], 'text dispatch')
        screenshot('results')
        require(find('typed', '--ref', ref, '--value', '蓝牙', '--editing', 'true')['value'] == '蓝牙', 'text readback')
        results = ax('search-results', 'tree')
        metrics['search'] = len(results)
        require(any(n['label'] == '蓝牙' and n['visible'] and n['frame'][0] < 375 for n in results), 'search results')
        require(ax('clear', 'input', '', '--ref', ref)['verified'], 'clear dispatch')
        require(field('empty', ref)['value'] in ('', editing['value']), 'clear readback')
        ax('cancel', 'press', '--label', '取消', '--type', 'Button', '--visible', 'true')
        time.sleep(1)
        find('cancelled', '--label', '显示与亮度', '--type', 'Button', '--selected', 'true', '--visible', 'true')
        ax('wifi', 'press', '--label', 'Wi-Fi', '--type', 'Button', '--visible', 'true')
        time.sleep(1)
        find('wifi-selected', '--label', 'Wi-Fi', '--type', 'Button', '--selected', 'true')
        other = find('other', '--label', '其他…', '--type', 'StaticText')
        ax('dialog', 'press', '--ref', other['ref'], '--label', '其他…')
        time.sleep(1)
        password = find('secure', '--type', 'SecureTextField', '--visible', 'true')
        require(password['secure'] and not any(password[k] for k in ('label', 'value', 'identifier')), 'redaction')
        ax('protected', 'press', '--ref', password['ref'], error='AX protected target')
        require(find('unchanged', '--ref', password['ref']) == password, 'protected target changed')
        ax('dismiss', 'press', '--label', '取消', '--type', 'Button', '--visible', 'true')
        time.sleep(1)
        require(not ax('dismissed', 'find', '--type', 'SecureTextField'), 'dialog remains')
        ax('return', 'press', '--label', '通用', '--type', 'Button', '--visible', 'true')
        time.sleep(1)
        find('returned', '--label', '通用', '--type', 'Button', '--selected', 'true', '--visible', 'true')
    finally:
        call('close', 'ax', 'close')
        final = call('final', 'ax', 'status')
        for key in ('automation', 'enabled', 'owned'):
            require(final[key] == status[key], 'restore ' + key)
    report = dict(verdict='PASS', bundle=bundle, metrics=metrics, steps=steps)
    (out / 'evidence.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print('PASS', metrics)


if __name__ == '__main__':
    main()

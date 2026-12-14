import hashlib
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image


here = Path(__file__).resolve().parent
root = here.parents[2]
hil = root / '.local/gfx-hil'
prefs = 'com.apple.Preferences'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def session(name, tag):
    folder = hil / name
    image = root / '.local/images' / tag
    gate = json.loads((image / name / 'pregate.json').read_text())
    boot = (folder / 'boot.log').read_text()
    digest = sha(image / (tag + '-debug-hil.img'))
    assert digest == gate['artifacts']['candidate'] and digest in boot
    assert gate['pregate_status'] == gate['stage3_status'] == 'PASS'
    assert boot.count('fastboot 551038f4 product: elish') == boot.count("['18d1:d00d']") == 2
    assert 'returned' in boot.splitlines()[-1]
    log = folder / 'console.log'
    assert '[c3-gui] watchdog deadline reached' in log.read_text(errors='replace')
    metrics = json.loads(subprocess.check_output([sys.executable, '-B', 'scripts/elish-run-metrics.py',
                         log.relative_to(root), '--budget', 'gpu_faults=0'], cwd=root))
    assert metrics == json.loads((folder / 'metrics.json').read_text())
    index = folder / 'requests.jsonl'
    replies = {}
    for line in index.read_text().splitlines():
        row = json.loads(line)
        file = folder / row['file']
        assert sha(file) == row['sha256'] and row['seq'] == len(replies) + 1
        replies[row['seq']] = row
    result = dict(image=digest, requests=sha(index), console=sha(log), swaps=metrics['swaps'], gpu=metrics['gpu'])

    def ax(seq):
        row = replies[seq]
        data = json.loads((folder / row['file']).read_text())
        assert row['status'] == 'OK' and row['argv'][0] == 'ax' and data['bundle'] == prefs
        return data

    def panel(seq, axis=0):
        keys = ax(seq)['nodes']
        assert len(keys) == 38 and all(k['type'] == 'KeyboardKey' and k['visible'] for k in keys)
        start = min(k['frame'][axis] for k in keys)
        end = max(k['frame'][axis] + k['frame'][axis+2] for k in keys)
        labels = [k['label'] for k in keys]
        digits = sum(str(n) in labels for n in range(10))
        assert (digits, labels.count('numbers'), labels.count('letters')) in [(0, 2, 0), (10, 0, 2)]
        return dict(seq=seq, count=len(keys), start=start, end=end, digits=digits)

    def key(seq, label, side=0, axis=0, *, tree=None):
        keys = [k for k in ax(tree or seq - 1)['nodes'] if k['label'].lower() == label and k['enabled'] and not k['secure']]
        target = sorted(keys, key=lambda k: k['frame'][axis])[side]
        row = replies[seq]
        assert row['status'] == 'OK'
        if row['argv'][0] == 'tap':
            x, y, w, h = target['frame']
            assert row['argv'][1:3] == [str(round(x * 2 + w)), str(round(y * 2 + h))]
        else:
            action = ax(seq)
            assert action['action'] == 'press' and action['dispatched'] and action['ref'] == target['ref']

    def typed(digit, letters, q, clear, side=0, axis=0):
        key(digit, '1')
        key(letters, 'letters', side, axis)
        key(q, 'q')
        for seq, expected in ((letters - 2, '1'), (clear - 2, '1q')):
            field, = ax(seq)['nodes']
            assert field['type'] == 'SearchField' and field['editing'] and not field['secure']
            assert field['value'].lower() == expected
        assert replies[clear]['argv'][1:3] == ['input', ''] and ax(clear)['verified']

    fixed = name == 'input22-keys'
    first = 15 if fixed else 14
    result['portrait'] = [panel(first)]
    for i in range(5):
        before = result['portrait'][-1]
        tap = first + 2 + 5 * i
        key(tap, 'letters' if before['digits'] else 'numbers', -1 if i % 2 else 0, tree=before['seq'])
        if i < 4:
            assert replies[tap]['argv'][-1] == ('85' if i < 2 else '250')
        else:
            assert replies[tap]['argv'][:2] == ['ax', 'press']
        result['portrait'].append(panel(tap+2))
    assert [p['digits'] for p in result['portrait']] == ([0, 10, 0, 10, 0, 10] if fixed else [0]*6)
    if fixed:
        assert all((p['start'], p['end']) == (0, 800) for p in result['portrait'])
        typed(47, 50, 52, 55)
        result['landscape'] = [panel(i, 1) for i in (65, 72, 79, 88, 91, 98)]
        assert all((p['start'], p['end']) == (0, 1280) for p in result['landscape'])
        for start in (70, 89):
            side = 0 if start == 70 else -1
            key(start, 'numbers', side, 1)
            typed(start+3, start+7, start+10, start+14, side, 1)
        result['verified_input_and_clear'] = 3
    return result


def pictures():
    result = Image.new('RGB', (640, 616), 'white')
    folder = hil / 'input22-keys'
    for i, seq in enumerate((14, 18, 66, 71)):
        with Image.open(folder / f'{seq:03}.png') as shot:
            assert shot.size == (400, 640)
            if i < 2:
                result.paste(shot.crop((0, 510, 400, 640)), (120, i * 132))
            else:
                wide = shot.transpose(Image.Transpose.ROTATE_90)
                result.paste(wide.crop((0, 226, 640, 400)), (0, 264 + (i-2) * 178))
    return result


if __name__ == '__main__':
    data = {name: session(name, tag) for name, tag in [('input21-keys', 'gfx-keys21'), ('input22-keys', 'gfx-width22')]}
    gallery = pictures()
    if sys.argv[1:] == ['--write']:
        (here / 'results.json').write_text(json.dumps(data, indent=2) + '\n')
        gallery.save(here / 'keyboards.png')
    else:
        assert json.loads((here / 'results.json').read_text()) == data
        with Image.open(here / 'keyboards.png') as stored:
            assert stored.mode == gallery.mode and stored.size == gallery.size
            assert stored.tobytes() == gallery.tobytes()
        print('两次启动、键盘尺寸、面板切换、三组按键输入、清空和截图核验通过')

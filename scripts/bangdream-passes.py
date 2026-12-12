import json
from pathlib import Path
import re
import sys

folder = Path(sys.argv[1])
timeline = json.loads((folder / 'timeline.json').read_text())
process, = timeline['processes']
state, = process['metal_states']
if not state['device_open'] or state['failed'] or timeline['matched'] != timeline['indexed']:
    raise ValueError('Missing device or trace events')
rows = process['readbacks']
if [row['entry'] for row in rows] != list(range(1, len(rows) + 1)):
    raise ValueError('Missing Metal readback entry')


def texture(detail):
    match = re.fullmatch(r'pass (\d+) (color 0|input texture \d+) texture (.*)@(0x[0-9a-f]+) '
                         r'(\d+)x(\d+) f(\d+) L0 S0 (.*); nan (\d+) inf (\d+) black [\d.]+% of (\d+) \w+=(\d+)', detail)
    if not match:
        raise ValueError(detail)
    width, height = int(match[5]), int(match[6])
    count, colored = int(match[11]), int(match[12])
    means = [float(value) for value in re.findall(r' mean ([\d.e+\-]+)', match[8])]
    if (count != width * min(height, 64) or colored > count or int(match[9]) or int(match[10])
            or len(means) not in (3, 4)):
        raise ValueError(detail)
    return dict(stage=int(match[1]), role=match[2], label=match[3], object=match[4], width=width, height=height,
                format=int(match[7]), samples=count, nonzero_rgb=colored, channel_means=means)


buffers = []
for cb in sorted({r['cb'] for r in rows if r['cb'] is not None}):
    events = [r for r in rows if r['cb'] == cb]
    lines = [r['detail'] for r in events]
    summary = re.fullmatch(r'(\d+) targets, (\d+) passes, (\d+) kernels; pass snapshots', lines[0])
    if not summary or int(summary[2]) != 2:
        raise ValueError(lines[0])
    draws = [int(m[1]) for line in lines if (m := re.fullmatch(r'pass \d+: (\d+) draws.*', line))]
    targets = [line for line in lines if re.match(r'pass \d+ (?:color \d+|depth|input texture \d+) texture ', line)]
    if len(targets) != int(summary[1]) or len(draws) != 2:
        raise ValueError(f'Incomplete command buffer {cb}')
    colors = [texture(line) for line in targets if ' depth texture ' not in line]
    first, second = [row for row in colors if row['role'] == 'color 0']
    if (first['stage'], second['stage'], second['label']) != (1, 2, 'CAMetalLayer Display Drawable'):
        raise ValueError(f'Unexpected target order for {cb}')
    inputs = [row for row in colors if row['stage'] == 2 and row['role'].startswith('input')]
    stores = [line for line in lines if 'store 4 to 1' in line]
    buffers.append(dict(cb=cb, started=events[0]['timestamp'], last_event=events[-1]['timestamp'], draws=draws,
                        targets=int(summary[1]), colors=colors, store_changes=stores,
                        camera_bound=any(t['object'] == first['object'] for t in inputs) if inputs else None,
                        depth_unread=sum('depth texture' in line and 'format not read back' in line for line in targets)))
if [item['cb'] for item in buffers] != [256, 257, 258, 259]:
    raise ValueError('Missing command buffers')
print(json.dumps(dict(boot_uuid=process['boot_uuid'], pid=process['pid'], entries=len(rows), buffers=buffers), indent=2))

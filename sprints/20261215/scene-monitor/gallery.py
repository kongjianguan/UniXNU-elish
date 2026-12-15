import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[2] / '.local/gfx-hil'
RUNS = {
    38: ('ui38-scene', 'process-results.json'),
    39: ('ui39-devices', 'devices-results.json'),
    40: ('ui40-final', 'load-results.json'),
    41: ('ui41-flow', 'flow-results.json'),
    45: ('ui45-flow', 'display-results.json'),
    47: ('ui47-flow', 'ranking-results.json'),
}
LIBRARY_LEDGER = 'a03edebcca6c7c1fd25f5213784ebbcb9bd29197d084a609e01c8b2a750ec190'
FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'
WIDTH = 800
MARGIN = 32
GUTTER = 24
CAPTION = 62


def screenshot(version, number):
    run, result = RUNS[version]
    report = json.loads((HERE / result).read_bytes())
    if report['gate']['image'] != f'gfx-scene{version}-debug-hil.img':
        raise ValueError(f'{run} 镜像版本不符')
    protocol = report['requests'] if version == 38 else report['protocol']
    key = 'requests_sha256' if version in (38, 39) else 'ledger_sha256'
    rgb = protocol['screenshots_rgb_sha256'] if version >= 40 else None
    return read_screenshot(run, number, protocol[key], rgb)


def library_screenshot(number):
    return read_screenshot('ui45-library', number, LIBRARY_LEDGER)


def read_screenshot(run, number, ledger_sha256, rgb=None):
    folder = EVIDENCE / run
    ledger = (folder / 'requests.jsonl').read_bytes()
    if hashlib.sha256(ledger).hexdigest() != ledger_sha256:
        raise ValueError(f'{run} 请求清单摘要不符')
    row = json.loads(ledger.splitlines()[number - 1])
    name = f'{number:03d}.png'
    if (row['seq'] != number or row['file'] != name or row['status'] != 'OK'
            or row['argv'][:3] != ['screenshot', '--scale', '2']):
        raise ValueError(f'{run} {name} 截图回执不符')
    with (folder / name).open('rb') as source:
        if hashlib.sha256(source.read()).hexdigest() != row['sha256']:
            raise ValueError(f'{run} {name} 文件摘要不符')
        source.seek(0)
        with Image.open(source) as image:
            if image.size != (WIDTH, 1280):
                raise ValueError(f'{run} {name} 截图尺寸不符')
            pixels = image.convert('RGB')
    if rgb is not None:
        if hashlib.sha256(pixels.tobytes()).hexdigest() != rgb[name]:
            raise ValueError(f'{run} {name} 像素摘要不符')
    return pixels


def crop(image, top, bottom):
    if not 0 <= top < bottom <= image.height:
        raise ValueError('裁切范围超出原图')
    return image.crop((0, top, WIDTH, bottom))


def join_strips(*strips):
    height = sum(part.height for part in strips) + 8 * (len(strips) - 1)
    panel = Image.new('RGB', (WIDTH, height), '#d4dce7')
    y = 0
    for part in strips:
        panel.paste(part, (0, y))
        y += part.height + 8
    return panel


def touch_panel():
    # 分隔同次测试的触点统计、负载参数和历史摘要，省去中间的轨迹画布。
    finished = screenshot(40, 102)
    return join_strips(crop(finished, 76, 201), crop(finished, 1128, 1271), crop(screenshot(40, 106), 120, 450))


def gallery(name, rows):
    font = ImageFont.truetype(FONT, 26, index=2)
    width = MARGIN * 2 + WIDTH * 2 + GUTTER
    height = MARGIN + sum(CAPTION + row[0][1].height for row in rows) + GUTTER * (len(rows) - 1)
    canvas = Image.new('RGB', (width, height), '#f1f4f8')
    draw = ImageDraw.Draw(canvas)
    y = 0
    for row in rows:
        for column, (title, image) in enumerate(row):
            if image.size != (WIDTH, row[0][1].height):
                raise ValueError(f'{title} 裁切尺寸不符')
            x = MARGIN + column * (WIDTH + GUTTER)
            draw.text((x, y + CAPTION // 2 + 2), title, anchor='lm', font=font, fill='#162d46')
            canvas.paste(image, (x, y + CAPTION))
        y += CAPTION + row[0][1].height + GUTTER
    canvas.save(HERE / name, format='PNG')


def scene45():
    search = screenshot(45, 43)
    details = screenshot(45, 46)
    # 快照仅保留标题、进程编号、资源读数和调度统计。
    snapshot = join_strips(crop(details, 237, 444), crop(details, 533, 711), crop(details, 889, 1022))
    gallery('process.png', [
        [('进程列表', crop(screenshot(45, 19), 19, 441)),
         ('进程搜索', join_strips(crop(search, 19, 236), crop(search, 763, 960)))],
        [('进程快照', snapshot),
         ('进程排行悬浮窗', crop(screenshot(45, 63), 19, 553))],
    ])

    comparison = library_screenshot(219)
    gallery('replay.png', [
        [('核心 0–3 全域', crop(library_screenshot(161), 68, 914)),
         ('核心 5', crop(library_screenshot(169), 68, 914))],
        [('帧率与区间慢帧', crop(library_screenshot(179), 669, 1237)),
         ('触控负载对比', crop(library_screenshot(134), 246, 814))],
        [('录制选区与线程', crop(comparison, 68, 551)),
         ('屏幕呈现对比', crop(comparison, 687, 1170))],
    ])


def main():
    gallery('monitor.png', [
        [('性能概览', crop(screenshot(38, 11), 85, 561)),
         ('温度悬浮窗', crop(screenshot(41, 62), 23, 499))],
        [('核心负载与频率分布', crop(screenshot(39, 45), 68, 820)),
         ('网络与磁盘读写', crop(screenshot(41, 74), 68, 820))],
    ])
    gallery('analysis.png', [
        [('录制回看', crop(screenshot(40, 135), 70, 1138)),
         ('两份录制对比', crop(screenshot(40, 151), 70, 1138))],
        [('触控测试与负载记录', touch_panel()),
         ('整机电池趋势', crop(screenshot(40, 140), 352, 966))],
    ])
    scene45()
    chart = screenshot(47, 136).transpose(Image.Transpose.ROTATE_90)
    chart.crop((0, 20, chart.width, 716)).save(HERE / 'thread.png')


if __name__ == '__main__':
    main()

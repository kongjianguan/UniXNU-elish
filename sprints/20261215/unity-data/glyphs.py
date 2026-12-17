import hashlib

from PIL import Image

from evidence import HIL, ROOT, digest, fingerprint, read, receipt, require, rows


SCREENSHOTS = {'input23-region': 20, 'audio24-title': 27, 'ram31-title': 29, 'ram32-title': 29}


def measure(image, left, top, pitch):
    require(image.mode == 'RGB' and left + 28 * pitch <= image.width and top + 2 * pitch <= image.height,
            '标题字格越界')
    cells = []
    for line in range(2):
        for column in range(28):
            if column % 7 == 6:
                continue
            x = left + column * pitch
            y = top + line * pitch
            cell = image.crop((round(x + 0.12 * pitch), round(y + 0.12 * pitch),
                               round(x + 0.88 * pitch), round(y + 0.88 * pitch)))
            size = cell.width * cell.height
            colors = cell.getcolors(size)
            gray = sum(n for n, rgb in colors if min(rgb) >= 128 and max(rgb) <= 155 and max(rgb) - min(rgb) <= 8)
            light = sum(n for n, rgb in colors if min(rgb) >= 205)
            cells.append((size, gray, light))
    area = image.crop((left, top, round(left + 28 * pitch), round(top + 2 * pitch)))
    return dict(positions=len(cells), gray_signature=sum(gray * 10 >= size * 9 for size, gray, _ in cells),
                bright_cells=sum(light > 0 for _, _, light in cells), min_bright_pixels=min(c[2] for c in cells),
                counts_sha256=fingerprint(cells), area_sha256=hashlib.sha256(area.tobytes()).hexdigest())


def audit():
    sprint = ROOT / 'sprints/20261214'
    early = sprint / 'elish-weather-display'
    ref = read(early / 'evidence.json')['illustrations']['login']
    path = early / 'login.png'
    require(ref['source'].endswith('/perf12-native/035.png') and ref['sha256'] == digest(path), '早期截图来源不符')
    with Image.open(path) as image:
        require(image.size == (640, 400), '早期截图尺寸不符')
        old = dict(sha256=digest(path), **measure(image.convert('RGB'), 199, 3, 8.5))
    later = sprint / 'elish-performance'
    record = read(later / 'evidence.json')['perf21a-font-panel-engine-replay']
    crops = {}
    for name in ('title-text.png', 'login-text.png'):
        meta = record['images'][name]
        path = later / name
        x0, y0, x1, y1 = meta['crop']
        with Image.open(path) as image:
            image.load()
            require(digest(path) == meta['sha256'] and image.size == (x1 - x0, y1 - y0), '裁图凭据不符')
            crops[name] = dict(sha256=meta['sha256'], original_sha256=record['files'][meta['source']])
            if name == 'title-text.png':
                crops[name].update(measure(image.convert('RGB'), 88, 6, 17))
    samples = {}
    for name, seq in SCREENSHOTS.items():
        folder = HIL / name
        row, = [r for r in rows(folder / 'requests.jsonl') if r['seq'] == seq]
        shot = receipt(folder, row, 'screenshot')
        with Image.open(shot) as image:
            require(image.size == (400, 640), '标题页方向或分辨率不匹配')
            panel = image.transpose(Image.Transpose.ROTATE_90).convert('RGB')
            samples[name] = dict(request=seq, sha256=digest(shot), **measure(panel, 199, 3, 8.5))
    return dict(perf12=old, perf21a=crops, title_captures=samples,
                distinct_title_regions=len({r['area_sha256'] for r in samples.values()}))

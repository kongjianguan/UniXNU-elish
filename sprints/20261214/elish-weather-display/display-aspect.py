import argparse
import hashlib
import json
from pathlib import Path
import re

import cv2 as cv
import numpy as np


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def features(image, detector):
    points, descriptors = detector.detectAndCompute(image, None)
    return np.float32([point.pt for point in points]), descriptors


def match(source, target, threshold):
    points, a = source
    coords, b = target
    neighbors = cv.BFMatcher(cv.NORM_L2).knnMatch(a, b, k=2)
    valid = [first for first, second in neighbors if first.distance < threshold * second.distance]
    return points[[m.queryIdx for m in valid]], coords[[m.trainIdx for m in valid]]


def screen(folder, shot, controls, texture, detector):
    image = cv.rotate(cv.imread(str(folder / shot), cv.IMREAD_GRAYSCALE), cv.ROTATE_90_COUNTERCLOCKWISE)
    target = features(image, detector)
    x, y = match(texture, target, .7)
    cv.setRNGSeed(270)
    matrix, selected = cv.estimateAffine2D(x, y, ransacReprojThreshold=2, refineIters=25)
    mask = selected.ravel().astype(bool)
    span = np.ptp(y[mask], axis=0)
    if mask.sum() < 100 or min(span / image.shape[::-1]) < .8:
        raise ValueError('Insufficient texture coverage')
    sx, sy = np.linalg.norm(matrix[:, :2], axis=0)
    tree = json.loads((folder / controls).read_text())
    button, = [n for n in tree['nodes'] if n['visible'] and n['label'] == '下一步' and n['type'] == 'Button']
    _, _, height, width = button['frame']
    log = (folder / 'console.log').read_text()
    sizes = set(re.findall(r'r1=game ' + str(tree['pid']) + r' (\d+x\d+)', log))
    size, = sizes
    files = {name: sha256(folder / name) for name in (shot, controls, 'console.log', '002.txt', 'requests.jsonl')}
    for request in map(json.loads, (folder / 'requests.jsonl').read_text().splitlines()):
        if request['file'] in files and request['sha256'] != files[request['file']]:
            raise ValueError(request['file'])
    app = json.loads((folder / '002.txt').read_text())
    if app['identifier'] != tree['bundle'] or tree['bundle'] != 'com.bilibili.star':
        raise ValueError('Unrelated application')
    return dict(folder=str(folder), files=files, shot=shot, size=size, pid=tree['pid'], version=app['version'],
                build=app['build'], native=app['disablesClassicMode'], button_points=[round(width, 3), round(height, 3)],
                inliers=int(mask.sum()), pixel_span=span.tolist(), scale=[float(sx), float(sy)], ratio=float(sx / sy)), image


def top_edge(frame):
    # 原始录像右上方，黑色边框下方是高亮的屏幕。两侧亮度用于排除外壳边缘。
    lines = cv.createLineSegmentDetector().detect(frame)[0]
    best = None
    longest = 0
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        if abs(x1 - x2) < 140 or min(x1, x2) < 780 or max(y1, y2) > 310:
            continue
        k = (y2 - y1) / (x2 - x1)
        if not .12 < k < .33:
            continue
        xs = np.linspace(x1, x2, 80).round().astype(int)
        ys = (y1 + k * (xs - x1)).round().astype(int)
        xs, ys = xs[ys >= 36], ys[ys >= 36]
        if len(xs) < 30:
            continue
        bezel = frame[ys[:, None] - [6, 20, 34], xs[:, None]]
        panel = frame[ys[:, None] + [6, 20, 34], xs[:, None]]
        if np.median(bezel) > 72 or np.median(panel) < 116:
            continue
        if abs(x1 - x2) > longest:
            longest = abs(x1 - x2)
            best = np.float64([[x1, y1], [x2, y2]])
    return best


def edge_distance(reference, frame_features, edge):
    points, width, height = reference
    x, y = match(points, frame_features, .72)
    if len(x) < 75:
        return None
    transform, selected = cv.findHomography(x, y, cv.USAC_MAGSAC, 3, maxIters=10000, confidence=.999)
    if transform is None or selected.sum() < 75:
        return None
    mask = selected.ravel().astype(bool)
    if min(np.ptp(x[mask], axis=0) / [width, height]) < .55:
        return None
    predicted = cv.perspectiveTransform(np.float64([[[0, 0], [width, 0]]]), transform)[0]
    dx, dy = predicted[1] - predicted[0]
    distance = np.abs((edge - predicted[0]) @ [-dy, dx]) / np.hypot(dx, dy)
    return dict(inliers=int(mask.sum()), edge_error_px=round(float(distance.mean()), 3))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('video', type=Path)
    parser.add_argument('texture', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    args = parser.parse_args()
    cv.setNumThreads(4)
    detector = cv.SIFT_create(nfeatures=6000)
    texture = features(cv.imread(str(args.texture), cv.IMREAD_GRAYSCALE), detector)
    base = Path('.local/gfx-hil')
    samples = [('perf09-persist', '093.png', '089.json'), ('perf44-forecast-resume-wide-tap', '055.png', '056.json')]
    records = []
    references = []
    visual = cv.SIFT_create(7200, contrastThreshold=.023)
    for scene, shot, controls in samples:
        record, image = screen(base / scene, shot, controls, texture, detector)
        records.append(record)
        references.append((features(image, visual), image.shape[1], image.shape[0]))
    video = cv.VideoCapture(str(args.video))
    video.set(cv.CAP_PROP_ORIENTATION_AUTO, 0)
    paired = []
    total = int(video.get(cv.CAP_PROP_FRAME_COUNT))
    for number in range(total):
        ok, frame = video.read()
        if not ok or frame.shape[:2] != (1080, 1920):
            raise ValueError('Expected the original 1920 × 1080 recording')
        gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        edge = top_edge(gray)
        if edge is None:
            continue
        details = features(gray, visual)
        distances = [edge_distance(source, details, edge) for source in references]
        if all(distances):
            paired.append(dict(frame=number, edge=edge.tolist(), comparisons=distances))
    video.release()
    if not paired:
        raise ValueError('No paired measurements')
    medians = [float(np.median([p['comparisons'][i]['edge_error_px'] for p in paired])) for i in range(2)]
    report = dict(video_sha256=sha256(args.video), texture_sha256=sha256(args.texture), screens=records,
                  total=total, measured=len(paired), median_edge_error_px=medians, frames=paired)
    print(total, len(paired), medians, [r['ratio'] for r in records])
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()

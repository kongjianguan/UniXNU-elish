import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import numpy as np

from measure import HERE, ROOT, TRACE, verify


PATCH = ROOT / 'drivers/AdrenoMetal/bridge/metal-encoding.patch'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stats(values):
    array = np.asarray(values, dtype=np.float64)
    if not len(array):
        return None
    p50, p95, p99 = np.percentile(array, [50, 95, 99])
    return dict(count=len(array), mean=round(float(array.mean()), 3), p50=round(float(p50), 3),
                p95=round(float(p95), 3), p99=round(float(p99), 3), max=round(float(array.max()), 3))


def image_details(directory, boot_text):
    matches = re.findall(r'(\S+-debug-hil\.img) ([0-9a-f]{64})', boot_text)
    require(len(matches) == 1, f'镜像身份不唯一 {directory.name}')
    image = Path(matches[0][0])
    digest = matches[0][1]
    manifest_path = image.parent / (image.parent.name + '.manifest.json')
    require(manifest_path.is_file(), f'缺少镜像清单 {manifest_path.name}')
    manifest = json.loads(manifest_path.read_text())
    require(manifest.get('image_sha256') == digest, f'镜像摘要与清单不一致 {directory.name}')
    inputs = manifest.get('metal', {}).get('inputs', {})
    return dict(image=image.name, image_sha256=digest, manifest=str(manifest_path.relative_to(ROOT)),
                encoding_patch_sha256=inputs.get(str(PATCH.relative_to(ROOT))))


def load(name):
    directory = ROOT / '.local/gfx-hil' / name
    meta = json.loads((directory / 'encoding-game.json').read_text())
    trace = directory / meta['trace']
    recording = directory / meta['recording']
    checked = verify(recording)
    require(checked['breaks'] == 0 and checked['lost_total'] == 0, f'录制存在中断或丢失 {name}')
    start, end = meta['window']['start_t_us'], meta['window']['end_t_us']
    samples = []
    with recording.open('rb') as stream:
        for line in stream:
            row = json.loads(line)
            if row['record'] == 'sample' and start <= row['sample']['t_us'] <= end:
                samples.append(row['sample'])
    require(len(samples) >= 30, f'游戏窗口内样本不足 {name}')
    expected = meta['game']
    require(all(sample.get('bundle') == expected['bundle'] and sample.get('pid') == expected['pid']
                and sample.get('orientation') == expected['orientation'] and sample.get('hz') == 120
                for sample in samples), f'录制窗口内的游戏前台条件不一致 {name}')
    receipts = [json.loads(line) for line in (directory / 'frames.jsonl').read_text().splitlines()
                if json.loads(line).get('name') == 'game']
    require(len(receipts) == 1, f'游戏跟踪回执不唯一 {name}')
    receipt = receipts[0]
    require(receipt['bytes'] == trace.stat().st_size and receipt['sha256'] == sha(trace), f'游戏跟踪文件不符 {name}')
    boot = (directory / 'boot.log').read_text()
    returned = bool(re.search(r'returned [\d.]+\s*$', boot))
    metrics_path = directory / 'metrics.json'
    gpu = json.loads(metrics_path.read_text()).get('gpu') if metrics_path.is_file() else None
    return directory, meta, trace, receipt, image_details(directory, boot), returned, gpu, checked, samples


def analyze(name):
    directory, meta, trace, receipt, image, returned, gpu, checked, samples = load(name)
    rows = np.memmap(trace, dtype=TRACE, mode='r').view(np.recarray)
    require(len(rows) and TRACE.itemsize == 72, f'游戏跟踪为空或尺寸异常 {name}')
    header = rows[rows.type == 0]
    require(len(header) == 1 and header.d[0] == 2, f'游戏跟踪头异常 {name}')
    require(not np.any((rows.type != 1) & (rows.idx != np.arange(len(rows), dtype=np.uint32))),
            f'游戏跟踪序号不连续 {name}')
    start, end = meta['window']['start_t_us'], meta['window']['end_t_us']
    require(0 < start < end, f'游戏窗口时间异常 {name}')
    commands = rows[(rows.type == 1) & (rows.t0 >= start) & (rows.t3 <= end)]
    require(len(commands), f'游戏窗口没有 Metal 命令 {name}')
    require(np.all(commands.t1 >= commands.t0) and np.all(commands.t3 >= commands.t1), f'命令时间戳异常 {name}')
    scheduled = commands[(commands.t2 >= commands.t1) & (commands.t2 <= commands.t3)]
    submits = rows[(rows.type == 8) & (rows.t0 >= start) & (rows.t0 <= end)]
    passes = rows[(rows.type == 7) & (rows.t0 >= start) & (rows.t0 <= end)]
    timed_passes = passes[(passes.t2 > 0) & (passes.t3 >= passes.t2)]
    frames = rows[(rows.type == 23) & (rows.cpu1 == 4) & (rows.cpu0 == 1)
                  & (rows.t0 >= start) & (rows.t3 <= end)]
    frame_groups = {}
    for width, height, rotation in sorted(set(zip(frames.c.astype(int), frames.d.astype(int), frames.tid.astype(int)))):
        selected = frames[(frames.c == width) & (frames.d == height) & (frames.tid == rotation)]
        times = np.sort(selected.t3.astype(np.int64))
        gaps = np.diff(times)
        frame_groups[f'{width}x{height}r{rotation}'] = dict(
            completions=len(selected),
            interval_us=stats(gaps[gaps > 0]) if len(gaps) else None,
        )
    telemetry = [row for row in samples if row.get('fps_source') == 'app' and row.get('fps') is not None]
    return dict(
        run=name,
        game={key: meta['game'][key] for key in ('bundle', 'version', 'build', 'orientation', 'hz', 'pid')},
        window=meta['window'],
        image=image,
        recording=checked,
        returned=returned,
        gpu_health=gpu,
        trace=dict(path=str(trace.relative_to(ROOT)), bytes=receipt['bytes'], sha256=receipt['sha256']),
        app_samples=dict(
            count=len(samples),
            fps=stats([row['fps'] for row in telemetry]),
            gpu_pct=stats([row['gpu_pct'] for row in samples if row.get('gpu_pct') is not None]),
            gpu_us=stats([row['gpu_us'] for row in samples if row.get('gpu_us') is not None]),
            queue_us=stats([row['queue_us'] for row in samples if row.get('queue_us') is not None]),
        ),
        commands=dict(
            count=len(commands),
            passes_mix={str(k): v for k, v in sorted(Counter(commands.a.astype(int)).items())},
            draws=stats(commands.b),
            encode_us=stats(commands.t1 - commands.t0),
            commit_to_complete_us=stats(commands.t3 - commands.t1),
            commit_to_schedule_us=stats(scheduled.t2 - scheduled.t1),
            schedule_to_complete_us=stats(scheduled.t3 - scheduled.t2),
        ),
        submits=dict(
            count=len(submits),
            call_us=stats(submits.c),
            sync_wait_us=stats(submits.b),
            space_wait_us=stats(submits.d),
        ),
        passes=dict(
            count=len(passes),
            gpu_us=stats(timed_passes.t3 - timed_passes.t2),
            mode_mix={str(k): v for k, v in sorted(Counter(passes.b.astype(int) & 255).items())},
        ),
        drawable_completions=frame_groups,
    )


def delta(before, after):
    if before is None or after is None:
        return None
    return dict(baseline=before, candidate=after, delta=round(after - before, 3),
                pct=round(100 * (after - before) / before, 3) if before else None)


def main():
    parser = argparse.ArgumentParser(description='复算共享 Metal 游戏路径编码与帧提交数据')
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--candidate')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    baseline = analyze(args.baseline)
    candidate = analyze(args.candidate) if args.candidate else None
    comparison = None
    if candidate:
        reasons = []
        patch_digest = sha(PATCH)
        if baseline['image']['image_sha256'] == candidate['image']['image_sha256']:
            reasons.append('基线与候选镜像相同')
        if baseline['game']['bundle'] != candidate['game']['bundle']:
            reasons.append('游戏身份不同')
        if (baseline['game']['version'], baseline['game']['build']) != (
                candidate['game']['version'], candidate['game']['build']):
            reasons.append('游戏版本不同')
        if baseline['game']['orientation'] != candidate['game']['orientation']:
            reasons.append('游戏方向不同')
        if baseline['game']['hz'] != 120 or candidate['game']['hz'] != 120:
            reasons.append('刷新率不是 120 Hz')
        if not baseline['returned'] or not candidate['returned']:
            reasons.append('未确认返回 fastboot')
        for label, row in [('baseline', baseline), ('candidate', candidate)]:
            if row['gpu_health'] and any(row['gpu_health'].get(key) for key in
                                         ('faults', 'restarts', 'smmu_fault_samples', 'vm_failures')):
                reasons.append(f'{label} GPU 健康计数非零')
            if row['commands']['count'] < 100:
                reasons.append(f'{label} 游戏窗口 Metal 命令少于 100')
        if candidate['image']['encoding_patch_sha256'] is None:
            reasons.append('候选镜像清单未包含 metal-encoding.patch')
        elif candidate['image']['encoding_patch_sha256'] != patch_digest:
            reasons.append('候选补丁摘要与当前 metal-encoding.patch 不一致')
        comparison = dict(
            valid=not reasons,
            reasons=reasons,
            expected_encoding_patch_sha256=patch_digest,
            app_fps_mean=delta(baseline['app_samples']['fps'] and baseline['app_samples']['fps']['mean'],
                               candidate['app_samples']['fps'] and candidate['app_samples']['fps']['mean']),
            encode_us_mean=delta(baseline['commands']['encode_us']['mean'],
                                 candidate['commands']['encode_us']['mean']),
            encode_us_p95=delta(baseline['commands']['encode_us']['p95'],
                                candidate['commands']['encode_us']['p95']),
            submit_call_us_mean=delta(baseline['submits']['call_us'] and baseline['submits']['call_us']['mean'],
                                      candidate['submits']['call_us'] and candidate['submits']['call_us']['mean']),
            gpu_pass_us_mean=delta(baseline['passes']['gpu_us'] and baseline['passes']['gpu_us']['mean'],
                                   candidate['passes']['gpu_us'] and candidate['passes']['gpu_us']['mean']),
        )
    output = dict(
        methodology=dict(
            patch=str(PATCH.relative_to(ROOT)),
            patch_sha256=sha(PATCH),
            window='仅统计 encoding-game.json 中 window-start 到 window-end 期间的样本与 Metal 跟踪记录。',
            command_encode='type 1 命令记录的 t1-t0；提交调用为 type 8 记录的 c；GPU 绘制为 type 7 的 t3-t2。',
        ),
        baseline=baseline,
        candidate=candidate,
        comparison=comparison,
    )
    target = args.output or HERE / ('encoding_game_comparison.json' if candidate else 'encoding_game_baseline.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(target)
    print('baseline', baseline['run'], baseline['game']['orientation'], baseline['commands']['count'],
          baseline['commands']['encode_us']['mean'])
    if comparison:
        print('comparison valid', comparison['valid'], comparison['reasons'])
        print('encode mean', comparison['encode_us_mean'], 'submit mean', comparison['submit_call_us_mean'])


if __name__ == '__main__':
    main()

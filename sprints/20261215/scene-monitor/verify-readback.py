import argparse
import csv
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
APP = ROOT / 'scripts/elish-performance-app'
GUARD = ROOT / 'scripts/elish_disk.py'
WORK = ROOT / '.local/gfx-work/readback'
HIL = ROOT / '.local/gfx-hil'
RESULT = HERE / 'readback-results.json'
CLT = Path('/Library/Developer/CommandLineTools')
MIB = 1024**2
sys.path.insert(0, str(APP))
from analyze import frame_streams
from verify import verify


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def recording(folder, expected):
    path, = [p for p in (HIL / folder).glob('*.elishperf') if p.resolve() == p and digest(p) == expected]
    return path


def reserve(lock, peak):
    while True:
        fcntl.flock(lock, fcntl.LOCK_EX)
        check = subprocess.run([sys.executable, '-B', GUARD, '--dry-run', '--profile', 'no-pull',
                                '--peak-mib', str(peak)], cwd=ROOT, stdout=subprocess.PIPE)
        report = json.loads(check.stdout)
        quotas = report['quotas']
        missing = [name for name in ('mac', 'wsl_build', 'vhdx') if quotas[name]['status'] == 'UNAVAILABLE']
        if not missing:
            require(check.returncode == 0 and not report['blocked_by'] and all(q['allowed'] for q in quotas.values())
                    and quotas['mac']['peak'] >= peak*MIB, f'配额不足 {quotas}')
            print('磁盘预检通过', quotas, flush=True)
            return
        fcntl.flock(lock, fcntl.LOCK_UN)
        print('等待读数恢复', missing, flush=True)
        time.sleep(30)


def samples(path, selection):
    with path.open('rb') as stream:
        origin = json.loads(next(stream))['session']['started_us']
        for row in map(json.loads, stream):
            if row['record'] != 'sample':
                continue
            sample = row['sample']
            elapsed = sample['t_us']-origin
            if not selection.get('from_us', 0) <= elapsed <= selection.get('through_us', math.inf):
                continue
            if any(key in selection and selection[key] != sample.get(key) for key in ('bundle', 'pid')):
                continue
            source = selection['source']
            if source == 'primary':
                source = sample.get('fps_source', '')
            elif not dict(frame_streams(sample, source)):
                continue
            yield sample, elapsed, source


def check_csv(path, selection, report, directory):
    csv_path = Path(report.pop('csv')).resolve(strict=True)
    require(csv_path.is_relative_to(directory) and csv_path.suffix == '.csv', 'CSV 路径异常')
    pages = []
    ranked = count = thread_us = 0
    snapshots = set()
    previous_seq = previous_segment = None
    skipped = 0
    canonical = hashlib.sha256()
    fields = ('pid', 'hz', 'cpu_pct', 'app_cpu_pct', 'cycles', 'gpu_mhz', 'temp_c', 'power_mw', 'rss_mb',
              'net_rx_bps', 'net_tx_bps', 'app_disk_read_bps', 'app_disk_write_bps', 'instructions',
              'app_rusage_cycles', 'app_ipc')
    with csv_path.open(encoding='utf-8', newline='') as stream:
        rows = csv.DictReader(stream, strict=True)
        require(rows.fieldnames[-1] == 'cpu_ranking_json' and len(set(rows.fieldnames)) == len(rows.fieldnames),
                'CSV 表头不符')
        for (sample, elapsed, source), row in zip(samples(path, selection), rows, strict=True):
            seq = sample['seq']
            require(None not in row and None not in row.values(), f'CSV 列数异常 {seq}')
            require(int(row['seq']) == seq and round(float(row['elapsed_s'])*1e6) == elapsed and
                    row['source_id'] == source, f'序号、时刻或来源不符 {seq}')
            segment = int(row['segment'])
            if previous_seq is not None and seq != previous_seq+1:
                require(segment > previous_segment, f'筛选间断未分段 {seq}')
                skipped += 1
            previous_seq, previous_segment = seq, segment
            for key in fields:
                if key in sample:
                    require(row[key] and math.isclose(float(row[key]), sample[key], rel_tol=1e-12), f'{seq} {key} 数值不符')
                else:
                    require(row[key] == '', f'{seq} {key} 缺测却有值')
            ranking = row['cpu_ranking_json']
            if 'cpu_ranking' in sample:
                require(json.loads(ranking) == sample['cpu_ranking'], f'进程排行不符 {seq}')
                row['cpu_ranking_json'] = sample['cpu_ranking']
                snapshots.add(sample['cpu_ranking']['t_us'])
                ranked += 1
            else:
                require(ranking == '', f'缺失排行未留空 {seq}')
            canonical.update(json.dumps(row, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()+b'\n')
            if count % 1200 == 0:
                pages.append(dict(samples=0, first_seq=seq))
            pages[-1]['samples'] += 1
            pages[-1]['last_seq'] = seq
            count += 1
            thread_us += sum(t.get('cpu_us', 0) for t in sample.get('threads', []))
    require(count == report['stream_samples'] and pages == report['pages'], '顺序读取与逐页结果不同')
    require(previous_segment == report['segments'], '末页分段与汇总不符')
    require(thread_us == report['thread_cpu_us'], '选中样本的线程累计用时不符')
    report.update(selection=selection, csv_rows=count, ranking_rows=ranked, empty_ranking_rows=count-ranked,
                  ranking_snapshots=len(snapshots), sequence_gaps=skipped,
                  canonical_csv_sha256=canonical.hexdigest())
    csv_path.unlink()
    return report


def run(directory, history, other, flow, proofs):
    binary = directory / 'replay-readback'
    env = dict(os.environ, TMPDIR=str(directory), TEMP=str(directory), TMP=str(directory), COPYFILE_DISABLE='1',
               CLANG_MODULE_CACHE_PATH=str(directory / 'modules'), CFFIXED_USER_HOME=str(directory))
    (directory / 'Library/Caches').mkdir(parents=True)
    subprocess.run([CLT / 'usr/bin/clang', '-fobjc-arc', '-fblocks', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-Wno-deprecated-declarations', '-framework', 'Foundation', '-isysroot', CLT / 'SDKs/MacOSX.sdk',
                    '-I', APP, HERE / 'replay-readback.m', APP / 'EPRecorder.m', '-o', binary],
                   cwd=directory, env=env, check=True)

    def invoke(*args):
        return json.loads(subprocess.check_output([binary, *args], cwd=directory, env=env))

    def read(path, **selection):
        report = invoke('read', path, json.dumps(selection))
        require(report['sha256'] == proofs[path]['sha256'], '生产读取与独立 SHA-256 校验不符')
        return check_csv(path, selection, report, directory)

    full = read(history, source='primary')
    require(full['csv_rows'] == 9985 and full['ranking_rows'] == 0, '历史录制样本总数或排行缺省不符')
    window = read(history, source='primary', from_us=290000000, through_us=630000000)
    require(window['csv_rows'] == 1360 and window['pages'][0]['last_seq'] == 2383 and
            window['pages'][1]['first_seq'] == 2384, '跨页边界不符')
    filtered = read(history, source='app', bundle='com.bilibili.star', pid=299, from_us=294058599,
                    through_us=689057414, target_fps=60)
    require(filtered['pages'][0]['first_seq'] == 1200 and filtered['pages'][-1]['last_seq'] == 2780,
            '选区边界样本遗漏')
    app = read(history, source='app', bundle='com.bilibili.star', pid=299)
    require(app['csv_rows'] == 9433 and app['sequence_gaps'] == 5, '应用来源筛选覆盖不符')
    changed = invoke('replace', history, other)
    require(changed['from'] == proofs[history]['sha256'] and changed['to'] == proofs[other]['sha256'],
            '来源切换副本不符')
    results = dict(full=full, window=window, filtered=filtered, app=app, replaced=changed)
    ranking = read(flow, source='primary')
    require(ranking['ranking_rows'] == 508 and ranking['csv_rows'] == proofs[flow]['samples'], '缺少真机进程排行或导出覆盖不足')
    results['ui47_flow'] = ranking
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    history = recording('owner-1412', 'ef26d16d2c67a826a7ebb33d0fd6c88d0d94f296bee38b53c75a3b2e5454b242')
    other = recording('ui42-flow', 'fecf2658c7db1d0a7e3a467a54ae194d9b5d1be1290b9beb8f373a8fb4fe8605')
    flow = recording('ui47-flow', '961a2d364f9e0e9e7545a50f0149c42a4d9014b5b14bddefb376be02f3500415')
    paths = [history, other, flow]
    inputs = [HERE / 'replay-readback.m', Path(__file__).resolve(), APP / 'EPRecorder.m', APP / 'EPRecorder.h',
              APP / 'EPStore.h', APP / 'verify.py', APP / 'analyze.py', *paths]
    before = {p:digest(p) for p in inputs}
    proofs = {path: verify(path) for path in paths}
    copies = history.stat().st_size + other.stat().st_size
    csv_bytes = max(proofs[history]['samples']*1024, 2*flow.stat().st_size)
    peak = 32 + math.ceil(max(copies, csv_bytes)/MIB)
    require(WORK.resolve() == WORK and not RESULT.is_symlink(), '暂存或回执路径异常')
    with GUARD.open() as lock:
        reserve(lock, peak)
        WORK.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=WORK, prefix='run-') as directory:
            result = run(Path(directory), history, other, flow, proofs)
        require(all(digest(p) == before[p] for p in inputs), '执行期间源文件发生变化')
        hashes = {p.parent.name if p in paths else str(p.relative_to(ROOT)):sha for p,sha in before.items()}
        result.update(inputs=hashes, peak_mib=peak, profile='no-pull', original_hashes_verified=True)
        data = (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()
        if args.write:
            with tempfile.TemporaryDirectory(dir=WORK, prefix='result-') as staging:
                output = Path(staging) / RESULT.name
                output.write_bytes(data)
                output.replace(RESULT)
        require(RESULT.read_bytes() == data, '回执与复算结果不一致')
    print(RESULT.name, digest(RESULT), '历史样本', result['full']['csv_rows'], '选区样本', result['window']['csv_rows'])
    print('排行样本', result['ui47_flow']['ranking_rows'])


if __name__ == '__main__':
    main()

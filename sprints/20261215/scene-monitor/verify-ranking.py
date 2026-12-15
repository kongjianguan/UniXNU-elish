import argparse
import csv
from io import StringIO
import json
import math
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
DISPLAY = runpy.run_path(str(HERE / 'verify-display.py'))
LOAD = DISPLAY['LOAD']
require, small, read, lines, digest = (LOAD[k] for k in ('require', 'small', 'read', 'lines', 'digest'))
FOLDER = LOAD['LOCAL'] / 'gfx-hil/ui47-flow'
IMAGE = '91e0fc19ff133b7763eaaade14a46f975c251659e4783b1c6ed152e20b759973'
LEDGER = '4874a1bce00bf372acb48a1ea52078ab92766bd70b5df9efb69a534434b81ac7'
RESULT = HERE / 'ranking-results.json'


def ranks(samples):
    snapshots = {}
    ages = []
    for s in samples:
        if 'cpu_ranking' not in s:
            continue
        ranking = s['cpu_ranking']
        end, rows = ranking['t_us'], ranking['rows']
        age = s['t_us'] - end
        require(ranking['available'] and 0 <= age <= 2000000 and 1 <= len(rows) <= 3, '排行时间或行数不符')
        require(rows == sorted(rows, key=lambda r:(-r['pct'],r['pid'])) and len({r['pid'] for r in rows}) == len(rows),
                '排行排序或 PID 异常')
        require(all(r['pid'] > 0 and r['name'] and math.isfinite(r['pct']) and r['pct'] >= 0 and r['resident'] >= 0
                    and 0 < r['span_us'] <= 3000000 and set(r) == {'name','pid','pct','resident','span_us'} for r in rows),
                '进程数据异常')
        require(snapshots.setdefault(end,ranking) == ranking, '同一快照跨样本内容变化')
        ages.append(age)
    hud = json.loads(small(FOLDER / '064.txt').read_text().split('\n',1)[1])['hud']['ranking']
    require(hud == snapshots[hud['t_us']], '悬浮窗和录制中的 CPU 快照不一致')
    observed = {}
    for name in ('coreduetd','backboardd','dasd','BanG Dream!','帧率监测'):
        rows = [r for snap in snapshots.values() for r in snap['rows'] if r['name']==name]
        observed[name] = dict(top_three_count=len(rows), in_top_three_us=sum(r['span_us'] for r in rows),
                              above_90_pct_us=sum(r['span_us'] for r in rows if r['pct']>90),
                              cpu_us=round(sum(r['span_us'] * r['pct']/100 for r in rows)))
    return dict(distinct=len(snapshots), samples=len(ages), max_age_us=max(ages), observed=observed,
                hud_matching_snapshot_us=hud['t_us'])


def cursor(samples, start):
    def labels(n):
        return [node['label'] for node in read(FOLDER / f'{n:03d}.json')['nodes']]

    target = read(FOLDER / '118.json')['nodes']
    require(any(n['label']=='设置目标帧率' and n['value']=='用户指定 120 FPS' for n in target) and
            any(n['label']=='目标帧率' and n['selected'] for n in target), '目标帧率筛选未生效')
    entry = next(s for s in samples if s.get('bundle')=='com.bilibili.star')
    details, = [text for text in labels(127) if text.startswith(f"序号 {entry['seq']} ")]
    snap = entry['cpu_ranking']
    age = entry['t_us']-snap['t_us']
    require(f'{age/1000:.0f} ms 前采集' in details and '单核 100%' in details, '采集时间差显示不符')
    for r in snap['rows']:
        require(f"{r['name']}    PID {r['pid']}" in details and f"{r['pct']:.2f}%" in details and
                f"{r['span_us']/1e6:.2f} 秒均值" in details and f"{r['resident']/1048576:.1f} MiB" in details,
                '样本详情排行与原始数据不符')
    thread = 4134
    pid = int(small(FOLDER / 'pid.txt').read_text())
    usage = [(s['t_us']-start,t) for s in samples if s.get('pid')==pid for t in s['threads'] if t['tid']==thread]
    cycle_sum = sum(t.get('cycles',0) for _,t in usage)
    require(any(f'TID {thread}\n' in label and f'CPU 周期 {cycle_sum}' in label for label in labels(133)),
            '线程明细与采样周期总数不符')
    values = []
    for n in (133,137):
        text, = [text for text in labels(n) if text.startswith('录制起点后 ')]
        record, = [(elapsed,t['pct']) for elapsed,t in usage if 'pct' in t and
                   text==f"录制起点后 {elapsed/1e6:.3f} 秒 · 负载 {t['pct']:.2f}%"]
        values.append(dict(elapsed_us=record[0], cpu_pct=record[1]))
    require(values[0]['cpu_pct']==max(t['pct'] for _,t in usage if 'pct' in t) and
            values[1]['elapsed_us'] > values[0]['elapsed_us'], '线程峰值或拖动后的时间不匹配')
    return dict(game_entry_seq=entry['seq'], age_us=age, target_fps=120, thread_id=thread,
                cells=len(usage), cycles=cycle_sum, thread_cursor=values)


def slow_csv(path,samples):
    table = StringIO(newline='')
    stats = LOAD['ANALYZER']['analyze'](path, None, 0, None, table, source='screen',target_fps=120)
    table.seek(0)
    by_sequence = {s['seq']:s for s in samples}
    total, ranked = 0, 0
    for row in csv.DictReader(table):
        source = by_sequence[int(row['sample_seq'])]
        raw = row['cpu_ranking_json']
        require((json.loads(raw) if raw else None)==source.get('cpu_ranking'), '慢帧排行与录制不符')
        total += 1
        ranked += bool(raw)
    require(ranked and total == stats['frames']['screen']['target']['slow_frames'], '慢帧 CSV 数量不符')
    return dict(rows=total, with_ranking=ranked)


def verify():
    result = DISPLAY['check'](FOLDER,'gfx-scene47',IMAGE,LEDGER,109)
    path, = FOLDER.glob('*.elishperf')
    rows = iter(lines(path))
    start = next(rows)['session']['started_us']
    samples = [row['sample'] for row in rows if row['record']=='sample']
    require(len(samples) == result['recording']['proof']['samples'] == 514, '录制样本数异常')
    result['snapshots'] = ranks(samples)
    result['cursor'] = cursor(samples,start)
    result['slow_csv'] = slow_csv(path,samples)
    result['sha256']['step.json'] = digest(FOLDER / 'step.json')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = verify()
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if args.write:
        require(not RESULT.is_symlink(), '输出路径异常')
        RESULT.write_bytes(data)
    require(small(RESULT).read_bytes()==data,'排行和回看实测结果与复算不符')
    print(RESULT.name,digest(RESULT),result['slow_csv'])

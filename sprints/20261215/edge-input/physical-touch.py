from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
import statistics


root = Path(__file__).resolve().parents[3]
folder = root / '.local/gfx-hil/quad25-title'
recording, = folder.glob('*.elishperf')
verify = runpy.run_path(str(root / 'scripts/elish-performance-app/verify.py'))['verify']
proof = verify(recording)
assert proof['sha256'] == '8f70b86ac0adb0a30c0a930c29b463af5be5edd3f518845349b2224b9c524f79'
assert proof['lost_total'] == proof['breaks'] == 0


def distribution(intervals, *, cadence=False):
    if not intervals:
        return {'count': 0}
    ordered = sorted(intervals)
    pct = statistics.quantiles(ordered, n=100, method='inclusive') if len(ordered) > 1 else ordered * 99
    stats = dict(count=len(ordered), p50_us=statistics.median(ordered), p95_us=pct[94], p99_us=pct[98],
                 min_us=ordered[0], max_us=ordered[-1])
    if cadence:
        stats.update(within_7500_9200_us=sum(7500 <= dt <= 9200 for dt in ordered),
                     within_3700_4600_us=sum(3700 <= dt <= 4600 for dt in ordered),
                     over_12500_us=sum(dt > 12500 for dt in ordered))
    return stats


def inspect():
    with recording.open() as stream:
        samples = [row['sample'] for row in map(json.loads, stream) if row['record'] == 'sample']
    sources = Counter()
    touch_intervals, delivery_intervals, latency = [], [], []
    by_bundle = defaultdict(list)
    game_intervals = []
    previous = None
    previous_bundle = None
    series = []
    longest = []
    for sample in samples:
        touch = sample['touch']
        assert not touch.get('overrun') and not touch.get('injected_reports') and not touch.get('hid_errors')
        assert not touch.get('overflows') and not touch.get('forced_releases')
        if touch.get('discontinuity'):
            previous = None
            series = []
        for event in touch.get('changes', []):
            sources[event['source']] += 1
            if event['source'] != 'irq' or 'irq_to_hid_us' not in event:
                previous = None
                series = []
                continue
            delay = event['irq_to_hid_us']
            latency.append(delay)
            game = sample.get('bundle') == 'com.bilibili.star'
            by_bundle[sample.get('bundle') or 'unknown'].append(delay)
            if previous and previous['active'] and event['active'] == previous['active'] and not event['began']:
                hid = event['t_us'] - previous['t_us']
                irq = hid - delay + previous['irq_to_hid_us']
                touch_intervals.append(irq)
                delivery_intervals.append(hid)
                if game and previous_bundle == sample['bundle']:
                    game_intervals.append(irq)
                if 0 < irq <= 12500:
                    series.append(irq)
                    if len(series) > len(longest):
                        longest = series.copy()
                else:
                    series = []
            else:
                series = []
            previous = event
            previous_bundle = sample.get('bundle')
    assert sum(sources.values()) == samples[-1]['touch']['reports'] - samples[0]['touch']['reports']
    return dict(proof=proof, sources=dict(sources), irq_intervals=distribution(touch_intervals, cadence=True),
                hid_intervals=distribution(delivery_intervals, cadence=True),
                game_irq_intervals=distribution(game_intervals, cadence=True), irq_to_hid=distribution(latency),
                foreground_irq_to_hid={name: distribution(group) for name, group in by_bundle.items()},
                longest_continuous=dict(intervals=len(longest), duration_us=sum(longest),
                                        rate_hz=round(1e6 / statistics.mean(longest), 3)))


if __name__ == '__main__':
    print(json.dumps(inspect(), indent=2))

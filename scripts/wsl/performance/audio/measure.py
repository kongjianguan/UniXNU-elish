import argparse
import json
from pathlib import Path
import re


TOKEN = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)=([^ \r\n]+)')
LEGACY_STREAM = re.compile(
    r'\[c3-audio-stream\] stream\[3\]=(\d+) stream\[4\]=(\d+) out_late=(\d+) peak=(\d+)/(\d+)')
LEGACY_FLOW = re.compile(
    r'\[c3-audio-flow\] behind_frames=(\d+) busy=(\d+) reordered=(\d+) pending=(\d+) mask=([0-9a-f]+)')


def values(text):
    numbers = re.findall(r'-?\d+', text)
    return [int(item) for item in numbers]


def tokens(line):
    result = {}
    for key, raw in TOKEN.findall(line):
        result[key] = values(raw) if '/' in raw else int(raw)
    return result


def parse(text):
    records = {
        'stream': [], 'flow': [], 'path': [], 'start': [], 'runtime': [], 'hal': [],
        'onset': [], 'tune': [], 'tune_readback': [], 'control': [],
    }
    incomplete = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith('[c3-audio-stream]'):
            match = LEGACY_STREAM.fullmatch(line)
            if not match:
                incomplete.append({'line': number, 'kind': 'stream'})
                continue
            sent, returned, late, peak, current = map(int, match.groups())
            records['stream'].append({'line': number, 'sent': sent, 'returned': returned,
                                      'late': late, 'peak': peak, 'current': current})
        elif line.startswith('[c3-audio-flow]'):
            match = LEGACY_FLOW.fullmatch(line)
            if not match:
                incomplete.append({'line': number, 'kind': 'flow'})
                continue
            behind, busy, reordered, pending, mask = match.groups()
            records['flow'].append({'line': number, 'behind_frames': int(behind), 'busy': int(busy),
                                    'reordered': int(reordered), 'pending': int(pending),
                                    'mask': int(mask, 16)})
        elif line.startswith('[c3-audio-path]'):
            row = tokens(line)
            row['line'] = number
            if len(row) < 4:
                incomplete.append({'line': number, 'kind': 'path'})
            records['path'].append(row)
        elif line.startswith('[c3-audio-start]'):
            row = tokens(line)
            row['line'] = number
            if not {'write_frames', 'margin_frames', 'skipped_frames', 'lead'} <= row.keys():
                incomplete.append({'line': number, 'kind': 'start'})
            records['start'].append(row)
        elif line.startswith('[c3-audio-runtime]'):
            row = tokens(line)
            row['line'] = number
            if not {'queue_n', 'lead_n', 'starved'} <= row.keys():
                incomplete.append({'line': number, 'kind': 'runtime'})
            records['runtime'].append(row)
        elif line.startswith('[c3-audio-hal]'):
            row = tokens(line)
            row['line'] = number
            if not {'writes', 'frames', 'intervals', 'late', 'miss', 'tc', 'tune', 'base'} <= row.keys():
                incomplete.append({'line': number, 'kind': 'hal'})
            records['hal'].append(row)
        elif line.startswith('[c3-audio-onset]'):
            row = tokens(line)
            row['line'] = number
            records['onset'].append(row)
        elif line.startswith('[c3-audio-tune]'):
            row = tokens(line)
            row['line'] = number
            records['tune'].append(row)
        elif line.startswith('[c3-audio-tune-readback]'):
            row = tokens(line)
            row['line'] = number
            if 'tc' not in row or 'base' not in row:
                incomplete.append({'line': number, 'kind': 'tune_readback'})
            records['tune_readback'].append(row)
        elif line.startswith('[c3-audio-control]'):
            row = tokens(line)
            row['line'] = number
            if 'previous' not in row or 'count' not in row:
                incomplete.append({'line': number, 'kind': 'control'})
            records['control'].append(row)
    return records, incomplete


def last_by_epoch(rows):
    result = {}
    for row in rows:
        if 'epoch' in row:
            result[str(row['epoch'])] = row
    return result


def summarize(text):
    records, incomplete = parse(text)
    hal = records['hal']
    errors = []
    previous = None
    for row in hal:
        if 'writes' not in row:
            continue
        if previous:
            for field in ('writes', 'frames', 'gaps', 'overlaps', 'miss', 'late'):
                if field not in row or field not in previous:
                    continue
                left = previous[field][0] if isinstance(previous[field], list) else previous[field]
                right = row[field][0] if isinstance(row[field], list) else row[field]
                if right < left:
                    errors.append({'kind': 'counter_regressed', 'field': field, 'line': row['line']})
        previous = row
    for epoch, row in last_by_epoch(records['runtime']).items():
        if 'queue' in row and len(row['queue']) == 2 and row['queue'][0] > row['queue'][1]:
            errors.append({'kind': 'queue_min_above_max', 'epoch': int(epoch)})
        if 'sched' in row and len(row['sched']) == 2 and row['sched'][0] > row['sched'][1]:
            errors.append({'kind': 'sched_min_above_max', 'epoch': int(epoch)})
    legacy = None
    if records['stream'] or records['flow']:
        last_stream = records['stream'][-1] if records['stream'] else None
        last_flow = records['flow'][-1] if records['flow'] else None
        legacy = {
            'stream_records': len(records['stream']), 'flow_records': len(records['flow']),
            'last_stream': last_stream, 'last_flow': last_flow,
        }
    return {
        'schema': 'elish.audio.measure.v1',
        'new_diagnostics': bool(records['start'] or records['runtime'] or records['hal']),
        'counts': {key: len(value) for key, value in records.items()},
        'path': records['path'][-1] if records['path'] else None,
        'starts': last_by_epoch(records['start']),
        'runtimes': last_by_epoch(records['runtime']),
        'hal': hal[-1] if hal else None,
        'onsets': last_by_epoch(records['onset']),
        'tunings': records['tune'],
        'tune_readbacks': records['tune_readback'],
        'controls': records['control'],
        'legacy': legacy,
        'incomplete': incomplete,
        'errors': errors,
    }


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('console', type=Path)
    args = parser.parse_args()
    summary = summarize(args.console.read_text(errors='replace'))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary['incomplete'] or summary['errors']:
        raise SystemExit(1)
    if not summary['new_diagnostics'] and not summary['legacy']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()

import argparse
import hashlib
import json
from pathlib import Path


def verify(path):
    sha = hashlib.sha256()
    counts = dict(samples=0, checkpoints=0, breaks=0, lost_total=0)
    offset = 0
    last = None
    footer = None
    with path.open('rb') as stream:
        for number, data in enumerate(stream, 1):
            if footer or not data.endswith(b'\n') or len(data) > 2 * 1024 * 1024:
                raise ValueError(f'第 {number} 行未结束、超长或位于结束行之后')
            row = json.loads(data.decode('utf-8'))
            kind = row['record']
            if number == 1:
                if (kind != 'header' or row['format'] != 'elish.performance.recording' or row['format_version'] != 1
                        or row['timebase']['name'] != 'CLOCK_UPTIME_RAW' or row['timebase']['unit'] != 'microseconds'
                        or not row['device'] or not row['session']['started_utc']):
                    raise ValueError('头部缺失或格式错误')
                start = last = row['session']['started_us']
            elif kind == 'sample':
                sample = row['sample']
                if sample['t_us'] < last or type(sample['seq']) is not int:
                    raise ValueError(f'第 {number} 行时间或序号错误')
                last = sample['t_us']
                counts['samples'] += 1
            elif kind == 'break':
                counts['lost_total'] += row['lost']
                counts['breaks'] += 1
            elif kind in ('checkpoint', 'footer'):
                if row['samples'] != counts['samples'] or row['bytes'] != offset:
                    raise ValueError(f'第 {number} 行计数错误')
                if kind == 'footer':
                    if (row['lost_total'] != counts['lost_total'] or row['ended_us'] < last or not row['ended_utc']
                            or row['duration_us'] != row['ended_us'] - start or row['sha256'] != sha.hexdigest()):
                        raise ValueError('结束行或 SHA-256 错误')
                    footer = row
                    continue
                counts['checkpoints'] += 1
            else:
                raise ValueError(f'第 {number} 行类型错误')
            offset += len(data)
            sha.update(data)
    if not footer:
        raise ValueError('录制未正常结束，无法校验完整性')
    return dict(**counts, bytes=offset, sha256=sha.hexdigest(), duration_us=footer['duration_us'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('recording', type=Path)
    print(json.dumps(verify(parser.parse_args().recording)))

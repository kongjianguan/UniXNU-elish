import argparse
from collections import Counter
import hashlib
from itertools import pairwise
import json
from pathlib import Path
import re
import statistics as st
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT / '.local'
APPS_VERIFY = ROOT / 'scripts/elish-performance-app/verify.py'
EXPECTED = {
    'audio19-title': {
        'console.log': '069a64a8bc1fe526b0e1573b64c31364b1475580ca6c079095ad24b6d5275722',
        'boot.log': '07c3e04b5a892b608ae2990f040dd1b6bd44269b803b837c26ea4f0c27739b9e',
        '4834C5C1-7D12-46FA-AC75-35A16BB5EE38.elishperf':
            '05ff971ed9dfde0c60056153512f1889c65465d06f31161a2a4242a8f495f1a0',
    },
    'audio24-title': {
        'console.log': 'ea1eae3db59379a05362ee765e1acad2890ff5066018628c7e2abbed6f7ee16e',
        'boot.log': '76781dc05569df0d9284ce5c75228b1d7de9806ba10eb9a32c3120e647b31494',
        'B6D05518-CAA7-4E83-8606-C7FC4EF9DA9A.elishperf':
            'fbda14548f9cb6c60d2f2eceeb6d70a74ac015b745d10841c9caf9e95d7e22ac',
    },
}
TIME_SOURCES = {
    'perf_sample_t_us': 'elish-performanced 采样时间戳，使用主机 uptime 的微秒计数',
    'perf_write_us': '驱动从 mach_absolute_time 换算的微秒值，仅在采样与写入相差不超过 100 毫秒时用于积压计算',
    'console_window_us': '显示窗口串口事件中的 us/start_us，已与同一录制的 perf 采样时间交叉核对',
    'candidate_host_us': '新驱动与 HAL 统一使用 absolutetime_to_nanoseconds(mach_absolute_time()) / 1000',
    'acoustic_output': None,
}
STREAM = re.compile(
    r'\[c3-audio-stream\] stream\[3\]=(\d+) stream\[4\]=(\d+) out_late=(\d+) peak=(\d+)/(\d+)')
FLOW = re.compile(
    r'\[c3-audio-flow\] behind_frames=(\d+) busy=(\d+) reordered=(\d+) pending=(\d+) mask=([0-9a-f]+)')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, subject):
    if not condition:
        raise ValueError(str(subject))


def histogram(seq):
    return dict(sorted(Counter(str(value) for value in seq).items()))


def dist(values):
    return [round(value, 3) for value in (
        min(values), st.median(values), st.quantiles(values, n=100, method='inclusive')[94], max(values))]


def active_stats(points):
    require(all(0 < b['t_us'] - a['t_us'] < 500000 for a, b in pairwise(points)), '采样间断')
    return {
        'n': len(points),
        'interval_us': [points[0]['t_us'], points[-1]['t_us']],
        'queue_ms': dist([(a['written'] - a['taken']) / 48 for a in points]),
        'write_lead_ms': dist([(a['written'] - a['timeline']) / 48 for a in points]),
        'send_lead_ms': dist([(a['taken'] - a['timeline']) / 48 for a in points]),
        'unacknowledged': histogram(a['sent'] - a['returned'] for a in points),
        'delta': {key: points[-1][key] - points[0][key]
                  for key in ('sent', 'returned', 'errors', 'late', 'holes')},
    }


def cold_start(rows, index, running):
    before = rows[:index]
    previous = before[-1]['sent']
    require(previous == before[-1]['returned'] and len({a['sent'] for a in before}) == 1, '起播前提交')
    first, = {a['taken'] - (a['sent'] - previous) * 480 for a in running}
    require(first % 480 == 0, '起播位置')

    def ticks(us):
        return (us * 96 + 4) // 5

    low = max(ticks(a['t_us']) - (a['timeline'] + 1) * 400 + 1 for a in rows)
    high = min(ticks(a['t_us'] + 1) - 1 - a['timeline'] * 400 for a in rows)
    require(0 <= low <= high, '主机时钟锚点')
    start = low + (first - 479) * 400, high + (first + 1) * 400 - 1
    prior = []
    for row in before:
        write = row.get('write_us', 0)
        if write and 0 <= row['t_us'] - write <= 100000:
            bounds = [(start[0] - ticks(write + 1) + 1) / 19200, (start[1] - ticks(write)) / 19200]
            prior.append({
                'write_us': write,
                'written': row['written'],
                'first_minus_written_ms': round((first - row['written']) / 48, 3),
                'write_to_choice_ms': [round(value, 3) for value in bounds],
            })
    return {
        'previous_sent': previous,
        'first_frame': first,
        'first_active_us': running[0]['t_us'],
        'choice_us': [round(value / 19.2, 2) for value in start],
        'pre_running_writes': prior,
    }


def serial(text, has_flow, base):
    groups = []
    lines = text.splitlines()
    begin, end_marker = [index for index, line in enumerate(lines, 1) if line.startswith('[c3-window] event=')]
    for line_no, line in enumerate(lines, 1):
        if line.startswith('[c3-audio] TERT_TDM '):
            groups.append([])
        if line.startswith('[c3-audio-stream]'):
            sent, returned, late, peak, current = map(int, STREAM.fullmatch(line).groups())
            groups[-1].append({'line': line_no, 'sent': sent, 'returned': returned,
                               'late': late, 'peak': peak, 'current': current})
        if line.startswith('[c3-audio-flow]'):
            row = groups[-1][-1]
            require(has_flow and 'pending' not in row, line_no)
            behind, busy, reordered, pending, mask = FLOW.fullmatch(line).groups()
            row.update({'behind': int(behind), 'busy': int(busy), 'reordered': int(reordered),
                        'pending': int(pending), 'mask': int(mask, 16)})
    require(len(groups) == 2 and groups[0][-1]['sent'] == groups[0][-1]['returned'] == base, '串口播放分段')
    sessions = []
    for previous, group in zip((0, base), groups):
        end = group[-1]
        require(all(x[key] <= y[key] for x, y in pairwise(group) for key in ('sent', 'returned')), '串口计数倒退')
        session = {
            'n': len(group), 'first_line': group[0]['line'], 'last_line': end['line'],
            'sent': end['sent'] - previous, 'returned': end['returned'] - previous,
            'late_max': max(row['late'] for row in group),
            'first_positive_peak_sent': next((row['sent'] - previous for row in group if row['current']), None),
            'last_peak': end['current'], 'flow': None,
        }
        if has_flow:
            for row in group:
                pending, mask = row['pending'], row['mask']
                require(pending <= 4 and not (mask >> pending) and not (mask & 1), row['line'])
                require(row['sent'] - row['returned'] == pending - mask.bit_count(), row['line'])
            require(all(x[key] <= y[key] for x, y in pairwise(group) for key in ('busy', 'reordered', 'behind')),
                    '会话计数')
            session['flow'] = {
                'behind_frames': end['behind'], 'behind_ms': round(end['behind'] / 48, 3),
                'first_max_line': next(row['line'] for row in group if row['behind'] == end['behind']),
                'busy': end['busy'], 'reordered': end['reordered'],
                'pending': histogram(row['pending'] for row in group),
                'masks': histogram(row['mask'] for row in group),
                'last_two': [
                    {'line': row['line'], 'sent': row['sent'], 'returned': row['returned'],
                     'pending': row['pending'], 'mask': row['mask'],
                     'retired_inferred': row['sent'] - previous - row['pending']}
                    for row in group[-2:]
                ],
            }
        sessions.append(session)
    marked = [row for row in groups[-1] if begin < row['line'] < end_marker]
    errors = [number for number, line in enumerate(lines, 1) if line.startswith('[c3-audio]') and
              any(marker in line for marker in (' failed ', 'APR command=', 'configured=0', 'timed out'))]
    return {
        'pre_game': sessions[0], 'game_session': sessions[1],
        'sent': end['sent'], 'returned': end['returned'],
        'title_rows': len(marked),
        'title_first_last_sent': [marked[0]['sent'], marked[-1]['sent']],
        'title_first_last_returned': [marked[0]['returned'], marked[-1]['returned']],
        'configured': len(set(re.findall(r'^\[c3-audio\] CS35L41 (\w+) .* configured=1 ', text, re.M))),
        'failure_lines': errors,
    }


def title_window(text):
    matches = []
    for line in text.splitlines():
        if line.startswith('[c3-window]') and 'event=end' in line and 'name=musictitle' in line:
            fields = {key: int(value) for key, value in re.findall(r'([a-z_]+)=(\d+)', line)}
            matches.append((fields['start_us'], fields['us'], fields['retires']))
    require(len(matches) == 1, '标题窗口记录')
    return matches[0]


def measure(name):
    folder = LOCAL / 'gfx-hil' / name
    files = EXPECTED[name]
    for relative, expected in files.items():
        require(sha(folder / relative) == expected, f'{name} 输入摘要变化 {relative}')
    recording = folder / next(key for key in files if key.endswith('.elishperf'))
    console = folder / 'console.log'
    boot = folder / 'boot.log'
    pid = int((folder / 'pid.txt').read_text())
    proof = json.loads(subprocess.check_output([sys.executable, '-B', str(APPS_VERIFY), str(recording)]))
    require(proof['breaks'] == proof['lost_total'] == 0, name)
    with recording.open() as stream:
        header = json.loads(next(stream))['session']
        samples = [row['sample'] for row in map(json.loads, stream) if row['record'] == 'sample']
    rows = [sample['audio'] for sample in samples]
    on = [index for index, audio in enumerate(rows) if audio['state'] & 1]
    require(on == list(range(on[0], on[-1] + 1)), '输出会话间断')
    cold = cold_start(rows, on[0], rows[on[0]:on[-1] + 1])
    game = [rows[index] for index in on
            if samples[index].get('pid') == pid and samples[index].get('bundle') == 'com.bilibili.star']
    active = [audio for audio in game
              if audio['t_us'] >= game[0]['t_us'] + 2000000 and audio.get('write_us') and
              0 <= audio['t_us'] - audio['write_us'] <= 100000]
    require(all((audio['rate'], audio['period_frames'], audio['io_frames'], audio['lead_frames']) ==
                (48000, 480, 128, 960) for audio in active), name)
    text = console.read_text(errors='replace')
    require('[c3-gui] watchdog deadline reached' in text and
            '[c3-audio] HAL union mount stage=5 status=0' in text, '看门狗或 HAL')
    boot_text = boot.read_text()
    require(boot_text.count('fastboot 551038f4 product: elish') >= 2 and '18d1:d00d' in boot_text, '回归凭据')
    stats = serial(text, name == 'audio24-title', cold['previous_sent'])
    window_start, window_end, retires = title_window(text)
    title = [audio for audio in active if window_start <= audio['t_us'] < window_end]
    return {
        'pid': pid,
        'recording_us': proof['duration_us'],
        'samples': proof['samples'],
        'started_utc': header['started_utc'],
        'sha256': {key: sha(folder / key) for key in files},
        'counters': {key: max(audio[key] for audio in rows) for key in ('errors', 'late', 'holes', 'resyncs')},
        'counter_changes': [
            {'start_us': a['t_us'], 'end_us': b['t_us'], 'errors': b['errors'], 'late': b['late'],
             'holes': b['holes'], 'sent_delta': b['sent'] - a['sent'], 'returned_delta': b['returned'] - a['returned']}
            for a, b in pairwise(rows) if any(a[key] != b[key] for key in ('errors', 'late', 'holes'))
        ],
        'cold': cold,
        'active': active_stats(active),
        'title': active_stats(title),
        'window_us': [window_start, window_end],
        'display_retires': retires,
        'serial': stats,
        'measured_out_frames': None,
        'acoustic_latency_ms': None,
    }


def option_console(paths):
    sys.path.insert(0, str(ROOT / 'scripts/wsl/performance/audio'))
    from measure import summarize
    output = {}
    bad = False
    for raw in paths:
        path = Path(raw).resolve()
        summary = summarize(path.read_text(errors='replace'))
        output[str(path)] = summary
        if summary['errors'] or summary['incomplete'] or not (summary['new_diagnostics'] or summary['legacy']):
            bad = True
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if bad:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--console', action='append', default=[])
    args = parser.parse_args()
    if args.console:
        option_console(args.console)
        return
    data = {name: measure(name) for name in EXPECTED}
    result = {
        'schema': 'elish.audio.baseline.v1',
        'runs': data,
        'time_sources': TIME_SOURCES,
        'limits': {
            'acoustic_trigger_to_sound': '未验证，现有文件没有外部麦克风波形和触发时间',
            'audio_video_sync': '未验证，只有软件时间线、显示退役计数和音频回执',
        },
    }
    encoded = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    path = HERE / 'baseline.json'
    if args.write:
        if not args.console:
            path.write_bytes(encoded)
    require(path.is_file() and path.read_bytes() == encoded, '复算结果与 baseline.json 不一致')
    print('AUDIO BASELINE RECOMPUTE PASS', hashlib.sha256(encoded).hexdigest())


if __name__ == '__main__':
    main()

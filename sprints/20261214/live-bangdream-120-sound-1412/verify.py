from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HIL = ROOT / '.local/gfx-hil'
LOCAL = timezone(timedelta(hours=8))
PID = 310
START, END = 460, 500


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    with path.open('rb') as stream:
        yield from map(json.loads, stream)


def cli(script, *args):
    return json.loads(subprocess.check_output([sys.executable, '-B', 'scripts/' + script, *args], cwd=ROOT))


def summary(values):
    cuts = statistics.quantiles(values, n=100, method='inclusive')
    return dict(median=round(statistics.median(values), 3), p95=round(cuts[94], 3), p99=round(cuts[98], 3))


def capture(folder, tag, pid, seconds):
    image_dir = ROOT / '.local/images' / tag
    manifest = image_dir / (tag + '.manifest.json')
    meta = read(manifest)
    gate_file = image_dir / folder.name / 'pregate.json'
    gate = read(gate_file)
    stage = read(image_dir / 'report.json')
    receipt = read(image_dir / 'build-receipt.json')
    boot = (folder / 'boot.log').read_text()
    image_sha = sha(image_dir / meta['image'])
    assert image_sha in boot and image_sha == meta['image_sha256'] == gate['artifacts']['candidate']
    assert image_sha == stage['target']['image_sha256'] == receipt['image_sha256']
    assert stage['verdict'] == 'PASS' and stage['blocks'] == 0 and gate['stage3_status'] == 'PASS'
    assert meta['watchdog_image_suffix'] is bool(seconds) and f'elish-gui-probe-seconds={seconds}' in meta['args']
    assert meta['game']['version'] == '10.1.3' and meta['game']['build'] == '32'
    assert gate['tier'] == 'tier_2' and gate['phase'] == 'pre_review' and gate['pregate_status'] == 'PASS'
    assert len(gate['checks']) == 7 and all(x['returncode'] == 0 and x['status'] == 'PASS' for x in gate['checks'])
    assert gate['verified_patch_count'] == gate['closed_inventory_count'] == 53
    assert sha(image_dir / 'release-recipe.toml') == gate['artifacts']['recipe'] == receipt['recipe_sha256']
    requests = list(lines(folder / 'requests.jsonl'))
    assert all(r['status'] == 'OK' and sha(folder / r['file']) == r['sha256'] for r in requests)
    swipes = sum(r['argv'][0] == 'swipe' for r in requests)
    assert swipes == (6 if seconds else 0)
    path, = folder.glob('*.elishperf')
    assert path.name == (folder / 'active-name.txt').read_text().strip()
    header = next(lines(path))['session']
    started = datetime.fromisoformat(header['started_utc']).astimezone(LOCAL)
    returned, = re.findall(r'^(\d\d:\d\d:\d\d) returned ', boot, re.M)
    recovered = datetime.combine(started.date(), datetime.strptime(returned, '%H:%M:%S').time(), LOCAL)
    if recovered < started:
        recovered += timedelta(days=1)
    recovery = boot[boot.rindex('fastboot ' if seconds else 'returned '):]
    assert all(value in recovery for value in ('551038f4', 'elish', '18d1:d00d'))
    options = []
    if not seconds:
        assert path.name.startswith('2EE') and 'orderly reboot' in boot
        assert header['started_us'] == 146982406
        options = ['--start', '313.017594', '--end', '353.017594']
    report = cli('elish-performance-app/analyze.py', path, '--pid', str(pid), '--bundle', 'com.bilibili.star',
                 '--target-fps', '120', *options)
    integrity = report['recording']
    assert integrity['breaks'] == integrity['lost_total'] == 0
    frames = {}
    for key in ('app', 'screen'):
        source = report['frames'][key]
        frames[key] = {k: source[k] for k in ('fps', 'intervals', 'duration_us', 'interval_us', 'changes_2x',
                                              'repeated_2x', 'slow_frames', 'missed_refreshes', 'over_33333_us')}
    hashes = {name: sha(folder / name) for name in ('boot.log', 'requests.jsonl')}
    hashes.update(image=image_sha, manifest=sha(manifest), pregate=sha(gate_file), recording=sha(path),
                  stage1=sha(image_dir / 'report.json'), recipe=receipt['recipe_sha256'], build=sha(image_dir / 'build-receipt.json'))
    result = dict(image=meta['image'], kernel=meta['kernel_tag'], watchdog_s=seconds, pid=pid,
                  start=boot[:8], returned=recovered.isoformat(), recording_start=started.isoformat(),
                  recovery='watchdog' if seconds else 'manual', breaks=integrity['breaks'], lost=integrity['lost_total'],
                  recording_us=integrity['duration_us'], samples=integrity['samples'], requests_ok=len(requests),
                  selected_samples=report['selected_samples'], frames=frames, sha256=hashes)
    return result, report, path


def live():
    folder = HIL / 'sound-1412'
    result, report, _ = capture(folder, 'gfx-audio-long14', PID, 0)
    assert result['recording_us'] == 2877867043 and report['segments'] == 1
    assert (report['start_us'], report['end_us']) == (START * 1000000, END * 1000000)
    assert 'touch' not in report and 'audio' not in report
    result['window_us'] = [report['start_us'], report['end_us']]
    result['gpu'] = {k: report['metrics'][k] for k in ('gpu_pct', 'gpu_mhz', 'gpu_us', 'queue_us', 'draws')}
    result['gpu_pct_adjusted'] = report['gpu_pct_adjusted']
    result['log_scopes'] = {}
    boots = set()
    for scope in ('launch', 'live'):
        summary_file = folder / scope / 'game-summary.json'
        decoded = folder / scope / 'decoded.jsonl'
        data = read(summary_file)
        game = [r for r in lines(decoded) if r['pid'] == PID]
        boots.update(r['boot'] for r in game)
        errors = sum(r['pc'] in (2079694064, 2079726260) or 'audio' in r['fields'] for r in game)
        result['log_scopes'][scope] = dict(game_events=len(data['game']), decoded_pid=len(game),
                                          pid_audio_errors=errors, audio_matches=len(data['audio']))
        result['sha256'][scope + '_summary'] = sha(summary_file)
        result['sha256'][scope + '_decoded'] = sha(decoded)
    boot, = boots
    dispatch = folder / 'live/dispatch.jsonl'
    source = folder / 'live/session-events.ndjson'
    result['sha256'].update(dispatch=sha(dispatch), session_events=sha(source))
    events = [r for r in lines(dispatch) if START * 19200000 <= r['ticks'] < END * 19200000]
    index = Counter((r['machTimestamp'], r['threadID'], r['traceID'] >> 32) for r in lines(source)
                    if r.get('processID') == PID and r.get('category') == 'EventDispatch'
                    and r['subsystem'] == 'com.apple.UIKit' and r['bootUUID'].replace('-', '') == boot
                    and START * 19200000 <= r['machTimestamp'] < END * 19200000)
    assert all(r['pid'] == PID for r in events)
    assert Counter((r['ticks'], r['thread'], r['fmt']) for r in events) == index and max(index.values()) == 1
    counts = Counter(r['fmt'] for r in events)
    delivered = sum(r['public'][4] == '1' for r in events if r['fmt'] == 189162214)
    assert delivered == counts[189148671] == counts[189152063] == 661
    result['ui'] = dict(evaluated=counts[189162214], delivered=delivered)
    return result


def title(name, tag):
    folder = HIL / name
    pid = int((folder / 'pid.txt').read_text())
    result, report, path = capture(folder, tag, pid, 480)
    samples = [r['sample'] for r in lines(path) if r['record'] == 'sample']
    running = [s['audio'] for s in samples if s.get('pid') == pid and s['audio']['state'] & 1]
    active = [a for a in running if a['t_us'] >= running[0]['t_us'] + 2000000 and a['write_us']
              and 0 <= a['t_us'] - a['write_us'] <= 100000]
    assert all((a['rate'], a['period_frames'], a['io_frames']) == (48000, 480, 128) for a in active)
    lead, = {a['lead_frames'] for a in active}
    audio = dict(running=len(running), active=len(active), lead_frames=lead, rate=48000, period_frames=480,
                 io_frames=128, active_us=[active[0]['t_us'], active[-1]['t_us']],
                 outstanding=Counter(str(a['sent'] - a['returned']) for a in active))
    for left, right in [('written', 'timeline'), ('taken', 'timeline'), ('written', 'taken')]:
        audio[left + '_minus_' + right + '_ms'] = summary([(a[left] - a[right]) / 48 for a in active])
    audio['counters'] = {k: max(s['audio'][k] for s in samples) for k in ('errors', 'late', 'resyncs', 'holes')}
    console = folder / 'console.log'
    text = console.read_text(errors='replace')
    metrics = cli('elish-run-metrics.py', console.relative_to(ROOT), '--budget', 'gpu_faults=0')
    assert metrics == read(folder / 'metrics.json') and metrics['swaps']['t'] == 480
    assert '[c3-gui] watchdog deadline reached' in text and '[c3-audio] HAL union mount stage=5 status=0' in text
    window, = metrics['windows']
    assert window['name'] == 'musictitle'
    result['sha256'].update(console=sha(console), metrics=sha(folder / 'metrics.json'))
    result['serial_window'] = {k: window[k] for k in ('start_us', 'end_us', 'intervals', 'mean_us')}
    result['gpu'] = {k: metrics['gpu'][k] for k in ('faults', 'restarts', 'smmu_fault_samples', 'vm_failures')}
    amps = re.findall(r'^\[c3-audio\] CS35L41 (\w+) .* configured=1 ', text, re.M)
    assert sorted(amps) == sorted('BRH BLH BRL BLL TRH TLH TLL TRL'.split())
    streams = re.findall(r'^\[c3-audio-stream\] stream\[3\]=(\d+) stream\[4\]=(\d+) out_late=(\d+) peak=(\d+)/(\d+)$', text, re.M)
    sent, returned, _, peak, run_peak = map(int, streams[-1])
    assert len(streams) == text.count('[c3-audio-stream]') and sent == returned > 0
    audio.update(amps_configured=len(amps), serial_samples=len(streams), sent=sent, returned=returned,
                 max_out_late=max(int(s[2]) for s in streams), peak=peak, run_peak=run_peak)
    result['audio'] = audio
    loads = re.findall(r'^\[elish-cpufreq\].*?d0=\S+?,l(\d+).*?d1=\S+?,l(\d+).*?d2=\S+?,l(\d+)', text, re.M)
    result['cpu_domains'] = dict(samples=len(loads), nonzero=[sum(int(v) > 0 for v in col) for col in zip(*loads)])
    touch = [s['touch'] for s in samples]
    changes = [e for t in touch for e in t.get('changes', [])]
    assert [(e['active'], e['began']) for e in changes] == [(256, 256), (0, 0)] * 6
    assert changes[-1]['t_us'] < window['start_us']
    result['touch'] = {k: touch[-1][k] for k in ('reports', 'irq', 'irq_gaps', 'overflows', 'hid_errors',
                                                'forced_releases', 'firmware_resets', 'read_errors')}
    result['touch'].update(initial_read_errors=touch[0]['read_errors'], changes=len(changes),
                           usb_swipes=6, game_changes=report['touch']['changes'],
                           serial_read_errors=int(re.findall(r'^\[touch-latency\].*?read_err=(\d+)', text, re.M)[-1]),
                           hold_us=[b['t_us'] - a['t_us'] for a, b in zip(changes[::2], changes[1::2])])
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('校验需要启用 Python 断言')
    data = {'session_sha256': sha(HERE / 'session.json'), 'sound-1412': live(),
            'touch18-title': title('touch18-title', 'gfx-touch18'), 'audio19-title': title('audio19-title', 'gfx-audio19')}
    session = read(HERE / 'session.json')
    hashes = data['sound-1412']['sha256']
    assert session['image']['sha256'] == hashes['image'] and session['image']['manifest_sha256'] == hashes['manifest']
    assert session['image']['report_sha256'] == hashes['stage1'] and session['attended_no_watchdog']
    if sys.argv[1:] == ['--json']:
        print(json.dumps(data, indent=2, allow_nan=False))
    else:
        assert data == read(HERE / 'measurements.json')
        results = read(HERE / 'results.json')
        assert results['session_sha256'] == data['session_sha256']
        report = (HERE / 'REPORT.md').read_text()
        assert results['human_observation'] and results['human_observation'] in report
        for node in results['nodes'].values():
            assert node['verdict'] == '' and all(v is None for v in node['metrics'].values())
            assert node['observation'] in report
        print('三轮来源、录制完整性、观测值与会话摘要复算一致')

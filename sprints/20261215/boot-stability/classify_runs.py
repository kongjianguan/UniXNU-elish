import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HIL = ROOT / '.local/gfx-hil'
IMAGES = ROOT / '.local/images'
DEFAULT_RUNS = (
    'queue11-system-install',
    'queue12-system-install',
    'queue13-system-install',
    'queue15-textures',
    'queue16-reports',
    'queue17-textures',
)
OPEN_PID = re.compile(r'\[elish-debug\] open pid=(\d+) rc=0\b')
PROC_LINE = re.compile(r'^\[c3-procs\] t=(\d+)\b.*\b(\d+):adrenoprobed\b', re.M)
GUI_T = re.compile(r'^\[c3-gui\] t=(\d+)\b', re.M)
WINDOW_START = re.compile(r'^\[c3-window\] event=start name=([A-Za-z0-9_.-]+)\b', re.M)
DEADLINE = '[c3-gui] watchdog deadline reached'


def read_json(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def manifest_duration(tag):
    path = IMAGES / tag / (tag + '.manifest.json')
    doc = read_json(path)
    found = [int(arg.split('=', 1)[1]) for arg in doc['args'] if arg.startswith('elish-gui-probe-seconds=')]
    require(len(found) == 1 and found[0] > 0, tag + ': watchdog duration')
    return doc, found[0], path


def debug_service(console):
    open_pids = [int(pid) for pid in OPEN_PID.findall(console)]
    unique_open = list(dict.fromkeys(open_pids))
    snapshots = [{'t': int(t), 'pid': int(pid)} for t, pid in PROC_LINE.findall(console)]
    proc_pids = list(dict.fromkeys(row['pid'] for row in snapshots))
    restart = len(unique_open) > 1 and unique_open[-1] in proc_pids
    return {
        'open_pids': open_pids,
        'unique_open_pids': unique_open,
        'proc_snapshots': snapshots,
        'proc_pids': proc_pids,
        'restart_confirmed': restart,
        'pid_transition': '->'.join(map(str, unique_open)) if len(unique_open) > 1 else None,
        'basis': 'same-boot [elish-debug] open pid changes and later pid appears as adrenoprobed in [c3-procs]',
    }


def crash_reports(folder, console, requests):
    reports = []
    last_pid = None
    unique_open = list(dict.fromkeys(int(pid) for pid in OPEN_PID.findall(console)))
    if len(unique_open) > 1:
        last_pid = unique_open[-1]
        marker = f'[elish-debug] open pid={last_pid} rc=0'
        prefix = console[:console.index(marker)]
        starts = WINDOW_START.findall(prefix)
        restart_window = starts[-1] if starts else None
    else:
        restart_window = None
    restart_seq = None
    if restart_window:
        matches = [row['seq'] for row in requests if row['argv'][:2] == ['window-start', restart_window]]
        if matches:
            restart_seq = matches[-1]
    for path in sorted(folder.glob('adrenoprobed-*.ips')):
        head, body = path.read_text(errors='replace').split('\n', 1)
        header = json.loads(head)
        report = json.loads(body)
        path_arg = '/private/var/mobile/Library/Logs/CrashReporter/' + path.name
        touched = [row['seq'] for row in requests if any(path_arg in arg for arg in row['argv'])]
        first_seq = min(touched) if touched else None
        attributed = (
            first_seq is not None and restart_seq is not None and first_seq > restart_seq
        )
        reports.append({
            'file': path.name,
            'timestamp': header.get('timestamp'),
            'capture_time': report.get('captureTime'),
            'pid': report.get('pid'),
            'proc_launch': report.get('procLaunch'),
            'exception': report.get('exception'),
            'first_request_seq': first_seq,
            'restart_window': restart_window,
            'restart_window_request_seq': restart_seq,
            'preexisting_before_restart_observation': (
                first_seq is not None and restart_seq is not None and first_seq < restart_seq
            ),
            'attributed_to_current_boot': attributed,
            'used_as_restart_proof': False,
        })
    return reports


def failure_category(folder, job):
    failure = (folder / 'failure.log').read_text(errors='replace') if (folder / 'failure.log').is_file() else ''
    install = (folder / 'install.log').read_text(errors='replace') if (folder / 'install.log').is_file() else ''
    retries = [json.loads(line) for line in (folder / 'retries.jsonl').read_text().splitlines() if line.strip()] if (folder / 'retries.jsonl').is_file() else []
    if '0xe8008019' in install:
        category = 'install_signature_rejected'
    elif install and 'TimeoutError' in install:
        category = 'install_transfer_timeout'
    elif 'CDC response timed out' in failure or any('CDC response timed out' in row.get('error', '') for row in retries):
        category = 'debug_cdc_response_timeout'
    elif 'TCP connection closed prematurely' in failure or any('TCP connection closed prematurely' in row.get('error', '') for row in retries):
        category = 'debug_tcp_closed'
    elif 'FileNotFoundError' in failure and '/None' in failure:
        category = 'host_missing_task_script'
    elif job.get('state') != 'captured' or job.get('problems'):
        category = 'other_host_task_error'
    else:
        category = None
    stages = json.loads((folder / 'stages.json').read_text()) if (folder / 'stages.json').is_file() else []
    return {
        'host_task_failed': category is not None,
        'category': category,
        'stage': stages[-1]['task'] if stages else None,
        'retries': retries,
        'job_state': job.get('state'),
        'job_problems': job.get('problems', []),
        'failure_tail': failure.splitlines()[-1] if failure else None,
    }


def inspect_run(name):
    folder = HIL / name
    require(folder.is_dir(), name + ': evidence directory missing')
    result = read_json(folder / 'result.json')
    job = result['job']
    timing = read_json(folder / 'timing.json')
    boot = (folder / 'boot.log').read_text(errors='replace')
    console = (folder / 'console.log').read_text(errors='replace')
    events = [json.loads(line) for line in (folder / 'events.jsonl').read_text().splitlines() if line.strip()]
    requests = [json.loads(line) for line in (folder / 'requests.jsonl').read_text().splitlines() if line.strip()]
    metrics = read_json(folder / 'metrics.json')
    manifest, manifest_watchdog, manifest_path = manifest_duration(job['tag'])
    require(job['watchdog'] == manifest_watchdog, name + ': job watchdog differs from image manifest')
    require(job['sha256'] == manifest['image_sha256'], name + ': image digest differs from manifest')
    require(manifest['image_sha256'] in boot, name + ': boot log image digest missing')
    deadline_console = console.count(DEADLINE)
    deadline_events = sum(DEADLINE in row['line'] for row in events)
    deadline_reached = deadline_console > 0
    require((job['recovery'] == 'watchdog') == deadline_reached, name + ': recovery flag disagrees with deadline marker')
    host_reboot = [row for row in requests if row['argv'][0] in ('reboot', 'shutdown')]
    boot_count = boot.count("Sending 'boot.img'")
    fastboot_identity_count = len(re.findall(r'^.*fastboot \S+ product: elish$', boot, re.M))
    returned_count = len(re.findall(r'^\d\d:\d\d:\d\d returned\b', boot, re.M))
    require(boot_count == 1 and fastboot_identity_count == 2 and returned_count == 1, name + ': boot cycle count')
    gui_times = [int(value) for value in GUI_T.findall(console)]
    require(gui_times, name + ': no GUI samples')
    last_gui_t = gui_times[-1]
    last_event = events[-1]
    returned_ns = timing['returned_ns']
    elapsed_return = (returned_ns - timing['boot_start_ns']) / 1e9
    after_boot_ok = (returned_ns - timing['boot_ok_ns']) / 1e9
    last_event_elapsed = (last_event['host_ns'] - timing['boot_start_ns']) / 1e9
    silence = (returned_ns - last_event['host_ns']) / 1e9
    require(silence >= 0, name + ': returned before last event')
    returned_before_watchdog_s = elapsed_return < manifest_watchdog
    last_gui_shortfall_s = manifest_watchdog - last_gui_t
    early_return = (
        job['recovery'] == 'returned'
        and not deadline_reached
        and not host_reboot
        and (returned_before_watchdog_s or last_gui_shortfall_s > 3)
    )
    watchdog_complete = deadline_reached and job['recovery'] == 'watchdog' and last_gui_t >= manifest_watchdog - 3
    if early_return:
        recovery_state = 'early_return'
    elif watchdog_complete:
        recovery_state = 'watchdog_return'
    else:
        recovery_state = 'inconsistent'
    debug = debug_service(console)
    reports = crash_reports(folder, console, requests)
    failure = failure_category(folder, job)
    boot_ms = metrics['boot_ms']
    swaps = metrics['swaps']
    require(boot_ms.get('first_frame', 0) > 0 and swaps.get('accepted', 0) > 0, name + ': no rendered frame')
    files = {}
    for filename in ('result.json', 'timing.json', 'boot.log', 'console.log', 'requests.jsonl', 'events.jsonl', 'metrics.json',
                     'failure.log', 'install.log', 'retries.jsonl', 'stages.json'):
        path = folder / filename
        if path.is_file():
            files[filename] = digest(path)
    return {
        'run': name,
        'evidence_dir': str(folder.relative_to(ROOT)),
        'tag': job['tag'],
        'image_sha256': manifest['image_sha256'],
        'boot': {
            'boot_cycles': boot_count,
            'fastboot_identity_receipts': fastboot_identity_count,
            'returned_receipts': returned_count,
            'first_frame_ms': boot_ms.get('first_frame'),
            'display_start_ms': boot_ms.get('display_start'),
            'accepted_swaps': swaps.get('accepted'),
            'reached_desktop_frames': True,
        },
        'watchdog': {
            'configured_seconds': manifest_watchdog,
            'job_watchdog_seconds': job['watchdog'],
            'job_seconds': job['seconds'],
            'job_seconds_matches_watchdog': job['seconds'] == job['watchdog'],
            'job_early_requested': job['early'],
            'recovery_flag': job['recovery'],
            'deadline_console_lines': deadline_console,
            'deadline_event_lines': deadline_events,
            'deadline_reached': deadline_reached,
            'last_gui_t_seconds': last_gui_t,
            'last_gui_shortfall_seconds': last_gui_shortfall_s,
            'last_event_elapsed_seconds': round(last_event_elapsed, 3),
            'silence_before_return_seconds': round(silence, 3),
            'elapsed_to_return_seconds': round(elapsed_return, 3),
            'returned_after_boot_ok_seconds': round(after_boot_ok, 3),
            'returned_before_watchdog_seconds': returned_before_watchdog_s,
            'host_reboot_requested': bool(host_reboot),
            'watchdog_complete': watchdog_complete,
        },
        'device_recovery': recovery_state,
        'early_return': early_return,
        'debug_service': debug,
        'crash_reports': reports,
        'host_task_failure': failure,
        'sources': files,
    }


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('runs', nargs='*', default=list(DEFAULT_RUNS))
    parser.add_argument('--out', type=Path, default=HERE / 'evidence' / 'queue11-17-classification.json')
    args = parser.parse_args()
    runs = [inspect_run(name) for name in args.runs]
    doc = {
        'schema_version': 1,
        'kind': 'boot-resume-classification',
        'scope': 'offline recomputation from existing queue evidence',
        'rules': {
            'watchdog_seconds': 'image manifest elish-gui-probe-seconds, cross-checked with job.watchdog; job.seconds is retained only as metadata',
            'early_return': 'recovery=returned, no watchdog deadline marker, no host reboot request, and elapsed return before watchdog or last GUI sample short by more than 3 seconds',
            'watchdog_return': 'recovery=watchdog, watchdog deadline marker present, and last GUI sample reaches configured watchdog within 3 seconds',
            'debug_process_restart': 'multiple distinct rc=0 [elish-debug] open pid values in one boot and the later pid appears as adrenoprobed in [c3-procs]',
            'host_task_failure': 'failure.log, install.log, retries.jsonl and job.problems classified independently from device recovery',
            'crash_report': 'copied .ips is attributed to this boot only when its first request sequence does not precede the restart window',
        },
        'runs': runs,
    }
    out = args.out.resolve()
    require(out.is_relative_to(HERE), 'output path must stay inside boot-stability')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
    for row in runs:
        wd = row['watchdog']
        dbg = row['debug_service']
        print(
            row['run'],
            'recovery=' + row['device_recovery'],
            'early=' + str(row['early_return']).lower(),
            'debug_restart=' + str(dbg['restart_confirmed']).lower(),
            'job=' + str(row['host_task_failure']['category']),
            'elapsed=' + str(wd['elapsed_to_return_seconds']),
            'watchdog=' + str(wd['configured_seconds']),
            'last_gui=' + str(wd['last_gui_t_seconds']),
        )


if __name__ == '__main__':
    main()

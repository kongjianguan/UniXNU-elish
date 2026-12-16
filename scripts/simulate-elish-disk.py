import fcntl
import json
import subprocess
import sys

from elish_disk import DAY, GIB, MAX_RECORDS, MIB, ROOT, VHDX_PEAK, WSL_PEAK, budget, checked_history, select


def reservation():
    script = ROOT / 'scripts/elish_disk.py'
    with script.open() as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        attempt = subprocess.run(['bash', '-c', 'exec 9<"$1"; exec "$2" -B "$1" --guard --profile debug',
                                  'reservation', script, sys.executable], capture_output=True, text=True)
        if attempt.returncode != 1 or attempt.stderr.strip() != 'disk reservation busy':
            raise ValueError('concurrent reservation was not refused by flock')
    with script.open() as next_owner:
        fcntl.flock(next_owner, fcntl.LOCK_EX | fcntl.LOCK_NB)


def simulate():
    timelines = {}
    for key, gb in [('mac', 68), ('wsl_build', 15), ('vhdx', 220)]:
        limit = gb * GIB
        high, low = (limit * 9 + 9) // 10, limit * 8 // 10
        active = False
        steps = []
        for usage in (high - 1, high, low + 1, low, high - 1, limit, limit + 1):
            result = budget(key, usage, 0, limit, active)
            active = result['pressure']
            steps.append((result['status'], active, result['allowed']))
        if steps != [('OK', False, True), ('WARN', True, True), ('OK', True, True),
                     ('OK', False, True), ('OK', False, True), ('WARN', True, True), ('OVER', True, False)]:
            raise ValueError((key, steps))
        timelines[key] = dict(trigger=high, stop=low, hard=limit, steps=len(steps))
    reserve = [budget('mac', used, peak, free) for used, peak, free in (
        (67 * GIB, GIB, GIB), (67 * GIB, GIB + 1, 2 * GIB), (41 * GIB, GIB, GIB - 1))]
    if [r['deficit'] for r in reserve] != [0, 1, 1] or budget('wsl_build', 0, 0, GIB)['allowed']:
        raise ValueError(reserve)

    start = 10 * DAY
    log = dict(path='old.log', kind='log', bytes=8 * MIB, mtime=DAY, birth=DAY)
    image = dict(path='copy.img', kind='duplicate', bytes=32 * MIB, mtime=0, birth=0)
    stock = [image, log, dict(image, path='extra.img'), dict(log, path='recent.log', mtime=start)]
    chosen, skipped = select(stock, 40 * MIB, {}, start)
    if chosen != [log, image] or skipped != [dict(path='recent.log', reason='recent')]:
        raise ValueError(chosen)
    deleted = {r['path']: dict(deleted=start, bytes=r['bytes']) for r in chosen}
    rebuilt = dict(image, birth=start + 2 * 3600)
    avoided = 0
    for hour in (3, 24, 48):
        now = start + hour * 3600
        unprotected, _ = select([rebuilt], image['bytes'], {}, now)
        planned, skipped = select([rebuilt], image['bytes'], deleted, now)
        if planned or not skipped or unprotected != [rebuilt]:
            raise ValueError('reselected rebuilt image')
        avoided += sum(r['bytes'] for r in unprotected)
    if select([dict(image, birth=start + DAY)], 1, deleted, now)[0]:
        raise ValueError('24 hour boundary')
    if not select([dict(image, birth=start + DAY + 1)], 1, deleted, now)[0]:
        raise ValueError('unexpected protection for a later independent copy')
    shortage = budget('mac', 68 * GIB + 1, 512 * MIB, GIB)
    available, _ = select([log], shortage['target_bytes'], {}, start)
    if shortage['allowed'] or available != [log] or shortage['deficit'] <= log['bytes']:
        raise ValueError('insufficient candidates')

    full = {f'old-{i}.log': dict(deleted=DAY, bytes=1) for i in range(MAX_RECORDS)}
    checked_history(dict(active=True, history=full))
    selected, rejected = select([log, image], 40 * MIB, full, start)
    if selected or [r['reason'] for r in rejected] != ['history full', 'history full']:
        raise ValueError('full history')
    full['copy.img'] = full.pop('old-0.log')
    if select([dict(image, birth=start)], 1, full, start)[0]:
        raise ValueError('full history permits a repeated path')
    full.pop('copy.img')
    selected, rejected = select([log, image], 40 * MIB, full, start)
    if selected != [log] or rejected != [dict(path=image['path'], reason='history full')]:
        raise ValueError('last history slot')
    for key, peak in [('wsl_build', WSL_PEAK), ('vhdx', VHDX_PEAK)]:
        used = timelines[key]['hard'] - peak
        if (not budget(key, used, peak, peak)['allowed'] or budget(key, used + 1, peak, peak)['allowed']
                or budget(key, used, peak, peak - 1)['allowed'] or budget(key, used, peak, -1)['allowed']):
            raise ValueError(f'{key} reservation boundary')
    reservation()
    for usage, code in ((68 * GIB, 0), (68 * GIB + 1, 1)):
        snapshot = dict(ssh=dict(win=False, wsl=False), quota_bytes=dict(mac=usage))
        gate = subprocess.run([ROOT / 'scripts/elish-status.sh', '--gate', '--allow-offline',
                               '--from-json', '/dev/stdin'], input=json.dumps(snapshot), capture_output=True, text=True)
        if gate.returncode != code or (code and 'OVER mac' not in gate.stderr):
            raise ValueError(gate)
    return dict(simulation='PASS', timelines=timelines, peak_deficits=[r['deficit'] for r in reserve],
                history_capacity=MAX_RECORDS, exclusive_reservation='PASS', remote_peak_boundaries='PASS',
                rebuild_after_hours=2, avoided_rebuilds=3, estimated_bytes_avoided=avoided,
                blocked_deficit=shortage['deficit'], candidate_bytes=log['bytes'])


if __name__ == '__main__':
    print(json.dumps(simulate(), indent=2))

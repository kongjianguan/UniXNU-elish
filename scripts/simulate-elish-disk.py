import json
import subprocess

from elish_disk import DAY, GIB, MIB, ROOT, budget, select


def simulate():
    timelines = {}
    for key, gb in [('mac', 52), ('wsl_build', 15), ('vhdx', 220)]:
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
        (51 * GIB, GIB, GIB), (51 * GIB, GIB + 1, 2 * GIB), (41 * GIB, GIB, GIB - 1))]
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
    shortage = budget('mac', 52 * GIB + 1, 512 * MIB, GIB)
    available, _ = select([log], shortage['target_bytes'], {}, start)
    if shortage['allowed'] or available != [log] or shortage['deficit'] <= log['bytes']:
        raise ValueError('insufficient candidates')

    for usage, code in ((52 * GIB, 0), (52 * GIB + 1, 1)):
        snapshot = dict(ssh=dict(win=False, wsl=False), quota_bytes=dict(mac=usage))
        gate = subprocess.run([ROOT / 'scripts/elish-status.sh', '--gate', '--allow-offline',
                               '--from-json', '/dev/stdin'], input=json.dumps(snapshot), capture_output=True, text=True)
        if gate.returncode != code or (code and 'OVER mac' not in gate.stderr):
            raise ValueError(gate)
    return dict(simulation='PASS', timelines=timelines, peak_deficits=[r['deficit'] for r in reserve],
                rebuild_after_hours=2, avoided_rebuilds=3, estimated_bytes_avoided=avoided,
                blocked_deficit=shortage['deficit'], candidate_bytes=log['bytes'])


if __name__ == '__main__':
    print(json.dumps(simulate(), indent=2))

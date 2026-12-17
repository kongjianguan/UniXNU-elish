import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

from elish_status_gate import GIB, HIGH_WATER, LIMITS, LOW_WATER, quota_tag


ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / '.local'
RELEASES = LOCAL / 'disk-disposable.json'
STATE = LOCAL / 'disk-history.json'
DAY = 86400
MIB = 1024 ** 2
MAX_RECORDS = 512
WSL_ROOT = Path('/home/misaka/workspace/unixnu-elish-build')
WSL_PEAK = 4 * GIB
VHDX_PEAK = 6 * GIB


def budget(key, used, peak, free, active=False):
    limit = LIMITS[key]
    if type(used) is not int or used <= 0 or type(free) is not int or free < 0:
        return dict(status='UNAVAILABLE', allowed=False, limit=limit, peak=peak, used=used)
    pressure = used >= HIGH_WATER[key] or (active and used > LOW_WATER[key])
    deficit = max(0, used + peak - limit, peak - free)
    return dict(status=quota_tag(key, used), allowed=not deficit, used=used, limit=limit,
                trigger=HIGH_WATER[key], stop=LOW_WATER[key], peak=peak, free=free,
                deficit=deficit, pressure=pressure, target_bytes=used - LOW_WATER[key] if pressure else 0)


def select(rows, target, history, now):
    chosen, excluded = [], []
    remaining = MAX_RECORDS - len(history)
    if remaining < 0:
        raise ValueError('history exceeds capacity')
    for row in sorted(rows, key=lambda r: (r['kind'] != 'log', r['mtime'], r['path'])):
        record = history.get(row['path'].casefold())
        if record and min(now, row['birth']) <= record['deleted'] + DAY:
            excluded.append(dict(path=row['path'], reason='rebuilt'))
        elif row['kind'] == 'log' and now - row['mtime'] < 7 * DAY:
            excluded.append(dict(path=row['path'], reason='recent'))
        elif row['bytes'] <= 0:
            excluded.append(dict(path=row['path'], reason='no allocated blocks'))
        elif remaining == 0:
            excluded.append(dict(path=row['path'], reason='history full'))
        elif target > 0:
            chosen.append(row)
            if not record:
                remaining -= 1
            target -= row['bytes']
    return chosen, excluded


def read_map(file):
    if file.is_symlink():
        raise ValueError(f'unsafe path: {file}')
    if not file.exists():
        return {}
    if not file.is_file() or file.stat().st_size > 512 * 1024:
        raise ValueError(f'unsafe ledger: {file}')
    data = json.loads(file.read_text())
    if not isinstance(data, dict) or len(data) > MAX_RECORDS:
        raise ValueError(f'invalid ledger: {file}')
    return data


def checked_history(state):
    history = state.get('history', {})
    if (type(state.get('active', False)) is not bool or not isinstance(history, dict)
            or len(history) > MAX_RECORDS or (state and set(state) != {'active', 'history'})):
        raise ValueError('invalid disk history')
    for name, record in history.items():
        if (name != name.casefold() or not isinstance(record, dict)
                or type(record.get('deleted')) is not int or record['deleted'] <= 0
                or type(record.get('bytes')) is not int or record['bytes'] < 0):
            raise ValueError(f'invalid history record: {name}')
    return history


def fingerprint(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f'not a private regular file: {path}')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked_path(name):
    if len(name) > 300 or not re.fullmatch(r'(?:images/[A-Za-z0-9_-][A-Za-z0-9._-]*/)?[A-Za-z0-9_-][A-Za-z0-9._-]*\.(log|img)', name):
        raise ValueError(f'outside disposable scope: {name}')
    path = LOCAL / name
    for parent in path.parents:
        if parent == ROOT:
            break
        if parent.is_symlink() or (parent / '.git').exists():
            raise ValueError(f'protected directory: {parent}')
    return path


def candidates():
    grants = read_map(RELEASES)
    rows, excluded = [], []
    names = {name.casefold() for name in grants}
    if len(names) != len(grants):
        raise ValueError('ambiguous disposable paths')
    for name, grant in grants.items():
        path = checked_path(name)
        if not path.exists():
            continue
        identity = fingerprint(path)
        info = path.stat()
        kind = 'log' if path.suffix == '.log' else 'duplicate'
        if digest(path) != grant['sha256']:
            excluded.append(dict(path=name, reason='changed'))
            continue
        row = dict(path=name, kind=kind, bytes=info.st_blocks * 512, mtime=info.st_mtime,
                   birth=getattr(info, 'st_birthtime', info.st_mtime), identity=identity)
        if kind == 'duplicate':
            keep = checked_path(grant['keep'])
            if grant['keep'].casefold() in names or keep.suffix != '.img' or keep.samefile(path):
                raise ValueError(f'no independent retained image: {name}')
            row.update(keep=grant['keep'], keeper_identity=fingerprint(keep))
            if digest(keep) != grant['sha256']:
                excluded.append(dict(path=name, reason='different contents'))
                continue
        cited = subprocess.run(['git', '--no-optional-locks', 'grep', '-qiF', '-e', path.name, '--', '.'], cwd=ROOT)
        if cited.returncode not in (0, 1):
            raise RuntimeError('cannot verify evidence references')
        if cited.returncode == 0:
            excluded.append(dict(path=name, reason='referenced'))
            continue
        if busy(path):
            excluded.append(dict(path=name, reason='busy or unverified'))
            continue
        rows.append(row)
    return rows, excluded


def busy(path):
    opened = subprocess.run(['lsof', '-t', '--', path], capture_output=True)
    return opened.returncode != 1 or bool(opened.stdout or opened.stderr)


def save(state):
    if len(state['history']) > MAX_RECORDS:
        raise ValueError('history full: review protected objects')
    if read_map(STATE) == state:
        return
    tmp = STATE.with_suffix('.new')
    with tmp.open('x') as file:
        json.dump(state, file, separators=(',', ':'))
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(STATE)


def local_du(*args):
    transient = re.compile(r'du: ' + re.escape(str(LOCAL)) + r'/elish-status\.[A-Za-z0-9]{8}(?:/[^\n]*)?: No such file or directory')
    for attempt in range(4):
        result = subprocess.run(['du', *args], text=True, capture_output=True, env={**os.environ,'LC_ALL':'C'})
        if result.returncode == 0:
            return result.stdout
        errors = result.stderr.splitlines()
        if attempt==3 or not errors or not all(transient.fullmatch(line) for line in errors):
            sys.stderr.write(result.stderr)
            result.check_returncode()
        time.sleep(.15 * (attempt + 1))


def local_usage():
    return int(local_du('-sk', ROOT).split()[0]) * 1024


def reclaim(rows, history, now):
    used = local_usage()
    if used > LOW_WATER['mac'] and rows:
        # 先持久化整批保护记录，中断后宁可保留尚未删除的对象。
        pending = {r['path'].casefold(): dict(deleted=now, bytes=r['bytes']) for r in rows}
        save(dict(active=True, history={**history, **pending}))
        for row in rows:
            path = checked_path(row['path'])
            if busy(path):
                raise RuntimeError(f'busy or unverified: {path}')
            if 'keep' in row and fingerprint(checked_path(row['keep'])) != row['keeper_identity']:
                raise RuntimeError('retained image changed')
            if fingerprint(path) != row['identity']:
                raise RuntimeError(f'changed: {path}')
            path.unlink()
            key = row['path'].casefold()
            history[key] = pending[key]
            used = local_usage()
            if used <= LOW_WATER['mac']:
                break
    save(dict(active=used > LOW_WATER['mac'], history=history))
    return used


def wsl_check(root):
    if root.resolve() != WSL_ROOT:
        raise ValueError('unexpected WSL quota root')
    build = WSL_ROOT / 'build'
    used = int(subprocess.check_output(['du', '-sb', build], text=True).split()[0]) if build.is_dir() else 0
    free = shutil.disk_usage(root).free
    check = budget('wsl_build', used, WSL_PEAK, free)
    print(json.dumps(dict(wsl_build=check, volume_free=free, volume_peak=VHDX_PEAK)))
    if check['status'] == 'UNAVAILABLE':
        return 2
    return 0 if check['allowed'] and free >= VHDX_PEAK else 1


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--dry-run', action='store_true')
    action.add_argument('--apply', action='store_true')
    action.add_argument('--guard', action='store_true')
    action.add_argument('--wsl-check', type=Path)
    parser.add_argument('--profile', choices=['local', 'debug', 'venus', 'no-pull'], default='local')
    parser.add_argument('--peak-mib', type=int, default=0)
    args = parser.parse_args()
    if args.wsl_check:
        return wsl_check(args.wsl_check)
    building = args.profile != 'local'
    if args.peak_mib < 0 or (args.apply and building) or (args.guard and not building):
        parser.error('invalid mode or peak')
    if LOCAL.is_symlink() or (LOCAL / '.git').exists():
        raise ValueError('unsafe .local')
    if args.guard or args.apply:
        lock = 9 if args.guard else Path(__file__).open()
        if args.guard and not os.path.samestat(os.fstat(lock), Path(__file__).stat()):
            raise ValueError('missing build reservation')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('disk reservation busy')
    state = read_map(STATE)
    history = checked_history(state)
    floor = {'local': 0, 'no-pull': 16, 'debug': 512, 'venus': 512}[args.profile]
    peak = max(args.peak_mib, floor) * MIB
    if building:
        disk = json.loads(subprocess.check_output([ROOT / 'scripts/elish-status.sh', '--disk-json']))
    else:
        disk = dict(mac=local_usage())
    mac = budget('mac', disk['mac'], peak, shutil.disk_usage(ROOT).free, state.get('active', False))
    checks = dict(mac=mac)
    if building:
        checks['wsl_build'] = budget('wsl_build', disk['wsl_build'], WSL_PEAK, disk['wsl_free'])
        checks['vhdx'] = budget('vhdx', disk['vhdx'], VHDX_PEAK, min(disk['host_free'], disk['wsl_free']))
    now = int(time.time())
    needed = mac.get('target_bytes', 0)
    rows, excluded = candidates() if needed or not mac['allowed'] else ([], [])
    plan, protected = select(rows, needed, history, now)
    blocked = {r['path'] for r in protected}
    planned = sum(r['bytes'] for r in plan)
    report = dict(mode='apply' if args.apply else 'guard' if args.guard else 'dry-run',
                  profile=args.profile, history_slots=MAX_RECORDS - len(history), quotas=checks,
                  candidates=[r for r in rows if r['path'] not in blocked],
                  excluded=excluded + protected, selected=[r['path'] for r in plan],
                  planned_bytes=planned, remaining_to_stop=max(0, needed - planned))
    if args.apply and mac['status'] != 'UNAVAILABLE' and (needed or state.get('active')):
        report['after_bytes'] = reclaim(plan, history, now)
        checks['mac'] = budget('mac', report['after_bytes'], peak, shutil.disk_usage(ROOT).free, True)
    report['blocked_by'] = [key for key, row in checks.items() if not row['allowed']]
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if any(row['status'] == 'UNAVAILABLE' for row in checks.values()):
        return 2
    return 0 if all(row['allowed'] for row in checks.values()) else 1


if __name__ == '__main__':
    sys.exit(main())

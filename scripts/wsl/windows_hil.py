from contextlib import ExitStack
from datetime import datetime, timezone
import fcntl
import hashlib
import os
from pathlib import Path
import re
import runpy
import select
import shutil
import subprocess
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
STAGING = Path('/mnt/c/hil-staging')
RUNS = Path('/mnt/c/hil-runs')
LOCKS = [ROOT / '.local/hil-queue/queue.lock', ROOT / '.local/p2-work/board.lock']


def reserve(stack):
    inherited = os.environ.get('ELISH_HIL_LOCKS', '').split()
    if inherited and len(inherited) != len(LOCKS):
        raise ValueError('Invalid HIL locks')
    for index, path in enumerate(LOCKS):
        if path.resolve() != path:
            raise ValueError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        stream = (stack.enter_context(os.fdopen(os.dup(int(inherited[index])), 'a')) if inherited
                  else stack.enter_context(path.open('a')))
        if not os.path.samestat(os.fstat(stream.fileno()), path.stat()):
            raise ValueError('HIL lock file changed')
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def check_run(run, image, expected):
    sys.path.insert(0, str(SCRIPTS))
    live = runpy.run_path(str(SCRIPTS / 'elish-live-test.py'))
    read = live['read_json']
    if not live['RUN_ID'].fullmatch(run) or (RUNS / run).exists() or (STAGING / run).exists():
        raise ValueError('Invalid or reused HIL run')
    info = live['inspect_image'](ROOT, image, False)
    if info['sha256'] != expected or info['watchdog_seconds'] != 900:
        raise ValueError('Expected R45 image')
    session_path, = (ROOT / 'sprints').glob(f'????????/live-upstream-{run}/session.json')
    session = read(session_path)
    plan = live['Plan'](ROOT)
    plan.synchronized()
    if (session['run_id'] != run or session['suite_id'] != 'upstream' or session['image'] != info
            or session['commit'] != live['commit'](ROOT)
            or session['attended_no_watchdog'] or session['plan_sha256'] != plan.sha256
            or live['digest'](session_path) != read(session_path.parent / 'results.json')['session_sha256']):
        raise ValueError('Mismatched upstream session')
    evidence = image.parent / run
    preflight = read(evidence / 'live-preflight.json')
    if (preflight['go'] is not True or preflight['missing'] or preflight['image'] != info
            or preflight['suite_id'] != 'upstream' or preflight['status']['fastboot_host'] != 'win'):
        raise ValueError('Missing local upstream preflight')
    gate = read(evidence / 'pregate.json')
    if live['digest'](evidence / 'status.json') != gate['status_sha256']:
        raise ValueError('Mismatched status snapshot')
    if gate['tier'] != 'tier_2' or gate['phase'] != 'pre_review':
        raise ValueError('Expected tier_2 pre_review')
    ready = set(session['ready']).intersection(plan.describe('upstream')['ready'])
    if not ready:
        raise ValueError('No ready upstream node')
    for node in ready:
        live['check_gate'](plan.nodes[node], session, gate)
    recipe = image.parent / 'release-recipe.toml'
    if live['digest'](recipe) != info['artifacts']['recipe']:
        raise ValueError('Recipe changed after preflight')
    manifest = read(image.with_name(image.name.removesuffix('-debug-hil.img') + '.manifest.json'))
    inputs = tomllib.loads(recipe.read_text())['input']
    if manifest['inputs'] != {name: item['sha256'] for name, item in inputs.items()}:
        raise ValueError('Build input inventory mismatch')
    for name, item in inputs.items():
        path = live['checked_path'](ROOT, item['path'])
        if live['digest'](path) != item['sha256']:
            raise ValueError('Build input changed: ' + name)
    fresh = subprocess.check_output(['git', '-C', ROOT, 'status', '--porcelain', '--untracked-files=no'])
    if fresh.strip() or live['commit'](ROOT) != session['commit']:
        raise ValueError('Committed HIL code changed')
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(gate['status_ts'])).total_seconds()
    if not 0 <= age <= 600:
        raise ValueError('Stale gate status')
    if shutil.disk_usage(RUNS).free < 2 * image.stat().st_size + (512 << 20):
        raise OSError('Insufficient space for local HIL staging and logs')


def transfer(control, run, attempt, image, expected):
    if not select.select([control.stdout], [], [], 30)[0]:
        raise TimeoutError('HIL reservation timed out')
    line = control.stdout.readline().strip()
    if line != f'HIL_READY {run} {attempt}':
        raise RuntimeError(f'Unexpected HIL response {line!r}')
    upload = STAGING / run / attempt / 'upload.part'
    try:
        if upload.resolve() != upload:
            raise ValueError(upload)
        with image.open('rb') as source, upload.open('xb') as dest:
            shutil.copyfileobj(source, dest, 1024 * 1024)
            dest.flush()
            os.fsync(dest.fileno())
        with upload.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError('HIL upload failed readback')
    except BaseException:
        print('ABORT', file=control.stdin, flush=True)
        raise
    print(f'HIL_RUNNING {run} {attempt}', flush=True)
    print('RUN', file=control.stdin, flush=True)


def main(pwsh, run, attempt, filename, expected):
    if not re.fullmatch('[0-9a-f]{32}', attempt):
        raise ValueError('Invalid attempt')
    image = Path(filename).resolve(strict=True)
    script = subprocess.check_output(['wslpath', '-w', SCRIPTS / 'elish_win_hil.ps1'], text=True).strip()
    with ExitStack() as stack:
        reserve(stack)
        check_run(run, image, expected)
        args = [pwsh, '-NoProfile', '-NonInteractive', '-File', script, '-Run', run, '-AttemptId', attempt,
                '-ExpectedSha256', expected, '-MaxSeconds', '900', '-LocalOnly']
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf-8', errors='backslashreplace') as control:
            transfer(control, run, attempt, image, expected)
            control.stdin.close()
            for line in control.stdout:
                print(line, end='', flush=True)
            if control.wait() or (STAGING / run / attempt).exists():
                raise RuntimeError('Windows HIL recovery or cleanup failed')


if __name__ == '__main__':
    main(*sys.argv[1:])

import json
from pathlib import Path
import plistlib
import subprocess
import tarfile

from hil_payload import daily, digest, require
from metal_bundle import root
from performance_payload import record

source = root / 'scripts/elish-performance-app'
output = root / '.local/scene-app'
label = 'local.elish.performanced'
job = label + '.plist'
daemon = 'elish-performanced'
app = 'ElishPerformance'
executable = app + '.app/' + app
bundle = 'apps/' + app + '.app/'
authorization = 'ElishPerformance.receipt'
runner = 'bin/' + daemon
job_file = 'daemons/' + job
cache = 'xpc/launchd.plist'
signature = cache + '.sig'
jetsam = daily['JETSAM_ADDON_PATH']
debug = 'org.blu-sharky.adrenoprobed'
media_job = daily['JOB_PREFIX'] + 'com.apple.fairplayd.A2.plist'
media_mach = ('com.apple.fairplayd', 'com.apple.fairplayd.versioned')


def encoded(mapping):
    return plistlib.dumps(mapping, fmt=plistlib.FMT_BINARY, sort_keys=False)


def cache_hash(files):
    return daily['cdhash'](daily['signed_slots'](files[signature])[0], files[cache])


def verify(files, receipt):
    require(files['apps/'+authorization]==(output/authorization).read_bytes(),'monitor authorization')
    jobs = plistlib.loads(files[cache])['LaunchDaemons']
    services = jobs[media_job]['MachServices']
    require(all(services[key] == {'HideUntilCheckIn': True} for key in media_mach) and
            services['com.apple.fairplayd.xpc'] is True and services['com.apple.unfreed'] == {'HostSpecialPort': 17},
            'synchronous media service readiness')
    label_key = daily['JOB_PREFIX'] + job
    job_info = plistlib.loads(files[job_file])
    startup = 'com.apple.springboard.finishedstartup'
    events = {'com.apple.notifyd.matching': {startup: {'Notification': startup}}}
    require(jobs[label_key] == job_info and job_info['Label'] == label and
            job_info['LaunchEvents'] == events and job_info['UserName'] == 'root' and
            not job_info.get('RunAtLoad') and not job_info.get('KeepAlive') and
            job_info['ProgramArguments'] == ['/private/var/ngpu/' + runner] and
            job_info['MachServices'] == {label: True}, 'performance job')
    overrides = plistlib.loads(files[jetsam])['Version4']['Daemon']['Override']
    for task in (label, debug):
        policy = overrides[task]
        require(policy['InactiveHardMemoryLimit'] == policy['ActiveSoftMemoryLimit'] == 64 and
                policy['EnablePressuredExit'] is False and sum(j.get('Label') == task for j in jobs.values()) == 1,
                'memory policy ' + task)
    daily['verify_jetsam_jobs'](files[cache], [label, debug])
    require(daily['sign_cache'](files[cache], files[signature]) == files[signature], 'launchd cache signature')
    require(daily['executable_cdhash'](files[runner], expected_shift=12) == receipt['daemon_cdhash'] and
            daily['executable_cdhash'](files[bundle + app], expected_shift=12) == receipt['app_cdhash'] and
            cache_hash(files) == receipt['cache_cdhash'], 'performance trust')
    require(plistlib.loads(files[bundle + 'Info.plist'])['CFBundleIdentifier'] == 'local.elish.Performance',
            'monitor identity')


def install(previous, hashes):
    files = {key: data for key, _, data in previous}
    require(cache_hash(files) in hashes and daily['sign_cache'](files[cache], files[signature]) == files[signature],
            'baseline launchd cache signature')
    receipt = json.loads((output / 'build.json').read_text())
    require(receipt['bootstrap_sha256'] == digest(source / 'Bootstrap.mm') and
            receipt['abi_sha256'] == digest(root / 'scripts/wsl/performance/ElishPerformance.h'), 'monitor build')
    for path, sha in receipt['sha256'].items():
        require(digest(output / path) == sha, 'monitor file ' + path)
    for path in (output / daemon, output / (app + '.app')):
        subprocess.run(['codesign', '--verify', '--strict', path], check=True)
    new = [(runner, 0o755, (output / daemon).read_bytes()), (job_file, 0o644, (output / job).read_bytes()),
           ('apps/'+authorization,0o644,(output/authorization).read_bytes())]
    signed = output / (app + '.app')
    members = {str(p.relative_to(output)) for p in signed.rglob('*') if p.is_file()}
    with tarfile.open(output / (app + '.tar')) as archive:
        for item in archive:
            if item.isdir():
                continue
            require(item.isfile() and item.name in members and not (output / item.name).is_symlink(), 'app payload')
            members.remove(item.name)
            data = archive.extractfile(item).read()
            require(data == (output / item.name).read_bytes(), 'app archive ' + item.name)
            new.append(('apps/' + item.name, 0o755 if item.name == executable else 0o644, data))
    require(not members and all(key not in files for key, _, _ in new), 'unique monitor files')
    old = plistlib.loads(files[cache])
    jobs = old['LaunchDaemons']
    key = daily['JOB_PREFIX'] + job
    require(key not in jobs and old['VersionNumber'] == 7, 'launchd cache inventory')
    media = jobs[media_job]
    require(media['KeepAlive'] is True and media['Program'] == '/usr/sbin/fairplayd.A2' and
            all(media['MachServices'][name] is True for name in media_mach), 'media daemon identity')
    # 进程退出后，未接收的同步 Mach 请求可能一直阻塞定位和天气。服务签到后再公布端口。
    for name in media_mach:
        media['MachServices'][name] = {'HideUntilCheckIn': True}
    jobs[key] = plistlib.loads((output / job).read_bytes())
    policy = plistlib.loads(files[jetsam])
    overrides = policy['Version4']['Daemon']['Override']
    for task in (label, debug):
        require(task not in overrides, 'unexpected daemon override ' + task)
        overrides[task] = dict(ActiveSoftMemoryLimit=64, InactiveHardMemoryLimit=64, EnablePressuredExit=False)
    updates = {jetsam: encoded(policy), cache: encoded(old)}
    updates[signature] = daily['sign_cache'](updates[cache], files[signature])
    result = [(name, mode, updates.get(name, data)) for name, mode, data in previous] + new
    actual = {k: d for k, _, d in result}
    receipt['cache_cdhash'] = cache_hash(actual)
    receipt['added'] = [key for key, _, _ in new]
    receipt['changed'] = sorted(updates)
    verify(actual, receipt)
    additions = {receipt[key + '_cdhash'] for key in ('app', 'daemon', 'cache')}
    require(len(additions) == 3 and additions.isdisjoint(hashes), 'monitor code directory hashes')
    paths = [p for p in source.iterdir() if p.suffix in ('.m', '.mm', '.py', '.svg', '.h')]
    paths.extend(output / name for name in receipt['sha256'])
    paths += [output / 'build.json',Path(__file__).resolve(),root/'scripts/elish-hotupdate/common.py',
              root/'tools/adrenoprobed/hotupdate-policy.json']
    return result, receipt, additions, record(paths)

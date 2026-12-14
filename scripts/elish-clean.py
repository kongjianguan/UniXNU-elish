import argparse
from collections import Counter, defaultdict
import ctypes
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
import tarfile
import time
import uuid

import elish_disk as disk


ROOT = disk.ROOT
LOCAL = disk.LOCAL
IMAGES = LOCAL / 'images'
SKIPPED = LOCAL / 'disk-compression.json'
COMPRESSED = stat.UF_COMPRESSED
RENAME_SWAP = 2
RENAME_NOFOLLOW_ANY = 16
CLONE_NOFOLLOW = 1
libc = ctypes.CDLL(None, use_errno=True)


def name(path):
    return str(path.relative_to(LOCAL))


def private(path):
    for part in (path, *path.parents):
        if part == ROOT:
            return True
        if part.is_symlink() or (part / '.git').exists():
            return False
    return False


def regular(path):
    if not private(path) or not path.is_file():
        return False
    info = path.lstat()
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
            and info.st_dev == LOCAL.stat().st_dev and not info.st_flags & ~COMPRESSED)


def read_receipt(path):
    if not regular(path) or path.stat().st_size > 8 * disk.MIB:
        return {}
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError(path)
    return data


def inventory():
    outputs = {}
    inputs = defaultdict(set)
    records = {}
    for folder in sorted(IMAGES.iterdir()):
        tag = folder.name
        if not folder.is_dir() or not private(folder) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', tag):
            continue
        receipt = folder / (tag + '.manifest.json')
        data = read_receipt(receipt)
        if data.get('tag') != tag or data.get('watchdog_image_suffix') is not True:
            continue
        image = folder / (tag + '-debug-hil.img')
        if Path(data['image']).name != image.name:
            continue
        deps = set(data.get('inputs', {}))
        for key in ('service', 'readback'):
            deps.update(read_receipt(folder / key / 'build.json').get('inputs', {}))
        baseline = Path(data['baseline']).name
        inputs[baseline].add(tag)
        for dep in deps:
            inputs[Path(dep).name].add(tag)
        record = dict(manifest=name(receipt), baseline=baseline, inputs=sorted(deps), outputs=[],
                      hil_receipts=[name(p) for p in folder.glob('*/pregate.json') if regular(p)])
        for check in (folder / 'pregate.json', folder / (tag + '.xnu.json'), folder / 'inputs.sha256'):
            if regular(check):
                record.setdefault('checks', []).append(name(check))
        records[tag] = record
        if regular(image) and image.stat().st_size == data['image_bytes']:
            outputs[image] = data['image_sha256']
        kernel = folder / 'kernel.macho'
        if regular(kernel) and kernel.stat().st_size == data.get('kernel_bytes'):
            outputs[kernel] = data['kernel_sha256']
        readback = folder / 'readback'
        files = read_receipt(readback / 'build.json').get('files', {})
        for filename in ('NativeAdrenoMetal', 'libvulkan_freedreno.dylib'):
            binary = readback / 'NativeAdrenoMetal.bundle' / filename
            if filename in files and regular(binary):
                outputs[binary] = files[filename]
    for path in outputs:
        records[path.relative_to(IMAGES).parts[0]]['outputs'].append(name(path))
    return records, inputs, outputs


def sizes():
    totals = Counter()
    unknown = {}
    for entry in sorted(LOCAL.iterdir()):
        if entry.is_symlink() or entry.is_dir():
            continue
        totals['protected'] += entry.stat().st_blocks * 512
    listing = subprocess.check_output(['du', '-k', '-d', '1', LOCAL], text=True)
    for line in listing.splitlines():
        blocks, folder = line.split('\t', 1)
        path = Path(folder)
        if path == LOCAL:
            continue
        value = int(blocks) * 1024
        if path.name in ('elish-display', 'dag-bangdream', 'gfx-work', 'scene-app', 'elish-ipa'):
            totals['cache_and_dependencies'] += value
        elif path == IMAGES:
            totals['builds_and_receipts'] += value
        elif path.name.endswith('-hil') or path.name.startswith('r45-') or (path / '.git').exists():
            totals['protected'] += value
        else:
            totals['unclassified'] += value
            unknown[name(path)] = value
    return dict(allocated_bytes=totals, unclassified_directories=unknown,
                unclassified_reason='没有可验证的可弃声明或构建产物身份，保留原文件')


def sources():
    scripts = ROOT / 'scripts'
    wsl = scripts / 'wsl'
    files = [scripts / 'elish_disk.py', scripts / 'elish_status_gate.py',
             wsl / 'verify-elish-source.sh', wsl / 'verify-xnu-inputs.py', wsl / 'debug-hil-build.sh',
             ROOT / 'sprints/20261211/fence-tri-state/fence-tri-state.patch',
             ROOT / 'sprints/20261212/p0-watchdog-amfi/early-watchdog.patch',
             ROOT / 'sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch',
             *(wsl / 'patches').glob('*.patch')]
    mapping = {p.name: p for p in files if regular(p)}
    for path in (wsl / 'performance').iterdir():
        if regular(path):
            mapping['performance/' + path.name] = path
    return mapping


def references(names):
    if not names:
        return set()
    command = ['rg', '--hidden', '--no-ignore', '-ioIF', '--no-heading', '--no-line-number',
               '--glob', '*.{sh,py,md,toml,yaml,yml,json,jsonl,txt,log,rs,cc,mm,inc,patch,plist,sha256}',
               '--glob', '!.git', '--glob', '!.local/elish-status.????????',
               '--glob', '!.local/disk-audit/**', '--glob', '!.local/disk-history.json',
               '--glob', '!.local/disk-disposable.json']
    for text in names:
        command.extend(['-e', text])
    result = subprocess.run([*command, '.'], cwd=ROOT, capture_output=True, text=True)
    if result.returncode not in (0, 1) or result.stderr:
        raise RuntimeError(result.stderr)
    return set(result.stdout.casefold().splitlines())


def stage_rows(excluded, cited):
    originals = sources()
    receipts = {disk.digest(p): p for p in IMAGES.glob('*/inputs.sha256') if regular(p)}
    for stage in sorted(LOCAL.glob('performance.????????')):
        folder = stage / 'inputs'
        sums = folder / 'inputs.sha256'
        if not re.fullmatch(r'performance\.[a-zA-Z0-9]{8}', stage.name) or not regular(sums):
            continue
        retained = receipts.get(disk.digest(sums))
        if not retained or stage.name.casefold() in cited:
            excluded.append(dict(path=name(stage), reason='referenced or missing receipt'))
            continue
        expected = set(retained.read_text().splitlines())
        for key, source in originals.items():
            path = folder / key
            if not regular(path):
                continue
            sha = disk.digest(path)
            if sha != disk.digest(source) or f'{sha}  {key}' not in expected:
                excluded.append(dict(path=name(path), reason='distinct staging input'))
                continue
            info = path.stat()
            yield dict(path=name(path), kind='stage', bytes=info.st_blocks * 512, mtime=info.st_mtime,
                       birth=info.st_birthtime, identity=disk.fingerprint(path), sha256=sha,
                       source=str(source.relative_to(ROOT)), receipt=name(retained),
                       receipt_sha256=disk.digest(retained))


def archive_rows(outputs, excluded, cited):
    for archive in LOCAL.glob('wsl-pull.????????'):
        if not regular(archive) or not re.fullmatch(r'wsl-pull\.[a-zA-Z0-9]{8}', archive.name):
            continue
        if disk.busy(archive) or archive.name.casefold() in cited:
            excluded.append(dict(path=name(archive), reason='referenced or busy'))
            continue
        try:
            with tarfile.open(archive, 'r:gz') as package:
                entry = package.next()
                if not entry or not entry.isreg() or entry.size > 512 * disk.MIB:
                    continue
                if not re.fullmatch(r'[a-zA-Z0-9_.-]+-debug-hil\.img', entry.name):
                    continue
                path = IMAGES / entry.name.removesuffix('-debug-hil.img') / entry.name
                if path not in outputs or path.stat().st_size != entry.size:
                    continue
                sha = hashlib.file_digest(package.extractfile(entry), 'sha256').hexdigest()
                if package.next() or sha != outputs[path] or sha != disk.digest(path):
                    continue
        except (tarfile.TarError, EOFError):
            excluded.append(dict(path=name(archive), reason='unverified archive'))
            continue
        info = archive.stat()
        yield dict(path=name(archive), kind='transfer', bytes=info.st_blocks * 512, mtime=info.st_mtime,
                   birth=info.st_birthtime, identity=disk.fingerprint(archive), sha256=disk.digest(archive),
                   source=str(path.relative_to(ROOT)), source_sha256=sha)


def plan_removal(outputs, inputs, history):
    rows, excluded = disk.candidates()
    names = {Path(row['path']).name for row in rows}
    names.update(p.name for p in LOCAL.iterdir() if re.fullmatch(r'(performance|wsl-pull)\.[a-zA-Z0-9]{8}', p.name))
    cited = references(names)
    ready = []
    for row in rows:
        path = LOCAL / row['path']
        if path in outputs or path.name in inputs or path.name.casefold() in cited or not regular(path):
            excluded.append(dict(path=name(path), reason='referenced'))
            continue
        row['sha256'] = disk.digest(path)
        if 'keep' in row:
            row['source'] = str((LOCAL / row['keep']).relative_to(ROOT))
        ready.append(row)
    ready.extend(stage_rows(excluded, cited))
    ready.extend(archive_rows(outputs, excluded, cited))
    plan, blocked = disk.select(ready, sum(r['bytes'] for r in ready), history, int(time.time()))
    return plan, excluded + blocked


def remove(plan, history):
    if not plan:
        return []
    batches = defaultdict(list)
    for row in plan:
        path = LOCAL / row['path']
        key = path.relative_to(LOCAL).parts[0] if row['kind'] == 'stage' else path.name
        batches[key].append(row)
    removed = []
    cited = references(batches)
    for key, rows in batches.items():
        if key.casefold() in cited:
            raise RuntimeError(f'新增引用 {key}')
        now = int(time.time())
        for row in rows:
            history[row['path'].casefold()] = dict(deleted=now, bytes=row['bytes'])
        disk.save(dict(active=True, history=history))
        for row in rows:
            path = LOCAL / row['path']
            if 'receipt' in row:
                receipt = LOCAL / row['receipt']
                if not regular(receipt) or disk.digest(receipt) != row['receipt_sha256']:
                    raise ValueError(receipt)
            if row['kind'] in ('duplicate', 'log'):
                grant = disk.read_map(disk.RELEASES).get(row['path'], {})
                if grant.get('sha256') != row['sha256'] or grant.get('keep') != row.get('keep'):
                    raise ValueError(f'可弃登记已变化 {path}')
            if 'source' in row:
                source = ROOT / row['source']
                if not regular(source) or disk.digest(source) != row.get('source_sha256', row['sha256']):
                    raise ValueError(source)
                if 'keeper_identity' in row and disk.fingerprint(source) != row['keeper_identity']:
                    raise ValueError(source)
            if (not regular(path) or disk.digest(path) != row['sha256'] or disk.busy(path)
                    or disk.fingerprint(path) != row['identity']):
                raise ValueError(path)
            path.unlink()
            removed.append(row['path'])
    disk.save(dict(active=False, history=history))
    return removed


def metadata(path):
    info = path.stat()
    return (info.st_mode, info.st_uid, info.st_gid, info.st_size, info.st_mtime_ns,
            subprocess.check_output(['/usr/bin/xattr', '-lx', path]),
            subprocess.check_output(['/bin/ls', '-lde', path]).splitlines()[1:])


def native(function, left, right, flags):
    if function(bytes(left), bytes(right), flags):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(left))


def optimize(path, sha, keeper):
    identity = disk.fingerprint(path)
    before = path.stat()
    if disk.busy(path) or disk.digest(path) != sha:
        raise RuntimeError(f'文件已变化或正在使用 {path}')
    attributes = metadata(path)
    temp = path.with_name('.compact-' + uuid.uuid4().hex)
    disposable = True
    try:
        if keeper:
            native(libc.clonefile, keeper, temp, CLONE_NOFOLLOW)
            os.utime(temp, ns=(before.st_atime_ns, before.st_mtime_ns))
        else:
            subprocess.run(['/usr/bin/ditto', '--noclone', '--hfsCompression', path, temp], check=True)
        after = temp.stat()
        if not keeper and (not after.st_flags & COMPRESSED or after.st_blocks >= before.st_blocks):
            return 'no_gain'
        if not regular(temp) or metadata(temp) != attributes:
            return 'metadata_mismatch'
        if disk.digest(temp) != sha:
            raise ValueError(f'副本校验失败 {path}')
        with temp.open('rb') as file:
            os.fsync(file.fileno())
        if not regular(path) or disk.busy(path) or disk.fingerprint(path) != identity:
            raise RuntimeError(f'文件已变化或正在使用 {path}')
        # 交换期间异常终止时保留两份文件，避免误删原件。
        disposable = False
        native(libc.renamex_np, temp, path, RENAME_SWAP | RENAME_NOFOLLOW_ANY)
        try:
            if temp.stat().st_ino != before.st_ino or path.stat().st_ino != after.st_ino:
                raise ValueError('交换期间文件身份变化')
            if disk.digest(path) != sha or metadata(path) != attributes:
                raise ValueError(f'读回校验失败 {path}')
        except BaseException:
            native(libc.renamex_np, temp, path, RENAME_SWAP | RENAME_NOFOLLOW_ANY)
            disposable = True
            raise
        temp.unlink()
    finally:
        if disposable:
            temp.unlink(missing_ok=True)
    return 'clone' if keeper else 'compressed'


def remember_skips(items):
    skipped = {}
    for item in items:
        if item['result'] in ('no_gain', 'metadata_mismatch'):
            skipped[item['path']] = dict(identity=item['identity'], reason=item['result'])
    if len(skipped) > disk.MAX_RECORDS:
        skipped = dict(list(skipped.items())[-disk.MAX_RECORDS:])
    if disk.read_map(SKIPPED) == skipped:
        return
    pending = SKIPPED.with_suffix('.' + uuid.uuid4().hex)
    with pending.open('x') as file:
        json.dump(skipped, file)
        file.flush()
        os.fsync(file.fileno())
    pending.replace(SKIPPED)


def lock():
    guard = Path(disk.__file__).open()
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit('构建或清理正在使用磁盘预留')
    return guard


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--dry-run', action='store_true')
    action.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'darwin' or not private(IMAGES):
        raise ValueError('只允许在本机 Mac 仓库执行')
    with lock():
        report = dict(mode='apply' if args.apply else 'dry-run', before_bytes=disk.local_usage(), **sizes())
        builds, inputs, outputs = inventory()
        report['builds'] = builds
        history = disk.checked_history(disk.read_map(disk.STATE))
        plan, excluded = plan_removal(outputs, inputs, history)
        report.update(excluded=excluded, selected=plan, planned_bytes=sum(r['bytes'] for r in plan))
        report['estimated_after_deletion_bytes'] = report['before_bytes'] - report['planned_bytes']
        report['removed'] = remove(plan, history) if args.apply else []
        now = int(time.time())
        report['artifacts'] = []
        peak = max((path.stat().st_size for path in outputs), default=0) + 16 * disk.MIB
        quota = disk.budget('mac', disk.local_usage(), peak, shutil.disk_usage(ROOT).free)
        report['reservation'] = quota
        keepers = {}
        skipped = disk.read_map(SKIPPED)
        for path, sha in sorted(outputs.items(), key=lambda item: (not (item[0].stat().st_flags & COMPRESSED), item[0])):
            info = path.stat()
            item = dict(path=name(path), sha256=sha, logical_bytes=info.st_size, before=info.st_blocks*512,
                        identity=list(disk.fingerprint(path)))
            report['artifacts'].append(item)
            if disk.digest(path) != sha:
                item['result'] = 'hash_mismatch'
                continue
            if info.st_flags & COMPRESSED:
                item['result'] = 'already_compressed'
                item['after'] = item['before']
                if sha in keepers:
                    item['same_as'] = name(keepers[sha])
                keepers.setdefault(sha, path)
                continue
            if now - max(info.st_mtime, info.st_birthtime) < 3600 or disk.busy(path):
                item['result'] = 'recent_or_busy'
                continue
            keeper = keepers.get(sha)
            if keeper:
                item['same_as'] = name(keeper)
            previous = skipped.get(name(path), {})
            if previous.get('identity') == item['identity'] and previous.get('reason') in ('no_gain', 'metadata_mismatch'):
                item['result'] = previous['reason']
            elif not args.apply:
                item['result'] = 'clone_candidate' if keeper else 'compression_candidate'
            elif quota['allowed']:
                item['result'] = optimize(path, sha, keeper)
            else:
                item['result'] = 'insufficient_reservation'
            if path.stat().st_flags & COMPRESSED or not args.apply:
                keepers.setdefault(sha, path)
            item['after'] = path.stat().st_blocks*512
        if args.apply:
            remember_skips(report['artifacts'])
        report['results'] = Counter(item['result'] for item in report['artifacts'])
        report['artifact_quota_reduction_bytes'] = sum(i['before'] - i['after'] for i in report['artifacts']
                                                        if i['result'] in ('compressed', 'clone'))
        report['cloned_allocated_bytes'] = sum(i['after'] for i in report['artifacts'] if i['result'] == 'clone')
        report['logical_duplicate_bytes'] = sum(i['logical_bytes'] for i in report['artifacts'] if 'same_as' in i)
        report['unverified_images'] = [name(p) for p in IMAGES.glob('*/*.img') if p not in outputs]
        if args.apply:
            remaining, _ = plan_removal(outputs, inputs, disk.checked_history(disk.read_map(disk.STATE)))
            report['remaining'] = [row['path'] for row in remaining]
        report['after_bytes'] = disk.local_usage()
        report['quota_reduction_bytes'] = report['before_bytes'] - report['after_bytes']
        if args.apply and not report['remaining'] and not report['results']['insufficient_reservation']:
            report['safe_floor_bytes'] = report['after_bytes']
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if args.apply and 'safe_floor_bytes' not in report:
            sys.exit(1)


if __name__ == '__main__':
    main()

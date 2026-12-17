import argparse
from copy import copy
from datetime import datetime
from functools import lru_cache
from hashlib import file_digest, sha1, sha256
from io import BytesIO
import json
import mmap
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import subprocess
import sys
import time
import tomllib

import elish_disk as disk
from wsl import elish_watchdog

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local'
WORK = LOCAL / 'gfx-work'
IMAGES = LOCAL / 'images'
BRIDGE = ROOT / 'drivers/AdrenoMetal/bridge'
RUN = WORK / 'cache-pack'
SCENE = 'gfx-scene48'
KERNEL = 'EFI/UniXNU/Payloads/kernel.macho'
TOOLS = {
    'unpack_bootimg.py': 'a9d260978a63bd06a24b6347e7dee8a28ff96639793caea15dff6aa491316308',
    'mkbootimg.py': '37d84b3d162e0bc62e36c1f4e1c63c85ea0caa9f29be023eb2f8efe006ad948c',
    'addon-add-dir.py': '1786f7d73d3a5c180c659019a42b8dd1262ebc4f24a35d0b13d203363e455417',
    'gki/generate_gki_certificate.py': '1bb1feec68a13da18d581aa2c631798f86f6bc10b55d587b2dd31446a0f8a203',
}
INVARIANTS = runpy.run_path(str(ROOT / 'scripts/verify-release-invariants.py'))
read = INVARIANTS['read_json']
sys.path.insert(0, str(LOCAL / 'elish-display/sprint-20261130/hil-run10/audit-tools/python'))
from pyfatfs.PyFatFS import PyFatBytesIOFS, PyFatFS
sys.path.pop(0)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def regular(path):
    require(path.is_relative_to(ROOT) and path.resolve() == path and path.is_file(), f'文件归属异常 {path}')
    return path


def digest(path):
    with regular(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def key(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def git(*args):
    return subprocess.check_output(['env', 'DEVELOPER_DIR=/Library/Developer/CommandLineTools',
                                    'GIT_OPTIONAL_LOCKS=0', 'git', *args], cwd=ROOT)


def input_inventory(commit):
    reference = manifest(SCENE)
    fixed = {}
    for name, recorded in reference['inputs'].items():
        if name.startswith('.local/images/' + SCENE + '/'):
            continue
        expected = recorded if name.startswith('.local/') else committed_digest(commit, name)
        require(digest(ROOT / name) == expected, '打包输入不匹配 ' + name)
        fixed[name] = expected
    baseline = IMAGES / 'p2-v11' / reference['baseline']
    require(digest(baseline) == reference['baseline_sha256'], '基准镜像摘要变化')
    return fixed


def manifest(tag):
    path = IMAGES / tag / (tag + '.manifest.json')
    doc = read(regular(path))
    require(doc['tag'] == tag and doc['image'] == tag + '-debug-hil.img' and doc['watchdog_image_suffix'], tag)
    return doc


def parser(name):
    path = LOCAL / 'dag-bangdream/passlog-pack' / name
    require(digest(path) == TOOLS[name], name)
    if name == 'mkbootimg.py':
        certificate = 'gki/generate_gki_certificate.py'
        require(digest(path.parent / certificate) == TOOLS[certificate], certificate)
        sys.path.insert(0, str(path.parent))
        try:
            return runpy.run_path(str(path))
        finally:
            sys.path.pop(0)
    return runpy.run_path(str(path))


def segments(data):
    output = subprocess.check_output(['/opt/homebrew/opt/llvm/bin/llvm-objdump', '--macho', '--private-headers', '-'],
                                     input=data).decode()
    items = {}
    for command in re.split(r'^Load command \d+\n', output, flags=re.M):
        if not re.match(r'\s*cmd LC_SEGMENT_64\b', command):
            continue
        info = dict(line.split(None, 1) for line in command.split('\nSection\n')[0].splitlines() if line.strip())
        name = info['segname']
        start, size = int(info['fileoff'], 0), int(info['filesize'], 0)
        require(name not in items and 0 <= start <= start + size <= len(data), name)
        items[name] = dict(offset=start, size=size, initial=info['initprot'], maximum=info['maxprot'],
                           sha256=sha256(memoryview(data)[start:start+size]).hexdigest())
    require('__TEXT' in items, 'Mach-O 缺少代码段')
    return items


def boot(image, raw=None):
    spans = {}
    length = image.stat().st_size if raw is None else len(raw)

    def section(offset, size, stream, name):
        require(0 < offset < offset + size <= length, '启动区段越界')
        spans[Path(name).name] = (offset, size)

    unpack = parser('unpack_bootimg.py')['unpack_boot_image']
    unpack.__globals__['extract_image'] = section
    with (image.open('rb') if raw is None else BytesIO(raw)) as stream:
        header = unpack(stream, str(image.parent))
        require(header.boot_magic == 'ANDROID!' and header.header_version in (0, 1, 2), '启动头')
        update = parser('mkbootimg.py')['update_sha']
        update.__globals__['filesize'] = lambda f: f.getbuffer().nbytes
        identity = sha1()
        sections = {}
        names = ['kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb']
        for name in names[:3 + header.header_version]:
            if name not in spans:
                update(identity, None)
                continue
            start, size = spans[name]
            stream.seek(start)
            data = stream.read(size)
            update(identity, BytesIO(data))
            sections[name] = dict(offset=start, bytes=size, sha256=sha256(data).hexdigest())
        stream.seek(0)
        page = stream.read(header.page_size)
        require(page.count(identity.digest() + bytes(12)) == 1, '启动头镜像摘要不匹配')
    return dict(version=header.header_version, sections=sections, id=identity.hexdigest(),
                id_offset=page.index(identity.digest()))


def watchdog_image(image,raw=None):
    offset=boot(image,raw)['sections']['ramdisk']['offset']
    with (PyFatFS(str(image),offset=offset,read_only=True) if raw is None else PyFatBytesIOFS(BytesIO(raw),offset=offset)) as fs:
        config=tomllib.loads(fs.readbytes('/EFI/UniXNU/unixnu.toml').decode())
        entry,=(row for row in config['entry'] if row['id']=='xnu')
        flags=entry['args'].split()
        elish_watchdog.check_args(flags)
        kernel=fs.readbytes('/'+KERNEL)
        elish_watchdog.check_kernel(kernel)
    return flags,sha256(kernel).hexdigest()


def inspect_image(tag):
    folder = IMAGES / tag
    doc = manifest(tag)
    image = folder / doc['image']
    require(digest(image) == doc['image_sha256'] and image.stat().st_size == doc['image_bytes'], tag)
    info = boot(image)
    offset = info['sections']['ramdisk']['offset']
    files, modes, entries, binaries = {}, {}, {}, {}
    with PyFatFS(str(image), offset=offset, read_only=True) as fs:
        class Payload(PurePosixPath):
            def read_bytes(self):
                return fs.readbytes(str(self))

        for path in [*fs.walk.dirs(), *fs.walk.files()]:
            name = path.removeprefix('/')
            entry = fs.fs.root_dir.get_entry(path)
            require(name not in modes, '重复目录项')
            modes[name] = entry.attr
            if entry.is_directory():
                continue
            data = fs.readbytes(path)
            files[name] = sha256(data).hexdigest()
            entries[name] = copy(entry)
            if name == KERNEL:
                require(b'[elish-boot] wdt early arm' in data, '早期看门狗')
                binaries[name] = segments(data)
            if name.endswith('unixnu.toml'):
                require(tomllib.loads(data.decode()) == doc['boot_configuration'], '启动参数')
        require(files == doc['payload'] and files[KERNEL] == doc['kernel_sha256'], tag + ' FAT')
        reader = parser('addon-add-dir.py')['read']
        reader.__globals__['Path'] = Payload
        contents = reader(KERNEL + '.gpuaddon')
    addon = {}
    for name, mode, data in contents:
        require(name not in addon and '..' not in Path(name).parts and not Path(name).is_absolute(), '附加包路径')
        addon[name] = dict(mode=oct(mode), bytes=len(data), sha256=sha256(data).hexdigest())
        if data.startswith(bytes.fromhex('cffaedfe')):
            binaries[name] = segments(data)
    require(len(addon) == doc['addon_files'] and any(k.endswith('/NativeAdrenoMetal') for k in binaries), tag)
    for name, expected in doc['metal']['files'].items():
        actual, = [row for k, row in addon.items() if k.endswith('NativeAdrenoMetal.bundle/' + name)]
        require(actual['sha256'] == expected == digest(folder / 'readback/NativeAdrenoMetal.bundle' / name), name)
    print(tag, len(files), 'FAT', len(addon), 'addon', len(binaries), 'Mach-O', sum(map(len, binaries.values())), 'segments')
    return dict(boot=info, fat=files, attributes=modes, addon=addon, segments=binaries), entries


def container_delta(tags, left, right):
    a, entries_a = left
    b, entries_b = right
    changes = {}
    offsets = []
    for tag, report, entries in [(tags[0], a, entries_a), (tags[1], b, entries_b)]:
        image = IMAGES / tag / manifest(tag)['image']
        header = report['boot']
        start = header['id_offset']
        allowed = set(range(start, start + 20))
        with image.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
            for name, entry in entries.items():
                other = entries_b[name] if tag == tags[0] else entries_a[name]
                if bytes(entry) == bytes(other):
                    continue
                revised = copy(entry)
                revised.wrttime, revised.wrtdate = other.wrttime, other.wrtdate
                require(bytes(revised) == bytes(other), name + ' 目录项存在额外变化')
                row = bytes(entry)
                at = raw.find(row, header['sections']['ramdisk']['offset'])
                require(at >= 0 and raw.find(row, at + 1) == -1, '目录项定位 ' + name)
                for i, (x, y) in enumerate(zip(row, bytes(revised))):
                    if x != y:
                        allowed.add(at + i)
                changes.setdefault(name, {})[tag] = entry.get_mtime().isoformat()
        offsets.append(allowed)
    require(offsets[0] == offsets[1], '镜像布局不同')
    images = [IMAGES / tag / manifest(tag)['image'] for tag in tags]
    actual = []
    with images[0].open('rb') as first, images[1].open('rb') as second:
        while True:
            at = first.tell()
            x, y = first.read(65536), second.read(65536)
            require(len(x) == len(y), '镜像长度不同')
            if not x:
                break
            if x != y:
                actual.extend(at + i for i, (u, v) in enumerate(zip(x, y)) if u != v)
                require(set(actual) <= offsets[0], '存在无法归因的镜像字节')
    return dict(offsets=actual, modified=changes, unaccounted=sorted(set(actual) - offsets[0]))


def differences(a, b):
    changed = {}
    for kind in ('fat', 'attributes', 'addon', 'segments'):
        left, right = a[kind], b[kind]
        for name in sorted(left.keys() | right.keys()):
            if left.get(name) != right.get(name):
                changed[kind + '/' + name] = [left.get(name), right.get(name)]
    for name in a['boot']['sections'].keys() | b['boot']['sections'].keys():
        if name != 'ramdisk' and a['boot']['sections'].get(name) != b['boot']['sections'].get(name):
            changed['boot/' + name] = [a['boot']['sections'].get(name), b['boot']['sections'].get(name)]
    return changed


def images(tags):
    first, second = map(inspect_image, tags)
    delta = container_delta(tags, first, second)
    print(delta)
    ref, _ = inspect_image(SCENE)
    drift = differences(ref, first[0])
    print('scene48', list(drift))
    return dict(unpacked=first[0], differences=differences(first[0], second[0]), container=delta,
                second_boot=second[0]['boot'], reference_changes=drift)


RUST = 'libadreno_metal_bridge.a'
TURNIP = 'libvulkan_freedreno.dylib'
CASES = [
    ('turnip', 'gfx-perf22', 'gfx-perf23', ['turnip-turn-plane.patch']),
    ('rust', 'gfx-perf23', 'gfx-perf24', ['translator-turn-plane.patch']),
    ('rust', 'gfx-perf32', 'gfx-perf33', ['translator-elish-resources.patch']),
    ('rust', 'gfx-scene47', SCENE, ['rust_bridge.py', 'translator-display-pass.patch']),
]


def cache_dir(doc, kind):
    leaf = RUST if kind == 'rust' else TURNIP
    path, = [ROOT / path for path in doc['metal']['inputs'] if path.startswith('.local/gfx-work/') and Path(path).name == leaf]
    return regular(path).parent


def cache_record(folder, kind):
    require(folder.parent == WORK and folder.resolve() == folder and folder.is_dir()
            and re.fullmatch(kind + '-[0-9a-f]{16}', folder.name), '未知缓存来源')
    rust = kind == 'rust'
    receipt = folder / ('sources.json' if rust else 'turnip.json')
    meta = read(regular(receipt))
    identity = key(meta if rust else meta['inputs'])
    require(folder.name == kind + '-' + identity[:16], '缓存目录与输入摘要不符')
    product = folder / (RUST if rust else TURNIP)
    product_sha = digest(product)
    if rust:
        require(product_sha == regular(folder / 'sha256').read_text().strip(), 'Rust 产物摘要')
    else:
        require(product_sha == meta['binary']['sha256'] and digest(folder / 'turnip-symbols.dylib') == meta['symbols'],
                'Turnip 产物摘要')
    return dict(identity=identity, product=product_sha, receipt=digest(receipt), created=receipt.stat().st_birthtime), meta


def bound_cache(doc, kind):
    directory = cache_dir(doc, kind)
    record, meta = cache_record(directory, kind)
    inputs = doc['metal']['inputs']
    output = directory / (RUST if kind == 'rust' else TURNIP)
    require(inputs[str(output.relative_to(ROOT))] == record['product'], '构建与缓存产物不一致')
    require(meta['inputs'].items() <= inputs.items(), '缓存输入与构建清单不一致')
    if kind == 'rust':
        require(inputs[str((directory/'sources.json').relative_to(ROOT))] == record['receipt'], 'Rust 来源未绑定')
    else:
        require(record['product'] == doc['metal']['files'][TURNIP], '已封装驱动不匹配')
    return record, meta


def guard(rust_dir, turnip_dir):
    sys.path.insert(0, str(BRIDGE))
    import rust_bridge
    import turnip
    sys.path.pop(0)
    rust, recorded = cache_record(rust_dir, 'rust')
    driver, mesa = cache_record(turnip_dir, 'turnip')
    version = subprocess.check_output([Path.home() / '.rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc', '-Vv'], text=True)
    paths = [BRIDGE / 'rust_bridge.py', *rust_bridge.patches]
    current = {str(path.relative_to(ROOT)): digest(path) for path in paths}
    require(recorded['inputs'] == current and recorded['target'] == rust_bridge.target and recorded['rustc'] == version,
            'Rust 配方或工具链已变化')
    require(turnip.inputs()[1] == mesa['inputs'], 'Turnip 依赖已变化')
    files = rust_bridge.sources()
    sources = {str(path.relative_to(ROOT)): digest(path) for path in files.values()}
    require(sources == recorded['sources'], 'Rust 依赖已变化')
    require(rust_dir == cache_dir(manifest(SCENE), 'rust') and turnip_dir == cache_dir(manifest(SCENE), 'turnip'),
            '缓存未绑定到基准构建')
    return dict(rust=rust, turnip=driver, rust_sources=len(sources), rust_inputs=len(current), turnip_inputs=len(mesa['inputs']))


def quota(text, profile, peak):
    match = re.search(r'^\{\s*"mode":', text, re.M)
    require(match, '配额原始记录缺失')
    raw, _ = json.JSONDecoder(object_pairs_hook=INVARIANTS['unique_object']).raw_decode(text[match.start():])
    require(raw['profile'] == profile and raw['mode'] == ('guard' if profile == 'debug' else 'dry-run')
            and raw['blocked_by'] == [] and not raw['selected'] and not raw['planned_bytes'], '预留记录异常')
    peaks = {'mac': peak * disk.MIB}
    if profile == 'debug':
        peaks.update(wsl_build=disk.WSL_PEAK, vhdx=disk.VHDX_PEAK)
    require(raw['quotas'].keys() == peaks.keys(), '缺少预留读数')
    for name, row in raw['quotas'].items():
        actual = disk.budget(name, row['used'], peaks[name], row['free'])
        require(actual['allowed'] and actual == row, '配额复算失败 ' + name)
    return raw['quotas']


def build_event(tag):
    doc = manifest(tag)
    path = regular(WORK / (tag + '.build.log'))
    log = path.read_text()
    final = re.escape(doc['image'] + ' ' + doc['image_sha256']) + r' (\d+) checks PASS \(0 blocks\)'
    match = re.fullmatch(final, log.strip().splitlines()[-1])
    require(match, tag + ' 日志末尾未通过')
    evidence = dict(tag=tag, log_sha256=digest(path), manifest_sha256=digest(IMAGES / tag / (tag + '.manifest.json')),
                    image_sha256=doc['image_sha256'], checks=int(match[1]), start=path.stat().st_birthtime,
                    end=path.stat().st_mtime, compiled={})
    for kind, marker in [('rust', 'Compiling adreno-metal-bridge '),
                         ('turnip', 'Linking target src/freedreno/vulkan/libvulkan_freedreno.dylib')]:
        evidence['compiled'][kind] = [i for i, line in enumerate(log.splitlines(), 1) if marker in line]
    return evidence


def transitions():
    rows = []
    for kind, previous, tag, expected in CASES:
        old, new = manifest(previous), manifest(tag)
        left, before = bound_cache(old, kind)
        right, after = bound_cache(new, kind)
        prior, event = build_event(previous), build_event(tag)
        changed = {name: [before['inputs'].get(name), after['inputs'].get(name)]
                   for name in sorted(before['inputs'].keys() | after['inputs'].keys())
                   if before['inputs'].get(name) != after['inputs'].get(name)}
        require(sorted(Path(name).name for name in changed) == expected, tag + ' 变更集合')
        if kind == 'rust':
            require(all(before[k] == after[k] for k in ('target', 'rustc', 'sources')), 'Rust 其他输入变化')
        require(left['identity'] != right['identity'] and left['product'] != right['product'], tag + ' 无新产物')
        require(prior['end'] <= event['start'] <= right['created'] <= event['end'] and event['compiled'][kind],
                tag + ' 缺少真实编译证据')
        other = 'rust' if kind == 'turnip' else 'turnip'
        require(bound_cache(old, other)[0] == bound_cache(new, other)[0] and not event['compiled'][other],
                tag + ' 另一组件同时变化')
        rows.append(dict(component=kind, previous=prior, build=event, changed=changed, before=left, after=right))
    return rows


@lru_cache(maxsize=512)
def committed_digest(commit, name):
    return sha256(git('show', commit + ':' + name)).hexdigest()


def verified_inputs(doc, commit, *, review=False):
    tag = doc['tag']
    require(doc['game'] == manifest(SCENE)['game'] and doc['game']['version'] == '10.1.3'
            and doc['kernel_tag'] == 'perf-k46', tag)
    require(doc['metal']['inputs'].items() <= doc['inputs'].items(), 'Metal 清单')
    tracked = {name: value for name, value in doc['inputs'].items() if not name.startswith('.local/')}
    tree = git('ls-tree', '-r', commit, '--', *tracked).decode().splitlines()
    require({line.split('\t')[1] for line in tree} == tracked.keys(), '提交缺少输入文件')
    inputs, overlays = {}, {}
    for name, sha in doc['inputs'].items():
        path = ROOT / name
        if not review or name not in tracked:
            require(digest(path) == sha, '过期依赖 ' + name)
        if name in tracked:
            original = committed_digest(commit, name)
            if original != sha:
                overlays[name] = dict(commit_sha256=original, actual_sha256=sha)
    require(review or not overlays, f'提交输入不同 {overlays}')
    for name, sha in doc['inputs'].items():
        normalized = name.replace('.local/images/' + tag + '/', '.local/images/{tag}/')
        require(normalized not in inputs, name)
        inputs[normalized] = sha
    return dict(count=len(inputs), tracked=len(tracked), sha256=key(inputs), commit=commit, overlays=overlays)


def verify_build(tag, commit):
    folder = IMAGES / tag
    doc = manifest(tag)
    event = build_event(tag)
    require(event['checks'] > 0 and not any(event['compiled'].values()), tag + ' 构建记录')
    event['inputs'] = verified_inputs(doc, commit)
    event['quotas'] = quota((WORK / (tag + '.build.log')).read_text(), 'local', 1152)
    event['cache'] = {}
    for kind in ('rust', 'turnip'):
        record, _ = bound_cache(doc, kind)
        directory = cache_dir(doc, kind)
        require(all(max(p.stat().st_birthtime, p.stat().st_mtime) < event['start'] for p in directory.iterdir()),
                tag + ' 未证实复用已有产物')
        event['cache'][kind] = record
    metadata = read(folder / 'readback/NativeAdrenoMetal.bundle/gpu-build.json')
    rust = event['cache']['rust']
    require(metadata['rust_bridge_sha256'] == rust['product'] and metadata['runtime'] == rust['identity'][:32]
            and metadata['metal_source_sha256'] == key([doc['metal']['sources'], doc['metal']['inputs']]), 'Metal 实物来源')
    report = read(folder / 'report.json')
    require(len(report['checks']) == event['checks'] and all(row['verdict'] == 'PASS' for row in report['checks']), tag)
    require(read(folder / 'readback/build.json') == doc['metal'], 'Metal 回读')
    evidence = INVARIANTS['verify_release_invariants'](
        folder / 'release-recipe.toml', candidate_path=folder / doc['image'], baseline_path=IMAGES/'p2-v11'/doc['baseline'],
        patch_roots=[ROOT], stage1_report_path=folder / 'report.json', provenance_path=folder / 'build-receipt.json')
    saved = read(folder / 'invariants-receipt.json')
    require(evidence['verdict'] == 'PASS' and not evidence['blocks'] and evidence == saved, '配方回执复核 ' + tag)
    event['receipts'] = {path: digest(folder / path) for path in ('report.json', 'build-receipt.json', 'release-recipe.toml',
                                                               'invariants-receipt.json', 'readback/build.json')}
    return event


def kernel(tag):
    directory = IMAGES / 'perf-k46'
    log = WORK / 'perf-k46.build.log'
    k = read(directory / 'perf-k46.manifest.json')
    proof = read(directory / 'perf-k46.xnu.json')
    require(digest(directory / 'kernel.macho') == proof['kernel_sha256'] == k['kernel_sha256'] == manifest(tag)['kernel_sha256']
            and proof['image_sha256'] == k['image_sha256'] and proof['common_order_matches'], '内核来源')
    inputs = manifest(tag)['inputs']
    sums = (directory / 'inputs.sha256').read_text().splitlines()
    names = set()
    for line in sums:
        value, path = line.split('  ', 1)
        target, = [name for name in inputs if name.endswith('/' + path)]
        require(path not in names and value == inputs[target], '内核增量输入 ' + path)
        names.add(path)
    require(len(names) == 24, '内核输入数量')
    text = log.read_text()
    require((directory / 'perf-k46.build.log').read_text().strip() in text and k['kernel_sha256'] in text, '内核日志')
    return dict(tag='perf-k46', log_sha256=digest(log), kernel=k['kernel_sha256'], xnu=proof['xnu_commit'],
                source_count=len(names), patches=len(proof['patches']), stamp=proof['stamp_sha256'],
                changed_from_base_recipe=proof['changed'], quotas=quota(text, 'debug', 512))


def review_pair(session, tags, commit):
    builds = []
    for tag in tags:
        event = build_event(tag)
        event['inputs'] = verified_inputs(manifest(tag), commit, review=True)
        event['quotas'] = quota((WORK / (tag + '.build.log')).read_text(), 'local', 1152)
        event['cache'] = {kind: bound_cache(manifest(tag), kind)[0] for kind in ('rust', 'turnip')}
        builds.append(event)
    return dict(status='REVIEW', session_sha256=digest(session / 'session.json'), builds=builds,
                kernel=kernel(tags[0]), cache_transitions=transitions(), **images(tags))


def approved(path, commit):
    session = path.absolute()
    require(session.resolve() == session and session.parent.parent == ROOT / 'sprints'
            and re.fullmatch('[0-9]{8}', session.parent.name)
            and re.fullmatch('live-release-gate-cache[0-9]+', session.name), '会话路径')
    info = read(regular(session / 'session.json'))
    require(info['suite_id'] == 'release-gate' and 'CACHE-PACK' in info['ready'] and info['date'] == session.parent.name
            and session.name == 'live-release-gate-' + info['run_id'], '会话身份')
    require(re.fullmatch('[0-9a-f]{7,40}', commit), '提交参数')
    full = git('rev-parse', '--verify', commit + '^{commit}').decode().strip()
    require(full == info['commit'], '会话提交不匹配')
    require(digest(session / 'session.json') == read(regular(session / 'results.json'))['session_sha256'], '会话摘要')
    tags = ['gfx-' + info['run_id'] + suffix for suffix in ('a', 'b')]
    return session, info, tags


def protected_paths():
    paths = set()
    for name in ('images', 'gfx-work', 'elish-display', 'dag-bangdream', 't970-hal-src', 'run45-work',
                 'elish-ipa', 'scene-app', 'elish-media-probe'):
        source = LOCAL / name
        require(source.is_dir() and source.resolve() == source, name)
        for parent, dirs, files in os.walk(source, onerror=walk_error):
            if Path(parent) == RUN:
                dirs.clear()
                continue
            paths.add(str(Path(parent).relative_to(ROOT)))
            for child in dirs + files:
                paths.add(str((Path(parent) / child).relative_to(ROOT)))
    return sorted(paths)


def walk_error(error):
    raise error


def cache_files():
    records = {}
    for folder in sorted(WORK.iterdir()):
        if not folder.is_dir() or not folder.name.startswith(('rust-', 'turnip-')):
            continue
        kind = folder.name.split('-')[0]
        cache_record(folder, kind)
        for file in folder.iterdir():
            st = regular(file).stat()
            records[str(file.relative_to(ROOT))] = [st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    require(records, '找不到图形缓存')
    return records


def protect():
    ledger = disk.read_map(disk.STATE)
    history = disk.checked_history(ledger)
    paths = protected_paths()
    cache = cache_files()
    denied = 0
    for path in cache:
        try:
            disk.checked_path(str(Path(path).relative_to('.local')))
        except ValueError as error:
            require('outside disposable scope' in str(error), str(error))
            denied += 1
    require(denied == len(cache), '受保护缓存属于可清理范围')
    return dict(paths=paths, cache=cache, protected_cache_files=denied, history=digest(disk.STATE),
                history_records=len(history), history_changed=disk.STATE.stat().st_mtime_ns)


def verify_refusals():
    base = manifest(SCENE)
    rust, turnip = [cache_dir(base, kind) for kind in ('rust', 'turnip')]
    cases = [(turnip, turnip, '未知缓存来源'),
             (cache_dir(manifest('gfx-scene47'), 'rust'), turnip, 'Rust 配方或工具链已变化'),
             (rust, cache_dir(manifest('gfx-quad25'), 'turnip'), 'Turnip 依赖已变化')]
    outcomes = []
    for first, second, message in cases:
        command = [sys.executable, '-B', str(Path(__file__).resolve()), 'guard', '--rust', first.name, '--turnip', second.name]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        require(result.returncode == 2 and result.stdout.strip() == 'BLOCK ' + message, result.stdout + result.stderr)
        outcomes.append(dict(rust=first.name, turnip=second.name, reason=message, exit=result.returncode))
    return outcomes


def snapshot(session, info, tags):
    require(git('rev-parse', 'HEAD').decode().strip() == info['commit'], '建档后提交已变化')
    start = time.time_ns()
    inputs = input_inventory(info['commit'])
    caches = guard(*(cache_dir(manifest(SCENE), kind) for kind in ('rust', 'turnip')))
    state = protect()
    require(not any((IMAGES / tag).exists() or (WORK / (tag + '.build.log')).exists() for tag in tags), '首次打包已经开始')
    state.update(start_ns=start, end_ns=time.time_ns(), session=digest(session / 'session.json'),
                 commit=info['commit'], selected=caches, inputs=inputs)
    path = RUN / (info['run_id'] + '-before.json')
    with path.open('x') as stream:
        json.dump(state, stream, sort_keys=True)
    print('READY', info['commit'], len(state['paths']), 'paths', len(state['cache']), 'cache files', digest(path))


def protected_delta(before, after):
    removed = set(before['paths']) - set(after['paths'])
    require(not removed, f'保护目录缺少 {len(removed)} 个路径')
    require(before['cache'] == after['cache'], '缓存文件身份发生变化')
    require(before['history'] == after['history'] and before['history_changed'] == after['history_changed'],
            '保护记录发生变化')
    return dict(before_count=len(before['paths']), after_count=len(after['paths']),
                before_sha256=key(before['paths']), after_sha256=key(after['paths']),
                cache_count=len(before['cache']), cache_sha256=key(before['cache']),
                denied=after['protected_cache_files'], ledger_sha256=before['history'],
                history_records=before['history_records'], removed=len(removed))


def check_commit_window(info, builds):
    created = datetime.fromisoformat(info['created_at']).timestamp()
    first, second = builds
    require(created <= first['start'] < first['end'] <= second['start'] < second['end'], '构建时序不符')
    logs = git('reflog', 'show', '--format=%H %gD', '--date=unix', 'HEAD').decode().splitlines()
    for line in logs:
        commit, ref = line.split()
        at = int(ref.removeprefix('HEAD@{').removesuffix('}'))
        if at > second['end']:
            continue
        require(at < first['start'] and commit == info['commit'], '构建期间提交发生变化')
        return dict(commit=commit, checked_out=at, created=created)
    raise ValueError('构建时段缺少 Git 记录')


def verify_pair(session, info, tags):
    commit = info['commit']
    require(git('rev-parse', 'HEAD').decode().strip() == commit, '当前提交与会话不同')
    builds = [verify_build(tag, commit) for tag in tags]
    first, second = builds
    window = check_commit_window(info, builds)
    require(first['inputs'] == second['inputs'] and first['cache'] == second['cache'], '两轮构建输入不同')
    require(first['log_sha256'] != second['log_sha256'] and first['manifest_sha256'] != second['manifest_sha256'],
            '两轮凭据缺乏独立性')
    left, right = [IMAGES / tag / manifest(tag)['image'] for tag in tags]
    require(not left.samefile(right) and left.stat().st_nlink == right.stat().st_nlink == 1, '输出镜像复用')
    for path, event in zip((left, right), builds):
        require(event['start'] <= path.stat().st_birthtime <= event['end'], '产物超出构建时段')
        require(event['start'] <= path.parent.stat().st_birthtime <= event['end'], '打包目录超出构建时段')
    snapshot_path = RUN / (info['run_id'] + '-before.json')
    before = read(regular(snapshot_path))
    require(before['session'] == digest(session / 'session.json') and before['commit'] == commit,
            '保护目录快照会话不符')
    require(before['inputs'] == input_inventory(commit), '构建前后依赖变化')
    for tag in tags:
        require(before['inputs'].items() <= manifest(tag)['inputs'].items(), '打包清单缺少冻结输入')
    require(window['created'] <= before['start_ns']/1e9 <= before['end_ns']/1e9 <= first['start']
            and snapshot_path.stat().st_mtime <= first['start'], '保护目录快照晚于构建')
    active = guard(*(cache_dir(manifest(tags[0]), kind) for kind in ('rust', 'turnip')))
    require(before['selected'] == active and all(active[k] == first['cache'][k] for k in ('rust', 'turnip')),
            '构建前后缓存不同')
    refused = verify_refusals()
    historical = transitions()
    upstream = kernel(tags[0])
    pair = images(tags)
    require(not pair['differences'] and not pair['container']['offsets']
            and first['image_sha256'] == second['image_sha256'], '解包或整包不一致')
    protection = protected_delta(before, protect())
    require(git('rev-parse', 'HEAD').decode().strip() == commit, '核验期间提交已变化')
    checks = [row for event in [*builds, upstream] for row in event['quotas'].values()]
    hits = sum(not any(event['compiled'].values()) and event['cache'] == first['cache'] for event in builds)
    metrics = dict(builds=len(builds), cache_hits=hits, cache_invalidation_cases=len(historical),
                   reservation_pass_pct=100 * sum(row['allowed'] for row in checks) / len(checks),
                   artifact_differences=len(pair['differences']), protected_deletions=protection['removed'],
                   stale_dependencies=sum(len(event['inputs']['overlays']) for event in builds))
    result = dict(session_sha256=before['session'], snapshot_sha256=digest(snapshot_path), git=window,
                  builds=builds, dependencies=active, invalidations=historical, kernel=upstream,
                  rejections=refused, protection=protection, reservation_checks=len(checks), **pair)
    raw = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
    log_sha = sha256(raw.encode()).hexdigest()
    measurement = dict(log_sha256=log_sha, metrics=metrics, session_sha256=before['session'],
                       source='scripts/elish-cache-pack.py', script_sha256=digest(Path(__file__).resolve()))
    for suffix, data in [('log', raw), ('json', json.dumps(measurement, indent=2, sort_keys=True) + '\n')]:
        path = RUN / (info['run_id'] + '.' + suffix)
        if path.exists():
            require(regular(path).read_text() == data, f'同名记录已存在且内容不同 {path.name}')
        else:
            with path.open('x') as stream:
                stream.write(data)
        print(path.relative_to(ROOT), digest(path))
    print(json.dumps(metrics, sort_keys=True))


def main():
    cli = argparse.ArgumentParser(allow_abbrev=False)
    actions = cli.add_subparsers(dest='action', required=True)
    watchdog=actions.add_parser('watchdog')
    watchdog.add_argument('image',type=Path)
    watchdog.add_argument('sha256')
    check = actions.add_parser('guard')
    check.add_argument('--rust')
    check.add_argument('--turnip')
    for action in ('snapshot', 'review', 'verify'):
        command = actions.add_parser(action)
        command.add_argument('--session', required=True, type=Path)
        command.add_argument('--commit', required=True)
    args = cli.parse_args()
    require(__debug__, '需要启用解包断言')
    if args.action=='watchdog':
        image=args.image.resolve()
        require(digest(image)==args.sha256,'看门狗镜像内容变化')
        _,kernel=watchdog_image(image)
        print('R45',elish_watchdog.SECONDS,kernel)
        return
    require(RUN.resolve() == RUN, '证据目录异常')
    RUN.mkdir(exist_ok=True)
    if args.action == 'guard':
        baseline = manifest(SCENE)
        rust = WORK / args.rust if args.rust else cache_dir(baseline, 'rust')
        driver = WORK / args.turnip if args.turnip else cache_dir(baseline, 'turnip')
        print(json.dumps(guard(rust, driver), sort_keys=True))
        return
    session, info, tags = approved(args.session, args.commit)
    if args.action == 'snapshot':
        snapshot(session, info, tags)
    elif args.action == 'review':
        evidence = review_pair(session, tags, info['commit'])
        print('REVIEW', evidence['builds'][0]['inputs'], len(evidence['differences']))
        print('review_sha256', key(evidence))
    else:
        verify_pair(session, info, tags)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as problem:
        print('BLOCK', problem)
        sys.exit(2)

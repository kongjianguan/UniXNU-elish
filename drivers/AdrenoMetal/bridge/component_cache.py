import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[3]
CACHE_ROOT = ROOT / '.local/gfx-work/metal-components'
OWNER = 'elish-metal-components'
FORMAT = 1
ENV_KEYS = {
    'DEVELOPER_DIR', 'TOOLCHAINS', 'SDKROOT', 'IPHONEOS_DEPLOYMENT_TARGET',
    'MACOSX_DEPLOYMENT_TARGET', 'CPATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH',
    'OBJC_INCLUDE_PATH', 'LIBRARY_PATH', 'LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH',
    'DYLD_FALLBACK_LIBRARY_PATH', 'CCC_OVERRIDE_OPTIONS', 'COMPILER_PATH',
    'GCC_EXEC_PREFIX', 'GCC_COMPARE_DEBUG', 'SOURCE_DATE_EPOCH', 'ZERO_AR_DATE',
    'RC_ARCHS', 'RC_CFLAGS', 'RC_DEBUG_OPTIONS',
}
ENV_PREFIXES = ('CLANG', 'CCC_', 'GCC_', 'LLVM')
YAML_HELPER = (
    'require "json"; require "yaml"; '
    'puts JSON.generate(ARGV.to_h { |path| '
    'data = YAML.load_file(path); '
    '[path, ((data["reexported-libraries"] || []) + (data["reexports"] || []))'
    '.flat_map { |row| row.is_a?(Hash) ? (row["libraries"] || []) : [] }] })'
)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def manifest_key(manifest):
    return hashlib.sha256(canonical(manifest)).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_record(path):
    path = Path(path)
    require(path.is_absolute() and path.is_file(), '缓存输入不属于常规文件 ' + str(path))
    info = path.stat()
    return dict(path=str(path), size=info.st_size, sha256=digest(path))


def toolchain_identity():
    tools = {}
    for name in ('xcrun', 'codesign', 'patch', 'make', 'ruby'):
        path = shutil.which(name)
        require(path is not None, '缺少工具 ' + name)
        tools[name] = dict(invoked=file_record(Path(path).resolve()))
    xcrun = tools['xcrun']['invoked']['path']
    for name in ('clang', 'clang++', 'ld', 'strip'):
        path = shutil.which(name)
        require(path is not None, '缺少工具 ' + name)
        invoked = Path(path).resolve()
        selected = Path(subprocess.check_output(
            [xcrun, '--find', name], text=True).strip())
        require(selected.is_file(), '工具链未解析 ' + name)
        tools[name] = dict(invoked=file_record(invoked), selected=file_record(selected.resolve()))
    clang = tools['clang']['invoked']['path']
    version = subprocess.check_output([clang, '--version'], text=True)
    resource = Path(subprocess.check_output([clang, '-print-resource-dir'], text=True).strip()).resolve()
    runtime = resource / 'lib/darwin/libclang_rt.ios.a'
    lto = Path(tools['ld']['selected']['path']).parent.parent / 'lib/libLTO.dylib'
    runtime_record = file_record(runtime)
    lto_record = file_record(lto)
    identity = dict(format=FORMAT, owner=OWNER, tools=tools, version=version,
                    resource=dict(path=str(resource), runtime=runtime_record, lto=lto_record))
    return identity, version.splitlines()[0]


def relevant_environment():
    selected = {}
    for name, value in os.environ.items():
        if name in ENV_KEYS or name.startswith(ENV_PREFIXES):
            selected[name] = value
    mask = os.umask(0)
    os.umask(mask)
    selected['__UMASK__'] = f'{mask:04o}'
    return selected


def normalize_argument(value, work):
    return str(value).replace(str(work), '<work>')


def normalize_arguments(arguments, work):
    return [normalize_argument(item, work) for item in arguments]


def _real_directory(path):
    path = Path(path)
    require(path.is_absolute(), '缓存目录必须是绝对路径 ' + str(path))
    require(path.is_dir() and path.resolve() == path, '缓存目录归属异常 ' + str(path))
    return path


def _managed_path(root, path):
    path = Path(path)
    require(path.is_absolute() and Path(os.path.normpath(str(path))) == path, '缓存路径异常 ' + str(path))
    require(path != root and path.is_relative_to(root), '缓存路径越界 ' + str(path))
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        info = current.lstat()
        require(not stat.S_ISLNK(info.st_mode), '缓存路径包含符号链接 ' + str(current))
        require(stat.S_ISDIR(info.st_mode), '缓存路径不是目录 ' + str(current))
    return path


def ensure_root():
    parent = _real_directory(CACHE_ROOT.parent)
    require(parent == ROOT / '.local/gfx-work', '缓存父目录归属异常 ' + str(parent))
    if not CACHE_ROOT.exists():
        CACHE_ROOT.mkdir(mode=0o700)
    root = _real_directory(CACHE_ROOT)
    marker = root / 'OWNER.json'
    expected = dict(format=FORMAT, owner=OWNER)
    if not marker.exists():
        data = json.dumps(expected, sort_keys=True) + '\n'
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(data)
    info = marker.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, '缓存归属标记异常')
    require(json.loads(marker.read_text()) == expected, '缓存归属标记不匹配')
    for name in ('objects', 'bundles'):
        folder = root / name
        if not folder.exists():
            folder.mkdir(mode=0o700)
        _managed_path(root, folder)
    allowed = {'OWNER.json', 'objects', 'bundles', 'timings.jsonl'}
    for item in root.iterdir():
        require(item.name in allowed or item.name.startswith('.pending-'), '缓存目录包含未知条目 ' + item.name)
        if item.name.startswith('.pending-'):
            info = item.lstat()
            require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), '缓存临时条目异常')
    return root


def _read_receipt(path, *, kind, key, manifest):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, '缓存回执归属异常 ' + str(path))
    require(not stat.S_IMODE(info.st_mode) & 0o222, '缓存回执未冻结 ' + str(path))
    receipt = json.loads(path.read_text())
    require(isinstance(receipt, dict) and receipt.get('format') == FORMAT and receipt.get('owner') == OWNER,
            '缓存回执身份异常 ' + str(path))
    require(receipt.get('kind') == kind and receipt.get('key') == key, '缓存回执摘要异常 ' + str(path))
    require(receipt.get('manifest') == manifest, '缓存回执与当前输入不一致 ' + str(path))
    return receipt


def _validate_frozen_file(path, expected):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, '冻结文件归属异常 ' + str(path))
    require(stat.S_IMODE(info.st_mode) == expected['frozen_mode'], '冻结文件权限异常 ' + str(path))
    require(info.st_size == expected['size'], '冻结文件长度异常 ' + str(path))
    require(not stat.S_IMODE(info.st_mode) & 0o222, '冻结文件可写 ' + str(path))
    require(digest(path) == expected['sha256'], '冻结文件摘要不匹配 ' + str(path))


def _copy_file(source, destination, mode):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        info = destination.lstat()
        require(not destination.is_symlink() and destination.is_file() and info.st_nlink == 1,
                '输出文件归属异常 ' + str(destination))
        destination.chmod(0o644)
        destination.unlink()
    shutil.copyfile(source, destination)
    destination.chmod(mode)


def _copy_with_mode(source, destination):
    source = Path(source)
    destination = Path(destination)
    shutil.copyfile(source, destination)
    destination.chmod(stat.S_IMODE(source.stat().st_mode))


def scan_dependencies(compiler, flags, source, work, target):
    work = Path(work)
    source = Path(source)
    scratch = work / ('.deps-' + target + '-' + uuid.uuid4().hex[:8])
    scratch.mkdir()
    depfile = scratch / 'deps.d'
    preprocessed = scratch / 'source.i'
    args = [compiler, *flags, '-E', '-P', '-MD', '-MF', str(depfile), '-MT', target,
            str(source), '-o', str(preprocessed)]
    subprocess.run(args, check=True)
    wrapper = scratch / 'deps.mk'
    wrapper.write_text(f'include deps.d\n{target}:\n\t@printf \'%s\\0\' $^\n')
    make = shutil.which('make')
    require(make is not None, '缺少 make 用于解析依赖文件')
    result = subprocess.run([make, '-rR', '-s', '-B', '-f', wrapper.name, target], cwd=scratch,
                            capture_output=True, check=True)
    raw = result.stdout
    if raw.endswith(b'\n'):
        raw = raw[:-1]
    require(raw.endswith(b'\0'), '解析依赖输出失败 ' + target)
    dependencies = {}
    source_real = Path(os.path.normpath(str(source)))
    for item in raw[:-1].split(b'\0'):
        path = Path(os.path.normpath(os.fsdecode(item)))
        if not path.is_absolute():
            path = Path(os.path.normpath(str(scratch / path)))
        if path == source_real:
            continue
        require(path.is_file(), '依赖文件不存在 ' + str(path))
        if path.is_relative_to(work):
            label = '<work>/' + path.relative_to(work).as_posix()
        else:
            label = str(path)
        value = digest(path)
        previous = dependencies.get(label)
        require(previous is None or previous == value, '依赖摘要冲突 ' + label)
        dependencies[label] = value
    require(dependencies, '未取得依赖清单 ' + source.name)
    return dependencies, digest(preprocessed)


def verify_dependencies(manifest, work):
    work = Path(work)
    for label, expected in manifest['dependencies'].items():
        path = work / label.removeprefix('<work>/') if label.startswith('<work>/') else Path(label)
        require(path.is_file() and digest(path) == expected, '编译期间依赖发生变化 ' + label)
    source = manifest['source']
    source_path = work / source.removeprefix('<work>/') if source.startswith('<work>/') else Path(source)
    if digest(source_path) != manifest['source_sha256']:
        raise ValueError('编译期间源文件发生变化 ' + manifest['source'])


def _publish_pending(pending, final):
    require(not final.exists() or final.is_symlink(), '缓存条目已存在 ' + str(final))
    pending.chmod(0o755)
    os.rename(pending, final)
    final.chmod(0o555)


def _remove_pending(pending):
    if not pending.exists() or pending.is_symlink():
        return
    for parent, dirs, _ in os.walk(pending, topdown=True):
        base = Path(parent)
        base.chmod(0o700)
        for name in dirs:
            (base / name).chmod(0o700)
    for parent, dirs, files in os.walk(pending, topdown=False):
        base = Path(parent)
        for name in files:
            item = base / name
            if item.is_symlink():
                item.unlink()
            else:
                item.chmod(0o600)
                item.unlink()
        for name in dirs:
            (base / name).rmdir()
    pending.rmdir()


def _freeze_files(pending, names=None):
    records = {}
    selected = set(names) if names is not None else None
    present = {p.relative_to(pending).as_posix() for p in pending.rglob('*') if p.is_file() or p.is_symlink()}
    if selected is not None:
        require(present == selected, '冻结文件集合异常')
    for path in sorted(pending.rglob('*'), key=lambda item: len(item.parts), reverse=True):
        if path.is_symlink():
            raise ValueError('冻结目录包含符号链接 ' + str(path))
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            path.chmod(0o555)
        elif stat.S_ISREG(info.st_mode):
            relative = path.relative_to(pending).as_posix()
            mode = stat.S_IMODE(info.st_mode)
            frozen = 0o444 | (0o111 if mode & 0o111 else 0)
            path.chmod(frozen)
            records[relative] = dict(sha256=digest(path), size=info.st_size,
                                     mode=mode, frozen_mode=frozen)
        else:
            raise ValueError('冻结目录包含非常规文件 ' + str(path))
    return records


def get_object(manifest, output):
    root = ensure_root()
    key = manifest_key(manifest)
    entry = root / 'objects' / key
    if not entry.exists():
        return None
    _managed_path(root, entry)
    require(not stat.S_IMODE(entry.lstat().st_mode) & 0o222, '对象缓存目录可写 ' + str(entry))
    name = manifest['artifact']
    require(sorted(item.name for item in entry.iterdir()) == sorted(['receipt.json', name]),
            '对象缓存目录内容异常 ' + str(entry))
    receipt = _read_receipt(entry / 'receipt.json', kind='metal-object', key=key, manifest=manifest)
    require(set(receipt['files']) == {name}, '对象缓存回执文件异常')
    record = receipt['files'][name]
    _validate_frozen_file(entry / name, record)
    destination = Path(output)
    _copy_file(entry / name, destination, record['mode'])
    require(digest(destination) == record['sha256'], '对象缓存复制失败 ' + str(destination))
    return record


def put_object(manifest, source):
    root = ensure_root()
    key = manifest_key(manifest)
    final = root / 'objects' / key
    name = manifest['artifact']
    source = Path(source)
    require(source.is_file() and not source.is_symlink(), '对象输出归属异常 ' + str(source))
    record = dict(sha256=digest(source), size=source.stat().st_size, mode=source.stat().st_mode & 0o777)
    record['frozen_mode'] = 0o444 | (0o111 if record['mode'] & 0o111 else 0)
    pending = root / ('.pending-' + uuid.uuid4().hex)
    pending.mkdir(mode=0o700)
    try:
        _copy_file(source, pending / name, record['mode'])
        files = {name: record}
        receipt = dict(format=FORMAT, owner=OWNER, kind='metal-object', key=key,
                       manifest=manifest, files=files)
        receipt_path = pending / 'receipt.json'
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
        receipt_path.chmod(0o444)
        (pending / name).chmod(record['frozen_mode'])
        require(digest(pending / name) == record['sha256'], '对象摘要变化')
        if final.exists() or final.is_symlink():
            existing = validate_object(root, final, manifest)
            _remove_pending(pending)
            return existing['files'][name]
        _publish_pending(pending, final)
        return record
    except BaseException:
        if pending.exists():
            _remove_pending(pending)
        raise


def validate_object(root, entry, manifest):
    _managed_path(root, entry)
    require(not stat.S_IMODE(entry.lstat().st_mode) & 0o222, '对象缓存目录可写 ' + str(entry))
    key = manifest_key(manifest)
    name = manifest['artifact']
    require(sorted(item.name for item in entry.iterdir()) == sorted(['receipt.json', name]), '对象缓存集合异常')
    receipt = _read_receipt(entry / 'receipt.json', kind='metal-object', key=key, manifest=manifest)
    require(set(receipt['files']) == {name}, '对象缓存回执文件异常')
    _validate_frozen_file(entry / name, receipt['files'][name])
    return receipt


def link_dependencies(toolchain, sdk, frameworks):
    sdk = Path(sdk).resolve()
    ruby = toolchain['tools']['ruby']['invoked']['path']
    direct = [sdk / 'usr/lib/libc++.tbd', sdk / 'usr/lib/libSystem.tbd']
    direct += [sdk / f'System/Library/Frameworks/{name}.framework/{name}.tbd' for name in frameworks]
    pending = [str(path) for path in direct]
    edges = {}
    seen = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        require(Path(path).is_file(), '链接依赖不存在 ' + path)
        output = subprocess.check_output([ruby, '-ryaml', '-rjson', '-e', YAML_HELPER, path],
                                         text=True)
        parsed = json.loads(output)
        refs = parsed[path]
        edges[path] = refs
        for name in refs:
            candidate = sdk / name.lstrip('/')
            if candidate.suffix == '.dylib':
                candidate = candidate.with_suffix('.tbd')
            elif not candidate.suffix:
                candidate = candidate.with_name(candidate.name + '.tbd')
            if candidate.is_file() and str(candidate) not in seen:
                pending.append(str(candidate))
    records = {}
    settings = sdk / 'SDKSettings.json'
    require(settings.is_file(), '缺少 SDKSettings.json')
    records['sdk/SDKSettings.json'] = digest(settings)
    for path in sorted(seen):
        file = Path(path)
        relative = file.relative_to(sdk).as_posix()
        records['sdk/' + relative] = digest(file)
    for install_name in sorted({name for refs in edges.values() for name in refs}):
        candidate = sdk / install_name.lstrip('/')
        if candidate.suffix == '.dylib':
            candidate = candidate.with_suffix('.tbd')
        elif not candidate.suffix:
            candidate = candidate.with_name(candidate.name + '.tbd')
        if not candidate.is_file():
            relative = candidate.relative_to(sdk).as_posix()
            records['sdk/' + relative] = None
    return records


def get_bundle(manifest, output):
    root = ensure_root()
    key = manifest_key(manifest)
    entry = root / 'bundles' / key
    if not entry.exists():
        return None
    _managed_path(root, entry)
    require(not stat.S_IMODE(entry.lstat().st_mode) & 0o222, '组件缓存目录可写 ' + str(entry))
    expected_top = {'receipt.json', 'bundle'}
    require({item.name for item in entry.iterdir()} == expected_top, '组件缓存目录集合异常')
    receipt = _read_receipt(entry / 'receipt.json', kind='metal-bundle', key=key, manifest=manifest)
    bundle = _managed_path(root, entry / 'bundle')
    expected_files = set(manifest['bundle_files'])
    actual_files = set()
    for parent, dirs, files in os.walk(bundle):
        base = Path(parent)
        for name in dirs:
            child = base / name
            info = child.lstat()
            require(not stat.S_ISLNK(info.st_mode) and stat.S_ISDIR(info.st_mode), '冻结目录异常 ' + str(child))
            require(not stat.S_IMODE(info.st_mode) & 0o222, '冻结目录可写 ' + str(child))
        for name in files:
            child = base / name
            require(not child.is_symlink(), '冻结文件是符号链接 ' + str(child))
            actual_files.add(child.relative_to(bundle).as_posix())
    require(actual_files == expected_files == set(receipt['files']), '组件缓存文件集合异常')
    for name, expected in receipt['files'].items():
        _validate_frozen_file(bundle / name, expected)
    destination = Path(output)
    require(destination.is_absolute() and destination.parent.is_dir(), '组件输出目录异常 ' + str(destination))
    staging = destination.parent / ('.' + destination.name + '.' + uuid.uuid4().hex)
    shutil.copytree(bundle, staging, copy_function=shutil.copyfile, dirs_exist_ok=False)
    try:
        for name, expected in receipt['files'].items():
            (staging / name).chmod(expected['mode'])
        for parent, dirs, _ in os.walk(staging):
            Path(parent).chmod(0o755)
            for name in dirs:
                (Path(parent) / name).chmod(0o755)
        if destination.exists() or destination.is_symlink():
            require(not destination.is_symlink() and destination.is_dir(), '组件输出归属异常 ' + str(destination))
            shutil.rmtree(destination)
        os.rename(staging, destination)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging)
        raise
    return receipt


def put_bundle(manifest, source, output):
    root = ensure_root()
    key = manifest_key(manifest)
    final = root / 'bundles' / key
    source = Path(source)
    require(source.is_dir() and not source.is_symlink(), '组件输出归属异常 ' + str(source))
    expected_files = set(manifest['bundle_files'])
    actual = {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file() or p.is_symlink()}
    require(actual == expected_files, '组件输出文件集合异常')
    pending = root / ('.pending-' + uuid.uuid4().hex)
    pending.mkdir(mode=0o700)
    try:
        (pending / 'bundle').mkdir(mode=0o755)
        shutil.copytree(source, pending / 'bundle', copy_function=_copy_with_mode, dirs_exist_ok=True)
        files = _freeze_files(pending / 'bundle', expected_files)
        receipt = dict(format=FORMAT, owner=OWNER, kind='metal-bundle', key=key,
                       manifest=manifest, files=files, created_ns=time.time_ns())
        receipt_path = pending / 'receipt.json'
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
        receipt_path.chmod(0o444)
        if final.exists() or final.is_symlink():
            existing = get_bundle(manifest, output)
            _remove_pending(pending)
            return existing
        _publish_pending(pending, final)
        result = get_bundle(manifest, output)
        require(result is not None, '组件缓存发布失败')
        return result
    except BaseException:
        if pending.exists():
            _remove_pending(pending)
        raise


def record_timing(status, cache_key, timings, objects, reason):
    root = ensure_root()
    path = root / 'timings.jsonl'
    if path.exists():
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, '耗时日志归属异常')
    row = dict(
        time=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        pid=os.getpid(),
        status=status,
        key=cache_key,
        objects=objects,
        reason=reason,
        timings_ms=timings,
    )
    line = (json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n').encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)

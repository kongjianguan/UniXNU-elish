import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCAL = ROOT / '.local'
GUARD = ROOT / 'scripts/elish_disk.py'
RECEIPT = HERE / 'verified.json'
PATCHES = HERE / 'patches'
BASELINE = LOCAL / 'audio-module/reconstruct'
CANDIDATE = LOCAL / 'audio-module/candidate'
PERF = LOCAL / 'images/perf-k46'
IOS_SDK = LOCAL / 'elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
INFO_PLIST = LOCAL / 't970-hal-src/hal/Info.plist'
EXPECTED = {
    'package/T970AudioAbi.h': '6f7e33aab4f740844877b05a21d0252e74348078f3bc80d79c4a844daf587a95',
    'package/T970Audio.cpp': '1e2996224eb2318b9179e9583a898f07e2bf313702d0523a986f4bf0ca2f92b4',
    'package/T970AudioService.cpp': '706a02212da157ba6c0c257482c63fb9f8316ff138e4a152244a1ac3949dfc6b',
    'hal/T970AudioPlugIn.c': '6eb5ba741277dc52d75bbc069730d0e36ccc6c741145d8b9b7f64083a15f485f',
}
PATCH_NAMES = ('xnu-audio.patch', 'hal-audio.patch')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check(condition, subject):
    if not condition:
        raise ValueError(str(subject))


def run(args, cwd=HERE, env=None, timeout=120):
    return subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, check=True, timeout=timeout)


def disk_preflight(env):
    for attempt in range(5):
        try:
            return json.loads(run([sys.executable, '-B', str(GUARD), '--dry-run', '--peak-mib', '24'], env=env).stdout)
        except subprocess.CalledProcessError as error:
            detail = (error.stderr or error.stdout).strip()
            transient = '.local/elish-status.' in detail and 'No such file or directory' in detail
            if not transient or attempt == 4:
                raise RuntimeError('磁盘预检失败 ' + detail) from error
            time.sleep(0.2 * (attempt + 1))


def input_receipts():
    for name, expected in EXPECTED.items():
        check(digest(BASELINE / name) == expected, '基线摘要变化 ' + name)
    manifest = PERF / 'perf-k46.source.sha256'
    check(manifest.is_file(), '缺少 perf-k46 源码清单')
    lines = manifest.read_text().splitlines()
    for name, expected in EXPECTED.items():
        check(f'{expected}  {name}' in lines, '目标源码清单不符 ' + name)
    for name in PATCH_NAMES:
        check((PATCHES / name).is_file() and not (PATCHES / name).is_symlink(), '缺少补丁 ' + name)
    check(INFO_PLIST.is_file() and IOS_SDK.is_dir(), '缺少 HAL 打包输入')
    return {
        'baseline': {name: digest(BASELINE / name) for name in EXPECTED},
        'candidate': {name: digest(CANDIDATE / name) for name in EXPECTED},
        'patches': {name: digest(PATCHES / name) for name in PATCH_NAMES},
        'perf_k46_source_manifest': digest(manifest),
        'info_plist': digest(INFO_PLIST),
    }


def apply_patch(stage, patch, env):
    result = run(['/usr/bin/patch', '-f', '-F', '0', '-p1', '-i', str(patch)], cwd=stage, env=env)
    output = result.stdout + result.stderr
    check('fuzz' not in output.lower() and 'offset' not in output.lower(), '补丁定位偏移 ' + patch.name)


def compile_abi(stage, env):
    source = stage / 'abi_check.c'
    source.write_text(
        '#include <stdint.h>\n#include <stdio.h>\n#include "T970AudioAbi.h"\n'
        'int main(void) {\n'
        '    printf("{\\"version\\":%u,\\"control\\":%zu,\\"diag\\":%zu,\\"trace\\":%zu,'
        '\\"diag_offset\\":%u,\\"trace_offset\\":%u,\\"diag_end\\":%zu,\\"trace_end\\":%zu}\\n",'
        'T970_AUDIO_VERSION,sizeof(T970AudioControl),sizeof(T970AudioDiag),sizeof(T970AudioTrace),'
        'T970_AUDIO_DIAG_OFFSET,T970_AUDIO_TRACE_OFFSET,'
        '(size_t)T970_AUDIO_DIAG_OFFSET+sizeof(T970AudioDiag),'
        '(size_t)T970_AUDIO_TRACE_OFFSET+sizeof(T970AudioTrace));\n'
        '    return 0;\n}\n')
    binary = stage / 'abi_check'
    run(['/usr/bin/clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(stage / 'package'),
         str(source), '-o', str(binary)], env=env)
    sizes = json.loads(run([str(binary)], env=env).stdout)
    check(sizes['version'] == 5, 'ABI 版本')
    check(sizes['control'] <= 960 and sizes['diag_end'] <= sizes['trace_offset'] and
          sizes['trace_end'] <= 4096, 'ABI 区间重叠')
    cxx = stage / 'abi_check.cpp'
    cxx.write_text('#include "T970AudioAbi.h"\nint elish_audio_abi_cpp_check() {return (int)T970_AUDIO_VERSION;}\n')
    obj = stage / 'abi_check.o'
    run(['/usr/bin/clang++', '-target', 'arm64-apple-darwin', '-std=c++17', '-Wall', '-Wextra', '-Werror',
         '-I', str(stage / 'package'), '-c', str(cxx), '-o', str(obj)], env=env)
    return dict(sizes=sizes, cxx_object_sha256=digest(obj))


def compile_hal(stage, env):
    mac_sdk = Path(run(['xcrun', '--sdk', 'macosx', '--show-sdk-path'], env=env).stdout.strip())
    headers = mac_sdk / 'System/Library/Frameworks/CoreAudio.framework/Headers'
    types = mac_sdk / 'System/Library/Frameworks/CoreAudioTypes.framework/Headers'
    for name in ('AudioServerPlugIn.h', 'AudioHardwareBase.h', 'AudioHardware.h'):
        check((headers / name).is_file(), '缺少 CoreAudio 头文件 ' + name)
    include = stage / 'include/CoreAudio'
    include_types = stage / 'include/CoreAudioTypes'
    include.mkdir(parents=True)
    include_types.mkdir(parents=True)
    for name in ('AudioServerPlugIn.h', 'AudioHardwareBase.h', 'AudioHardware.h'):
        (include / name).symlink_to(headers / name)
    for name in ('AudioSessionTypes.h', 'CoreAudioBaseTypes.h', 'CoreAudioTypes.h'):
        (include_types / name).symlink_to(types / name)
    bundle = stage / 'stage/T970Audio.driver'
    bundle.mkdir(parents=True)
    executable = bundle / 'T970Audio'
    compile_result = run([
        'xcrun', 'clang', '-target', 'arm64-apple-ios17.0', '-isysroot', str(IOS_SDK),
        '-I', str(stage / 'include'), '-I', str(stage / 'package'), '-O2', '-g0',
        '-Wall', '-Wextra', '-Werror', '-bundle', '-fvisibility=hidden',
        '-framework', 'CoreFoundation', '-framework', 'IOKit',
        str(stage / 'hal/T970AudioPlugIn.c'), '-o', str(executable),
    ], env=env)
    shutil.copyfile(INFO_PLIST, bundle / 'Info.plist')
    run(['codesign', '--force', '--sign', '-', '--pagesize', '4096',
         '--identifier', 'org.unixnu.t970.audio', str(bundle)], env=env)
    run(['codesign', '--verify', '--strict', str(bundle)], env=env)
    architecture = run(['lipo', '-archs', str(executable)], env=env).stdout.split()
    check(architecture == ['arm64'], 'HAL 架构异常')
    build = run(['vtool', '-show-build', str(executable)], env=env).stdout
    check('platform IOS' in build, 'HAL 平台标记异常')
    detail = run(['codesign', '--display', '--verbose=4', str(bundle)], env=env)
    codesign_text = detail.stdout + detail.stderr
    match = re.search(r'^CDHash=([0-9a-f]{40})$', codesign_text, re.M)
    check(match is not None, '缺少 HAL CDHash')
    symbols = run(['/usr/bin/nm', '-gU', str(executable)], env=env).stdout
    check('_T970Audio_Create' in symbols, '缺少 HAL 导出符号')
    undefined = run(['/usr/bin/nm', '-u', str(executable)], env=env).stdout
    for symbol in ('_IOConnectCallScalarMethod', '_thread_policy_set', '_dispatch_source_set_event_handler_f'):
        check(symbol in undefined, 'HAL 缺少调用 ' + symbol)
    compiler = run(['xcrun', 'clang', '--version'], env=env).stdout.splitlines()[0]
    return {
        'compiler': compiler,
        'target': 'arm64-apple-ios17.0',
        'scope': '完整 HAL bundle 编译、链接、签名与读回检查，内核源码只能由主机构建机编译',
        'bundle_executable_sha256': digest(executable),
        'cdhash': match[1],
        'architecture': architecture,
        'platform_ios': True,
        'codesign_strict': True,
        'compile_stderr': compile_result.stderr.strip(),
    }


def verify():
    env = dict(os.environ, DEVELOPER_DIR='/Library/Developer/CommandLineTools', PYTHONDONTWRITEBYTECODE='1')
    check(not RECEIPT.is_symlink(), '回执路径异常')
    inputs = input_receipts()
    with GUARD.open() as disk_lock:
        fcntl.flock(disk_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        quota = disk_preflight(env)
        check(not quota['blocked_by'] and quota['quotas']['mac']['allowed'], '磁盘独占预检未通过')
        with tempfile.TemporaryDirectory(dir=LOCAL / 'audio-module', prefix='verify-') as temporary:
            scratch = Path(temporary)
            stage = scratch / 'stage'
            (stage / 'package').mkdir(parents=True)
            (stage / 'hal').mkdir(parents=True)
            compile_dir = scratch / 'tmp'
            compile_dir.mkdir()
            compile_env = dict(env, TMPDIR=str(compile_dir), TEMP=str(compile_dir),
                               TMP=str(compile_dir), PYTHONDONTWRITEBYTECODE='1')
            for name in EXPECTED:
                shutil.copyfile(BASELINE / name, stage / name)
            for name in PATCH_NAMES:
                apply_patch(stage, PATCHES / name, compile_env)
            for name in EXPECTED:
                check((stage / name).read_bytes() == (CANDIDATE / name).read_bytes(), '补丁结果不一致 ' + name)
            check(not list(stage.rglob('*.rej')), '出现补丁拒绝文件')
            abi = compile_abi(stage, compile_env)
            hal = compile_hal(stage, compile_env)
            for name in ('instrument.py', 'verify.py', 'measure.py'):
                path = HERE / name
                compile(path.read_text(), str(path), 'exec')
            exercise = ROOT / 'scripts/elish-hil/audio.py'
            recompute = ROOT / 'sprints/20261215/audio-latency/recompute.py'
            compile(exercise.read_text(), str(exercise), 'exec')
            compile(recompute.read_text(), str(recompute), 'exec')
            result = {
                'schema': 'elish.audio.offline.v1',
                'module': '06 audio latency and diagnostics',
                'inputs': inputs,
                'quota': {
                    'peak_mib': 24,
                    'allowed': quota['quotas']['mac']['allowed'],
                },
                'abi': abi,
                'hal': hal,
                'kernel_compiled': False,
                'device_tested': False,
            }
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    return result, data


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result, data = verify()
    if args.write:
        RECEIPT.write_bytes(data)
    check(RECEIPT.is_file() and RECEIPT.read_bytes() == data, '离线回执与复算不一致')
    print('AUDIO OFFLINE VERIFY PASS', hashlib.sha256(data).hexdigest())
    print('ABI', json.dumps(result['abi']['sizes'], ensure_ascii=False))
    print('HAL', result['hal']['cdhash'], result['hal']['bundle_executable_sha256'])


if __name__ == '__main__':
    main()

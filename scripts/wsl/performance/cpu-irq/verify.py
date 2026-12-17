import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from instrument import DEFAULTS, DISPLAY, HEADER, MACHINE, PATCH_DIR, PROBE, ROOT, SCHED, VENUS, generate


LOCAL = ROOT / '.local'
HERE = Path(__file__).resolve().parent
RECEIPT = HERE / 'verified.json'
PERF = LOCAL / 'images/perf-k46'
RAM_BASE = LOCAL / 'gfx-work/ram-src/a'
RAM_PATCH = ROOT / 'scripts/wsl/patches/elish-managed-ram.patch'
ARM_BASE = LOCAL / 'elish-display/sprint-20261130/hil-run6b-venus-v1/armcpu/ArmCpu.base.cpp'
SPI = LOCAL / 'p2-work/bridge/patches/components/elish-venus-armcpu-spi.patch'
GUARD = ROOT / 'scripts/elish_disk.py'

EXPECTED_INPUTS = {
    SCHED: '7a8a87dd5ee0d04b4284a3c16765b063e0ea328d147722cbc035d9880cb84a8c',
    MACHINE: '251c881bca36738cce3ad576415a679fc10cca5d65f0ffa89938d8b5c48cb590',
    'ArmCpu.cpp': '738581c3c1de1372b345c47b33aac46c018d406038882499e9cea6e0c55b0a2f',
    DISPLAY: '7111d4f82145de2ae0e475689d9e7419869e32620e7337502960e49105e91f4d',
    VENUS: '9cceb58b948a1b1df8d90195914aa048fd79c70b41da8366101ccda34f38a523',
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run(args, cwd=HERE, env=None, timeout=60):
    return subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, check=True, timeout=timeout)


def source_receipts():
    for name, expected in EXPECTED_INPUTS.items():
        check(digest(DEFAULTS[name]) == expected, '本地快照摘要变化 ' + name)
    check(digest(ARM_BASE) == '39973f295743d701f23130a6b522e1cfbe7589a447576ffd7d9b1e78e77dbb8f', 'ArmCpu 原件摘要')
    check(digest(RAM_BASE / MACHINE) == '1eac39aa3e33494f767ecd0d06067477c8ddb5a5b9b4320f9435689dd7f1d796', '内存基线摘要')
    check(digest(RAM_PATCH) == 'f3bd06dca683133f476750634f99d6faae9e1650b5031eabe2dcd08fda1a7df7', '内存补丁摘要')
    check(digest(SPI) == '5107c01c3122b9389814d02e5ed4c877541b3caf5f585c6888b960935f57c6db', 'SPI 补丁摘要')
    return {name: digest(path) for name, path in DEFAULTS.items()}


def kernel_receipts(env):
    manifest = json.loads((PERF / 'perf-k46.manifest.json').read_bytes())
    xnu = json.loads((PERF / 'perf-k46.xnu.json').read_bytes())
    kernel = PERF / 'kernel.macho'
    kernel_hash = '767b7eb151e08861437e39a61e42a98fff54d9cb85e7881bf423f2309a0cf0b6'
    check(digest(kernel) == manifest['kernel_sha256'] == xnu['kernel_sha256'] == kernel_hash, '内核身份')
    check(xnu['xnu_commit'] == 'd8b80295118ef25ac3a784134bcf95cd8e88109f', 'XNU 提交')
    check(xnu['patches'][-1]['id'] == 'elish-managed-ram' and
          xnu['patches'][-1]['sha256'] == digest(RAM_PATCH), '目标补丁顺序')
    steps = ['build-arm-driver.py ArmCpu', 'build-gop-legacy-display.py', 'build-elish-venus.py',
             'build-xnu-4k-baseline.sh', 'emit_prelink.py']
    log = (PERF / 'perf-k46.build.log').read_text()
    positions = [log.index(step) for step in steps]
    check(positions == sorted(positions) and 'drivers/ArmCpu has local changes' in log, '目标构建顺序')
    symbols = run(['/usr/bin/nm', '-n', kernel], env=env).stdout.splitlines()
    names = ['_ml_set_decrementer', '__ZN6ArmCpu9interruptEv', '_rtclock_intr', '_thread_dispatch',
             '_proc_get_effective_thread_policy', '_elish_ramoops_log',
             '_native_legacy_display_late_probe', '_elish_cpufreq_start']
    addresses = {}
    for name in names:
        matches = [line for line in symbols if line.endswith(' ' + name)]
        check(len(matches) == 1, '目标符号数量异常 ' + name)
        addresses[name] = int(matches[0].split()[0], 16)

    def disassemble(name, count):
        result = run(['/opt/homebrew/bin/ipsw', '--no-color', 'macho', 'disass', '-q', '-j',
                      '-a', hex(addresses[name]), '-c', str(count), kernel], env=env)
        return json.loads(result.stdout)[f'sub_{addresses[name]:x}']

    def locate(rows, opcode):
        hit, = [row for row in rows if (row['raw'] & 0xffffffe0) == opcode]
        return hit['addr']

    writer = disassemble('_ml_set_decrementer', 15)
    handler = disassemble('__ZN6ArmCpu9interruptEv', 128)
    write = locate(writer, 0xd51be300)
    read = locate(handler, 0xd53be300)
    display = disassemble('_native_legacy_display_late_probe', 32)
    branch, = [row['addr'] for row in handler if row['op'] == 'cmp' and
               row['oprnds'][-1].get('imm') == 27]
    call, = [row['addr'] for row in handler if row['op'] == 'bl' and
             row['oprnds'][0]['imm'] % (1 << 64) == addresses['_rtclock_intr']]
    cpufreq_call, = [row['addr'] for row in display if row['op'] == 'bl' and
                     row['oprnds'][0]['imm'] % (1 << 64) == addresses['_elish_cpufreq_start']]
    check(branch < read < call and
          any((row['raw'] & 0xffffffe0) == 0xd538cc00 and row['addr'] < branch for row in handler),
          'PPI 27 分派或 CNTV_TVAL 写入位置变化')
    check(cpufreq_call > addresses['_native_legacy_display_late_probe'], '启动挂点未落入实时初始化路径')
    return dict(
        kernel_sha256=kernel_hash,
        xnu_commit=xnu['xnu_commit'],
        build_order=steps,
        symbols={key: hex(value) for key, value in addresses.items()},
        tval_write=hex(write),
        compare_27=hex(branch),
        tval_read=hex(read),
        call_rtclock=hex(call),
        cpufreq_call=hex(cpufreq_call),
        spi_patch_sha256=digest(SPI),
    )


def apply_patch(folder, patch, env):
    result = run(['/usr/bin/patch', '-f', '-F', '0', '-p1', '-i', str(patch)], cwd=folder, env=env)
    output = result.stdout + result.stderr
    check('fuzz' not in output.lower() and 'offset' not in output.lower(), '补丁定位偏移 ' + patch.name)


def compile_probe(scratch, env):
    source = scratch / 'compile_probe.c'
    source.write_text('''#include <stdint.h>
#include <stdio.h>
#include <mach/mach_time.h>
extern void absolutetime_to_nanoseconds(uint64_t, uint64_t *);
#define ELISH_CPU_IRQ_IMPLEMENTATION
#include "cpu_irq_probe.h"
int compile_probe_anchor(void) { return ci_active() ? 1 : 0; }
''')
    c_object = scratch / 'probe-c.o'
    cxx_object = scratch / 'probe-cxx.o'
    common = ['-O2', '-Wall', '-Wextra', '-Werror', '-I', str(HERE)]
    c_result = run(['/usr/bin/clang', '-target', 'arm64-apple-darwin', '-std=gnu17',
                    *common, '-c', source.name, '-o', c_object.name], cwd=scratch, env=env)
    cxx_result = run(['/usr/bin/clang++', '-target', 'arm64-apple-darwin', '-std=c++17',
                      *common, '-x', 'c++', '-c', source.name, '-o', cxx_object.name], cwd=scratch, env=env)
    check(c_result.returncode == cxx_result.returncode == 0, '独立头文件编译失败')
    claimed = {'_ci_before_set', '_ci_after_set', '_ci_ppi27', '_ci_dispatch',
               '_ci_idle_return', '_ci_arm', '_ci_finish'}
    symbols = {}
    for label, obj in (('c', c_object), ('cxx', cxx_object)):
        names = set()
        for line in run(['/usr/bin/nm', '-g', str(obj)], env=env).stdout.splitlines():
            fields = line.split()
            if len(fields) >= 3 and fields[1] in ('T', 't'):
                names.add(fields[2])
        missing = sorted(claimed - names)
        check(not missing, f'{label} 独立编译缺少符号: {missing}')
        symbols[label] = sorted(claimed & names)
    version = run(['/usr/bin/clang', '--version'], env=env).stdout.splitlines()[0]
    return dict(
        scope='独立头文件编译检查，未链接内核，也不能替代 XNU 统一构建',
        target='arm64-apple-darwin',
        compiler=version,
        c=dict(source_sha256=digest(source), object_sha256=digest(c_object), symbols=symbols['c']),
        cxx=dict(object_sha256=digest(cxx_object), symbols=symbols['cxx']),
    )


def trial(env, scratch, quota):
    sources = {name: path.read_text() for name, path in DEFAULTS.items()}
    outputs, patches = generate(sources)
    for name, data in patches.items():
        path = PATCH_DIR / name
        check(not path.is_symlink() and path.read_bytes() == data.encode(), '受控补丁与输入不符 ' + name)
    check((PATCH_DIR / 'xnu-cpu-irq.patch').is_file(), '缺少 XNU 补丁')
    check((PATCH_DIR / 'armcpu-cpu-irq.patch').is_file(), '缺少 ArmCpu 补丁')
    check((PATCH_DIR / 'display-worker.patch').is_file(), '缺少启动挂点补丁')
    check((PATCH_DIR / 'build-elish-venus.patch').is_file(), '缺少 Venus 构建挂点补丁')
    for name in ('instrument.py', 'verify.py', 'measure.py', 'exercise.py'):
        path = HERE / name
        compile(path.read_text(), str(path), 'exec')
    recompute = ROOT / 'sprints/20261215/cpu-irq-clock/recompute.py'
    compile(recompute.read_text(), str(recompute), 'exec')
    stage = scratch / 'stage'
    shutil.copytree(RAM_BASE / 'osfmk', stage / 'osfmk')
    apply_patch(stage, RAM_PATCH, env)
    check(digest(stage / MACHINE) == digest(DEFAULTS[MACHINE]), '内存补丁前序结果')
    (stage / SCHED).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEFAULTS[SCHED], stage / SCHED)
    apply_patch(stage, PATCH_DIR / 'xnu-cpu-irq.patch', env)
    check((stage / PROBE).read_bytes() == HEADER.read_bytes(), '安装的探针头文件不一致')
    for name in (SCHED, MACHINE):
        check((stage / name).read_text() == outputs[name], 'XNU 补丁结果不一致 ' + name)
    shutil.copyfile(ARM_BASE, stage / 'ArmCpu.cpp')
    apply_patch(stage, SPI, env)
    check(digest(stage / 'ArmCpu.cpp') == digest(DEFAULTS['ArmCpu.cpp']), 'SPI 前序结果')
    apply_patch(stage, PATCH_DIR / 'armcpu-cpu-irq.patch', env)
    check((stage / 'ArmCpu.cpp').read_text() == outputs['ArmCpu.cpp'], 'ArmCpu 补丁结果不一致')
    (stage / 'package').mkdir(exist_ok=True)
    shutil.copyfile(DEFAULTS[DISPLAY], stage / DISPLAY)
    apply_patch(stage, PATCH_DIR / 'display-worker.patch', env)
    check((stage / DISPLAY).read_text() == outputs[DISPLAY], '启动挂点补丁结果不一致')
    (stage / VENUS).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEFAULTS[VENUS], stage / VENUS)
    apply_patch(stage, PATCH_DIR / 'build-elish-venus.patch', env)
    check((stage / VENUS).read_text() == outputs[VENUS], 'Venus 构建挂点补丁结果不一致')
    compile((stage / VENUS).read_text(), str(stage / VENUS), 'exec')
    check(not list(stage.rglob('*.rej')), '出现补丁拒绝文件')
    compiled = compile_probe(scratch / 'compile', env)
    return dict(
        before={name: digest(path) for name, path in DEFAULTS.items()},
        outputs={name: hashlib.sha256(data.encode()).hexdigest() for name, data in outputs.items()},
        patches={name: digest(PATCH_DIR / name) for name in patches},
        quota=dict(profile='local', peak_mib=4, allowed=quota['quotas']['mac']['allowed']),
        compiled=compiled,
    )


def verify():
    env = dict(os.environ, DEVELOPER_DIR='/Library/Developer/CommandLineTools',
               PYTHONDONTWRITEBYTECODE='1')
    check(not RECEIPT.is_symlink(), '回执路径异常')
    sources = source_receipts()
    with GUARD.open() as disk_lock:
        fcntl.flock(disk_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        quota = json.loads(run([sys.executable, '-B', str(GUARD), '--dry-run', '--peak-mib', '4'],
                               env=env).stdout)
        check(not quota['blocked_by'] and quota['quotas']['mac']['allowed'], '磁盘独占预检未通过')
        with tempfile.TemporaryDirectory(dir=HERE, prefix='.verify-') as temporary:
            scratch = Path(temporary)
            compile_dir = scratch / 'compile'
            compile_dir.mkdir()
            compile_env = dict(env, TMPDIR=str(compile_dir), TEMP=str(compile_dir),
                               TMP=str(compile_dir), PYTHONDONTWRITEBYTECODE='1')
            result = dict(
                module='04 CPU-IRQ-CLOCK',
                sources=sources,
                perf_k46=kernel_receipts(compile_env),
                local_apply=trial(compile_env, scratch, quota),
                xnu_linked=False,
                device_tested=False,
            )
    data = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    return result, data


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result, data = verify()
    if args.write:
        RECEIPT.write_bytes(data)
    check(RECEIPT.read_bytes() == data, '离线回执与复算不一致')
    print('CPU IRQ 离线核验通过', hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    main()

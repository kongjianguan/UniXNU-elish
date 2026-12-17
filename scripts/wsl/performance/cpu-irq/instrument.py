import argparse
import difflib
import hashlib
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCAL = ROOT / '.local'
PATCH_DIR = HERE / 'patches'
HEADER = HERE / 'cpu_irq_probe.h'

SCHED = 'osfmk/kern/sched_prim.c'
MACHINE = 'osfmk/arm64/machine_routines.c'
PROBE = 'osfmk/kern/cpu_irq_probe.h'
ARM = 'ArmCpu.cpp'
DISPLAY = 'package/LegacyDisplayProbe.cpp'
VENUS = 'scripts/build-elish-venus.py'

DEFAULTS = {
    SCHED: LOCAL / 'elish-display/sprint-20261130/hil-run6d-venus-v1-fix/xnu-api' / SCHED,
    MACHINE: LOCAL / 'gfx-work/ram-src/b' / MACHINE,
    ARM: LOCAL / 'elish-display/sprint-20261130/hil-run6b-venus-v1/armcpu' / ARM,
    DISPLAY: LOCAL / 'gfx-work/perf-src' / DISPLAY,
    VENUS: LOCAL / 'p2-work/trial' / VENUS,
}


def replace(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError('源码定位失败 ' + anchor[:60])
    return text.replace(anchor, replacement)


def change(name, original, updated):
    if original == updated or not updated.endswith('\n'):
        raise ValueError('差异异常 ' + name)
    old = 'a/' + name if original else '/dev/null'
    return ''.join(difflib.unified_diff(original.splitlines(True), updated.splitlines(True), old, 'b/' + name))


def scheduler(text):
    anchor = 'bool sched_stats_active;'
    text = replace(text, anchor, anchor + '\n\n#define ELISH_CPU_IRQ_IMPLEMENTATION\n#include "cpu_irq_probe.h"')
    anchor = '\t\tlatency = processor->last_dispatch - self->last_made_runnable_time;'
    text = replace(text, anchor, anchor + '''
\t\tif (ci_active()) {
\t\t\tci_dispatch(processor->cpu_id, processor->last_dispatch,
\t\t\t    self->last_made_runnable_time, was_idle, latency,
\t\t\t    proc_get_effective_thread_policy(self, TASK_POLICY_QOS) ==
\t\t\t    THREAD_QOS_USER_INTERACTIVE);
\t\t}''')
    anchor = '\t\tmachine_track_platform_idle(FALSE);'
    text = replace(text, anchor, anchor + '\n\t\tci_idle_return(processor->cpu_id);')
    if not (text.index('was_idle = true;') < text.index('ci_dispatch(') and
            text.index('machine_idle();') < text.index('ci_idle_return(')):
        raise ValueError('空闲调度顺序变化')
    return text


def machine(text):
    anchor = '#include <kern/timer_queue.h>'
    text = replace(text, anchor, anchor + '\n#include <kern/cpu_irq_probe.h>')
    anchor = '\tif (cdp->cpu_set_decrementer_func) {'
    text = replace(text, anchor, '\tuint64_t ci_before = ci_before_set();\n' + anchor)
    anchor = '\t\t__builtin_arm_wsr64("CNTV_TVAL_EL0", (uint64_t)dec_value);\n\t}'
    return replace(text, anchor, anchor + '''
\tif (ci_before) {
\t\tci_after_set((unsigned)cdp->cpu_number, ci_before, !cdp->cpu_set_decrementer_func);
\t}''')


def armcpu(text):
    anchor = 'extern "C" void rtclock_intr (unsigned int);'
    text = replace(text, anchor, anchor + '\nextern "C" void ci_ppi27 (unsigned int);')
    anchor = '    if ((id & 0xffffff) == 27) {'
    return replace(text, anchor, anchor + '\n      ci_ppi27 (logicalId);')


def display(text):
    anchor = 'extern "C" void t970_sensors_start(void);'
    text = replace(text, anchor, anchor + '''
extern "C" bool ci_arm(void);
extern "C" bool ci_finish(void);

static void cpuIrqReport(void *, wait_result_t) {
    if (ci_arm()) {
        IOSleep(371000);
        unsigned attempt = 0;
        while (!ci_finish()) {
            if (++attempt == 500) {
                elish_ramoops_log("[ci-error] drain");
                break;
            }
            IOSleep(10);
        }
    } else {
        elish_ramoops_log("[ci-error] arm");
    }
    thread_terminate(current_thread());
}''')
    anchor = 'void native_legacy_display_late_probe(void) {'
    return replace(text, anchor, anchor + '''
    thread_t ciThread = nullptr;
    if (kernel_thread_start(cpuIrqReport, nullptr, &ciThread) == KERN_SUCCESS) {
        thread_deallocate(ciThread);
    } else {
        elish_ramoops_log("[ci-error] thread");
    }''')


def venus(text):
    anchor = '''subprocess.run([
    "patch", "--batch", "--fuzz=0", "-p1", "-i",
    DEVICE / "patches/components/elish-venus-armcpu-spi.patch",
], cwd=OUT, check=True)'''
    return replace(text, anchor, anchor + '''
subprocess.run([
    "patch", "--batch", "--fuzz=0", "--forward", "-p1", "-i",
    DEVICE / "patches/components/armcpu-cpu-irq.patch",
], cwd=OUT, check=True)''')


def generate(inputs):
    outputs = {
        PROBE: HEADER.read_text(),
        SCHED: scheduler(inputs[SCHED]),
        MACHINE: machine(inputs[MACHINE]),
        ARM: armcpu(inputs[ARM]),
        DISPLAY: display(inputs[DISPLAY]),
        VENUS: venus(inputs[VENUS]),
    }
    groups = {
        'xnu-cpu-irq.patch': (PROBE, SCHED, MACHINE),
        'armcpu-cpu-irq.patch': (ARM,),
        'display-worker.patch': (DISPLAY,),
        'build-elish-venus.patch': (VENUS,),
    }
    patches = {
        name: ''.join(change(entry, inputs.get(entry, ''), outputs[entry]) for entry in entries)
        for name, entries in groups.items()
    }
    return outputs, patches


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--sched', type=Path, default=DEFAULTS[SCHED])
    parser.add_argument('--machine', type=Path, default=DEFAULTS[MACHINE])
    parser.add_argument('--armcpu', type=Path, default=DEFAULTS[ARM])
    parser.add_argument('--display', type=Path, default=DEFAULTS[DISPLAY])
    parser.add_argument('--venus', type=Path, default=DEFAULTS[VENUS])
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    sources = {
        SCHED: args.sched.read_text(),
        MACHINE: args.machine.read_text(),
        ARM: args.armcpu.read_text(),
        DISPLAY: args.display.read_text(),
        VENUS: args.venus.read_text(),
    }
    _, patches = generate(sources)
    PATCH_DIR.mkdir(exist_ok=True)
    for name, data in patches.items():
        path = PATCH_DIR / name
        if path.is_symlink():
            raise ValueError('补丁路径异常 ' + str(path))
        if args.write:
            path.write_bytes(data.encode())
        if path.read_bytes() != data.encode():
            raise ValueError('补丁与输入不符 ' + name)
        print(name, hashlib.sha256(data.encode()).hexdigest())


if __name__ == '__main__':
    main()

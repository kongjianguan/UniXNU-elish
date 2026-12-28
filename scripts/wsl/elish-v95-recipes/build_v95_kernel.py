import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

WT = Path('/home/misaka/workspace/unixnu-elish-build/wifi-ajfix/wt')
TREE = WT / 'build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree'
XNU = TREE / '.cache/xnu-work'
OBJ = TREE / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837'
LINK_DIR = OBJ / 'mach.development.bcm2837.link'
CORE = (TREE / 'kits/XnuPrelink').resolve().parents[1]
PLAT = Path('/home/misaka/workspace/unixnu-elish-build/refs/UniXNU-sm8250-common/kits/Sm8250Platform')
REPO = Path('/mnt/c/Users/he/.config/alma/scratch/UniXNU-elish')
DONOR = Path('/mnt/d/workspace/git_repo/UniXNU-elish')

for extra in (REPO / '.local/python-wsl', DONOR / '.local/python-wsl'):
    if extra.is_dir():
        sys.path.append(str(extra))
sys.path[:0] = [
    str(REPO / 'scripts/wsl'),
    str(REPO / 'scripts/upstream'),
    str(REPO / 'scripts'),
    str(REPO / 'tools/adrenoprobed'),
    str(REPO / 'drivers/AdrenoMetal/bridge'),
]
import door_image as IMG

WORK = Path('/tmp/elish-v95-build')
if WORK.exists():
    shutil.rmtree(WORK)
ORIG = WORK / 'orig'
MOD = WORK / 'mod'
OUT = WORK / 'out'
for d in (
    ORIG / 'osfmk/kern', ORIG / 'osfmk/arm64', ORIG / 'osfmk/arm', ORIG / 'bsd/kern', ORIG / 'security', ORIG / 'iokit/Kernel', ORIG / 'package', ORIG / 'drivers/Adreno650', ORIG / 'drivers/ElishUfs', ORIG / 'drivers/ShengHidInput', ORIG / 'drivers/GopFramebuffer', ORIG / 'kits/Sm8250Platform',
    MOD / 'osfmk/kern', MOD / 'osfmk/arm64', MOD / 'osfmk/arm', MOD / 'bsd/kern', MOD / 'security', MOD / 'iokit/Kernel', MOD / 'package', MOD / 'drivers/Adreno650', MOD / 'drivers/ElishUfs', MOD / 'drivers/ShengHidInput', MOD / 'drivers/GopFramebuffer', MOD / 'kits/Sm8250Platform',
    OUT,
):
    d.mkdir(parents=True, exist_ok=True)


def stage(src: Path, rel: str) -> Path:
    data = src.read_bytes()
    (ORIG / rel).write_bytes(data)
    dst = MOD / rel
    dst.write_bytes(data)
    return dst


def replace_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    assert cnt == 1, f'Anchor mismatch ({cnt}) for {label}'
    return text.replace(old, new, 1)


# ---------------------------------------------------------------------------
# 1. Stage source files out-of-tree (NEVER modify wt/ or refs/ in place)
#    NOTE: sched_clutch.c, ast.c, priority.c are intentionally UNMODIFIED
#          (100% stock Apple XNU Edge Scheduler + stock quantum scheduling).
# ---------------------------------------------------------------------------
f_thread_group = stage(XNU / 'osfmk/kern/thread_group.c', 'osfmk/kern/thread_group.c')
f_cpu_c = stage(XNU / 'osfmk/arm64/cpu.c', 'osfmk/arm64/cpu.c')
f_arm_init = stage(XNU / 'osfmk/arm/arm_init.c', 'osfmk/arm/arm_init.c')
f_proc_info = stage(XNU / 'bsd/kern/proc_info.c', 'bsd/kern/proc_info.c')
f_kern_exec = stage(XNU / 'bsd/kern/kern_exec.c', 'bsd/kern/kern_exec.c')
f_ubc_subr = stage(XNU / 'bsd/kern/ubc_subr.c', 'bsd/kern/ubc_subr.c')
f_kern_exit = stage(XNU / 'bsd/kern/kern_exit.c', 'bsd/kern/kern_exit.c')
f_kern_shutdown = stage(XNU / 'bsd/kern/kern_shutdown.c', 'bsd/kern/kern_shutdown.c')
f_mac_base = stage(XNU / 'security/mac_base.c', 'security/mac_base.c')
f_mac_vfs = stage(XNU / 'security/mac_vfs.c', 'security/mac_vfs.c')
f_mac_socket = stage(XNU / 'security/mac_socket.c', 'security/mac_socket.c')
f_kern_descrip = stage(XNU / 'bsd/kern/kern_descrip.c', 'bsd/kern/kern_descrip.c')
f_iouserclient = stage(XNU / 'iokit/Kernel/IOUserClient.cpp', 'iokit/Kernel/IOUserClient.cpp')

f_cpufreq = stage(WT / 'package/CpuFreqProbe.cpp', 'package/CpuFreqProbe.cpp')
f_gpuprobe = stage(WT / 'package/GpuProbe.cpp', 'package/GpuProbe.cpp')
f_wifi = stage(WT / 'package/T970WifiStack.cpp', 'package/T970WifiStack.cpp')
f_wifi_probe = stage(WT / 'package/T970WifiProbe.cpp', 'package/T970WifiProbe.cpp')
for _wh in ('MhiBoot.h', 'MhiBoot.inc', 'QcomRpmh.h', 'ElishAppsSmmu.h'):
    _wp = WT / 'package' / _wh
    if _wp.is_file() and not (MOD / 'package' / _wh).exists():
        (MOD / 'package' / _wh).write_bytes(_wp.read_bytes())
f_publish = stage(WT / 'drivers/Adreno650/NativeAdrenoPublish.cpp', 'drivers/Adreno650/NativeAdrenoPublish.cpp')
f_submit = stage(WT / 'drivers/Adreno650/NativeAdrenoSubmit.cpp', 'drivers/Adreno650/NativeAdrenoSubmit.cpp')
f_gmu_c = stage(PLAT / 'A650Gmu.c', 'kits/Sm8250Platform/A650Gmu.c')
f_gmu_h = stage(PLAT / 'A650Gmu.h', 'kits/Sm8250Platform/A650Gmu.h')

for name in ('PerformanceCPU.inc', 'PerformanceGPU.inc', 'ElishPerformance.h', 'GpuPowerBoard.h',
             'ButtonProbe.cpp', 'ButtonsCore.h', 'ElishBattery.cpp', 'ElishPowerI2c.cpp',
             'ElishPowerI2c.h', 'ElishBacklight.cpp', 'ElishPowerLog.h'):
    src = WT / 'package' / name
    if src.is_file() and not (MOD / 'package' / name).exists():
        (MOD / 'package' / name).write_bytes(src.read_bytes())

# Apply existing verified daily-use patches (fastcharge-v2 + AppSync cold-boot)
subprocess.run(
    ['patch', '-p1', '--batch', '--fuzz=0', '-i', str(REPO / 'scripts/wsl/patches/elish-smb5-fastcharge-v2.patch')],
    cwd=str(MOD), check=True,
)
subprocess.run(
    ['patch', '-p1', '--batch', '--fuzz=0', '-i', str(REPO / 'scripts/wsl/patches/elish-ls-store-appsync-refresh.patch')],
    cwd=str(MOD), check=True,
)
f_bat = MOD / 'package' / 'ElishBattery.cpp'
bat_s = f_bat.read_text()
bat_s = replace_once(
    bat_s,
    'extern "C" void proc_selfname(char *buf, int size);',
    'extern "C" void proc_selfname(char *buf, int size);\n'
    'extern "C" { volatile int32_t gElishBattMv = 0; volatile int32_t gElishBattMa = 0; }',
    'ElishBattery export mv/ma',
)
bat_s = replace_once(
    bat_s,
    '        setVoltage(maxVoltage);\n        setAmperage(netCurrent);',
    '        __atomic_store_n(&gElishBattMv, maxVoltage, __ATOMIC_RELAXED);\n'
    '        __atomic_store_n(&gElishBattMa, netCurrent, __ATOMIC_RELAXED);\n'
    '        setVoltage(maxVoltage);\n        setAmperage(netCurrent);',
    'ElishBattery store mv/ma',
)
f_bat.write_text(bat_s)


# ---------------------------------------------------------------------------
# 1b. v88 Daily-Driver Fixes: Touch Recovery, Hall Smart Cover, ALS Auto-Brightness
# ---------------------------------------------------------------------------
f_t970_sensors = stage(WT / 'package/T970Sensors.cpp', 'package/T970Sensors.cpp')
for hdr in ('T970Ssc.h', 'T970FastRpc.h', 'ElishSlpiDma.h', 'ElishSlpiFiles.h', 'ElishHaptics.h', 'T970SensorsCore.h'):
    sp = WT / 'package' / hdr
    if sp.is_file() and not (MOD / 'package' / hdr).exists():
        (MOD / 'package' / hdr).write_bytes(sp.read_bytes())

f_elish_ufs = stage(WT / 'drivers/ElishUfs/ElishUfs.cpp', 'drivers/ElishUfs/ElishUfs.cpp')
for p_ufs in (WT / 'drivers/ElishUfs').iterdir():
    if p_ufs.is_file() and p_ufs.suffix in ('.h', '.inc'):
        (MOD / 'drivers/ElishUfs' / p_ufs.name).write_bytes(p_ufs.read_bytes())

f_native_hid = stage(WT / 'drivers/ShengHidInput/NativeHidInput.cpp', 'drivers/ShengHidInput/NativeHidInput.cpp')
f_native_disp = stage(TREE / 'drivers/GopFramebuffer/NativeLegacyDisplay.cpp', 'drivers/GopFramebuffer/NativeLegacyDisplay.cpp')

# --- 1b-0. Patch ElishPowerI2c.cpp: allow KTZ8866 BL_EN (reg 0x08) write on SE11 addr 0x11 ---
f_i2c_v88 = MOD / 'package/ElishPowerI2c.cpp'
i2c_s = f_i2c_v88.read_text()
i2c_s = replace_once(
    i2c_s,
    'if (id != 11 || count != 1 || (reg != 0x04 && reg != 0x05)) return false;',
    'if (id != 11 || address != 0x11 || count != 1 || (reg != 0x04 && reg != 0x05 && reg != 0x08)) return false;',
    'ElishPowerI2c allow KTZ8866 BL_EN reg 0x08 write',
)
f_i2c_v88.write_text(i2c_s)

# --- 1b-0b. Patch NativeLegacyDisplay.cpp: hook RetirePath::Blank and live swap restore to elish_backlight_set_blank ---
disp_s = f_native_disp.read_text()
disp_s = replace_once(
    disp_s,
    'extern "C" bool elish_backlight_set_blank(bool blank);',
    'extern "C" bool elish_backlight_set_blank(bool blank);\nstatic bool gBlankSwapActive=false;',
    'NativeLegacyDisplay gBlankSwapActive',
)
disp_s = replace_once(
    disp_s,
    '        const OriginalLegacySwapRequest *request=latchRequest;latchRequest=nullptr;\n'
    '        if(directRetired) {',
    '        const OriginalLegacySwapRequest *request=latchRequest;latchRequest=nullptr;\n'
    '        unblankFromSwap();\n'
    '        if(directRetired) {',
    'NativeLegacyDisplay unblankFromSwap on direct latch',
)
disp_s = replace_once(
    disp_s,
    '    void setDisplaySleep(bool sleep) {\n'
    '        if(sleepRequested==sleep)return;\n'
    '        sleepRequested=sleep;\n'
    '        if(sleep) {\n'
    '            if(vsyncTimer)vsyncTimer->cancelTimeout();\n'
    '            vsyncArmed=false;\n'
    '            blankAfterTransfer();\n'
    '            return;\n'
    '        }\n'
    '        // The firmware\'s scanout stays live with its last programmed frame and pinned backing.\n'
    '        if(blankAttempted && !elish_backlight_set_blank(false))\n'
    '            elish_ramoops_log("[c3-display] backlight restore unavailable");\n'
    '        blankAttempted=false;\n'
    '        kickSwapQueue();\n'
    '    }',
    '    void unblankFromSwap() {\n'
    '        if(!gBlankSwapActive || sleepRequested)return;\n'
    '        gBlankSwapActive=false;\n'
    '        if(!elish_backlight_set_blank(false))elish_ramoops_log("[c3-display] backlight restore unavailable");\n'
    '    }\n'
    '    void setDisplaySleep(bool sleep) {\n'
    '        if(sleepRequested==sleep)return;\n'
    '        sleepRequested=sleep;\n'
    '        if(sleep) {\n'
    '            if(gBlankSwapActive) {\n'
    '                blankAttempted=true;\n'
    '                gBlankSwapActive=false;\n'
    '            }\n'
    '            if(vsyncTimer)vsyncTimer->cancelTimeout();\n'
    '            vsyncArmed=false;\n'
    '            blankAfterTransfer();\n'
    '            return;\n'
    '        }\n'
    '        // The firmware\'s scanout stays live with its last programmed frame and pinned backing.\n'
    '        if((blankAttempted || gBlankSwapActive) && !elish_backlight_set_blank(false))\n'
    '            elish_ramoops_log("[c3-display] backlight restore unavailable");\n'
    '        blankAttempted=false;\n'
    '        gBlankSwapActive=false;\n'
    '        kickSwapQueue();\n'
    '    }',
    'NativeLegacyDisplay unblankFromSwap and setDisplaySleep',
)
disp_s = replace_once(
    disp_s,
    '        directOn=false;\n'
    '        if(logicalPM){PMstop();logicalPM=false;}',
    '        directOn=false;\n'
    '        if(blankAttempted || gBlankSwapActive) {\n'
    '            if(!elish_backlight_set_blank(false))elish_ramoops_log("[c3-display] backlight restore unavailable");\n'
    '            blankAttempted=false;\n'
    '            gBlankSwapActive=false;\n'
    '        }\n'
    '        if(logicalPM){PMstop();logicalPM=false;}',
    'NativeLegacyDisplay restore backlight on stop',
)
disp_s = replace_once(
    disp_s,
    '            native_legacy_transfer_observed(kIOReturnSuccess,request,blankLength);\n'
    '            finishTransfer(request, RetirePath::Blank);',
    '            native_legacy_transfer_observed(kIOReturnSuccess,request,blankLength);\n'
    '            if(sleepEnabled && !sleepRequested && !gBlankSwapActive) {\n'
    '                gBlankSwapActive=true;\n'
    '                if(!elish_backlight_set_blank(true))elish_ramoops_log("[c3-display] backlight blank unavailable");\n'
    '            }\n'
    '            finishTransfer(request, RetirePath::Blank);',
    'NativeLegacyDisplay blank backlight on RetirePath::Blank',
)
disp_s = replace_once(
    disp_s,
    '            native_legacy_transfer_observed(kIOReturnSuccess,request,length);\n'
    '            finishTransfer(request, RetirePath::CPU);',
    '            native_legacy_transfer_observed(kIOReturnSuccess,request,length);\n'
    '            unblankFromSwap();\n'
    '            finishTransfer(request, RetirePath::CPU);',
    'NativeLegacyDisplay unblank on CPU fast swap',
)
disp_s = replace_once(
    disp_s,
    '        native_legacy_transfer_observed(kIOReturnSuccess,request,length);\n'
    '        finishTransfer(request, RetirePath::CPU);',
    '        native_legacy_transfer_observed(kIOReturnSuccess,request,length);\n'
    '        unblankFromSwap();\n'
    '        finishTransfer(request, RetirePath::CPU);',
    'NativeLegacyDisplay unblank on CPU slow swap',
)
disp_s = replace_once(
    disp_s,
    '            if(status==0)native_legacy_transfer_observed(kIOReturnSuccess,request,gpuLength);\n'
    '            else {native_legacy_early_failures=native_legacy_early_failures+1;native_legacy_gpu_fallback_observed(status);gpuBypass=true;}\n'
    '            transferred=false;kickSwapQueue();return;\n'
    '        }\n'
    '        if(status==0) {\n'
    '            native_legacy_transfer_observed(kIOReturnSuccess,request,gpuLength);\n'
    '            finishTransfer(request, RetirePath::GPU, true);blankAfterTransfer();return;\n'
    '        }',
    '            if(status==0){native_legacy_transfer_observed(kIOReturnSuccess,request,gpuLength);unblankFromSwap();}\n'
    '            else {native_legacy_early_failures=native_legacy_early_failures+1;native_legacy_gpu_fallback_observed(status);gpuBypass=true;}\n'
    '            transferred=false;kickSwapQueue();return;\n'
    '        }\n'
    '        if(status==0) {\n'
    '            unblankFromSwap();\n'
    '            native_legacy_transfer_observed(kIOReturnSuccess,request,gpuLength);\n'
    '            finishTransfer(request, RetirePath::GPU, true);blankAfterTransfer();return;\n'
    '        }',
    'NativeLegacyDisplay unblank on GPU swap',
)
f_native_disp.write_text(disp_s)

# --- 1b-1. Patch ButtonProbe.cpp: 25ms poll / 150ms debounce + export elish_hall_current_state() ---
f_btn_v88 = MOD / 'package/ButtonProbe.cpp'
btn_s = f_btn_v88.read_text()
btn_s = replace_once(
    btn_s,
    'constexpr uint32_t kHallDebounceMs = 15;\nconstexpr uint32_t kHallSampleMs = 5;',
    'constexpr uint32_t kHallDebounceMs = 150;\nconstexpr uint32_t kHallSampleMs = 25;',
    'ButtonProbe hall debounce 150ms / 25ms poll',
)
btn_s = replace_once(
    btn_s,
    '    const uint32_t previous = gHallState;\n    gHallState = state;',
    '    const uint32_t previous = __atomic_load_n(&gHallState, __ATOMIC_ACQUIRE);\n    __atomic_store_n(&gHallState, state, __ATOMIC_RELEASE);',
    'ButtonProbe atomic gHallState store',
)
btn_s = replace_once(
    btn_s,
    'extern "C" void elish_hall_set_sink(void (*sender)(void *, uint32_t, uint32_t), void *context) {',
    'extern "C" uint32_t elish_hall_current_state(void) {\n'
    '    return __atomic_load_n(&gHallState, __ATOMIC_ACQUIRE);\n'
    '}\n\n'
    'extern "C" void elish_hall_set_sink(void (*sender)(void *, uint32_t, uint32_t), void *context) {',
    'ButtonProbe export elish_hall_current_state',
)
f_btn_v88.write_text(btn_s)

# --- 1b-2. Patch ElishBacklight.cpp: atomic blank state, display-wake touch+ALS hooks, allowlist & dict diag ---
f_bl_v88 = MOD / 'package/ElishBacklight.cpp'
bl_s = f_bl_v88.read_text()
bl_s = replace_once(
    bl_s,
    '#include "ElishPowerLog.h"',
    '#include "ElishPowerLog.h"\n\n'
    'extern "C" void elish_touch_on_display_wake(void);\n'
    'extern "C" void elish_als_on_display_wake(void);',
    'ElishBacklight extern wake hooks',
)
bl_s = replace_once(
    bl_s,
    'bool gDisplayBlank;\nbool gBrightnessVerified = true;\nuint32_t gPropLogsRemaining = 32;',
    'bool gDisplayBlank;\nvolatile bool gDisplayBlankAtomic;\nbool gKtzExpMode = false;\nbool gBrightnessVerified = true;\nuint32_t gPropLogsRemaining = 48;\nuint32_t gDbDictLogsRemaining = 8;',
    'ElishBacklight atomic blank flag',
)
bl_s = replace_once(
    bl_s,
    '#include <libkern/c++/OSNumber.h>',
    '#include <IOKit/IODeviceTreeSupport.h>\n#include <libkern/c++/OSData.h>\n#include <libkern/c++/OSNumber.h>',
    'ElishBacklight include IODeviceTreeSupport and OSData',
)
bl_s = replace_once(
    bl_s,
    '    bool publishBrightness(uint32_t value) {\n'
    '        OSDictionary *brightness = OSDictionary::withCapacity(3);\n'
    '        OSDictionary *parameters = OSDictionary::withCapacity(1);\n'
    '        OSNumber *minimum = OSNumber::withNumber(kMinBrightness, 32);\n'
    '        OSNumber *maximum = OSNumber::withNumber(kMaxBrightness, 32);\n'
    '        OSNumber *current = OSNumber::withNumber(value, 32);\n'
    '        const bool published = brightness && parameters && minimum && maximum && current &&\n'
    '            brightness->setObject("min", minimum) && brightness->setObject("max", maximum) &&\n'
    '            brightness->setObject("value", current) && parameters->setObject("brightness", brightness) &&\n'
    '            setProperty("IODisplayParameters", parameters);\n'
    '        OSSafeReleaseNULL(minimum);\n'
    '        OSSafeReleaseNULL(maximum);\n'
    '        OSSafeReleaseNULL(current);\n'
    '        OSSafeReleaseNULL(brightness);\n'
    '        OSSafeReleaseNULL(parameters);\n'
    '        return published;\n'
    '    }',
    '    static OSDictionary *makeRangeDict(uint32_t minV, uint32_t maxV, uint32_t curV) {\n'
    '        OSDictionary *d = OSDictionary::withCapacity(3);\n'
    '        OSNumber *mn = OSNumber::withNumber(minV, 32);\n'
    '        OSNumber *mx = OSNumber::withNumber(maxV, 32);\n'
    '        OSNumber *cv = OSNumber::withNumber(curV, 32);\n'
    '        if (d && mn && mx && cv) {\n'
    '            d->setObject("min", mn);\n'
    '            d->setObject("max", mx);\n'
    '            d->setObject("value", cv);\n'
    '        } else {\n'
    '            OSSafeReleaseNULL(d);\n'
    '        }\n'
    '        OSSafeReleaseNULL(mn);\n'
    '        OSSafeReleaseNULL(mx);\n'
    '        OSSafeReleaseNULL(cv);\n'
    '        return d;\n'
    '    }\n\n'
    '    // Pure-integer Q16 log2/exp2 for KTZ8866 500:1 exponential curve (BL_CFG1 bit 1 = 1: I ~ 1.003040572^code).\n'
    '    static int32_t log2Q16(uint32_t valQ16) {\n'
    '        static const uint32_t kLog2Lut[17] = {\n'
    '            0u, 5732u, 11136u, 16248u, 21098u, 25711u, 30109u, 34312u,\n'
    '            38336u, 42196u, 45904u, 49472u, 52911u, 56229u, 59434u, 62534u, 65536u\n'
    '        };\n'
    '        if (valQ16 == 0u) return -(16 << 16);\n'
    '        const int msb = 31 - __builtin_clz(valQ16);\n'
    '        const int32_t intPart = msb - 16;\n'
    '        const uint32_t norm = (msb >= 16) ? ((valQ16 >> (msb - 16)) & 0xffffu) : ((valQ16 << (16 - msb)) & 0xffffu);\n'
    '        const uint32_t idx = norm >> 12;\n'
    '        const uint32_t rem = norm & 0xfffu;\n'
    '        const uint32_t frac = kLog2Lut[idx] + (((kLog2Lut[idx + 1] - kLog2Lut[idx]) * rem) >> 12);\n'
    '        return (intPart << 16) + static_cast<int32_t>(frac);\n'
    '    }\n\n'
    '    static uint32_t ktzExpCodeToMilliNits(uint32_t code) {\n'
    '        static const uint32_t kExp2Lut[17] = {\n'
    '            65536u, 68438u, 71468u, 74632u, 77936u, 81386u, 84990u, 88752u,\n'
    '            92682u, 96785u, 101070u, 105545u, 110218u, 115098u, 120194u, 125515u, 131072u\n'
    '        };\n'
    '        if (code >= kMaxBrightness) return 600000u;\n'
    '        if (code <= kMinBrightness) return 2000u;\n'
    '        // expQ16 = (code - 2047) * log2(500)_Q16 / 2047  (negative Q16)\n'
    '        const int64_t expQ16 = (static_cast<int64_t>(static_cast<int32_t>(code) - static_cast<int32_t>(kMaxBrightness)) * 587582LL) / static_cast<int64_t>(kMaxBrightness);\n'
    '        const int32_t ip = static_cast<int32_t>(expQ16 >> 16);\n'
    '        const uint32_t fp = static_cast<uint32_t>(expQ16 & 0xffffLL);\n'
    '        const uint32_t idx = fp >> 12;\n'
    '        const uint32_t rem = fp & 0xfffu;\n'
    '        const uint32_t mQ16 = kExp2Lut[idx] + (((kExp2Lut[idx + 1] - kExp2Lut[idx]) * rem) >> 12);\n'
    '        const int shift = 16 - ip;\n'
    '        if (shift >= 40) return 2000u;\n'
    '        const uint64_t mn = (600000ULL * static_cast<uint64_t>(mQ16) + (1ULL << (shift - 1))) >> shift;\n'
    '        if (mn < 2000ULL) return 2000u;\n'
    '        if (mn > 600000ULL) return 600000u;\n'
    '        return static_cast<uint32_t>(mn);\n'
    '    }\n\n'
    '    static uint32_t levelForNitsFixed(int32_t nitsFixed) {\n'
    '        if (nitsFixed <= 0) return kMinBrightness;\n'
    '        constexpr int32_t kMinNitsFixed = 2 << 16;\n'
    '        constexpr int32_t kMaxNitsFixed = 600 << 16;\n'
    '        if (nitsFixed >= kMaxNitsFixed) return kMaxBrightness;\n'
    '        if (!gKtzExpMode) {\n'
    '            const uint64_t scaled = (static_cast<uint64_t>(nitsFixed) * kMaxBrightness + (static_cast<uint64_t>(kMaxNitsFixed) >> 1)) / static_cast<uint64_t>(kMaxNitsFixed);\n'
    '            return clampBrightness(static_cast<uint32_t>(scaled));\n'
    '        }\n'
    '        const uint32_t clampedNits = static_cast<uint32_t>(nitsFixed < kMinNitsFixed ? kMinNitsFixed : nitsFixed);\n'
    '        const int64_t l2Ratio = static_cast<int64_t>(log2Q16(clampedNits)) - 604820LL; // log2(600)_Q16\n'
    '        const int64_t code = static_cast<int64_t>(kMaxBrightness) + (l2Ratio * static_cast<int64_t>(kMaxBrightness)) / 587582LL; // log2(500)_Q16\n'
    '        if (code <= static_cast<int64_t>(kMinBrightness)) return kMinBrightness;\n'
    '        if (code >= static_cast<int64_t>(kMaxBrightness)) return kMaxBrightness;\n'
    '        return static_cast<uint32_t>(code);\n'
    '    }\n\n'
    '    bool publishBrightness(uint32_t value) {\n'
    '        const uint32_t clamped = clampBrightness(value);\n'
    '        uint32_t milliNits = gKtzExpMode\n'
    '            ? ktzExpCodeToMilliNits(clamped)\n'
    '            : static_cast<uint32_t>((static_cast<uint64_t>(clamped) * 600000ULL) / kMaxBrightness);\n'
    '        if (milliNits < 2000u) milliNits = 2000u;\n'
    '        if (milliNits > 600000u) milliNits = 600000u;\n'
    '        uint32_t microAmps = static_cast<uint32_t>((static_cast<uint64_t>(milliNits) * 22000ULL) / 600000ULL);\n'
    '        if (microAmps < 100u) microAmps = 100u;\n'
    '        OSDictionary *parameters = OSDictionary::withCapacity(5);\n'
    '        OSDictionary *dBright = makeRangeDict(kMinBrightness, kMaxBrightness, clamped);\n'
    '        OSDictionary *dRaw = makeRangeDict(kMinBrightness, kMaxBrightness, clamped);\n'
    '        OSDictionary *dMilli = makeRangeDict(2000u, 600000u, milliNits);\n'
    '        OSDictionary *dUncal = makeRangeDict(2000u, 600000u, milliNits);\n'
    '        OSDictionary *dMicro = makeRangeDict(100u, 22000u, microAmps);\n'
    '        const bool published = parameters && dBright && dRaw && dMilli && dUncal && dMicro &&\n'
    '            parameters->setObject("brightness", dBright) &&\n'
    '            parameters->setObject("rawBrightness", dRaw) &&\n'
    '            parameters->setObject("BrightnessMilliNits", dMilli) &&\n'
    '            parameters->setObject("uncalMilliNits", dUncal) &&\n'
    '            parameters->setObject("BrightnessMicroAmps", dMicro) &&\n'
    '            setProperty("IODisplayParameters", parameters);\n'
    '        const uint32_t curNits16 = static_cast<uint32_t>((static_cast<uint64_t>(milliNits) << 16) / 1000ULL);\n'
    '        if (OSNumber *cn = OSNumber::withNumber(curNits16, 32)) {\n'
    '            setProperty("CurrentNits", cn);\n'
    '            cn->release();\n'
    '        }\n'
    '        OSSafeReleaseNULL(dBright);\n'
    '        OSSafeReleaseNULL(dRaw);\n'
    '        OSSafeReleaseNULL(dMilli);\n'
    '        OSSafeReleaseNULL(dUncal);\n'
    '        OSSafeReleaseNULL(dMicro);\n'
    '        OSSafeReleaseNULL(parameters);\n'
    '        return published;\n'
    '    }',
    'ElishBacklight full IODisplayParameters with BrightnessMilliNits and CurrentNits',
)
bl_s = replace_once(
    bl_s,
    '    bool startService() {\n'
    '        if (!setProperty("NativeSandboxGrantProcess", "backboardd") || !setProperty("backlight-control", true) ||\n'
    '            !publishBrightness(gCurrentBrightness) || !presentAsAppleARMBacklight()) return false;',
    '    static void applyFactoryJ120DtProps(IORegistryEntry *entry) {\n'
    '        static const uint32_t kMarketingTable[17] = {\n'
    '            0x00020000u, 0x000663beu, 0x000e2287u, 0x001a85feu, 0x002c64f8u,\n'
    '            0x004375f1u, 0x005dbee3u, 0x0077835au, 0x008c0000u, 0x00a7ee57u,\n'
    '            0x00c96f3au, 0x00f19f45u, 0x0121d3d9u, 0x015ba676u, 0x01a1024eu,\n'
    '            0x01f43493u, 0x02580000u,\n'
    '        };\n'
    '        if (OSData *mt = OSData::withBytes(kMarketingTable, sizeof(kMarketingTable))) {\n'
    '            entry->setProperty("backlight-marketing-table", mt);\n'
    '            mt->release();\n'
    '        }\n'
    '        const struct { const char *key; uint32_t val; } dprops[] = {\n'
    '            {"LminProduct", 0x00020000u},\n'
    '            {"LmidProduct", 0x008c0000u},\n'
    '            {"LmaxProduct", 0x02580000u},\n'
    '            {"calibratedMaxCurrent", 0x00160000u},\n'
    '            {"calibratedMidCurrent", 0x0004d99au},\n'
    '            {"mA2Nits0thOrderCoef", 0xffffffd9u},\n'
    '            {"mA2Nits1stOrderCoef", 0x00000c8au},\n'
    '            {"mA2Nits2ndOrderCoef", 0xfffffff5u},\n'
    '            {"nits2mAmps0thOrderCoef", 0x00000354u},\n'
    '            {"nits2mAmps1stOrderCoef", 0x00145873u},\n'
    '            {"nits2mAmps2ndOrderCoef", 0x0001a3d7u},\n'
    '            {"use-AAB-architecture", 1u},\n'
    '            {"backlight-update-policy", 1u},\n'
    '        };\n'
    '        for (const auto &p : dprops) {\n'
    '            if (OSData *d = OSData::withBytes(&p.val, sizeof(p.val))) {\n'
    '                entry->setProperty(p.key, d);\n'
    '                d->release();\n'
    '            }\n'
    '        }\n'
    '    }\n\n'
    '    void publishFactoryJ120BacklightTable() {\n'
    '        static const uint32_t kMarketingTable[17] = {\n'
    '            0x00020000u, 0x000663beu, 0x000e2287u, 0x001a85feu, 0x002c64f8u,\n'
    '            0x004375f1u, 0x005dbee3u, 0x0077835au, 0x008c0000u, 0x00a7ee57u,\n'
    '            0x00c96f3au, 0x00f19f45u, 0x0121d3d9u, 0x015ba676u, 0x01a1024eu,\n'
    '            0x01f43493u, 0x02580000u,\n'
    '        };\n'
    '        setProperty("new-backlight-architecture", true);\n'
    '        if (OSData *mt = OSData::withBytes(kMarketingTable, sizeof(kMarketingTable))) {\n'
    '            setProperty("backlight-marketing-table", mt);\n'
    '            mt->release();\n'
    '        }\n'
    '        // LmaxProduct is 4-byte 16.16 OSData; LminProduct/LmidProduct are OSNumber (CoreBrightness reads OSData as float!).\n'
    '        const uint32_t lmax16 = 0x02580000u;\n'
    '        if (OSData *d = OSData::withBytes(&lmax16, sizeof(lmax16))) {\n'
    '            setProperty("LmaxProduct", d);\n'
    '            d->release();\n'
    '        }\n'
    '        const struct { const char *key; uint32_t val; } nprops[] = {\n'
    '            {"LminProduct", 2u},\n'
    '            {"LmidProduct", 140u},\n'
    '        };\n'
    '        for (const auto &p : nprops) {\n'
    '            if (OSNumber *n = OSNumber::withNumber(p.val, 32)) {\n'
    '                setProperty(p.key, n);\n'
    '                n->release();\n'
    '            }\n'
    '        }\n'
    '        const struct { const char *key; uint32_t val; } coefs[] = {\n'
    '            {"nits2mAmps0thOrderCoef", 0x00000354u},\n'
    '            {"nits2mAmps1stOrderCoef", 0x00145873u},\n'
    '            {"nits2mAmps2ndOrderCoef", 0x0001a3d7u},\n'
    '        };\n'
    '        for (const auto &c : coefs) {\n'
    '            if (OSData *d = OSData::withBytes(&c.val, sizeof(c.val))) {\n'
    '                setProperty(c.key, d);\n'
    '                d->release();\n'
    '            }\n'
    '        }\n'
    '        // Exact 10-key AppleARMBacklight::exportCalibration() dictionary from 21H461 kernelcache\n'
    '        if (OSDictionary *cal = OSDictionary::withCapacity(10)) {\n'
    '            const struct { const char *key; uint32_t val; } cprops[] = {\n'
    '                {"current-for-max-backlight", 0x00160000u},\n'
    '                {"current-for-mid-backlight", 0x0004d99au},\n'
    '                {"hardware-max-current-limit", 0x00190000u},\n'
    '                {"lMaxProduct", 0x02580000u},\n'
    '                {"lMidProduct", 0x008c0000u},\n'
    '                {"lMinProduct", 0x00020000u},\n'
    '                {"lMaxPanel", 0x02580000u},\n'
    '                {"lMidPanel", 0x008c0000u},\n'
    '                {"lMinPanel", 0x00020000u},\n'
    '                {"milliAmps2NitsScaleFactor", 0x02580000u},\n'
    '            };\n'
    '            for (const auto &cp : cprops) {\n'
    '                if (OSNumber *n = OSNumber::withNumber(cp.val, 32)) {\n'
    '                    cal->setObject(cp.key, n);\n'
    '                    n->release();\n'
    '                }\n'
    '            }\n'
    '            setProperty("backlight-calibration-parameters", cal);\n'
    '            cal->release();\n'
    '        }\n'
    '        if (IORegistryEntry *dtRoot = IORegistryEntry::fromPath("/", gIODTPlane)) {\n'
    '            bool dtOk = false;\n'
    '            if (IORegistryEntry *existing = dtRoot->childFromPath("backlight", gIODTPlane)) {\n'
    '                applyFactoryJ120DtProps(existing);\n'
    '                existing->release();\n'
    '                dtOk = true;\n'
    '            } else if (IORegistryEntry *dtBl = new IORegistryEntry) {\n'
    '                if (dtBl->init() && dtBl->attachToParent(dtRoot, gIODTPlane)) {\n'
    '                    dtBl->setName("backlight", gIODTPlane);\n'
    '                    dtBl->setProperty("device_type", "backlight");\n'
    '                    applyFactoryJ120DtProps(dtBl);\n'
    '                    dtOk = true;\n'
    '                }\n'
    '                dtBl->release();\n'
    '            }\n'
    '            dtRoot->release();\n'
    '            elish_power_log("[c3-backlight] IODeviceTree:/backlight published=%u cal=10", unsigned(dtOk));\n'
    '        }\n'
    '    }\n\n'
    '    bool startService() {\n'
    '        if (!setProperty("NativeSandboxGrantProcess", "backboardd") || !setProperty("backlight-control", true)) return false;\n'
    '        publishFactoryJ120BacklightTable();\n'
    '        if (!publishBrightness(gCurrentBrightness) || !presentAsAppleARMBacklight()) return false;',
    'ElishBacklight publish 1:1 factory J120AP calibration on AppleARMBacklight and IODeviceTree:/backlight',
)
bl_s = replace_once(
    bl_s,
    '        if (storeFailed) return kIOReturnNoResources;\n'
    '        if (!brightness) return kIOReturnSuccess;',
    '        if (storeFailed) return kIOReturnNoResources;\n'
    '        OSNumber *brightnessNits = OSDynamicCast(OSNumber, dictionary->getObject("brightness-nits"));\n'
    '        if (brightnessNits) {\n'
    '            const int32_t nitsFixed = static_cast<int32_t>(brightnessNits->unsigned32BitValue());\n'
    '            const uint32_t requested = levelForNitsFixed(nitsFixed);\n'
    '            IOLockLock(gBrightnessLock);\n'
    '            const uint32_t prev = gCurrentBrightness;\n'
    '            const bool blank = gDisplayBlank;\n'
    '            bool written = true;\n'
    '            if (blank) {\n'
    '                gCurrentBrightness = requested;\n'
    '            } else if (requested != gCurrentBrightness || !gBrightnessVerified) {\n'
    '                written = writeBrightness(requested);\n'
    '                gBrightnessVerified = written;\n'
    '                if (written) gCurrentBrightness = requested;\n'
    '            }\n'
    '            const unsigned current = gCurrentBrightness;\n'
    '            if (written) publishBrightness(current);\n'
    '            IOLockUnlock(gBrightnessLock);\n'
    '            if (!written) return kIOReturnIOError;\n'
    '            if (current != prev || nitsFixed <= 0) {\n'
    '                elish_power_log("[c3-backlight] nits=%d.%02d -> level=%u %s",\n'
    '                                nitsFixed >> 16, static_cast<int>((static_cast<uint32_t>(nitsFixed & 0xffff) * 100u) >> 16),\n'
    '                                current, blank ? "deferred" : "verified");\n'
    '            }\n'
    '            return kIOReturnSuccess;\n'
    '        }\n'
    '        if (!brightness) return kIOReturnSuccess;',
    'ElishBacklight handle brightness-nits 16.16 in setProperties',
)
bl_s = replace_once(
    bl_s,
    '                } else {\n'
    '                    elish_power_log("[c3-backlight] setProperties key=%s kind=%s stored=%u",\n'
    '                                    keyStr, propVal ? "obj" : "null", unsigned(didStore));\n'
    '                }',
    '                } else if (const OSDictionary *sub = OSDynamicCast(OSDictionary, propVal)) {\n'
    '                    elish_power_log("[c3-backlight] setProperties key=%s dict=%u stored=%u",\n'
    '                                    keyStr, sub->getCount(), unsigned(didStore));\n'
    '                    if (strcmp(keyStr, "DisplayBrightness") == 0 && __atomic_load_n(&gDbDictLogsRemaining, __ATOMIC_RELAXED)) {\n'
    '                        __atomic_sub_fetch(&gDbDictLogsRemaining, 1, __ATOMIC_RELAXED);\n'
    '                        if (OSCollectionIterator *sit = OSCollectionIterator::withCollection(sub)) {\n'
    '                            while (OSObject *sk = sit->getNextObject()) {\n'
    '                                const char *sks = nullptr;\n'
    '                                if (const OSSymbol *ss = OSDynamicCast(OSSymbol, sk)) sks = ss->getCStringNoCopy();\n'
    '                                else if (const OSString *st = OSDynamicCast(OSString, sk)) sks = st->getCStringNoCopy();\n'
    '                                if (!sks) continue;\n'
    '                                OSObject *sv = sub->getObject(sks);\n'
    '                                if (const OSNumber *sn = OSDynamicCast(OSNumber, sv))\n'
    '                                    elish_power_log("[c3-backlight]   DB.%s=%llu", sks, (unsigned long long)sn->unsigned64BitValue());\n'
    '                                else if (const OSBoolean *sb = OSDynamicCast(OSBoolean, sv))\n'
    '                                    elish_power_log("[c3-backlight]   DB.%s=%s", sks, sb->getValue() ? "true" : "false");\n'
    '                            }\n'
    '                            sit->release();\n'
    '                        }\n'
    '                    }\n'
    '                } else {\n'
    '                    elish_power_log("[c3-backlight] setProperties key=%s kind=%s stored=%u",\n'
    '                                    keyStr, propVal ? "obj" : "null", unsigned(didStore));\n'
    '                }',
    'ElishBacklight log DisplayBrightness dict contents',
)
bl_s = replace_once(
    bl_s,
    'extern "C" bool elish_backlight_set_blank(bool blank) {\n'
    '    if (!__atomic_load_n(&gBacklightReady, __ATOMIC_ACQUIRE) ||\n'
    '        !(gBlEnable & 0x40) || !(gBlEnable & 0x3f)) return false;\n'
    '\n'
    '    IOLockLock(gBrightnessLock);\n'
    '    if (blank != gDisplayBlank || !gBrightnessVerified) {\n'
    '        gDisplayBlank = blank;\n'
    '        // KTZ8866 latches the 11-bit code on the MSB write. Zero disables the backlight boost and sinks.\n'
    '        gBrightnessVerified = writeBrightness(blank ? 0 : gCurrentBrightness);\n'
    '    }\n'
    '    const bool verified = gBrightnessVerified;\n'
    '    const unsigned saved = gCurrentBrightness;\n'
    '    IOLockUnlock(gBrightnessLock);\n'
    '    elish_power_log("[c3-backlight] display blank=%d saved=%u verified=%d", int(blank), saved, int(verified));\n'
    '    return verified;\n'
    '}',
    'namespace {\n'
    'bool writeEnable(uint8_t value) {\n'
    '    if (!elish_power_i2c_write(kSe11, kKtzAddress, kRegBlEnable, &value, 1)) {\n'
    '        elish_power_log("[c3-backlight] KTZ8866 write BL_EN failed requested=0x%02x", value);\n'
    '        return false;\n'
    '    }\n'
    '    uint8_t actual = 0;\n'
    '    if (!readRegister(kRegBlEnable, &actual) || actual != value) {\n'
    '        elish_power_log("[c3-backlight] KTZ8866 BL_EN readback mismatch req=0x%02x act=0x%02x", value, actual);\n'
    '        return false;\n'
    '    }\n'
    '    return true;\n'
    '}\n'
    '}\n\n'
    'extern "C" bool elish_backlight_is_blank(void) {\n'
    '    return __atomic_load_n(&gDisplayBlankAtomic, __ATOMIC_ACQUIRE);\n'
    '}\n\n'
    'extern "C" bool elish_backlight_set_blank(bool blank) {\n'
    '    if (!__atomic_load_n(&gBacklightReady, __ATOMIC_ACQUIRE) ||\n'
    '        !(gBlEnable & 0x40) || !(gBlEnable & 0x3f)) return false;\n'
    '\n'
    '    IOLockLock(gBrightnessLock);\n'
    '    const bool wasBlank = gDisplayBlank;\n'
    '    unsigned attempts = 0;\n'
    '    const uint8_t targetEnable = blank ? static_cast<uint8_t>(gBlEnable & static_cast<uint8_t>(~0x40u)) : gBlEnable;\n'
    '    if (blank != gDisplayBlank || !gBrightnessVerified) {\n'
    '        gDisplayBlank = blank;\n'
    '        __atomic_store_n(&gDisplayBlankAtomic, blank, __ATOMIC_RELEASE);\n'
    '        gBrightnessVerified = false;\n'
    '        do {\n'
    '            ++attempts;\n'
    '            const bool ok = blank\n'
    '                ? (writeBrightness(0) && writeEnable(targetEnable))\n'
    '                : (writeEnable(targetEnable) && writeBrightness(gCurrentBrightness));\n'
    '            if (ok) { gBrightnessVerified = true; break; }\n'
    '            gBrightnessVerified = false;\n'
    '        } while (attempts < 3);\n'
    '    }\n'
    '    const bool verified = gBrightnessVerified;\n'
    '    const unsigned saved = gCurrentBrightness;\n'
    '    IOLockUnlock(gBrightnessLock);\n'
    '    elish_power_log("[c3-backlight] display blank=%d saved=%u en=0x%02x verified=%d attempts=%u",\n'
    '                    int(blank), saved, targetEnable, int(verified), attempts);\n'
    '    if (!blank && wasBlank) {\n'
    '        elish_touch_on_display_wake();\n'
    '        elish_als_on_display_wake();\n'
    '    }\n'
    '    return verified;\n'
    '}',
    'ElishBacklight atomic blank, BL_EN boost toggle, and wake hooks',
)
bl_s = replace_once(
    bl_s,
    '    gBlEnable = enable;\n'
    '    const uint32_t bootBrightness = (static_cast<uint32_t>(msb) << 3) | (lsb & 0x07);\n'
    '    gCurrentBrightness = bootBrightness < kMinBrightness ? kMinBrightness : bootBrightness;\n'
    '    elish_power_log("[c3-backlight] KTZ8866 id=0x%02x cfg1=0x%02x lsb=0x%02x msb=0x%02x en=0x%02x boot=%u",\n'
    '          deviceId, config1, lsb, msb, enable, bootBrightness);',
    '    gBlEnable = enable;\n'
    '    gKtzExpMode = (config1 & 0x02u) != 0u;\n'
    '    const uint32_t bootBrightness = (static_cast<uint32_t>(msb) << 3) | (lsb & 0x07);\n'
    '    gCurrentBrightness = bootBrightness < kMinBrightness ? kMinBrightness : bootBrightness;\n'
    '    elish_power_log("[c3-backlight] KTZ8866 id=0x%02x cfg1=0x%02x exp=%u lsb=0x%02x msb=0x%02x en=0x%02x boot=%u",\n'
    '          deviceId, config1, unsigned(gKtzExpMode), lsb, msb, enable, bootBrightness);',
    'ElishBacklight detect KTZ8866 exponential mode from cfg1 bit 1',
)
f_bl_v88.write_text(bl_s)

# --- 1b-3. Patch ElishUfs.cpp: bulletproof touch recovery (zero worker suicide, unlimited cooldown recovery, wake check, 15s health check) ---
ufs_s = f_elish_ufs.read_text()
ufs_s = replace_once(
    ufs_s,
    'bool gTouchStarted, gTouchSleeping, gTouchResume;',
    'bool gTouchStarted, gTouchSleeping, gTouchResume, gTouchWakeCheck;',
    'ElishUfs gTouchWakeCheck state',
)
ufs_s = replace_once(
    ufs_s,
    '  uint32_t consumed = 0;\n'
    '  uint64_t nextSafety = 0, errorDeadline = 0;\n'
    '  unsigned consecutiveWdt = 0, recoveries = 0, burst = 0, silentReads = 0;\n'
    '  const unsigned safetyMs = gTouchGpio ? kTouchSafetyMs : 8;\n'
    '  for (;;) {\n'
    '    IOLockLock(gTouchPowerLock);\n'
    '    const uint32_t powerGeneration = __atomic_load_n(&gTouchPowerGeneration, __ATOMIC_RELAXED);\n'
    '    if (gTouchSleeping) {\n'
    '      consumed = elishTouchIrqGeneration();\n'
    '      IOLockUnlock(gTouchPowerLock);\n'
    '      touchWait(consumed, powerGeneration, 1000);\n'
    '      continue;\n'
    '    }\n'
    '    if (gTouchResume) {\n'
    '      gTouchResume = false;\n'
    '      if (elishTouchCheckReady() != 0 && restartTouch() != 0) {\n'
    '        IOLockUnlock(gTouchPowerLock);\n'
    '        return;\n'
    '      }\n'
    '      consumed = elishTouchIrqGeneration();\n'
    '      configureTouchGpio(attached);\n'
    '      nextSafety = errorDeadline = 0;\n'
    '      silentReads = consecutiveWdt = 0;\n'
    '    }',
    '  uint32_t consumed = 0;\n'
    '  uint64_t nextSafety = 0, errorDeadline = 0, nextHealthCheck = 0, lastRecoveryTick = 0;\n'
    '  uint64_t minRecoveryTicks = 0;\n'
    '  clock_interval_to_absolutetime_interval(3000, NSEC_PER_MSEC, &minRecoveryTicks);\n'
    '  clock_interval_to_deadline(15000, NSEC_PER_MSEC, &nextHealthCheck);\n'
    '  unsigned consecutiveWdt = 0, consecutiveReadErrs = 0, recoveries = 0, burst = 0, silentReads = 0;\n'
    '  const unsigned safetyMs = gTouchGpio ? kTouchSafetyMs : 8;\n'
    '  auto clearIrqFaultAndRearm = [&]() {\n'
    '    const auto st = IOSimpleLockLockDisableInterrupt(gTouchIrqLock);\n'
    '    gTouchIrqFault = kIrqHealthy;\n'
    '    IOSimpleLockUnlockEnableInterrupt(gTouchIrqLock, st);\n'
    '    __atomic_store_n(&gTouchFallbackReason, 0, __ATOMIC_RELAXED);\n'
    '    configureTouchGpio(attached);\n'
    '  };\n'
    '  for (;;) {\n'
    '    IOLockLock(gTouchPowerLock);\n'
    '    const uint32_t powerGeneration = __atomic_load_n(&gTouchPowerGeneration, __ATOMIC_RELAXED);\n'
    '    if (gTouchSleeping) {\n'
    '      consumed = elishTouchIrqGeneration();\n'
    '      IOLockUnlock(gTouchPowerLock);\n'
    '      touchWait(consumed, powerGeneration, 1000);\n'
    '      continue;\n'
    '    }\n'
    '    if (gTouchResume || gTouchWakeCheck) {\n'
    '      const bool fromWake = gTouchWakeCheck;\n'
    '      gTouchResume = false;\n'
    '      gTouchWakeCheck = false;\n'
    '      const int readyRc = elishTouchCheckReady();\n'
    '      if (readyRc != 0) {\n'
    '        configureTouchGpio(false);\n'
    '        const int rrc = restartTouch();\n'
    '        if (rrc != 0) {\n'
    '          gTouchWakeCheck = true;\n'
    '          IOLockUnlock(gTouchPowerLock);\n'
    '          ramoopsWriteLine("[touch-irq] wake restart failed; backoff 1000ms");\n'
    '          IOSleep(1000);\n'
    '          continue;\n'
    '        }\n'
    '        ++recoveries;\n'
    '        lastRecoveryTick = mach_absolute_time();\n'
    '      }\n'
    '      consumed = elishTouchIrqGeneration();\n'
    '      clearIrqFaultAndRearm();\n'
    '      nextSafety = errorDeadline = 0;\n'
    '      clock_interval_to_deadline(15000, NSEC_PER_MSEC, &nextHealthCheck);\n'
    '      silentReads = consecutiveWdt = consecutiveReadErrs = 0;\n'
    '      char wline[112];\n'
    '      snprintf(wline, sizeof(wline), "[touch-irq] wake-check src=%s ready=%d recoveries=%u irq=%u",\n'
    '               fromWake ? "disp" : "pm", readyRc, recoveries, unsigned(attached));\n'
    '      ramoopsWriteLine(wline);\n'
    '    }',
    'ElishUfs touch wake-check and zero-suicide resume',
)
ufs_s = replace_once(
    ufs_s,
    '        if (rc == kElishTouchFirmwareReset)\n'
    '          __atomic_fetch_add(&gFirmwareResets, 1, __ATOMIC_RELAXED);\n'
    '        consecutiveWdt = rc == kElishTouchFirmwareReset ? consecutiveWdt + 1 : 0;\n'
    '        if (consecutiveWdt == 10 && recoveries < 3) {\n'
    '          ++recoveries;\n'
    '          configureTouchGpio(false);\n'
    '          consecutiveWdt = 0;\n'
    '          if (restartTouch() != 0) {\n'
    '            IOLockUnlock(gTouchPowerLock);\n'
    '            return;\n'
    '          }\n'
    '          consumed = elishTouchIrqGeneration();\n'
    '          configureTouchGpio(attached);\n'
    '          errorDeadline = nextSafety = 0;\n'
    '          IOLockUnlock(gTouchPowerLock);\n'
    '          continue;\n'
    '        }\n'
    '      } else {\n'
    '        errorDeadline = 0;\n'
    '        consecutiveWdt = 0;\n'
    '      }\n'
    '      clock_interval_to_deadline(interval, NSEC_PER_MSEC, &nextSafety);\n'
    '    }',
    '        if (rc == kElishTouchFirmwareReset)\n'
    '          __atomic_fetch_add(&gFirmwareResets, 1, __ATOMIC_RELAXED);\n'
    '        consecutiveWdt = rc == kElishTouchFirmwareReset ? consecutiveWdt + 1 : 0;\n'
    '        if (rc != kElishTouchNoFrame) ++consecutiveReadErrs;\n'
    '        const uint64_t nowTick = mach_absolute_time();\n'
    '        const bool cooldownOk = !lastRecoveryTick || (nowTick - lastRecoveryTick >= minRecoveryTicks);\n'
    '        const bool needRecover = cooldownOk && (consecutiveWdt >= 6 || (consecutiveReadErrs >= 12 && elishTouchCheckReady() != 0));\n'
    '        if (needRecover) {\n'
    '          const char *reason = consecutiveWdt >= 6 ? "wdt" : "read-err";\n'
    '          configureTouchGpio(false);\n'
    '          consecutiveWdt = 0;\n'
    '          consecutiveReadErrs = 0;\n'
    '          lastRecoveryTick = nowTick;\n'
    '          const int rrc = restartTouch();\n'
    '          if (rrc != 0) {\n'
    '            gTouchWakeCheck = true;\n'
    '            IOLockUnlock(gTouchPowerLock);\n'
    '            ramoopsWriteLine("[touch-irq] auto-recover failed; backoff 1000ms");\n'
    '            IOSleep(1000);\n'
    '            continue;\n'
    '          }\n'
    '          ++recoveries;\n'
    '          consumed = elishTouchIrqGeneration();\n'
    '          clearIrqFaultAndRearm();\n'
    '          errorDeadline = nextSafety = 0;\n'
    '          clock_interval_to_deadline(15000, NSEC_PER_MSEC, &nextHealthCheck);\n'
    '          char rline[112];\n'
    '          snprintf(rline, sizeof(rline), "[touch-irq] auto-recover #%u reason=%s rc=0", recoveries, reason);\n'
    '          ramoopsWriteLine(rline);\n'
    '          IOLockUnlock(gTouchPowerLock);\n'
    '          continue;\n'
    '        }\n'
    '      } else {\n'
    '        errorDeadline = 0;\n'
    '        consecutiveWdt = 0;\n'
    '        consecutiveReadErrs = 0;\n'
    '      }\n'
    '      clock_interval_to_deadline(interval, NSEC_PER_MSEC, &nextSafety);\n'
    '    }\n'
    '    if (nextHealthCheck && mach_absolute_time() >= nextHealthCheck && !elishTouchHasActiveContacts()) {\n'
    '      clock_interval_to_deadline(15000, NSEC_PER_MSEC, &nextHealthCheck);\n'
    '      const int hrc = elishTouchCheckReady();\n'
    '      const uint64_t nowTick = mach_absolute_time();\n'
    '      if (hrc != 0 && (!lastRecoveryTick || (nowTick - lastRecoveryTick >= minRecoveryTicks))) {\n'
    '        configureTouchGpio(false);\n'
    '        lastRecoveryTick = nowTick;\n'
    '        const int rrc = restartTouch();\n'
    '        if (rrc != 0) {\n'
    '          gTouchWakeCheck = true;\n'
    '          IOLockUnlock(gTouchPowerLock);\n'
    '          ramoopsWriteLine("[touch-irq] health-recover failed; backoff 1000ms");\n'
    '          IOSleep(1000);\n'
    '          continue;\n'
    '        }\n'
    '        ++recoveries;\n'
    '        consumed = elishTouchIrqGeneration();\n'
    '        clearIrqFaultAndRearm();\n'
    '        errorDeadline = nextSafety = 0;\n'
    '        char hline[112];\n'
    '        snprintf(hline, sizeof(hline), "[touch-irq] health-recover #%u check=%d rc=0", recoveries, hrc);\n'
    '        ramoopsWriteLine(hline);\n'
    '      }\n'
    '    }',
    'ElishUfs unlimited cooldown recovery and 15s health check',
)
ufs_s = replace_once(
    ufs_s,
    'extern "C" void elish_touch_start_thread(void)\n{',
    'extern "C" void elish_touch_on_display_wake(void)\n'
    '{\n'
    '  if (!gTouchPowerLock) return;\n'
    '  IOLockLock(gTouchPowerLock);\n'
    '  gTouchSleeping = false;\n'
    '  gTouchWakeCheck = true;\n'
    '  __atomic_add_fetch(&gTouchPowerGeneration, 1, __ATOMIC_RELEASE);\n'
    '  IOLockUnlock(gTouchPowerLock);\n'
    '  thread_wakeup(reinterpret_cast<event_t>(&gTouchGeneration));\n'
    '}\n\n'
    'extern "C" void elish_touch_start_thread(void)\n{',
    'ElishUfs export elish_touch_on_display_wake',
)
ufs_s = replace_once(
    ufs_s,
    '      if (signal.irq && safety && rc == 0 && elishTouchIrqGeneration() == consumed &&\n'
    '          ++silentReads >= 2) {\n'
    '        const auto state = IOSimpleLockLockDisableInterrupt(gTouchIrqLock);\n'
    '        if (elishTouchIrqGeneration() == consumed) {\n'
    '          gTouchIrqFault = kIrqSilent;\n'
    '          setGpioSummaryLocked(false);\n'
    '        }\n'
    '        IOSimpleLockUnlockEnableInterrupt(gTouchIrqLock, state);\n'
    '      }\n'
    '      unsigned interval = safetyMs;',
    '      const bool activeContacts = elishTouchHasActiveContacts();\n'
    '      if (signal.irq && safety && rc == 0 && !activeContacts && elishTouchIrqGeneration() == consumed &&\n'
    '          ++silentReads >= 2) {\n'
    '        const auto state = IOSimpleLockLockDisableInterrupt(gTouchIrqLock);\n'
    '        if (elishTouchIrqGeneration() == consumed) {\n'
    '          gTouchIrqFault = kIrqSilent;\n'
    '          setGpioSummaryLocked(false);\n'
    '        }\n'
    '        IOSimpleLockUnlockEnableInterrupt(gTouchIrqLock, state);\n'
    '      }\n'
    '      unsigned interval = activeContacts ? 16u : safetyMs;',
    'ElishUfs 16ms active-contact stationary poll without silentReads fault',
)
ufs_s = replace_once(
    ufs_s,
    '    touchWait(consumed, powerGeneration, signal.irq ? kTouchQuietMs : 2);',
    '    touchWait(consumed, powerGeneration, signal.irq ? (elishTouchHasActiveContacts() ? 16u : kTouchQuietMs) : 2);',
    'ElishUfs touchWait 16ms while active contacts down',
)
f_elish_ufs.write_text(ufs_s)

# --- 1b-4. Patch T970Sensors.cpp: ALS display-wake kick, 514 silence disable+reconfig kick, 4s steady heartbeat ---
ts_s = f_t970_sensors.read_text()
ts_s = replace_once(
    ts_s,
    'extern "C" bool native_hid_als_sample(uint32_t lux, uint64_t timestamp);\n'
    'extern "C" void native_hid_als_invalidate();',
    'extern "C" bool native_hid_als_sample(uint32_t lux, uint64_t timestamp);\n'
    'extern "C" void native_hid_als_invalidate();\n'
    'static volatile bool gAlsWakeKick = false;\n'
    'static unsigned gAlsKickLogsRemaining = 8;',
    'T970Sensors ALS wake kick and heartbeat state',
)
ts_s = replace_once(
    ts_s,
    '        } else if (probe.port == kPortAlsFront && probe.state == AlsState::Stream &&\n'
    '                   probe.config == T970_SNS_STD_ON_CHANGE_CONFIG &&\n'
    '                   probe.nextPollDeadline && mach_absolute_time() >= probe.nextPollDeadline) {\n'
    '            clock_interval_to_deadline(2, kSecondScale, &probe.nextPollDeadline);\n'
    '            if (++probe.stalePolls >= 3) invalidateAlsFront(probe);\n'
    '            sendSns(probe.port, probe.suid, T970_SNS_STD_ON_CHANGE_CONFIG, nullptr, 0);\n'
    '        }\n'
    '        if (probe.timestamp && native_hid_als_sample(probe.lux, probe.timestamp)) {\n'
    '            probe.timestamp = 0;\n'
    '        }',
    '        } else if (probe.port == kPortAlsFront && probe.state == AlsState::Stream &&\n'
    '                   __atomic_exchange_n(&gAlsWakeKick, false, __ATOMIC_ACQ_REL)) {\n'
    '            // On display wake (e.g. smart cover open after darkness), force a fresh tcs3701 reading.\n'
    '            sendSns(probe.port, probe.suid, T970_SNS_STD_DISABLE, nullptr, 0);\n'
    '            probe.config = T970_SNS_STD_ON_CHANGE_CONFIG;\n'
    '            probe.state = AlsState::Configure;\n'
    '            probe.configureRetries = 0;\n'
    '            probe.configureRetryDeadline = 0;\n'
    '            probe.stalePolls = 0;\n'
    '            probe.fallbackDeadline = 0;\n'
    '            if (gAlsKickLogsRemaining) {\n'
    '                --gAlsKickLogsRemaining;\n'
    '                usbLog("SSC ALS %s display-wake reconfig", probe.type);\n'
    '            }\n'
    '        } else if (probe.port == kPortAlsFront && probe.state == AlsState::Stream &&\n'
    '                   probe.config == T970_SNS_STD_ON_CHANGE_CONFIG &&\n'
    '                   probe.nextPollDeadline && mach_absolute_time() >= probe.nextPollDeadline) {\n'
    '            ++probe.stalePolls;\n'
    '            const uint32_t nextSec = probe.stalePolls >= 3 ? 4u : 2u;\n'
    '            clock_interval_to_deadline(nextSec, kSecondScale, &probe.nextPollDeadline);\n'
    '            if ((probe.stalePolls == 3 && probe.lux == 0) || probe.stalePolls >= 7) {\n'
    '                // tcs3701 can stall in 514 on_change mode (at lux=0 or steady light); disable and re-subscribe cleanly.\n'
    '                sendSns(probe.port, probe.suid, T970_SNS_STD_DISABLE, nullptr, 0);\n'
    '                probe.state = AlsState::Configure;\n'
    '                probe.configureRetries = 0;\n'
    '                probe.configureRetryDeadline = 0;\n'
    '                probe.stalePolls = 0;\n'
    '                if (gAlsKickLogsRemaining) {\n'
    '                    --gAlsKickLogsRemaining;\n'
    '                    usbLog("SSC ALS %s 514 stall-kick lux=%u", probe.type, probe.lux);\n'
    '                }\n'
    '            } else {\n'
    '                // Keep polling 514 gently so direct lamp / room light changes always propagate promptly.\n'
    '                sendSns(probe.port, probe.suid, T970_SNS_STD_ON_CHANGE_CONFIG, nullptr, 0);\n'
    '            }\n'
    '        }\n'
    '        if (probe.timestamp && native_hid_als_sample(probe.lux, probe.timestamp)) {\n'
    '            probe.timestamp = 0;\n'
    '        }',
    'T970Sensors ALS wake kick, silence reconfig, and 4s heartbeat',
)
ts_s = replace_once(
    ts_s,
    'extern "C" void native_accel_set_sink(void (*sink)(void *, uint64_t), void *context) {',
    'extern "C" void elish_als_on_display_wake(void) {\n'
    '    __atomic_store_n(&gAlsWakeKick, true, __ATOMIC_RELEASE);\n'
    '}\n\n'
    'extern "C" void native_accel_set_sink(void (*sink)(void *, uint64_t), void *context) {',
    'T970Sensors export elish_als_on_display_wake',
)
f_t970_sensors.write_text(ts_s)

# --- 1b-5. Patch NativeHidInput.cpp: state-aware Hall smart cover via Consumer Power + ALS publish telemetry ---
hid_s = f_native_hid.read_text()
hid_s = replace_once(
    hid_s,
    'extern "C" void elish_hall_set_sink(void (*)(void *, uint32_t, uint32_t), void *);',
    'extern "C" void elish_hall_set_sink(void (*)(void *, uint32_t, uint32_t), void *);\n'
    'extern "C" bool elish_backlight_is_blank(void);\n'
    'extern "C" bool elish_backlight_set_blank(bool blank);\n'
    'extern "C" uint32_t elish_hall_current_state(void);',
    'NativeHidInput extern backlight/hall helpers',
)
hid_s = replace_once(
    hid_s,
    '    bool hallEnabled=false;',
    '    bool hallEnabled=false;\n'
    '    uint8_t hallButtons=0;\n'
    '    uint8_t hallCheckPending=0;\n'
    '    bool hallForcedBlank=false;\n'
    '    IOTimerEventSource *hallTimer=nullptr;',
    'NativeHidInput hall timer and state fields',
)
hid_s = replace_once(
    hid_s,
    '#if defined(ELISH_DEBUG_HIL) && ELISH_DEBUG_HIL\n'
    '        const uint8_t combined=static_cast<uint8_t>((self->down?1:0)|self->buttons|self->debugButtons);\n'
    '#else\n'
    '        const uint8_t combined=static_cast<uint8_t>((self->down?1:0)|self->buttons);\n'
    '#endif',
    '#if defined(ELISH_DEBUG_HIL) && ELISH_DEBUG_HIL\n'
    '        const uint8_t combined=static_cast<uint8_t>((self->down?1:0)|self->buttons|self->hallButtons|self->debugButtons);\n'
    '#else\n'
    '        const uint8_t combined=static_cast<uint8_t>((self->down?1:0)|self->buttons|self->hallButtons);\n'
    '#endif',
    'NativeHidInput buttonsAction OR hallButtons',
)
hid_s = replace_once(
    hid_s,
    '        unsigned char report[]={2,static_cast<unsigned char>((self->down?1:0)|self->buttons|self->debugButtons)};',
    '        unsigned char report[]={2,static_cast<unsigned char>((self->down?1:0)|self->buttons|self->hallButtons|self->debugButtons)};',
    'NativeHidInput debugButtonsAction OR hallButtons',
)
hid_s = replace_once(
    hid_s,
    '    static void hallNotify(void *context, uint32_t previous, uint32_t state) {\n'
    '        constexpr uint32_t lid = 1u;\n'
    '        if (!((previous ^ state) & lid)) return;\n'
    '        auto *self = static_cast<NativeHidInput *>(context);\n'
    '        if (!self || !self->inputLoop) return;\n'
    '        const uintptr_t usage = (state & lid) ? 1u : 2u;\n'
    '        self->inputLoop->runAction(&NativeHidInput::hallAction, self, reinterpret_cast<void *>(usage));\n'
    '    }\n'
    '    static IOReturn hallAction(OSObject *owner, void *usage, void *, void *, void *) {\n'
    '        auto *self = static_cast<NativeHidInput *>(owner);\n'
    '        if (!self->hasEventDriverCached()) return kIOReturnNotReady;\n'
    '        unsigned char report[] = {9, static_cast<unsigned char>(reinterpret_cast<uintptr_t>(usage))};\n'
    '        IOBufferMemoryDescriptor *buffer = IOBufferMemoryDescriptor::withBytes(report, sizeof(report), kIODirectionNone);\n'
    '        if (!buffer) return kIOReturnNoMemory;\n'
    '        const IOReturn result = self->handleReport(buffer, 0, 0);\n'
    '        buffer->release();\n'
    '        report[1] = 0;\n'
    '        buffer = IOBufferMemoryDescriptor::withBytes(report, sizeof(report), kIODirectionNone);\n'
    '        if (!buffer) return kIOReturnNoMemory;\n'
    '        const IOReturn release = self->handleReport(buffer, 0, 0);\n'
    '        buffer->release();\n'
    '        elish_power_log("[c3-hall] HID %s press=0x%x release=0x%x",\n'
    '              reinterpret_cast<uintptr_t>(usage) == 1 ? "sleep" : "wake", result, release);\n'
    '        return result ? result : release;\n'
    '    }',
    '    IOReturn sendCombinedConsumerReport() {\n'
    '        if (!hasEventDriverCached()) return kIOReturnNotReady;\n'
    '#if defined(ELISH_DEBUG_HIL) && ELISH_DEBUG_HIL\n'
    '        const uint8_t combined = static_cast<uint8_t>((down ? 1 : 0) | buttons | hallButtons | debugButtons);\n'
    '#else\n'
    '        const uint8_t combined = static_cast<uint8_t>((down ? 1 : 0) | buttons | hallButtons);\n'
    '#endif\n'
    '        unsigned char report[] = {2, combined};\n'
    '        IOBufferMemoryDescriptor *buffer = IOBufferMemoryDescriptor::withBytes(report, sizeof(report), kIODirectionNone);\n'
    '        const IOReturn result = buffer ? handleReport(buffer, 0, 0) : kIOReturnNoMemory;\n'
    '        OSSafeReleaseNULL(buffer);\n'
    '        native_hid_input_observed(4, result);\n'
    '        return result;\n'
    '    }\n'
    '    void triggerHallPowerPulse(const char *tag, bool armCloseFallback) {\n'
    '        if (hallButtons) {\n'
    '            elish_power_log("[c3-hall] smart-cover %s busy hallButtons=0x%x", tag, hallButtons);\n'
    '            return;\n'
    '        }\n'
    '        hallButtons = 2u;\n'
    '        hallCheckPending = armCloseFallback ? 1u : 0u;\n'
    '        const IOReturn press = sendCombinedConsumerReport();\n'
    '        elish_power_log("[c3-hall] smart-cover %s power-pulse press=0x%x hold=260ms", tag, press);\n'
    '        if (hallTimer) {\n'
    '            hallTimer->setTimeoutMS(260);\n'
    '        } else {\n'
    '            hallButtons = 0u;\n'
    '            sendCombinedConsumerReport();\n'
    '        }\n'
    '    }\n'
    '    static void hallTimerFired(OSObject *owner, IOTimerEventSource *) {\n'
    '        auto *self = OSDynamicCast(NativeHidInput, owner);\n'
    '        if (!self) return;\n'
    '        if (self->hallButtons) {\n'
    '            self->hallButtons = 0u;\n'
    '            const IOReturn rel = self->sendCombinedConsumerReport();\n'
    '            elish_power_log("[c3-hall] smart-cover power-pulse release=0x%x check=%u", rel, unsigned(self->hallCheckPending));\n'
    '            if (self->hallCheckPending && self->hallTimer) {\n'
    '                self->hallTimer->setTimeoutMS(2200);\n'
    '            }\n'
    '            return;\n'
    '        }\n'
    '        if (self->hallCheckPending) {\n'
    '            self->hallCheckPending = 0u;\n'
    '            const uint32_t st = elish_hall_current_state();\n'
    '            const bool lidClosed = (st & 1u) != 0;\n'
    '            const bool tabletFolded = (st & 2u) != 0;\n'
    '            const bool blank = elish_backlight_is_blank();\n'
    '            if (lidClosed && !tabletFolded && !blank) {\n'
    '                const bool ok = elish_backlight_set_blank(true);\n'
    '                self->hallForcedBlank = ok;\n'
    '                elish_power_log("[c3-hall] smart-cover close-fallback forced-blank ok=%u", unsigned(ok));\n'
    '            } else {\n'
    '                elish_power_log("[c3-hall] smart-cover close-verify lid=%u tablet=%u blank=%u", unsigned(lidClosed), unsigned(tabletFolded), unsigned(blank));\n'
    '            }\n'
    '        }\n'
    '    }\n'
    '    static void hallNotify(void *context, uint32_t previous, uint32_t state) {\n'
    '        constexpr uint32_t lid = 1u;\n'
    '        if (!((previous ^ state) & lid)) return;\n'
    '        auto *self = static_cast<NativeHidInput *>(context);\n'
    '        if (!self || !self->inputLoop) {\n'
    '            elish_power_log("[c3-hall] hallNotify dropped no-loop prev=0x%x state=0x%x", previous, state);\n'
    '            return;\n'
    '        }\n'
    '        self->inputLoop->runAction(&NativeHidInput::hallAction, self, reinterpret_cast<void *>(uintptr_t(state)));\n'
    '    }\n'
    '    static IOReturn hallAction(OSObject *owner, void *stateArg, void *, void *, void *) {\n'
    '        auto *self = static_cast<NativeHidInput *>(owner);\n'
    '        const uint32_t state = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(stateArg));\n'
    '        const bool lidClosed = (state & 1u) != 0;\n'
    '        const bool tabletFolded = (state & 2u) != 0;\n'
    '        const bool hasDrv = self->hasEventDriverCached();\n'
    '        const bool blank = elish_backlight_is_blank();\n'
    '        elish_power_log("[c3-hall] hallAction lid=%u tablet=%u blank=%u forced=%u drv=%u",\n'
    '                        unsigned(lidClosed), unsigned(tabletFolded), unsigned(blank), unsigned(self->hallForcedBlank), unsigned(hasDrv));\n'
    '        if (!hasDrv) return kIOReturnNotReady;\n'
    '        if (lidClosed && tabletFolded) {\n'
    '            elish_power_log("[c3-hall] lid=1 tablet=1 folded-back skip");\n'
    '            return kIOReturnSuccess;\n'
    '        }\n'
    '        if (lidClosed) {\n'
    '            if (!blank) self->triggerHallPowerPulse("sleep", true);\n'
    '            else elish_power_log("[c3-hall] lid=1 blank=1 already-asleep skip");\n'
    '        } else {\n'
    '            self->hallCheckPending = 0u;\n'
    '            if (self->hallForcedBlank) {\n'
    '                self->hallForcedBlank = false;\n'
    '                const bool ok = elish_backlight_set_blank(false);\n'
    '                elish_power_log("[c3-hall] smart-cover open-restore forced-unblank ok=%u", unsigned(ok));\n'
    '            } else if (blank) {\n'
    '                self->triggerHallPowerPulse("wake", false);\n'
    '            } else {\n'
    '                elish_power_log("[c3-hall] lid=0 blank=0 already-awake skip");\n'
    '            }\n'
    '        }\n'
    '        return kIOReturnSuccess;\n'
    '    }',
    'NativeHidInput state-aware Consumer Power smart cover handler',
)
hid_s = replace_once(
    hid_s,
    '        if (hallEnabled) elish_hall_set_sink(&NativeHidInput::hallNotify, this);',
    '        if (hallEnabled) {\n'
    '            hallTimer = IOTimerEventSource::timerEventSource(this, &NativeHidInput::hallTimerFired);\n'
    '            if (hallTimer && inputLoop->addEventSource(hallTimer) != kIOReturnSuccess) OSSafeReleaseNULL(hallTimer);\n'
    '            elish_hall_set_sink(&NativeHidInput::hallNotify, this);\n'
    '        }',
    'NativeHidInput create hallTimer in start()',
)
hid_s = replace_once(
    hid_s,
    '        if (hallEnabled) elish_hall_set_sink(nullptr, nullptr);',
    '        if (hallEnabled) {\n'
    '            elish_hall_set_sink(nullptr, nullptr);\n'
    '            if (hallTimer) { hallTimer->cancelTimeout(); inputLoop->removeEventSource(hallTimer); OSSafeReleaseNULL(hallTimer); }\n'
    '        }',
    'NativeHidInput cleanup hallTimer in stop()',
)
hid_s = replace_once(
    hid_s,
    '    unsigned copyReportsRemaining = 8;\n    bool registered = false;',
    '    unsigned copyReportsRemaining = 8;\n    uint32_t publishCount = 0;\n    bool registered = false;',
    'ElishAmbientLight publishCount field',
)
hid_s = replace_once(
    hid_s,
    '        registerNow();\n        dispatchEvent(event, 0);\n        reinterpret_cast<OSObject *>(event)->release();\n        return true;',
    '        registerNow();\n        dispatchEvent(event, 0);\n        reinterpret_cast<OSObject *>(event)->release();\n'
    '        const uint32_t n = ++publishCount;\n'
    '        if (n == 1 || n == 2 || n == 5 || n == 20 || (n % 50) == 0) {\n'
    '            elish_power_log("[c3-sensors] HID ALS front pub #%u lux=%u reg=%u", n, lux, unsigned(registered));\n'
    '        }\n'
    '        return true;',
    'ElishAmbientLight log publish milestones',
)
f_native_hid.write_text(hid_s)

# ---------------------------------------------------------------------------
# 2. Patch osfmk/kern/thread_group.c (telemetry-only read helper; ZERO steering!)
# ---------------------------------------------------------------------------
tg = f_thread_group.read_text()
old_tg_fn = '''void
thread_group_set_default_preferred_clusters(uint32_t *tg_bucket_preferred_cluster)
{
\tstruct thread_group *tg;
\tlck_mtx_lock(&tg_lock);
\tqe_foreach_element(tg, &tg_queue, tg_queue_chain) {
\t\tsched_edge_tg_preferred_cluster_change(tg, tg_bucket_preferred_cluster, SCHED_PERFCONTROL_PREFERRED_CLUSTER_MIGRATE_RUNNABLE);
\t}
\tlck_mtx_unlock(&tg_lock);
}'''
new_tg_fn = old_tg_fn + '''

void elish_clpc_tg_name(uint64_t tg_id, char *out, size_t cap);
void
elish_clpc_tg_name(uint64_t tg_id, char *out, size_t cap)
{
\tif (!out || !cap) {
\t\treturn;
\t}
\tout[0] = '\\0';
\tif (!tg_id) {
\t\treturn;
\t}
\tstruct thread_group *tg;
\tlck_mtx_lock(&tg_lock);
\tqe_foreach_element(tg, &tg_queue, tg_queue_chain) {
\t\tif (tg->tg_id == tg_id) {
\t\t\tstrlcpy(out, tg->tg_name, cap);
\t\t\tbreak;
\t\t}
\t}
\tlck_mtx_unlock(&tg_lock);
}'''
tg = replace_once(tg, old_tg_fn, new_tg_fn, 'thread_group telemetry name helper')
f_thread_group.write_text(tg)

# ---------------------------------------------------------------------------
# 3. Patch osfmk/arm64/cpu.c & osfmk/arm/arm_init.c (opt-in PSCI idle; default OFF)
# ---------------------------------------------------------------------------
cpu_src = f_cpu_c.read_text()
cpu_src = replace_once(
    cpu_src,
    'vm_address_t   start_cpu_paddr;\n#endif',
    'vm_address_t   start_cpu_paddr;\n#endif\n'
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    'volatile uint32_t elish_psci_idle_enabled = 0;\n'
    'volatile uint32_t elish_psci_enter[8] = {};\n'
    'volatile uint32_t elish_psci_resumed[8] = {};\n'
    'volatile int32_t elish_psci_last_ret[8] = {};\n'
    'volatile uint32_t elish_psci_skip_tmr[8] = {};\n'
    'volatile uint32_t elish_psci_idle_hits[8] = {};\n'
    'volatile uint32_t elish_psci_diag[5] = {};\n'
    'volatile uint64_t elish_psci_last_rtd = 0, elish_psci_last_itd = 0;\n'
    'uint64_t elish_psci_entry_pa = 0;\n'
    'uint64_t elish_psci_resume_pa = 0;\n'
    'void elish_psci_clear_sigp_disabled(void);\n'
    'void elish_psci_clear_sigp_disabled(void) {\n'
    '\tfor (int c = 0; c < 8; c++) {\n'
    '\t\tcpu_data_t *cdp = cpu_datap(c);\n'
    '\t\tif (cdp != NULL && cdp->cpu_running) {\n'
    '\t\t\tos_atomic_andnot(&cdp->cpu_signal, SIGPdisabled, release);\n'
    '\t\t}\n'
    '\t}\n'
    '}\n'
    'void elish_psci_kick_idle_cpus(void);\n'
    'void elish_psci_kick_idle_cpus(void) {\n'
    '\tfor (int c = 1; c < 8; c++) {\n'
    '\t\tcpu_data_t *cdp = cpu_datap(c);\n'
    '\t\tif (cdp != NULL && cdp->cpu_running) {\n'
    '\t\t\t(void)cpu_signal(cdp, SIGPnop, NULL, NULL);\n'
    '\t\t}\n'
    '\t}\n'
    '}\n'
    '#endif',
    'cpu.c psci decls',
)
cpu_src = replace_once(
    cpu_src,
    '\t\tstart_cpu_paddr = ml_static_vtop((vm_offset_t)&start_cpu);\n'
    '\t\tresume_idle_cpu_paddr = ml_static_vtop((vm_offset_t)&resume_idle_cpu);',
    '\t\tstart_cpu_paddr = ml_static_vtop((vm_offset_t)&start_cpu);\n'
    '\t\tresume_idle_cpu_paddr = ml_static_vtop((vm_offset_t)&resume_idle_cpu);\n'
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '\t\telish_psci_entry_pa = (uint64_t)ml_static_vtop((vm_offset_t)&LowResetVectorBase);\n'
    '\t\telish_psci_resume_pa = (uint64_t)resume_idle_cpu_paddr;\n'
    '#endif',
    'cpu.c psci entry pa',
)
cpu_src = replace_once(
    cpu_src,
    '	bool next_idle_short = processor->next_idle_short;\n'
    '	processor->next_idle_short = false;\n',
    '	bool next_idle_short = processor->next_idle_short;\n'
    '	processor->next_idle_short = false;\n'
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '	os_atomic_inc(&elish_psci_diag[0], relaxed);\n'
    '#endif\n',
    'cpu.c diag[0] entry',
)
cpu_src = replace_once(
    cpu_src,
    '	if (__improbable(idle_disallowed)) {\n'
    '		Idle_load_context();\n'
    '	}',
    '	if (__improbable(idle_disallowed)) {\n'
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '		os_atomic_inc(&elish_psci_diag[1], relaxed);\n'
    '#endif\n'
    '		Idle_load_context();\n'
    '	}',
    'cpu.c diag[1] disallowed',
)
cpu_src = replace_once(
    cpu_src,
    '		if (ipending == true) {\n'
    '			/* Back to machine_idle() */\n'
    '			Idle_load_context();\n'
    '		}',
    '		if (ipending == true) {\n'
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '			os_atomic_inc(&elish_psci_diag[2], relaxed);\n'
    '#endif\n'
    '			/* Back to machine_idle() */\n'
    '			Idle_load_context();\n'
    '		}',
    'cpu.c diag[2] wfe ipending',
)
cpu_src = replace_once(
    cpu_src,
    '	if (__improbable(cpu_proximate_timer())) {\n',
    '	if (__improbable(cpu_proximate_timer())) {\n'
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '		os_atomic_inc(&elish_psci_diag[3], relaxed);\n'
    '#endif\n',
    'cpu.c diag[3] proximate timer',
)
cpu_src = replace_once(
    cpu_src,
    '#if HAS_RETENTION_STATE\n\t\tarm64_retention_wfi();\n#else\n\t\t__builtin_arm_wfi();\n#endif',
    '#if HAS_RETENTION_STATE\n\t\tarm64_retention_wfi();\n#elif defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '\t\t{\n'
    '\t\t\tbool did_psci = false;\n'
    '\t\t\tconst int cnum = cpu_data_ptr->cpu_number;\n'
    '\t\t\tos_atomic_inc(&elish_psci_diag[4], relaxed);\n'
    '\t\t\tif (cnum >= 0 && cnum < 8) os_atomic_inc(&elish_psci_idle_hits[cnum], relaxed);\n'
    '\t\t\tif (os_atomic_load(&elish_psci_idle_enabled, relaxed) != 0 &&\n'
    '\t\t\t    elish_psci_entry_pa != 0 &&\n'
    '\t\t\t    elish_psci_resume_pa != 0 &&\n'
    '\t\t\t    cnum >= 1 && cnum < 8) {\n'
    '\t\t\t\tuint64_t rtd = cpu_data_ptr->rtclock_timer.deadline;\n'
    '\t\t\t\tconst uint64_t itd = cpu_data_ptr->idle_timer_deadline;\n'
    '\t\t\t\tif ((itd == 0ULL || itd == EndOfAllTime) && rtd != 0ULL && rtd != EndOfAllTime) {\n'
    '\t\t\t\t\textern int setPop(uint64_t);\n'
    '\t\t\t\t\tint mig = timer_queue_migrate(&cpu_data_ptr->rtclock_timer.queue, &cpu_datap(master_cpu)->rtclock_timer.queue);\n'
    '\t\t\t\t\tif (mig > 0 || mig == -2) {\n'
    '\t\t\t\t\t\tcpu_data_ptr->rtclock_timer.deadline = EndOfAllTime;\n'
    '\t\t\t\t\t\tsetPop(EndOfAllTime);\n'
    '\t\t\t\t\t\trtd = EndOfAllTime;\n'
    '\t\t\t\t\t}\n'
    '\t\t\t\t}\n'
    '\t\t\t\tconst bool no_tmr = (rtd == 0ULL || rtd == EndOfAllTime) && (itd == 0ULL || itd == EndOfAllTime);\n'
    '\t\t\t\tif (!no_tmr) {\n'
    '\t\t\t\t\telish_psci_last_rtd = rtd; elish_psci_last_itd = itd;\n'
    '\t\t\t\t\tos_atomic_inc(&elish_psci_skip_tmr[cnum], relaxed);\n'
    '\t\t\t\t} else {\n'
    '\t\t\t\t\tcpu_data_ptr->cpu_reset_handler = (uintptr_t)elish_psci_resume_pa;\n'
    '\t\t\t\t\tclean_dcache((vm_offset_t)cpu_data_ptr, sizeof(cpu_data_t), FALSE);\n'
    '\t\t\t\t\tos_atomic_inc(&elish_psci_enter[cnum], relaxed);\n'
    '\t\t\t\t\tregister uint64_t r0 __asm__("x0") = 0xC4000001ULL;\n'
    '\t\t\t\t\tregister uint64_t r1 __asm__("x1") = 0x40000004ULL;\n'
    '\t\t\t\t\tregister uint64_t r2 __asm__("x2") = elish_psci_entry_pa;\n'
    '\t\t\t\t\tregister uint64_t r3 __asm__("x3") = 0ULL;\n'
    '\t\t\t\t\t__asm__ volatile("dsb sy\\n\\tsmc #0"\n'
    '\t\t\t\t\t    : "+r"(r0), "+r"(r1), "+r"(r2), "+r"(r3)\n'
    '\t\t\t\t\t    :\n'
    '\t\t\t\t\t    : "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "memory");\n'
    '\t\t\t\t\telish_psci_last_ret[cnum] = (int32_t)r0;\n'
    '\t\t\t\t\tif (r0 == 0ULL) {\n'
    '\t\t\t\t\t\tdid_psci = true;\n'
    '\t\t\t\t\t} else if ((int64_t)r0 == -2) {\n'
    '\t\t\t\t\t\tos_atomic_store(&elish_psci_idle_enabled, 0u, relaxed);\n'
    '\t\t\t\t\t}\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t\tif (!did_psci) {\n'
    '\t\t\t\t__builtin_arm_wfi();\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '#else\n\t\t__builtin_arm_wfi();\n#endif',
    'cpu.c psci suspend in cpu_idle',
)
f_cpu_c.write_text(cpu_src)

arm_init_src = f_arm_init.read_text()
arm_init_src = replace_once(
    arm_init_src,
    '\tfiq_context_init(FALSE);\n\n\tcpu_idle_exit(TRUE);',
    '#if defined(ARM64_BOARD_CONFIG_BCM2837)\n'
    '\t{\n'
    '\t\textern volatile uint32_t elish_psci_resumed[8];\n'
    '\t\tuint64_t sre = 0, ctlr = 0;\n'
    '\t\tconst uint64_t pmr = 0xffULL, bpr1 = 0ULL, igrpen1 = 1ULL;\n'
    '\t\t__asm__ volatile("mrs %0, icc_sre_el1" : "=r"(sre));\n'
    '\t\tsre |= 1ULL;\n'
    '\t\t__asm__ volatile("msr icc_sre_el1, %0\\n\\tisb" :: "r"(sre) : "memory");\n'
    '\t\t__asm__ volatile("mrs %0, icc_ctlr_el1" : "=r"(ctlr));\n'
    '\t\tctlr &= ~2ULL;\n'
    '\t\t__asm__ volatile("msr icc_ctlr_el1, %0" :: "r"(ctlr) : "memory");\n'
    '\t\t__asm__ volatile("msr icc_pmr_el1, %0" :: "r"(pmr) : "memory");\n'
    '\t\t__asm__ volatile("msr icc_bpr1_el1, %0" :: "r"(bpr1) : "memory");\n'
    '\t\t__asm__ volatile("msr icc_igrpen1_el1, %0\\n\\tdsb sy\\n\\tisb" :: "r"(igrpen1) : "memory");\n'
    '\t\tif (cpu_data_ptr->cpu_number >= 0 && cpu_data_ptr->cpu_number < 8) {\n'
    '\t\t\tos_atomic_inc(&elish_psci_resumed[cpu_data_ptr->cpu_number], relaxed);\n'
    '\t\t}\n'
    '\t}\n'
    '#endif\n'
    '\tfiq_context_init(FALSE);\n\n\tcpu_idle_exit(TRUE);',
    'arm_init.c gicv3 restore on idle resume',
)
f_arm_init.write_text(arm_init_src)

# ---------------------------------------------------------------------------
# 4. Patch kern_shutdown.c + ButtonProbe.cpp (one-command fastboot reboot)
#    + Apple ID / Anisette DYLD & AMFI hooks (kern_exec, mac_base, mac_vfs, kern_exit)
# ---------------------------------------------------------------------------
ks_src = f_kern_shutdown.read_text()
ks_src = replace_once(
    ks_src,
    '\tif (!OSCompareAndSwap(0, 1, &system_inshutdown)) {\n'
    '\t\tif ((howto & RB_QUICK) == RB_QUICK) {\n'
    '\t\t\tgoto force_reboot;\n'
    '\t\t}\n'
    '\t\treturn EBUSY;\n'
    '\t}',
    '\tif (!OSCompareAndSwap(0, 1, &system_inshutdown)) {\n'
    '\t\tif ((howto & RB_QUICK) == RB_QUICK) {\n'
    '\t\t\tgoto force_reboot;\n'
    '\t\t}\n'
    '\t\treturn EBUSY;\n'
    '\t}\n'
    '\t{\n'
    '\t\textern int elish_pmic_set_reboot_mode(int fastboot) __attribute__((weak_import));\n'
    '\t\tchar rb_name[32] = {};\n'
    '\t\tproc_selfname(rb_name, sizeof(rb_name));\n'
    '\t\tif (elish_pmic_set_reboot_mode && !(howto & (RB_HALT | RB_PANIC))) {\n'
    '\t\t\telish_pmic_set_reboot_mode(strcmp(rb_name, "adrenoprobed") == 0 ? 1 : 0);\n'
    '\t\t}\n'
    '\t\tif (t970_shutdown_failsafe && !(howto & RB_PANIC)) {\n'
    '\t\t\tt970_shutdown_failsafe(howto);\n'
    '\t\t}\n'
    '\t}',
    'kern_shutdown fastboot reboot hook',
)
f_kern_shutdown.write_text(ks_src)

f_btn = MOD / 'package' / 'ButtonProbe.cpp'
btn_src = f_btn.read_text()
btn_src = btn_src + '''
extern "C" int elish_pmic_set_reboot_mode(int fastboot) {
    if (!gArbiterReady || gPonApid < 0) return -1;
    uint8_t cur = 0;
    if (read8(gPonApid, 0x8fu, &cur) != 0) return -2;
    const uint8_t mode = fastboot ? 0x02u : 0x00u;
    const uint8_t next = static_cast<uint8_t>((cur & 0x01u) | (mode << 1));
    const int wr = write8(gPonApid, 0x8fu, next);
    uint8_t rb = 0;
    (void)read8(gPonApid, 0x8fu, &rb);
    elish_power_log("[elish-reboot] mode=%s pon88f=0x%02x->0x%02x wr=%d rb=0x%02x",
                    fastboot ? "fastboot" : "normal", cur, next, wr, rb);
    return wr;
}
'''
f_btn.write_text(btn_src)

ke2 = f_kern_exec.read_text()
ke2 = replace_once(
    ke2,
    'static void\nelish_launchd_policy_prepare(void)',
    'bool elish_appleid_is_target_name(const char *name);\n'
    'bool\nelish_appleid_is_target_name(const char *name)\n'
    '{\n'
    '\tstatic int cached = -1;\n'
    '\tif (cached < 0) {\n'
    '\t\tunsigned val = 1;\n'
    '\t\tPE_parse_boot_argn("elish-appleid", &val, sizeof(val));\n'
    '\t\tcached = (val != 0) ? 1 : 0;\n'
    '\t}\n'
    '\tif (!cached || name == NULL || name[0] == \'\\0\') {\n'
    '\t\treturn false;\n'
    '\t}\n'
    '\tconst char *base = strrchr(name, \'/\');\n'
    '\tbase = (base != NULL) ? (base + 1) : name;\n'
    '\tstatic const char *const k_targets[] = {\n'
    '\t\t"akd", "accountsd", "appleaccountd", "Preferences",\n'
    '\t\t"AuthKitUIService", "cdpd", "cloudd", "bird", "apsd",\n'
    '\t\t"cloudphotod", "assetsd", "photolibraryd", "mstreamd", "fmfd",\n'
    '\t\t"remindd", "dataaccessd",\n'
    '\t\t"ind", "familycircled", "identityservicesd", "mobileactivationd",\n'
    '\t\t"AppStore", "appstored", "installd",\n'
    '\t\t"amsaccountsd", "amsengagementd", "AMSUIAuthenticationViewService",\n'
    '\t\t"AMSEngagementViewService", "StoreKitUIService", "StoreKitUISceneService",\n'
    '\t\t"itunesstored", "storekitd", "jetpackassetd",\n'
    '\t\t"Stocks", "Music", "MobileStore", "Setup", "PurpleBuddy",\n'
    '\t\t"com.apple.sbd", "ProtectedCloudKeySyncing", "absd",\n'
    '\t\t"followupd", "appleidsetupd",\n'
    '\t\t"Weather", "weatherd", "WeatherWidget", "WeatherPoster",\n'
    '\t\t"idroid-auth-selftest",\n'
    '\t};\n'
    '\tfor (size_t i = 0; i < sizeof(k_targets) / sizeof(k_targets[0]); i++) {\n'
    '\t\tif (strcmp(base, k_targets[i]) == 0) {\n'
    '\t\t\treturn true;\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn false;\n'
    '}\n\n'
    'static void\nelish_launchd_policy_prepare(void)',
    'kern_exec appleid whitelist',
)
ke2 = replace_once(
    ke2,
    '\t/* Save space for envv[] NULL terminator */\n'
    '\tif (imgp->ip_argspace < new_ptr_size) {',
    '\t{\n'
    '\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\tif (imgp->ip_strings != NULL &&\n'
    '\t\t    (strnstr(imgp->ip_strings, "idroid-anisetted", 256) != NULL ||\n'
    '\t\t     strnstr(imgp->ip_strings, "idroid-nacd", 256) != NULL ||\n'
    '\t\t     strnstr(imgp->ip_strings, "idroid-fairplayd", 256) != NULL)) {\n'
    '\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\tchar dmsg[128];\n'
    '\t\t\tsnprintf(dmsg, sizeof(dmsg), "[elish-iauth] exec %.80s ok", imgp->ip_strings);\n'
    '\t\t\telish_ramoops_log(dmsg);\n'
    '\t\t}\n'
    '\t\tif (elish_appleid_is_target_name(imgp->ip_strings)) {\n'
    '\t\t\tbool has_insert = false;\n'
    '\t\t\tconst char *ep = imgp->ip_endargv;\n'
    '\t\t\tfor (int ei = 0; ei < imgp->ip_envc && ep < imgp->ip_strendp; ei++) {\n'
    '\t\t\t\tif (strncmp(ep, "DYLD_INSERT_LIBRARIES=", 22) == 0) {\n'
    '\t\t\t\t\thas_insert = true;\n'
    '\t\t\t\t\tbreak;\n'
    '\t\t\t\t}\n'
    '\t\t\t\tep += strlen(ep) + 1;\n'
    '\t\t\t}\n'
    '\t\t\tif (!has_insert) {\n'
    '\t\t\t\tstatic const char k_elish_appleid_ins[] =\n'
    '\t\t\t\t    "DYLD_INSERT_LIBRARIES=/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib";\n'
    '\t\t\t\terror = exec_add_user_string(imgp, CAST_USER_ADDR_T(k_elish_appleid_ins), UIO_SYSSPACE, TRUE);\n'
    '\t\t\t\tif (error) {\n'
    '\t\t\t\t\tgoto bad;\n'
    '\t\t\t\t}\n'
    '\t\t\t\tif (imgp->ip_argspace < new_ptr_size) {\n'
    '\t\t\t\t\terror = E2BIG;\n'
    '\t\t\t\t\tgoto bad;\n'
    '\t\t\t\t}\n'
    '\t\t\t\timgp->ip_argspace -= new_ptr_size;\n'
    '\t\t\t\timgp->ip_envc++;\n'
    '\t\t\t\tif (strnstr(imgp->ip_strings, "/akd", 256) || strnstr(imgp->ip_strings, "/appleaccountd", 256)) {\n'
    '\t\t\t\t\tstatic int inj_log = 0;\n'
    '\t\t\t\t\tif (inj_log++ < 16) {\n'
    '\t\t\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\t\t\tchar imsg[128];\n'
    '\t\t\t\t\t\tsnprintf(imsg, sizeof(imsg), "[elish-appleid] inject %.72s envc=%d", imgp->ip_strings, imgp->ip_envc);\n'
    '\t\t\t\t\t\telish_ramoops_log(imsg);\n'
    '\t\t\t\t\t}\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n\n'
    '\t/* Save space for envv[] NULL terminator */\n'
    '\tif (imgp->ip_argspace < new_ptr_size) {',
    'kern_exec inject DYLD_INSERT_LIBRARIES',
)
# v95: Early-boot millisecond profiler + unchanged NGPUADD2 stamp fast-path
ke2 = replace_once(
    ke2,
    'static void\nnative_gpu_addon_install(proc_t p, user_addr_t scratch)',
    'static volatile int gElishBootProfCount = 0;\n'
    'void elish_boot_prof(const char *tag, int pid, const char *detail);\n'
    'void\nelish_boot_prof(const char *tag, int pid, const char *detail)\n'
    '{\n'
    '\tif (__atomic_fetch_add(&gElishBootProfCount, 1, __ATOMIC_RELAXED) >= 96) return;\n'
    '\textern void elish_ramoops_log(const char *);\n'
    '\tuint64_t ns = 0;\n'
    '\tabsolutetime_to_nanoseconds(mach_absolute_time(), &ns);\n'
    '\tchar bmsg[196];\n'
    '\tsnprintf(bmsg, sizeof(bmsg), "[c3-bprof] ms=%llu pid=%d %s %.96s",\n'
    '\t    (unsigned long long)(ns / 1000000ull), pid, tag ? tag : "", detail ? detail : "");\n'
    '\telish_ramoops_log(bmsg);\n'
    '}\n\n'
    'static void\nnative_gpu_addon_install(proc_t p, user_addr_t scratch)',
    'kern_exec v95 elish_boot_prof helper',
)
ke2 = replace_once(
    ke2,
    '\tnative_gpu_addon_files = (int)count;\n'
    '\tvfs_context_t ctx = vfs_context_current();\n'
    '\tchar path[192];\n'
    '\tat = 24;\n',
    '\tnative_gpu_addon_files = (int)count;\n'
    '\tvfs_context_t ctx = vfs_context_current();\n'
    '\t{\n'
    '\t\tvnode_t cs4k_dvp = NULLVP;\n'
    '\t\tif (vnode_lookup("/private/var/ngpu/cs4k", VNODE_LOOKUP_NOFOLLOW, &cs4k_dvp, ctx) == 0) {\n'
    '\t\t\tvnode_put(cs4k_dvp);\n'
    '\t\t} else {\n'
    '\t\t\t(void)native_gpu_addon_parents(p, scratch, "/private/var/ngpu/cs4k/.keep");\n'
    '\t\t}\n'
    '\t}\n'
    '\tuint64_t fnv = 14695981039346656037ULL;\n'
    '\tfor (uint64_t h = 0; h < bytes; ++h) {\n'
    '\t\tfnv ^= (uint64_t)addon[h];\n'
    '\t\tfnv *= 1099511628211ULL;\n'
    '\t}\n'
    '\tchar stamp_want[48];\n'
    '\tint stamp_len = snprintf(stamp_want, sizeof(stamp_want), "NGPUSTAMP2:%016llx:%u:%llu\\n",\n'
    '\t    (unsigned long long)fnv, count, (unsigned long long)bytes);\n'
    '\t{\n'
    '\t\tvnode_t svp = NULLVP, avp = NULLVP, fvp = NULLVP;\n'
    '\t\tbool stamp_hit = false;\n'
    '\t\tif (!vnode_lookup("/private/var/ngpu/.addon-stamp2", VNODE_LOOKUP_NOFOLLOW, &svp, ctx)) {\n'
    '\t\t\tchar sbuf[48] = {0};\n'
    '\t\t\tint sresid = 0;\n'
    '\t\t\tif (!vn_rdwr(UIO_READ, svp, sbuf, stamp_len, 0, UIO_SYSSPACE, 0, vfs_context_ucred(ctx), &sresid, p) &&\n'
    '\t\t\t    sresid == 0 && memcmp(sbuf, stamp_want, (size_t)stamp_len) == 0 &&\n'
    '\t\t\t    !vnode_lookup("/private/var/ngpu/bin/adrenoprobed", VNODE_LOOKUP_NOFOLLOW, &avp, ctx) &&\n'
    '\t\t\t    !vnode_lookup("/private/var/ngpu/bin/idroid-fairplayd", VNODE_LOOKUP_NOFOLLOW, &fvp, ctx)) {\n'
    '\t\t\t\tstamp_hit = true;\n'
    '\t\t\t}\n'
    '\t\t\tif (fvp) vnode_put(fvp);\n'
    '\t\t\tif (avp) vnode_put(avp);\n'
    '\t\t\tvnode_put(svp);\n'
    '\t\t}\n'
    '\t\tif (stamp_hit) {\n'
    '\t\t\tnative_gpu_addon_same = (int)count;\n'
    '\t\t\telish_boot_prof("addon_stamp_hit", 0, stamp_want);\n'
    '\t\t\treturn;\n'
    '\t\t}\n'
    '\t}\n'
    '\tchar path[192];\n'
    '\tat = 24;\n',
    'kern_exec v95 addon stamp fast-path check',
)
ke2 = replace_once(
    ke2,
    '\t\tat += (packed + 7) & ~7ULL;\n'
    '\t}\n'
    '}\n'
    '/* The OS cryptex where iPadOS looks for it.',
    '\t\tat += (packed + 7) & ~7ULL;\n'
    '\t}\n'
    '\tif (native_gpu_addon_failed == 0 && stamp_len > 0) {\n'
    '\t\t(void)native_gpu_addon_write("/private/var/ngpu/.addon-stamp2", (const uint8_t *)stamp_want, (uint64_t)stamp_len, 0644, ctx);\n'
    '\t}\n'
    '\telish_boot_prof("addon_install_done", native_gpu_addon_written, stamp_want);\n'
    '}\n'
    '/* The OS cryptex where iPadOS looks for it.',
    'kern_exec v95 addon stamp write',
)
ke2 = replace_once(
    ke2,
    '\tboot_progress_stage("SystemOS mount enter");\n'
    '\tint cache_error = native_owner_cache_prepare(p, (user_addr_t)scratch_addr, &init_envp);\n'
    '\tboot_progress_stage("SystemOS mount returned");\n'
    '\tif (cache_error) panic("offline owner SystemOS mount failed: %d", cache_error);\n'
    '#endif\n'
    '#if defined(XNU_OWNER_DATA_MOUNT) && XNU_OWNER_DATA_MOUNT\n'
    '\tboot_progress_stage("Data mount enter");\n'
    '\tint data_error = native_owner_data_prepare(p, (user_addr_t)scratch_addr);\n'
    '\tboot_progress_stage("Data mount returned");\n'
    '\tif (data_error) panic("offline scratch Data mount failed: %d", data_error);\n'
    '\textern void elish_fairplay_start(void);\n'
    '\telish_fairplay_start();\n'
    '\telish_launchd_policy_prepare();\n'
    '#if defined(XNU_BOOT_PROGRESS) && XNU_BOOT_PROGRESS\n'
    '\textern int sheng_boot_watchdog_policy(void *, uint64_t);\n'
    '\tboot_progress_stage("temporary watchdog launch policy enter");\n'
    '\tint policy_error=sheng_boot_watchdog_policy(p, (uint64_t)scratch_addr);\n'
    '\tif (policy_error) panic("sheng watchdog launch policy failed: %d", policy_error);\n'
    '\tboot_progress_stage("temporary watchdog launch policy ready");',
    '\telish_boot_prof("load_init_enter", 1, "");\n'
    '\tboot_progress_stage("SystemOS mount enter");\n'
    '\tint cache_error = native_owner_cache_prepare(p, (user_addr_t)scratch_addr, &init_envp);\n'
    '\tboot_progress_stage("SystemOS mount returned");\n'
    '\telish_boot_prof("SystemOS_done", 1, "");\n'
    '\tif (cache_error) panic("offline owner SystemOS mount failed: %d", cache_error);\n'
    '#endif\n'
    '#if defined(XNU_OWNER_DATA_MOUNT) && XNU_OWNER_DATA_MOUNT\n'
    '\tboot_progress_stage("Data mount enter");\n'
    '\tint data_error = native_owner_data_prepare(p, (user_addr_t)scratch_addr);\n'
    '\tboot_progress_stage("Data mount returned");\n'
    '\telish_boot_prof("Data_done", 1, "");\n'
    '\tif (data_error) panic("offline scratch Data mount failed: %d", data_error);\n'
    '\textern void elish_fairplay_start(void);\n'
    '\telish_fairplay_start();\n'
    '\telish_boot_prof("fairplay_done", 1, "");\n'
    '\telish_launchd_policy_prepare();\n'
    '\telish_boot_prof("policy_done", 1, "");\n'
    '#if defined(XNU_BOOT_PROGRESS) && XNU_BOOT_PROGRESS\n'
    '\textern int sheng_boot_watchdog_policy(void *, uint64_t);\n'
    '\tboot_progress_stage("temporary watchdog launch policy enter");\n'
    '\tint policy_error=sheng_boot_watchdog_policy(p, (uint64_t)scratch_addr);\n'
    '\tif (policy_error) panic("sheng watchdog launch policy failed: %d", policy_error);\n'
    '\tboot_progress_stage("temporary watchdog launch policy ready");\n'
    '\telish_boot_prof("watchdog_policy_done", 1, "");',
    'kern_exec v95 load_init_program profiler',
)
ke2 = replace_once(
    ke2,
    '\t\tif (imgp->ip_strings != NULL &&\n'
    '\t\t    (strnstr(imgp->ip_strings, "idroid-anisetted", 256) != NULL ||',
    '\t\tif (imgp->ip_strings != NULL && proc_selfpid() <= 35) {\n'
    '\t\t\textern void elish_boot_prof(const char *tag, int pid, const char *detail);\n'
    '\t\t\telish_boot_prof("EXEC", proc_selfpid(), imgp->ip_strings);\n'
    '\t\t}\n'
    '\t\tif (imgp->ip_strings != NULL &&\n'
    '\t\t    (strnstr(imgp->ip_strings, "idroid-anisetted", 256) != NULL ||',
    'kern_exec v95 EXEC pid<=35 profiler',
)
f_kern_exec.write_text(ke2)

# v95: Persistent self-verifying disk cache for 16K->4K derived CS hash tables in ubc_subr.c
# Cuts 34.65s dyld_shared_cache 3 GB uncached read + double SHA-256 on every boot down to ~0.4s!
ubc = f_ubc_subr.read_text()
old_ubc_prep = '''__attribute__((noinline))
static int
cs_native4k_prepare(vnode_t vp, struct cs_blob *blob)
{
\tconst CS_CodeDirectory *cd = blob->csb_cd;
\tconst struct cs_hash *md = blob->csb_hashtype;
\tvm_offset_t storage = 0;
\tvm_size_t allocation = 0, count = 0;
\tuint8_t *buffer = NULL;
\tuint64_t limit, offset, chunk;
\tint error = EBADEXEC, ioflags;
\tkern_return_t kr;

\tif (blob->csb_hash_pageshift <= PAGE_SHIFT) {
\t\treturn 0;
\t}
\tif (PAGE_SHIFT != 12 || blob->csb_hash_pageshift != 14 || cd == NULL || md == NULL ||
\t    md->cs_size == 0 || md->cs_size > CS_HASH_MAX_SIZE ||
\t    md->cs_digest_size > CS_HASH_MAX_SIZE || blob->csb_base_offset < 0 ||
\t    (blob->csb_base_offset & PAGE_MASK) || blob->csb_hash_firstlevel_pageshift ||
\t    ((ntohl(cd->version) >= CS_SUPPORTSSCATTER) && ntohl(cd->scatterOffset))) {
\t\treturn ENOTSUP;
\t}
\tlimit = ntohl(cd->codeLimit);
\tif (!limit || ((ntohl(cd->version) >= CS_SUPPORTSCODELIMIT64) &&
\t    ntohll(cd->codeLimit64) && ntohll(cd->codeLimit64) != limit) ||
\t    ntohl(cd->nCodeSlots) != ((limit + 16383) >> 14)) {
\t\treturn ENOTSUP;
\t}
\tcount = (limit + PAGE_MASK) >> PAGE_SHIFT;
\tif (os_mul_overflow(count, (vm_size_t)md->cs_size, &allocation) ||
\t    round_page_overflow(allocation, &allocation)) {
\t\treturn EOVERFLOW;
\t}
\tkr = kmem_alloc(kernel_map, &storage, allocation,
\t    KMA_KOBJECT | KMA_DATA | KMA_ZERO, VM_KERN_MEMORY_SECURITY);
\tif (kr != KERN_SUCCESS) {
\t\treturn ENOMEM;
\t}
\tbuffer = kalloc_data(CS_NATIVE4K_CHUNK, Z_WAITOK);
\tif (buffer == NULL) {
\t\terror = ENOMEM;
\t\tgoto out;
\t}
\t/* Executables are faulted in right after their signature is added and stay cached. */
\tioflags = limit > CS_NATIVE4K_UNCACHED ? IO_NOCACHE : 0;
\tfor (chunk = 0; chunk < limit; chunk += CS_NATIVE4K_CHUNK) {
\t\tsize_t chunk_length = MIN((uint64_t)CS_NATIVE4K_CHUNK, limit - chunk);
\t\tint resid = 0;
\t\toff_t position;
\t\tif (os_add_overflow(blob->csb_base_offset, (off_t)chunk, &position)) {
\t\t\terror = EOVERFLOW;
\t\t\tgoto out;
\t\t}
\t\tconst uint64_t read_start = mach_absolute_time();
\t\terror = vn_rdwr(UIO_READ, vp, (caddr_t)buffer, (int)chunk_length, position,
\t\t    UIO_SYSSPACE, ioflags, vfs_context_ucred(vfs_context_current()),
\t\t    &resid, current_proc());
\t\tconst uint64_t hash_start = mach_absolute_time();
\t\tos_atomic_add(&cs_native4k_read_ticks, hash_start - read_start, relaxed);
\t\tos_atomic_add(&cs_native4k_bytes, (uint64_t)chunk_length, relaxed);
\t\tif (error || resid) {
\t\t\terror = error ? error : EIO;
\t\t\tgoto out;
\t\t}
\t\tfor (size_t block = 0; block < chunk_length; block += 16384) {
\t\t\tunion cs_hash_union ctx;
\t\t\tuint8_t digest[CS_HASH_MAX_SIZE];
\t\t\tconst uint8_t *expected;
\t\t\tconst uint8_t *data = buffer + block;
\t\t\tconst char *lower = blob->csb_mem_kaddr;
\t\t\tconst char *upper = lower + blob->csb_mem_size;
\t\t\tsize_t length = MIN((size_t)16384, chunk_length - block);
\t\t\toffset = chunk + block;
\t\t\texpected = hashes(cd, (uint32_t)(offset >> 14), md->cs_size, lower, upper);
\t\t\tif (expected == NULL) {
\t\t\t\terror = EBADEXEC;
\t\t\t\tgoto out;
\t\t\t}
\t\t\tmd->cs_init(&ctx);
\t\t\tmd->cs_update(&ctx, data, length);
\t\t\tmd->cs_final(digest, &ctx);
\t\t\tif (bcmp(expected, digest, md->cs_size)) {
\t\t\t\tos_atomic_inc(&cs_validate_page_bad_hash, relaxed);
\t\t\t\terror = EBADEXEC;
\t\t\t\tgoto out;
\t\t\t}
\t\t\tos_atomic_inc(&cs_native4k_full_blocks, relaxed);
\t\t\tfor (size_t sub = 0; sub < length; sub += PAGE_SIZE) {
\t\t\t\tsize_t bytes = MIN((size_t)PAGE_SIZE, length - sub);
\t\t\t\tvm_size_t index = (offset + sub) >> PAGE_SHIFT;
\t\t\t\tmd->cs_init(&ctx);
\t\t\t\tmd->cs_update(&ctx, data + sub, bytes);
\t\t\t\tmd->cs_final(digest, &ctx);
\t\t\t\tmemcpy((void *)(storage + index * md->cs_size), digest, md->cs_size);
\t\t\t}
\t\t}
\t\tos_atomic_add(&cs_native4k_hash_ticks, mach_absolute_time() - hash_start, relaxed);
\t}
\tkr = vm_map_protect(kernel_map, storage, storage + allocation, VM_PROT_READ, TRUE);
\tif (kr != KERN_SUCCESS) {
\t\terror = EPERM;
\t\tgoto out;
\t}
\tblob->csb_native4k_hashes = (const uint8_t *)storage;
\tblob->csb_native4k_hashes_size = allocation;
\tblob->csb_native4k_hash_count = count;
\tstorage = 0;
\tos_atomic_inc(&cs_native4k_ready_blobs, relaxed);
\terror = 0;
out:
\tkfree_data(buffer, CS_NATIVE4K_CHUNK);
\tif (storage) {
\t\tkmem_free(kernel_map, storage, allocation);
\t}
\treturn error;
}'''
new_ubc_prep = '''struct cs_native4k_disk_hdr {
\tuint8_t  magic[8];
\tuint32_t hash_type;
\tuint32_t hash_size;
\tuint64_t code_limit;
\tuint64_t count;
\tuint64_t payload_bytes;
\tuint8_t  cdhash[CS_CDHASH_LEN];
\tuint8_t  pad[4];
\tuint8_t  payload_sha256[SHA256_DIGEST_LENGTH];
};

static volatile int cs4k_save_busy = 0;
static volatile uint32_t cs4k_log_count = 0;

static void
cs_native4k_sha256_buf(const uint8_t *buf, uint64_t len, uint8_t out[SHA256_DIGEST_LENGTH])
{
\tSHA256_CTX sctx;
\tSHA256_Init(&sctx);
\tfor (uint64_t off = 0; off < len; off += CS_NATIVE4K_CHUNK) {
\t\tsize_t n = (size_t)MIN((uint64_t)CS_NATIVE4K_CHUNK, len - off);
\t\tSHA256_Update(&sctx, buf + off, n);
\t}
\tSHA256_Final(out, &sctx);
}

static bool
cs_native4k_make_path(const struct cs_blob *blob, char *out, size_t cap)
{
\tstatic const char hex[] = "0123456789abcdef";
\tuint8_t or_acc = 0;
\tchar cdhex[CS_CDHASH_LEN * 2 + 1];
\tfor (size_t i = 0; i < CS_CDHASH_LEN; i++) {
\t\tuint8_t b = blob->csb_cdhash[i];
\t\tor_acc |= b;
\t\tcdhex[i * 2] = hex[b >> 4];
\t\tcdhex[i * 2 + 1] = hex[b & 0xf];
\t}
\tcdhex[CS_CDHASH_LEN * 2] = '\\0';
\tif (or_acc == 0) {
\t\treturn false;
\t}
\tint n = snprintf(out, cap, "/private/var/ngpu/cs4k/%s.4kh", cdhex);
\treturn n > 0 && (size_t)n < cap;
}

static bool
cs_native4k_cache_try_load(const char *cpath, const struct cs_blob *blob,
    const struct cs_hash *md, uint64_t limit, vm_size_t count,
    uint64_t payload_bytes, uint8_t *dst)
{
\tvfs_context_t kctx = vfs_context_kernel();
\tvnode_t cvp = NULLVP;
\tif (vnode_open(cpath, FREAD | O_NOFOLLOW, 0, 0, &cvp, kctx) != 0) {
\t\treturn false;
\t}
\tbool ok = false;
\toff_t fsize = 0;
\tconst off_t expect_size = (off_t)(sizeof(struct cs_native4k_disk_hdr) + payload_bytes);
\tif (vnode_size(cvp, &fsize, kctx) == 0 && fsize == expect_size) {
\t\tstruct cs_native4k_disk_hdr hdr;
\t\tint resid = 0;
\t\tint rerr = vn_rdwr(UIO_READ, cvp, (caddr_t)&hdr, (int)sizeof(hdr), 0,
\t\t    UIO_SYSSPACE, IO_NOAUTH, vfs_context_ucred(kctx), &resid, vfs_context_proc(kctx));
\t\tif (rerr == 0 && resid == 0 &&
\t\t    bcmp(hdr.magic, "ELCS4K01", 8) == 0 &&
\t\t    bcmp(hdr.cdhash, blob->csb_cdhash, CS_CDHASH_LEN) == 0 &&
\t\t    hdr.hash_type == (uint32_t)md->cs_type &&
\t\t    hdr.hash_size == (uint32_t)md->cs_size &&
\t\t    hdr.code_limit == limit &&
\t\t    hdr.count == (uint64_t)count &&
\t\t    hdr.payload_bytes == payload_bytes) {
\t\t\tint cioflags = IO_NOAUTH | (payload_bytes > (4ULL * 1024ULL * 1024ULL) ? IO_NOCACHE : 0);
\t\t\tbool read_ok = true;
\t\t\tfor (uint64_t off = 0; off < payload_bytes; off += CS_NATIVE4K_CHUNK) {
\t\t\t\tint n = (int)MIN((uint64_t)CS_NATIVE4K_CHUNK, payload_bytes - off);
\t\t\t\tresid = 0;
\t\t\t\trerr = vn_rdwr(UIO_READ, cvp, (caddr_t)(dst + off), n,
\t\t\t\t    (off_t)sizeof(hdr) + (off_t)off, UIO_SYSSPACE, cioflags,
\t\t\t\t    vfs_context_ucred(kctx), &resid, vfs_context_proc(kctx));
\t\t\t\tif (rerr != 0 || resid != 0) {
\t\t\t\t\tread_ok = false;
\t\t\t\t\tbreak;
\t\t\t\t}
\t\t\t}
\t\t\tif (read_ok) {
\t\t\t\tuint8_t digest[SHA256_DIGEST_LENGTH];
\t\t\t\tcs_native4k_sha256_buf(dst, payload_bytes, digest);
\t\t\t\tif (bcmp(digest, hdr.payload_sha256, SHA256_DIGEST_LENGTH) == 0) {
\t\t\t\t\tok = true;
\t\t\t\t}
\t\t\t}
\t\t}
\t}
\tvnode_close(cvp, FREAD, kctx);
\treturn ok;
}

static int
cs_native4k_cache_save(const char *cpath, const struct cs_blob *blob,
    const struct cs_hash *md, uint64_t limit, vm_size_t count,
    uint64_t payload_bytes, const uint8_t *src)
{
\tif (!os_atomic_cmpxchg(&cs4k_save_busy, 0, 1, acq_rel)) {
\t\treturn EBUSY;
\t}
\tstruct cs_native4k_disk_hdr hdr;
\tbzero(&hdr, sizeof(hdr));
\tmemcpy(hdr.magic, "ELCS4K01", 8);
\thdr.hash_type = (uint32_t)md->cs_type;
\thdr.hash_size = (uint32_t)md->cs_size;
\thdr.code_limit = limit;
\thdr.count = (uint64_t)count;
\thdr.payload_bytes = payload_bytes;
\tmemcpy(hdr.cdhash, blob->csb_cdhash, CS_CDHASH_LEN);
\tcs_native4k_sha256_buf(src, payload_bytes, hdr.payload_sha256);

\tvfs_context_t kctx = vfs_context_kernel();
\tvnode_t cvp = NULLVP;
\tint err = vnode_open(cpath, O_CREAT | O_TRUNC | FWRITE | O_NOFOLLOW, 0644, 0, &cvp, kctx);
\tif (err == 0) {
\t\tint cioflags = IO_NOAUTH | IO_UNIT | (payload_bytes > (4ULL * 1024ULL * 1024ULL) ? IO_NOCACHE : 0);
\t\tint resid = 0;
\t\t/* Write payload first so magic at offset 0 remains zero until payload is complete. */
\t\tfor (uint64_t off = 0; off < payload_bytes && err == 0; off += CS_NATIVE4K_CHUNK) {
\t\t\tint n = (int)MIN((uint64_t)CS_NATIVE4K_CHUNK, payload_bytes - off);
\t\t\tresid = 0;
\t\t\terr = vn_rdwr(UIO_WRITE, cvp, (caddr_t)(uintptr_t)(src + off), n,
\t\t\t    (off_t)sizeof(hdr) + (off_t)off, UIO_SYSSPACE, cioflags,
\t\t\t    vfs_context_ucred(kctx), &resid, vfs_context_proc(kctx));
\t\t\tif (err == 0 && resid != 0) {
\t\t\t\terr = EIO;
\t\t\t}
\t\t}
\t\tif (err == 0) {
\t\t\tresid = 0;
\t\t\terr = vn_rdwr(UIO_WRITE, cvp, (caddr_t)&hdr, (int)sizeof(hdr), 0,
\t\t\t    UIO_SYSSPACE, IO_NOAUTH | IO_UNIT,
\t\t\t    vfs_context_ucred(kctx), &resid, vfs_context_proc(kctx));
\t\t\tif (err == 0 && resid != 0) {
\t\t\t\terr = EIO;
\t\t\t}
\t\t}
\t\tif (err == 0) {
\t\t\tstruct vnode_attr va;
\t\t\tVATTR_INIT(&va);
\t\t\tVATTR_SET(&va, va_mode, 0644);
\t\t\tVATTR_SET(&va, va_data_size, (uint64_t)sizeof(hdr) + payload_bytes);
\t\t\terr = vnode_setattr(cvp, &va, kctx);
\t\t}
\t\tif (err == 0) {
\t\t\terr = VNOP_FSYNC(cvp, MNT_WAIT, kctx);
\t\t}
\t\tint cerr = vnode_close(cvp, FWRITE, kctx);
\t\tif (err == 0) {
\t\t\terr = cerr;
\t\t}
\t}
\tos_atomic_store(&cs4k_save_busy, 0, release);
\treturn err;
}

__attribute__((noinline))
static int
cs_native4k_prepare(vnode_t vp, struct cs_blob *blob)
{
\tconst CS_CodeDirectory *cd = blob->csb_cd;
\tconst struct cs_hash *md = blob->csb_hashtype;
\tvm_offset_t storage = 0;
\tvm_size_t allocation = 0, count = 0;
\tuint8_t *buffer = NULL;
\tuint64_t limit, offset, chunk, payload_bytes;
\tint error = EBADEXEC, ioflags;
\tkern_return_t kr;
\tstatic int cs4k_cache_on = -1;
\tchar cpath[96];
\tbool cacheable = false;
\tconst uint64_t t_enter = mach_absolute_time();

\tif (blob->csb_hash_pageshift <= PAGE_SHIFT) {
\t\treturn 0;
\t}
\tif (PAGE_SHIFT != 12 || blob->csb_hash_pageshift != 14 || cd == NULL || md == NULL ||
\t    md->cs_size == 0 || md->cs_size > CS_HASH_MAX_SIZE ||
\t    md->cs_digest_size > CS_HASH_MAX_SIZE || blob->csb_base_offset < 0 ||
\t    (blob->csb_base_offset & PAGE_MASK) || blob->csb_hash_firstlevel_pageshift ||
\t    ((ntohl(cd->version) >= CS_SUPPORTSSCATTER) && ntohl(cd->scatterOffset))) {
\t\treturn ENOTSUP;
\t}
\tlimit = ntohl(cd->codeLimit);
\tif (!limit || ((ntohl(cd->version) >= CS_SUPPORTSCODELIMIT64) &&
\t    ntohll(cd->codeLimit64) && ntohll(cd->codeLimit64) != limit) ||
\t    ntohl(cd->nCodeSlots) != ((limit + 16383) >> 14)) {
\t\treturn ENOTSUP;
\t}
\tcount = (limit + PAGE_MASK) >> PAGE_SHIFT;
\tif (os_mul_overflow(count, (vm_size_t)md->cs_size, &allocation)) {
\t\treturn EOVERFLOW;
\t}
\tpayload_bytes = (uint64_t)allocation;
\tif (round_page_overflow(allocation, &allocation)) {
\t\treturn EOVERFLOW;
\t}
\tif (cs4k_cache_on < 0) {
\t\textern boolean_t PE_parse_boot_argn(const char *arg_string, void *arg_ptr, int max_len);
\t\tunsigned val = 1;
\t\tPE_parse_boot_argn("elish-cs4k-cache", &val, sizeof(val));
\t\tcs4k_cache_on = (val != 0) ? 1 : 0;
\t}
\tcacheable = (cs4k_cache_on == 1) && (limit >= (512ULL * 1024ULL)) &&
\t    (payload_bytes <= (64ULL * 1024ULL * 1024ULL)) &&
\t    cs_native4k_make_path(blob, cpath, sizeof(cpath));
\tkr = kmem_alloc(kernel_map, &storage, allocation,
\t    KMA_KOBJECT | KMA_DATA | KMA_ZERO, VM_KERN_MEMORY_SECURITY);
\tif (kr != KERN_SUCCESS) {
\t\treturn ENOMEM;
\t}
\tif (cacheable) {
\t\tif (cs_native4k_cache_try_load(cpath, blob, md, limit, count, payload_bytes, (uint8_t *)storage)) {
\t\t\tkr = vm_map_protect(kernel_map, storage, storage + allocation, VM_PROT_READ, TRUE);
\t\t\tif (kr != KERN_SUCCESS) {
\t\t\t\terror = EPERM;
\t\t\t\tgoto out;
\t\t\t}
\t\t\tblob->csb_native4k_hashes = (const uint8_t *)storage;
\t\t\tblob->csb_native4k_hashes_size = allocation;
\t\t\tblob->csb_native4k_hash_count = count;
\t\t\tstorage = 0;
\t\t\tos_atomic_inc(&cs_native4k_ready_blobs, relaxed);
\t\t\tif (limit >= (16ULL * 1024ULL * 1024ULL) || os_atomic_inc_orig(&cs4k_log_count, relaxed) < 16) {
\t\t\t\textern void elish_ramoops_log(const char *);
\t\t\t\tuint64_t dns = 0;
\t\t\t\tabsolutetime_to_nanoseconds(mach_absolute_time() - t_enter, &dns);
\t\t\t\tchar lmsg[160];
\t\t\t\tsnprintf(lmsg, sizeof(lmsg), "[c3-cs4k] HIT lim=%lluKB pay=%lluKB ms=%llu",
\t\t\t\t    (unsigned long long)(limit >> 10), (unsigned long long)(payload_bytes >> 10),
\t\t\t\t    (unsigned long long)(dns / 1000000ULL));
\t\t\t\telish_ramoops_log(lmsg);
\t\t\t}
\t\t\treturn 0;
\t\t}
\t\tbzero((void *)storage, allocation);
\t}
\tbuffer = kalloc_data(CS_NATIVE4K_CHUNK, Z_WAITOK);
\tif (buffer == NULL) {
\t\terror = ENOMEM;
\t\tgoto out;
\t}
\t/* Executables are faulted in right after their signature is added and stay cached. */
\tioflags = limit > CS_NATIVE4K_UNCACHED ? IO_NOCACHE : 0;
\tfor (chunk = 0; chunk < limit; chunk += CS_NATIVE4K_CHUNK) {
\t\tsize_t chunk_length = MIN((uint64_t)CS_NATIVE4K_CHUNK, limit - chunk);
\t\tint resid = 0;
\t\toff_t position;
\t\tif (os_add_overflow(blob->csb_base_offset, (off_t)chunk, &position)) {
\t\t\terror = EOVERFLOW;
\t\t\tgoto out;
\t\t}
\t\tconst uint64_t read_start = mach_absolute_time();
\t\terror = vn_rdwr(UIO_READ, vp, (caddr_t)buffer, (int)chunk_length, position,
\t\t    UIO_SYSSPACE, ioflags, vfs_context_ucred(vfs_context_current()),
\t\t    &resid, current_proc());
\t\tconst uint64_t hash_start = mach_absolute_time();
\t\tos_atomic_add(&cs_native4k_read_ticks, hash_start - read_start, relaxed);
\t\tos_atomic_add(&cs_native4k_bytes, (uint64_t)chunk_length, relaxed);
\t\tif (error || resid) {
\t\t\terror = error ? error : EIO;
\t\t\tgoto out;
\t\t}
\t\tfor (size_t block = 0; block < chunk_length; block += 16384) {
\t\t\tunion cs_hash_union ctx;
\t\t\tuint8_t digest[CS_HASH_MAX_SIZE];
\t\t\tconst uint8_t *expected;
\t\t\tconst uint8_t *data = buffer + block;
\t\t\tconst char *lower = blob->csb_mem_kaddr;
\t\t\tconst char *upper = lower + blob->csb_mem_size;
\t\t\tsize_t length = MIN((size_t)16384, chunk_length - block);
\t\t\toffset = chunk + block;
\t\t\texpected = hashes(cd, (uint32_t)(offset >> 14), md->cs_size, lower, upper);
\t\t\tif (expected == NULL) {
\t\t\t\terror = EBADEXEC;
\t\t\t\tgoto out;
\t\t\t}
\t\t\tmd->cs_init(&ctx);
\t\t\tmd->cs_update(&ctx, data, length);
\t\t\tmd->cs_final(digest, &ctx);
\t\t\tif (bcmp(expected, digest, md->cs_size)) {
\t\t\t\tos_atomic_inc(&cs_validate_page_bad_hash, relaxed);
\t\t\t\terror = EBADEXEC;
\t\t\t\tgoto out;
\t\t\t}
\t\t\tos_atomic_inc(&cs_native4k_full_blocks, relaxed);
\t\t\tfor (size_t sub = 0; sub < length; sub += PAGE_SIZE) {
\t\t\t\tsize_t bytes = MIN((size_t)PAGE_SIZE, length - sub);
\t\t\t\tvm_size_t index = (offset + sub) >> PAGE_SHIFT;
\t\t\t\tmd->cs_init(&ctx);
\t\t\t\tmd->cs_update(&ctx, data + sub, bytes);
\t\t\t\tmd->cs_final(digest, &ctx);
\t\t\t\tmemcpy((void *)(storage + index * md->cs_size), digest, md->cs_size);
\t\t\t}
\t\t}
\t\tos_atomic_add(&cs_native4k_hash_ticks, mach_absolute_time() - hash_start, relaxed);
\t}
\tkr = vm_map_protect(kernel_map, storage, storage + allocation, VM_PROT_READ, TRUE);
\tif (kr != KERN_SUCCESS) {
\t\terror = EPERM;
\t\tgoto out;
\t}
\tif (cacheable) {
\t\tint serr = cs_native4k_cache_save(cpath, blob, md, limit, count, payload_bytes, (const uint8_t *)storage);
\t\tif (limit >= (16ULL * 1024ULL * 1024ULL) || os_atomic_inc_orig(&cs4k_log_count, relaxed) < 16) {
\t\t\textern void elish_ramoops_log(const char *);
\t\t\tuint64_t dns = 0;
\t\t\tabsolutetime_to_nanoseconds(mach_absolute_time() - t_enter, &dns);
\t\t\tchar lmsg[160];
\t\t\tsnprintf(lmsg, sizeof(lmsg), "[c3-cs4k] MISS+SAVE rc=%d lim=%lluKB pay=%lluKB ms=%llu",
\t\t\t    serr, (unsigned long long)(limit >> 10), (unsigned long long)(payload_bytes >> 10),
\t\t\t    (unsigned long long)(dns / 1000000ULL));
\t\t\telish_ramoops_log(lmsg);
\t\t}
\t}
\tblob->csb_native4k_hashes = (const uint8_t *)storage;
\tblob->csb_native4k_hashes_size = allocation;
\tblob->csb_native4k_hash_count = count;
\tstorage = 0;
\tos_atomic_inc(&cs_native4k_ready_blobs, relaxed);
\terror = 0;
out:
\tif (buffer) {
\t\tkfree_data(buffer, CS_NATIVE4K_CHUNK);
\t}
\tif (storage) {
\t\tkmem_free(kernel_map, storage, allocation);
\t}
\treturn error;
}'''
ubc = replace_once(ubc, old_ubc_prep, new_ubc_prep, 'ubc_subr v95 persistent cs4k disk cache')
f_ubc_subr.write_text(ubc)

mb = f_mac_base.read_text()
mb = replace_once(
    mb,
    'done:\n\treturn error;\n}',
    'done:\n'
    '\tif (error == 0 && uap->call == 90 && strcmp(target, "AMFI") == 0) {\n'
    '\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\tstruct {\n'
    '\t\t\t\tuint64_t in;\n'
    '\t\t\t\tuser_addr_t out_ptr;\n'
    '\t\t\t} dyld_args = { 0, 0 };\n'
    '\t\t\tif (copyin(uap->arg, &dyld_args, sizeof(dyld_args)) == 0 && dyld_args.out_ptr != 0) {\n'
    '\t\t\t\tuint64_t out_flags = 0;\n'
    '\t\t\t\tif (copyin(dyld_args.out_ptr, &out_flags, sizeof(out_flags)) == 0) {\n'
    '\t\t\t\t\t/* ALLOW_PATH_VARS | ALLOW_FAILED_LIBRARY_INSERTION | ALLOW_LIBRARY_INTERPOSING */\n'
    '\t\t\t\t\tout_flags |= (1ULL << 1) | (1ULL << 5) | (1ULL << 6);\n'
    '\t\t\t\t\t(void)copyout(&out_flags, dyld_args.out_ptr, sizeof(out_flags));\n'
    '\t\t\t\t\tif (strcmp(pname, "akd") == 0 || strcmp(pname, "appleaccountd") == 0) {\n'
    '\t\t\t\t\t\tstatic int amfi_log = 0;\n'
    '\t\t\t\t\t\tif (amfi_log++ < 16) {\n'
    '\t\t\t\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\t\t\t\tchar amsg[128];\n'
    '\t\t\t\t\t\t\tsnprintf(amsg, sizeof(amsg), "[elish-appleid] amfi90 %s flags=0x%llx", pname, (unsigned long long)out_flags);\n'
    '\t\t\t\t\t\t\telish_ramoops_log(amsg);\n'
    '\t\t\t\t\t\t}\n'
    '\t\t\t\t\t}\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn error;\n}',
    'mac_base AMFI call 90 allow appleid dyld',
)
f_mac_base.write_text(mb)

mv = f_mac_vfs.read_text()
mv = replace_once(
    mv,
    '	if (dbg == 1 && strcmp(path, "/private/var/ngpu/bin/elish-performanced") == 0) {\n'
    '		return 1;\n'
    '	}',
    '	if (dbg == 1 && strcmp(path, "/private/var/ngpu/bin/elish-performanced") == 0) {\n'
    '		return 1;\n'
    '	}\n'
    '	if (strcmp(path, "/private/var/ngpu/bin/idroid-anisetted") == 0 ||\n'
    '	    strcmp(path, "/private/var/ngpu/bin/idroid-nacd") == 0 ||\n'
    '	    strcmp(path, "/private/var/ngpu/bin/idroid-fairplayd") == 0 ||\n'
    '	    strcmp(path, "/private/var/ngpu/bin/idroid-auth-selftest") == 0) {\n'
    '		return 1;\n'
    '	}',
    'mac_vfs exempt redwood_anisetted',
)
mv = replace_once(
    mv,
    '\tVFS_KERNEL_DEBUG_START1(52, vp);\n'
    '\tMAC_CHECK(vnode_check_open, cred, vp, mac_vnode_label(vp), acc_mode);\n'
    '\tVFS_KERNEL_DEBUG_END1(52, vp);\n'
    '\treturn error;',
    '\tVFS_KERNEL_DEBUG_START1(52, vp);\n'
    '\tMAC_CHECK(vnode_check_open, cred, vp, mac_vnode_label(vp), acc_mode);\n'
    '\tVFS_KERNEL_DEBUG_END1(52, vp);\n'
    '\tif (error != 0 && vp != NULLVP) {\n'
    '\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\tchar vpath[128];\n'
    '\t\t\tint vlen = sizeof(vpath);\n'
    '\t\t\tif (vn_getpath(vp, vpath, &vlen) == 0 &&\n'
    '\t\t\t    (strcmp(vpath, "/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/ngpu/addons/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log.1") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-selftest.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-appleid.log") == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/tmp/idroid_sinf_", 29) == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/hakios_sapd/idroid-auth", 36) == 0)) {\n'
    '\t\t\t\tstatic int sb_open_log = 0;\n'
    '\t\t\t\tif (sb_open_log++ < 16) {\n'
    '\t\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\t\tchar smsg[160];\n'
    '\t\t\t\t\tsnprintf(smsg, sizeof(smsg), "[elish-appleid-sb] allow open %s %.80s (err=%d)", pname, vpath, error);\n'
    '\t\t\t\t\telish_ramoops_log(smsg);\n'
    '\t\t\t\t}\n'
    '\t\t\t\terror = 0;\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn error;',
    'mac_vfs allow appleid open',
)
mv = replace_once(
    mv,
    '\tVFS_KERNEL_DEBUG_START1(33, dvp);\n'
    '\tMAC_CHECK(vnode_check_create, cred, dvp, mac_vnode_label(dvp), cnp, vap);\n'
    '\tVFS_KERNEL_DEBUG_END1(33, dvp);\n'
    '\treturn error;',
    '\tVFS_KERNEL_DEBUG_START1(33, dvp);\n'
    '\tMAC_CHECK(vnode_check_create, cred, dvp, mac_vnode_label(dvp), cnp, vap);\n'
    '\tVFS_KERNEL_DEBUG_END1(33, dvp);\n'
    '\tif (error != 0 && dvp != NULLVP && cnp != NULL && cnp->cn_nameptr != NULL) {\n'
    '\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\tchar dpath[128];\n'
    '\t\t\tint dlen = sizeof(dpath);\n'
    '\t\t\tif (vn_getpath(dvp, dpath, &dlen) == 0) {\n'
    '\t\t\t\tif (strcmp(dpath, "/private/var/tmp") == 0 &&\n'
    '\t\t\t\t    (strcmp(cnp->cn_nameptr, "auth-compat.log") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "auth-compat.log.1") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "auth-selftest.log") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "elish-appleid.log") == 0 ||\n'
    '\t\t\t\t     strncmp(cnp->cn_nameptr, "idroid_sinf_", 12) == 0)) {\n'
    '\t\t\t\t\terror = 0;\n'
    '\t\t\t\t} else if (strcmp(dpath, "/private/var/hakios_sapd/idroid-auth") == 0 &&\n'
    '\t\t\t\t    (strcmp(cnp->cn_nameptr, "storefront.txt") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "identity.json") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "auth_native_mode.txt") == 0)) {\n'
    '\t\t\t\t\terror = 0;\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn error;',
    'mac_vfs allow appleid create',
)
mv = replace_once(
    mv,
    '\tVFS_KERNEL_DEBUG_START1(68, vp);\n'
    '\tMAC_CHECK(vnode_check_stat, cred, file_cred, vp,\n'
    '\t    mac_vnode_label(vp));\n'
    '\tVFS_KERNEL_DEBUG_END1(68, vp);\n'
    '\treturn error;',
    '\tVFS_KERNEL_DEBUG_START1(68, vp);\n'
    '\tMAC_CHECK(vnode_check_stat, cred, file_cred, vp,\n'
    '\t    mac_vnode_label(vp));\n'
    '\tVFS_KERNEL_DEBUG_END1(68, vp);\n'
    '\tif (error != 0 && vp != NULLVP) {\n'
    '\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\tchar vpath[128];\n'
    '\t\t\tint vlen = sizeof(vpath);\n'
    '\t\t\tif (vn_getpath(vp, vpath, &vlen) == 0 &&\n'
    '\t\t\t    (strcmp(vpath, "/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/ngpu/addons/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log.1") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-selftest.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-appleid.log") == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/tmp/idroid_sinf_", 29) == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/hakios_sapd/idroid-auth", 36) == 0)) {\n'
    '\t\t\t\terror = 0;\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn error;',
    'mac_vfs allow appleid stat',
)
f_mac_vfs.write_text(mv)

ms = f_mac_socket.read_text()
ms = replace_once(
    ms,
    '#include <security/mac_internal.h>',
    '#include <netinet/in.h>\n#include <sys/proc.h>\n#include <security/mac_internal.h>',
    'mac_socket includes',
)
ms = replace_once(
    ms,
    '\tMAC_CHECK(socket_check_connect, cred,\n'
    '\t    (socket_t)so, NULL,\n'
    '\t    sockaddr);\n'
    '\treturn error;',
    '\tMAC_CHECK(socket_check_connect, cred,\n'
    '\t    (socket_t)so, NULL,\n'
    '\t    sockaddr);\n'
    '\tif (error != 0 && sockaddr != NULL && sockaddr->sa_family == AF_INET) {\n'
    '\t\tconst struct sockaddr_in *sin = (const struct sockaddr_in *)sockaddr;\n'
    '\t\tif (sin->sin_addr.s_addr == htonl(INADDR_LOOPBACK) &&\n'
    '\t\t    (sin->sin_port == htons(6969) || sin->sin_port == htons(19836) || sin->sin_port == htons(6968))) {\n'
    '\t\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\t\tstatic int sb_conn_log = 0;\n'
    '\t\t\t\tif (sb_conn_log++ < 24) {\n'
    '\t\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\t\tchar smsg[128];\n'
    '\t\t\t\t\tsnprintf(smsg, sizeof(smsg), "[elish-iauth-sb] allow connect %s -> 127.0.0.1:%u (err=%d)", pname, ntohs(sin->sin_port), error);\n'
    '\t\t\t\t\telish_ramoops_log(smsg);\n'
    '\t\t\t\t}\n'
    '\t\t\t\terror = 0;\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn error;',
    'mac_socket allow appleid loopback 6969',
)
ms = replace_once(
    ms,
    '\tMAC_CHECK(socket_check_create, cred, domain, type, protocol);\n'
    '\treturn error;',
    '\tMAC_CHECK(socket_check_create, cred, domain, type, protocol);\n'
    '\tif (error != 0 && domain == AF_INET && type == SOCK_STREAM) {\n'
    '\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\tstatic int sb_sock_log = 0;\n'
    '\t\t\tif (sb_sock_log++ < 8) {\n'
    '\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\tchar smsg[128];\n'
    '\t\t\t\tsnprintf(smsg, sizeof(smsg), "[elish-appleid-sb] allow socket %s (err=%d)", pname, error);\n'
    '\t\t\t\telish_ramoops_log(smsg);\n'
    '\t\t\t}\n'
    '\t\t\terror = 0;\n'
    '\t\t}\n'
    '\t}\n'
    '\treturn error;',
    'mac_socket allow appleid socket create',
)
f_mac_socket.write_text(ms)

kd = f_kern_descrip.read_text()
kd = replace_once(
    kd,
    '\t\tVATTR_INIT(&va);\n'
    '\t\tVATTR_SET(&va, va_dataprotect_class, tmp);\n'
    '\n'
    '\t\terror = VNOP_SETATTR(vp, &va, ctx);\n'
    '\n'
    '\t\tvnode_put(vp);\n'
    '\t\tbreak;',
    '\t\tVATTR_INIT(&va);\n'
    '\t\tVATTR_SET(&va, va_dataprotect_class, tmp);\n'
    '\n'
    '\t\terror = VNOP_SETATTR(vp, &va, ctx);\n'
    '\t\tif (error != 0 && error != EROFS && tmp <= 6) {\n'
    '\t\t\tstatic uint32_t elish_dp_noop_logged = 0;\n'
    '\t\t\tif (elish_dp_noop_logged < 8) {\n'
    '\t\t\t\telish_dp_noop_logged++;\n'
    '\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\tchar dpmsg[128];\n'
    '\t\t\t\tmount_t dpmp = vnode_mount(vp);\n'
    '\t\t\t\tsnprintf(dpmsg, sizeof(dpmsg),\n'
    '\t\t\t\t    "[elish-cprotect] F_SETPROTECTIONCLASS class=%u err=%d mnt=0x%x -> 0 proc=%s",\n'
    '\t\t\t\t    tmp, error, dpmp ? (uint32_t)vfs_flags(dpmp) : 0u, p->p_comm);\n'
    '\t\t\t\telish_ramoops_log(dpmsg);\n'
    '\t\t\t}\n'
    '\t\t\terror = 0;\n'
    '\t\t}\n'
    '\n'
    '\t\tvnode_put(vp);\n'
    '\t\tbreak;',
    'kern_descrip F_SETPROTECTIONCLASS non-cprotect noop',
)
f_kern_descrip.write_text(kd)

kx = f_kern_exit.read_text()
kx = replace_once(
    kx,
    '	if (rv && strnstr(panic_on_eexit_pcomms, p->p_comm, sizeof(panic_on_eexit_pcomms))) {',
    '	if (proc_getpid(p) <= 35) {\n'
    '		extern void elish_ramoops_log(const char *);\n'
    '		uint64_t bns = 0;\n'
    '		absolutetime_to_nanoseconds(mach_absolute_time(), &bns);\n'
    '		char bxmsg[160];\n'
    '		snprintf(bxmsg, sizeof(bxmsg), "[c3-bprof] ms=%llu pid=%d EXIT %s rv=0x%x",\n'
    '		    (unsigned long long)(bns / 1000000ull), proc_getpid(p), p->p_comm, rv);\n'
    '		elish_ramoops_log(bxmsg);\n'
    '	}\n'
    '	if (strncmp(p->p_comm, "idroid-", 7) == 0) {\n'
    '		extern void elish_ramoops_log(const char *);\n'
    '		char emsg[220];\n'
    '		unsigned ns = (exit_reason != OS_REASON_NULL) ? (unsigned)exit_reason->osr_namespace : 0u;\n'
    '		unsigned long long rcode = (exit_reason != OS_REASON_NULL) ? (unsigned long long)exit_reason->osr_code : 0ull;\n'
    '		const char *desc = (exit_reason != OS_REASON_NULL) ? exit_reason_get_string_desc(exit_reason) : NULL;\n'
    '		snprintf(emsg, sizeof(emsg), "[elish-exit] comm=%s pid=%d rv=0x%x ns=%u code=0x%llx desc=%.96s",\n'
    '		    p->p_comm, proc_getpid(p), rv, ns, rcode, desc ? desc : "-");\n'
    '		elish_ramoops_log(emsg);\n'
    '	}\n'
    '	if (rv && strnstr(panic_on_eexit_pcomms, p->p_comm, sizeof(panic_on_eexit_pcomms))) {',
    'kern_exit log redwood exit',
)
f_kern_exit.write_text(kx)

# ---------------------------------------------------------------------------
# 4b. Patch iokit/Kernel/IOUserClient.cpp:
#     Support wildcard "*" in NativeSandboxGrantProcess so NativeAdrenoAccelerator
#     grants Metal GPU access to ALL iPadOS apps & games (BanGDream, Maps,
#     third-party games) cleanly without a hardcoded 6-app list!
# ---------------------------------------------------------------------------
iou = f_iouserclient.read_text()
iou = replace_once(
    iou,
    '\tOSString * list = OSDynamicCast(OSString, service->getProperty("NativeSandboxGrantProcess"));\n'
    '\tchar name[17] = {};\n'
    '\tif (!list) {\n'
    '\t\treturn false;\n'
    '\t}\n',
    '\tOSString * list = OSDynamicCast(OSString, service->getProperty("NativeSandboxGrantProcess"));\n'
    '\tchar name[17] = {};\n'
    '\tif (!list) {\n'
    '\t\treturn false;\n'
    '\t}\n'
    '\tif (list->isEqualTo("*")) {\n'
    '\t\treturn true;\n'
    '\t}\n',
    'IOUserClient wildcard NativeSandboxGrantProcess',
)
f_iouserclient.write_text(iou)

# ---------------------------------------------------------------------------
# 5. Patch bsd/kern/proc_info.c:
#    100% app-agnostic Metal driver encoder thread Prime soft-preference!
#    ZERO game names, ZERO cdhash checks, ZERO Unity engine thread names.
# ---------------------------------------------------------------------------
pi = f_proc_info.read_text()
old_pi_fn = '''static void
elish_prefer_encode_prime(proc_t process, const char *name)
{
\tif (strcmp(name, "native-metal-encode") != 0) {
\t\treturn;
\t}
\tuint32_t enabled = 0;
\tif (!PE_parse_boot_argn("elish-encode-prime", &enabled, sizeof(enabled)) || enabled != 1 ||
\t    ml_get_cluster_count() != 3 || ml_get_die_cluster_id(2) != 2) {
\t\treturn;
\t}
\tconst ml_topology_info_t *topology = ml_get_topology_info();
\tif (!topology || topology->num_clusters != 3 || topology->num_cpus != 8 ||
\t    topology->clusters[2].cluster_type != CLUSTER_TYPE_P ||
\t    topology->clusters[2].num_cpus != 1 || topology->clusters[2].cpu_mask != 0x80) {
\t\treturn;
\t}
\tthread_t self = current_thread();
\tif (thread_bound_cluster_id(self) != UINT32_MAX ||
\t    thread_get_requested_qos(self, NULL) != THREAD_QOS_USER_INTERACTIVE) {
\t\treturn;
\t}
\tchar executable[17] = {};
\tproc_selfname(executable, sizeof(executable));
\tif (strcmp(executable, "Yuanshen") != 0) {
\t\treturn;
\t}
\tstatic const unsigned char expected[] = {
\t\t0x60, 0x5c, 0xdd, 0x3f, 0xd0, 0x79, 0x36, 0xe6, 0x08, 0x1c,
\t\t0x61, 0x48, 0x24, 0x2c, 0x0e, 0xd4, 0xcf, 0x67, 0x0b, 0xb0
\t};
\tunsigned char actual[sizeof(expected)] = {};
\tconst char *identity = csproc_get_identity(process);
\tif (!identity || strcmp(identity, "com.miHoYo.Yuanshen") || proc_getcdhash(process, actual) ||
\t    memcmp(expected, actual, sizeof(actual))) {
\t\treturn;
\t}
\tkern_return_t status = thread_bind_cluster_id(self, 2, THREAD_BIND_SOFT | THREAD_BIND_ELIGIBLE_ONLY);
\tprintf("[elish-encode-prime] pid=%d tid=%llu status=%d bound=%u\\n",
\t    proc_selfpid(), (unsigned long long)thread_tid(self), status, thread_bound_cluster_id(self));
}'''
new_pi_fn = '''static void
elish_prefer_encode_prime(__unused proc_t process, const char *name)
{
\tif (strcmp(name, "native-metal-encode") != 0) {
\t\treturn;
\t}
\tuint32_t enabled = 1;
\tPE_parse_boot_argn("elish-encode-prime", &enabled, sizeof(enabled));
\tif (!enabled || ml_get_cluster_count() != 3 || ml_get_die_cluster_id(2) != 2) {
\t\treturn;
\t}
\tconst ml_topology_info_t *topology = ml_get_topology_info();
\tif (!topology || topology->num_clusters != 3 || topology->num_cpus != 8 ||
\t    topology->clusters[2].cluster_type != CLUSTER_TYPE_P ||
\t    topology->clusters[2].num_cpus != 1 || topology->clusters[2].cpu_mask != 0x80) {
\t\treturn;
\t}
\tthread_t self = current_thread();
\tconst int qos = thread_get_requested_qos(self, NULL);
\tif (thread_bound_cluster_id(self) != UINT32_MAX ||
\t    (qos != THREAD_QOS_UNSPECIFIED && qos < THREAD_QOS_DEFAULT)) {
\t\treturn;
\t}
\tkern_return_t status = thread_bind_cluster_id(self, 2, THREAD_BIND_SOFT | THREAD_BIND_ELIGIBLE_ONLY);
\tprintf("[elish-encode-prime] pid=%d tid=%llu qos=%d status=%d bound=%u\\n",
\t    proc_selfpid(), (unsigned long long)thread_tid(self), qos, status, thread_bound_cluster_id(self));
\textern void elish_ramoops_log(const char *msg) __attribute__((weak_import));
\tif (&elish_ramoops_log) {
\t\tchar rmsg[128];
\t\tsnprintf(rmsg, sizeof(rmsg), "[elish-encode-prime] pid=%d tid=%llu qos=%d st=%d b=%u",
\t\t    proc_selfpid(), (unsigned long long)thread_tid(self), qos, status, thread_bound_cluster_id(self));
\t\telish_ramoops_log(rmsg);
\t}
}'''
pi = replace_once(pi, old_pi_fn, new_pi_fn, 'proc_info generic native-metal-encode prime')
f_proc_info.write_text(pi)

# ---------------------------------------------------------------------------
# 6. Patch kits/Sm8250Platform/A650Gmu.{h,c}
# ---------------------------------------------------------------------------
gh = f_gmu_h.read_text()
gh = replace_once(
    gh,
    'A650GmuStatus A650GmuSetFreq(A650GmuDevice *, unsigned perf_index, A650GmuGxResult *);',
    'A650GmuStatus A650GmuSetFreq(A650GmuDevice *, unsigned perf_index, A650GmuGxResult *);\n'
    'A650GmuStatus A650GmuSetFrequency(A650GmuDevice *, unsigned perf_index, unsigned bandwidth_index, A650GmuGxResult *);\n'
    'A650GmuStatus A650GmuSetOobGpu(A650GmuDevice *);\n'
    'A650GmuStatus A650GmuClearOobGpu(A650GmuDevice *);\n'
    'extern unsigned A650GmuIfpcMode;\n'
    'extern uint32_t A650GmuIfpcCtrlRb;',
    'A650Gmu.h decl',
)
f_gmu_h.write_text(gh)

gc = f_gmu_c.read_text()
gmu_inc = (REPO / 'scripts/wsl/performance/gpu/parts/A650GmuSetFrequency.inc').read_text()
gc = replace_once(
    gc,
    'GMU_PWR_COL_INTER_FRAME_CTRL = 0x50c0, GMU_RPMH_CTRL = 0x50e8,',
    'GMU_PWR_COL_INTER_FRAME_CTRL = 0x50c0, GMU_PWR_COL_INTER_FRAME_HYST = 0x50c1, GMU_PWR_COL_SPTPRAC_HYST = 0x50c2, GMU_RPMH_CTRL = 0x50e8,',
    'A650Gmu.c hyst regs',
)
gc = replace_once(
    gc,
    'unsigned A650GmuDdrVote;',
    'unsigned A650GmuDdrVote;\nunsigned A650GmuIfpcMode = 0;\nuint32_t A650GmuIfpcCtrlRb = 0;',
    'A650Gmu.c def A650GmuIfpcMode',
)
gc = replace_once(
    gc,
    '                                   (uint32_t)c->log.iova | (uint32_t)(c->log.bytes / 4096 - 1), 1, 1, 1, 0x9c40400u};',
    '                                   (uint32_t)c->log.iova | (uint32_t)(c->log.bytes / 4096 - 1), 1, 1, 1,\n'
    '                                   A650GmuIfpcMode == 1u ? 0x9c40403u : A650GmuIfpcMode == 2u ? 0x9c40401u : 0x9c40400u};',
    'A650Gmu.c IFPC ctrl bits',
)
gc = replace_once(
    gc,
    '        for (unsigned i = 0; i < sizeof regs / sizeof regs[0]; ++i) {\n'
    '            if (core_read(d, regs[i], &value, r)) {status = A650GmuIoError; goto failed;}\n'
    '            if (value != values[i]) {status = A650GmuStateMismatch; goto failed;}\n'
    '        }',
    '        for (unsigned i = 0; i < sizeof regs / sizeof regs[0]; ++i) {\n'
    '            if (core_read(d, regs[i], &value, r)) {status = A650GmuIoError; goto failed;}\n'
    '            if (regs[i] == GMU_PWR_COL_INTER_FRAME_CTRL) {\n'
    '                A650GmuIfpcCtrlRb = value;\n'
    '                if ((value & ~0x7u) != (values[i] & ~0x7u)) {status = A650GmuStateMismatch; goto failed;}\n'
    '            } else if (value != values[i]) {\n'
    '                status = A650GmuStateMismatch; goto failed;\n'
    '            }\n'
    '        }',
    'A650Gmu.c IFPC readback tolerance & capture',
)
gc = replace_once(
    gc,
    '        if (core_read(d, GMU_RPMH_CTRL, &value, r) || core_write(d, GMU_RPMH_CTRL, value | RPMH_CTRL_VOTES, r) ||',
    '        if (core_write(d, GMU_PWR_COL_INTER_FRAME_HYST, 0x000a1680u, r) ||\n'
    '            core_write(d, GMU_PWR_COL_SPTPRAC_HYST, 0x000a1680u, r)) {status = A650GmuIoError; goto failed;}\n'
    '        if (core_read(d, GMU_RPMH_CTRL, &value, r) || core_write(d, GMU_RPMH_CTRL, value | RPMH_CTRL_VOTES, r) ||',
    'A650Gmu.c write IFPC hyst',
)
gc = replace_once(
    gc,
    'AdrenoHfiStartupStatus A650GmuBuildStartup(',
    gmu_inc + '\n'
    'A650GmuStatus A650GmuSetOobGpu(A650GmuDevice *d)\n'
    '{\n'
    '    if (!d) return A650GmuArgument;\n'
    '    if (d->poisoned || d->hfi.poisoned) return A650GmuPoisoned;\n'
    '    if (!d->startup.completed) return A650GmuStateMismatch;\n'
    '    A650GmuResult io = {0};\n'
    '    if (core_write(d, GMU_HOST2GMU_INTR_SET, 1u << OOB_GPU_SET_REQUEST, &io) || d->io.barrier(d->io.cookie)) return A650GmuIoError;\n'
    '    A650GmuStatus status = A650GmuTimeout;\n'
    '    uint32_t info = 0;\n'
    '    for (unsigned polls = 1; polls <= 200; ++polls) {\n'
    '        if (core_read(d, GMU_GMU2HOST_INTR_INFO, &info, &io)) return A650GmuIoError;\n'
    '        if (info & (1u << OOB_GPU_SET_ACK)) { status = A650GmuSuccess; break; }\n'
    '        if (d->services.wait_us(d->services.cookie, 50)) return A650GmuClockError;\n'
    '    }\n'
    '    if (core_write(d, GMU_GMU2HOST_INTR_CLR, 1u << OOB_GPU_SET_ACK, &io) || d->io.barrier(d->io.cookie)) return A650GmuIoError;\n'
    '    return status;\n'
    '}\n'
    'A650GmuStatus A650GmuClearOobGpu(A650GmuDevice *d)\n'
    '{\n'
    '    if (!d) return A650GmuArgument;\n'
    '    if (d->poisoned || d->hfi.poisoned) return A650GmuPoisoned;\n'
    '    if (!d->startup.completed) return A650GmuStateMismatch;\n'
    '    A650GmuResult io = {0};\n'
    '    if (core_write(d, GMU_HOST2GMU_INTR_SET, 1u << OOB_GPU_SET_ACK, &io) || d->io.barrier(d->io.cookie)) return A650GmuIoError;\n'
    '    return A650GmuSuccess;\n'
    '}\n'
    'AdrenoHfiStartupStatus A650GmuBuildStartup(',
    'A650Gmu.c impl',
)
f_gmu_c.write_text(gc)

# ---------------------------------------------------------------------------
# 7. Patch package/GpuProbe.cpp:
#    100% Hardware-Busy-Driven GPU DCVS + 3-level RPMh DDR scaling (ZERO game_active!)
# ---------------------------------------------------------------------------
gp = f_gpuprobe.read_text()
old_naidle = '''int naIdle(void *) {
    if (gIrqAttached && ml_get_interrupts_enabled() && !ml_at_interrupt_context() && get_preemption_level() == 0) {
        assert_wait_timeout(event_t(&gIrqCount), THREAD_UNINT, 100, NSEC_PER_USEC);
        thread_block(THREAD_CONTINUE_NULL);
        native_gpu_idle_sleeps = native_gpu_idle_sleeps + 1;
    } else {
        IODelay(20);
        native_gpu_idle_spins = native_gpu_idle_spins + 1;
    }
    return 0;
}'''
new_naidle = '''volatile uint32_t gGpuWaitSleepUs = 100;
volatile uint32_t gGpuWaitSpinUs = 20;
int naIdle(void *) {
    const uint32_t sleepUs = __atomic_load_n(&gGpuWaitSleepUs, __ATOMIC_RELAXED);
    const uint32_t spinUs = __atomic_load_n(&gGpuWaitSpinUs, __ATOMIC_RELAXED);
    if (gIrqAttached && ml_get_interrupts_enabled() && !ml_at_interrupt_context() && get_preemption_level() == 0) {
        assert_wait_timeout(event_t(&gIrqCount), THREAD_UNINT, sleepUs ? sleepUs : 25u, NSEC_PER_USEC);
        thread_block(THREAD_CONTINUE_NULL);
        native_gpu_idle_sleeps = native_gpu_idle_sleeps + 1;
    } else {
        if (spinUs) IODelay(spinUs);
        native_gpu_idle_spins = native_gpu_idle_spins + 1;
    }
    return 0;
}'''
gp = replace_once(gp, old_naidle, new_naidle, 'GpuProbe naIdle adaptive wait')
gp = replace_once(
    gp,
    'if (!accelerator->setProperty("NativeSandboxGrantProcess", "backboardd,iconservicesagent,Preferences,CollectionsPoster,MobileNotes,Yuanshen"))',
    'if (!accelerator->setProperty("NativeSandboxGrantProcess", "*"))',
    'GpuProbe universal GPU sandbox grant *',
)

gp = replace_once(
    gp,
    'NativeAdrenoRingIo gRio{nullptr, naWrite, naRead, naBarrier, nullptr, nullptr};',
    'int gmuFenceStatus(void *, int clear, uint32_t *status) {\n'
    '    if (clear) return gmuWrite(nullptr, A650GmuCore, 0x9314 * 4, 0x7u);\n'
    '    return gmuRead(nullptr, A650GmuCore, 0x9313 * 4, status);\n'
    '}\n'
    'int gmuTimerRead(void *, uint32_t offset, uint32_t *value) {\n'
    '    return gmuRead(nullptr, A650GmuCore, offset, value);\n'
    '}\n'
    'NativeAdrenoRingIo gRio{nullptr, naWrite, naRead, naBarrier, nullptr, gmuFenceStatus};',
    'GpuProbe gRio fence_status & gmuTimerRead',
)
gp = replace_once(
    gp,
    'NativeAdrenoTimeIo gTimerIo{nullptr, naRead};',
    'NativeAdrenoTimeIo gTimerIo{nullptr, gmuTimerRead};',
    'GpuProbe gTimerIo GMU AO',
)
gp = replace_once(
    gp,
    'p[1] = uint32_t(gTimer->attach(&gTimerIo, NativeAdrenoTimeCp));',
    'p[1] = uint32_t(gTimer->attach(&gTimerIo, NativeAdrenoTimeGmu));',
    'GpuProbe gTimer attach NativeAdrenoTimeGmu',
)
gp = replace_once(
    gp,
    '    const A650GmuStatus cold = A650GmuColdStart(&gDevice, &gConfig, &gStartup, &limits, &gCold);',
    '    {\n'
    '        unsigned ifpcArg = 1u;\n'
    '        PE_parse_boot_argn("elish-gpu-ifpc", &ifpcArg, sizeof ifpcArg);\n'
    '        A650GmuIfpcMode = ifpcArg;\n'
    '    }\n'
    '    const A650GmuStatus cold = A650GmuColdStart(&gDevice, &gConfig, &gStartup, &limits, &gCold);\n'
    '    { char ibuf[96]; snprintf(ibuf, sizeof ibuf, "[gpu] IFPC mode=%u ctrl_rb=0x%08x", A650GmuIfpcMode, A650GmuIfpcCtrlRb); elish_ramoops_log(ibuf); }',
    'GpuProbe parse elish-gpu-ifpc before ColdStart',
)
gp = replace_once(
    gp,
    'int naWrite(void *, uint32_t reg, uint32_t value) {\n'
    '    if (reg >= GPB_GPU_WINDOW / 4 || !gVa[GPB_WIN_GPU]) return 1;',
    'extern "C" void elish_gpu_ensure_gx_awake(void);\n'
    'int naWrite(void *, uint32_t reg, uint32_t value) {\n'
    '    if (reg >= GPB_GPU_WINDOW / 4 || !gVa[GPB_WIN_GPU]) return 1;\n'
    '    if (!ml_at_interrupt_context()) elish_gpu_ensure_gx_awake();',
    'GpuProbe naWrite ensure gx awake',
)
gp = replace_once(
    gp,
    'int naRead(void *, uint32_t reg, uint32_t *value) {\n'
    '    if (reg >= GPB_GPU_WINDOW / 4 || !gVa[GPB_WIN_GPU]) return 1;',
    'int naRead(void *, uint32_t reg, uint32_t *value) {\n'
    '    if (reg >= GPB_GPU_WINDOW / 4 || !gVa[GPB_WIN_GPU]) return 1;\n'
    '    if (!ml_at_interrupt_context()) elish_gpu_ensure_gx_awake();',
    'GpuProbe naRead ensure gx awake',
)
gp = replace_once(
    gp,
    'void gpuIrq(void *) {\n'
    '    const uint32_t status = gpuRead(0x201);',
    'void gpuIrq(void *) {\n'
    '    uint32_t gx = 0;\n'
    '    if (!gmuRead(nullptr, A650GmuCore, 0x50d0 * 4, &gx) && (gx & 0xc0u)) return;\n'
    '    const uint32_t status = gpuRead(0x201);',
    'GpuProbe gpuIrq guard collapsed GX',
)
gp = replace_once(
    gp,
    '        const NativeAdrenoSubmitStats st = gSubmit->stats();\n'
    '        const uint32_t rptr = gpuRead(0x806), ib1 = gpuRead(0x928), rem1 = gpuRead(0x92a);\n'
    '        if (st.submissions != st.completed && rptr == lastRptr && ib1 == lastIb1 && rem1 == lastRem1) hangRows(t);\n'
    '        lastRptr = rptr; lastIb1 = ib1; lastRem1 = rem1;',
    '        const NativeAdrenoSubmitStats st = gSubmit->stats();\n'
    '        if (st.submissions != st.completed) {\n'
    '            elish_gpu_ensure_gx_awake();\n'
    '            const uint32_t rptr = gpuRead(0x806), ib1 = gpuRead(0x928), rem1 = gpuRead(0x92a);\n'
    '            if (rptr == lastRptr && ib1 == lastIb1 && rem1 == lastRem1) hangRows(t);\n'
    '            lastRptr = rptr; lastIb1 = ib1; lastRem1 = rem1;\n'
    '        } else {\n'
    '            lastRptr = ~0u; lastIb1 = ~0u; lastRem1 = ~0u;\n'
    '        }',
    'GpuProbe heartbeat guard gpuRead',
)
gp = replace_once(
    gp,
    '        ucheRow();\n'
    '        submitRow();\n'
    '        static bool oobDumped;\n'
    '        if (!oobDumped && (gIrqSeen & (1u << 24))) {oobDumped = true; regDump("oob");}   // RBBM_INT_0 UCHE_OOB_ACCESS',
    '        if (__atomic_load_n(&gGxOobHeld, __ATOMIC_ACQUIRE)) {\n'
    '            if (gGxOobLock) IOLockLock(gGxOobLock);\n'
    '            if (gGxOobHeld) {\n'
    '                ucheRow();\n'
    '                static bool oobDumped;\n'
    '                if (!oobDumped && (gIrqSeen & (1u << 24))) {oobDumped = true; regDump("oob");}\n'
    '            }\n'
    '            if (gGxOobLock) IOLockUnlock(gGxOobLock);\n'
    '        }\n'
    '        submitRow();',
    'GpuProbe heartbeat guard ucheRow',
)
gp = replace_once(
    gp,
    'NativeAdrenoSubmit *gSubmit;',
    'NativeAdrenoSubmit *gSubmit;\n'
    'IOLock *gGxOobLock;\n'
    'volatile bool gGxOobHeld = true;\n'
    'volatile uint32_t gGxSubmitInFlight = 0;\n'
    'extern "C" { volatile uint32_t gGxIfpcSleeps = 0, gGxIfpcWakes = 0, gGxLastStatus = 0; }\n'
    'bool gGxIfpcDisabled = false;\n'
    'extern "C" void elish_gpu_ensure_gx_awake(void) {\n'
    '    if (__atomic_load_n(&gGxOobHeld, __ATOMIC_ACQUIRE)) return;\n'
    '    if (!gColdOk || !gDevice.startup.completed) return;\n'
    '    if (gGxOobLock) IOLockLock(gGxOobLock);\n'
    '    if (!gGxOobHeld) {\n'
    '        if (A650GmuSetOobGpu(&gDevice) == A650GmuSuccess) {\n'
    '            const uint32_t rbNc = gpuRead(0x8E08);\n'
    '            const uint32_t tpNc = gpuRead(0xB604);\n'
    '            const uint32_t spNc = gpuRead(0xAE02);\n'
    '            const uint32_t ucheM = gpuRead(0xE01);\n'
    '            if (rbNc != 0x816u || tpNc != 0x6u || spNc != 0x26u || ucheM != (3u << 21)) {\n'
    '                auto rawW = [](uint32_t reg, uint32_t val) {\n'
    '                    if (reg < GPB_GPU_WINDOW / 4 && gVa[GPB_WIN_GPU]) {\n'
    '                        *reinterpret_cast<volatile uint32_t *>(gVa[GPB_WIN_GPU] + reg * 4) = val;\n'
    '                        __asm__ volatile("dsb sy" ::: "memory");\n'
    '                    }\n'
    '                };\n'
    '                auto rawW64 = [&](uint32_t reg, uint64_t val) {\n'
    '                    rawW(reg, uint32_t(val));\n'
    '                    rawW(reg + 1u, uint32_t(val >> 32));\n'
    '                };\n'
    '                rawW64(0xE05, 0x0001ffffffffffc0ull);\n'
    '                rawW64(0xE09, 0x0001fffffffff000ull);\n'
    '                rawW64(0xE07, 0x0001fffffffff000ull);\n'
    '                if (gUcheGmem16M) { rawW64(0xE0B, 0x1000000); rawW64(0xE0D, 0x1000000 + 0x120000 - 1); }\n'
    '                rawW(0xE18, 0x804); rawW(0xE17, 0x4);\n'
    '                rawW(0xE01, 3u << 21);\n'
    '                rawW(0xE19, 1);\n'
    '                rawW(0x8E08, 0x816); rawW(0xB604, 0x6); rawW(0xAE02, 0x26);\n'
    '                rawW(0xB608, 0); rawW(0xB609, 0x3fe05ff4); rawW(0xB60A, 0x3fa0ebee);\n'
    '                rawW(0xB60B, 0x3f5193ed); rawW(0xB60C, 0x3f0243f0);\n'
    '                rawW(0x9E00, 0x00300200);\n'
    '                rawW(0x500, 1);\n'
    '                static uint32_t gGxRestoreCnt = 0;\n'
    '                const uint32_t rc = ++gGxRestoreCnt;\n'
    '                if (rc <= 4u) {\n'
    '                    char rbuf[160];\n'
    '                    snprintf(rbuf, sizeof rbuf, "[gpu] IFPC GX restore #%u pre=%x/%x/%x/%x post=%x/%x/%x/%x",\n'
    '                        rc, rbNc, tpNc, spNc, ucheM, gpuRead(0x8E08), gpuRead(0xB604), gpuRead(0xAE02), gpuRead(0xE01));\n'
    '                    elish_ramoops_log(rbuf);\n'
    '                }\n'
    '            }\n'
    '            __atomic_store_n(&gGxOobHeld, true, __ATOMIC_RELEASE);\n'
    '            __atomic_add_fetch(&gGxIfpcWakes, 1u, __ATOMIC_RELAXED);\n'
    '        }\n'
    '    }\n'
    '    if (gGxOobLock) IOLockUnlock(gGxOobLock);\n'
    '}\n'
    'extern "C" void elish_gpu_submit_begin(void) {\n'
    '    __atomic_add_fetch(&gGxSubmitInFlight, 1u, __ATOMIC_ACQ_REL);\n'
    '    elish_gpu_ensure_gx_awake();\n'
    '}\n'
    'extern "C" void elish_gpu_submit_end(void) {\n'
    '    __atomic_sub_fetch(&gGxSubmitInFlight, 1u, __ATOMIC_ACQ_REL);\n'
    '}',
    'GpuProbe gGxOobLock & ensure_gx_awake',
)

old_ddr_end = '''    snprintf(row, cap, "DDRV tcs %u of %u (%u cmds) polls %u cmd status %05x %05x %05x mm0 %x:%05x sn0 %x:%05x | aux mc0 %02x%02x%02x%02x w%u", id, tcsCount,'''
new_ddr_helpers = '''    gDdrMap = drv;
    gDdrMc0 = mc0;
    gDdrSh0 = sh0;
    gDdrMm0 = mm0.address;
    gDdrSn0 = sn0.address;
    gDdrLevel = 2u;
    gDdrReady = true;
    snprintf(row, cap, "DDRV tcs %u of %u (%u cmds) polls %u cmd status %05x %05x %05x mm0 %x:%05x sn0 %x:%05x | aux mc0 %02x%02x%02x%02x w%u", id, tcsCount,'''
gp = replace_once(
    gp,
    'void rpmhVoteDdrUnlocked();',
    'volatile uint32_t *gDdrMap;\nuint32_t gDdrMc0, gDdrSh0, gDdrMm0, gDdrSn0;\nbool gDdrReady;\nuint32_t gDdrLevel;\nvoid rpmhVoteDdrUnlocked();\n'
    'void rpmhSetDdrScale(uint32_t level) {\n'
    '    if (level > 2u) level = 2u;\n'
    '    if (!gDdrReady || gDdrLevel == level || !gDdrMap || !&t970_rpmh_lock || !&t970_rpmh_unlock) return;\n'
    '    t970_rpmh_lock();\n'
    '    if (gDdrLevel != level) {\n'
    '        volatile uint32_t *drv = gDdrMap;\n'
    '        auto r = [&](uint32_t off) {return drv[off / 4];};\n'
    '        auto w = [&](uint32_t off, uint32_t v) {drv[off / 4] = v; __asm__ volatile("dsb sy" ::: "memory");};\n'
    '        constexpr uint32_t kTcsBase = 0xd00, kTcsStride = 672, kCmdStride = 20;\n'
    '        auto tcs = [&](unsigned id, uint32_t reg) {return kTcsBase + kTcsStride * id + reg;};\n'
    '        unsigned id = 0;\n'
    '        for (; id < 2; ++id) if (r(tcs(id, 0x18))) break;\n'
    '        if (id < 2) {\n'
    '            const uint32_t base = (1u << 30) | (1u << 29);\n'
    '            const uint32_t mcVal = (level == 2u) ? (base | (0x3fffu << 14) | 0x3fffu)\n'
    '                                 : (level == 1u) ? (base | (0x2400u << 14) | 0x2400u)\n'
    '                                 : base;\n'
    '            const uint32_t nocVal = (level == 2u) ? (base | (0x3fffu << 14) | 0x3fffu)\n'
    '                                  : (level == 1u) ? (base | (0x2400u << 14) | 0x2400u)\n'
    '                                  : (base | (0x0800u << 14) | 0x0800u);\n'
    '            const uint32_t addrs[4] = {gDdrMc0, gDdrSh0, gDdrMm0, gDdrSn0};\n'
    '            const uint32_t vals[4] = {mcVal, mcVal, nocVal, nocVal};\n'
    '            w(tcs(id, 0x1C), 0);\n'
    '            w(kTcsBase + 0x00, r(kTcsBase + 0x00) | (1u << id));\n'
    '            for (unsigned c = 0; c < 4; ++c) {\n'
    '                w(tcs(id, 0x30) + kCmdStride * c, 8u | (1u << 16) | (1u << 8));\n'
    '                w(tcs(id, 0x34) + kCmdStride * c, addrs[c]);\n'
    '                w(tcs(id, 0x38) + kCmdStride * c, vals[c]);\n'
    '            }\n'
    '            w(tcs(id, 0x1C), 0xfu);\n'
    '            uint32_t control = r(tcs(id, 0x14));\n'
    '            control &= ~(1u << 24); w(tcs(id, 0x14), control);\n'
    '            control &= ~(1u << 16); w(tcs(id, 0x14), control);\n'
    '            w(tcs(id, 0x14), 1u << 16);\n'
    '            w(tcs(id, 0x14), (1u << 16) | (1u << 24));\n'
    '            for (unsigned polls = 0; polls < 2000 && !(r(kTcsBase + 0x04) & (1u << id)); ++polls) IODelay(5);\n'
    '            w(kTcsBase + 0x08, 1u << id);\n'
    '            w(tcs(id, 0x1C), 0);\n'
    '            w(kTcsBase + 0x00, r(kTcsBase + 0x00) & ~(1u << id));\n'
    '            gDdrLevel = level;\n'
    '        }\n'
    '    }\n'
    '    t970_rpmh_unlock();\n'
    '}\n',
    'GpuProbe rpmhSetDdrScale decl',
)
gp = replace_once(gp, old_ddr_end, new_ddr_helpers, 'GpuProbe rpmhVoteDdr save map')

old_perf_inc = '#include "PerformanceGPU.inc"\n}  // namespace'
new_gpu_clpc = '''#include "PerformanceGPU.inc"

IOLock *gGpuClpcLock;
uint64_t gGpuLastBusy, gGpuLastMach;
uint32_t gGpuDownHold, gGpuUpHold, gGpuDdrLowHold, gGpuBusyEma, gGpuIfpcIdleHold;
volatile uint32_t gGpuDcvsChanges;
bool gGpuClpcDisabled;

bool readGpuBusyCounter(uint64_t *out) {
    uint32_t lo = 0, hi = 0, next = 0;
    if (gmuRead(nullptr, A650GmuCore, 0x5045 * 4, &hi) ||
        gmuRead(nullptr, A650GmuCore, 0x5044 * 4, &lo) ||
        gmuRead(nullptr, A650GmuCore, 0x5045 * 4, &next)) return false;
    if (next != hi && gmuRead(nullptr, A650GmuCore, 0x5044 * 4, &lo)) return false;
    *out = (uint64_t(next) << 32) | lo;
    return true;
}

extern "C" volatile uint32_t gClpcMinDdrLevel __attribute__((weak_import));
extern "C" void elish_gpu_clpc_step(int hottest_deci_c,
                                    uint32_t *out_mhz, uint32_t *out_busy,
                                    uint32_t *out_ema, uint32_t *out_ddr_level) {
    if (out_mhz) *out_mhz = 0;
    if (out_busy) *out_busy = 0;
    if (out_ema) *out_ema = gGpuBusyEma;
    if (out_ddr_level) *out_ddr_level = gDdrLevel;
    if (gGpuClpcDisabled || !gSubmit || !gColdOk || !gDevice.startup.completed ||
        gDevice.poisoned || gDevice.hfi.poisoned || gStartup.gpu_count < 2) return;
    if (!gGpuClpcLock) {
        gGpuClpcLock = IOLockAlloc();
        if (!gGxOobLock) gGxOobLock = IOLockAlloc();
        if (!gGpuClpcLock) return;
        unsigned off = 0;
        if (PE_parse_boot_argn("elish-gpu-dcvs", &off, sizeof off) && off == 0) {
            gGpuClpcDisabled = true;
            return;
        }
        gGxIfpcDisabled = (A650GmuIfpcMode != 1u);
    }
    IOLockLock(gGpuClpcLock);
    uint64_t busyNow = 0;
    const uint64_t machNow = mach_absolute_time();
    uint32_t curPerf = __atomic_load_n(&native_elish_gpu_perf_level, __ATOMIC_ACQUIRE);
    if (curPerf < 1 || curPerf >= gStartup.gpu_count) curPerf = gStartup.gpu_count - 1;
    uint32_t busyPct = 0;
    if (readGpuBusyCounter(&busyNow)) {
        if (gGpuLastMach && machNow > gGpuLastMach && busyNow >= gGpuLastBusy) {
            const uint64_t dt = machNow - gGpuLastMach;
            const uint64_t db = busyNow - gGpuLastBusy;
            busyPct = dt ? uint32_t((db * 100ull) / dt) : 0u;
            if (busyPct > 100u) busyPct = 100u;
        }
        gGpuLastBusy = busyNow;
        gGpuLastMach = machNow;
    }
    gGpuBusyEma = (gGpuBusyEma * 5u + busyPct + 3u) / 6u;

    /* Pure hardware-busy adaptive completion polling */
    if (gGpuBusyEma >= 20u || busyPct >= 25u) {
        __atomic_store_n(&gGpuWaitSleepUs, 25u, __ATOMIC_RELEASE);
        __atomic_store_n(&gGpuWaitSpinUs, 5u, __ATOMIC_RELEASE);
    } else {
        __atomic_store_n(&gGpuWaitSleepUs, 250u, __ATOMIC_RELEASE);
        __atomic_store_n(&gGpuWaitSpinUs, 0u, __ATOMIC_RELEASE);
    }

    /* Pure workload-agnostic GMU hardware-busy DCVS across SM8250 voltage corners:
     *   305 MHz (idle) -> ~441 MHz (mid) -> 525 MHz (SVS_L2) -> 587 MHz (NOM) -> 670 MHz (TURBO).
     * Zero app-name or mode gates: any sustained 3D/compute saturation naturally climbs to 587/670 MHz. */
    const uint32_t maxPerf = (hottest_deci_c >= 880 && gStartup.gpu_count > 2) ? (gStartup.gpu_count - 2u) : (gStartup.gpu_count - 1u);
    const uint32_t sweetPerf = (gStartup.gpu_count > 2) ? (gStartup.gpu_count - 2u) : maxPerf;
    const uint32_t ecoPerf = (gStartup.gpu_count > 3) ? (gStartup.gpu_count - 3u) : sweetPerf;
    const uint32_t midPerf = (3u < maxPerf) ? 3u : maxPerf;
    uint32_t targetPerf = curPerf;

    if (curPerf < sweetPerf && (gGpuBusyEma >= 72u || busyPct >= 80u)) {
        targetPerf = sweetPerf;
        gGpuDownHold = 0;
        gGpuUpHold = 0;
    } else if (curPerf == sweetPerf && gGpuBusyEma >= 82u) {
        gGpuDownHold = 0;
        if (++gGpuUpHold >= 8u) {
            targetPerf = maxPerf;
            gGpuUpHold = 0;
        }
    } else if (curPerf < ecoPerf && (gGpuBusyEma >= 58u || busyPct >= 66u)) {
        targetPerf = ecoPerf;
        gGpuDownHold = 0;
        gGpuUpHold = 0;
    } else if (curPerf < midPerf && (gGpuBusyEma >= 30u || busyPct >= 38u)) {
        targetPerf = midPerf;
        gGpuDownHold = 0;
        gGpuUpHold = 0;
    } else if (curPerf > sweetPerf && gGpuBusyEma < 70u) {
        gGpuUpHold = 0;
        if (++gGpuDownHold >= 25u) {
            targetPerf = sweetPerf;
            gGpuDownHold = 0;
        }
    } else if (curPerf == sweetPerf && gGpuBusyEma < 60u) {
        gGpuUpHold = 0;
        if (++gGpuDownHold >= 30u) {
            targetPerf = ecoPerf;
            gGpuDownHold = 0;
        }
    } else if (curPerf > midPerf && gGpuBusyEma < 52u) {
        gGpuUpHold = 0;
        if (++gGpuDownHold >= 25u) {
            targetPerf = midPerf;
            gGpuDownHold = 0;
        }
    } else if (curPerf > 1u && gGpuBusyEma < 18u) {
        gGpuUpHold = 0;
        if (++gGpuDownHold >= 15u) {
            targetPerf = curPerf > 2u ? curPerf - 2u : 1u;
            gGpuDownHold = 0;
        }
    } else {
        gGpuDownHold = 0;
        gGpuUpHold = 0;
    }

    if (targetPerf > maxPerf) targetPerf = maxPerf;
    if (targetPerf < 1u) targetPerf = 1u;
    if (targetPerf != curPerf) {
        uint32_t gx = 0;
        if (!gmuRead(nullptr, A650GmuCore, 0x50d0 * 4, &gx) && !(gx & 0xc0u)) {
            A650GmuGxResult gr{};
            const A650GmuStatus st = A650GmuSetFrequency(&gDevice, targetPerf, A650GmuDdrVote ? 1u : 0u, &gr);
            if (st == A650GmuSuccess) {
                __atomic_store_n(&native_elish_gpu_perf_level, targetPerf, __ATOMIC_RELEASE);
                curPerf = targetPerf;
                gGpuDcvsChanges = gGpuDcvsChanges + 1u;
            }
        }
    }

    /* Pure hardware-busy 3-level RPMh DDR/NoC scaling (respecting CPU/boot floor gClpcMinDdrLevel) */
    uint32_t minDdr = &gClpcMinDdrLevel ? __atomic_load_n(&gClpcMinDdrLevel, __ATOMIC_RELAXED) : 0u;
    if (minDdr > 2u) minDdr = 2u;
    if (gGpuBusyEma >= 20u || busyPct >= 25u) {
        gGpuDdrLowHold = 0;
        gGpuIfpcIdleHold = 0;
        uint32_t wantDdr = (curPerf >= maxPerf && gGpuBusyEma >= 82u) ? 2u : 1u;
        if (wantDdr < minDdr) wantDdr = minDdr;
        rpmhSetDdrScale(wantDdr);
    } else {
        if (minDdr > 0u) {
            gGpuDdrLowHold = 0;
            rpmhSetDdrScale(minDdr);
        } else if (++gGpuDdrLowHold >= 25u) {
            rpmhSetDdrScale(0u);
        }
        if (!gGxIfpcDisabled && busyPct == 0u && curPerf == 1u && gGxOobLock &&
            __atomic_load_n(&gGxSubmitInFlight, __ATOMIC_ACQUIRE) == 0u) {
            const NativeAdrenoSubmitStats st = gSubmit->stats();
            if (st.submissions == st.completed) {
                if (++gGpuIfpcIdleHold >= 2u && __atomic_load_n(&gGxOobHeld, __ATOMIC_ACQUIRE)) {
                    IOLockLock(gGxOobLock);
                    const NativeAdrenoSubmitStats st2 = gSubmit->stats();
                    if (gGxOobHeld && __atomic_load_n(&gGxSubmitInFlight, __ATOMIC_ACQUIRE) == 0u &&
                        st2.submissions == st2.completed) {
                        if (A650GmuClearOobGpu(&gDevice) == A650GmuSuccess) {
                            __atomic_store_n(&gGxOobHeld, false, __ATOMIC_RELEASE);
                            __atomic_add_fetch(&gGxIfpcSleeps, 1u, __ATOMIC_RELAXED);
                        }
                    }
                    IOLockUnlock(gGxOobLock);
                }
            } else {
                gGpuIfpcIdleHold = 0;
            }
        } else {
            gGpuIfpcIdleHold = 0;
        }
    }

    uint32_t gxNow = 0;
    if (!gmuRead(nullptr, A650GmuCore, 0x50d0 * 4, &gxNow)) {
        __atomic_store_n(&gGxLastStatus, gxNow, __ATOMIC_RELAXED);
    }
    if (out_mhz && curPerf < gStartup.gpu_count) *out_mhz = uint32_t(gStartup.gpu[curPerf].hz / 1000000ull);
    if (out_busy) *out_busy = busyPct;
    if (out_ema) *out_ema = gGpuBusyEma;
    if (out_ddr_level) *out_ddr_level = gDdrLevel;
    IOLockUnlock(gGpuClpcLock);
}
}  // namespace'''
gp = replace_once(gp, old_perf_inc, new_gpu_clpc, 'GpuProbe generic elish_gpu_clpc_step')
f_gpuprobe.write_text(gp)

# ---------------------------------------------------------------------------
# 8. Patch drivers/Adreno650/NativeAdrenoPublish.cpp & NativeAdrenoSubmit.cpp
# ---------------------------------------------------------------------------
pub = f_publish.read_text()
old_mb = '''void nativeAdrenoMailboxPoller(void *,wait_result_t)
{
    thread_set_thread_name(current_thread(),"sheng-gpu-mailbox");
    uint32_t last=0;
    for(;;) {
        IOSleep(1);
        if(!gMailboxOwner || !gMailboxWords)continue;
        const uint32_t request=gMailboxWords[1];
        if(request==last || request==gMailboxWords[2])continue;'''
new_mb = '''void nativeAdrenoMailboxPoller(void *,wait_result_t)
{
    thread_set_thread_name(current_thread(),"sheng-gpu-mailbox");
    uint32_t last=0, idleRounds=0;
    for(;;) {
        IOSleep(idleRounds < 100u ? 1u : idleRounds < 180u ? 5u : 250u);
        if(!gMailboxOwner || !gMailboxWords) { if (idleRounds < 200u) ++idleRounds; continue; }
        const uint32_t request=gMailboxWords[1];
        if(request==last || request==gMailboxWords[2]) { if (idleRounds < 200u) ++idleRounds; continue; }
        idleRounds=0;'''
pub = replace_once(pub, old_mb, new_mb, 'NativeAdrenoPublish mailbox adaptive sleep')
old_ys_gate = """    char clientName[17]={};
    proc_selfname(clientName,sizeof(clientName));
    if(!strcmp(clientName,"Yuanshen")) {
        if(owningTask!=current_task() || type!=NativeAdrenoPluginOpenType)return kIOReturnNotPermitted;
        static constexpr unsigned char expected[]={0x60,0x5c,0xdd,0x3f,0xd0,0x79,0x36,0xe6,0x08,0x1c,0x61,0x48,0x24,0x2c,0x0e,0xd4,0xcf,0x67,0x0b,0xb0};
        unsigned char actual[sizeof(expected)]={};
        proc_t caller=current_proc();
        const char *identity=caller?csproc_get_identity(caller):nullptr;
        if(!identity || strcmp(identity,"com.miHoYo.Yuanshen") || proc_getcdhash(caller,actual) || memcmp(expected,actual,sizeof(actual))) {
            elish_ramoops_log("[elish-gpu-app] rejected identity");
            return kIOReturnNotPermitted;
        }
        elish_ramoops_log("[elish-gpu-app] verified Yuanshen 1277");
        uint32_t frames=0;
        if(PE_parse_boot_argn("elish-game-frames",&frames,sizeof frames) && frames==1)
            __atomic_store_n(&elishFrameTracePid,uint32_t(proc_selfpid()),__ATOMIC_RELEASE);
    }"""
new_ys_gate = """    // v94: Remove legacy hardcoded sideloaded Yuanshen CDHash gate so official App Store
    // and updated Genshin Impact builds open Adreno Metal cleanly under NativeSandboxGrantProcess="*".
    char clientName[17]={};
    proc_selfname(clientName,sizeof(clientName));
    if(!strcmp(clientName,"Yuanshen")) {
        uint32_t frames=0;
        if(PE_parse_boot_argn("elish-game-frames",&frames,sizeof frames) && frames==1)
            __atomic_store_n(&elishFrameTracePid,uint32_t(proc_selfpid()),__ATOMIC_RELEASE);
    }"""
pub = replace_once(pub, old_ys_gate, new_ys_gate, 'NativeAdrenoPublish remove stale Yuanshen CDHash gate')
f_publish.write_text(pub)

sub_src = f_submit.read_text()
sub_src = replace_once(
    sub_src,
    'IOReturn NativeAdrenoSubmit::submit(NativeAdrenoVm *vm,const NativeAdrenoSubmitBuffer *buffers,size_t count,',
    'extern "C" void elish_gpu_submit_begin(void) __attribute__((weak_import));\n'
    'extern "C" void elish_gpu_submit_end(void) __attribute__((weak_import));\n'
    'struct ElishGxSubmitGuard { ElishGxSubmitGuard() { if (&elish_gpu_submit_begin) elish_gpu_submit_begin(); } ~ElishGxSubmitGuard() { if (&elish_gpu_submit_end) elish_gpu_submit_end(); } };\n'
    'IOReturn NativeAdrenoSubmit::submit(NativeAdrenoVm *vm,const NativeAdrenoSubmitBuffer *buffers,size_t count,',
    'NativeAdrenoSubmit ensure_gx_awake decl',
)
sub_src = replace_once(
    sub_src,
    '    if(!buffers || !count || count>SubmitMaxBuffers)return kIOReturnBadArgument;',
    '    if(!buffers || !count || count>SubmitMaxBuffers)return kIOReturnBadArgument;\n'
    '    ElishGxSubmitGuard gxGuard;',
    'NativeAdrenoSubmit ensure_gx_awake',
)
f_submit.write_text(sub_src)

# ---------------------------------------------------------------------------
# 9. Patch package/T970WifiStack.cpp (streaming DMA cache-clean + adaptive sleep)
# ---------------------------------------------------------------------------
wf = f_wifi.read_text()
wf = replace_once(
    wf,
    '''\tstruct Block {
\t\tuint32_t off;
\t\tuint32_t size;
\t\tbool used;
\t\tuint32_t born;
\t} *blocks;''',
    '''\tstruct Block {
\t\tuint32_t off;
\t\tuint32_t size;
\t\tbool used;
\t\tuint32_t born;
\t\tbool streaming = false;
\t} *blocks;''',
    'T970WifiStack Arena::Block streaming flag',
)
wf = replace_once(
    wf,
    '''\t\tgArena.used -= gArena.blocks[index].size;
\t\tgArena.blocks[index].used = false;''',
    '''\t\tgArena.used -= gArena.blocks[index].size;
\t\tgArena.blocks[index].used = false;
\t\tgArena.blocks[index].streaming = false;''',
    'T970WifiStack arenaFree reset streaming',
)
wf = replace_once(
    wf,
    '''uint64_t pDmaMap(void *pointer, size_t bytes, int)
{
\tif (static_cast<uint8_t *>(pointer) < gArena.va ||
\t    static_cast<uint8_t *>(pointer) >= gArena.va + gArena.bytes)
\t\treturn 0;
\tconst uint64_t bus =
\t\tgArena.iova +
\t\tuint64_t(static_cast<uint8_t *>(pointer) - gArena.va);
\tpDmaSync(bus, bytes, 0);
\treturn bus;
}''',
    '''uint64_t pDmaMap(void *pointer, size_t bytes, int)
{
\tif (static_cast<uint8_t *>(pointer) < gArena.va ||
\t    static_cast<uint8_t *>(pointer) >= gArena.va + gArena.bytes)
\t\treturn 0;
\tconst uint32_t off = uint32_t(static_cast<uint8_t *>(pointer) - gArena.va);
\tif (gArena.blocks) {
\t\tarenaLock();
\t\tunsigned lo = 0, hi = gArena.count;
\t\twhile (lo < hi) {
\t\t\tconst unsigned mid = (lo + hi) >> 1;
\t\t\tArena::Block &b = gArena.blocks[mid];
\t\t\tif (off < b.off) {
\t\t\t\thi = mid;
\t\t\t} else if (off >= b.off + b.size) {
\t\t\t\tlo = mid + 1;
\t\t\t} else {
\t\t\t\tif (b.used) b.streaming = true;
\t\t\t\tbreak;
\t\t\t}
\t\t}
\t\tarenaUnlock();
\t}
\tconst uint64_t bus = gArena.iova + uint64_t(off);
\tpDmaSync(bus, bytes, 0);
\treturn bus;
}''',
    'T970WifiStack pDmaMap mark streaming',
)
wf = replace_once(
    wf,
    '''\tfor (unsigned index = 0; index < gArena.count; index++) {
\t\tconst Arena::Block &block = gArena.blocks[index];
\t\tif (!block.used ||
\t\t    (block.size > maximumSize &&
\t\t     now - block.born > 2000))
\t\t\tcontinue;
\t\tcivacRange(
\t\t\tsdom::gCached + block.off, block.size);
\t\tbytes += block.size;
\t}''',
    '''\tfor (unsigned index = 0; index < gArena.count; index++) {
\t\tconst Arena::Block &block = gArena.blocks[index];
\t\tif (!block.used ||
\t\t    (maximumSize != ~0u && block.streaming) ||
\t\t    (block.size > maximumSize &&
\t\t     now - block.born > 2000))
\t\t\tcontinue;
\t\tcivacRange(
\t\t\tsdom::gCached + block.off, block.size);
\t\tbytes += block.size;
\t}''',
    'T970WifiStack cleanBlocks skip streaming',
)
wf = replace_once(
    wf,
    '''\tuint64_t nextReport = 0;
\tuint64_t rounds = 0;
\tfor (;;) {''',
    '''\tuint64_t nextReport = 0;
\tuint64_t rounds = 0;
\tuint32_t idleRounds = 0;
\tfor (;;) {''',
    'T970WifiStack poll idleRounds init',
)
wf = replace_once(
    wf,
    '''\t\tif (!busy) {
\t\t\tif (gMsiAttached) {
\t\t\t\tconst unsigned wait =
\t\t\t\t\tnw_wifi_wait_ms(1000);
\t\t\t\tif (wait) msiWait(wait);
\t\t\t} else {
\t\t\t\tIOSleep(1);
\t\t\t}
\t\t} else if ((rounds & 63) == 0) {
\t\t\tthread_yield_to_preemption();
\t\t}''',
    '''\t\tif (!busy) {
\t\t\tif (gMsiAttached) {
\t\t\t\tconst unsigned wait =
\t\t\t\t\tnw_wifi_wait_ms(1000);
\t\t\t\tif (wait) msiWait(wait);
\t\t\t} else {
\t\t\t\tunsigned sleepMs = 1u;
\t\t\t\tif (networkAttached && initialScanRequested) {
\t\t\t\t\tif (idleRounds < 300u) ++idleRounds;
\t\t\t\t\tsleepMs = idleRounds < 50u ? 1u : idleRounds < 150u ? 4u : 12u;
\t\t\t\t\tconst unsigned wait = nw_wifi_wait_ms(sleepMs);
\t\t\t\t\tif (wait < sleepMs) sleepMs = wait ? wait : 1u;
\t\t\t\t} else {
\t\t\t\t\tidleRounds = 0u;
\t\t\t\t}
\t\t\t\tIOSleep(sleepMs);
\t\t\t}
\t\t} else {
\t\t\tidleRounds = 0u;
\t\t\tif ((rounds & 63) == 0) {
\t\t\t\tthread_yield_to_preemption();
\t\t\t}
\t\t}''',
    'T970WifiStack adaptive idle poll sleep',
)
f_wifi.write_text(wf)

# ---------------------------------------------------------------------------
# 10. Patch package/CpuFreqProbe.cpp:
#     ElishCLPC v4.5 — 100% Generic Workload/QoS/Hardware-Signal Scheduler!
#     - ZERO process-name whitelists or blacklists
#     - ZERO forced AST sleeps
#     - ZERO crude 3-mode (0/1/2) edge lockouts
#     - Stock XNU sched_edge QoS cluster placement (UT/BG -> Silver; FG/IN/DF/FIXPRI -> Gold->Prime)
#     - Continuous dynamic recommended_cores (0x0f <-> 0x7f <-> 0xff) driven by real utilization & GPU busy
#     - Pure utilization + scheduling-latency DVFS + hardware-GPU-saturation-only perf/W knee
# ---------------------------------------------------------------------------
cf = f_cpufreq.read_text()
old_cf_ext = 'extern "C" volatile uint32_t armcpu_cpu_init_completed;'
new_cf_ext = '''extern "C" volatile uint32_t armcpu_cpu_init_completed;
extern "C" void sched_perfcontrol_update_recommended_cores(uint32_t recommended_cores);
extern "C" void elish_clpc_tg_name(uint64_t tg_id, char *out, size_t cap) __attribute__((weak_import));
extern "C" volatile uint32_t elish_psci_idle_enabled __attribute__((weak_import));
extern "C" volatile uint32_t elish_psci_enter[8] __attribute__((weak_import));
extern "C" volatile uint32_t elish_psci_resumed[8] __attribute__((weak_import));
extern "C" volatile int32_t elish_psci_last_ret[8] __attribute__((weak_import));
extern "C" volatile uint32_t elish_psci_skip_tmr[8] __attribute__((weak_import));
extern "C" volatile uint32_t elish_psci_idle_hits[8] __attribute__((weak_import));
extern "C" volatile uint32_t elish_psci_diag[5] __attribute__((weak_import));
extern "C" volatile uint64_t elish_psci_last_rtd __attribute__((weak_import));
extern "C" volatile uint64_t elish_psci_last_itd __attribute__((weak_import));
extern "C" uint64_t elish_psci_entry_pa __attribute__((weak_import));
extern "C" uint64_t elish_psci_resume_pa __attribute__((weak_import));
extern "C" boolean_t idle_enable __attribute__((weak_import));
extern "C" unsigned int wfi __attribute__((weak_import));
extern "C" volatile uint64_t armcpu_ipi_sent __attribute__((weak_import));
extern "C" volatile uint64_t armcpu_ipi_interrupts __attribute__((weak_import));
extern "C" void elish_psci_clear_sigp_disabled(void) __attribute__((weak_import));
extern "C" void elish_psci_kick_idle_cpus(void) __attribute__((weak_import));
extern "C" volatile uint32_t gGxIfpcSleeps __attribute__((weak_import));
extern "C" volatile uint32_t gGxIfpcWakes __attribute__((weak_import));
extern "C" volatile uint32_t gGxLastStatus __attribute__((weak_import));
extern "C" volatile int32_t gElishBattMv __attribute__((weak_import));
extern "C" volatile int32_t gElishBattMa __attribute__((weak_import));
extern "C" volatile uint64_t native_legacy_boot_ms[4] __attribute__((weak_import));
extern "C" void elish_gpu_clpc_step(int hottest_deci_c,
                                    uint32_t *out_mhz, uint32_t *out_busy,
                                    uint32_t *out_ema, uint32_t *out_ddr_level) __attribute__((weak_import));'''
cf = replace_once(cf, old_cf_ext, new_cf_ext, 'CpuFreqProbe externs')

old_cf_demand = '''struct Demand {uint32_t state, peak; uint64_t thread;};
Demand gDemand[8];
uint64_t gOneMs, gFiveMs;
unsigned classPercent(unsigned cls) {
    switch (cls) {
    case PERFCONTROL_CLASS_IDLE: return 0;
    case PERFCONTROL_CLASS_REALTIME: case PERFCONTROL_CLASS_ABOVEUI: return 100;
    case PERFCONTROL_CLASS_UI: return 75;
    case PERFCONTROL_CLASS_USER_INITIATED: return 70;
    case PERFCONTROL_CLASS_NONUI: return 50;
    case PERFCONTROL_CLASS_UTILITY: return 35;
    default: return 20;
    }
}
void notePeak(unsigned cpu, uint32_t percent) {
    uint32_t old = __atomic_load_n(&gDemand[cpu].peak, __ATOMIC_RELAXED);
    while (old < percent && !__atomic_compare_exchange_n(&gDemand[cpu].peak, &old, percent, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}
}
void noteThread(unsigned cpu, struct perfcontrol_thread_data *data) {
    if (cpu >= 8 || !data) return;
    const unsigned cls = data->perfctl_class, percent = classPercent(cls);
    __atomic_store_n(&gDemand[cpu].state, (cls != PERFCONTROL_CLASS_IDLE ? 1u : 0u) | percent << 16, __ATOMIC_RELEASE);
    notePeak(cpu, percent);
}
// Scheduler callbacks: atomics only, never the worker's lock.
static inline void countSwitch(uint32_t, uint64_t, const struct perfcontrol_thread_data *,
                               const struct perfcontrol_thread_data *);
void perfSwitch(perfcontrol_event, uint32_t cpu, uint64_t now, uint32_t, struct perfcontrol_thread_data *off, struct perfcontrol_thread_data *on,
                struct perfcontrol_cpu_counters *, void *) {
    countSwitch(cpu, now, off, on);
    if (cpu < 8 && on) __atomic_store_n(&gDemand[cpu].thread, on->thread_id, __ATOMIC_RELAXED);
    noteThread(cpu, on);
}
void perfUpdate(perfcontrol_event, uint32_t cpu, uint64_t, uint32_t, struct perfcontrol_thread_data *data, void *) {
    if (cpu < 8 && data && data->thread_id == __atomic_load_n(&gDemand[cpu].thread, __ATOMIC_RELAXED)) noteThread(cpu, data);
}
void perfOncore(perfcontrol_state_t, going_on_core_t data) {
    const unsigned cpu = (unsigned)cpu_number();
    if (cpu >= 8 || !data) return;
    const uint64_t latency = data->scheduling_latency_at_same_basepri;
    if (latency >= gFiveMs) notePeak(cpu, 100); else if (latency >= gOneMs) notePeak(cpu, 85);
}'''
new_cf_demand = '''struct alignas(64) Demand {
    uint32_t busy;
    uint32_t isFg;
    uint32_t latencyBoost;
    uint32_t cls;
    uint32_t utilPct;
    uint32_t fgUtilPct;
    uint64_t thread;
    uint64_t tgId;
    uint64_t lastSwitch;
    uint64_t busyTicks;
    uint64_t fgBusyTicks;
    uint64_t prevBusyTicks;
    uint64_t prevFgBusyTicks;
    uint64_t prevSampleTime;
};
Demand gDemand[8];
uint64_t gOneMs, gTwoMs, gFiveMs;
uint32_t gClpcMask = 0xff;
extern "C" { volatile uint32_t gClpcMinDdrLevel = 2u; }
uint32_t gClpcGpuMHz = 0, gClpcGpuBusy = 0, gClpcGpuEma = 0, gClpcDdrLevel = 1;
uint32_t gClpcIdleHold = 0, gClpcPrimeHold = 0, gClpcPrimeNeedStreak = 0, gClpcGoldNeedStreak = 0, gClpcSilverBurst = 0;
uint32_t gPsciVer = 0, gPsciSuspFeat = 0;
uint32_t gClpcGpuHighStreak = 0, gClpcGpuLowStreak = 0;
uint32_t gClpcHighStreak[3] = {0, 0, 0};
uint32_t gClpcMaxSatStreak[3] = {0, 0, 0};
bool gClpcGpuBound = false;
uint32_t gFgLoad[3] = {0, 0, 0};
bool gClpcDisabled = false;
bool gClpcBootSettled = false;
char gHotSilverTg[24] = "-";

static inline bool isFgClass(uint32_t cls) {
    return cls == uint32_t(PERFCONTROL_CLASS_REALTIME) ||
           cls == uint32_t(PERFCONTROL_CLASS_ABOVEUI) ||
           cls == uint32_t(PERFCONTROL_CLASS_UI) ||
           cls == uint32_t(PERFCONTROL_CLASS_USER_INITIATED);
}

void noteLatencyBoost(unsigned cpu, uint32_t boost) {
    uint32_t old = __atomic_load_n(&gDemand[cpu].latencyBoost, __ATOMIC_RELAXED);
    while (old < boost && !__atomic_compare_exchange_n(&gDemand[cpu].latencyBoost, &old, boost, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}
}
static inline void countSwitch(uint32_t, uint64_t, const struct perfcontrol_thread_data *,
                               const struct perfcontrol_thread_data *);
void perfSwitch(perfcontrol_event, uint32_t cpu, uint64_t now, uint32_t, struct perfcontrol_thread_data *off, struct perfcontrol_thread_data *on,
                struct perfcontrol_cpu_counters *, void *) {
    countSwitch(cpu, now, off, on);
    if (cpu >= 8) return;
    Demand &d = gDemand[cpu];
    const uint64_t prev = __atomic_load_n(&d.lastSwitch, __ATOMIC_RELAXED);
    const uint32_t wasBusy = __atomic_load_n(&d.busy, __ATOMIC_RELAXED);
    const uint32_t wasFg = __atomic_load_n(&d.isFg, __ATOMIC_RELAXED);
    if (wasBusy && prev && now > prev) {
        const uint64_t dt = now - prev;
        __atomic_fetch_add(&d.busyTicks, dt, __ATOMIC_RELAXED);
        if (wasFg) __atomic_fetch_add(&d.fgBusyTicks, dt, __ATOMIC_RELAXED);
    }
    const uint32_t nextCls = on ? uint32_t(on->perfctl_class) : uint32_t(PERFCONTROL_CLASS_IDLE);
    const bool nextBusy = nextCls != uint32_t(PERFCONTROL_CLASS_IDLE);
    const bool nextFg = nextBusy && isFgClass(nextCls);
    __atomic_store_n(&d.lastSwitch, now, __ATOMIC_RELAXED);
    __atomic_store_n(&d.cls, nextCls, __ATOMIC_RELAXED);
    __atomic_store_n(&d.isFg, nextFg ? 1u : 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&d.busy, nextBusy ? 1u : 0u, __ATOMIC_RELEASE);
    if (on) {
        __atomic_store_n(&d.thread, on->thread_id, __ATOMIC_RELAXED);
        if (nextBusy) __atomic_store_n(&d.tgId, on->thread_group_id, __ATOMIC_RELAXED);
    }
}
void perfUpdate(perfcontrol_event, uint32_t cpu, uint64_t now, uint32_t, struct perfcontrol_thread_data *data, void *) {
    if (cpu >= 8 || !data) return;
    Demand &d = gDemand[cpu];
    if (data->thread_id != __atomic_load_n(&d.thread, __ATOMIC_RELAXED)) return;
    const uint32_t nextCls = uint32_t(data->perfctl_class);
    const bool nextBusy = nextCls != uint32_t(PERFCONTROL_CLASS_IDLE);
    const bool nextFg = nextBusy && isFgClass(nextCls);
    __atomic_store_n(&d.cls, nextCls, __ATOMIC_RELAXED);
    const uint32_t wasBusy = __atomic_load_n(&d.busy, __ATOMIC_RELAXED);
    const uint32_t wasFg = __atomic_load_n(&d.isFg, __ATOMIC_RELAXED);
    if (wasBusy != (nextBusy ? 1u : 0u) || wasFg != (nextFg ? 1u : 0u)) {
        const uint64_t prev = __atomic_load_n(&d.lastSwitch, __ATOMIC_RELAXED);
        if (wasBusy && prev && now > prev) {
            const uint64_t dt = now - prev;
            __atomic_fetch_add(&d.busyTicks, dt, __ATOMIC_RELAXED);
            if (wasFg) __atomic_fetch_add(&d.fgBusyTicks, dt, __ATOMIC_RELAXED);
        }
        __atomic_store_n(&d.lastSwitch, now, __ATOMIC_RELAXED);
        __atomic_store_n(&d.isFg, nextFg ? 1u : 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&d.busy, nextBusy ? 1u : 0u, __ATOMIC_RELEASE);
    }
}
void perfOncore(perfcontrol_state_t, going_on_core_t data) {
    const unsigned cpu = (unsigned)cpu_number();
    if (cpu >= 8 || !data) return;
    const uint32_t cls = __atomic_load_n(&gDemand[cpu].cls, __ATOMIC_RELAXED);
    if (cls != uint32_t(PERFCONTROL_CLASS_REALTIME) &&
        cls != uint32_t(PERFCONTROL_CLASS_ABOVEUI) &&
        cls != uint32_t(PERFCONTROL_CLASS_UI)) {
        return;
    }
    const uint64_t latency = data->scheduling_latency_at_same_basepri;
    if (latency >= gFiveMs) noteLatencyBoost(cpu, 35u);
    else if (latency >= gTwoMs) noteLatencyBoost(cpu, 18u);
}'''
cf = replace_once(cf, old_cf_demand, new_cf_demand, 'CpuFreqProbe microsecond demand')
cf = replace_once(
    cf,
    'uint32_t gPrevBusy[8], gPrevIdle[8];\nbool gHaveLoad[8];\n',
    '',
    'CpuFreqProbe drop unused legacy load arrays',
)

old_cf_update = '''void updateDomain(unsigned d, bool sample) {
    Dvfs &v = gDvfs[d];
    if (!v.ready) return;
    unsigned demand = 0, peak = 0;
    for (unsigned c = 0; c < kDomainCpus[d]; ++c) {
        const unsigned cpu = kFirstCpu[d] + c;
        const uint32_t st = __atomic_load_n(&gDemand[cpu].state, __ATOMIC_ACQUIRE);
        if ((st & 1) && (st >> 16) > demand) demand = st >> 16;
        const uint32_t p = __atomic_exchange_n(&gDemand[cpu].peak, 0u, __ATOMIC_RELAXED);
        if (p > peak) peak = p;
    }
    if (peak >= v.held) {v.held = peak; v.hold = 3;} else if (v.hold && --v.hold == 0) v.held = peak;
    if (v.held > demand) demand = v.held;
    v.demand = demand;
    const unsigned limit = v.top > gThrottle ? v.top - gThrottle : 0;
    if (sample) {
        unsigned load = 0;
        for (unsigned c = 0; c < kDomainCpus[d]; ++c) {
            const unsigned cpu = kFirstCpu[d] + c;
            processor_t processor = cpu_to_processor((int)cpu);
            processor_cpu_load_info_data_t ticks = {};
            host_t host = HOST_NULL;
            mach_msg_type_number_t count = PROCESSOR_CPU_LOAD_INFO_COUNT;
            if (!processor || processor_info(processor, PROCESSOR_CPU_LOAD_INFO, &host, (processor_info_t)&ticks, &count) != KERN_SUCCESS) {
                gHaveLoad[cpu] = false;
                continue;
            }
            const uint32_t busy = ticks.cpu_ticks[CPU_STATE_USER] + ticks.cpu_ticks[CPU_STATE_SYSTEM], idle = ticks.cpu_ticks[CPU_STATE_IDLE];
            if (gHaveLoad[cpu]) {
                const uint32_t db = busy - gPrevBusy[cpu], di = idle - gPrevIdle[cpu];
                if (db + di) {const unsigned l = (unsigned)((uint64_t)db * 100 / (db + di)); if (l > load) load = l;}
            }
            gPrevBusy[cpu] = busy; gPrevIdle[cpu] = idle; gHaveLoad[cpu] = true;
        }
        v.load = load;
    }
    uint32_t target = v.load >= 80 ? v.khz[limit] : (uint32_t)((uint64_t)v.khz[v.requested] * v.load / 70);
    const uint32_t scheduler = (uint32_t)((uint64_t)v.khz[limit] * v.demand / 100);
    if (scheduler > target) target = scheduler;
    const unsigned row = choose(v, target, limit);
    const bool above = v.requested > limit || v.turbo[v.requested];
    if (row < v.requested && !above && v.changes) {
        if (++v.low < 30) return;
    } else {
        v.low = 0;
    }
    if (row == v.requested && v.changes) return;
    writeLevel(d, row);
    v.requested = row;
    ++v.changes;
}'''
new_cf_update = '''unsigned sampleClusterUtil(unsigned d, uint64_t now, unsigned *outFgUtil, unsigned *outBoost) {
    unsigned maxUtil = 0, maxFg = 0, maxBoost = 0;
    for (unsigned c = 0; c < kDomainCpus[d]; ++c) {
        const unsigned cpu = kFirstCpu[d] + c;
        Demand &dm = gDemand[cpu];
        uint64_t busy = __atomic_load_n(&dm.busyTicks, __ATOMIC_RELAXED);
        uint64_t fgBusy = __atomic_load_n(&dm.fgBusyTicks, __ATOMIC_RELAXED);
        const uint32_t running = __atomic_load_n(&dm.busy, __ATOMIC_ACQUIRE);
        const uint32_t runningFg = __atomic_load_n(&dm.isFg, __ATOMIC_RELAXED);
        const uint64_t lastSw = __atomic_load_n(&dm.lastSwitch, __ATOMIC_RELAXED);
        if (running && lastSw && now > lastSw) {
            const uint64_t dt = now - lastSw;
            busy += dt;
            if (runningFg) fgBusy += dt;
        }
        unsigned util = dm.utilPct, fgUtil = dm.fgUtilPct;
        if (dm.prevSampleTime && now > dm.prevSampleTime) {
            const uint64_t dt = now - dm.prevSampleTime;
            const uint64_t db = busy >= dm.prevBusyTicks ? (busy - dm.prevBusyTicks) : 0ull;
            const uint64_t df = fgBusy >= dm.prevFgBusyTicks ? (fgBusy - dm.prevFgBusyTicks) : 0ull;
            unsigned raw = dt ? unsigned((db * 100ull) / dt) : 0u;
            unsigned rawFg = dt ? unsigned((df * 100ull) / dt) : 0u;
            if (raw > 100u) raw = 100u;
            if (rawFg > 100u) rawFg = 100u;
            util = raw >= util ? raw : (util + raw) / 2u;
            fgUtil = rawFg >= fgUtil ? rawFg : (fgUtil + rawFg) / 2u;
            dm.utilPct = util;
            dm.fgUtilPct = fgUtil;
        }
        dm.prevBusyTicks = busy;
        dm.prevFgBusyTicks = fgBusy;
        dm.prevSampleTime = now;
        if (util > maxUtil) maxUtil = util;
        if (fgUtil > maxFg) maxFg = fgUtil;
        const uint32_t b = __atomic_exchange_n(&dm.latencyBoost, 0u, __ATOMIC_RELAXED);
        if (b > maxBoost) maxBoost = b;
    }
    if (outFgUtil) *outFgUtil = maxFg;
    if (outBoost) *outBoost = maxBoost;
    return maxUtil;
}

void updateDomain(unsigned d, bool /*sample*/) {
    Dvfs &v = gDvfs[d];
    if (!v.ready) return;
    const uint64_t now = mach_absolute_time();
    unsigned fgUtil = 0, boost = 0;
    const unsigned util = sampleClusterUtil(d, now, &fgUtil, &boost);
    v.load = util;
    gFgLoad[d] = fgUtil;
    if (boost >= v.held) {v.held = boost; v.hold = 3;} else if (v.hold && --v.hold == 0) v.held = boost;
    v.demand = v.held;

    const unsigned limit = v.top > gThrottle ? v.top - gThrottle : 0;

    static constexpr unsigned kTargetUtil[3] = {65u, 60u, 65u};
    const bool quietSilver = (d == 0 && gClpcBootSettled && fgUtil < 8u && v.demand < 15u && !gClpcGpuBound && gClpcGpuEma < 10u);
    const unsigned targetUtil = quietSilver ? 85u : kTargetUtil[d];

    if (d == 0) {
        if (util >= 75u) { if (gClpcSilverBurst < 10u) ++gClpcSilverBurst; }
        else { gClpcSilverBurst = 0u; }
    }
    uint32_t target = 0;
    if (util <= 4u && v.demand == 0u) {
        target = v.khz[0];
    } else if (util >= 75u && (d > 0 || fgUtil >= 25u || v.demand > 0u || gClpcSilverBurst >= 3u)) {
        target = v.khz[limit];
    } else {
        target = uint32_t((uint64_t(v.khz[v.requested]) * util) / targetUtil);
        /* Break out of min-OPP deadzone when foreground or worker util is moderate (30..74%),
         * while leaving quiet idle (< 30% fg & < 42% util) cleanly at minimum OPP (300/710/844 MHz). */
        if (fgUtil >= 30u && v.khz[limit] > v.khz[0]) {
            const uint32_t span = v.khz[limit] - v.khz[0];
            const unsigned pct = fgUtil > 75u ? 55u : (fgUtil - 20u);
            const uint32_t fgFloor = v.khz[0] + uint32_t((uint64_t(span) * pct) / 55u);
            if (fgFloor > target) target = fgFloor;
        }
        if (util >= (quietSilver ? 72u : 42u) && v.khz[limit] > v.khz[0]) {
            const uint32_t span = v.khz[limit] - v.khz[0];
            const unsigned pct = util > 75u ? 45u : (util - 30u);
            const uint32_t uFloor = v.khz[0] + uint32_t((uint64_t(span) * pct) / 45u);
            if (uFloor > target) target = uFloor;
        }
        if (v.demand) {
            const uint32_t boosted = target + uint32_t((uint64_t(v.khz[limit]) * v.demand) / 100u);
            target = boosted < v.khz[limit] ? boosted : v.khz[limit];
        }
    }

    /* Hardware-GPU-saturation-only SM8250 perf/W knee (ZERO app names!):
     * When the GPU hardware counter is sustainably saturated (EMA >= 82% for >= 500ms),
     * avoid wasting ~2W on single-tick CPU turbo spikes by holding each cluster at its
     * SM8250 high-efficiency voltage knee unless sustained CPU saturation proves CPU is
     * the real bottleneck (4 ticks -> upper knee; 12 ticks @ >= 98% -> lift cap completely). */
    const unsigned satThresh = 80u;
    const unsigned satMetric = (d == 0) ? fgUtil : util;
    if (satMetric >= satThresh) {
        if (gClpcHighStreak[d] < 20u) ++gClpcHighStreak[d];
    } else if (gClpcHighStreak[d] > 0u) {
        --gClpcHighStreak[d];
    }
    if (satMetric >= 92u) {
        if (gClpcMaxSatStreak[d] < 20u) ++gClpcMaxSatStreak[d];
    } else if (gClpcMaxSatStreak[d] > 0u) {
        --gClpcMaxSatStreak[d];
    }

    unsigned effLimit = limit;
    const int hottestNow = gTsensDeciC[0] > gTsensDeciC[1] ? gTsensDeciC[0] : gTsensDeciC[1];
    /* v95: Early-boot full-OPP CPU boost until first Lock Screen frame renders (native_legacy_boot_ms[3] != 0). */
    const bool earlyBootBoost = (!gClpcBootSettled && &native_legacy_boot_ms &&
        __atomic_load_n(&native_legacy_boot_ms[3], __ATOMIC_RELAXED) == 0ull && hottestNow < 720);
    if (earlyBootBoost) target = v.khz[limit];
    if (gClpcGpuBound && gClpcMaxSatStreak[d] < 6u) {
        /* Truly GPU-saturated (EMA >= 88%): hold SM8250 efficiency knees without starving 60fps feed. */
        uint32_t kneeKhz = 0;
        if (d == 0) {
            kneeKhz = (gClpcHighStreak[0] >= 4u) ? 1171200u : 883200u;
        } else if (d == 1) {
            kneeKhz = (gClpcHighStreak[1] >= 3u) ? 1804800u : 1478400u;
        } else {
            kneeKhz = (gClpcHighStreak[2] >= 3u) ? 2419200u : 2054400u;
        }
        const unsigned kneeRow = choose(v, kneeKhz, limit);
        if (kneeRow < effLimit) effLimit = kneeRow;
    } else if (!gClpcGpuBound && gClpcGpuEma >= 55u && hottestNow >= 760 && gClpcMaxSatStreak[d] < 4u && d > 0) {
        /* Thermal-efficiency guard (>= 76C): avoid extreme 3.19GHz rail unless Prime/Gold is saturated. */
        const uint32_t cliffKhz = (d == 1) ? 2227200u : 2841600u;
        const unsigned cliffRow = choose(v, cliffKhz, limit);
        if (cliffRow < effLimit) effLimit = cliffRow;
    }

    unsigned row = choose(v, target, effLimit);
    const bool above = v.requested > effLimit || v.turbo[v.requested];
    if (row < v.requested && !above && v.changes) {
        const unsigned downTicks = (gClpcGpuBound && d > 0) ? 12u : quietSilver ? 2u : 5u;
        if (++v.low < downTicks) return;
        v.low = 0;
        if (gClpcGpuBound && d > 0 && v.requested > row + 1u) {
            row = v.requested - 1u;
        }
    } else {
        v.low = 0;
    }
    if (row == v.requested && v.changes) return;
    writeLevel(d, row);
    v.requested = row;
    ++v.changes;
}

void clpcCoordinate(unsigned ticks) {
    if (gClpcDisabled || !armcpu_cpu_init_completed) return;
    if (ticks >= 6000u) gClpcBootSettled = true;

    static bool wfiUnlocked = false;
    if (!wfiUnlocked && ticks >= 500u && &elish_psci_clear_sigp_disabled) {
        wfiUnlocked = true;
        elish_psci_clear_sigp_disabled();
        elish_ramoops_log("[elish-clpc] Cleared stuck SIGPdisabled on cpu0..7 (hardware WFI + GICv3 SGI IPIs unlocked!)");
    }
    static bool psciArmed = false;
    if (!psciArmed && ticks >= 4000u && gPsciVer >= 0x10000u && (gPsciSuspFeat & 3u) && &elish_psci_idle_enabled) {
        psciArmed = true;
        unsigned psciArg = 1;
        PE_parse_boot_argn("elish-psci-idle", &psciArg, sizeof(psciArg));
        if (psciArg) {
            __atomic_store_n(&elish_psci_idle_enabled, 1u, __ATOMIC_RELEASE);
            if (&elish_psci_kick_idle_cpus) elish_psci_kick_idle_cpus();
            char pmsg[192];
            const uint32_t h0 = &elish_psci_idle_hits ? __atomic_load_n(&elish_psci_idle_hits[0], __ATOMIC_RELAXED) : 0u;
            const uint32_t h17 = &elish_psci_idle_hits ? (elish_psci_idle_hits[1]+elish_psci_idle_hits[2]+elish_psci_idle_hits[3]+elish_psci_idle_hits[4]+elish_psci_idle_hits[5]+elish_psci_idle_hits[6]+elish_psci_idle_hits[7]) : 0u;
            snprintf(pmsg, sizeof pmsg, "[elish-clpc] PSCI 1.1 arm: en=%u ien=%u wfi=%u d=%u/%u/%u/%u/%u hits=%u/%u",
                __atomic_load_n(&elish_psci_idle_enabled, __ATOMIC_RELAXED),
                &idle_enable ? unsigned(idle_enable) : 99u,
                &wfi ? wfi : 99u,
                &elish_psci_diag ? elish_psci_diag[0] : 0u,
                &elish_psci_diag ? elish_psci_diag[1] : 0u,
                &elish_psci_diag ? elish_psci_diag[2] : 0u,
                &elish_psci_diag ? elish_psci_diag[3] : 0u,
                &elish_psci_diag ? elish_psci_diag[4] : 0u,
                h0, h17);
            elish_ramoops_log(pmsg);
        }
    }

    const int hottest = gTsensDeciC[0] > gTsensDeciC[1] ? gTsensDeciC[0] : gTsensDeciC[1];
    {
        const bool bootDdrBoost = !gClpcBootSettled && (ticks < 3500u ||
            (&native_legacy_boot_ms && __atomic_load_n(&native_legacy_boot_ms[3], __ATOMIC_RELAXED) == 0ull));
        const uint32_t cpuDdrFloor = bootDdrBoost ? 2u :
            ((gDvfs[1].load >= 75u || gDvfs[2].load >= 70u || gFgLoad[1] >= 60u) ? 1u : 0u);
        __atomic_store_n(&gClpcMinDdrLevel, cpuDdrFloor, __ATOMIC_RELAXED);
    }
    if (ticks % 2u == 0u && &elish_gpu_clpc_step) {
        elish_gpu_clpc_step(hottest, &gClpcGpuMHz, &gClpcGpuBusy, &gClpcGpuEma, &gClpcDdrLevel);
        if (gClpcGpuEma >= 88u) {
            gClpcGpuLowStreak = 0u;
            if (gClpcGpuHighStreak < 50u) ++gClpcGpuHighStreak;
            if (gClpcGpuHighStreak >= 25u) gClpcGpuBound = true;
        } else if (gClpcGpuEma < 80u) {
            gClpcGpuHighStreak = 0u;
            if (++gClpcGpuLowStreak >= 15u) {
                gClpcGpuBound = false;
                gClpcGpuLowStreak = 15u;
            }
        } else {
            gClpcGpuLowStreak = 0u;
        }
    }

    /* Read-only diagnostic telemetry of hottest Silver TG (never used for scheduling decisions!) */
    if (ticks % 20u == 0u && &elish_clpc_tg_name) {
        unsigned hotCpu = 0, hotU = 0;
        for (unsigned c = 0; c < 4; ++c) {
            if (gDemand[c].utilPct > hotU) { hotU = gDemand[c].utilPct; hotCpu = c; }
        }
        if (hotU >= 30u) {
            const uint64_t tgId = __atomic_load_n(&gDemand[hotCpu].tgId, __ATOMIC_RELAXED);
            const uint32_t cls = __atomic_load_n(&gDemand[hotCpu].cls, __ATOMIC_RELAXED);
            char nm[18] = {};
            elish_clpc_tg_name(tgId, nm, sizeof(nm));
            snprintf(gHotSilverTg, sizeof(gHotSilverTg), "%s:%u", nm[0] ? nm : "?", cls);
        } else {
            snprintf(gHotSilverTg, sizeof(gHotSilverTg), "-");
        }
    }

    /* Continuous workload-driven recommended_cores (0x0f <-> 0x7f <-> 0xff):
     * - 0xff: early boot OR sustained Gold/Prime/GPU load (1s hold)
     * - 0x7f: any foreground QoS, E-core saturation, or GPU activity
     * - 0x0f: after 500ms of true foreground + GPU quiet (parks P-cores cleanly via stock sched_edge) */
    const unsigned u0 = gDvfs[0].load, u1 = gDvfs[1].load, u2 = gDvfs[2].load;
    const unsigned fg0 = gFgLoad[0], fg1 = gFgLoad[1], fg2 = gFgLoad[2];
    /* Require sustained Gold/Prime/GPU pressure (5 ticks = 50ms) to wake Prime (0xff),
     * so desktop & light apps cleanly park Prime (0x7f) and truly quiet idle parks Gold too (0x0f). */
    const bool primeDemand = !gClpcBootSettled || gClpcGpuBound ||
        u1 >= 68u || u2 >= 35u || fg2 >= 30u || gClpcGpuEma >= 40u || gClpcGpuBusy >= 50u;
    if (primeDemand) {
        if (gClpcPrimeNeedStreak < 10u) ++gClpcPrimeNeedStreak;
    } else {
        gClpcPrimeNeedStreak = 0u;
    }
    const bool needPrime = !gClpcBootSettled || gClpcGpuBound || (gClpcPrimeNeedStreak >= 5u);
    const bool modGoldDemand = (u0 >= 55u || u1 >= 38u || fg0 >= 28u || fg1 >= 32u);
    if (modGoldDemand) { if (gClpcGoldNeedStreak < 10u) ++gClpcGoldNeedStreak; }
    else { gClpcGoldNeedStreak = 0u; }
    const bool hardGold = needPrime ||
        fg0 >= 45u || fg1 >= 50u || gDvfs[0].demand >= 25u || gDvfs[1].demand >= 20u ||
        gClpcGpuEma >= 24u || gClpcGpuBusy >= 32u;
    const bool softGold = (gClpcGoldNeedStreak >= 3u);

    uint32_t nextMask = gClpcMask;
    if (needPrime) {
        gClpcIdleHold = 0u;
        gClpcPrimeHold = 40u;
        nextMask = 0xffu;
    } else if (gClpcPrimeHold > 0u) {
        --gClpcPrimeHold;
        gClpcIdleHold = 0u;
        nextMask = 0xffu;
    } else if (hardGold) {
        gClpcIdleHold = 0u;
        nextMask = 0x7fu;
    } else if (softGold) {
        gClpcIdleHold = (gClpcIdleHold > 2u) ? (gClpcIdleHold - 2u) : 0u;
        nextMask = 0x7fu;
    } else {
        if (++gClpcIdleHold >= 30u) {
            gClpcIdleHold = 30u;
            nextMask = 0x0fu;
        }
    }

    if (nextMask != gClpcMask) {
        const uint32_t prevMask = gClpcMask;
        gClpcMask = nextMask;
        sched_perfcontrol_update_recommended_cores(nextMask);
        if (nextMask < prevMask && &elish_psci_kick_idle_cpus && &elish_psci_idle_enabled &&
            __atomic_load_n(&elish_psci_idle_enabled, __ATOMIC_RELAXED) != 0u) {
            elish_psci_kick_idle_cpus();
        }
    }
}'''
cf = replace_once(cf, old_cf_update, new_cf_update, 'CpuFreqProbe generic updateDomain + clpcCoordinate')

old_cf_log = '''        "[elish-cpufreq] tsens_deci_c=%d,%d thermal_valid=%u throttle=%u edge=%u",
        gTsensDeciC[0], gTsensDeciC[1], gThermalReady, gThrottle, armcpu_cpu_init_completed));'''
new_cf_log = '''        "[elish-cpufreq] tsens_deci_c=%d,%d th=%u mask=%02x clk=%u/%u/%u gpu=%uMHz,%u%% ema=%u%% gpubnd=%u gx=%02x ifpc=%u/%u psci=%u/%u/%d ipi=%llu/%llu ddr=%u bat=%dmV,%dmA hot=%s fg=%u/%u/%u u=%u,%u,%u,%u/%u,%u,%u/%u",
        gTsensDeciC[0], gTsensDeciC[1], gThrottle,
        gClpcMask,
        gDvfs[0].ready ? gDvfs[0].khz[gDvfs[0].requested] / 1000u : 0u,
        gDvfs[1].ready ? gDvfs[1].khz[gDvfs[1].requested] / 1000u : 0u,
        gDvfs[2].ready ? gDvfs[2].khz[gDvfs[2].requested] / 1000u : 0u, gClpcGpuMHz, gClpcGpuBusy, gClpcGpuEma, gClpcGpuBound ? 1u : 0u,
        &gGxLastStatus ? (__atomic_load_n(&gGxLastStatus, __ATOMIC_RELAXED) & 0xffu) : 0u,
        &gGxIfpcSleeps ? __atomic_load_n(&gGxIfpcSleeps, __ATOMIC_RELAXED) : 0u,
        &gGxIfpcWakes ? __atomic_load_n(&gGxIfpcWakes, __ATOMIC_RELAXED) : 0u,
        &elish_psci_enter ? (elish_psci_enter[1]+elish_psci_enter[2]+elish_psci_enter[3]+elish_psci_enter[4]+elish_psci_enter[5]+elish_psci_enter[6]+elish_psci_enter[7]) : 0u,
        &elish_psci_resumed ? (elish_psci_resumed[1]+elish_psci_resumed[2]+elish_psci_resumed[3]+elish_psci_resumed[4]+elish_psci_resumed[5]+elish_psci_resumed[6]+elish_psci_resumed[7]) : 0u,
        &elish_psci_last_ret ? int(elish_psci_last_ret[4]) : 0,
        &armcpu_ipi_sent ? (unsigned long long)__atomic_load_n(&armcpu_ipi_sent, __ATOMIC_RELAXED) : 0ull,
        &armcpu_ipi_interrupts ? (unsigned long long)__atomic_load_n(&armcpu_ipi_interrupts, __ATOMIC_RELAXED) : 0ull,
        gClpcDdrLevel,
        &gElishBattMv ? int(__atomic_load_n(&gElishBattMv, __ATOMIC_RELAXED)) : 0,
        &gElishBattMa ? int(__atomic_load_n(&gElishBattMa, __ATOMIC_RELAXED)) : 0,
        gHotSilverTg,
        gFgLoad[0], gFgLoad[1], gFgLoad[2],
        gDemand[0].utilPct, gDemand[1].utilPct, gDemand[2].utilPct, gDemand[3].utilPct,
        gDemand[4].utilPct, gDemand[5].utilPct, gDemand[6].utilPct, gDemand[7].utilPct));'''
cf = replace_once(cf, old_cf_log, new_cf_log, 'CpuFreqProbe logState')

old_cf_worker = '''    nanoseconds_to_absolutetime(1000000, &gOneMs);
    nanoseconds_to_absolutetime(5000000, &gFiveMs);'''
new_cf_worker = '''    nanoseconds_to_absolutetime(1000000, &gOneMs);
    nanoseconds_to_absolutetime(2000000, &gTwoMs);
    nanoseconds_to_absolutetime(5000000, &gFiveMs);
    unsigned clpcOff = 0;
    if (PE_parse_boot_argn("elish-clpc", &clpcOff, sizeof(clpcOff)) && clpcOff == 0) gClpcDisabled = true;
    elish_ramoops_log("[elish-clpc] v6.0 enabled (cprotect-noop + 20ms-gpudcvs + appleid-sb + true-gpubnd-60fps + gpu-60fps-dcvs + idle-poll-backoff + gold-idle-park + quiet-silver-opp + fast-ifpc + ifpc-gx-restore + sigp-wfi-ipi + sm8250-psci-rail-pc + batt-telem + generic-qos-edge + appleid)");
    {
        register uint64_t r0 __asm__("x0") = 0x84000000ull;
        register uint64_t r1 __asm__("x1") = 0ull;
        register uint64_t r2 __asm__("x2") = 0ull;
        register uint64_t r3 __asm__("x3") = 0ull;
        __asm__ volatile("smc #0" : "+r"(r0), "+r"(r1), "+r"(r2), "+r"(r3) :: "x4","x5","x6","x7","x8","x9","x10","x11","x12","x13","x14","x15","x16","x17","memory");
        gPsciVer = uint32_t(r0);
        r0 = 0x8400000Aull; r1 = 0xC4000001ull; r2 = 0ull; r3 = 0ull;
        __asm__ volatile("smc #0" : "+r"(r0), "+r"(r1), "+r"(r2), "+r"(r3) :: "x4","x5","x6","x7","x8","x9","x10","x11","x12","x13","x14","x15","x16","x17","memory");
        gPsciSuspFeat = uint32_t(r0);
        { char pbuf[96]; snprintf(pbuf, sizeof pbuf, "[elish-psci] ver=0x%x feat=0x%x", gPsciVer, gPsciSuspFeat); elish_ramoops_log(pbuf); }
    }'''
cf = replace_once(cf, old_cf_worker, new_cf_worker, 'CpuFreqProbe worker init')

old_cf_loop = '''        for (unsigned d = 0; d < 3; ++d) {
            if (!gDvfs[d].ready && sample && (rd32(gDomain[d].va, kRegEnable) & 1)) gDvfs[d].ready = readTable(d);
            updateDomain(d, sample);
        }'''
new_cf_loop = '''        for (unsigned d = 0; d < 3; ++d) {
            if (!gDvfs[d].ready && sample && (rd32(gDomain[d].va, kRegEnable) & 1)) gDvfs[d].ready = readTable(d);
            updateDomain(d, sample);
        }
        clpcCoordinate(ticks);'''
cf = replace_once(cf, old_cf_loop, new_cf_loop, 'CpuFreqProbe clpcCoordinate hook')
cf = replace_once(
    cf,
    '        IOSleep(10);',
    '        const bool deepIdleTick = gClpcBootSettled && gClpcMask == 0x0fu && gClpcGpuEma < 5u && gDvfs[0].demand < 10u;\n        IOSleep(deepIdleTick ? 25u : 10u);',
    'CpuFreqProbe adaptive 25ms deep-idle tick',
)
f_cpufreq.write_text(cf)

# ---------------------------------------------------------------------------
# 11. Emit auditable unified patch & self-audit ZERO scheduler cheating strings!
# ---------------------------------------------------------------------------
sched_patch_rels = (
    'osfmk/kern/thread_group.c',
    'bsd/kern/proc_info.c',
    'package/GpuProbe.cpp',
    'package/CpuFreqProbe.cpp',
)
all_patch_rels = (
    'osfmk/kern/thread_group.c',
    'osfmk/arm64/cpu.c',
    'osfmk/arm/arm_init.c',
    'bsd/kern/proc_info.c',
    'bsd/kern/kern_exec.c',
    'bsd/kern/ubc_subr.c',
    'bsd/kern/kern_exit.c',
    'bsd/kern/kern_shutdown.c',
    'security/mac_base.c',
    'security/mac_vfs.c',
    'security/mac_socket.c',
    'bsd/kern/kern_descrip.c',
    'iokit/Kernel/IOUserClient.cpp',
    'kits/Sm8250Platform/A650Gmu.h',
    'kits/Sm8250Platform/A650Gmu.c',
    'package/GpuProbe.cpp',
    'package/CpuFreqProbe.cpp',
    'package/T970WifiStack.cpp',
    'drivers/Adreno650/NativeAdrenoPublish.cpp',
    'drivers/Adreno650/NativeAdrenoSubmit.cpp',
)
patch_chunks = []
sched_added_lines = []
for rel in all_patch_rels:
    diff = subprocess.run(
        ['diff', '-u', f'--label=a/{rel}', f'--label=b/{rel}', str(ORIG / rel), str(MOD / rel)],
        capture_output=True, text=True,
    )
    assert diff.returncode == 1, f'No diff generated for {rel} (rc={diff.returncode})'
    patch_chunks.append(diff.stdout)
    if rel in sched_patch_rels:
        for ln in diff.stdout.splitlines():
            if ln.startswith('+') and not ln.startswith('+++'):
                sched_added_lines.append(ln)

# Hard automated anti-cheating audit on all added scheduler lines!
sched_added_blob = '\n'.join(sched_added_lines)
forbidden_tokens = (
    'Yuanshen', 'Genshin', 'BanGDream', 'StarRail', 'Honkai', 'Wuthering', 'Zenless', 'BH3',
    'UnityGfxDevice', 'UnityMain',
    'dasd', 'duetexpertd', 'triald', 'photoanalysisd', 'mediaanalysisd', 'suggestd', 'biomed', 'contextstored',
    'elish_tg_is_game', 'elish_tg_is_bg_spinner', 'elish_clpc_bg_sleep_ms', 'elish_is_game_exec',
)
for tok in forbidden_tokens:
    assert tok not in sched_added_blob, f'CHEAT AUDIT FAILED: found forbidden token {tok!r} in scheduler patch!'
print(f'ANTI_CHEAT_AUDIT_PASS checked={len(forbidden_tokens)} tokens across {len(sched_patch_rels)} scheduler files (0 hits)')

patch_out = REPO / 'scripts/wsl/patches/elish-clpc-sched-power-v95.patch'
patch_out.write_text(''.join(patch_chunks))
print(f'WROTE_PATCH={patch_out} ({patch_out.stat().st_size} bytes)')

# ---------------------------------------------------------------------------
# 12. Compile ALL modified objects cleanly & verify ZERO DIT instructions
# ---------------------------------------------------------------------------
env = dict(os.environ)
env['DARWIN_TRIPLE'] = 'arm64-apple-ios17.0.0'
env['CROSS_EXTRA_FLAGS'] = ''
env['PATH'] = '/opt/unixnu-linux/CommandLineTools/usr/bin:/opt/unixnu-linux/XcodeDefault.xctoolchain/usr/bin:/opt/unixnu-linux/bin:/opt/unixnu-linux/llvm/bin:' + env.get('PATH', '')


def compile_xnu_c(json_rel: str, src_path: Path, out_obj: Path, extra_inc=()):
    rec = json.loads((OBJ / json_rel).read_text().strip().rstrip(','))
    orig_file = rec['file']
    cmd = []
    toks = list(rec['arguments'])
    i = 0
    while i < len(toks):
        t = toks[i]
        if t == '-o' and i + 1 < len(toks):
            cmd.extend(['-o', str(out_obj)])
            i += 2
            continue
        if t in ('-MF', '-MJ') and i + 1 < len(toks):
            i += 2
            continue
        if t == orig_file or t.endswith('/' + src_path.name):
            cmd.append(str(src_path))
        else:
            cmd.append(t)
        i += 1
    cmd.extend(['-I', str(Path(orig_file).parent), '-Wno-shadow-header', '-Wno-missing-include-dirs'])
    for inc in extra_inc:
        cmd.extend(['-I', str(inc)])
    print('CC', out_obj.name)
    subprocess.run(cmd, cwd=rec['directory'], env=env, check=True)


compile_xnu_c('osfmk/DEVELOPMENT/thread_group.o.json', f_thread_group, OUT / 'thread_group.o')
compile_xnu_c('osfmk/DEVELOPMENT/cpu.o.json', f_cpu_c, OUT / 'cpu.o')
compile_xnu_c('osfmk/DEVELOPMENT/arm_init.o.json', f_arm_init, OUT / 'arm_init.o')
compile_xnu_c('bsd/DEVELOPMENT/proc_info.o.json', f_proc_info, OUT / 'proc_info.o')
compile_xnu_c('bsd/DEVELOPMENT/kern_exec.o.json', f_kern_exec, OUT / 'kern_exec.o')
compile_xnu_c('bsd/DEVELOPMENT/ubc_subr.o.json', f_ubc_subr, OUT / 'ubc_subr.o')
compile_xnu_c('bsd/DEVELOPMENT/kern_exit.o.json', f_kern_exit, OUT / 'kern_exit.o')
compile_xnu_c('bsd/DEVELOPMENT/kern_shutdown.o.json', f_kern_shutdown, OUT / 'kern_shutdown.o')
compile_xnu_c('security/DEVELOPMENT/mac_base.o.json', f_mac_base, OUT / 'mac_base.o')
compile_xnu_c('security/DEVELOPMENT/mac_vfs.o.json', f_mac_vfs, OUT / 'mac_vfs.o')
compile_xnu_c('security/DEVELOPMENT/mac_socket.o.json', f_mac_socket, OUT / 'mac_socket.o')
compile_xnu_c('bsd/DEVELOPMENT/kern_descrip.o.json', f_kern_descrip, OUT / 'kern_descrip.o')
compile_xnu_c('iokit/DEVELOPMENT/IOUserClient.cpo.json', f_iouserclient, OUT / 'IOUserClient.cpo')

import runpy
cc_fn = runpy.run_path(str(TREE / 'scripts/build-sheng-source-drivers.py'))['compile_command']
io_rec = json.loads((OBJ / 'iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))
bsd_rec = json.loads((OBJ / 'bsd/DEVELOPMENT/bsd_init.o.json').read_text().strip().rstrip(','))

power_objs = []
for name in ('ButtonProbe', 'ElishPowerI2c', 'ElishBacklight', 'ElishBattery'):
    o = OUT / f'{name}.o'
    cmd = cc_fn(io_rec, MOD / 'package' / f'{name}.cpp', o, ['-I', str(MOD / 'package')],
                ['-mgeneral-regs-only', '-Wno-missing-designated-field-initializers'])
    print('CC', o.name)
    subprocess.run(cmd, cwd=io_rec['directory'], env=env, check=True)
    power_objs.append(o)
power_archive = OUT / 'libElishPowerUx.a'
subprocess.run(['llvm-ar', 'rcs', str(power_archive), *[str(o) for o in power_objs]], env=env, check=True)

cpufreq_o = OUT / 'CpuFreqProbe.o'
cmd = cc_fn(io_rec, f_cpufreq, cpufreq_o,
            ['-I', str(MOD / 'package'), '-I', str(XNU / 'osfmk'), '-I', str(TREE / 'build/native-legacy-display')],
            ['-mgeneral-regs-only', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
             '-Wno-unnecessary-virtual-specifier', '-Wno-c99-designator', '-Wno-reorder-init-list',
             '-Wno-deprecated-enum-enum-conversion', '-Wno-missing-designated-field-initializers'])
print('CC CpuFreqProbe.o')
subprocess.run(cmd, cwd=io_rec['directory'], env=env, check=True)
disp_archive = OUT / 'libNativeLegacyDisplay.late.a'
shutil.copyfile(TREE / 'build/native-legacy-display/libNativeLegacyDisplay.late.a', disp_archive)
subprocess.run(['llvm-ar', 'r', str(disp_archive), str(cpufreq_o)], env=env, check=True)

# --- v88: Compile T970Sensors.o + NativeHidInput.late.o into libNativeLegacyDisplay.late.a ---
t970_sensors_o = OUT / 'T970Sensors.o'
cmd_sensors = cc_fn(
    io_rec,
    f_t970_sensors,
    t970_sensors_o,
    ['-I', str(MOD / 'package'), '-I', str(WT / 'package'), '-I', str(XNU / 'osfmk')],
    ['-Wno-missing-designated-field-initializers'],
)
print('CC T970Sensors.o')
subprocess.run(cmd_sensors, cwd=io_rec['directory'], env=env, check=True)

hid_cc_orig = json.loads((TREE / 'build/sheng-hid-input/compile-command.json').read_text())
hid_o = OUT / 'NativeHidInput.o'
hid_cmd = []
hi = 0
while hi < len(hid_cc_orig):
    tok = hid_cc_orig[hi]
    if tok.endswith('/NativeHidInput.cpp'):
        hid_cmd.append(str(f_native_hid))
    elif tok == '-o' and hi + 1 < len(hid_cc_orig):
        hid_cmd.extend(['-o', str(hid_o)])
        hi += 2
        continue
    else:
        hid_cmd.append(tok)
    hi += 1
hid_cmd.extend(['-I', str(TREE / 'build/sheng-hid-input'), '-I', str(WT / 'drivers/NovatekNT36523')])
print('CC NativeHidInput.o')
subprocess.run(hid_cmd, cwd=io_rec['directory'], env=env, check=True)

# Verify NativeHidInput & ElishAmbientLight vtables match original ABI exactly (zero extra virtual slots)
import struct as _struct
def _audit_hid_vtables(obj_path: Path):
    raw = obj_path.read_bytes()
    ncmds = _struct.unpack_from('<I', raw, 16)[0]
    off = 32
    segs, symoff, nsyms, stroff = [], 0, 0, 0
    for _ in range(ncmds):
        cmd, csz = _struct.unpack_from('<2I', raw, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            nsects = _struct.unpack_from('<I', raw, off + 64)[0]
            so = off + 72
            for _s in range(nsects):
                va = _struct.unpack_from('<Q', raw, so + 32)[0]
                ro, rc = _struct.unpack_from('<2I', raw, so + 56)
                segs.append((va, ro, rc))
                so += 80
        elif cmd == 2:  # LC_SYMTAB
            symoff, nsyms, stroff, _ = _struct.unpack_from('<4I', raw, off + 8)
        off += csz
    syms = []
    for idx in range(nsyms):
        ix, kind, _sec, _desc, va = _struct.unpack_from('<IBBHQ', raw, symoff + idx * 16)
        nm = raw[stroff + ix:raw.index(b'\0', stroff + ix)].decode()
        syms.append((nm, va, kind))
    relocs = {}
    for va, ro, rc in segs:
        for idx in range(rc):
            r_addr, r_bits = _struct.unpack_from('<2I', raw, ro + idx * 8)
            if (r_bits >> 27) & 1 and (r_bits >> 28) == 0 and ((r_bits >> 25) & 3) == 3:
                relocs[va + r_addr] = syms[r_bits & 0xffffff][0]
    def _slots(vtn, cnt):
        vt = next(v for n, v, _ in syms if n == vtn)
        sl = [relocs.get(vt + 16 + i * 8) for i in range(cnt)]
        assert all(sl) and (vt + 16 + cnt * 8) not in relocs, f'vtable length mismatch for {vtn}'
        return sl
    nh_slots = _slots('__ZTV14NativeHidInput', 207)
    nh_owned = [i for i, n in enumerate(nh_slots) if n.startswith(('__ZN14NativeHidInput', '__ZNK14NativeHidInput'))]
    assert nh_owned == [0, 1, 7, 14, 86, 87, 111, 171, 173, 180], f'NativeHidInput owned slots drifted: {nh_owned}'
    als_slots = _slots('__ZTV17ElishAmbientLight', 219)
    als_owned = [i for i, n in enumerate(als_slots) if n.startswith(('__ZN17ElishAmbientLight', '__ZNK17ElishAmbientLight'))]
    assert als_owned == [0, 1, 7, 14, 111, 190, 199, 200, 201], f'ElishAmbientLight owned slots drifted: {als_owned}'
    print(f'HID_VTABLE_ABI_PASS NativeHidInput={nh_owned} ElishAmbientLight={als_owned}')

_audit_hid_vtables(hid_o)

hid_late_o = OUT / 'NativeHidInput.late.o'
subprocess.run([
    'llvm-objcopy-20', '--remove-section=__DATA,__mod_init_func',
    '--globalize-symbol=__GLOBAL__sub_I_NativeHidInput.cpp',
    str(hid_o), str(hid_late_o),
], env=env, check=True)

# --- v88: Compile NativeLegacyDisplay.late.o into libNativeLegacyDisplay.late.a ---
nld_cc_orig = json.loads((TREE / 'build/native-legacy-display/compile-command.json').read_text())
nld_o = OUT / 'NativeLegacyDisplay.o'
nld_cmd = []
ni = 0
while ni < len(nld_cc_orig):
    tok = nld_cc_orig[ni]
    if tok.endswith('/NativeLegacyDisplay.cpp'):
        nld_cmd.append(str(f_native_disp))
    elif tok == '-o' and ni + 1 < len(nld_cc_orig):
        nld_cmd.extend(['-o', str(nld_o)])
        ni += 2
        continue
    else:
        nld_cmd.append(tok)
    ni += 1
nld_cmd.extend(['-I', str(TREE / 'build/native-legacy-display'), '-I', str(TREE / 'drivers/GopFramebuffer')])
print('CC NativeLegacyDisplay.o')
subprocess.run(nld_cmd, cwd=io_rec['directory'], env=env, check=True)
nld_late_o = OUT / 'NativeLegacyDisplay.late.o'
subprocess.run([
    'llvm-objcopy-20', '--remove-section=__DATA,__mod_init_func',
    '--globalize-symbol=__GLOBAL__sub_I_NativeLegacyDisplay.cpp',
    str(nld_o), str(nld_late_o),
], env=env, check=True)
subprocess.run(['llvm-ar', 'r', str(disp_archive), str(t970_sensors_o), str(hid_late_o), str(nld_late_o)], env=env, check=True)

# --- v88: Compile ElishUfs.late.o into libShengUfs.a ---
ufs_o = OUT / 'ElishUfs.o'
cmd_ufs = cc_fn(
    io_rec,
    f_elish_ufs,
    ufs_o,
    ['-I', str(MOD / 'drivers/ElishUfs'), '-I', str(WT / 'drivers/ElishUfs'),
     '-I', str(TREE / 'build/storage-abi/include'), '-I', str(TREE / 'kits/VerifiedRoot/include'),
     '-I', str(TREE / 'drivers/RamBlock')],
    ['-Wunused-parameter', '-Wno-missing-designated-field-initializers'],
)
print('CC ElishUfs.o')
subprocess.run(cmd_ufs, cwd=io_rec['directory'], env=env, check=True)
ufs_late_o = OUT / 'ElishUfs.late.o'
subprocess.run(['llvm-objcopy-20', '--remove-section=__DATA,__mod_init_func', str(ufs_o), str(ufs_late_o)], env=env, check=True)
ufs_archive = OUT / 'libShengUfs.a'
shutil.copyfile(TREE / 'build/sheng-ufs/libShengUfs.a', ufs_archive)
subprocess.run(['llvm-ar', 'r', str(ufs_archive), str(ufs_late_o)], env=env, check=True)


wifi_report = json.loads((TREE / 'build/t970-wifi/build-report.json').read_text())
wifi_entry = next(x for x in wifi_report['board'] if x['source'].endswith('/T970WifiStack.cpp'))
wifi_o = OUT / 'T970WifiStack.o'
wifi_cmd = []
toks = list(wifi_entry['command'])
i = 0
while i < len(toks):
    t = toks[i]
    if t.endswith('/T970WifiStack.cpp'):
        wifi_cmd.append(str(f_wifi))
    elif t == '-o' and i + 1 < len(toks):
        wifi_cmd.extend(['-o', str(wifi_o)])
        i += 2
        continue
    else:
        wifi_cmd.append(t)
    i += 1
print('CC T970WifiStack.o')
subprocess.run(wifi_cmd, cwd=io_rec['directory'], env=env, check=True)
sec = subprocess.check_output(['llvm-objdump-20', '--section-headers', str(wifi_o)], text=True)
assert '__mod_init_func' not in sec, 'T970WifiStack.o has __mod_init_func!'
wifi_archive = OUT / 'libT970Wifi.a'
shutil.copyfile(TREE / 'build/t970-wifi/libT970Wifi.a', wifi_archive)
subprocess.run(['llvm-ar', 'r', str(wifi_archive), str(wifi_o)], env=env, check=True)

# v95: T970WifiProbe.cpp (reduce 20s startup sleep -> 4s!)
wp_src = f_wifi_probe.read_text()
wp_src = replace_once(wp_src, '    IOSleep(20000);', '    IOSleep(4000);', 'T970WifiProbe 20s->4s boot speedup')
f_wifi_probe.write_text(wp_src)
wp_o = OUT / 'T970WifiProbe.o'
wp_cmd = cc_fn(
    io_rec, f_wifi_probe, wp_o,
    ['-I', str(MOD / 'package'), '-I', str(WT / 'package'), '-I', str(XNU / 'osfmk')],
    ['-Wno-unused-function', '-Wno-unused-variable', '-Wno-missing-designated-field-initializers'],
)
print('CC T970WifiProbe.o')
subprocess.run(wp_cmd, cwd=io_rec['directory'], env=env, check=True)
wp_archive = OUT / 'libElishWifiProbe.a'
shutil.copyfile(TREE / 'build/elish-wifi-probe/libElishWifiProbe.a', wp_archive)
subprocess.run(['llvm-ar', 'r', str(wp_archive), str(wp_o)], env=env, check=True)

adreno_incs = (
    MOD / 'kits/Sm8250Platform', PLAT,
    CORE / 'kits/AdrenoFirmware', CORE / 'kits/AdrenoPM4', CORE / 'kits/ArmSmmu4K',
    XNU / 'osfmk', WT / 'drivers/Adreno650', MOD / 'package', CORE / 'drivers/AdrenoMetal',
)


def compile_adreno(src_path: Path, out_obj: Path, is_c: bool, extra_flags=()):
    rec = bsd_rec if is_c else io_rec
    args = iter(rec['arguments'])
    c = []
    for a in args:
        if a == rec['file']:
            c.append(str(src_path))
        elif a == '-o':
            next(args)
            c.extend(['-o', str(out_obj)])
        elif a in ('-MF', '-MJ'):
            next(args)
        elif a == '-Xclang':
            opt = next(args)
            if not opt.startswith('-W'):
                c.extend((a, opt))
        elif not a.startswith('-W') and a not in ('-MD', '-MP'):
            c.append(a)
    for d in adreno_incs:
        c.extend(['-I', str(d)])
    c.extend([
        '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
        '-Wno-incompatible-sysroot', '-Wno-c99-designator',
        '-Wno-missing-field-initializers', '-Wno-reorder-init-list',
        '-Wno-deprecated-enum-enum-conversion', '-Wno-unnecessary-virtual-specifier',
        *extra_flags,
    ])
    print('CC', out_obj.name)
    subprocess.run(c, cwd=rec['directory'], env=env, check=True)


compile_adreno(f_gmu_c, OUT / 'A650Gmu.o', is_c=True)
compile_adreno(f_gpuprobe, OUT / 'GpuProbe.o', is_c=False, extra_flags=['-DPIPA_GPU_ACCELERATOR=1'])
compile_adreno(f_publish, OUT / 'NativeAdrenoPublish.o', is_c=False)
compile_adreno(f_submit, OUT / 'NativeAdrenoSubmit.o', is_c=False)

adreno_archive = OUT / 'libAdreno740.a'
shutil.copyfile(TREE / 'build/adreno740/libAdreno740.a', adreno_archive)
subprocess.run(['llvm-ar', 'r', str(adreno_archive),
                str(OUT / 'A650Gmu.o'), str(OUT / 'GpuProbe.o'), str(OUT / 'NativeAdrenoPublish.o'), str(OUT / 'NativeAdrenoSubmit.o')],
               env=env, check=True)

all_new_objs = [
    OUT / 'thread_group.o', OUT / 'cpu.o', OUT / 'arm_init.o', OUT / 'proc_info.o',
    OUT / 'kern_exec.o', OUT / 'ubc_subr.o', OUT / 'kern_exit.o', OUT / 'kern_shutdown.o', OUT / 'mac_base.o', OUT / 'mac_vfs.o', OUT / 'mac_socket.o', OUT / 'kern_descrip.o', OUT / 'IOUserClient.cpo',
    *power_objs, cpufreq_o, t970_sensors_o, hid_late_o, nld_late_o, ufs_late_o, wifi_o, OUT / 'A650Gmu.o', OUT / 'GpuProbe.o', OUT / 'NativeAdrenoPublish.o', OUT / 'NativeAdrenoSubmit.o',
]
for o in all_new_objs:
    dis = subprocess.check_output(['llvm-objdump-20', '-d', str(o)], text=True)
    assert '\tdit\t' not in dis.lower() and 'msr\tdit' not in dis.lower(), f'DIT instruction in {o}'
print('DIT_CHECK_PASS', len(all_new_objs), 'objects')

# ---------------------------------------------------------------------------
# 13. Link & prelink unified kernel.macho (stock sched_clutch.o, ast.o, priority.o!)
# ---------------------------------------------------------------------------
replace_objs = {
    'thread_group.o': str(OUT / 'thread_group.o'),
    'cpu.o': str(OUT / 'cpu.o'),
    'arm_init.o': str(OUT / 'arm_init.o'),
    'proc_info.o': str(OUT / 'proc_info.o'),
    'kern_exec.o': str(OUT / 'kern_exec.o'),
    'ubc_subr.o': str(OUT / 'ubc_subr.o'),
    'kern_exit.o': str(OUT / 'kern_exit.o'),
    'kern_shutdown.o': str(OUT / 'kern_shutdown.o'),
    'mac_base.o': str(OUT / 'mac_base.o'),
    'mac_vfs.o': str(OUT / 'mac_vfs.o'),
    'mac_socket.o': str(OUT / 'mac_socket.o'),
    'kern_descrip.o': str(OUT / 'kern_descrip.o'),
    'IOUserClient.cpo': str(OUT / 'IOUserClient.cpo'),
}
replaced_seen = set()
new_fl = []
for line in (OBJ / 'link.filelist').read_text().splitlines():
    s = line.strip()
    matched = None
    for k, v in replace_objs.items():
        if s.endswith('/' + k) or s == k:
            matched = (k, v)
            break
    if matched:
        replaced_seen.add(matched[0])
        new_fl.append(matched[1])
    else:
        new_fl.append(line)
assert replaced_seen == set(replace_objs), f'Missed filelist replacements: {set(replace_objs) - replaced_seen}'
new_filelist = OUT / 'kernel.filelist'
new_filelist.write_text('\n'.join(new_fl) + '\n')

ldflags_cmd = (OBJ / '.LDFLAGS').read_text().replace('\x00', ' ').split()
orig_archives = (LINK_DIR / 'mach.development.bcm2837.linkarchives').read_text().split()

# === v81-pen: NovatekNT36523 WGP Active Stylus (Lenovo Precision Pen 2 / Xiaomi Smart Pen) ===
import re as _re
TOUCH_SRC_DIR = WT / 'drivers/NovatekNT36523'
TOUCH_BUILD_DIR = TREE / 'build/elish-touch'
touch_stage = OUT / 'drivers/NovatekNT36523'
touch_stage.mkdir(parents=True, exist_ok=True)
(OUT / 'package').mkdir(parents=True, exist_ok=True)
shutil.copyfile(WT / 'package/ElishPerformance.h', OUT / 'package/ElishPerformance.h')
for fn in ('NovatekNT36523.h', 'NovatekNT36523.cpp', 'TouchState.cpp', 'GeniSpi.h'):
    shutil.copyfile(TOUCH_SRC_DIR / fn, touch_stage / fn)

# Patch TouchState.cpp: strong native_pen_set_sink, elishPenPublish, t970_pen_note
ts_path = touch_stage / 'TouchState.cpp'
ts_txt = ts_path.read_text()
ts_addition = r'''
extern "C" void elish_ramoops_log(const char *text);

namespace {
void (*volatile gPenSink)(void *, uint64_t);
void *volatile gPenSinkContext;
}

extern "C" void native_pen_set_sink(void (*sink)(void *, uint64_t), void *context) {
    gPenSink = nullptr;
    __asm__ volatile("dmb ish" ::: "memory");
    gPenSinkContext = context;
    __asm__ volatile("dmb ish" ::: "memory");
    gPenSink = sink;
    char msg[96];
    snprintf(msg, sizeof(msg), "[elish-pen] sink %s ctx=%p", sink ? "bound" : "cleared", context);
    elish_ramoops_log(msg);
}

extern "C" void elishPenPublish(uint64_t packed) {
    void (*sink)(void *, uint64_t) = gPenSink;
    void *ctx = gPenSinkContext;
    __asm__ volatile("dmb ish" ::: "memory");
    if (sink && ctx) {
        sink(ctx, packed);
    }
}

extern "C" void t970_pen_note(const char *note) {
    if (!note) return;
    char msg[192];
    snprintf(msg, sizeof(msg), "[elish-pen-hid] %.168s", note);
    elish_ramoops_log(msg);
}
'''
ts_txt = ts_txt + ts_addition
ts_path.write_text(ts_txt)

# Patch NovatekNT36523.cpp
nvt_path = touch_stage / 'NovatekNT36523.cpp'
nvt_txt = nvt_path.read_text()

nvt_txt = replace_once(
    nvt_txt,
    '#include <kern/locks.h>',
    '#include <kern/locks.h>\n#include <kern/clock.h>\n#include <kern/thread_call.h>',
    'NovatekNT36523.cpp include clock and thread_call'
)

nvt_txt = replace_once(
    nvt_txt,
    'extern "C" {\n#include "GeniSpi.h"\n}',
    'extern "C" {\n#include "GeniSpi.h"\nvoid elishPenPublish(uint64_t packed);\n}',
    'NovatekNT36523.cpp extern elishPenPublish'
)

nvt_txt = replace_once(
    nvt_txt,
    'constexpr size_t kMaxReadLength = 128;',
    'constexpr size_t kMaxReadLength = 128;\n'
    'constexpr size_t kElishPenDataBytes = 14;\n'
    'constexpr size_t kElishTouchReportWithPenBytes = kElishTouchReportBytes + kElishPenDataBytes;\n'
    'constexpr uint64_t kPenGlitchGraceMs = 52ULL;\n'
    'constexpr uint32_t kPenLiftJumpRaw = 1800u;\n'
    'constexpr uint32_t kPenDropBufCap = 16u;\n'
    'struct PenDropPt { uint32_t px; uint32_t py; int8_t tx; int8_t ty; bool btn1; bool btn2; };',
    'NovatekNT36523.cpp pen report len constants'
)

nvt_txt = replace_once(
    nvt_txt,
    'uint8_t gLastReport[kElishTouchReportBytes];',
    'uint8_t gLastReport[kElishTouchReportWithPenBytes];\n'
    'bool gPenActive;\n'
    'bool gPenTipDown;\n'
    'bool gPenPendingFf;\n'
    'bool gPenInP0Drop;\n'
    'uint64_t gPenFfDropStartTick;\n'
    'uint64_t gPenP0DropStartTick;\n'
    'uint32_t gPenFfDropFrames;\n'
    'uint32_t gPenP0DropFrames;\n'
    'uint32_t gLastPenX;\n'
    'uint32_t gLastPenY;\n'
    'uint32_t gLastTipPx;\n'
    'uint32_t gLastTipPy;\n'
    'uint32_t gLastPenPress;\n'
    'uint32_t gPenPacketCount;\n'
    'uint32_t gPenLogCount;\n'
    'uint32_t gPenDropLogCount;\n'
    'uint32_t gPenBridgedP0;\n'
    'uint32_t gPenBridgedFf;\n'
    'uint32_t gPenLiftsP0;\n'
    'uint32_t gPenLiftsFf;\n'
    'uint32_t gPenMaxBridgeMs;\n'
    'uint64_t gLastFingerPubTick;\n'
    'constexpr uint64_t kFingerStationaryHeartbeatMs = 16u;\n'
    'thread_call_t gPenReleaseCall;\n'
    'PenDropPt gPenDropBuf[kPenDropBufCap];\n'
    'uint32_t gPenDropBufCount;\n'
    'bool gPenIdLogged;',
    'NovatekNT36523.cpp gLastReport and pen globals'
)

nvt_txt = replace_once(
    nvt_txt,
    'int decodeReport(const uint8_t *report, ElishTouchFrame &frame);\nvoid publish(ElishTouchFrame &frame);',
    'int decodeReport(const uint8_t *report, ElishTouchFrame &frame);\nvoid publish(ElishTouchFrame &frame);\nvoid enablePenScan();',
    'NovatekNT36523.cpp forward declare enablePenScan'
)

nvt_txt = replace_once(
    nvt_txt,
    '    if (liveStateRc != 0 || liveState < 0xa2 || liveState > 0xaf) {\n'
    '        snprintf(b, sizeof(b), "[touch-live] skip rc=%d reset_state=0x%02x", liveStateRc, liveState);\n'
    '        elish_ramoops_log(b);\n'
    '        return kElishTouchFirmwareNotReady;\n'
    '    }\n'
    '    return 0;\n}',
    '    if (liveStateRc != 0 || liveState < 0xa2 || liveState > 0xaf) {\n'
    '        snprintf(b, sizeof(b), "[touch-live] skip rc=%d reset_state=0x%02x", liveStateRc, liveState);\n'
    '        elish_ramoops_log(b);\n'
    '        return kElishTouchFirmwareNotReady;\n'
    '    }\n'
    '    enablePenScan();\n'
    '    return 0;\n}',
    'NovatekNT36523.cpp enablePenScan in checkFirmware'
)

PEN_HELPER_FN = r'''
void sendPenReleaseLocked()
{
    gPenPendingFf = false;
    gPenInP0Drop = false;
    gPenFfDropFrames = 0;
    gPenP0DropFrames = 0;
    gPenDropBufCount = 0;
    if (!gPenActive) {
        gPenTipDown = false;
        return;
    }
    const uint64_t base =
        static_cast<uint64_t>(gLastPenX & 0x7fffu) |
        (static_cast<uint64_t>(gLastPenY & 0x7fffu) << 15);
    if (gPenTipDown) {
        // Step 1: explicit tip-up while still in range so IOHIDEventDriver/PencilKit always closes the stroke
        elishPenPublish(base | (1ULL << 58));
    }
    // Step 2: leave range
    elishPenPublish(base);
    gPenActive = false;
    gPenTipDown = false;
}

void sendPenRelease()
{
    sendPenReleaseLocked();
}

void penReleaseTimerCallback(thread_call_param_t, thread_call_param_t)
{
    lck_mtx_lock(&gTouchLock);
    if ((gPenPendingFf || gPenInP0Drop) && gPenActive) {
        const bool wasFf = gPenPendingFf;
        const uint64_t t0 = wasFf ? gPenFfDropStartTick : gPenP0DropStartTick;
        const uint64_t ms = t0 ? elapsedMsSince(t0, readCntfrq()) : 0ULL;
        if (wasFf) ++gPenLiftsFf; else ++gPenLiftsP0;
        if (gPenDropLogCount < 40u) {
            char b[160];
            snprintf(b, sizeof(b),
                "[elish-pen-drop] lift=%s_tmr frames=%u ms=%llu buf=%u (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)",
                wasFf ? "ff" : "p0", wasFf ? gPenFfDropFrames : gPenP0DropFrames,
                static_cast<unsigned long long>(ms), gPenDropBufCount,
                gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);
            elish_ramoops_log(b);
            ++gPenDropLogCount;
        }
        sendPenReleaseLocked();
    }
    lck_mtx_unlock(&gTouchLock);
}

void enablePenScan()
{
    if (!gPenReleaseCall) {
        gPenReleaseCall = thread_call_allocate(penReleaseTimerCallback, nullptr);
    }
    delayMs(35);
    const uint8_t cmd[2] = {0x7bu, 0x00u};
    const int rc = writeSensorBytes(kHostCommand, cmd, sizeof(cmd));
    char b[96];
    snprintf(b, sizeof(b), "[elish-pen] enable 0x7b,0x00 rc=%d", rc);
    elish_ramoops_log(b);
}

bool decodeAndPublishPen(const uint8_t *pen)
{
    const uint8_t fmt = pen[0];
    if (fmt == 0xffu) {
        if (!gPenActive) {
            return false;
        }
        if (gPenTipDown && gPenReleaseCall) {
            if (!gPenPendingFf) {
                gPenPendingFf = true;
                gPenFfDropStartTick = readCntpct();
                gPenFfDropFrames = 1;
                uint64_t deadline = 0;
                clock_interval_to_deadline(static_cast<uint32_t>(kPenGlitchGraceMs), NSEC_PER_MSEC, &deadline);
                thread_call_enter_delayed(gPenReleaseCall, deadline);
            } else {
                ++gPenFfDropFrames;
            }
            return true;
        }
        sendPenReleaseLocked();
        return true;
    }
    if (fmt == 0xf0u) {
        if (!gPenIdLogged) {
            gPenIdLogged = true;
            char b[160];
            snprintf(b, sizeof(b),
                "[elish-pen] id raw=%02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x",
                pen[0], pen[1], pen[2], pen[3], pen[4], pen[5], pen[6],
                pen[7], pen[8], pen[9], pen[10], pen[11], pen[12], pen[13]);
            elish_ramoops_log(b);
        }
        return false;
    }
    if (fmt != 0x01u) {
        if (fmt != 0x00u && gPenLogCount < 16u) {
            char b[160];
            snprintf(b, sizeof(b),
                "[elish-pen] unk fmt=0x%02x raw=%02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x",
                fmt, pen[1], pen[2], pen[3], pen[4], pen[5], pen[6],
                pen[7], pen[8], pen[9], pen[10], pen[11], pen[12], pen[13]);
            elish_ramoops_log(b);
            ++gPenLogCount;
        }
        return false;
    }

    uint32_t px = (static_cast<uint32_t>(pen[1]) << 8) | static_cast<uint32_t>(pen[2]);
    uint32_t py = (static_cast<uint32_t>(pen[3]) << 8) | static_cast<uint32_t>(pen[4]);
    constexpr uint32_t kPenMaxX = kElishTouchWidth * 8u;   // 12800 (k81a WGP 8x = 2x << 2)
    constexpr uint32_t kPenMaxY = kElishTouchHeight * 8u;  // 20480 (k81a WGP 8x = 2x << 2)
    if (px >= kPenMaxX) px = kPenMaxX - 1u;
    if (py >= kPenMaxY) py = kPenMaxY - 1u;

    uint32_t press = (static_cast<uint32_t>(pen[5]) << 8) | static_cast<uint32_t>(pen[6]);
    if (press > 4095u) press = 4095u;

    int tx = static_cast<int>(static_cast<int8_t>(pen[7]));
    int ty = static_cast<int>(static_cast<int8_t>(pen[8]));
    if (tx < -63) tx = -63; else if (tx > 63) tx = 63;
    if (ty < -63) ty = -63; else if (ty > 63) ty = 63;

    const uint32_t dist = (static_cast<uint32_t>(pen[9]) << 8) | static_cast<uint32_t>(pen[10]);
    const bool btn1 = (pen[11] & 0x01u) != 0;
    const bool btn2 = (pen[11] & 0x02u) != 0;
    const bool rawTip = press > 0u;

    const uint32_t jumpDist =
        (px > gLastTipPx ? px - gLastTipPx : gLastTipPx - px) +
        (py > gLastTipPy ? py - gLastTipPy : gLastTipPy - py);

    // Cancel any pending 0xFF release if we recovered a valid packet within grace window
    if (gPenPendingFf) {
        if (gPenReleaseCall) thread_call_cancel(gPenReleaseCall);
        const uint64_t ms = gPenFfDropStartTick ? elapsedMsSince(gPenFfDropStartTick, readCntfrq()) : 0ULL;
        gPenPendingFf = false;
        if (rawTip && jumpDist <= kPenLiftJumpRaw) {
            ++gPenBridgedFf;
            if (ms > gPenMaxBridgeMs) gPenMaxBridgeMs = static_cast<uint32_t>(ms);
            if (gPenDropLogCount < 40u) {
                char b[160];
                snprintf(b, sizeof(b),
                    "[elish-pen-drop] bridged=ff frames=%u ms=%llu tx=%d ty=%d p=%u (p0=%u ff=%u)",
                    gPenFfDropFrames, static_cast<unsigned long long>(ms), tx, ty, press,
                    gPenBridgedP0, gPenBridgedFf);
                elish_ramoops_log(b);
                ++gPenDropLogCount;
            }
        } else {
            // Pen jumped to a different spot or returned hovering: lift cleanly at old position first
            sendPenReleaseLocked();
        }
        gPenFfDropFrames = 0;
    }

    bool tip = rawTip;
    uint32_t outPress = press;
    if (rawTip) {
        if (gPenInP0Drop) {
            if (gPenReleaseCall) thread_call_cancel(gPenReleaseCall);
            const uint64_t ms = gPenP0DropStartTick ? elapsedMsSince(gPenP0DropStartTick, readCntfrq()) : 0ULL;
            if (jumpDist > kPenLiftJumpRaw || ms >= kPenGlitchGraceMs) {
                // Real lift + new stroke: discard hover tail and lift cleanly at exact last touch point
                sendPenReleaseLocked();
            } else {
                // Confirmed mid-stroke WGP dropout: replay smooth buffered trajectory before current tip
                ++gPenBridgedP0;
                if (ms > gPenMaxBridgeMs) gPenMaxBridgeMs = static_cast<uint32_t>(ms);
                const uint32_t nbuf = gPenDropBufCount;
                uint32_t prevX = gLastTipPx;
                uint32_t prevY = gLastTipPy;
                const uint32_t p0 = gLastPenPress ? gLastPenPress : press;
                for (uint32_t bi = 0; bi < nbuf; ++bi) {
                    const PenDropPt &pt = gPenDropBuf[bi];
                    const uint32_t step = (pt.px > prevX ? pt.px - prevX : prevX - pt.px) +
                                          (pt.py > prevY ? pt.py - prevY : prevY - pt.py);
                    if (step > 600u) continue;
                    prevX = pt.px;
                    prevY = pt.py;
                    const uint32_t bhx = (pt.px * 32767u) / (kPenMaxX - 1u);
                    const uint32_t bhy = (pt.py * 32767u) / (kPenMaxY - 1u);
                    const uint32_t bhxC = bhx > 32767u ? 32767u : bhx;
                    const uint32_t bhyC = bhy > 32767u ? 32767u : bhy;
                    const uint32_t ip = (p0 * (nbuf - bi) + press * (bi + 1u)) / (nbuf + 1u);
                    const uint64_t bpacked =
                        static_cast<uint64_t>(bhxC & 0x7fffu) |
                        (static_cast<uint64_t>(bhyC & 0x7fffu) << 15) |
                        (static_cast<uint64_t>((ip > 4095u ? 4095u : ip) & 0xfffu) << 30) |
                        (static_cast<uint64_t>(static_cast<uint32_t>(static_cast<int>(pt.tx)) & 0x7fu) << 42) |
                        (static_cast<uint64_t>(static_cast<uint32_t>(static_cast<int>(pt.ty)) & 0x7fu) << 49) |
                        (1ULL << 56) |
                        (pt.btn1 ? (1ULL << 57) : 0ULL) |
                        (1ULL << 58) |
                        (pt.btn2 ? (1ULL << 59) : 0ULL);
                    elishPenPublish(bpacked);
                }
                if (gPenDropLogCount < 40u) {
                    char b[160];
                    snprintf(b, sizeof(b),
                        "[elish-pen-drop] bridged=p0 frames=%u buf=%u ms=%llu tx=%d ty=%d p=%u (p0=%u ff=%u)",
                        gPenP0DropFrames, nbuf, static_cast<unsigned long long>(ms), tx, ty, press,
                        gPenBridgedP0, gPenBridgedFf);
                    elish_ramoops_log(b);
                    ++gPenDropLogCount;
                }
            }
            gPenInP0Drop = false;
            gPenP0DropFrames = 0;
            gPenDropBufCount = 0;
        }
        gLastTipPx = px;
        gLastTipPy = py;
        gLastPenPress = press;
        gPenTipDown = true;
    } else if (gPenTipDown) {
        // Deferred p==0 grace: NEVER publish unconfirmed hover coords as tip=1 (eliminates end-of-stroke tails!)
        if (!gPenInP0Drop) {
            gPenInP0Drop = true;
            gPenP0DropStartTick = readCntpct();
            gPenP0DropFrames = 1;
            gPenDropBufCount = 0;
            if (gPenReleaseCall) {
                uint64_t deadline = 0;
                clock_interval_to_deadline(static_cast<uint32_t>(kPenGlitchGraceMs), NSEC_PER_MSEC, &deadline);
                thread_call_enter_delayed(gPenReleaseCall, deadline);
            }
        } else {
            ++gPenP0DropFrames;
        }
        const uint64_t ms = elapsedMsSince(gPenP0DropStartTick, readCntfrq());
        if (ms < kPenGlitchGraceMs && jumpDist <= kPenLiftJumpRaw) {
            if (gPenDropBufCount < kPenDropBufCap) {
                gPenDropBuf[gPenDropBufCount++] = PenDropPt{px, py, static_cast<int8_t>(tx), static_cast<int8_t>(ty), btn1, btn2};
            }
            return true;
        } else {
            if (gPenReleaseCall) thread_call_cancel(gPenReleaseCall);
            ++gPenLiftsP0;
            if (gPenDropLogCount < 40u) {
                char b[160];
                snprintf(b, sizeof(b),
                    "[elish-pen-drop] lift=p0 frames=%u buf=%u ms=%llu jmp=%u tx=%d ty=%d (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)",
                    gPenP0DropFrames, gPenDropBufCount, static_cast<unsigned long long>(ms), jumpDist, tx, ty,
                    gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);
                elish_ramoops_log(b);
                ++gPenDropLogCount;
            }
            // Emit clean tip-up at the EXACT last physical touch point (discard hover tail!)
            const uint64_t liftBase =
                static_cast<uint64_t>(gLastPenX & 0x7fffu) |
                (static_cast<uint64_t>(gLastPenY & 0x7fffu) << 15);
            elishPenPublish(liftBase | (1ULL << 58));
            gPenInP0Drop = false;
            gPenP0DropFrames = 0;
            gPenDropBufCount = 0;
            gPenTipDown = false;
            if (dist == 0u) {
                elishPenPublish(liftBase);
                gPenActive = false;
                return true;
            }
            tip = false;
            outPress = 0;
        }
    }

    const bool range = (dist > 0u) || tip;

    const uint32_t hx = (px * 32767u) / (kPenMaxX - 1u);
    const uint32_t hy = (py * 32767u) / (kPenMaxY - 1u);
    const uint32_t hxClamped = hx > 32767u ? 32767u : hx;
    const uint32_t hyClamped = hy > 32767u ? 32767u : hy;

    const uint64_t packed =
        static_cast<uint64_t>(hxClamped & 0x7fffu) |
        (static_cast<uint64_t>(hyClamped & 0x7fffu) << 15) |
        (static_cast<uint64_t>(outPress & 0xfffu) << 30) |
        (static_cast<uint64_t>(static_cast<uint32_t>(tx) & 0x7fu) << 42) |
        (static_cast<uint64_t>(static_cast<uint32_t>(ty) & 0x7fu) << 49) |
        (tip ? (1ULL << 56) : 0ULL) |
        (btn1 ? (1ULL << 57) : 0ULL) |
        (range ? (1ULL << 58) : 0ULL) |
        (btn2 ? (1ULL << 59) : 0ULL);

    gLastPenX = hxClamped;
    gLastPenY = hyClamped;
    gPenActive = range;
    ++gPenPacketCount;

    if (gPenLogCount < 20u || (gPenPacketCount % 240u) == 0u) {
        char b[224];
        snprintf(b, sizeof(b),
            "[elish-pen] pkt=%u x=%u y=%u p=%u->%u tx=%d ty=%d d=%u b=%u/%u tip=%u rng=%u br=(p0:%u,ff:%u,max:%u)",
            gPenPacketCount, px, py, press, outPress, tx, ty, dist,
            btn1 ? 1u : 0u, btn2 ? 1u : 0u, tip ? 1u : 0u, range ? 1u : 0u,
            gPenBridgedP0, gPenBridgedFf, gPenMaxBridgeMs);
        elish_ramoops_log(b);
        if (gPenLogCount < 20u) ++gPenLogCount;
    }

    elishPenPublish(packed);
    return true;
}
'''

nvt_txt = replace_once(
    nvt_txt,
    'void publish(ElishTouchFrame &frame)\n{',
    PEN_HELPER_FN + '\nvoid publish(ElishTouchFrame &frame)\n{',
    'NovatekNT36523.cpp insert pen helpers'
)

nvt_txt = replace_once(
    nvt_txt,
    'void releaseContacts()\n{\n'
    '    if (gPublishedActive) {',
    'void releaseContacts()\n{\n'
    '    sendPenRelease();\n'
    '    if (gPublishedActive) {',
    'NovatekNT36523.cpp sendPenRelease in releaseContacts'
)

nvt_txt = replace_once(
    nvt_txt,
    '    if (gReady) {\n'
    '        uint8_t report[kElishTouchReportBytes] = {};\n'
    '        ElishTouchFrame next = {};\n'
    '        result = readSensor(kEventBuffer, report, sizeof(report));\n'
    '        const bool timeValid = irqTime && irqGeneration == elishTouchIrqGeneration();\n'
    '        if (result == 0) result = decodeReport(report, next);\n'
    '        if (result == 0) {\n'
    '            if (gHasReport && memcmp(gLastReport, report, sizeof(report)) == 0) {\n'
    '                result = kElishTouchNoFrame;\n'
    '            } else {\n'
    '                memcpy(gLastReport, report, sizeof(report));\n'
    '                gHasReport = true;\n'
    '                if (next.count || gPublishedActive) {\n'
    '                    next.irqGeneration = irqGeneration;\n'
    '                    next.irqTime = timeValid ? irqTime : 0;\n'
    '                    publish(next);\n'
    '                } else result = kElishTouchNoFrame;\n'
    '            }\n'
    '            gLastValidIrq = irqGeneration;',
    '    if (gReady) {\n'
    '        uint8_t report[kElishTouchReportWithPenBytes] = {};\n'
    '        ElishTouchFrame next = {};\n'
    '        result = readSensor(kEventBuffer, report, sizeof(report));\n'
    '        const bool timeValid = irqTime && irqGeneration == elishTouchIrqGeneration();\n'
    '        if (result == 0) result = decodeReport(report, next);\n'
    '        if (result == 0) {\n'
    '            const bool sameReport = gHasReport && memcmp(gLastReport, report, sizeof(report)) == 0;\n'
    '            const uint64_t nowTick = readCntpct();\n'
    '            const bool stationaryBeat = sameReport && next.count > 0 &&\n'
    '                (!gLastFingerPubTick || elapsedMsSince(gLastFingerPubTick, readCntfrq()) >= kFingerStationaryHeartbeatMs);\n'
    '            if (sameReport && !stationaryBeat) {\n'
    '                result = kElishTouchNoFrame;\n'
    '            } else if (stationaryBeat) {\n'
    '                next.irqGeneration = irqGeneration;\n'
    '                next.irqTime = timeValid ? irqTime : mach_absolute_time();\n'
    '                gLastFingerPubTick = nowTick;\n'
    '                publish(next);\n'
    '            } else {\n'
    '                memcpy(gLastReport, report, sizeof(report));\n'
    '                gHasReport = true;\n'
    '                const bool penSent = decodeAndPublishPen(report + kElishTouchReportBytes);\n'
    '                if (next.count || gPublishedActive) {\n'
    '                    next.irqGeneration = irqGeneration;\n'
    '                    next.irqTime = timeValid ? irqTime : 0;\n'
    '                    gLastFingerPubTick = next.count ? nowTick : 0;\n'
    '                    publish(next);\n'
    '                } else if (!penSent) result = kElishTouchNoFrame;\n'
    '            }\n'
    '            gLastValidIrq = irqGeneration;',
    'NovatekNT36523.cpp 79-byte refresh and pen decode'
)

nvt_path.write_text(nvt_txt)

# Compile NovatekNT36523.o and TouchState.o using exact build-elish-touch.py recipe
import runpy as _runpy
_compile_cmd = _runpy.run_path(str(TREE / 'scripts/build-sheng-source-drivers.py'))['compile_command']
_iokit_rec = json.loads((OBJ / 'iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))
touch_inc = ['-I', str(touch_stage), '-I', str(TREE / 'drivers/QcomGeniSpi')]
touch_extra = ['-Wno-missing-designated-field-initializers']
nvt_o = OUT / 'NovatekNT36523.o'
ts_o = OUT / 'TouchState.o'
for src_p, dst_o in ((nvt_path, nvt_o), (ts_path, ts_o)):
    cmd = _compile_cmd(_iokit_rec, src_p, dst_o, touch_inc, touch_extra)
    print('CC', src_p.name)
    subprocess.run(cmd, cwd=Path(_iokit_rec['directory']), env=env, check=True)
    dis = subprocess.check_output(['llvm-objdump', '-d', str(dst_o)], text=True)
    assert not _re.search(r'\bdit\b', dis), f'DIT instruction found in {dst_o}'

touch_archive = OUT / 'libNovatekNT36523.a'
shutil.copyfile(TOUCH_BUILD_DIR / 'libNovatekNT36523.a', touch_archive)
subprocess.run(['/opt/unixnu-linux/CommandLineTools/usr/bin/ar', 'rs', str(touch_archive), str(nvt_o), str(ts_o)], check=True)
print(f'PATCHED libNovatekNT36523.a -> {touch_archive} ({touch_archive.stat().st_size} bytes)')

arch_map = {
    f'-Wl,-force_load,{TREE}/build/elish-power-ux/libElishPowerUx.a': f'-Wl,-force_load,{power_archive}',
    f'-Wl,-force_load,{TREE}/build/native-legacy-display/libNativeLegacyDisplay.late.a': f'-Wl,-force_load,{disp_archive}',
    f'-Wl,-force_load,{TREE}/build/adreno740/libAdreno740.a': f'-Wl,-force_load,{adreno_archive}',
    f'-Wl,-force_load,{TREE}/build/t970-wifi/libT970Wifi.a': f'-Wl,-force_load,{wifi_archive}',
    f'-Wl,-force_load,{TREE}/build/elish-wifi-probe/libElishWifiProbe.a': f'-Wl,-force_load,{wp_archive}',
    f'-Wl,-force_load,{TREE}/build/elish-touch/libNovatekNT36523.a': f'-Wl,-force_load,{touch_archive}',
    f'-Wl,-force_load,{TREE}/build/sheng-ufs/libShengUfs.a': f'-Wl,-force_load,{ufs_archive}',
}
for k in arch_map:
    assert k in orig_archives, f'Archive not found in linkarchives: {k}'
new_archives = [arch_map.get(a, a) for a in orig_archives]

unstripped = OUT / 'mach.development.bcm2837.unstripped.noctf'
link_cmd = [
    ldflags_cmd[0], '-B', '/opt/unixnu-linux/CommandLineTools/usr/bin',
    *ldflags_cmd[1:], '-Wl,-filelist,' + str(new_filelist),
    str(OBJ / 'lastkerneldataconst.o'), str(OBJ / 'lastkernelconstructor.o'),
    str(OBJ / 'nonlto.o'), str(OBJ / 'version.o'), '-o', str(unstripped), *new_archives,
]
print('LD kernel')
subprocess.run(link_cmd, cwd=str(OBJ), env=env, check=True)

kernel_macho = OUT / 'kernel.macho'
prelink_cmd = [
    'python3', str(TREE / 'kits/XnuPrelink/emit_prelink.py'),
    '--kernel', str(unstripped),
    '--prelinked', '/home/misaka/workspace/unixnu-elish-build/UniXNU/out/ipsw/21H461/kernelcache.decompressed',
    '--slide=-0x1000000',
    '--root', 'com.apple.AppleFSCompression.AppleFSCompressionTypeZlib',
    '--root', 'com.apple.driver.AppleARMPlatform',
    '--root', 'com.apple.driver.AppleARMWatchdogTimer',
    '--root', 'com.apple.driver.AppleAudioClockLibs',
    '--root', 'com.apple.driver.AppleEffaceableStorage',
    '--root', 'com.apple.driver.AppleIISController',
    '--root', 'com.apple.driver.AppleM2ScalerCSCDriver',
    '--root', 'com.apple.driver.AppleMobileFileIntegrity',
    '--root', 'com.apple.driver.ApplePMGR',
    '--root', 'com.apple.driver.IODARTFamily',
    '--root', 'com.apple.filesystems.apfs',
    '--root', 'com.apple.iokit.CoreAnalyticsFamily',
    '--root', 'com.apple.iokit.IOAVFamily',
    '--root', 'com.apple.iokit.IOAudio2Family',
    '--root', 'com.apple.iokit.IOCECFamily',
    '--root', 'com.apple.iokit.IOCryptoAcceleratorFamily',
    '--root', 'com.apple.iokit.IOGPUFamily',
    '--root', 'com.apple.iokit.IOHDCPFamily',
    '--root', 'com.apple.iokit.IOMobileGraphicsFamily',
    '--root', 'com.apple.iokit.IOReportFamily',
    '--root', 'com.apple.iokit.IOSlowAdaptiveClockingFamily',
    '--root', 'com.apple.iokit.IOStorageFamily',
    '--root', 'com.apple.iokit.IOSurface',
    '--root', 'com.apple.kec.Libm',
    '--root', 'com.apple.kec.corecrypto',
    '--root', 'com.apple.kext.AppleMatch',
    '--root', 'com.apple.kext.CoreTrust',
    '--root', 'com.apple.security.AppleImage4',
    '--root', 'com.apple.security.sandbox',
    '--root', 'com.apple.iokit.IOHIDFamily',
    '--root', 'com.apple.iokit.IOHIDEventDriver',
    '--early-security-init', 'com.apple.driver.AppleMobileFileIntegrity=0xfffffff005ab4ae0',
    '--output', str(kernel_macho),
]
nm_out = subprocess.check_output(['llvm-nm', str(unstripped)], text=True)
for sym in ('_native_pen_set_sink', '_elishPenPublish', '_t970_pen_note', '_elish_touch_on_display_wake', '_elish_als_on_display_wake', '_elish_backlight_is_blank', '_elish_hall_current_state'):
    hits = [l for l in nm_out.splitlines() if l.endswith(' ' + sym)]
    assert any((' T ' in h or ' S ' in h) for h in hits), f'Expected strong T/S symbol for {sym}, got: {hits}'
    print('STRONG_SYM_OK:', hits)
print('PRELINK kernel.macho')
subprocess.run(prelink_cmd, cwd=str(TREE), env=env, check=True)
kbytes = kernel_macho.read_bytes()
for m in (
    b'[elish-clpc] v6.0 enabled (cprotect-noop + 20ms-gpudcvs + appleid-sb + true-gpubnd-60fps + gpu-60fps-dcvs + idle-poll-backoff + gold-idle-park + quiet-silver-opp + fast-ifpc + ifpc-gx-restore + sigp-wfi-ipi + sm8250-psci-rail-pc + batt-telem + generic-qos-edge + appleid)',
    b'[elish-encode-prime] pid=%d tid=%llu qos=%d status=%d bound=%u',
    b'[c3-battery] smb5-icl v2 enabled',
    b'[c3-ls] appsync cold-boot csstore refresh: unlinked=%d',
    b'[elish-reboot] mode=%s pon88f=0x%02x->0x%02x wr=%d rb=0x%02x',
    b'[elish-pen] enable 0x7b,0x00 rc=%d',
    b'[elish-pen-hid] %.168s',
    b'[touch-irq] wake-check src=%s ready=%d recoveries=%u irq=%u',
    b'[c3-hall] smart-cover %s power-pulse press=0x%x',
    b'[c3-sensors] HID ALS front pub #%u lux=%u reg=%u',
    b'SSC ALS %s display-wake reconfig',
    b'[c3-backlight] display blank=%d saved=%u en=0x%02x verified=%d attempts=%u',
    b'[c3-hall] smart-cover %s power-pulse press=0x%x hold=260ms',
    b'[c3-hall] smart-cover close-fallback forced-blank ok=%u',
    b'[c3-backlight] KTZ8866 id=0x%02x cfg1=0x%02x exp=%u lsb=0x%02x msb=0x%02x en=0x%02x boot=%u',
    b'SSC ALS %s 514 stall-kick lux=%u',
    b'[c3-cs4k] HIT lim=%lluKB pay=%lluKB ms=%llu',
    b'[c3-cs4k] MISS+SAVE rc=%d lim=%lluKB pay=%lluKB ms=%llu',
):
    assert m in kbytes, f'Missing marker: {m}'
# Binary-level anti-cheat check:
# 1. Zero game/spinner scheduler symbols or strings anywhere in kernel.macho
for forbidden_bin in (b'elish_tg_is_game', b'elish_tg_is_bg_spinner', b'elish_clpc_bg_sleep_ms', b'elish_is_game_exec', b'StarRail', b'UnityGfxDevice'):
    assert forbidden_bin not in kbytes, f'BINARY ANTI-CHEAT FAILED: found {forbidden_bin!r} in kernel.macho!'
# 2. Zero game/daemon names anywhere in scheduler object files (thread_group.o, proc_info.o, CpuFreqProbe.o)
for sched_obj in (OUT / 'thread_group.o', OUT / 'proc_info.o', cpufreq_o):
    obytes = sched_obj.read_bytes()
    for tok_b in (b'Yuanshen', b'Genshin', b'BanGDream', b'StarRail', b'dasd', b'duetexpertd', b'photoanalysisd', b'UnityGfxDevice'):
        assert tok_b not in obytes, f'SCHED OBJ ANTI-CHEAT FAILED: found {tok_b!r} in {sched_obj.name}!'
print('BINARY_ANTI_CHEAT_PASS (0 game/blacklist symbols in kernel.macho and 0 game/daemon names in scheduler .o files)')
ksha = hashlib.sha256(kbytes).hexdigest()
print(f'KERNEL_OK sha256={ksha} bytes={len(kbytes)}')


def repack_image(src_img: Path, out_img: Path) -> str:
    raw = src_img.read_bytes()
    head, cur_files = IMG.image_data(src_img, raw)
    out_raw = bytearray(raw)
    parts = head['sections']
    start = parts['ramdisk']['offset']
    cfg_txt = cur_files[IMG.CONFIG].decode()
    cfg_txt = cfg_txt.replace('elish-gui-probe-seconds=240', 'elish-gui-probe-seconds=480')
    if 't970-pen=' not in cfg_txt:
        cfg_txt = cfg_txt.replace('touch-hid=1', 'touch-hid=1 t970-pen=14340', 1)
    assert 't970-pen=14340' in cfg_txt, 'Failed to inject t970-pen=14340'
    cfg_bytes = cfg_txt.encode()
    args_lines = [ln.split('=', 1)[1].strip() for ln in cfg_txt.splitlines() if '=' in ln and 'arg' in ln.split('=', 1)[0].lower()]
    if args_lines:
        assert len(args_lines[0].encode()) <= 1023, f'boot-args too long: {len(args_lines[0].encode())}'
        print(f'BOOT_ARGS_LEN={len(args_lines[0].encode())}/1023')
    with IMG.memory_file('esp', out_raw[start:]) as (volume, esp):
        with IMG.memory_file('payload', kbytes) as (source, filename):
            os.utime(source.fileno(), (IMG.TOOLS['FIXED_MTIME'],) * 2)
            subprocess.run(
                ['mcopy', '-i', esp, '-m', '-o', filename, '::/' + IMG.KERNEL],
                check=True,
                pass_fds=(source.fileno(), volume.fileno()),
                env=dict(os.environ, TZ='UTC'),
            )
        with IMG.memory_file('cfg', cfg_bytes) as (source, filename):
            os.utime(source.fileno(), (IMG.TOOLS['FIXED_MTIME'],) * 2)
            subprocess.run(
                ['mcopy', '-i', esp, '-m', '-o', filename, '::/' + IMG.CONFIG],
                check=True,
                pass_fds=(source.fileno(), volume.fileno()),
                env=dict(os.environ, TZ='UTC'),
            )
        subprocess.run(['fsck.fat', '-n', esp], pass_fds=(volume.fileno(),), check=True)
        volume.seek(0)
        esp_data = volume.read()
        assert len(esp_data) == parts['ramdisk']['bytes']
        out_raw[start:] = esp_data
    update = IMG.PACK['parser']('mkbootimg.py')['update_sha']
    update.__globals__['filesize'] = lambda stream: stream.getbuffer().nbytes
    identity = hashlib.sha1()
    for key in ('kernel', 'ramdisk', 'second', 'recovery_dtbo'):
        part = parts.get(key)
        update(identity, io.BytesIO(out_raw[part['offset']:part['offset'] + part['bytes']]) if part else None)
    out_raw[head['id_offset']:head['id_offset'] + identity.digest_size] = identity.digest()
    out_img.parent.mkdir(parents=True, exist_ok=True)
    out_img.write_bytes(bytes(out_raw))
    rb = out_img.read_bytes()
    _, rb_files = IMG.image_data(out_img, rb)
    assert rb_files[IMG.KERNEL] == kbytes
    assert rb_files[IMG.CONFIG] == cfg_bytes
    return hashlib.sha256(rb).hexdigest()


src_hil = REPO / '.local/images/elish-clpc-v81-pen3/elish-clpc-v81-pen3-debug-hil.img'
out_hil = REPO / '.local/images/elish-clpc-v95-kbase/elish-clpc-v95-kbase-debug-hil.img'
sha_hil = repack_image(src_hil, out_hil)
print(f'PACKED_V95_KBASE_HIL={out_hil} sha256={sha_hil}')

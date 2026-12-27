#!/usr/bin/env python3
"""Generate build_v88_kernel.py from build_v87_kernel.py.

v88 fixes 3 daily-driver issues cleanly out-of-tree:
1. Touch permanent death after long idle / sleep-wake (ElishUfs.cpp + ElishBacklight.cpp):
   - Remove permanent worker thread suicide (return;) on restartTouch() failure; retry with backoff.
   - Remove hard recoveries < 3 cap; use rate-limited unlimited recovery (3s cooldown).
   - Add elish_touch_on_display_wake() hooked from elish_backlight_set_blank(false) so every
     screen wake clears stale sleep/IRQ fault state, verifies elishTouchCheckReady(), restarts
     NT36523 (re-enabling WGP active stylus scan) if needed, and re-arms GPIO 39 IRQ.
   - Add 15s periodic elishTouchCheckReady() liveness check + sustained read-error recovery.
2. Hall sensor smart cover sleep/wake (ButtonProbe.cpp + NativeHidInput.cpp + ElishBacklight.cpp):
   - ButtonProbe: 25ms poll / 150ms debounce (matches Linux elish DTS; eliminates flap bounce & 5x wakeups).
   - Export elish_backlight_is_blank() & elish_hall_current_state().
   - NativeHidInput: replace ignored 0x01/0x82+0x83 Desktop Sleep/Wake with state-aware Consumer
     Power (Report 2 bit 1, 50ms timer pulse + 450ms race-sync check), ignoring lid when tablet=1.
3. Auto-brightness / ALS reliability (T970Sensors.cpp + NativeHidInput.cpp + ElishBacklight.cpp):
   - T970Sensors: kick stuck tcs3701 514 stream (DISABLE -> re-Configure) after 6s silence or on
     display wake (elish_als_on_display_wake), and emit steady-light 4s heartbeat to CoreBrightness AABC.
   - ElishBacklight: allowlist brightness-nits / brightness-nits-cap / DisplayBrightnessSliderPosition /
     CompensationTweak and log DisplayBrightness dict keys for diagnostics.
   - ElishAmbientLight: log publish milestones to USB serial for live verification.
"""
from pathlib import Path

SRC = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/build_v87_kernel.py')
DST = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/build_v88_kernel.py')

txt = SRC.read_text(encoding='utf-8').replace('\r\n', '\n')


def rep(old: str, new: str, label: str):
    global txt
    cnt = txt.count(old)
    assert cnt == 1, f'Anchor mismatch ({cnt}) for {label}'
    txt = txt.replace(old, new, 1)


rep(
    "WORK = Path('/tmp/elish-v87-build')",
    "WORK = Path('/tmp/elish-v88-build')",
    'workdir',
)

# Add staging directories for ElishUfs and ShengHidInput
rep(
    "    ORIG / 'osfmk/kern', ORIG / 'osfmk/arm64', ORIG / 'osfmk/arm', ORIG / 'bsd/kern', ORIG / 'security', ORIG / 'iokit/Kernel', ORIG / 'package', ORIG / 'drivers/Adreno650', ORIG / 'kits/Sm8250Platform',\n"
    "    MOD / 'osfmk/kern', MOD / 'osfmk/arm64', MOD / 'osfmk/arm', MOD / 'bsd/kern', MOD / 'security', MOD / 'iokit/Kernel', MOD / 'package', MOD / 'drivers/Adreno650', MOD / 'kits/Sm8250Platform',",
    "    ORIG / 'osfmk/kern', ORIG / 'osfmk/arm64', ORIG / 'osfmk/arm', ORIG / 'bsd/kern', ORIG / 'security', ORIG / 'iokit/Kernel', ORIG / 'package', ORIG / 'drivers/Adreno650', ORIG / 'drivers/ElishUfs', ORIG / 'drivers/ShengHidInput', ORIG / 'drivers/GopFramebuffer', ORIG / 'kits/Sm8250Platform',\n"
    "    MOD / 'osfmk/kern', MOD / 'osfmk/arm64', MOD / 'osfmk/arm', MOD / 'bsd/kern', MOD / 'security', MOD / 'iokit/Kernel', MOD / 'package', MOD / 'drivers/Adreno650', MOD / 'drivers/ElishUfs', MOD / 'drivers/ShengHidInput', MOD / 'drivers/GopFramebuffer', MOD / 'kits/Sm8250Platform',",
    'stage dirs for ElishUfs and ShengHidInput',
)

# Stage T970Sensors.cpp, ElishUfs.cpp, NativeHidInput.cpp + patch ButtonProbe.cpp, ElishBacklight.cpp, T970Sensors.cpp, ElishUfs.cpp, NativeHidInput.cpp
V88_PATCH_BLOCK = r'''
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
    'bool gDisplayBlank;\nvolatile bool gDisplayBlankAtomic;\nbool gBrightnessVerified = true;\nuint32_t gPropLogsRemaining = 48;\nuint32_t gDbDictLogsRemaining = 8;',
    'ElishBacklight atomic blank flag',
)
bl_s = replace_once(
    bl_s,
    '        strcmp(keyStr, "Commit") == 0 ||\n'
    '        strcmp(keyStr, "BrightnessControl") == 0;',
    '        strcmp(keyStr, "Commit") == 0 ||\n'
    '        strcmp(keyStr, "BrightnessControl") == 0 ||\n'
    '        strcmp(keyStr, "brightness-nits") == 0 ||\n'
    '        strcmp(keyStr, "brightness-nits-cap") == 0 ||\n'
    '        strcmp(keyStr, "DisplayBrightnessSliderPosition") == 0 ||\n'
    '        strcmp(keyStr, "CompensationTweak") == 0;',
    'ElishBacklight allowlist extra CoreBrightness properties',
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
    'static uint64_t gAlsLastDispatchTick = 0;\n'
    'static uint64_t gAlsHeartbeatTicks = 0;\n'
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
    '            clock_interval_to_deadline(2, kSecondScale, &probe.nextPollDeadline);\n'
    '            if (++probe.stalePolls == 3) {\n'
    '                // tcs3701 can stall after lux=0 in 514 mode; disable and re-subscribe cleanly.\n'
    '                sendSns(probe.port, probe.suid, T970_SNS_STD_DISABLE, nullptr, 0);\n'
    '                probe.state = AlsState::Configure;\n'
    '                probe.configureRetries = 0;\n'
    '                probe.configureRetryDeadline = 0;\n'
    '                if (gAlsKickLogsRemaining) {\n'
    '                    --gAlsKickLogsRemaining;\n'
    '                    usbLog("SSC ALS %s 514 silence kick", probe.type);\n'
    '                }\n'
    '            } else {\n'
    '                sendSns(probe.port, probe.suid, T970_SNS_STD_ON_CHANGE_CONFIG, nullptr, 0);\n'
    '            }\n'
    '        }\n'
    '        if (probe.port == kPortAlsFront && !probe.timestamp && probe.state == AlsState::Stream &&\n'
    '            probe.samples > 0 && probe.stalePolls < 3) {\n'
    '            if (!gAlsHeartbeatTicks) clock_interval_to_absolutetime_interval(4, kSecondScale, &gAlsHeartbeatTicks);\n'
    '            const uint64_t now = mach_absolute_time();\n'
    '            if (!gAlsLastDispatchTick || (now - gAlsLastDispatchTick >= gAlsHeartbeatTicks)) {\n'
    '                probe.timestamp = now;\n'
    '            }\n'
    '        }\n'
    '        if (probe.timestamp && native_hid_als_sample(probe.lux, probe.timestamp)) {\n'
    '            if (probe.port == kPortAlsFront) gAlsLastDispatchTick = probe.timestamp;\n'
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
    'extern "C" uint32_t elish_hall_current_state(void);',
    'NativeHidInput extern backlight/hall helpers',
)
hid_s = replace_once(
    hid_s,
    '    bool hallEnabled=false;',
    '    bool hallEnabled=false;\n'
    '    uint8_t hallButtons=0;\n'
    '    uint8_t hallSyncRemaining=0;\n'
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
    '    void triggerHallPowerPulse(const char *tag) {\n'
    '        if (hallButtons) return;\n'
    '        hallButtons = 2u;\n'
    '        const IOReturn press = sendCombinedConsumerReport();\n'
    '        elish_power_log("[c3-hall] smart-cover %s power-pulse press=0x%x", tag, press);\n'
    '        if (hallTimer) {\n'
    '            hallTimer->setTimeoutMS(80);\n'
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
    '            elish_power_log("[c3-hall] smart-cover power-pulse release=0x%x", rel);\n'
    '        }\n'
    '    }\n'
    '    static void hallNotify(void *context, uint32_t previous, uint32_t state) {\n'
    '        constexpr uint32_t lid = 1u;\n'
    '        if (!((previous ^ state) & lid)) return;\n'
    '        auto *self = static_cast<NativeHidInput *>(context);\n'
    '        if (!self || !self->inputLoop) return;\n'
    '        self->inputLoop->runAction(&NativeHidInput::hallAction, self, reinterpret_cast<void *>(uintptr_t(state)));\n'
    '    }\n'
    '    static IOReturn hallAction(OSObject *owner, void *stateArg, void *, void *, void *) {\n'
    '        auto *self = static_cast<NativeHidInput *>(owner);\n'
    '        if (!self->hasEventDriverCached()) return kIOReturnNotReady;\n'
    '        const uint32_t state = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(stateArg));\n'
    '        const bool lidClosed = (state & 1u) != 0;\n'
    '        const bool tabletFolded = (state & 2u) != 0;\n'
    '        const bool blank = elish_backlight_is_blank();\n'
    '        if (lidClosed && tabletFolded) {\n'
    '            elish_power_log("[c3-hall] lid=1 tablet=1 folded-back skip");\n'
    '            return kIOReturnSuccess;\n'
    '        }\n'
    '        if (lidClosed) {\n'
    '            if (!blank) self->triggerHallPowerPulse("sleep");\n'
    '            else elish_power_log("[c3-hall] lid=1 blank=1 already-asleep skip");\n'
    '        } else {\n'
    '            if (blank) self->triggerHallPowerPulse("wake");\n'
    '            else elish_power_log("[c3-hall] lid=0 blank=0 already-awake skip");\n'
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
'''

rep(
    '# ---------------------------------------------------------------------------\n# 2. Patch osfmk/kern/thread_group.c',
    V88_PATCH_BLOCK + '\n# ---------------------------------------------------------------------------\n# 2. Patch osfmk/kern/thread_group.c',
    'insert v88 source patches',
)

# Compile T970Sensors.o, NativeHidInput.late.o, and ElishUfs.late.o and update archives
V88_COMPILE_BLOCK = r'''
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
'''

rep(
    "subprocess.run(['llvm-ar', 'r', str(disp_archive), str(cpufreq_o)], env=env, check=True)",
    "subprocess.run(['llvm-ar', 'r', str(disp_archive), str(cpufreq_o)], env=env, check=True)\n" + V88_COMPILE_BLOCK,
    'compile v88 objects and update archives',
)

rep(
    "    *power_objs, cpufreq_o, wifi_o, OUT / 'A650Gmu.o', OUT / 'GpuProbe.o', OUT / 'NativeAdrenoPublish.o', OUT / 'NativeAdrenoSubmit.o',",
    "    *power_objs, cpufreq_o, t970_sensors_o, hid_late_o, nld_late_o, ufs_late_o, wifi_o, OUT / 'A650Gmu.o', OUT / 'GpuProbe.o', OUT / 'NativeAdrenoPublish.o', OUT / 'NativeAdrenoSubmit.o',",
    'DIT check includes v88 objects',
)

rep(
    "    f'-Wl,-force_load,{TREE}/build/elish-touch/libNovatekNT36523.a': f'-Wl,-force_load,{touch_archive}',",
    "    f'-Wl,-force_load,{TREE}/build/elish-touch/libNovatekNT36523.a': f'-Wl,-force_load,{touch_archive}',\n"
    "    f'-Wl,-force_load,{TREE}/build/sheng-ufs/libShengUfs.a': f'-Wl,-force_load,{ufs_archive}',",
    'override libShengUfs.a in arch_map',
)

rep(
    "for sym in ('_native_pen_set_sink', '_elishPenPublish', '_t970_pen_note'):",
    "for sym in ('_native_pen_set_sink', '_elishPenPublish', '_t970_pen_note', '_elish_touch_on_display_wake', '_elish_als_on_display_wake', '_elish_backlight_is_blank', '_elish_hall_current_state'):",
    'strong symbol check includes v88 exports',
)

rep(
    "    b'[elish-pen-hid] %.168s',\n",
    "    b'[elish-pen-hid] %.168s',\n"
    "    b'[touch-irq] wake-check src=%s ready=%d recoveries=%u irq=%u',\n"
    "    b'[c3-hall] smart-cover %s power-pulse press=0x%x',\n"
    "    b'[c3-sensors] HID ALS front pub #%u lux=%u reg=%u',\n"
    "    b'SSC ALS %s display-wake reconfig',\n"
    "    b'[c3-backlight] display blank=%d saved=%u en=0x%02x verified=%d attempts=%u',\n",
    'kernel binary markers include v88 strings',
)

rep(
    "out_hil = REPO / '.local/images/elish-clpc-v87-kbase/elish-clpc-v87-kbase-debug-hil.img'",
    "out_hil = REPO / '.local/images/elish-clpc-v88-kbase/elish-clpc-v88-kbase-debug-hil.img'",
    'kbase output path',
)
rep(
    "print(f'PACKED_V87_KBASE_HIL={out_hil} sha256={sha_hil}')",
    "print(f'PACKED_V88_KBASE_HIL={out_hil} sha256={sha_hil}')",
    'kbase print tag',
)

DST.write_text(txt, encoding='utf-8')
print(f'WROTE {DST} ({len(txt)} bytes)')

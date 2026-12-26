#!/usr/bin/env python3
"""Generate build_v81_pen.py from certified build_v80.py + Novatek NT36523 WGP Active Stylus."""
from pathlib import Path

SCRATCH = Path(r'C:\Users\he\.gemini\antigravity-cli\brain\64877d48-a6ac-4afa-bae0-a7f5d08b750f\scratch')
V80 = Path(r'C:\Users\he\.config\alma\scratch\UniXNU-elish\scripts\wsl\elish-v80-recipes\build_v80.py').read_text(encoding='utf-8')

assert "WORK = Path('/tmp/elish-v80-cprotect-dcvs-build')" in V80
v81 = V80.replace("WORK = Path('/tmp/elish-v80-cprotect-dcvs-build')", "WORK = Path('/tmp/elish-v81-pen-build')")
v81 = v81.replace("elish-clpc-sched-power-v80.patch", "elish-clpc-sched-power-v81-pen.patch")

PEN_BUILD_SNIPPET = r"""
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
    'constexpr uint64_t kPenGlitchGraceMs = 48ULL;\n'
    'constexpr uint32_t kPenLiftJumpRaw = 320u;',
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
    'thread_call_t gPenReleaseCall;\n'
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
    if (!gPenActive) {
        gPenTipDown = false;
        return;
    }
    const uint64_t packed =
        static_cast<uint64_t>(gLastPenX & 0x7fffu) |
        (static_cast<uint64_t>(gLastPenY & 0x7fffu) << 15);
    elishPenPublish(packed);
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
    if (gPenPendingFf && gPenActive) {
        const uint64_t ms = gPenFfDropStartTick ? elapsedMsSince(gPenFfDropStartTick, readCntfrq()) : 0ULL;
        ++gPenLiftsFf;
        if (gPenDropLogCount < 40u) {
            char b[160];
            snprintf(b, sizeof(b),
                "[elish-pen-drop] lift=ff frames=%u ms=%llu (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)",
                gPenFfDropFrames, static_cast<unsigned long long>(ms),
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
            if (jumpDist > kPenLiftJumpRaw) {
                // Moved to a new letter during p0 grace: lift cleanly at old point first
                sendPenReleaseLocked();
            } else {
                const uint64_t ms = gPenP0DropStartTick ? elapsedMsSince(gPenP0DropStartTick, readCntfrq()) : 0ULL;
                ++gPenBridgedP0;
                if (ms > gPenMaxBridgeMs) gPenMaxBridgeMs = static_cast<uint32_t>(ms);
                if (gPenDropLogCount < 40u) {
                    char b[160];
                    snprintf(b, sizeof(b),
                        "[elish-pen-drop] bridged=p0 frames=%u ms=%llu tx=%d ty=%d p=%u (p0=%u ff=%u)",
                        gPenP0DropFrames, static_cast<unsigned long long>(ms), tx, ty, press,
                        gPenBridgedP0, gPenBridgedFf);
                    elish_ramoops_log(b);
                    ++gPenDropLogCount;
                }
            }
            gPenInP0Drop = false;
            gPenP0DropFrames = 0;
        }
        gLastTipPx = px;
        gLastTipPy = py;
        gLastPenPress = press;
        gPenTipDown = true;
    } else if (gPenTipDown) {
        // Transient p==0 while tip was down: hold tip=1 up to 48 ms unless pen jumped away (>~40px)
        if (!gPenInP0Drop) {
            gPenInP0Drop = true;
            gPenP0DropStartTick = readCntpct();
            gPenP0DropFrames = 1;
        } else {
            ++gPenP0DropFrames;
        }
        const uint64_t ms = elapsedMsSince(gPenP0DropStartTick, readCntfrq());
        if (ms < kPenGlitchGraceMs && jumpDist <= kPenLiftJumpRaw) {
            tip = true;
            outPress = gLastPenPress ? gLastPenPress : 512u;
        } else {
            ++gPenLiftsP0;
            if (gPenDropLogCount < 40u) {
                char b[160];
                snprintf(b, sizeof(b),
                    "[elish-pen-drop] lift=p0 frames=%u ms=%llu jmp=%u tx=%d ty=%d (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)",
                    gPenP0DropFrames, static_cast<unsigned long long>(ms), jumpDist, tx, ty,
                    gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);
                elish_ramoops_log(b);
                ++gPenDropLogCount;
            }
            gPenInP0Drop = false;
            gPenP0DropFrames = 0;
            gPenTipDown = false;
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
    '            if (gHasReport && memcmp(gLastReport, report, sizeof(report)) == 0) {\n'
    '                result = kElishTouchNoFrame;\n'
    '            } else {\n'
    '                memcpy(gLastReport, report, sizeof(report));\n'
    '                gHasReport = true;\n'
    '                const bool penSent = decodeAndPublishPen(report + kElishTouchReportBytes);\n'
    '                if (next.count || gPublishedActive) {\n'
    '                    next.irqGeneration = irqGeneration;\n'
    '                    next.irqTime = timeValid ? irqTime : 0;\n'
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
"""

v81 = v81.replace("arch_map = {", PEN_BUILD_SNIPPET + "\narch_map = {")
v81 = v81.replace(
    "    f'-Wl,-force_load,{TREE}/build/t970-wifi/libT970Wifi.a': f'-Wl,-force_load,{wifi_archive}',\n}",
    "    f'-Wl,-force_load,{TREE}/build/t970-wifi/libT970Wifi.a': f'-Wl,-force_load,{wifi_archive}',\n"
    "    f'-Wl,-force_load,{TREE}/build/elish-touch/libNovatekNT36523.a': f'-Wl,-force_load,{touch_archive}',\n}"
)

v81 = v81.replace(
    "print('PRELINK kernel.macho')",
    "nm_out = subprocess.check_output(['llvm-nm', str(unstripped)], text=True)\n"
    "for sym in ('_native_pen_set_sink', '_elishPenPublish', '_t970_pen_note'):\n"
    "    hits = [l for l in nm_out.splitlines() if l.endswith(' ' + sym)]\n"
    "    assert any((' T ' in h or ' S ' in h) for h in hits), f'Expected strong T/S symbol for {sym}, got: {hits}'\n"
    "    print('STRONG_SYM_OK:', hits)\n"
    "print('PRELINK kernel.macho')"
)

v81 = v81.replace(
    "    b'[elish-reboot] mode=%s pon88f=0x%02x->0x%02x wr=%d rb=0x%02x',\n):",
    "    b'[elish-reboot] mode=%s pon88f=0x%02x->0x%02x wr=%d rb=0x%02x',\n"
    "    b'[elish-pen] enable 0x7b,0x00 rc=%d',\n"
    "    b'[elish-pen-hid] %.168s',\n):"
)

v81 = v81.replace(
    "    cfg_txt = cfg_txt.replace('elish-gui-probe-seconds=240', 'elish-gui-probe-seconds=480')",
    "    cfg_txt = cfg_txt.replace('elish-gui-probe-seconds=240', 'elish-gui-probe-seconds=480')\n"
    "    if 't970-pen=' not in cfg_txt:\n"
    "        cfg_txt = cfg_txt.replace('touch-hid=1', 'touch-hid=1 t970-pen=14340', 1)\n"
    "    assert 't970-pen=14340' in cfg_txt, 'Failed to inject t970-pen=14340'"
)

v81 = v81.replace(
    "src_daily = REPO / '.local/images/elish-clpc-v30-gpuopt-v3/elish-clpc-v30-gpuopt-v3-debug-hil.img'\n"
    "out_cand = REPO / '.local/images/elish-clpc-v80-cand/elish-clpc-v80-cand-debug-hil.img'\n"
    "sha_cand = repack_image(src_daily, out_cand)\n"
    "print(f'PACKED_V46_CAND={out_cand} sha256={sha_cand}')",
    "src_hil = REPO / '.local/images/elish-clpc-v80-rc2/elish-clpc-v80-rc2-debug-hil.img'\n"
    "src_nodog = REPO / '.local/images/elish-clpc-v80-rc2/elish-clpc-v80-rc2-nodog.img'\n"
    "out_hil = REPO / '.local/images/elish-clpc-v81-pen/elish-clpc-v81-pen-debug-hil.img'\n"
    "out_nodog = REPO / '.local/images/elish-clpc-v81-pen/elish-clpc-v81-pen-nodog.img'\n"
    "sha_hil = repack_image(src_hil, out_hil)\n"
    "sha_nodog = repack_image(src_nodog, out_nodog)\n"
    "print(f'PACKED_V81_PEN_HIL={out_hil} sha256={sha_hil}')\n"
    "print(f'PACKED_V81_PEN_NODOG={out_nodog} sha256={sha_nodog}')"
)

out_script = SCRATCH / 'build_v81_pen.py'
out_script.write_text(v81, encoding='utf-8')
print(f'WROTE {out_script} ({len(v81)} bytes)')

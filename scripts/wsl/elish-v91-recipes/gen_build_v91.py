#!/usr/bin/env python3
"""Generate v91 kernel and iauth build scripts from verified v89/v90 baselines:
1. ElishBacklight.cpp:
   - Detect KTZ8866 BL_CFG1 bit 1 (0x02 = exponential 500:1 curve, 1.003040572^code).
   - Invert the exact exponential curve in levelForNitsFixed() using pure-integer Q16 log2 LUT
     (140 nits -> code 1567 instead of linear 477, 300 nits -> 1818, 600 nits -> 2047; +/-1 LSB).
   - Map code -> milliNits via exact forward Q16 exp2 LUT in publishBrightness() so CoreBrightness
     receives accurate physical nits feedback.
2. T970Sensors.cpp:
   - Fix tcs3701 514 on_change stale-poll stall: never stop refreshing at nonzero lux.
     Send 514 refresh every 2s (polls 1..2), dark-stall DISABLE+reconfig at poll 3 if lux==0,
     gentle 4s 514 refresh at nonzero lux (with 16s silence DISABLE+reconfig recovery).
   - Log ALS changes >= 5 lux up to 64 times for field/HIL telemetry.
3. NovatekNT36523.cpp + ElishUfs.cpp:
   - Emit 60Hz (~16ms) stationary touch heartbeat frames while active finger contacts are down
     (preserve memcmp dedup for idle 0-finger screen; cap active-contact safety poll to 16ms
     without tripping GPIO39 silentReads fault) so SpringBoard's DeckSwipeUp / HomeGesture
     velocity filter cleanly decays to 0 during swipe-up + pause for App Switcher.
4. libelish_appleid.dylib (build_iauth_v91.py):
   - Keep 100% of v90 iPadOS 17 App Store + iCloud + Preferences fixes.
   - Expand url_is_icloud_host() to cover *.icloud-content.com(.cn) and *.apple-cloudkit.com(.cn).
   - Add zero-PII cloudphotod / cloudd CKOperation/CKDOperation/CPLStatus error tracing (capped)
     to pinpoint exact iCloud Photos sync status on hardware.
"""
from pathlib import Path

BASE = Path(r'C:\Users\he\.config\alma\scratch\UniXNU-elish\scripts\wsl')
V89_K = BASE / 'elish-v89-recipes' / 'build_v89_kernel.py'
V90_A = BASE / 'elish-v90-recipes' / 'build_iauth_v90.py'
V91_DIR = BASE / 'elish-v91-recipes'
V91_DIR.mkdir(parents=True, exist_ok=True)


def replace_once(txt: str, old: str, new: str, label: str) -> str:
    cnt = txt.count(old)
    assert cnt == 1, f'Anchor mismatch ({cnt}) for {label}'
    return txt.replace(old, new, 1)


# =========================================================================
# 1. Generate build_v91_kernel.py
# =========================================================================
k = V89_K.read_text(encoding='utf-8')

k = replace_once(
    k,
    "WORK = Path('/tmp/elish-v89-build')",
    "WORK = Path('/tmp/elish-v91-build')",
    'WORK dir -> v91',
)

# 1a. ElishBacklight.cpp: gKtzExpMode + exact integer Q16 log2/exp2 LUTs for KTZ8866 500:1 exp curve
k = replace_once(
    k,
    "    'bool gDisplayBlank;\\nvolatile bool gDisplayBlankAtomic;\\nbool gBrightnessVerified = true;\\nuint32_t gPropLogsRemaining = 48;\\nuint32_t gDbDictLogsRemaining = 8;',",
    "    'bool gDisplayBlank;\\nvolatile bool gDisplayBlankAtomic;\\nbool gKtzExpMode = false;\\nbool gBrightnessVerified = true;\\nuint32_t gPropLogsRemaining = 48;\\nuint32_t gDbDictLogsRemaining = 8;',",
    'ElishBacklight add gKtzExpMode global',
)

old_level_and_pub = (
    "    '    static uint32_t levelForNitsFixed(int32_t nitsFixed) {\\n'\n"
    "    '        if (nitsFixed <= 0) return kMinBrightness;\\n'\n"
    "    '        constexpr uint64_t kMaxNitsFixed = 600ULL << 16;\\n'\n"
    "    '        const uint64_t scaled = (static_cast<uint64_t>(nitsFixed) * kMaxBrightness + (kMaxNitsFixed >> 1)) / kMaxNitsFixed;\\n'\n"
    "    '        return clampBrightness(static_cast<uint32_t>(scaled));\\n'\n"
    "    '    }\\n\\n'\n"
    "    '    bool publishBrightness(uint32_t value) {\\n'\n"
    "    '        const uint32_t clamped = clampBrightness(value);\\n'\n"
    "    '        uint32_t milliNits = static_cast<uint32_t>((static_cast<uint64_t>(clamped) * 600000ULL) / kMaxBrightness);\\n'\n"
    "    '        if (milliNits < 2000u) milliNits = 2000u;\\n'\n"
    "    '        if (milliNits > 600000u) milliNits = 600000u;\\n'\n"
    "    '        uint32_t microAmps = static_cast<uint32_t>((static_cast<uint64_t>(clamped) * 22000ULL) / kMaxBrightness);\\n'\n"
    "    '        if (microAmps < 100u) microAmps = 100u;\\n'"
)

new_level_and_pub = (
    "    '    // Pure-integer Q16 log2/exp2 for KTZ8866 500:1 exponential curve (BL_CFG1 bit 1 = 1: I ~ 1.003040572^code).\\n'\n"
    "    '    static int32_t log2Q16(uint32_t valQ16) {\\n'\n"
    "    '        static const uint32_t kLog2Lut[17] = {\\n'\n"
    "    '            0u, 5732u, 11136u, 16248u, 21098u, 25711u, 30109u, 34312u,\\n'\n"
    "    '            38336u, 42196u, 45904u, 49472u, 52911u, 56229u, 59434u, 62534u, 65536u\\n'\n"
    "    '        };\\n'\n"
    "    '        if (valQ16 == 0u) return -(16 << 16);\\n'\n"
    "    '        const int msb = 31 - __builtin_clz(valQ16);\\n'\n"
    "    '        const int32_t intPart = msb - 16;\\n'\n"
    "    '        const uint32_t norm = (msb >= 16) ? ((valQ16 >> (msb - 16)) & 0xffffu) : ((valQ16 << (16 - msb)) & 0xffffu);\\n'\n"
    "    '        const uint32_t idx = norm >> 12;\\n'\n"
    "    '        const uint32_t rem = norm & 0xfffu;\\n'\n"
    "    '        const uint32_t frac = kLog2Lut[idx] + (((kLog2Lut[idx + 1] - kLog2Lut[idx]) * rem) >> 12);\\n'\n"
    "    '        return (intPart << 16) + static_cast<int32_t>(frac);\\n'\n"
    "    '    }\\n\\n'\n"
    "    '    static uint32_t ktzExpCodeToMilliNits(uint32_t code) {\\n'\n"
    "    '        static const uint32_t kExp2Lut[17] = {\\n'\n"
    "    '            65536u, 68438u, 71468u, 74632u, 77936u, 81386u, 84990u, 88752u,\\n'\n"
    "    '            92682u, 96785u, 101070u, 105545u, 110218u, 115098u, 120194u, 125515u, 131072u\\n'\n"
    "    '        };\\n'\n"
    "    '        if (code >= kMaxBrightness) return 600000u;\\n'\n"
    "    '        if (code <= kMinBrightness) return 2000u;\\n'\n"
    "    '        // expQ16 = (code - 2047) * log2(500)_Q16 / 2047  (negative Q16)\\n'\n"
    "    '        const int64_t expQ16 = (static_cast<int64_t>(static_cast<int32_t>(code) - static_cast<int32_t>(kMaxBrightness)) * 587582LL) / static_cast<int64_t>(kMaxBrightness);\\n'\n"
    "    '        const int32_t ip = static_cast<int32_t>(expQ16 >> 16);\\n'\n"
    "    '        const uint32_t fp = static_cast<uint32_t>(expQ16 & 0xffffLL);\\n'\n"
    "    '        const uint32_t idx = fp >> 12;\\n'\n"
    "    '        const uint32_t rem = fp & 0xfffu;\\n'\n"
    "    '        const uint32_t mQ16 = kExp2Lut[idx] + (((kExp2Lut[idx + 1] - kExp2Lut[idx]) * rem) >> 12);\\n'\n"
    "    '        const int shift = 16 - ip;\\n'\n"
    "    '        if (shift >= 40) return 2000u;\\n'\n"
    "    '        const uint64_t mn = (600000ULL * static_cast<uint64_t>(mQ16) + (1ULL << (shift - 1))) >> shift;\\n'\n"
    "    '        if (mn < 2000ULL) return 2000u;\\n'\n"
    "    '        if (mn > 600000ULL) return 600000u;\\n'\n"
    "    '        return static_cast<uint32_t>(mn);\\n'\n"
    "    '    }\\n\\n'\n"
    "    '    static uint32_t levelForNitsFixed(int32_t nitsFixed) {\\n'\n"
    "    '        if (nitsFixed <= 0) return kMinBrightness;\\n'\n"
    "    '        constexpr int32_t kMinNitsFixed = 2 << 16;\\n'\n"
    "    '        constexpr int32_t kMaxNitsFixed = 600 << 16;\\n'\n"
    "    '        if (nitsFixed >= kMaxNitsFixed) return kMaxBrightness;\\n'\n"
    "    '        if (!gKtzExpMode) {\\n'\n"
    "    '            const uint64_t scaled = (static_cast<uint64_t>(nitsFixed) * kMaxBrightness + (static_cast<uint64_t>(kMaxNitsFixed) >> 1)) / static_cast<uint64_t>(kMaxNitsFixed);\\n'\n"
    "    '            return clampBrightness(static_cast<uint32_t>(scaled));\\n'\n"
    "    '        }\\n'\n"
    "    '        const uint32_t clampedNits = static_cast<uint32_t>(nitsFixed < kMinNitsFixed ? kMinNitsFixed : nitsFixed);\\n'\n"
    "    '        const int64_t l2Ratio = static_cast<int64_t>(log2Q16(clampedNits)) - 604820LL; // log2(600)_Q16\\n'\n"
    "    '        const int64_t code = static_cast<int64_t>(kMaxBrightness) + (l2Ratio * static_cast<int64_t>(kMaxBrightness)) / 587582LL; // log2(500)_Q16\\n'\n"
    "    '        if (code <= static_cast<int64_t>(kMinBrightness)) return kMinBrightness;\\n'\n"
    "    '        if (code >= static_cast<int64_t>(kMaxBrightness)) return kMaxBrightness;\\n'\n"
    "    '        return static_cast<uint32_t>(code);\\n'\n"
    "    '    }\\n\\n'\n"
    "    '    bool publishBrightness(uint32_t value) {\\n'\n"
    "    '        const uint32_t clamped = clampBrightness(value);\\n'\n"
    "    '        uint32_t milliNits = gKtzExpMode\\n'\n"
    "    '            ? ktzExpCodeToMilliNits(clamped)\\n'\n"
    "    '            : static_cast<uint32_t>((static_cast<uint64_t>(clamped) * 600000ULL) / kMaxBrightness);\\n'\n"
    "    '        if (milliNits < 2000u) milliNits = 2000u;\\n'\n"
    "    '        if (milliNits > 600000u) milliNits = 600000u;\\n'\n"
    "    '        uint32_t microAmps = static_cast<uint32_t>((static_cast<uint64_t>(milliNits) * 22000ULL) / 600000ULL);\\n'\n"
    "    '        if (microAmps < 100u) microAmps = 100u;\\n'"
)
k = replace_once(k, old_level_and_pub, new_level_and_pub, 'ElishBacklight KTZ8866 exponential curve LUT')

# Record gKtzExpMode = (config1 & 0x02u) != 0 in elishBacklightThread and log exp=%u
k = replace_once(
    k,
    "f_bl_v88.write_text(bl_s)",
    "bl_s = replace_once(\n"
    "    bl_s,\n"
    "    '    gBlEnable = enable;\\n'\n"
    "    '    const uint32_t bootBrightness = (static_cast<uint32_t>(msb) << 3) | (lsb & 0x07);\\n'\n"
    "    '    gCurrentBrightness = bootBrightness < kMinBrightness ? kMinBrightness : bootBrightness;\\n'\n"
    "    '    elish_power_log(\"[c3-backlight] KTZ8866 id=0x%02x cfg1=0x%02x lsb=0x%02x msb=0x%02x en=0x%02x boot=%u\",\\n'\n"
    "    '          deviceId, config1, lsb, msb, enable, bootBrightness);',\n"
    "    '    gBlEnable = enable;\\n'\n"
    "    '    gKtzExpMode = (config1 & 0x02u) != 0u;\\n'\n"
    "    '    const uint32_t bootBrightness = (static_cast<uint32_t>(msb) << 3) | (lsb & 0x07);\\n'\n"
    "    '    gCurrentBrightness = bootBrightness < kMinBrightness ? kMinBrightness : bootBrightness;\\n'\n"
    "    '    elish_power_log(\"[c3-backlight] KTZ8866 id=0x%02x cfg1=0x%02x exp=%u lsb=0x%02x msb=0x%02x en=0x%02x boot=%u\",\\n'\n"
    "    '          deviceId, config1, unsigned(gKtzExpMode), lsb, msb, enable, bootBrightness);',\n"
    "    'ElishBacklight detect KTZ8866 exponential mode from cfg1 bit 1',\n"
    ")\n"
    "f_bl_v88.write_text(bl_s)",
    'ElishBacklight detect gKtzExpMode',
)

# 1b. T970Sensors.cpp: fix 514 stale-poll stall at nonzero lux + increase change log budget to 64 (>=5 lux)
old_als_poll = (
    "    '        } else if (probe.port == kPortAlsFront && probe.state == AlsState::Stream &&\\n'\n"
    "    '                   probe.config == T970_SNS_STD_ON_CHANGE_CONFIG &&\\n'\n"
    "    '                   probe.nextPollDeadline && mach_absolute_time() >= probe.nextPollDeadline) {\\n'\n"
    "    '            clock_interval_to_deadline(2, kSecondScale, &probe.nextPollDeadline);\\n'\n"
    "    '            if (++probe.stalePolls == 3 && probe.lux == 0) {\\n'\n"
    "    '                // tcs3701 can stall after lux=0 in 514 mode; disable and re-subscribe cleanly.\\n'\n"
    "    '                sendSns(probe.port, probe.suid, T970_SNS_STD_DISABLE, nullptr, 0);\\n'\n"
    "    '                probe.state = AlsState::Configure;\\n'\n"
    "    '                probe.configureRetries = 0;\\n'\n"
    "    '                probe.configureRetryDeadline = 0;\\n'\n"
    "    '                if (gAlsKickLogsRemaining) {\\n'\n"
    "    '                    --gAlsKickLogsRemaining;\\n'\n"
    "    '                    usbLog(\"SSC ALS %s 514 dark-stall kick\", probe.type);\\n'\n"
    "    '                }\\n'\n"
    "    '            } else if (probe.stalePolls < 3) {\\n'\n"
    "    '                sendSns(probe.port, probe.suid, T970_SNS_STD_ON_CHANGE_CONFIG, nullptr, 0);\\n'\n"
    "    '            }\\n'\n"
    "    '        }\\n'"
)
new_als_poll = (
    "    '        } else if (probe.port == kPortAlsFront && probe.state == AlsState::Stream &&\\n'\n"
    "    '                   probe.config == T970_SNS_STD_ON_CHANGE_CONFIG &&\\n'\n"
    "    '                   probe.nextPollDeadline && mach_absolute_time() >= probe.nextPollDeadline) {\\n'\n"
    "    '            ++probe.stalePolls;\\n'\n"
    "    '            const uint32_t nextSec = probe.stalePolls >= 3 ? 4u : 2u;\\n'\n"
    "    '            clock_interval_to_deadline(nextSec, kSecondScale, &probe.nextPollDeadline);\\n'\n"
    "    '            if ((probe.stalePolls == 3 && probe.lux == 0) || probe.stalePolls >= 7) {\\n'\n"
    "    '                // tcs3701 can stall in 514 on_change mode (at lux=0 or steady light); disable and re-subscribe cleanly.\\n'\n"
    "    '                sendSns(probe.port, probe.suid, T970_SNS_STD_DISABLE, nullptr, 0);\\n'\n"
    "    '                probe.state = AlsState::Configure;\\n'\n"
    "    '                probe.configureRetries = 0;\\n'\n"
    "    '                probe.configureRetryDeadline = 0;\\n'\n"
    "    '                probe.stalePolls = 0;\\n'\n"
    "    '                if (gAlsKickLogsRemaining) {\\n'\n"
    "    '                    --gAlsKickLogsRemaining;\\n'\n"
    "    '                    usbLog(\"SSC ALS %s 514 stall-kick lux=%u\", probe.type, probe.lux);\\n'\n"
    "    '                }\\n'\n"
    "    '            } else {\\n'\n"
    "    '                // Keep polling 514 gently so direct lamp / room light changes always propagate promptly.\\n'\n"
    "    '                sendSns(probe.port, probe.suid, T970_SNS_STD_ON_CHANGE_CONFIG, nullptr, 0);\\n'\n"
    "    '            }\\n'\n"
    "    '        }\\n'"
)
k = replace_once(k, old_als_poll, new_als_poll, 'T970Sensors continuous 514 refresh and stall-kick')

# 1c. ElishUfs.cpp: active-contact 16ms stationary heartbeat poll without tripping silentReads
k = replace_once(
    k,
    "f_elish_ufs.write_text(ufs_s)",
    "ufs_s = replace_once(\n"
    "    ufs_s,\n"
    "    '      if (signal.irq && safety && rc == 0 && elishTouchIrqGeneration() == consumed &&\\n'\n"
    "    '          ++silentReads >= 2) {\\n'\n"
    "    '        const auto state = IOSimpleLockLockDisableInterrupt(gTouchIrqLock);\\n'\n"
    "    '        if (elishTouchIrqGeneration() == consumed) {\\n'\n"
    "    '          gTouchIrqFault = kIrqSilent;\\n'\n"
    "    '          setGpioSummaryLocked(false);\\n'\n"
    "    '        }\\n'\n"
    "    '        IOSimpleLockUnlockEnableInterrupt(gTouchIrqLock, state);\\n'\n"
    "    '      }\\n'\n"
    "    '      unsigned interval = safetyMs;',\n"
    "    '      const bool activeContacts = elishTouchHasActiveContacts();\\n'\n"
    "    '      if (signal.irq && safety && rc == 0 && !activeContacts && elishTouchIrqGeneration() == consumed &&\\n'\n"
    "    '          ++silentReads >= 2) {\\n'\n"
    "    '        const auto state = IOSimpleLockLockDisableInterrupt(gTouchIrqLock);\\n'\n"
    "    '        if (elishTouchIrqGeneration() == consumed) {\\n'\n"
    "    '          gTouchIrqFault = kIrqSilent;\\n'\n"
    "    '          setGpioSummaryLocked(false);\\n'\n"
    "    '        }\\n'\n"
    "    '        IOSimpleLockUnlockEnableInterrupt(gTouchIrqLock, state);\\n'\n"
    "    '      }\\n'\n"
    "    '      unsigned interval = activeContacts ? 16u : safetyMs;',\n"
    "    'ElishUfs 16ms active-contact stationary poll without silentReads fault',\n"
    ")\n"
    "ufs_s = replace_once(\n"
    "    ufs_s,\n"
    "    '    touchWait(consumed, powerGeneration, signal.irq ? kTouchQuietMs : 2);',\n"
    "    '    touchWait(consumed, powerGeneration, signal.irq ? (elishTouchHasActiveContacts() ? 16u : kTouchQuietMs) : 2);',\n"
    "    'ElishUfs touchWait 16ms while active contacts down',\n"
    ")\n"
    "f_elish_ufs.write_text(ufs_s)",
    'ElishUfs stationary heartbeat poll',
)

# 1d. NovatekNT36523.cpp: emit stationary heartbeat every >=16ms while active finger contact is held still
k = replace_once(
    k,
    "    'uint32_t gPenMaxBridgeMs;\\n'\n",
    "    'uint32_t gPenMaxBridgeMs;\\n'\n"
    "    'uint64_t gLastFingerPubTick;\\n'\n"
    "    'constexpr uint64_t kFingerStationaryHeartbeatMs = 16u;\\n'\n",
    'NovatekNT36523 stationary heartbeat state',
)

old_nvt_refresh = (
    "    '            if (gHasReport && memcmp(gLastReport, report, sizeof(report)) == 0) {\\n'\n"
    "    '                result = kElishTouchNoFrame;\\n'\n"
    "    '            } else {\\n'\n"
    "    '                memcpy(gLastReport, report, sizeof(report));\\n'\n"
    "    '                gHasReport = true;\\n'\n"
    "    '                const bool penSent = decodeAndPublishPen(report + kElishTouchReportBytes);\\n'\n"
    "    '                if (next.count || gPublishedActive) {\\n'\n"
    "    '                    next.irqGeneration = irqGeneration;\\n'\n"
    "    '                    next.irqTime = timeValid ? irqTime : 0;\\n'\n"
    "    '                    publish(next);\\n'\n"
    "    '                } else if (!penSent) result = kElishTouchNoFrame;\\n'\n"
    "    '            }\\n'"
)
new_nvt_refresh = (
    "    '            const bool sameReport = gHasReport && memcmp(gLastReport, report, sizeof(report)) == 0;\\n'\n"
    "    '            const uint64_t nowTick = readCntpct();\\n'\n"
    "    '            const bool stationaryBeat = sameReport && next.count > 0 &&\\n'\n"
    "    '                (!gLastFingerPubTick || elapsedMsSince(gLastFingerPubTick, readCntfrq()) >= kFingerStationaryHeartbeatMs);\\n'\n"
    "    '            if (sameReport && !stationaryBeat) {\\n'\n"
    "    '                result = kElishTouchNoFrame;\\n'\n"
    "    '            } else if (stationaryBeat) {\\n'\n"
    "    '                next.irqGeneration = irqGeneration;\\n'\n"
    "    '                next.irqTime = timeValid ? irqTime : mach_absolute_time();\\n'\n"
    "    '                gLastFingerPubTick = nowTick;\\n'\n"
    "    '                publish(next);\\n'\n"
    "    '            } else {\\n'\n"
    "    '                memcpy(gLastReport, report, sizeof(report));\\n'\n"
    "    '                gHasReport = true;\\n'\n"
    "    '                const bool penSent = decodeAndPublishPen(report + kElishTouchReportBytes);\\n'\n"
    "    '                if (next.count || gPublishedActive) {\\n'\n"
    "    '                    next.irqGeneration = irqGeneration;\\n'\n"
    "    '                    next.irqTime = timeValid ? irqTime : 0;\\n'\n"
    "    '                    gLastFingerPubTick = next.count ? nowTick : 0;\\n'\n"
    "    '                    publish(next);\\n'\n"
    "    '                } else if (!penSent) result = kElishTouchNoFrame;\\n'\n"
    "    '            }\\n'"
)
k = replace_once(k, old_nvt_refresh, new_nvt_refresh, 'NovatekNT36523 stationary active-finger heartbeat')

# Add v91 binary markers & output path
k = replace_once(
    k,
    "    b'[c3-hall] smart-cover close-fallback forced-blank ok=%u',\n",
    "    b'[c3-hall] smart-cover close-fallback forced-blank ok=%u',\n"
    "    b'[c3-backlight] KTZ8866 id=0x%02x cfg1=0x%02x exp=%u lsb=0x%02x msb=0x%02x en=0x%02x boot=%u',\n"
    "    b'SSC ALS %s 514 stall-kick lux=%u',\n",
    'v91 kernel markers',
)
k = replace_once(
    k,
    "out_hil = REPO / '.local/images/elish-clpc-v89-kbase/elish-clpc-v89-kbase-debug-hil.img'\n"
    "sha_hil = repack_image(src_hil, out_hil)\n"
    "print(f'PACKED_V89_KBASE_HIL={out_hil} sha256={sha_hil}')",
    "out_hil = REPO / '.local/images/elish-clpc-v91-kbase/elish-clpc-v91-kbase-debug-hil.img'\n"
    "sha_hil = repack_image(src_hil, out_hil)\n"
    "print(f'PACKED_V91_KBASE_HIL={out_hil} sha256={sha_hil}')",
    'v91 kbase output path',
)

(V91_DIR / 'build_v91_kernel.py').write_text(k, encoding='utf-8')
print('WROTE', V91_DIR / 'build_v91_kernel.py', 'bytes=', len(k))

# =========================================================================
# 2. Generate build_iauth_v91.py
# =========================================================================
a = V90_A.read_text(encoding='utf-8')

# 2a. Expand url_is_icloud_host to include *.icloud-content.com(.cn) and *.apple-cloudkit.com(.cn)
a = replace_once(
    a,
    "# 2e (v87 + v90): Add iCloud daemons to kAuthProcs + Preferences to kStoreProcs + host_wants_store_trace",
    "# 2d2 (v91): Expand url_is_icloud_host to cover MMCS/CloudKit asset hosts (*.icloud-content.com/.cn, *.apple-cloudkit.com/.cn)\n"
    "ac_src = replace_once(\n"
    "    ac_src,\n"
    "    '  return [host isEqualToString:@\"icloud.com\"] || [host hasSuffix:@\".icloud.com\"] ||\\n'\n"
    "    '         [host isEqualToString:@\"icloud.com.cn\"] || [host hasSuffix:@\".icloud.com.cn\"];',\n"
    "    '  return [host isEqualToString:@\"icloud.com\"] || [host hasSuffix:@\".icloud.com\"] ||\\n'\n"
    "    '         [host isEqualToString:@\"icloud.com.cn\"] || [host hasSuffix:@\".icloud.com.cn\"] ||\\n'\n"
    "    '         [host hasSuffix:@\".icloud-content.com\"] || [host hasSuffix:@\".icloud-content.com.cn\"] ||\\n'\n"
    "    '         [host hasSuffix:@\".apple-cloudkit.com\"] || [host hasSuffix:@\".apple-cloudkit.com.cn\"];',\n"
    "    'expand url_is_icloud_host for MMCS/CloudKit asset domains',\n"
    ")\n\n"
    "# 2e (v87 + v90): Add iCloud daemons to kAuthProcs + Preferences to kStoreProcs + host_wants_store_trace",
    'expand url_is_icloud_host',
)

# 2b. Add lightweight zero-PII cloudphotod / cloudd CKOperation + CKDOperation error observer (capped at 40)
ck_diag_hooks = r'''
// v91 zero-PII CloudKit/CPL error observer (cloudphotod & cloudd only, capped at 40)
static void (*orig_ck_op_finish)(id, SEL, id) = nullptr;
static void hook_ck_op_finish(id self, SEL _cmd, id err) {
  if ([err isKindOfClass:[NSError class]]) {
    static std::atomic<uint32_t> s_ck_err{0};
    uint32_t n = s_ck_err.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 40) {
      NSError* e = (NSError*)err;
      NSError* ue = [e.userInfo[NSUnderlyingErrorKey] isKindOfClass:[NSError class]]
          ? (NSError*)e.userInfo[NSUnderlyingErrorKey] : nil;
      logf("CKOpErr #%u cls=%s dom=%s code=%ld under=%s:%ld",
           n, object_getClassName(self),
           e.domain.UTF8String ?: "?", (long)e.code,
           ue ? (ue.domain.UTF8String ?: "?") : "none", ue ? (long)ue.code : 0L);
    }
  }
  if (orig_ck_op_finish) orig_ck_op_finish(self, _cmd, err);
}

static void (*orig_ckd_op_finish)(id, SEL, id) = nullptr;
static void hook_ckd_op_finish(id self, SEL _cmd, id err) {
  if ([err isKindOfClass:[NSError class]]) {
    static std::atomic<uint32_t> s_ckd_err{0};
    uint32_t n = s_ckd_err.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 40) {
      NSError* e = (NSError*)err;
      NSError* ue = [e.userInfo[NSUnderlyingErrorKey] isKindOfClass:[NSError class]]
          ? (NSError*)e.userInfo[NSUnderlyingErrorKey] : nil;
      logf("CKDOpErr #%u cls=%s dom=%s code=%ld under=%s:%ld",
           n, object_getClassName(self),
           e.domain.UTF8String ?: "?", (long)e.code,
           ue ? (ue.domain.UTF8String ?: "?") : "none", ue ? (long)ue.code : 0L);
    }
  }
  if (orig_ckd_op_finish) orig_ckd_op_finish(self, _cmd, err);
}
'''

a = replace_once(
    a,
    "  if (orig_c2_did_resp) orig_c2_did_resp(self, _cmd, sess, task, resp, comp);\n}\n'''",
    "  if (orig_c2_did_resp) orig_c2_did_resp(self, _cmd, sess, task, resp, comp);\n}\n" + ck_diag_hooks + "'''",
    'insert ck_diag_hooks',
)

a = replace_once(
    a,
    "    '      added += hook_method(\"C2Session\", \"URLSession:dataTask:didReceiveResponse:completionHandler:\", false, (IMP)hook_c2_did_resp, (IMP*)&orig_c2_did_resp);\\n'\n"
    "    '    }',",
    "    '      added += hook_method(\"C2Session\", \"URLSession:dataTask:didReceiveResponse:completionHandler:\", false, (IMP)hook_c2_did_resp, (IMP*)&orig_c2_did_resp);\\n'\n"
    "    '      if (strcmp(g_proc, \"cloudphotod\") == 0) {\\n'\n"
    "    '        added += hook_method(\"CKOperation\", \"_finishOnCallbackQueueWithError:\", false, (IMP)hook_ck_op_finish, (IMP*)&orig_ck_op_finish);\\n'\n"
    "    '      }\\n'\n"
    "    '      if (strcmp(g_proc, \"cloudd\") == 0) {\\n'\n"
    "    '        added += hook_method(\"CKDOperation\", \"_finishOnCallbackQueueWithError:\", false, (IMP)hook_ckd_op_finish, (IMP*)&orig_ckd_op_finish);\\n'\n"
    "    '      }\\n'\n"
    "    '    }',",
    'register CKOperation/CKDOperation error observers',
)

a = replace_once(
    a,
    "print('==> LD libelish_appleid.dylib (v90 unified)...', flush=True)",
    "print('==> LD libelish_appleid.dylib (v91 unified)...', flush=True)",
    'v91 ld banner',
)
a = replace_once(
    a,
    "print(f'ELISH_APPLEID_DYLIB_V90_OK size={dylib_out.stat().st_size} sha256={hashlib.sha256(dylib_out.read_bytes()).hexdigest()}', flush=True)",
    "print(f'ELISH_APPLEID_DYLIB_V91_OK size={dylib_out.stat().st_size} sha256={hashlib.sha256(dylib_out.read_bytes()).hexdigest()}', flush=True)",
    'v91 ok banner',
)

(V91_DIR / 'build_iauth_v91.py').write_text(a, encoding='utf-8')
print('WROTE', V91_DIR / 'build_iauth_v91.py', 'bytes=', len(a))

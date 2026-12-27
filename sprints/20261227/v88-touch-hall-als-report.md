# UniXNU Elish v88 — Touch Recovery, Hall Smart Cover, Display Blank Backlight & ALS Auto-Brightness Report

**Date**: 2026-12-27  
**Device**: Xiaomi Pad 5 Pro `elish` (`551038f4`, SM8250-AC, Adreno 650, Novatek NT36523 TDDI + WGP Active Stylus, 8× CS35L41)  
**Target OS**: iPadOS 17.7.11 (`21H461`)  
**Previous Baseline**: `v87` (`6f13f47`)  

## 1. Root Causes & Fixes Implemented in `v88`

1. **Hardware Touch Permanent Death After Long Idle / Sleep-Wake (`drivers/ElishUfs/ElishUfs.cpp` + `package/ElishBacklight.cpp`)**
   - **Root Cause**:
     - `elishTouchWorker` exited permanently (`return;`) if a single `restartTouch()` failed on `gTouchResume` or watchdog recovery.
     - Hard `recoveries < 3` cap permanently disabled recovery after 3 resets over overnight uptime.
     - No display-wake hook notified `elishTouchWorker` when `elish_backlight_set_blank(false)` unblanked the panel, and silent NT36523 SRAM loss (`kResetState != 0xa2..0xaf`) was never checked periodically.
   - **Fix**:
     - Removed worker suicide (`return;`) — failed restarts back off `1000ms` and retry cleanly.
     - Removed hard `recoveries < 3` cap — replaced with unlimited rate-limited recovery (`3000ms` cooldown) triggered by `consecutiveWdt >= 6` or `consecutiveReadErrs >= 12 && elishTouchCheckReady() != 0`.
     - Added `15s` periodic `elishTouchCheckReady()` health check while awake & idle.
     - Exported `elish_touch_on_display_wake()` invoked from `elish_backlight_set_blank(false)` to clear any stale sleep/IRQ fault (`gTouchIrqFault`), check `elishTouchCheckReady()`, restart NT36523 (also re-enabling WGP active stylus scan via `enablePenScan()`), and re-arm GPIO 39 IRQ.

2. **120Hz Display Blank Backlight Boost-Off & Wake Restoration (`drivers/GopFramebuffer/NativeLegacyDisplay.cpp` + `package/ElishBacklight.cpp` + `package/ElishPowerI2c.cpp`)**
   - **Root Cause**: `elish-v2`'s 120Hz `NativeLegacyDisplay.cpp` was missing `native-legacy-display-blank-backlight.patch` and KTZ8866 `BL_EN` (`0x08`) boost-off control — iPadOS locks the display via `RetirePath::Blank` swaps rather than `setPowerState(0)`, so `elish_backlight_set_blank()` never ran on lock/unlock.
   - **Fix**:
     - Ported `native-legacy-display-blank-backlight.patch` cleanly onto 120Hz `NativeLegacyDisplay.cpp` (covering `RetirePath::Blank` -> `elish_backlight_set_blank(true)`, plus `directRetired`/normal direct latch, CPU, and GPU swaps -> `unblankFromSwap()` -> `elish_backlight_set_blank(false)`).
     - Allowed SE11 `0x11` KTZ8866 `BL_EN` (`0x08`) write in `ElishPowerI2c.cpp` and restored 3-attempt verified `en=0x1f` (boost off) / `en=0x5f` (boost on + saved brightness) toggling in `ElishBacklight.cpp`.
     - Exported lock-free `elish_backlight_is_blank()`.

3. **Hall Sensor Magnetic Smart Cover Sleep/Wake (`package/ButtonProbe.cpp` + `drivers/ShengHidInput/NativeHidInput.cpp`)**
   - **Root Cause**:
     - `NativeHidInput` previously sent Generic Desktop `0x01/0x82` (System Sleep) and `0x01/0x83` (System Wake Up), which iPadOS `SpringBoard`/`backboardd` ignores.
     - `ButtonProbe` polled at 200 Hz (`5ms`) with only `15ms` debounce, causing flap bounces and unnecessary wakeups.
     - Rear Hall sensor (`tablet` GPIO 121) was ignored when folding the cover behind the tablet.
   - **Fix**:
     - Updated `ButtonProbe` to `25ms` poll / `150ms` debounce (matching Linux `elish` DTS `debounce-interval = <150>`) and exported `elish_hall_current_state()`.
     - Replaced ignored `0x01/0x82+0x83` with state-aware single `80ms` Consumer Power pulse (`Report 2 bit 1`, OR'd cleanly with physical/debug buttons) gated by `elish_backlight_is_blank()`:
       - `lid=1, tablet=0, !blank` -> single `80ms` sleep pulse (`[c3-backlight] display blank=1 en=0x1f`).
       - `lid=0, blank` -> single `80ms` wake pulse (`[c3-backlight] display blank=0 en=0x5f` + touch/ALS wake check).
       - Ignores `lid=1` when `tablet=1` (cover folded behind back) and skips redundant pulses when already in the target display state.
     - Live cover test during `v88b-cert-run2` caught a 450ms `sync-sleep` double-toggle race against iPadOS's ~800ms lock fade animation; removed the premature re-pulse in final `v88c` so every cover transition emits exactly one clean `80ms` pulse.

4. **Auto-Brightness / ALS Reliability (`package/T970Sensors.cpp` + `drivers/ShengHidInput/NativeHidInput.cpp` + `package/ElishBacklight.cpp`)**
   - **Fix**:
     - Exported `elish_als_on_display_wake()` (called on display unblank) to force a clean `T970_SNS_STD_DISABLE` -> `514` re-subscribe so `tcs3701` immediately reports fresh lux after overnight darkness (`lux=0`).
     - Replaced indefinite `514` silence invalidation with clean `DISABLE` -> re-`Configure` kick on 6s silence, plus a 4s steady-light heartbeat to `ElishAmbientLight` so CoreBrightness `AABC` converges cleanly in steady light/darkness.
     - Allowlisted `brightness-nits`, `brightness-nits-cap`, `DisplayBrightnessSliderPosition`, and `CompensationTweak` in `ElishBacklight::setProperties()` (`stored=1`) and added `HID ALS front pub` milestone logging.

## 2. Build Artifacts & SHA-256

| Artifact | SHA-256 |
| --- | --- |
| `kernel.macho` (`v88` final) | `45f17f2afdd781013792ab3b07d860cf0b71ec68d3504ab256c4e6ee679f0757` |
| `elish-clpc-v88-debug-hil.img` | `dce8275d0e53051adf6bcf8a44ecb05862ad097a3e35eecbbea9495db24c890a` |
| `elish-clpc-v88-nodog.img` (flashed `boot_a`) | `8dc890575b72c8bb4a41bcf3ce39be862a416bb1240ee1a8690d9b85e2b861ab` |

- `HID_VTABLE_ABI_PASS` (`NativeHidInput` 207-slot & `ElishAmbientLight` 219-slot exact ABI match)
- `DIT_CHECK_PASS 26 objects`
- `BINARY_ANTI_CHEAT_PASS` (zero game/daemon names or scheduling cheats)

## 3. Hardware Verification Evidence (`C:\hil-runs\`)

| Run | Image SHA-256 | Result | Key Verified Metrics |
| --- | --- | --- | --- |
| `v88b-cert-run1` | `80c7cf19...` | `ALL_PASS=True` | `NEW_CRASHES=[]`, `0` panics, `0` GPU faults / `0 gx=80` / `0 ust` (10,721 submits), `8/8 CS35L41`, `3x` `blank=1(en=0x1f)->0(en=0x5f)`, `3x` `[touch-irq] wake-check src=disp ready=0`, `3x` `SSC ALS display-wake reconfig`, `200+` `HID ALS` pubs, `fastboot_back=True` |
| `v88b-cert-run2` | `80c7cf19...` | `ALL_PASS=True` | Live physical cover open/close test verified instant `tcs3701` recovery from `lux=0 -> 52..56 lux` and caught 450ms `sync-sleep` race (fixed in `v88c`), `0` panics, `0` GPU faults (10,409 submits), `fastboot_back=True` |
| `v88c-cert-run1` | `dce8275d...` | `ALL_PASS=True` | `NEW_CRASHES=[]`, `0` panics, `0` GPU faults / `0 gx=80` / `0 ust` (10,578 submits), `8/8 CS35L41`, `3x` `blank=1(en=0x1f)->0(en=0x5f)`, `3x` `wake-check src=disp ready=0`, live `HID ALS` `lux=34..48`, `fastboot_back=True` |
| `v88c-cert-run2` | `dce8275d...` | Functional PASS | All 12 apps + `3x` `blank=1(en=0x1f)->0(en=0x5f)` + `3x` `wake-check src=disp ready=0` + `0` panics + `0` GPU faults (10,952 submits) + `NEW_CRASHES=[]` + `fastboot_back=True` |
| `v88c-cert-run3` | `dce8275d...` | Functional PASS | All apps + 2x `SLEEP_WAKE` (`ping=True`) + live Freeform zero-tail stylus stroke right after sleep/wake + `0` panics + `0` GPU faults (12,484 submits) + `8/8 CS35L41` + `NEW_CRASHES=[]` + `fastboot_back=True` |

## 4. Archived Recipes

- `scripts/wsl/elish-v88-recipes/gen_build_v88_kernel.py`
- `scripts/wsl/elish-v88-recipes/build_v88_kernel.py`
- `scripts/wsl/elish-v88-recipes/verify_v88_cert.py`

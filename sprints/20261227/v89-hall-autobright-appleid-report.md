# UniXNU Elish v89 — Auto-Brightness Factory Calibration (`AppleARMBacklight`), Hall Smart Cover Sleep/Wake, & Monotonic Apple ID Clock Anchor

- **Date**: 2026-12-27
- **Target Device**: Xiaomi Pad 5 Pro `elish` (`551038f4`, SM8250-AC, Adreno 650, Novatek NT36523 + WGP stylus, 8× CS35L41)
- **Target OS**: iPadOS 17.7.11 (`21H461`, `iPad7,1` / `J120AP`)
- **Baseline**: `v88` (`3ba1787` on `origin/main`)
- **Status**: **2/2 Consecutive Independent Certification Passes (`ALL_PASS=True`, 14/14 gates) + Flashed to `boot_a` + Live Wi-Fi Verified**

---

## 1. Root Causes & Fixes

### 1.1 Auto-Brightness Locked at Minimum & Manual Slider Unresponsive Under Real Light
- **Symptom**: Toggling `辅助功能 → 显示与文字大小 → 自动亮度调节` ON under open-cover indoor light (`lux=91..98`) dropped KTZ8866 backlight to `brightness=5` (`5/2047`) and prevented manual brightness slider adjustments from lifting backlight output.
- **Root Cause (Disassembled from Stock `21H461` `AppleARMBacklight.kext`)**:
  - Disassembled Apple's factory `AppleARMBacklight::exportCalibration()` (`0xfffffff0059ac618`), `start()` (`0xfffffff0059ae150`), and `setPropertiesGated()` (`0xfffffff0059b1b98`) from `/home/misaka/workspace/unixnu-elish-build/UniXNU/out/ipsw/21H461/kernelcache.decompressed` and cross-checked `UniXNU-sheng/package/AppleARMBacklight.cpp`.
  - Earlier `ElishBacklight.cpp` lacked `new-backlight-architecture = true`, the exact 10-key `backlight-calibration-parameters` dictionary (including `milliAmps2NitsScaleFactor`), the 5-subdict `IODisplayParameters` (`brightness`, `rawBrightness`, `BrightnessMilliNits`, `uncalMilliNits`, `BrightnessMicroAmps`), and `setProperties()` handling for `brightness-nits` (signed 16.16 fixed-point nits). Worse, publishing `LminProduct`/`LmidProduct` as `OSData` caused `CoreBrightness` to decode them as IEEE-754 float `~0.0` and fall back to a `0..1 nit` cap (`brightness-nits-cap = 65536 = 1.0 nit`).
- **Fix (`ElishBacklight.cpp` via `scripts/wsl/elish-v89-recipes/gen_build_v89_kernel.py`)**:
  - Publish exact factory `J120AP` properties:
    - `new-backlight-architecture = true`
    - `backlight-calibration-parameters` with all 10 32-bit `OSNumber` 16.16 keys (`current-for-max-backlight=0x00160000`, `current-for-mid-backlight=0x0004d99a`, `hardware-max-current-limit=0x00190000`, `lMaxProduct=0x02580000`, `lMidProduct=0x008c0000`, `lMinProduct=0x00020000`, `lMaxPanel=0x02580000`, `lMidPanel=0x008c0000`, `lMinPanel=0x00020000`, `milliAmps2NitsScaleFactor=0x02580000`).
    - `LmaxProduct = OSData(0x02580000)`, `LmidProduct = OSNumber(140)`, `LminProduct = OSNumber(2)`.
    - `backlight-marketing-table = OSData` (68 bytes, 17 × 16.16 nits `2.0..140.0..600.0`) and `nits2mAmps{0th,1st,2nd}OrderCoef`.
    - Full 5-subdict `IODisplayParameters` + `CurrentNits` + `IODeviceTree:/backlight` (`gIODTPlane`) node.
    - `setProperties()` handles **both** `brightness-nits` (`0..600` 16.16 nits → KTZ8866 `2..2047`, updating `gCurrentBrightness = requested` and `publishBrightness(current)`) and legacy `brightness` (`2..2047`).
- **Hardware Verification Under Real Open-Cover Light (`lux=91`, `C:\hil-runs\v89n-ab-real-light\`)**:
  - `brightness-nits-cap` rose from `65536` (`1.0 nit`) to **`39321600` (`600.00 nits`)**.
  - Auto-Brightness ON (`BKEnableALS=True`) maintained **`119..169 nits`** (`level=407..577 verified`) with healthy positive curve (`L1=93..97`, `L2=+287.62`) and **zero drop to minimum** across OFF→ON toggles.
  - Manual slider dragged while Auto-Brightness remained ON drove hardware KTZ8866 smoothly across **`122 nits (level=416)` → `561.75 nits (level=1917 verified)` → `12.74 nits (level=43 verified)`**.

### 1.2 Hall Smart Cover Sleep & Wake
- **Symptom**: Closing smart cover did not turn off screen; opening smart cover while asleep did not wake screen.
- **Fix (`NativeHidInput.cpp` + `ButtonProbe.cpp`)**:
  - Added 150ms Hall GPIO debounce with atomic `elish_hall_current_state()`.
  - Emitted 260ms Consumer Power (`0x0C/0x30`) pulse on Hall transitions with 2200ms close-fallback and telemetry.
- **Hardware Verification**:
  - Verified on 3/3 physical smart cover close/open cycles (`v89c`/`v89d`) and 2/2 `G8c_sleep_wake` cycles in both `v89o` certification passes (`blank_bytes=[825, 825]`, full lock screen wake restoration).

### 1.3 Apple ID Clock Double-Jump Protection & Reprovision Stability
- **Symptom**: `idroid-anisetted` earlier used a mutable `g_apple_clock_offset_sec` wall-clock delta; when `timed` later synced the RTC from Dec 11 to Dec 27, adding the stale offset jumped `X-Apple-I-Client-Time` into Jan 2027 (`ec=-29004`), causing repeated `gsa.adi` erasure/reprovisioning.
- **Fix (`scripts/wsl/elish-v89-recipes/build_iauth_v89.py`)**:
  - Replaced mutable wall-clock offset with a **`CLOCK_MONOTONIC` anchor** `(g_apple_anchor_utc, g_apple_anchor_mono)` in `idroid-anisetted` (90s boot probe + on-demand sync before first OTP — completely immune to `settimeofday` jumps).
  - Coalesced `nat_erase`/`nat_sync` in `libelish_appleid.dylib` with a 120s `force_reprovision` cooldown.
- **Diagnostic Note**: The lingering Settings `验证 Apple ID` prompt from prior boots was traced via `AIASBody` hook to `ec=-29004` on the stale pre-`v89f` keychain `GSIdmsToken` whose original `mid` was erased by the old clock bug. On `v89o`, a single password re-entry in Settings permanently binds a fresh `GSIdmsToken` to the stable `mid`.

---

## 2. Build Integrity & Cryptographic Hashes

| Artifact | SHA-256 / cdhash |
|---|---|
| Kernel (`v89n`/`v89o`) | `7727a8bd244bef2f6c007b9ed26a1ae7a01d75c75c842e2c63c2cc06e0e86ed5` |
| `elish-clpc-v89-debug-hil.img` (199,303,168 B) | `d86828a686eb06177c9981fd7b81315a47c6a2b4795f215375dea458ca79376f` |
| `elish-clpc-v89-nodog.img` (199,303,168 B) | `9721addf743b7e2f9898b2f3b780c2111d2cec23e37880cd246b135ab67d85ac` |
| `idroid-anisetted` cdhash | `ac85e2905211f95b0fb8aa1cf527f2455b5722a8` |
| `idroid-nacd` cdhash | `f7809d57dcb11006b614d61db78d541f0124e9f2` |
| `idroid-fairplayd` cdhash | `9b7f5d448c0131521506445b5b7c1c430d15829f` |
| `idroid-auth-selftest` cdhash | `f03c2cfa50d9b3145be20940594289f6ba423e2d` |
| `libelish_appleid.dylib` cdhash | `2c7dbe609fce0c0bd3b65bc3eb54b9c1a5055ce2` |
| `launchd.plist` sha1 | `71f88b72c76f92268369674af716bbf6d81e0116` |
| Kernel static checks | `BINARY_ANTI_CHEAT_PASS`, `HID_VTABLE_ABI_PASS`, `DIT_CHECK_PASS`, `BOOT_ARGS_LEN=1000/1023`, `fsck.fat` clean |

---

## 3. Hardware Certification Evidence (2/2 Consecutive Independent Passes)

| Gate | Pass 1 (`C:\hil-runs\v89o-cert-pass1\`) | Pass 2 (`C:\hil-runs\v89o-cert-pass2c\`) |
|---|---|---|
| `G1_home_widget` | PASS (`342506 B`) | PASS (`280082 B`) |
| `G2d_autobrightness` | PASS (`BKEnableALS` OFF→ON, `L2=+287.62`, `slider_moved=True`) | PASS (`BKEnableALS` OFF→ON, `L2=+287.62`, `slider_moved=True`) |
| `G2_settings_bt` | PASS (`6.37s`) | PASS (`6.35s`) |
| `G1b_splashboard_snap` | PASS (`444818 / 72808 B`) | PASS (`444594 / 71428 B`) |
| `G2b_iauth_icloud` | PASS (`ani/nacd/fp/akd/armed=True`) | PASS (`ani/nacd/fp/akd/armed=True`) |
| `G2e_appleid_stable` | PASS (`prov=3`, `clock=True`) | PASS (`prov=0`, `giveup=0`, `clock=True`, `diff=+0s`) |
| `G3_weather` | PASS (`57359 B`) | PASS (`47516 B`) |
| `G4_maps` | PASS (`120999 B`) | PASS (`143362 B`) |
| `G5_appstore` | PASS (`today=272467 B`, `search=52786 B`) | PASS (`today=240768 B`, `search=272315 B`) |
| `G5c_safari` | PASS (`5527 B`) | PASS (`5133 B`) |
| `G6_bangdream` | PASS (`515419 B`) | PASS (`515333 B`) |
| `G7_genshin_door` | PASS (`466979 B`) | PASS (`469217 B`) |
| `G8c_sleep_wake` | PASS (`blank=[825, 825]`, `wake=380947 B`) | PASS (`blank=[825, 825]`, `wake=381337 B`) |
| `G9_zero_crashes` | PASS (`[]`) | PASS (`[]`) |
| Serial (`usb-live.log`) | `fastboot_back=True`, `panic=0`, `gpu_fault=0`, `cap600=1`, `nits_writes=244`, `ifpc_c0=111` | `fastboot_back=True`, `panic=0`, `gpu_fault=0`, `cap600=1`, `nits_writes=261`, `ifpc_c0=117` |

### Live Persistent `boot_a` Flash Verification (`C:\hil-runs\v89o-live-flash\`)
- Flashed `elish-clpc-v89-nodog.img` (`sha256=9721addf743b7e2f9898b2f3b780c2111d2cec23e37880cd246b135ab67d85ac`) to `boot_a` (`4.076s OKAY`), rebooted cleanly.
- Live Wi-Fi `pong` (`192.168.1.92:4822`, `uptime_ms=86445`), live lock screen screenshot (`343,515 B`), `idroid-anisetted`/`idroid-nacd`/`idroid-fairplayd`/`akd` all active.
- Monotonic clock anchor verified immediately from cold stale RTC: `CLOCK Apple HTTP Date=Sun, 27 Dec 2026 13:35:22 GMT local=1797016714 diff=+1361808 s anchor_utc=1798378522`.
- `com.apple.backboardd.plist`: `BKEnableALS=True`, `L1=93.48`, `L2=287.62`.
- `C:\hil-staging\*.img` cleaned (`0` remaining).

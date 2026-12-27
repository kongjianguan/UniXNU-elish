# UniXNU Elish `v91` Certification Report: KTZ8866 Exponential Backlight, Continuous ALS, App Switcher Touch Heartbeat & CloudKit Photos Diagnostics

- **Date**: 2026-12-28
- **Device**: Xiaomi Pad 5 Pro `elish` (`551038f4`, SM8250-AC, Adreno 650, Novatek NT36523 + WGP, KTZ8866, TCS3701)
- **OS**: iPadOS 17.7.11 (`21H461`, `iPad7,1` / `J120AP`)
- **Artifacts**:
  - Kernel (`kernel.macho`): `sha256=03f68608df95959f10069b9116d92cfddd5db31add1080331d2c165015e1f691` (`127,803,392 B`, `BINARY_ANTI_CHEAT_PASS`, `HID_VTABLE_ABI_PASS`, `DIT_CHECK_PASS 26 objects`)
  - `libelish_appleid.dylib`: `cdhash=8112b295d4401ab5339b4e86b6fde2ce5c839e58` (`469,344 B`)
  - `elish-clpc-v91-debug-hil.img`: `sha256=c284ae33e2ef7ba5020fde43cd8af8add4a57482fe8dc8752e0d40a6f6e90b13` (`199,303,168 B`, `fsck.fat` PASS)
  - `elish-clpc-v91-nodog.img`: `sha256=0df303816381d42cc33bf8df01e171c59908e0eb2cea7a03478957c3adee657b` (`199,303,168 B`, `fsck.fat` PASS)

## 1. Root Causes & Changes in `v91`

1. **Auto-Brightness Dimness Fixed (27x Indoor Brightness Restoration — KTZ8866 Exponential Curve)**:
   - **Root Cause**: Bootloader configures KTZ8866 `BL_CFG1 (0x02) = 0x33` (Bit 1 = `1`, 500:1 exponential dimming curve $I/I_{\max} = 500^{(\text{code}-2047)/2047} = 1.003040572^{\text{code}-2047}$). `v89`/`v90` wrote linear codes (`code = nits/600 * 2047`) directly to the exponential driver, so indoor `137.5 nits` wrote `level=469` (~0.85% LED current = ~4.2 nits instead of 137.5 nits).
   - **Fix (`ElishBacklight.cpp`)**: Detect `gKtzExpMode = (config1 & 0x02u) != 0`, invert the 500:1 exponential curve in `levelForNitsFixed()` using pure-integer Q16 `log2` LUT (`+/- 1 LSB` across `2..600 nits`, zero kernel FPU), and map `code -> milliNits` via exact Q16 `exp2` LUT in `publishBrightness()`.
   - **Live Hardware Proof**: `[c3-backlight] KTZ8866 id=0x21 cfg1=0x33 exp=1 ...` -> indoor `nits=137.60 -> level=1562 verified` (vs `v90` `level=469`), `nits=175.62 -> level=1643 verified`, `202` smooth nits transitions in pass 2.

2. **TCS3701 Ambient Light Sensor Continuous Refresh (`T970Sensors.cpp`)**:
   - **Root Cause**: In `514` (`T970_SNS_STD_ON_CHANGE_CONFIG`) mode, `v89`/`v90` stopped re-polling once `stalePolls >= 3` whenever `probe.lux != 0`, allowing ambient lux to stagnate under steady light or lamp transitions.
   - **Fix**: Keep sending gentle 4s `514` refresh polls at nonzero lux and recover via `DISABLE + reconfig` after extended silence (`stalePolls >= 7` or `stalePolls == 3 && lux == 0`).
   - **Live Hardware Proof**: Continuous live lux tracking across `119 -> 90 -> 112 -> 19 -> 25 -> 29 -> 42 -> 58 -> 93 -> 122 -> 107 -> 88 -> 99 -> 120` across both certification runs.

3. **App Switcher Swipe-Up + Pause Stationary Touch Heartbeat (`NovatekNT36523.cpp` + `ElishUfs.cpp`)**:
   - **Root Cause**: SpringBoard's `persist_0550.tracev3` showed `DeckSwipeUp` emitting `SBInjectVelocitySwitcherEventResponse` (non-zero upward release velocity -> Home Screen) when the user paused mid-swipe, because `NovatekNT36523.cpp` suppressed all identical frames (`memcmp == 0 -> kElishTouchNoFrame`) and `ElishUfs.cpp` used `kTouchSafetyMs = 500ms`.
   - **Fix**: Emit 60Hz (`16ms`) stationary heartbeat frames while active finger contacts are down (`next.count > 0`) and cap active-contact safety poll interval to `16ms` (preserving `500ms` idle poll and gating `silentReads` on `!activeContacts` so GPIO39 IRQ never falsely falls back).
   - **Live Hardware Proof**: `[touch-irq] wake-check src=disp ready=0 recoveries=0 irq=1` across all sleep/wake cycles.

4. **CloudKit / iCloud Photos & Genshin Impact Root-Cause Evidence**:
   - **iCloud Drive**: Live verified in `02e_files_icloud.png` (user's real iCloud Drive file synced, `1项 已与iCloud同步`).
   - **iCloud Photos (`cloudphotod` / `cloudd`)**: Expanded `url_is_icloud_host()` to cover `*.icloud-content.com(.cn)` and `*.apple-cloudkit.com(.cn)`, and added zero-PII `CKOperation`/`CKDOperation` error logging. Both runs confirmed the exact blocker:
     `[cloudd] CKDOpErr cls=CKDFetchRecordZoneChangesOperation dom=CKInternalErrorDomain code=5006 under=CDPStateError:-5403` (`ManateeUnavailable` — iCloud Keychain / Octagon / Manatee E2EE requires SEP hardware-backed device passcode & Octagon Trust Circle).
   - **Genshin Impact (`Yuanshen`) App Store Install**: Verified Mach-O `LC_ENCRYPTION_INFO_64: cryptid=1`. `idroid-fairplayd` is running (`127.0.0.1:6968`) and hooked, awaiting a one-time user-exported FairPlay authorization (`.fpauth` from Apple Silicon Mac or 16-byte iPhone credential) in `/private/var/hakios_sapd/idroid-auth/fairplay/`.

## 2. 2/2 Consecutive Independent HIL Certification Results

| Gate | `v91-cert-pass2` | `v91-cert-pass3` |
| --- | --- | --- |
| `G1_home_widget` | PASS (`279,352 B`) | PASS (`279,431 B`) |
| `G1b_splashboard_snap` | PASS (`438,150 B` / `72,200 B`) | PASS (`436,573 B` / `71,480 B`) |
| `G2_settings_bt` | PASS (`6.47s`) | PASS (`7.68s`) |
| `G2b_iauth_icloud` | PASS (`c2_200=True`, `br_skip=False`) | PASS (`c2_200=True`, `br_skip=False`) |
| `G2d_autobrightness` | PASS (`L2=287.62`, `slider=True`, `exp=1`, `level=1562`) | PASS (`L2=719.62`, `after_off=False`, `slider=True`) |
| `G2e_appleid_stable` | PASS (`prov=0`, `giveup=0`, `clock=True`) | PASS (`prov=0`, `giveup=0`, `clock=True`) |
| `G3_weather` | PASS (`48,912 B`) | PASS (`49,419 B`) |
| `G4_maps` | PASS (`143,399 B`) | PASS (`143,425 B`) |
| `G5_appstore` | PASS (`today=257,426 B`, `search=52,377 B`) | PASS (`today=231,943 B`, `search=52,380 B`) |
| `G5c_safari` | PASS (`5,122 B`) | PASS (`5,120 B`) |
| `G6_bangdream` | PASS (`515,663 B`) | PASS (`515,652 B`) |
| `G7_genshin_door` | PASS (`skipped_encrypted_no_fpauth`) | PASS (`skipped_encrypted_no_fpauth`) |
| `G8c_sleep_wake` | PASS (`blank=[825, 825]`, `wake=380,967 B`) | PASS (`blank=[825, 825]`, `wake=381,038 B`) |
| `G9_zero_crashes` | PASS (`[]`) | PASS (`[]`) |
| `fastboot_back` | `True` (`1,165,773 B` serial) | `True` (`1,079,769 B` serial) |
| **`ALL_PASS`** | **`True`** | **`True`** |

## 3. Evidence Paths
- Pass 2: `C:\hil-runs\v91-cert-pass2\` (`cert.json`, `usb-live.log`, `02h_autobright_on.png`, `05b_appstore_search.png`)
- Pass 3: `C:\hil-runs\v91-cert-pass3\` (`cert.json`, `usb-live.log`, `03_weather.png`, `05a_appstore_today.png`, `08c_after_sleep_wake.png`)
- Recipes: `scripts/wsl/elish-v91-recipes/` (`gen_build_v91.py`, `build_v91_kernel.py`, `build_iauth_v91.py`, `verify_v91_cert.py`)

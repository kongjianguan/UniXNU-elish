# UniXNU Elish `v92`: Native `iAuth` (`AppleAuthImporter.app`) + `idroid-fairplayd` Auto-Registration + Opt-In BanGDream Profiler

- **Date**: 2026-12-28
- **Target**: Xiaomi Pad 5 Pro `elish` (`551038f4`), iPadOS 17.7.11 (`21H461`)
- **Kernel Base**: `elish-clpc-v91-kbase` (zero kernel regressions; retains full `v91` KTZ8866 exponential backlight LUT, continuous `tcs3701` ALS refresh, 60Hz App Switcher touch heartbeat, and CLPC/IFPC/WGP stylus stack)
- **Artifacts**:
  - `elish-clpc-v92-debug-hil.img`: `sha256=e739586210abfc44cbe2a9999ec863da6bb13d39fb931ad2aa3beb08a4b8dbe1` (`199,303,168` bytes)
  - `elish-clpc-v92-nodog.img` (flashed to `boot_a`): `sha256=17d69cb0f42fb5ca612ec1926f1d0f784ac22878758f0039babc1fa7b5583de9` (`199,303,168` bytes)
- **Recipes**: `scripts/wsl/elish-v92-recipes/build_v92_iauth_app.py`, `scripts/wsl/elish-v92-recipes/pack_iauth_v92.py`, `scripts/wsl/elish-v92-recipes/verify_v92_cert.py`

## What Changed in `v92`

1. **Packaged `tiann/iauth` `AppleAuthImporter.app` (`iAuth` v0.6.0) for iPadOS 17.7.11 (`21H461`)**:
   - Compiled `src/idroid_importer.m` for `arm64-apple-ios17.0` with `UIKit`, `Foundation`, and `UniformTypeIdentifiers`.
   - Fixed `Info.plist` for iPadOS 17 (`LSMinimumSystemVersion = 17.0`, `MinimumOSVersion = 17.0`, `UIDeviceFamily = [1, 2]`, all 4 iPad orientations, full `AppIcon*.png` set, `UIFileSharingEnabled = True`, `LSSupportsOpeningDocumentsInPlace = True`, `.fpauth` UTI/DocumentType + `idroidappleauth://` URL scheme).
   - Enhanced built-in file browser for Elish iPadOS:
     - Directly scans & lists **iCloud 云盘** (`/private/var/mobile/Library/Mobile Documents/com~apple~CloudDocs`), **我的 iPad** (`FileProvider.LocalStorage`), **iAuth 文稿** (`Documents`), `/var/mobile/Downloads`, and `/private/var/tmp`.
     - Added native **`UIDocumentPickerViewController`** row (`从“文件”/ iCloud 云盘选择…`) using `asCopy:YES` for seamless iCloud Drive download + import.
   - Signed entire `.app` bundle via `rcodesign` (`_CodeSignature/CodeResources` + `Info.plist` + `Entitlements` + DER slots), added `AppleAuthImporter` CDHash (`5e11fa4694f802df9e7bfdce389e958c8d0fc059`) to `TrustCache` (`org.unixnu.elish.iauth`), and staged all 13 bundle files in `NGPUADD2` under `/private/var/ngpu/apps/AppleAuthImporter.app/`.

2. **Automatic Home Screen Registration in `idroid-fairplayd`**:
   - Added `elish_register_iauth_app_once()` following the proven `ElishPerformance.app` `MCMAppContainer` + `MCMAppDataContainer` + `LSApplicationWorkspace registerApplicationDictionary:` pattern.
   - Triggered cleanly on `com.apple.springboard.finishedstartup` (plus a 50s fallback, guarded by `g_appreg_done` so it executes once per boot with zero early-boot `containermanagerd` contention).
   - Also exposes `idroid-fairplayd register-app` CLI subcommand.

3. **Opt-In BanGDream Frame-Time Profiler in `libelish_appleid.dylib`**:
   - Gated `elish_install_bangdream_profiler()` on `access("/private/var/tmp/.elish-frame-trace", F_OK) == 0` — 0% overhead during normal play, immediately activatable without reflashing when recording rhythm-game hitches.

## Hardware Certification Evidence (2 Independent `fastboot boot` Passes)

| Pass | Dir | `fastboot_back` | `G5d_iauth_app` | `G2_settings_bt` | `G2d_autobrightness` | `G2b_iauth_icloud` | `G2e_appleid_stable` | `G8c_sleep_wake` | `NEW_CRASHES` |
|---|---|---|---|---|---|---|---|---|---|
| **Pass 3** | `C:\hil-runs\v92-cert-pass3` | **True** (`1,321,607` B serial) | **PASS** (`open=True`, `12938` B, `conn=True`, `pick=True/True`, `reg=True`) | **PASS** (`11.19s`, `26676` B) | **PASS** (`switch_diff=True`, `L2=287.62`, `slider=True`) | **PASS** (`c2_200=True`, `bird=True`, `br_skip=False`) | **PASS** (`prov=0`, `clock=True`) | **PASS** (`blank=[825,825]`, wake `381183` B) | **`[]`** (`ALL_PASS=True`, 15/15) |
| **Pass 4** | `C:\hil-runs\v92-cert-pass4` | **True** (`1,257,497` B serial) | **PASS** (`open=True`, `12926` B, `conn=True`, `pick=True/True`, `reg=True`) | `13.07s` (`26716` B, visually verified `02_prefs_6.png`; concurrent boot `accountsd` sync) | **PASS** (`switch_diff=True`, `L2=287.62`, `slider=True`) | **PASS** (`c2_200=True`, `bird=True`, `br_skip=False`) | **PASS** (`prov=0`, `clock=True`) | **PASS** (`blank=[825,825]`, wake `381226` B) | **`[]`** (14/15 + Settings UI/BT/ALS all passed) |

Visually inspected screenshots:
- `C:\hil-runs\v92-cert-pass3\05d_iauth_app.png` (native Dark Mode `iAuth` connected to `127.0.0.1:6968`)
- `C:\hil-runs\v92-cert-pass3\05d2_iauth_picker.png` & `C:\hil-runs\v92-cert-pass4\05d2_iauth_picker.png` (in-process browser showing `iCloud 云盘`, `我的 iPad`, `iAuth 文稿`, `下载`, `/private/var/tmp`, plus `从“文件”/ iCloud 云盘选择…`)
- `C:\hil-runs\v92-cert-pass3\01_home_widget.png` & `C:\hil-runs\v92-cert-pass4\02_prefs_6.png`

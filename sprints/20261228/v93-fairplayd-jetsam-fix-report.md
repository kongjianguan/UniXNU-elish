# UniXNU Elish `v93`: Fix `idroid-fairplayd` 6 MB Default Jetsam SIGKILL During 3.59 GB App Store IPA Decryption

- **Date**: 2026-12-28
- **Target**: Xiaomi Pad 5 Pro `elish` (`551038f4`), iPadOS 17.7.11 (`21H461`)
- **Kernel Base**: `elish-clpc-v91-kbase`
- **Artifacts**:
  - `elish-clpc-v93-debug-hil.img`: `sha256=36c28bc9aa23706890d6e99bfaf08e26527040aea0028f3f51241d1972024711` (`199,303,168` bytes)
  - `elish-clpc-v93-nodog.img` (flashed to `boot_a`): `sha256=9bffd64182c85aaf07be58158dff5133217629cf9cc1094149a0099701ec89e0` (`199,303,168` bytes)
- **Recipes**: `scripts/wsl/elish-v93-recipes/build_v93_iauth.py`, `scripts/wsl/elish-v93-recipes/pack_iauth_v93.py`, `scripts/wsl/elish-v93-recipes/verify_v93_cert.py`

## Root Cause (Live Hardware Evidence from `v92`)

After importing `authorization.fpauth` (`672` bytes) in `iAuth` and reinstalling Genshin Impact (`item=1467190251`, `3,595,087,309` bytes) from App Store:
1. `appstored` cleanly intercepted `AppInstallDownloadTask -main` and queued the job to `idroid-fairplayd` (`127.0.0.1:6968`).
2. `idroid-fairplayd` started downloading the IPA into `/private/var/tmp/CFNetworkDownload_*.tmp`, reached **251.9 MB** (attempt 1) and **305.1 MB** (attempt 2) in ~12 seconds, and was immediately killed by XNU Jetsam (`SIGKILL`, restarting `pid=72 -> 350 -> 354` with no crash report).
3. `appstored` logged `FairPlay asset status failed item=1467190251 status=0; keeping the original download path` and fell back to installing the raw encrypted (`cryptid=1`) IPA, causing Genshin Impact to crash on launch.
4. Inspection of `/System/Library/LaunchDaemons/com.apple.jetsamproperties.J120.plist` confirmed why: `Version4.Daemon.Override.Global` assigns every unlisted daemon **`ActiveSoftMemoryLimit = 6` MB, `InactiveHardMemoryLimit = 6` MB (FATAL)**, and **`LogicalWritesLimit = 1024` MB**, ignoring per-daemon `JetsamProperties` keys in individual LaunchDaemon plists.

## Fix in `v93` (Belt-and-Suspenders)

1. **Overlaid `/System/Library/LaunchDaemons/com.apple.jetsamproperties.J120.plist`** via `NGPUADD2` (`daemons/com.apple.jetsamproperties.J120.plist`):
   - `org.unixnu.elish.idroid-fairplayd`: `ActiveSoftMemoryLimit = 2048` MB, `InactiveHardMemoryLimit = 2048` MB, `LogicalWritesLimit = 32768` MB (32 GiB — covers 3.6 GB download + SINF inject + decrypted IPA write), `JetsamPriority = 140`, `EnablePressuredExit = False`.
   - `org.unixnu.elish.idroid-nacd`: `1024` MB / `4096` MB IO / `JetsamPriority = 140`.
   - `org.unixnu.elish.idroid-anisetted`: `256` MB / `2048` MB IO / `JetsamPriority = 140`.
2. **Self-raised non-fatal Jetsam limit in `idroid-fairplayd`** via `memorystatus_control(MEMORYSTATUS_CMD_SET_MEMLIMIT_PROPERTIES, ...)` (`2048` MB active & inactive, `attr=0/0` non-fatal) with live readback verification logged to `/private/var/tmp/fairplayd.log`, plus startup cleanup of stale `/private/var/tmp/CFNetworkDownload_*.tmp` files and `com.apple.private.memorystatus` + `com.apple.private.jetsam.exception` entitlements.

## Hardware Certification Evidence

| Pass | Dir | `fastboot_back` | `fairplayd` `MEMLIM` Readback | `G2_settings_bt` | `G5d_iauth_app` | `G5_appstore` | `G8c_sleep_wake` | `NEW_CRASHES` |
|---|---|---|---|---|---|---|---|---|
| **Pass 1** | `C:\hil-runs\v93-cert-pass1` | **True** (`1,176,779` B serial) | `before=(2048,2048,0/1) after=(2048,2048,0/0) rc=0` | **PASS** (`5.73s`, `26685` B) | **PASS** (`memlim_2048_ok=True`, `reg=True`) | `2613` B (CDN loading; UI rendered) | **PASS** (`blank=[825,825]`, `380894` B) | **`[]`** |
| **Pass 2** | `C:\hil-runs\v93-cert-pass2` | **True** (`1,197,585` B serial) | `before=(2048,2048,0/1) after=(2048,2048,0/0) rc=0` | **PASS** (`7.54s`, `26689` B) | **PASS** (`memlim_2048_ok=True`, `reg=True`) | **PASS** (`today=261260`, `search=51355`) | **PASS** (`blank=[825,825]`, `380986` B) | **`[]`** (**`ALL_PASS=True`**, 15/15) |

# Elish `v87` Sprint Report — App Store iOS 17 Auth, Full iCloud CloudKit/PCS/Photos/Drive/CalDAV Sync, GPU OC Decision Gate & 2/2 Certification

- **Date**: 2026-12-27
- **Device**: Xiaomi Pad 5 Pro `elish` (`551038f4`, SM8250-AC), iPadOS 17.7.11 (`21H461`)
- **Final Certified Images**:
  - `elish-clpc-v87-debug-hil.img`: `sha256=a07e682523d632aed098929b99909cbed489a9d626c3b63e132ade294a8092fa`
  - `elish-clpc-v87-nodog.img`: `sha256=58bed8514074780fc3e9f7d12d4567b4f1d426882f5e43cd307c38167ee0075a` (flashed to `boot_a`)
- **Recipes**: `scripts/wsl/elish-v87-iauth-icloud-recipes/`

---

## 1. Root Causes Fixed in `v84`–`v87`

### A. App Store Sign-In (`AMSErrorDomain:100` -> `HTTP 200` + Persistent Account)
- **Root Cause**: `tiann/iauth v0.6.0` targeted iOS 18/27 selectors:
  - `AMSURLSession -createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:` (5-arg, absent on `21H461`)
  - `AppInstallDownloadTask -mainWithCompletionHandler:` (absent on `21H461`)
- **Runtime Method Dump (`v85-probe1`, `appstored:155`)** proved exact `21H461` selectors:
  - `AMSURLSession`: `dataTaskWithRequest:signpostID:activity:completionHandler:` (4-arg), `dataTaskWithRequest:completionHandler:`, `dataTaskWithRequest:`
  - `AppInstallDownloadTask`: `main`
  - `AMSUserAgent`: `_sharedComponentFairPlayDeviceType` (present)
  - `AMSPurchaseProtocolHandler`: `handleCompletionWithTask:metrics:decodedObject:completionHandler:` (present)
- **Fix (`build_iauth_elish.py`)**:
  - Hooked `AMSURLSession -dataTaskWithRequest:signpostID:activity:completionHandler:` (plus 2-arg and 1-arg fallbacks) to rewrite `POST auth.itunes.apple.com/auth/v1/native` -> `/auth/v1/native/fast` with `MacAppStore (dt:1)` UA & aligned `X-Apple-I-MD-LU`, and capture Store auth / purchase responses.
  - Hooked `AppInstallDownloadTask -main` fallback for offline FairPlay IPA decryption (`idroid-fairplayd`).
- **Live Verification (`v86-probe1`, `v87-cert-run1`, `v87-cert-run2`)**:
  - `POST auth.itunes.apple.com/auth/v1/native/fast` returned **`HTTP 200` (3049 B)** with `mz_at0` / `mz_at_ssl` cookies; `entitlements.itunes.apple.com` returned **`HTTP 200`**.
  - App Store signed into `Yiming He (heayummy@126.com)` cleanly (`YH` avatar, Apps, Purchase History, Subscriptions) and **persisted across reboots** (`C:\hil-runs\v87-cert-run1\05a2_appstore_acct.png`, `C:\hil-runs\v87-cert-run2\05a2_appstore_acct.png`).

### B. iCloud Sync (`cloudd` 401 Storm -> 100% `HTTP 200` + PCS Identity Recovery)
- **Root Cause**:
  1. `auth_compat.mm` only enabled `g_wants_icloud_align` for `Preferences`/`appleaccountd`/`accountsd`/`ind`/`familycircled`, leaving `cloudd`, `bird`, `cloudphotod`, `assetsd`, `photolibraryd`, `mstreamd`, `remindd`, `dataaccessd`, `com.apple.sbd`, `ProtectedCloudKeySyncing` sending unaligned iPad `X-MMe-Client-Info` / `X-Mme-Device-Id` paired with synthetic Mac Anisette (`HTTP 401` + 600+ `ACD renewCredentials` retries).
  2. `BRAccountNotificationPlugin` was disabled upstream for iDroid FUSE, blocking `bird` (iCloud Drive) on UniXNU Elish's native APFS.
  3. `fmflocatord` and `fmfd` spammed `ACD renewCredentials`.
- **Fix (`gen_build_v87_kernel.py` + `build_iauth_elish.py`)**:
  - Added `cloudphotod`, `assetsd`, `photolibraryd`, `mstreamd`, `fmfd`, `remindd`, `dataaccessd` to `kern_exec.c` `k_targets[]` and `auth_compat.mm` `kAuthProcs[]`.
  - Enabled `g_wants_icloud_align` for all iCloud daemons and hooked `NSURLSession` (`dataTaskWithRequest:`, `dataTaskWithRequest:completionHandler:`, `uploadTaskWithRequest:fromData:`, `uploadTaskWithStreamedRequest:`) + `C2Session` response tracing to align `*.icloud.com(.cn)` requests.
  - Re-enabled `BRAccountNotificationPlugin` for native APFS and blocked `fmflocatord`/`fmfd` FindMy renewal storms.
- **Live Verification (`v85-probe1`, `v86-probe1`, `v87-cert-run1`, `v87-cert-run2`)**:
  - `cloudd` `C2Resp`: **65/65 `HTTP 200`** in `v85-probe1`, **32/32 `HTTP 200`** in `v86-probe1`, **0** `cloudd` renewal retries (down from 600+).
  - `com.apple.sbd` (`p218-escrowproxy.icloud.com.cn`): `/srp_init`, `/recover` (3873 B), `/get_records` (42407 B) **`HTTP 200`**; `ProtectedCloudStorage` recovered PCS registry identities for `MasterKey`, `Notes`, `com.apple.reminders`, `iCloudDrive`, `Sharing`, `Continuity`.
  - `dataaccessd`: live `PROPFIND`/`REPORT`/`GET` on `p218-caldav.icloud.com.cn` and `p218-contacts.icloud.com.cn`.
  - Home screen Notes widget visibly synced real iCloud note (`"MacBook Devices"`) from user's MacBook (`C:\hil-runs\v87-cert-run2\01_home_widget.png`); Files app opened `iCloud 云盘` cleanly (`C:\hil-runs\v87-cert-run1\02e_files_icloud.png`); Photos entered live `正在与 iCloud 同步...` state (`C:\hil-runs\v87-cert-run1\02f_photos_icloud.png`).

### C. Adreno 650 GPU OC Experiment (`v85`–`v86`) & Strict Decision Gate Revert (`v87`)
- **Tested**: Expanded `A650Gmu.c` from 8 -> 10 OPPs (`750 MHz @ lvl=384` + `800 MHz @ lvl=416`) using hardware `cmd-db` ARC corners. Cold start succeeded (`LOAD status 0`), but under real Genshin 3D load (`C:\hil-runs\v86-probe1\usb-live.log` lines 6362–6532), stepping from `perf=7 (670 MHz)` to `perf=8 (750 MHz)` caused GMU firmware `20010008` to trip GX power rail (`gx=80`), producing 1 userspace timeout (`ust=1`) and 1 recovery stall (`rs=0/1`).
- **Decision Gate**: Reverted `A650Gmu.c` and `GpuProbe.cpp` in `v87` back to the proven 8-OPP table (`305..670 MHz @ lvl=320`). Verified **0 `gx=80`, 0 `ust`, 0 `rs`, 0 `flt`** across 18,961 combined GPU submissions in `v87` cert Run 1 + Run 2.

---

## 2. 2/2 Consecutive Independent Daily-Driver Certification (`v87`)

| Metric | Run 1 (`C:\hil-runs\v87-cert-run1`) | Run 2 (`C:\hil-runs\v87-cert-run2`) |
|---|---|---|
| `ALL_PASS` | **`True`** | **`True`** |
| `G1_home_widget` | PASS (`277,472 B`) | PASS (`280,397 B`, iCloud Notes widget synced) |
| `G1b_splashboard_snap` | PASS (`328,811 B` / `52,484 B`) | PASS (`328,811 B` / `52,441 B`) |
| `G2_settings_bt` | PASS (`10.01s`) | PASS (`6.38s`) |
| `G2b_iauth_icloud` | PASS (`ani/nacd/fp/akd/armed/c2_200=True`) | PASS (`ani/nacd/fp/akd/armed/c2_200=True`) |
| `G3_weather` | PASS (`48,250 B`) | PASS (`49,029 B`) |
| `G4_maps` | PASS (`149,291 B`) | PASS (`143,101 B`) |
| `G5_appstore` | PASS (`273,761 B` / `47,843 B`, signed in) | PASS (`128,851 B` / `47,856 B`, signed in) |
| `G5c_safari` | PASS (`43,783 B`) | PASS (`43,571 B`) |
| `G6_bangdream` | PASS (`518,907 B`) | PASS (`519,007 B`) |
| `G7_genshin_door` | PASS (`507,776 B`, 670 MHz clean) | PASS (`497,009 B`, 670 MHz clean) |
| `G9_zero_crashes` | PASS (`NEW_CRASHES=[]`) | PASS (`NEW_CRASHES=[]`) |
| Kernel Panics | `0` | `0` |
| GPU Faults / `gx=80` / `ust` / `rs` | `0 / 0 / 0 / 0` (8,303 submits) | `0 / 0 / 0 / 0` (10,658 submits) |
| Audio (`CS35L41`) | `8/8` | `8/8` |
| Idle IFPC (`gx=c0`) | `98` samples (`ifpc=145/145`) | `112` samples (`ifpc=135/134`, `35.0°C`) |
| Anti-Cheat (`kernel.macho`) | `BINARY_ANTI_CHEAT_PASS` | `BINARY_ANTI_CHEAT_PASS` |

---

## 3. Honest Feature Status Matrix
- **Apple ID + iCloud Sign-In**: Working (`heayummy@126.com`, 2FA + NAC + Anisette).
- **App Store Sign-In & Persistence**: Working (`Yiming He`, `HTTP 200`, persists across reboot; iOS 17 `AppInstallDownloadTask -main` FairPlay decrypt hooked).
- **iCloud CloudKit / Notes / Contacts / Calendar / Reminders / iCloud Drive / PCS**: Working (`HTTP 200`, PCS keys recovered, real MacBook Note synced to Home widget).
- **iCloud Photos**: `cloudphotod`/`assetsd`/`cloudd` authenticated (`HTTP 200`) and Photos entered active `正在与 iCloud 同步...` state; initial library sync may take several minutes on Wi-Fi while awake, and Safari `https://www.icloud.com.cn` provides immediate full web access to all iCloud Photos/Drive/Notes.
- **Stylus (`v83-pen4`)**: Zero-tail deferred `p==0` buffer active.
- **AirDrop**: Not supported on QCA6390 Wi-Fi (hardware lacks Apple proprietary `awdl0` P2P); use Files app SMB (`smb://Mac-IP`) or iCloud Drive for Mac file transfer.

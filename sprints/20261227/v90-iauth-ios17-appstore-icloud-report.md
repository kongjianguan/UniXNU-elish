# UniXNU Elish v90 — Unified iPadOS 17 App Store Auth/Download, Full iCloud CloudKit/Photos/Drive Sync, & Preferences Media & Purchases Support

- **Date**: 2026-12-27
- **Target Device**: Xiaomi Pad 5 Pro `elish` (`551038f4`, SM8250-AC), iPadOS 17.7.11 (`21H461`, `iPad7,1` / `J120AP`)
- **Baseline**: `v89` (`113d236` on `origin/main`)
- **Status**: **2/2 Consecutive Independent Certification Passes (`ALL_PASS=True`, 14/14 gates) + Flashed to `boot_a`**

---

## 1. Root Cause of `v89` Regression & `v90` Fixes

`build_iauth_v89.py` had compiled `libelish_appleid.dylib` from raw upstream `tiann-iauth/src/auth_compat.mm` rather than stacking on top of `v87`'s `build_iauth_elish.py`, silently dropping 5 critical iPadOS 17.7.11 patches:

1. **App Store Purchase / Account Settings (`AMSErrorDomain:100`)**:
   - Upstream `tiann-iauth` hooks iOS 18/26 5-arg `AMSURLSession -createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:`, which does not exist on `21H461`.
   - Restored iOS 17 `AMSURLSession` 4-arg (`dataTaskWithRequest:signpostID:activity:completionHandler:`), 2-arg (`dataTaskWithRequest:completionHandler:`), and 1-arg (`dataTaskWithRequest:`) hooks so:
     - `POST auth.itunes.apple.com/auth/v1/native` → `/auth/v1/native/fast` + `MacAppStore (dt:1)` UA + `X-Apple-I-MD-LU` (`HTTP 200`, 3049 B with real `mz_at0` / `passwordToken` cookies).
     - `POST *-buy.itunes.apple.com/WebObjects/MZBuy.woa/wa/buyProduct` → `MacAppStore (dt:1)` UA + thinning-header strip + Configurator auth bootstrap & fallback for iOS-only apps.
   - Restored iOS 17 `AppInstallDownloadTask -main` (`hook_app_dl_main17`) for offline FairPlay IPA decryption via `idroid-fairplayd`.

2. **Settings → Media & Purchases → View Account (`HTTP 401` / "无法连接")**:
   - Added `"Preferences"` to `kStoreProcs[]` and `host_wants_store_trace` so Settings gets `AMSURLSession` `/auth/v1/native -> /fast`, `AMSDevice.deviceGUID`, `AMSMescal` (SAP-200), `AMSKeybag`, `dt:1`, and FairPlay guards (`AMSAnisette` remains skipped in `Preferences` via `!g_is_preferences`).

3. **iCloud Photos ("Paused / Accept New Terms & Conditions") & iCloud Drive / CloudKit**:
   - Restored `bird`, `cloudphotod`, `assetsd`, `photolibraryd`, `mstreamd`, `remindd`, `dataaccessd`, `com.apple.sbd`, `ProtectedCloudKeySyncing` to `kAuthProcs[]` and `g_wants_icloud_align`.
   - Restored `NSURLSession` + `C2Session` Mac identity header alignment (`50+` consecutive `C2Resp http=200` on `gateway.icloud.com.cn`).
   - Re-enabled `BRAccountNotificationPlugin` on UniXNU Elish's native APFS (`bird` iCloud Drive) and restored `fmflocatord`/`fmfd` renewal storm blocking.

4. **Preserved All `v89` Fixes**:
   - `v89` kernel (`7727a8bd244bef2f6c007b9ed26a1ae7a01d75c75c842e2c63c2cc06e0e86ed5`): Factory `J120AP` `AppleARMBacklight` calibration (`600.0 nits` cap, working Auto-Brightness + manual slider), Hall smart cover sleep/wake, all `k_targets[]` in `kern_exec.c`.
   - `idroid-anisetted` (`CLOCK_MONOTONIC` Apple HTTP Date anchor, immune to `timed` jumps) + coalesced `nat_erase`/`nat_sync` reprovisioning (120s cooldown).

---

## 2. Cryptographic Hashes & Signed Artifacts

| Artifact | SHA-256 / cdhash |
|---|---|
| `elish-clpc-v90-debug-hil.img` (199,303,168 B) | `c3de8262b64ff1358f255463ad6f8b9336bfb3e84866257c9427a6f4a4355b59` |
| `elish-clpc-v90-nodog.img` (199,303,168 B) | `31f9b2f531a4ddb7bbc0e98478f2fe0470e968ca60eefb6ad109a95c8989903a` |
| `libelish_appleid.dylib` cdhash | `7c4611ab0f82179f620ea05870845c1fd4303b39` |
| `idroid-anisetted` cdhash | `ac85e2905211f95b0fb8aa1cf527f2455b5722a8` |
| `idroid-nacd` cdhash | `f7809d57dcb11006b614d61db78d541f0124e9f2` |
| `idroid-fairplayd` cdhash | `9b7f5d448c0131521506445b5b7c1c430d15829f` |
| `idroid-auth-selftest` cdhash | `f03c2cfa50d9b3145be20940594289f6ba423e2d` |

---

## 3. 2/2 Consecutive Independent Certification Evidence

| Gate | Pass 1 (`C:\hil-runs\v90-cert-pass1c\`) | Pass 2 (`C:\hil-runs\v90-cert-pass2\`) |
|---|---|---|
| `ALL_PASS` | **`True` (14/14)** | **`True` (14/14)** |
| `G2b_iauth_icloud` | `ani/nacd/fp/akd/armed=True`, `c2_200=True`, `cphoto=True`, `bird=True`, `br_skip=False` | `ani/nacd/fp/akd/armed=True`, `c2_200=True`, `cphoto=True`, `bird=True`, `br_skip=False` |
| `G2e_appleid_stable` | `prov=0, giveup=0, clock=True, store17_active=True, c2_http200=True` | `prov=0, giveup=0, clock=True, store17_active=True, c2_http200=True` |
| `G2d_autobrightness` | `BKEnableALS False→True`, `L2=+820.15`, `slider_moved=True` | `BKEnableALS False→True`, `L2=+719.68`, `slider_moved=True` |
| `G5_appstore` | `today=256495 B`, `search=88928 B` | `today=256588 B`, `search=52656 B` |
| `G6_bangdream` | `515288 B` | `515367 B` |
| `G8c_sleep_wake` | `blank=[825, 825]`, `wake=381021 B` | `blank=[825, 825]`, `wake=380983 B` |
| `G9_zero_crashes` | `[]` | `[]` |
| Serial (`usb-live.log`) | `fastboot_back=True`, `panic=0`, `gpu_fault=0`, `cap600=1`, `nits=363`, `ifpc_c0=114` | `fastboot_back=True`, `panic=0`, `gpu_fault=0`, `cap600=1`, `nits=378`, `ifpc_c0=98` |

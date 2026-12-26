# UniXNU Elish `v83-iauth + v83-pen4` Release Report (2026-12-27)

## Summary
- **Image (permanent flashed to `boot_a`)**: `elish-clpc-v83-iauth-nodog.img`
  - `sha256`: `ecbec1978d4e71654ac44ec7ae95bf1e5e26d500128a44430ee97d47d131d391` (`199,303,168` bytes)
- **Image (debug-hil certified)**: `elish-clpc-v83-iauth-debug-hil.img`
  - `sha256`: `967ac20fd3301ed7979fe48c16e1cf40b355366050bb4a3e4021e3d6d73ce84f` (`199,303,168` bytes)
- **Kernel**: `kernel.macho` (`sha256=f4e67a535eaaa3b1d041cf9fa02c7a5588a248a84abe680a77868c14881a5343`, `BINARY_ANTI_CHEAT_PASS`, `DIT_CHECK_PASS`, `STRONG_SYM_OK`)

## Changes Included
1. **Full `tiann/iauth v0.6.0` Suite Ported to iPadOS 17.7.11 (`21H461`)**:
   - `idroid-anisetted` (`127.0.0.1:6969`, MbedTLS 3.6.2 + `apple-auth` + `apple-auth-per-dsid.patch`): GSA ADI, Store AMD, per-DSID MD, KBSYNC, SAP-200 (`dt:1`), Apple Configurator (`/v1/configurator/{auth,acquire}`).
   - `idroid-nacd` (`127.0.0.1:19836`, pure `arm64` Unicorn 2.1.1 strict W^X `mprotect(RW<->RX)` + `WindySha/iOSStore` NAC): on-demand CDN fetch of `AppleAccount_26A434` (`4,771,992 B`, SHA-256 verified), live `qualify/{cert,session}` -> real `X-MMe-Nas-Qualify` signing, 512 MiB Jetsam task limit (`JetsamProperties` + `memorystatus_control`), boot prewarm sign.
   - `idroid-fairplayd` (`127.0.0.1:6968`, `WindySha/iOSStore` offline FairPlay IPA decrypt daemon).
   - `libelish_appleid.dylib`: combined `AuthCompat v0.6.0` (86 ObjC classes) + `TweakInject` `DYLD_INTERPOSE` (`SecItemAdd/Update` `akpu->cku` remap + FairPlay XPC/Mach short-circuit) + Adreno 650 `CAMetalLayer` pixel-format guard.
   - Kernel Sandbox & DYLD hooks (`kern_exec.c`, `mac_vfs.c`, `mac_socket.c`, `kern_exit.c`): full `AuthCompat.plist` process whitelist, loopback ports `6969 / 19836 / 6968`, persistent state under `/private/var/hakios_sapd/idroid-auth`.
2. **Lenovo Precision Pen 2 (`LP-151`) `v83-pen4` Deferred `p==0` Zero-Tail Fix**:
   - Buffers unconfirmed `p==0` frames silently up to `kPenGlitchGraceMs = 52 ms` (`kPenLiftJumpRaw = 1800u`, `kPenDropBufCap = 16`).
   - Mid-stroke WGP `33–37 ms` pressure dropouts replay smooth interpolated trajectory (`0` stroke breaks).
   - Real pen lifts discard buffered hover tail and emit clean 2-step lift `(tip=0, range=1)` -> `(tip=0, range=0)` at the exact last physical touch point (`0` end-of-stroke tails).

## Live & 2/2 Certification Evidence
- **Live Apple ID + iCloud Sign-In (`C:\hil-runs\v83-iauth-naccheck`)**:
  - `idroid-nacd`: `JETSAM raised task limit to 512MiB rc=0`, `qualify/cert OK (2385 B)`, `session established #1 in 1058ms`, `sign #1 -> 405 B`.
  - User signed into `heayummy@126.com` end-to-end past 2FA; visually verified Settings shows Apple ID avatar/profile, `iCloud 5 GB`, trusted devices, and signed-in App Store Today (`270 KB`).
- **Live Pen4 Zero-Tail (`C:\hil-runs\v83-iauth-pen4-live`)**:
  - `35+` real lifts cleanly discarded `11–13` hover frames each (`0` tail), while `23` mid-stroke `33–37 ms` dropouts bridged seamlessly.
- **Certification Run 1 (`C:\hil-runs\v83-iauth-cert-run1`)**:
  - `ALL_PASS=True`, `NEW_CRASHES=[]`, `panics=0`, `flt=0`, `8/8 CS35L41`, `fastboot_back=True`.
  - `G2b_IAUTH`: `ani=True nacd=True fp=True akd=True armed=True` (`625+` GSA OTPs, `5` SAP-200 signs, `7` live NAC signs `543 B -> 933 B`).
  - `G1=342KB`, `G2=8.92s`, `G1b=448KB/66KB`, `G3=48KB`, `G4=148KB`, `G5=270KB/48KB`, `G5c=43KB`, `G6=518KB`, `G7=476KB`.
- **Certification Run 2 (`C:\hil-runs\v83-iauth-cert-run2`)**:
  - `ALL_PASS=True`, `NEW_CRASHES=[]`, `panics=0`, `flt=0`, `8/8 CS35L41`, `fastboot_back=True`.
  - `G1=279KB`, `G2=7.51s`, `G1b=325KB/52KB`, `G3=48KB`, `G4=142KB`, `G5=208KB/47KB`, `G5c=43KB`, `G6=518KB`, `G7=506KB`.
- **Archived Recipes**: `scripts/wsl/elish-v83-iauth-recipes/` (`build_iauth_elish.py`, `gen_build_v83_iauth_kernel.py`, `build_v83_iauth_kernel.py`, `pack_iauth_v83.py`, `verify_v83_cert.py`).

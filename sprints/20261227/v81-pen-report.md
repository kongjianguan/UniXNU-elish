# UniXNU Elish `v81-pen` (`elish-clpc-v81-pen`) Native WGP Active Stylus (Lenovo Precision Pen 2 / Apple Pencil) Report

- **Date**: 2026-12-27
- **Device**: Xiaomi Pad 5 Pro (`elish`, `551038f4`, SM8250-AC, Novatek NT36523 `k81a_fw01`)
- **Stylus Tested**: Lenovo Precision Pen 2 (`LP-151`, `US 2245`, WGP active protocol, zero Bluetooth required)
- **Flashed Release Image (`boot_a`)**:
  - `elish-clpc-v81-pen-nodog.img`: `sha256=81c8ea0eb008012ab1dbbea8634e420022368e80fd6581c971cf8dc99a2189bf` (`199,303,168` bytes)
- **Verified HIL Image**:
  - `elish-clpc-v81-pen-debug-hil.img`: `sha256=7ee02657bfdc29fff8c608d1339b096f579a2b759cd0390f809a975a12e1479d` (`199,303,168` bytes)

## 1. Key Engineering Findings & Implementation

1. **NT36523 WGP Active Stylus Bring-up (`NovatekNT36523.cpp`)**:
   - Sends Xiaomi `elish` host command `{0x7b, 0x00}` to `kHostCommand (0x02fe50)` 35 ms after firmware boot (`reset_state` in `0xa2..0xaf`), bypassing MIUI's Bluetooth pen-scan lock.
   - Expands SPI event buffer read from 65 bytes to **79 bytes** (`65` touch + `14` pen trailer `report[65..78]`, `pen_format_id == 0x01`), preserving the 65-byte finger touch checksum and zero-regression 10-finger touch.
   - **Measured `k81a_fw01` Coordinate Scale**: Live raw hex telemetry (`px=[420..12128]`, `py=[128..20076]`, `px % 4 == 0`, `py % 4 == 0`) proved `novatek_nt36523_k81a_fw01.bin` outputs **8× pixel scale (`12800 × 20480` = 2× WGP `<< 2`)**, mapped cleanly to `0..32767` normalized HID coordinates.
   - Decodes 12-bit tip pressure (`0..4095`), signed tilt X/Y (`-60..+60°`), hover distance (`d=0/1`), and side buttons (`btn1` -> Barrel, `btn2` -> Eraser/Invert).
2. **Adaptive 48 ms WGP Glitch-Bridge Debounce + Anti-Stringing Lift Guard**:
   - Controlled hardware test showed vertical writing produced 0 gaps across 6 full circles, while tilted writing (`20–55°`) intermittently dropped short WGP frames (`p=0` or `fmt=0xFF`) due to weaker tilted tip coupling.
   - Implemented 0-latency pen-down (`tip 0->1`) + **48 ms** adaptive glitch bridging for transient `p==0` and `fmt==0xFF` (using XNU `thread_call_enter_delayed` for guaranteed 48 ms release on fast whip-away) + **anti-stringing jump guard (`kPenLiftJumpRaw = 320`, ~40 px)** so lifting and moving to a new character commits an immediate clean lift without connecting lines.
3. **iPadOS 17.7.11 Native Apple Pencil HID Pipeline (`TouchState.cpp` + `t970-pen=14340`)**:
   - Strong `native_pen_set_sink`, `elishPenPublish`, and `t970_pen_note` override `LinkStubs.c` weak stubs and bind directly to `NativeHidInput`'s `0x0D/0x20` `mainDisplayPencilDigitizerService` with `AccurateMaxDigitizerPressureValue=1000` and `pencil::dispatch` ×1000 UIKit pressure scaling (`force first p 32103/65536 -> 32103000/65536`).

## 2. Verification Evidence

- **Live Pen Hardware Test (`C:\hil-runs\v81-pen-live3\probe\02_pen_strokes.png`)**: Full-screen accurate Apple Notes handwriting & drawing, 240 Hz IRQ stream (`gaps=0`), variable-width pressure, palm rejection (`n=38` finger events across 24,225 IRQs).
- **Full Regression Certification (`C:\hil-runs\v81-pen48-cert-run1`)**: `ALL_PASS=True`, `0` panics, `0` GPU faults, `0` new crashes, `8/8 CS35L41`, SplashBoard `296 KB / 49 KB`, Apple ID armed, Weather/Maps/AppStore/Safari/BanGDream/Genshin all PASS, cold idle **`34.6°C CPU / 32.9°C GPU`**, `gx=c0`, `mask=0f`, `fastboot_back=True`.


## v81-pen3 Fast-Swipe Zero-Break Update (2/2 Certified & Flashed)

### Root Cause Caught on Live Hardware (`C:\hil-runs\v81-pen-diag\com12-live4.log`)
- Every mid-stroke fast-swipe break on `v81-pen` was a `24–34 ms` (3–8 frames) WGP `p==0` dropout with displacement `jmp=436..980` raw units (`55–123 px`), which exceeded `v81-pen`'s fixed `kPenLiftJumpRaw = 320` (`40 px / 3.3 mm`) and was prematurely cut by our own guard (`4–8 ms` before real pressure recovered).
- Shortest real human lift-to-re-touch gap across the session was `245 ms`.
- Intermediate experiment `v81-pen2` also revealed an Apple `IOHIDEventDriver` / PencilKit state-machine rule: jumping directly from `(tip=1, range=1)` to `(tip=0, range=0)` in a single HID report leaves the PencilKit stroke unclosed.

### Surgical Fix (`v81-pen3`, `scripts/wsl/elish-v81-pen-recipes/build_v81_pen3.py`)
1. Preserved proven 1-packet-per-IRQ 240 Hz streaming in `NovatekNT36523.cpp`.
2. Raised `kPenLiftJumpRaw` from `320u` to `4800u` (`600 px`) and `kPenGlitchGraceMs` from `48 ms` to `52 ms`.
3. Enforced 2-step clean lift in `sendPenReleaseLocked()`: when `gPenTipDown` was true, ALWAYS emit `(tip=0, range=1, press=0)` first, then `(tip=0, range=0, press=0)`.

### Hardware Evidence
- **Live Fast-Swipe Torture Test (`C:\hil-runs\v81-pen3-live`)**:
  - `com12-after.log`: **34 / 34** WGP `33–34 ms` pressure dropouts bridged (`bridged p0=34 ff=0 lifts p0=6 ff=0 max_ms=34`), `irq=7613 gaps=0 hid_err=0 overflow=0`.
  - Visual screenshot `v81_pen3_perfect.png` + user confirmation: *"貌似确实没有断触了，我使劲划都划不出来"*.
- **2/2 Independent Consecutive Full Daily-Driver Certification (`ALL_PASS=True`)**:
  - Run 1 (`C:\hil-runs\v81-pen3-cert-run1`): `ALL_PASS=True`, `0` panics, `0` GPU faults, `0` new crashes, `8/8 CS35L41`, `G1_HOME_WIDGET=278317`, `G2_SETTINGS=2.18s`, `G1b_SPLASHBOARD=246581/39046`, `G6_bang=518999`, `G7_ys=473827`, orderly return to `fastboot`.
  - Run 2 (`C:\hil-runs\v81-pen3-cert-run2`): `ALL_PASS=True`, `0` panics, `0` GPU faults, `0` new crashes, `8/8 CS35L41`, cold idle `34.2°C CPU / 32.9°C GPU`, `gx=c0`, `mask=0f`, `ifpc=118/117`, `fastboot_back=True`.
- **Flashed Permanent Image**: `elish-clpc-v81-pen3-nodog.img` (`sha256=78a33743f03b408af991317c140b5f64292fb06fe28f19498639116166e83b57`) -> `boot_a`.

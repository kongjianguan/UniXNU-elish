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

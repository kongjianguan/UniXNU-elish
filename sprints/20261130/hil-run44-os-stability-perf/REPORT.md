# Sprint HIL Run 44: OS-Level Stability, Jetsam Calibration, and Landscape Performance

- **Target Hardware**: Xiaomi Pad 5 Pro (`elish`, SM8250 / Snapdragon 870, Adreno 650, 6 GiB RAM, 120 Hz panel, serial `551038f4`)
- **OS Baseline**: iPadOS 17.7.11 (`21H461`, `data-persist=2`)
- **Current Status**: **Offline Certified (Strict Dual-Gate Stage 1 + Stage 2 + Stage 3 PASS)** — Hardware untouched while user is away; ready for temporary `fastboot boot` HIL verification of `-debug-hil.img` once user returns.

## 1. Architectural Changes (Zero Per-App Whitelists / Blacklists)

Run 44 implements five general OS, kernel, and graphics-driver fixes addressing the Run 43d real-world failures (landscape 3-5 FPS, Settings white-screen crash, widget stack respawn, and global UI deadlock):

1. **Universal GPU Memory-Budget Admission (`patches/gpu-memlimit-admission-and-gles.patch`)**
   - Replaces the hardcoded `NativeSandboxGrantDenyProcess = "mediaserverd"` rule with a generic kernel admission policy `NativeSandboxGrantMinMemMB = 256` evaluated via `task_get_phys_footprint_limit(current_task(), &limit_mb)` in `IOUserClient.cpp:native_sandbox_grant()`.
   - Entitled renderers (`com.apple.security.ts.opengl-or-metal`, `com.apple.posterkit.provider`) are granted first; wildcard `"*"` admits all user apps (unlimited / `>= 256 MiB` footprint) while automatically blocking low-budget background daemons (`< 256 MiB`, such as `mediaserverd`, `iconservicesagent`, `widgetkit-extension`, `storekitd`) from pulling a ~150 MiB Turnip/Mesa context into small-limit tasks and triggering Jetsam storms.
2. **OpenGL ES to Metal Universal Bridge (`patches/gpu-memlimit-admission-and-gles.patch`)**
   - Publishes `IOGLESBundleName = "AppleMetalGLRenderer"`, `IOGLESMetalBundleName = "AppleMetalGLRenderer"`, and `IOGLESDefaultUseMetal = true` on `IOAcceleratorES` (aligned with upstream `UniXNU-sheng#175`) and permits read-only retrieval of these three keys in `native_sandbox_grant_get_property()`.
3. **Global 6 GiB Turnip `JetsamProperties` Calibration (`evidence/com.apple.jetsamproperties.J120.plist` in `kernel.macho.gpuaddon`)**
   - Calibrates five core OS graphics/UI services in `daemons/com.apple.jetsamproperties.J120.plist` to account for Turnip/Vulkan overhead on 6 GiB hardware, while preserving every remaining key semantically identical to the J120 donor (`donor_semantic_sha256 = 8977139b01989738b042a53f791a99023f84dea5967bc05c5269073bf4146217`):
     - `Daemon / com.apple.SpringBoard`: ActiveSoft `415 -> 768 MiB`, InactiveSoft `320 -> 512 MiB`
     - `SystemApp / com.apple.chrono.WidgetRenderer-Default`: ActiveSoft `100 -> 384 MiB`, InactiveSoft `45 -> 256 MiB`
     - `SystemXPCService / com.apple.MapKit.SnapshotService`: ActiveSoft `200 -> 384 MiB`, InactiveHard `14 -> 384 MiB`
     - `XPCService / com.apple.springboard.SBRendererService`: ActiveSoft `300 -> 512 MiB`, InactiveHard `16 -> 256 MiB`
     - `Extension / com.apple.posterkit.provider`: ActiveSoft `50 -> 256 MiB`, InactiveHard `40 -> 256 MiB`
4. **2D Shared-Memory Tiled Rotation + Direct Plane Binding + Sandbox-Clean Shader Cache (`patches/metal-rotated-tiled-fastpath.patch`, `patches/metal-sandbox-shader-cache.patch`)**
   - Replaces the 1D `RotateTexels` compute pass with a 2D `(16, 16, 1)` shared-memory `tile[16][17]` compute shader (`rotate_texels_tiled4_module`) for 4-byte texels: eliminates integer `UDiv`/`UMod`, coalesces both reads and writes, avoids bank conflicts, and falls back cleanly for non-4-byte formats or unsupported profiles.
   - Adds direct plane binding (`tight_raw`, `staging: None`) when backed by `ShadowBuffer::Fixed` with aligned offset and tight `row_pitch == stored_width * 4`, eliminating the ~16 MiB staging VRAM buffer and two ~16 MiB copy passes per rotation, with exact `COMPUTE`/`TRANSFER` RAW/WAR/WAW barriers across back-to-back `Into`/`Store` passes.
   - Updates `NativeAdrenoMetalPlugin.mm` and `NativeMetalObjects.rs` so sandboxed apps resolve writable caches via `NSCachesDirectory` / `TMPDIR` and cleanly fall back to in-memory-only mode (`""`) with zero filesystem write denials when no directory is writable.
   - **Unit Test Coverage**: `196 / 196` Rust tests PASS (`metal2vulkan` 5 + 12 `api_surface`; `metal2vulkan-runtime` 179 including odd-dimension `17x33` and all four rotations).
5. **Zero-Overhead On-Demand LAN Diagnostics on `-nodog.img`**
   - `-nodog.img` keeps `elish-gui-probe-seconds=0` and `elish-usb-log=0` (zero watchdog, zero USB CDC overhead) while keeping `elish-debug=1` (idle `poll()` TCP listener on port 4822 with AES-256-CTR + EtM HMAC, 0% idle CPU) so any future live issue can be diagnosed without a black-box freeze.

## 2. Build Artifacts and SHA-256 Manifest

| Artifact | SHA-256 / Value | Notes |
| --- | --- | --- |
| `elish-v2-b2-persist-v4-sprint-hil-44-os-perf-debug-hil.img` | `54263682824cbd5ce379cbc16b13e292936eadcd395333ed87f6b80e203e38d3` | `199,307,264 B` (`<= 192 MiB`), `971 B` boot-args |
| `elish-v2-b2-persist-v4-sprint-hil-44-os-perf-nodog.img` | `e1935d10a59bc2171d04166acaaffa7504394f6e20441cd3e261869adca39b03` | `199,307,264 B` (`<= 192 MiB`), `969 B` boot-args |
| Baseline (`sprint-hil-26-gfx-wifi-hil.img`) | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` | Unchanged baseline |
| `release-recipe.toml` | `b3a1ee21b9386b0b1a8345a9cb85237733cca2ef9d946c3ae0a9d5d3419942f9` | Matches both receipts and preflight reports |
| `kernel.macho` | `8f31aeb927302245dba82e19842da9b8f33709df6a96d8e339e0795e182cabfd` | 0 new warnings |
| `kernel.macho.gpuaddon` | `27c5ece1854d8078b8dd6af2397a2999fcda9d5e632a51eed7ca68acaa063d04` | Includes Run 44 Metal bundle + calibrated Jetsam |
| `kernel.macho.trustcache` | `40d66dca8973cd537e4d04c4b32544ea05ce2c3f2d43d6ba8a307af15890adc4` | Includes Run 44 Metal + `adrenoprobed` CDHashes |
| `NativeAdrenoMetal` (signed) | `c0f73e962d72e4623500e62b8958cb8bcf19636bde7a7747b523b58decda0c37` | CDHash `545b329ed32024eff29a8e6324d063c6958ec194` |
| `libvulkan_freedreno.dylib` | `b04197819c1fbc9d6b51c64005cc5e927ccf2860749275304e24a67d61c71e1f` | Stock signed binary preserved byte-for-byte |
| `adrenoprobed` (signed) | `27ed5bf3d488e3728ffab9c21989cc72673252eada1bc794898a786444fc5dfd` | CDHash `310966096c2df8beeb4e1008efec5dbf94d1672e` |
| `com.apple.jetsamproperties.J120.plist` | `b8e7e3e9876885318a0757e857506961ac41d285abed01cdffef7139d322c933` | 5 calibrated entries verified against donor |
| `gpu-memlimit-admission-and-gles.patch` | `9dca656d72033679a14b0b161ec1a525676c7bcaa488c54061fd552e698295fe` | Kernel admission + GLES bridge |
| `metal-rotated-tiled-fastpath.patch` | `1b4d98880ac728c60a71c70eb20a11a1a1f4a71d9da8fa3305085883859d458c` | 2D tiled rotation + direct plane + empty cache |
| `metal-sandbox-shader-cache.patch` | `5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9` | Sandboxed cache fallback |

## 3. Strict Dual-Gate Preflight Certification

- **Stage 1 (`verify-release-invariants.py`)**:
  - `-debug-hil.img`: `PASS (0 blocks)` (`preflight-debug-hil/report.md`, `preflight-debug-hil/report.json`)
  - `-nodog.img`: `PASS (0 blocks)` (`preflight-nodog/report.md`, `preflight-nodog/report.json`)
- **Stage 2 (Independent Read-Only Codex Audit)**:
  - `VERDICT: PASS (0 BLOCKs)` (`stage2-verdict.md`)
  - Independently verified `native_sandbox_grant` disassembly in `kernel.macho`, SPIR-V `rotate_texels_tiled4_module` coordinate math & barriers, `RotatedCopies` direct-plane guards, Jetsam donor semantic hash reconstruction (`8977139b...`), code signing / CDHashes, and both variants' boot-args.
  - One non-blocking `WARN`: wildcard admission fails open on negative `task_get_phys_footprint_limit` (intended Darwin semantics: `-1` denotes unlimited foreground footprint) or query error.
- **Stage 3 (Orchestrator Cross-Check)**:
  - `STAGE3_STATUS=PASS` (`evidence/stage3-verdict.txt`)
  - Protected WSL trees verified untouched:
    - `wt-b2-persist`: `HEAD = c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, `git status` clean
    - `UniXNU`: `git diff --binary | sha256sum = 773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, staged diff empty
  - Storage quotas satisfied:
    - WSL `build/`: `11,704,939,589 B` (`10.90 GiB <= 15 GiB`)
    - Mac repo: `25 GiB <= 30 GiB`

## 4. Pending Live HIL Plan (Paused Until User Returns)

No fastboot, reboot, or flash action has been executed while the user is away. Once the user returns and puts `551038f4` into `fastboot`, run temporary `fastboot boot` of `elish-v2-b2-persist-v4-sprint-hil-44-os-perf-debug-hil.img` to verify:
1. Portrait and landscape frame pacing (confirm elimination of the 3-5 FPS landscape stall).
2. Multi-widget Home Screen stability (2x2 widget stacks) + launching Settings, Maps, Weather, and App Store without white-screen crashes, widget respawns, or Jetsam storms.
3. Confirm `< 256 MiB` daemons are excluded from Turnip GPU initialization while apps/widgets render normally.
4. Confirm on-demand LAN `adrenoprobed` port 4822 connectivity and zero kernel/GPU faults before considering `fastboot flash` of `-nodog.img` or advancing to Phase 2 (120 Hz display/vsync & zero-copy scanout).

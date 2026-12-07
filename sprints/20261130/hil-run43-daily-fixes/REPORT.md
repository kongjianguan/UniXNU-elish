# Run 43 (`sprint-hil-43-daily-fixes`, Final Certified Build: Run 43d) Report

## 1. Objective and Scope

Fix four real-world usability issues reported on Run 42 (`elish`, Xiaomi Pad 5 Pro, SM8250, iPadOS 17.7.11 `21H461`, persistent Data APFS `data-persist=2`, device `551038f4`), certify paired `188 MiB` (`<= 192 MiB`) `-debug-hil.img` and `-nodog.img` images through Strict Dual-Gate (Stage 1 + Stage 2 independent read-only Codex audit + Stage 3 orchestrator verification), verify `-debug-hil.img` live via temporary `fastboot boot`, and stage `-nodog.img` for user-approved `fastboot flash boot_a`.

## 2. Summary of the Five Certified Patches (Run 43d)

| # | Patch File | Target | SHA-256 | Fix Summary |
|---|---|---|---|---|
| 1 | [gpu-sandbox-wildcard-and-map-grant.patch](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/patches/gpu-sandbox-wildcard-and-map-grant.patch) | `GpuProbe.cpp`, `IOUserClient.cpp`, `iokit_rpc.c`, `ipc_kobject.c` | `33f59e723e590e14b28e68afb593039561dda86fab089c663d1b490c8f294bc2` | Wildcard GPU grant (`NativeSandboxGrantProcess = "*"`) + explicit `mediaserverd` deny (`NativeSandboxGrantDenyProcess = "mediaserverd"`, preventing 75 MB Jetsam OOM storm) + `native_kobj_map_grant` for MIG 2863/2864 on `AGXDeviceUserClient` + 5 read-only AGXAccelerator property grants. |
| 2 | [usb-unplug-recovery-and-no-spin.patch](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/patches/usb-unplug-recovery-and-no-spin.patch) | `QcomDwc3.h`, `QcomDwc3.cpp`, `ElishUfs.cpp` | `730452bf38a280a4b2113a36d2d3a8a8e3611d72f5f7322e90cf83e9f9d4c6ab` | Removes `endpoint.resource = 0` clobber, stops endpoint transfers before stream reset, replaces 50 ms busy-spin `IODelay(50000)` with `IOSleep(50)`, adds atomic TX head/tail/configured state, exponential restart backoff (`750 -> 5000 ms`) + log rate-limiting, and bounds `ElishUfs` `inflightSpin <= 16` with `IOSleep(20)` when unconfigured/errored. Daily `-nodog.img` also sets `elish-usb-log=0`. |
| 3 | [backlight-bl-enable-and-buttons-reliability.patch](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/patches/backlight-bl-enable-and-buttons-reliability.patch) | `ElishPowerI2c.cpp`, `ElishBacklight.cpp`, `ButtonProbe.cpp` | `b15ea67d39b86c7273b21928a706c59e01ff1d761a39de2c81ec1c41fc698899` | Permits KTZ8866 `0x08` (`BL_EN`) writes on SE11 addr `0x11` (1 byte), toggles `BL_EN` bit 6 (`0x5f <-> 0x1f`) with readback verify on blank/unblank, retries `ButtonProbe::armPeripheral()` 10x at 50 ms, and adds lock-free IRQ edge latch (`gIrqButtonMask`) + 40 ms post-release bounce guard. |
| 4 | [native-legacy-display-blank-backlight.patch](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/patches/native-legacy-display-blank-backlight.patch) | `NativeLegacyDisplay.cpp` | `9e2102678291ebf576e2e33b756168842586216ec549cc9fa1e0e7a88a430345` | Hooks WindowServer validated blank swap (`!surface` in `kickOnce()`) to `elish_backlight_set_blank(true)` and next non-blank frame (`latchTick`, `finishGpuSwap`, CPU copy) to `unblankFromSwap()` using file-local `static bool gBlankSwapActive` (zero ABI/size shift). Run 43d fixes the Stage 2-detected sleep/stop race: `setDisplaySleep(true)` hands off `gBlankSwapActive` to `blankAttempted`, and `stop()` restores hardware backlight if either flag is active. |
| 5 | [metal-rotated-framebuffer-row-pitch.patch](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/patches/metal-rotated-framebuffer-row-pitch.patch) | `metal2vulkan-runtime` (`buffer_texture.rs`, `texture/rotation.rs`, `tests/buffer_texture.rs`) | `633992f67910e84e1f8c14e447b718a5e451d82c33cfb5b28e191100072a4a27` | Allows `framebufferOnly` rotated (`rotation=1/3`) Metal IOSurface textures (`2560x1600` over `1600x2560` portrait backing, `bytes_per_row=6400`) by checking stored-row pitch and full buffer bounds instead of rejecting `6400 < 2560*4`. Unit tests pass (`buffer_texture` 7/7, `rotated` 2/2, `blit_plan` 24/24, `linear_plan` 27/27, `texture_descriptor` 22/22, `shadow` 40/40, `image_plan` 38/38). |

## 3. Certified Run 43d Artifact Identities

| Artifact | Size | SHA-256 / CDHash |
|---|---|---|
| `elish-v2-b2-persist-v4-sprint-hil-43-daily-debug-hil.img` | `199,307,264` B (`boot_args`: `971` B) | `42473b77fbcef205f4179f96f2e2a95e656225202e2e4a35d05ddfda6abb6e0e` |
| `elish-v2-b2-persist-v4-sprint-hil-43-daily-nodog.img` | `199,307,264` B (`boot_args`: `969` B) | `f3816af87043e9532d4ba45226f2838ed5b07057f4990c7620645371895cd490` |
| `kernel.macho` | `127,508,480` B | `210341c497c1e7f317ab33624b1c954a6e1e9562bfa3187caca0101be04cc966` |
| `kernel.macho.gpuaddon` | `34,946,000` B | `f6f8d06e06eddd8570773b52ec79dcb02f1b9852fa240f46e6844e870f0d3bd1` |
| `kernel.macho.trustcache` | `61,904` B | `afdb93b30e8900e032d8f4fd2d626a4fc598fee7695210e2c14b822b2da465cc` |
| `NativeAdrenoMetal.bundle/NativeAdrenoMetal` (signed) | — | SHA-256 `80b0fd71f2ce572d73c240d362ea15a8d82e0b6b1ce4332280c3c02826d46f94`, CDHash `4f2a873abd42db31c96df8ea68fd5cb7a25bebc0` |
| `adrenoprobed` (signed, reused from Run 42) | — | SHA-256 `27ed5bf3d488e3728ffab9c21989cc72673252eada1bc794898a786444fc5dfd`, CDHash `310966096c2df8beeb4e1008efec5dbf94d1672e` |
| [release-recipe.toml](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/images/release-recipe.toml) | — | `42272381f4649ff179d7d980705c6b4df7233a7cbeeb60be891fc6d8df21f9ca` |
| Baseline (`sprint-hil-26-gfx-wifi-hil.img`) | — | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |

## 4. Strict Dual-Gate Verification Verdicts

- **Stage 1 (Deterministic Invariants)**:
  - `-debug-hil.img`: `PASS (0 blocks)`, 713/713 rules — [preflight-debug-hil/report.md](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/preflight-debug-hil/report.md)
  - `-nodog.img`: `PASS (0 blocks)`, 713/713 rules — [preflight-nodog/report.md](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/preflight-nodog/report.md)
  - ESP diff between `-debug-hil.img` and `-nodog.img`: only `EFI/UniXNU/unixnu.toml` differs (`elish-gui-probe-seconds=0`, `elish-debug=0`, `elish-usb-log=0` on `-nodog.img`).
- **Stage 2 (Fresh Independent Read-Only Codex Audit)**:
  - Run 43c audit caught 1 real blocking state-machine race in `NativeLegacyDisplay::setDisplaySleep(true)` / `stop()` (fixed in Run 43d).
  - Run 43d fresh audit: **`VERDICT: PASS (0 BLOCKs)`** — [stage2-verdict.md](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/stage2-verdict.md) (all 288 manifest entries, trustcache CDHashes, zero DIT instructions, zero undefined symbols, and full disassembly verification of all 5 patches passed).
- **Stage 3 (Orchestrator Pre-Boot Verification)**:
  - **`STAGE3_VERDICT: PASS`** — [stage3-verdict.txt](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/evidence/stage3-verdict.txt).
  - Protected WSL trees verified untouched: `wt-b2-persist` HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` (clean), `UniXNU` unstaged `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` / staged `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

## 5. Live HIL Verification Evidence (`551038f4`, Temporary `fastboot boot`)

### Run 43d Live Run (`.local/elish-display/run43-daily-fixes/evidence/run43d/`)
- **KTZ8866 `BL_EN` Hardware Backlight Shutoff and Restore (Verified Live)**:
  - Boot blank swap: `[c3-backlight] display blank=1 saved=617 en=0x1f verified=1 attempts=1` -> `[c3-backlight] display blank=0 saved=617 en=0x5f verified=1 attempts=1`.
  - Power-button sleep (`key power 80` + 7.5s): WindowServer dimmed to `brightness=2`, submitted blank swap (`06-sleep.png`, 825 B pure black) -> `[c3-backlight] display blank=1 saved=2 en=0x1f verified=1 attempts=1` (`BL_EN` cleared in 1 I2C attempt with readback verify).
  - Wake (`key home 80`): WindowServer restored `brightness=617` (`[c3-backlight] brightness=617 deferred`), submitted live Lock Screen frame -> `[c3-backlight] display blank=0 saved=617 en=0x5f verified=1 attempts=1`, full colorful Lock Screen (`08-wake-home.png`, 386 KB) and Home Screen (`09-post-wake-home.png`, 295 KB).
- **Apps & System Health**:
  - **Safari** (`03-safari.png`, 44 KB): full crisp page rendering (`LIST TEXT TEST`, 25 rows, tabs, toolbar).
  - **Maps** (`Maps` pid 263 + `com.apple.MapKit.SnapshotService` pid 312): opened `AGXDeviceUserClient` with zero `NativeTurnipDebug` / `iokit-get-properties` denies and actively compiled Metal2Vulkan shaders (cold shader cache still warming at `t+10s`).
  - **Run 43b App Matrix** (same GPU/Metal/USB/Buttons patches, `.local/elish-display/run43-daily-fixes/evidence/run43b/`): **Clock** (`app-clock.png`), **Translate** (`app-translate.png`), **Files** (`app-files.png`), and **Notes widget** (`02-home-p1.png`) all rendered full UI cleanly.
  - **Zero `mediaserverd` Jetsam Storm**: `mediaserverd` (pid 29), `BlueTool` (pid 65), `bluetoothd` (pid 85), `adrenoprobed` (pid 58) stayed alive with zero Jetsam kills across both Run 43b (370s) and Run 43d (396s).
  - **Buttons & USB & GPU Stability**: `[c3-buttons] SPI 481 attach stage=3 rc=0`; zero `[usb-dbg] cmd err`, zero `[usb-restore]` across `299,682` B continuous USB CDC; zero GPU faults (`f=0`, `flt=0`, `fsr=0`, `dir=857` direct scanout frames).
- **Cleanup**: `C:\hil-staging\run43d-debug-hil\candidate.img` deleted (`staged_image_exists=False`), `C:\hil-runs\hil.lock` absent (`lock_exists=False`).

## 6. Hands-On Verification Items After User-Approved Flash

The following physical interactions cannot be emulated over automated EDB2 TCP and should be verified directly on the tablet after flashing `-nodog.img`:
1. Unplugging and replugging the USB-C cable (verifying zero freeze/reboot and clean USB recovery).
2. Physical Power button single-press sleep -> confirming panel backlight goes completely black (`en=0x1f`) -> single-press physical Power button wake (`gIrqButtonMask` + 40 ms bounce guard).
3. Physically rotating the tablet 90 / 270 degrees into landscape (verifying `metal-rotated-framebuffer-row-pitch.patch` renders live landscape frames instead of freezing).
4. Opening additional system and third-party apps (e.g., Settings, Clock, Translate, Files, Safari, Maps after initial shader cache warmup).

## 7. Completed `fastboot flash boot_a` (User-Approved)

- Target daily release image: `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-43-daily-fixes/images/elish-v2-b2-persist-v4-sprint-hil-43-daily-nodog.img`
- SHA-256: `f3816af87043e9532d4ba45226f2838ed5b07057f4990c7620645371895cd490`
- Size: `199,307,264` bytes (`<= 201,326,592` bytes for `boot_a`, `current-slot: a`, `partition-size:boot_a: 0xC000000`)
- Flash result: `Sending 'boot_a' (194636 KB) OKAY [4.675s]`, `Writing 'boot_a' OKAY [1.362s]`, `Rebooting OKAY`, `staged_image_exists=False` — receipt archived at [flash-boot-a-receipt.txt](file:///Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run43-daily-fixes/evidence/flash-boot-a-receipt.txt).
- All-apps automated smoke test (`run43d-allapps`, 600s, 0 GPU faults across 95,714 Metal calls / 20,668 submissions): 20 system apps verified full UI; 1 partial (`Weather` gradient); 4 blank (`MobileNotes`/`Podcasts` pre-GPU init block; `Maps`/`FindMy` MapKit/VectorKit + `m2v` shader cache denies); 7 not reached due to modal permission alerts or tail disconnect (`App Store`, `Health`, `Shortcuts`, `Calendar`, `Tips`, `News`, `TV`). Follow-up sprint deferred per user approval.

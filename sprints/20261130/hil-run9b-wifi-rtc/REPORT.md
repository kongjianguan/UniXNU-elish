# UniXNU Elish HIL Run 9b

WSL directory `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-09b`

| Gate | Result | Evidence |
|---|---|---|
| Stage 1 | **PASS (0 blocks)** | [Log](stage1.log), [Markdown report](review-input/preflight/report.md), [JSON report](review-input/preflight/report.json) |
| Stage 2 | **PASS (0 BLOCKs)** | [Independent verdict](stage2-verdict.md), [Read-only scope check](stage2-sandbox.log) |

| Artifact | SHA-256 |
|---|---|
| [Run 9b candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-09b-hil.img) | `49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db` |
| [Run 8 baseline image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-08-hil.img) | `fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5` |
| [Embedded kernel Mach-O](review-input/images/kernel.macho) | `3519e7e50c89f58691e2c4f7ba3c3b03d5818308fe9bb60a468ce6e1231f2339` |
| [Release recipe](review-input/release-recipe.toml) | `5ae85557862b025c9aee9bb07837c62cf51965f3849065483c139c26ae282e8d` |

## Changes

1. `_load_init_program` restores saved RTC calibration after writable Data is mounted and before launchd can start `timed`. The restore updates the kernel’s active offset without publishing a new calibration sample. `elish-rtc-sync` persists later paired clock-set samples and has no clock-setting entitlement or import.
2. PM8150 reads reject a disabled counter, zero, `0xffffffff`, and mismatched samples. Boot, restore, and wake use the same inclusive UTC range of `1795813592` to `4102444800` seconds, with the active offset applied to the current counter.
3. The kernel aborts boot on missing required addon files, required-file installation errors, failed launchd union mounts, or a cache or signature lookup outside the XPC overlay. The installer rejects special files before opening them and checks that the opened regular file has one link before writing.

## Build and verification

The build reconstructed the original Run 9 source by replaying its two pinned patches over Run 8. WSL recompiled `ButtonProbe.o`, `bsd_init.o`, `kern_exec.o`, and `ArmDTPlatform.o`, relinked and prelinked the kernel, rebuilt both daemons, and packed the image against Run 8. Clang 24 emitted zero diagnostics under the recorded flags. The embedded kernel has `NOUNDEFS`, zero undefined symbols, and zero DIT instructions. [Build log](review-input/kernel.log) · [Source replay](review-input/evidence/source-replay.log) · [Build receipt](review-input/images/build-receipt.json)

Native verification passed for the Metal bundle, Turnip dylib, audio HAL, both daemons, and the detached-signed launchd cache. The signed Wi-Fi binary matches Run 9 byte-for-byte. The image retains all six Run 8 trust modules and their 2,564 distinct CDHashes. The seventh module contains the two daemon CDHashes and the cache CDHash. [Packed verification](mac-packed-proof.json) · [Native signature log](mac-packed-signature.log)

Stage 2 ran on macOS in a fresh read-only `codex exec -m auto/gpt-6.2-sol -c 'model_reasoning_effort="ultra"'` session. It independently reproduced all four artifact hashes and verified all 190 pinned recipe inputs. The 1,816 audit-packet checksums matched in WSL and macOS. [Packet manifest](review-input.sha256) · [Audit log](stage2.log)

## Isolation

`wt-b2-persist` was clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` before and after verification. `UniXNU` retained an empty staged diff and a working diff SHA-256 of `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`. Tablet interactions, `fastboot` invocations, and `run_win_hil.ps1` invocations each totaled zero. [Protected inputs before](review-input/evidence/protected-verify-before.txt) · [Protected inputs after](review-input/evidence/protected-verify-after.txt)

PMIC readings, calibration durability across power loss, wake timing, live launchd cache acceptance, and Wi-Fi autojoin remain device-only observations.

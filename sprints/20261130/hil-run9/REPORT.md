# UniXNU Elish HIL Run 9 offline preflight

The build directory is `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-09` on Laptop-Misaka WSL. Run 8 is the baseline for both preflight stages. Native signature checks and the read-only independent audit ran on macOS against a checksum-matched copy of `review-input/`.

| Artifact | SHA-256 |
| --- | --- |
| [Run 9 candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-09-hil.img) | `20b8f568945529e0f6000fc17a54ea1078d03e61fb9f2bec9af36a413db46849` |
| [Run 8 baseline image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-08-hil.img) | `fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5` |
| [Packed Run 9 kernel Mach-O](review-input/images/kernel.macho) | `cfe75f13a2ad916ecd040c045abbd877b43c25487febf2883e365b69f6d6b489` |
| [Release recipe](review-input/release-recipe.toml) | `9bd3c509787c0423b1e74d4a5f263191188e02c13b65d76f588e58ae5a02999c` |
| [Image-bound build receipt](review-input/images/build-receipt.json) | `4c75384557f28fcfa1c120c45f5ccda4412b8f070ea30694c8f8aa566127222f` |
| [Independent verdict](stage2-verdict.md) | `bdaa7d76aa23c93a8a926f7f1697d3684573370778c504b19d27c207e81c72e5` |

| Stage | Result | Evidence |
| --- | --- | --- |
| Stage 1 | `PASS (0 blocks)` across 556 checks | [stage1.log](stage1.log), [Markdown report](review-input/preflight/report.md), [JSON report](review-input/preflight/report.json) |
| Stage 2 | `PASS (0 BLOCKs)` from a fresh `auto/gpt-6.2-sol` session with `ultra` reasoning | [Verdict](stage2-verdict.md), [Execution log](stage2.log), [Read-only permission check](stage2-sandbox.log) |

The independent auditor recomputed the four release hashes above. The WSL and Mac [review packet manifest](review-input.sha256) covers 1,512 files and verified before and after Stage 2.

## Integrated changes

- The two original patches applied cleanly to the Run 8 source snapshot. The [RTC input patch](review-input/inputs/run9/rtc-wallclock-fix.patch) hashes to `eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210`. The [Wi-Fi input patch](review-input/inputs/run9/wifi-ajprefs-trigger.patch) hashes to `4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152`. [Patch replay](review-input/evidence/patch-replay.log)
- The linked RTC probe runs immediately before `IOKitInitializeTime`. It rejects zero and all-ones PM8150 counter samples. `elish-rtc-sync` validates and saves the PMIC/UTC calibration on Data. Its entitlement-gated restore uses the same kernel lock as normal clock setting, honors the build-time floor, and yields to a clock correction that acquired the lock first. [RTC guard](review-input/source/patches/xnu/elish-rtc-restore-guard.patch) · [Linked restore](review-input/evidence/disassembly/_clock_set_calendar_time.asm)
- The signed `[wifi-ajprefs]` job runs at launchd load with `KeepAlive=false` and reports counts and flag states from read-only preference files. Both jobs have matching standalone plists and entries in the detached-signed Version 7 cache. Before PID 1 executes, the kernel requires successful LaunchDaemons and XPC read-only union mounts and verifies bytes, size, and mode along all six effective cache, seal, plist, and executable paths. [Launchd guard](review-input/source/patches/xnu/elish-run9-launchd-cache.patch) · [Linked mount and file checks](review-input/evidence/disassembly/mounts_prepared-candidate.asm)

## Build and image verification

- WSL Clang `24.0.0git` compiled the new kernel objects and both daemons with zero emitted errors and warnings. The `kern_exec.c` command suppresses `-Wunused-but-set-variable` for four inherited variables. The packed kernel has `NOUNDEFS`, zero undefined symbols, and zero DIT instructions across its native and prelinked executable sections. The two daemons have zero DIT and zero unresolved strong imports. Both were signed on macOS using the supplied entitlement plists. The RTC binary was rebuilt and signed with the audit fixes. The Wi-Fi binary was rebuilt with Clang 24 from the pinned Run 8 source and signed with the trigger entitlement. [Build inventory](review-input/evidence/run9-build.json) · [Kernel integration checks](review-input/evidence/kernel-integration.json) · [Mach-O imports](review-input/evidence/mac-packed-mach-o.log)
- Native `codesign --verify --strict --verbose=4` passed for `NativeAdrenoMetal.bundle`, its Turnip dylib, `T970Audio.driver`, `elish-rtc-sync`, and `wifi-prefs-summary`. The same strict verification passed on `xpc/launchd.plist` with `--detached xpc/launchd.plist.sig`. The six verified native CDHashes match the trustcache. [Native signature log](review-input/evidence/mac-packed-signature.log) · [Packed byte verification](mac-packed-proof.json)
- The six baseline trustcache modules retain their exact bytes and all 2,564 distinct baseline CDHashes. The appended seventh module contains exactly the three entries below. [Addon and trustcache receipt](review-input/images/addon-receipt.json)

| Packed signed item | Added CDHash |
| --- | --- |
| `bin/elish-rtc-sync` | `01de64164a627ae63d862b75440722ebe75602b8` |
| `wifi-bin/wifi-prefs-summary` | `a08fba28076e19620ee29cc04c5e5663b140c693` |
| `xpc/launchd.plist` | `1c4784fd1a156e36ced536de4d794082856169cc` |

- Reopening both images confirmed that the FAT delta consists of `kernel.macho`, `kernel.macho.gpuaddon`, and `kernel.macho.trustcache`. The addon contains 82 entries, including all 44 SLPI files. DarwinBoot, the Data seed, ADT, and all 56 boot arguments match Run 8. Stage 2 verified the original bytes and function boundaries for all 11 ADT fixups. [FAT inventory](review-input/images/fat-inventory.json) · [Fixup ledger](review-input/evidence/donor-fixup-addresses.json)
- Stage 2 reproduced the ten kernel function fingerprints. It verified preservation of the UFS guard, Wi-Fi operation 12, PID 1 mount order, and read-only union control flow. The `native_gpu_addon_prepare` difference contains the pre-exec checks. The auditor also checked Safari, WidgetRenderer, rotation, ALS, backlight, TOUCH, SLEEP, LOC, ADSP/SLPI, audio ABI v4, SMB5, and WebKit.GPU Jetsam limits. [Disassembly](review-input/evidence/disassembly/) · [Independent verdict](stage2-verdict.md)

## Protected inputs and device scope

The private WSL mount namespace recorded `wt-b2-persist`, `UniXNU`, and Run 8 as read-only. The final WSL check found `wt-b2-persist` clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The UniXNU unstaged diff hashed to `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` with an empty staged diff. [Mount evidence](review-input/evidence/mounts-stage1.txt) · [Final WSL check](wsl-final-check.log)

The tablet was untouched. No `fastboot` or `run_win_hil.ps1` invocation occurred. Cold-boot RTC readings, persistence across offline reboots, wall-clock behavior through legacy sleep and wake, live launchd cache selection, and the one-shot Wi-Fi diagnostic against actual Data preferences remain device-only observations.

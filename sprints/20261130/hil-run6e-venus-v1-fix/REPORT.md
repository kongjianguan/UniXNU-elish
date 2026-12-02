# UniXNU Elish Run 6e

Built the ARM64 kernel and 203,497,472-byte image in WSL at `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-06e` using the verified Run 6d source and build inputs. [Kernel build log](review-input/kernel-build.log) · [Candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-06e-hil.img)

| Artifact | SHA-256 |
| --- | --- |
| Run 6e candidate image | `8dd058cb9155686fc4dc9ceb38723310c860d69d5802dd6985851e4e396852ac` |
| Run 5b baseline image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6e `kernel.macho` | `c4c1b50f794f96ea5b4fd9af118d034e37ef9550e51606ca44f8357868c517eb` |
| Run 6e `release-recipe.toml` | `efa3329744ef34b909b19c186ba742e708559c4ee8a4fdf390ebab19a4cf43c2` |

## B05

`exchange()` samples and stores `probe.notified` while holding `irqLock`, before calling `Hfi::notify()`. In the linked Mach-O the store at `0xfffffff00c0d5184` precedes the call at `0xfffffff00c0d5190`, the existing `dmb osh` barriers at `0xfffffff00c0d5614` and `0xfffffff00c0d5624`, and the doorbell MMIO store at `0xfffffff00c0d5634`. The existing `dsb sy` at `0xfffffff00c0d5638` follows the doorbell store. [Source delta](review-input/run6d-to-run6e.diff) · [Linked disassembly](review-input/linked-b05.asm)

For an armed reply, `onInterrupt()` acquires `irqLock` at `0xfffffff00c0d4af8` and checks `arrival >= notified` at `0xfffffff00c0d4b10`–`0xfffffff00c0d4b14`. The eligible path reads VIDC status and the two queue indices at `0xfffffff00c0d4b4c`–`0xfffffff00c0d4b58` and calls the acknowledgement at `0xfffffff00c0d4b6c` with the lock still held. [Linked disassembly](review-input/linked-b05.asm)

Only `ElishVenusPlatform.cpp` differs in the Run 6d and Run 6e source manifests. Eighteen of 19 compared objects match byte for byte. All ten protected function fingerprints match Run 6d. The packed FAT inventory differs only at `kernel.macho`, and the firmware transport matches Run 6d byte for byte. [Object comparison](review-input/object-delta-6d-to-6e.log) · [Fingerprints](review-input/images/kernel-fingerprints.json) · [Packed image readback](local-packed-proof.json)

## Release gates

| Gate | Result |
| --- | --- |
| Stage 1 | `PASS (0 blocks)` across 528 checks. [Log](stage1.log) · [JSON report](review-input/images/preflight/report.json) |
| Stage 2 | `BLOCK (1 BLOCKs)` from a fresh read-only `auto/gpt-6.2-sol` audit at `ultra` effort. [Verdict](stage2-verdict.md) · [Audit transcript](stage2.log) |

The Stage 2 blocker concerns a callback that starts after the timestamp sample and before the doorbell write. With SMP enabled, the unbound worker can hold `irqLock` on a secondary CPU while INTID 206 enters the callback on the boot CPU. The callback samples an eligible time, waits for the lock, then can credit a reply that firmware posts after the doorbell. The prescribed timestamp move admits fast replies during the completion barrier. Closing the pre-doorbell callback case requires a change to interrupt coordination beyond that move. Actual delivery within the gap remains a hardware observation. [Independent B05 finding](stage2-verdict.md)

## Isolation

The build used a private mount namespace with writable copies under `build/sprint-hil-06e` and read-only mounts for the protected inputs. Final WSL readback verified `wt-b2-persist` clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, the UniXNU unstaged diff SHA-256 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and an empty staged diff. All 1,295 review packet hashes verified on WSL and macOS. Tablet accesses, `fastboot` invocations and `run_win_hil.ps1` invocations each totaled zero. [Final WSL readback](final-wsl-check.log) · [Review packet SHA-256 manifest](review-input.sha256)

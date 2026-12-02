# Elish Run 6h

`ElishVenusPlatform.cpp` now checks `(readback & 0xff06) == 0xa000` and `router == expectedRouter` after IRQ registration. Readback bit 0 (`GICD_IGROUPR`) is RAZ/WI from Non-Secure EL1 on SM8250. The guard checks that the IRQ is disabled (bit 1), level-triggered (bit 2), and set to priority `0xa0`. Run 6g logged `readback=0xa000` with successful registration and matching router values before reporting `GIC config`. [Source diff](review-input/run6g-to-run6h.diff) · [Run 6g serial log excerpt](review-input/run6g/run6g-gic-serial.log)

Clang 24 with `-Werror` rebuilt `ElishVenusPlatform.o`. The relink reused 1,006 XNU objects and the four other Venus archive members. Compilation, link and prelink recorded zero errors and warnings, and the rebuilt object and both kernel binaries contained zero DIT instructions. The final Mach-O had zero undefined symbols. The image repack changed only `kernel.macho` in the Run 6g FAT filesystem. The Android firmware transport and ten protected function fingerprints matched Run 6g. [Kernel build log](review-input/kernel-build.log) · [Object comparison](review-input/object-delta-6g-to-6h.log) · [Pack receipt](review-input/images/pack-receipt.json)

| Artifact | SHA-256 |
|---|---|
| Run 6h candidate image | `2da65ea4a93efaafd332abf928ee62ae25b572006e19f39fc5d4e9f3e2d70eff` |
| Run 5b baseline image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6h kernel Mach-O | `803aedac3f533e405749d7ec8f12f0382465b76edd9e63dff2e694d076a51b3c` |
| Run 6h `release-recipe.toml` | `1be69108019bee4eb55a60eb623226efa4de8a05a1ddf7688d0b38f17a13aa7c` |

Stage 1 recorded `PASS (0 blocks)` across 540 checks against Run 5b. Stage 2 recorded `PASS (0 BLOCKs)` in a fresh read-only `codex exec` session using `auto/gpt-6.2-sol` at `ultra` effort. The audit verified the linked guard against the Run 6g IRQ tuple and recomputed all four SHA-256 values. [Stage 1 log](stage1.log) · [Invariant report](review-input/images/preflight/report.md) · [Stage 2 verdict](stage2-verdict.md)

The WSL candidate is `build/sprint-hil-06h/candidate/images/elish-v2-b2-persist-v4-sprint-hil-06h-hil.img` under `/home/misaka/workspace/unixnu-elish-build`. Run 6h performed zero hardware operations.

The protected `wt-b2-persist` worktree was clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The UniXNU unstaged diff SHA-256 was `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and its staged diff was empty. All 1,253 audit packet hashes verified on WSL and macOS. [WSL checks](final-wsl-check.log) · [Packet hashes](review-input.sha256)

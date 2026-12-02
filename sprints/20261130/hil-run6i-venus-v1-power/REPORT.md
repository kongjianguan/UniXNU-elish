# Elish Run 6i

- `ElishVenusPower.cpp` requests the VideoCC AHB and XO clocks and checks readiness using `kBranchOff`. The Run 6h `saved=0 read=0` case passes without a restore entry. Observed enable or status changes retain the existing restore checks. Power failures after the clock request log both GDSC registers.
- `ElishVenusDma.cpp` writes the saved CBAR value and checks it with `0xfffe0cff`. The remaining context registers retain full readback verification. [Two-file diff](review-input/run6h-to-run6i.diff) · [Run 6h serial excerpt](review-input/run6h/run6h-venus-serial.log)

Clang 24 with `-Werror` rebuilt only `ElishVenusDma.o` and `ElishVenusPower.o`. The link reused three Venus objects byte-for-byte and 1,006 XNU objects. The build recorded zero errors, warnings, DIT instructions, and undefined kernel symbols. The FAT inventory changed only at `kernel.macho`. Five recipe fingerprints were updated after replaying the linked instruction and referenced-data checks. [Build log](review-input/kernel-build.log) · [Object comparison](review-input/object-delta-6h-to-6i.log) · [Relocation evidence](review-input/images/fingerprint-relocations.json)

| Artifact | SHA-256 |
|---|---|
| Run 6i candidate image | `1f047fdfe36584308ed71345feb98ae29a858c94a761ce103ccf37b779e4de35` |
| Run 5b baseline image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6i `kernel.macho` | `65766f24cde3ce06100c42f67759dc67eee2beac32fab08ec5ea77818d2e5500` |
| Run 6i `release-recipe.toml` | `dcc5e2e9d268e84710ed138f01482e9d347bf95fec9060215ddf8e6997c33d33` |

Stage 1 recorded `PASS (0 blocks)` across 545 checks against Run 5b. A fresh read-only `codex exec` audit with `auto/gpt-6.2-sol` at `ultra` effort recorded `PASS (0 BLOCKs)` and recomputed all four hashes. [Stage 1 log](stage1.log) · [Invariant report](review-input/images/preflight/report.md) · [Stage 2 verdict](stage2-verdict.md)

The WSL candidate is `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-06i/candidate/images/elish-v2-b2-persist-v4-sprint-hil-06i-hil.img`. Run 6i performed zero hardware operations.

`wt-b2-persist` was verified clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The `UniXNU` unstaged diff SHA-256 was `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and its staged diff was empty. The 1,252 audit packet hashes verified on WSL and macOS. [WSL checks](final-wsl-check.log) · [Packet hashes](review-input.sha256)

# Elish Run 6g

The build ran in `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-06g`. The sole source change is in `source/drivers/ElishVenus/ElishVenusPlatform.cpp`. It requests a 48-bit physical address mask for PAS metadata and reports firmware verification, metadata allocation, and metadata copying as three distinct failures. Each failure releases the probe resources before returning. [Source diff](review-input/run6f-to-run6g.diff)

Clang 24 compiled `ElishVenusPlatform.o` with `-Werror`. The object rebuild, kernel link and prelink produced zero errors, zero warnings, and zero DIT instructions. The link reused the Run 6f objects and archives apart from the replaced Venus archive member. The packed FAT inventory differs from Run 6f only in `kernel.macho`, and the Android firmware transport is byte-identical. [Build log](review-input/kernel-build.log) · [Object comparison](review-input/object-delta-6f-to-6g.log) · [Image receipt](review-input/images/pack-receipt.json)

The candidate recipe pins five new protected-function digests after verification of 146 relocated constant and string references. The referenced bytes and branch targets match Run 6f. [Relocation evidence](review-input/images/fingerprint-relocations.json)

| Artifact | SHA-256 |
|---|---|
| Run 6g candidate image | `feba823ce5f06c2b34a936e10dec6fc4931841371d19b6cb4f86985789b82c79` |
| Run 5b baseline image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6g kernel Mach-O | `bf77e56936cf9388f12df58a8b300e8cf97b656cb7c528e3bf0d99c575cebb5a` |
| Run 6g `release-recipe.toml` | `f4846a214b6c96246ac8d0c378e161f581fc6cbea3fc9880d5409d21411299a4` |

Stage 1 recorded `PASS (0 blocks)` across 536 checks against Run 5b. Stage 2 recorded `PASS (0 BLOCKs)` in a fresh read-only `codex exec` session with `auto/gpt-6.2-sol` at `ultra` effort. The linked PAS call places PAS ID 9 in `x2` and the complete 64-bit metadata address in `x3` at the SMC boundary. [Stage 1 log](stage1.log) · [Invariant report](review-input/images/preflight/report.md) · [Stage 2 verdict](stage2-verdict.md)

The protected `wt-b2-persist` checkout matched clean HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The UniXNU unstaged diff SHA-256 matched `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and its staged diff was empty. All 1,247 review packet hashes verified on WSL and macOS. This run performed zero hardware operations. [WSL readback](final-wsl-check.log)

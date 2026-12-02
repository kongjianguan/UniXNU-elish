# UniXNU Elish HIL Run 10b

WSL build directory `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-10b`

| Gate | Result | Evidence |
|---|---|---|
| Stage 1 | **PASS (0 blocks)** | [stage1.log](stage1.log) · [603 checks](review-input/preflight/report.json) |
| Stage 2 | **PASS (0 BLOCKs)** | [Independent verdict](stage2-verdict.md) · [Read-only sandbox check](stage2-sandbox.log) |

| Artifact | SHA-256 |
|---|---|
| [Run 10b candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-10b-hil.img) | `d72345563873f0901abd21ec3cdb2c53492c05620f0511fb86d3728839f497ac` |
| [Run 9b baseline image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-09b-hil.img) | `49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db` |
| [Embedded kernel Mach-O](review-input/images/kernel.macho) | `7d3f96c1f0f202cb4b016870e09f37e40f2cab575ff10ccdc298f08000f3f5f2` |
| [Release recipe](review-input/release-recipe.toml) | `47039fa0b2f2153114a008a6d335860dd18026d3aa82ad451a236b19adaf6339` |

The three-file patch restores the eight-byte stereo property guard and the 19.2 MHz repair on each initial `StartIO`. It discovers late microphones through IOKit matching notifications and separates the input timestamp seed from the ring snapshot sequence. Valid idle touch reports return `kElishTouchNoFrame`. [Patch](review-input/run10-to-candidate.diff)

Clang 24 rebuilt two kernel objects and one HAL object with `-Werror`, zero errors, zero warnings, and zero DIT instructions. Both the relinked and prelinked kernel have `NOUNDEFS` and zero undefined symbols. The 1,006-entry link filelist and all ten normalized kernel function fingerprints matched Run 10. [Build log](review-input/kernel.log) · [Archive comparison](review-input/evidence/archive-delta.json)

The packed HAL passed `codesign --verify --strict --verbose=4`. The trustcache replaced Run 10 CDHash `1fa98af1f56dd35e033b5295a4c5d419744a2e93` with `52ef2cdac91b14675284ad314efd5d59d042387d` and retained the other 2,566 CDHashes. The Run 10 FAT comparison shows exactly three changed files, `kernel.macho`, `kernel.macho.gpuaddon`, and `kernel.macho.trustcache`. [Native verification](mac-packed-signature.log) · [Packed file comparison](review-input/images/fat-inventory.json)

The fresh Stage 2 session ran `auto/gpt-6.2-sol` at `ultra`. All 2,600 audit-packet checksums matched between WSL and macOS and after the audit. [Session log](stage2.log) · [Packet manifest](review-input.wsl.sha256)

`wt-b2-persist` was clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The UniXNU diff SHA-256 was `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` and its staged diff was empty. Validation was offline. Tablet access, `fastboot`, and `run_win_hil.ps1` invocations each totaled zero. [Protected inputs](evidence/protected-final.txt)

# UniXNU Elish HIL Run 8 preflight

November 30, 2026. The candidate targets the Xiaomi Pad 5 Pro with iPadOS 17.7.11 (21H461) donor files. The build and offline checks ran under `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-08`. The Mac review packet is in `review-input/`.

| Artifact | SHA-256 |
| --- | --- |
| [Run 8 candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-08-hil.img) | `fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5` |
| [Run 7b baseline image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-07b-hil.img) | `06acc51ba959c1051e670b973dcf8c4dca6b59f55c88618af38c0d5f0dba5667` |
| [Run 8 kernel Mach-O](review-input/images/kernel.macho) | `8836ea77b4011301f4834ca2e6bd86258aa71478f162cfea9a05a00c97574f57` |
| [Run 8 release recipe](review-input/release-recipe.toml) | `6f7a92b555ef37314b759dcd52a190ecc121bdb7dc85f4366fb08685f8a06d4a` |
| [Image-bound build receipt](review-input/images/build-receipt.json) | `65d846f3086c63c887b57ffa4fd7890aa5f61b258e8a9b2ec66826302bc95fae` |

| Stage | Result |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`, 513 checks. [Execution log](stage1.log) · [Markdown report](review-input/images/preflight/report.md) · [JSON report](review-input/images/preflight/report.json) |
| Stage 2 | `PASS (0 BLOCKs)`. Fresh Mac Codex session with `auto/gpt-6.2-sol`, `ultra` reasoning, and read-only access to the review packet. The auditor independently recomputed the four release hashes above. [Verdict](stage2-verdict.md) · [Execution log](stage2.log) · [Permission check](stage2-sandbox.log) |

## Integrated changes

- The Safari and WidgetRenderer patches were applied to the qualified Metal sources and compiled together. The ARM64 iOS 17.0 bundle uses the iPhoneOS 17.5 SDK and the pinned Rust bridge archive. Safari publishes the backing IOSurface range before GPU reads. WidgetRenderer tries its `Library/Caches/com.apple.chrono` subdirectory first for the exact donor bundle identifier. A failed private-cache open leaves the cache-optional retry eligible when all generic cache directories are unavailable. [Patch replay](review-input/evidence/metal-patch-replay.log) · [Retry patch](review-input/inputs/run8/widget-cache-retry.patch) · [Donor identity](review-input/evidence/widget-donor)
- The packed boot configuration removes `wallpaper-freeze=1` and adds `elish-display-sleep=1` and `elish-locationd=1`, with 56 arguments totaling 964 bytes. The display driver adds direct scanout diagnostics. The ALS patch publishes front sensor readings and confirms the `tcs3701` identity. Blanking writes zero, and brightness requests during sleep update the saved wake level. After a failed KTZ8866 write or readback, the same sleep or wake call retries both registers and verifies the result before returning. The call stops on verified readback or after three attempts. [Kernel patch replay](review-input/evidence/kernel-patch-replay.log) · [Backlight retry disassembly](review-input/evidence/backlight-transition.asm) · [Boot policy](review-input/evidence/boot-policy-replay.log)
- Clang 24 compiled five kernel and three Metal objects with zero errors and warnings. The Metal frontend compilation uses `-Wno-unused-but-set-global` for four inherited write-only diagnostic counters. The prelinked kernel has 26,446 externally defined symbols, zero undefined symbols, zero duplicate globals, and zero DIT instructions. The Metal bundle has zero unresolved imports and zero DIT instructions. [Kernel build](kernel.log) · [Metal build](metal.log) · [Link inventory](review-input/evidence/link-inventory.json)

## Image verification

- Mac `codesign --verify --strict --verbose=4` passed on `NativeAdrenoMetal.bundle`, its Turnip dylib, and `T970Audio.driver`. Trustcache module index 4 replaces the baseline Metal CDHash `0a0f184695ae24b87ef1952d4b000b99a4b64fed` with `78e0514c4f5faa24767fe9f13f3549333b10a9c8`. The audio CDHash is `b0b2442712f318503d6d6251f65973c877fdef8a`. The five other trustcache modules match byte-for-byte. [Native verification](review-input/evidence/mac-packed-signature.log) · [Addon receipt](review-input/images/addon-receipt.json)
- Reopening both images on the Mac confirmed a four-file FAT delta and three changed addon entries. All 79 addon paths and modes and all 44 SLPI assets match. The DarwinBoot loader, ADT, Data seed and launchd overlay were checked against Run 7b. All 11 fixup originals match the four 21H461 subcaches, and every offset resolves to the function named in the release recipe. The WebKit.GPU `XPCService` and `Daemon` entries each have 512/512 MiB limits. [Packed comparison](mac-packed-proof.json) · [Donor bytes and functions](review-input/inputs/run8/donor-fixup-addresses.json) · [Stage 1 evidence](review-input/images/preflight/report.md)
- The referenced baseline is the archived Run 7b packet at `06acc51b…`. The isolated replay used its archived objects where the live Run 7b build had advanced. The replay produced a different Mach-O file hash. The compared code, constant, string and data sections and external symbol addresses match the archived kernel. The exact archived image was the Stage 1 and Stage 2 comparison input. [Baseline comparison](review-input/evidence/baseline-link-comparison.log) · [Controlled function disassembly](review-input/images/disassembly)
- Private `unshare -Urnm --propagation private` mount namespaces bound the protected checkouts and frozen input read-only. Preflight confirmed `wt-b2-persist` HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` and empty porcelain status. The UniXNU unstaged diff SHA-256 is `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` with an empty staged diff. [Mount evidence](review-input/evidence/mounts-preflight.txt) · [Protected state](review-input/evidence/protected-preflight-after.txt)

The Mac packet matched its [SHA-256 manifest](review-input.sha256) before and after Stage 2. The final [WSL recheck](wsl-final-check.log) matched the image, kernel, recipe and receipt and confirmed the protected checkout state.

The scope was offline preflight. The tablet was untouched, and neither `fastboot` nor `run_win_hil.ps1` was run. On-device behavior of the four fixes remains unverified.

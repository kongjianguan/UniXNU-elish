**Checksum Integrity**
- `shasum -a 256 -c sha256-manifest.txt` passed for every manifest entry.
- Debug image: `59ce6e287dcb237109ffa35a3b27ecf7fca664d3b2d16ae3fcb85ff918d17055`.
- Nodog image: `a29dd51686479be1433d155e425654d7494a345e4bc570e840d5e999a9d5a590`.
- Kernel: `318411d66378b53d0e03c7477da523b962d919366262c89a16204c72117f1708`.
- GPU addon: `11102206d3457836f2d279b768a7cf0944207a991b4f5b3ee81ee91bf4935741`.
- Trust cache: `a4e381f6c78d8ec47adcd6f648a70d70a91b63d4a0b5651d14ed945c474b5937`.
- Recipe: `202226f1fc856735131a5fa77c75abdc03b4243a3856085e50010f7e6b1c35cd`.
- `signed/adrenoprobed`: SHA-256 `4136c214506b0a47d143e42b5e076e5e9f26b1e2ed606dccbccd25873bd834df`.
- NativeAdrenoMetal executable: SHA-256 `bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f`.
- These values agree with `pack-receipt.json`, both build receipts, both preflight reports, and `evidence/artifact-sha256.txt`. The pack receipt binds the two executables through CDHashes `f6dfdb9626fbc0d1e6e9441c73e1e8d93df2db59` and `fbc86af0192f79fc99b39a7aea9dcba09b7da9c1`.

**Image And ESP**
- Both images are `199,307,264` bytes, below the `201,326,592` byte boot_a limit.
- Android header: `ANDROID!`, version `1`, page size `4096`, kernel size `2,170,247`, ramdisk size `197,132,288`.
- Raw ESP hashes: debug `ae4ef0a9ff2ee58d3ae840042f8ee0e95fe2b10b2d3776015b577d06c58b1ff5`; nodog `1feb5b82dbb9e454093ed32d58ac653b96b28ebc49ab84d93dc2ab5ff9995f69`.
- FAT32 geometry: `385,024` sectors, `197,132,288` bytes, label `ELISHESP`, `95,873` clusters.
- Both FAT copies are equal. The FAT scan reports `79,908` used clusters and `15,965` free clusters; FSInfo reports the same free count.
- The six payload files are `kernel.macho`, `kernel.macho.adt`, `kernel.macho.gpuaddon`, `kernel.macho.trustcache`, `scratch-data.img`, and `unixnu.toml`. Their path, size, and SHA-256 inventory agrees across both images except `EFI/UniXNU/unixnu.toml`.
- The embedded TOML files are byte-identical to `unixnu-debug-hil.toml` and `unixnu-nodog.toml`.
- Debug boot arguments are `971` bytes: `elish-gui-probe-seconds=600`, `elish-debug=1`, `elish-hil-run=b2da7a000000041a`.
- Nodog boot arguments are `969` bytes: `elish-gui-probe-seconds=0`, `elish-debug=0`, `elish-hil-run=b2da7a000000041a`.
- Both argument strings are below the `1,000` byte limit.
- The addon archive contains the exact signed `adrenoprobed`, NativeAdrenoMetal executable, Vulkan library, bundle metadata, and signing resources. All embedded hashes match the root signed files and build receipts.

**adrenoprobed And Force Migration**
- `inputs/native-elish-debug-force-migration.patch` SHA-256 is `25c9c8dbf28c2e27b6c8a0daff00e06a7e26d42e930b94c4ec35c6c734698ef1`, matching the recipe and both build receipts.
- Post-patch source SHA-256 is `778610ad2073934282b8f1b3a4befcecda8f6a645498839da299aa9bbc80feef`; `sources/NativeElishDebug.mm` and root `NativeElishDebug.mm` are identical.
- `NativeAdrenoProbeDaemon.cpp` is `81f1fb6eef1b500ba9152d807d3c559efe70aad8f2adebf67c997bd4ce82fb51`, matching the patch-chain receipt.
- The `dispatch_once` implementation is present at `sources/NativeElishDebug.mm:1157`. The binary imports `_dispatch_once`, `_dlopen`, and `_dlsym`; the disassembly shows the guard load at `0x10000e770` and the `_dispatch_once` call at `0x10000ea3c`.
- The static pointer is written only inside the `dispatch_once` block. No unsynchronized check-then-load remains. The framework is loaded at most once and retained for the daemon lifetime.
- The only `DataMigration` references are inside the explicit `force-migration upgrade` branch. `NativeAdrenoProbeDaemon.cpp:39` only starts the debug service; `execute()` is reached only from the request dispatcher at `sources/NativeElishDebug.mm:1199`.
- `enabled()` requires the exact token `elish-debug=1`. With `elish-debug=0`, the debug servers do not start.
- Embedded entitlements are the expected five-key set. The exact entitlement blob is `c46c91acb87e76a72cf2426f47a91460a6310d341bf4c09439c993b5161d2b1e`; there are no added keys.
- Codesign reports CodeDirectory page size `4096`, CDHash `f6dfdb9626fbc0d1e6e9441c73e1e8d93df2db59`, and a valid ad-hoc signature.
- The trust cache contains `f6dfdb96...` for `adrenoprobed` and `fbc86af0...` for NativeAdrenoMetal. The superseded CDHashes `11009900...` and `430b46ea...` are absent.
- The command’s persistent effect occurs only when the explicit `force-migration upgrade` request is sent. No boot path, nodog path, or automatic launch path invokes it.

**Stage 1 And Protected Trees**
- `preflight-debug-hil/report.md` and `preflight-nodog/report.md` both contain `PASS (0 blocks)`.
- Both report JSON files have `verdict: PASS`, `blocks: 0`, and no non-PASS nested verdict.
- `evidence/stage1-debug-hil.log` and `evidence/stage1-nodog.log` both report `PASS (0 blocks)`.
- Protected-tree receipts report `wt_head=c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, `wt_status=clean`, `core_diff=773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and the empty staged-diff hash.
- Mount receipts report read-only mounts for the protected worktree, core tree, and baseline build.
- Build usage is `11,524,251,648` bytes, below the `15 GiB` quota.

**BLOCKs**
- None.

VERDICT: PASS (0 BLOCKs)
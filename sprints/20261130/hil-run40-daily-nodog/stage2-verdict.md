VERDICT: PASS (0 BLOCKs)

**Scope**

Independent Stage 2 read-only audit of both Run 40 paired images against baseline `elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img`. I re-hashed every artifact, parsed the Android boot container and its FAT32 ESP byte-for-byte myself, disassembled/inspected the signed binaries with `otool`/`nm`/`codesign`, and read every Stage 1 report, receipt, patch, and evidence file. No build claim was accepted without a matching file or binary observation.

**Blockers**

None.

**Warnings And Observations**

- Baseline image is not stored under `images/`; it was located at `.local/elish-display/sprint-20261130/hil-run26-gfx-wifi/review-input/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` and independently hashed to `72a1768a…`, matching `release-recipe.toml`, `board.toml` and `pack-receipt.json`. Provenance for the baseline is therefore confirmed, only its location differs from the candidates.
- The preflight `boot_args.elish-debug` consumer record renders a template `board: elish-debug=1` inside the nodog report. The actual packed nodog boot args carry `elish-debug=0` (verified from the ESP); this is a report-field template string, not a payload value.
- The release `NativeAdrenoMetal` intentionally omits the entire `BoPublish`/`surface-flush` surface path: `safari-single-sync.patch` deletes `gSurfaceFlush`, `publishSurfaceRange`, `flushSurfaces`, `surfaceImport` and related counters, which is exactly why the shipped binary contains neither `BoPublish` nor `/private/var/ngpu/debug/{no-,}surface-flush`. This is intended composition, not a dropped patch. Other `ngpu/debug/*` diagnostic hooks remain present (they are runtime-gated by file existence).
- `-debug-hil.img` enables `elish-debug=1` (hotdebug device/server active); `-nodog.img` sets `elish-debug=0` and is the strict-tier release candidate. Both were audited; the dormancy guarantees apply to `-nodog.img`.

**Verified Integrity Checks**

- Candidate image SHA-256 match the preflight reports exactly: debug `4d1d8e2c…`, nodog `ac8df574…`.
- Boot container: both candidates and baseline are Android boot v1 images, page 4096, kernel (DarwinBoot) 2,170,247 B, ramdisk (FAT ESP) 201,326,592 B. DarwinBoot region hash `c76e9f0b…` matches `pack-receipt.json` for both candidates.
- FAT ESP parsed independently (FAT32, OEM `MTOO4043`, volume label `ELISHESP` matching recipe `fat_label`). ESP region SHA-256 matches `pack-receipt.json`: debug `13c404c7…`, nodog `fc459d06…`.
- ESP payload byte-for-byte equivalence between the two candidates: `kernel.macho 318411d6…`, `kernel.macho.adt 807f23d7…`, `kernel.macho.gpuaddon acbb06f5…`, `kernel.macho.trustcache 4cad5109…`, `scratch-data.img 5b220d2a…` are identical. Only `EFI/UniXNU/unixnu.toml` differs (`38cefda6…` debug vs `4b5cc78b…` nodog). These extracted hashes equal the staged `images/kernel.macho*` files and `fat-inventory.json`.
- Boot-args diff: identical 57-token key set; only two value changes `elish-gui-probe-seconds 600→0` and `elish-debug 1→0`; 971 B (debug) vs 969 B (nodog), under `boot_args_max=1000`. The packed TOML equals the staged `images/unixnu-*.toml` by hash.
- Patch chain: 8 kernel patches applied in exact recipe order (`kernel-hotdebug-fast`, `route-wb-rssi-bounds`, `usb-cdc-fast` [dwc3 + ufs], `qcom-dwc3-chain-pipeline`, `elish-ufs-debug-frame-continuity`, `elish-debug-device-512k-ring`, `pmap-batch-wimg-flush`, `native-legacy-display-uncached-read`); 9 safari patches plus `adrenoprobed-hotdebug` and `native-elish-debug-binmode-persist`. No duplicate `#define`, each key symbol (`elish_debug_device_start/receive`, `nativeElishDebugStart`, `runUsbBench`, `kernelLog`) defined once, `ELISH_USB_TX_RING_SIZE` header enum present, `ELISH_DEBUG_TX_BYTES` cleanly replaced by the 512 KiB ring macros. No forbidden tokens (`data-reset`, `ufsrw`, `sheng-data-persist`, `tu-debug`, etc.) appear in any patch body.
- Signed binaries: `codesign` reports adrenoprobed CDHash `f60d7fc2…` and NativeAdrenoMetal CDHash `fbc86af0…`, both adhoc, bundle `valid on disk` and satisfies its Designated Requirement. Trust cache contains both candidate CDHashes (`…fbc86af0` at offset 61736, `…f60d7fc2` at offset 61712) and excludes both baseline CDHashes. `gpu-build.json` `metal_source_sha256=e5da1855…` matches `metal-source-id.txt`.
- Kernel Mach-O: `MH_MAGIC_64 / ARM64 / EXECUTE`, flags `NOUNDEFS PIE`; `nm -u` returns zero undefined symbols (matches `evidence/objdump/kernel_undefined_symbols.txt` empty). Required symbols present including full `NativeAdrenoMemory` API (`publishImported`, `publishForDevice`, `maintainImported`, …), `_elish_debug_device_start/_peek`, `_pmap_batch_set_cache_attributes_internal`, `_usb_cdc_tx_inflight`. `dit_instructions = 0` and `elish-no-dit` patch present.
- pmap: `pmap_batch_set_cache_attributes_internal` shows the non-Apple fast path inlined as a per-page `_flush_dcache(paddr, PAGE_SIZE, 1)` call with the patch `pa_valid` panic (line 10934) and no preemption-disable, with WTHRU/INNERWBACK/COPYBACK value tests (`#0x17/#0x12/#0xb`) in the set-cache-attributes decision. The `wimg` conditions and preemption-enabled `_flush_dcache` are present as designed.
- `elish-debug=0` dormancy (both gates verified in source): kernel `elish_debug_device_start()` returns `ENXIO` when `elish-debug != 1`, before any `cdevsw_add`/`devfs_make_node`, so `/dev/elish_dbg` is never created; screenshot/touch/key paths also gate on `elish-debug==1`; the 512 KiB TX ring is allocated only after that gate. adrenoprobed `nativeElishDebugStart()` returns false unless `kern.bootargs` contains the exact token `elish-debug=1`, so it never opens `/private/var/tmp/elish-debug.lock` and never starts `usbServer()`/`tcpServer()` (port 4822). Both runtime markers (`/dev/elish_dbg`, `elish-debug=1`, `elish-debug.lock`) exist in the shipped binary but are inert at `elish-debug=0`.
- Storage safety: `adt.persistent_data` PASS ("Persistent packed Data mapping"); trust module set consistent; the 43 semantic changes are confined to addon binaries, binary markers, boot tokens, cdhashes, six reviewed kernel functions, owner trust cdhashes, and three payload hashes. No new Data-partition writes or migrations.
- Protected WSL trees unchanged at every stage: `wt_head=c581af28…`, `wt_status=clean`, `core_diff=773f342b…`, `core_staged=e3b0c442…` (empty), `build_bytes` ~10.87 GB (< 15 GiB).
- Stage 1 reports: both `PASS (0 blocks)` across six suites (Boot argument consumers 58, Cross-version semantic diff 17, Overlay and Jetsam policy 116, Packed binaries and storage safety 123, Patch and build provenance 354, Text fixup ledger 36); all 11 text fixups verified against board/packed/donor with exact order.
- No dead flags: `elish-debug` consumed by kernel and adrenoprobed, `elish-gui-probe-seconds` consumed by kernel — all confirmed by literal string presence in `images/kernel.macho` and `signed/adrenoprobed`. No shadowed/extra ESP payloads: ESP contains exactly the recipe's six files.

**Independently Verified SHA-256**

| Artifact | SHA-256 | Cross-check |
|---|---|---|
| `…-hil-40-daily-debug-hil.img` | `4d1d8e2c3427498b7f31c5fd4cb6c21a1939aea4f9efe169d06685d967a652d4` | preflight, pack-receipt |
| `…-hil-40-daily-nodog.img` | `ac8df5748d4628ec5e0359ee08e300acb2284f59e4ae45d4dbbba1fe6bf347bc` | preflight, pack-receipt |
| baseline `…-26-gfx-wifi-hil.img` | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` | recipe, board, pack-receipt |
| `images/kernel.macho` | `318411d66378b53d0e03c7477da523b962d919366262c89a16204c72117f1708` | ESP extract, receipt |
| `images/kernel.macho.gpuaddon` | `acbb06f569b56e094f97e242a1b8595c7a2191d83333d3601ef03c7db574d957` | ESP extract |
| `images/kernel.macho.trustcache` | `4cad51099d6edae01b2de6e571901d80ee5a0be0079c2c8054d26fdaf1674fa7` | ESP extract |
| `images/release-recipe.toml` | `6a8840d37d291e53882e596a0c5399dc7496e99a6b0d9a849c229507c458b0f2` | both preflights |
| `images/build-receipt-debug-hil.json` | `262ff7d251751adfb33f1284d060acaafa4199930165d529fd7d5ea05a4b33b2` | pack-receipt |
| `images/build-receipt-nodog.json` | `4e7cde767cc251ed2871c10bebc38b0927d4a9ac76cdec4d0baca0485b173e48` | pack-receipt |
| `signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | `bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f` | addon-receipt, receipt |
| `signed/adrenoprobed` | `5c6df77086e4299f215798c06e8169a96739d5c19e5d283c56a3a685027ab65d` | addon-receipt, receipt |
| `signed/NativeAdrenoMetal.bundle/_CodeSignature/CodeResources` | `7dbabfe65c04462809b00a557558c692df124e205272f3ab126225b4500ed199` | addon-receipt |
| `signed/NativeAdrenoMetal.bundle/gpu-build.json` | `1bafcbdb29ad2990a2a3b0f0e9491a8a2f6d27af5470bf834eb3929fc34b2b52` | addon-receipt |
| `signed/NativeAdrenoMetal.bundle/Info.plist` | `fcc04e4436cf7b0d1400b6f3867e61d334870fe28622124ccfbcfbff41c0a046` | bundle |
| `signed/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib` | `b04197819c1fbc9d6b51c64005cc5e927ccf2860749275304e24a67d61c71e1f` | bundle |
| ESP region (debug) | `13c404c70b8a91d3c94725850598e69fd8445d300f6817fccb77bf4e19eafa2a` | pack-receipt |
| ESP region (nodog) | `fc459d060af58490ef782a612b8e720521a09adaf2ef62a3d83c06dccaec7c05` | pack-receipt |
| ESP `unixnu.toml` (debug / nodog) | `38cefda6a25748cacb35091bc2bec3b2fd3f910e7bb842caf31636e9955e8b31` / `4b5cc78bc35e07807a112aca37e2cd6d8450a12c6d70d8b9fa90094c159099f1` | fat-inventory |
| ESP `kernel.macho.adt` / `scratch-data.img` | `807f23d721b81c5f09528fd38e99e7d103fe355146f5a60ebbe0f7e2726bba0f` / `5b220d2a15a1b21a945b00fc2513ed4e01f3386e6b58007457548d8d98298bb6` | fat-inventory |

**Limits Of This Audit**

This stage did not recompile the kernel or the Metal/adrenoprobed addons (the read-only sandbox has no WSL build environment). Source-to-object conclusions rest on the deterministic Stage 1 invariant records I read directly, my own byte-level binary inspection (hashes, `codesign`, `otool`, `nm`, string tables, `pmap` disassembly), and the provided ordered patch-chain evidence; every item I could check against the shipped artifacts matched. Live boot behavior on hardware `551038f4` was outside this stage.


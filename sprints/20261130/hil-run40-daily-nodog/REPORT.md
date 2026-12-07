# HIL Run 40: Unified Daily Release (`-nodog.img` & `-debug-hil.img`)

## Summary

Unified daily release candidate for Xiaomi Pad 5 Pro (`elish`, SM8250, iPadOS 17.7.11 `21H461`, persistent Data APFS `data-persist=2`) integrating:
1. **Run 39 Safari 64-byte dashes root-cause fix**:
   - `pmap-batch-wimg-flush.patch`: fixes XNU `pmap_batch_set_cache_attributes_internal()` (`osfmk/arm/pmap/pmap.c`) on `!defined(APPLE_ARM64_ARCH_FAMILY)` to flush & invalidate CPU D-cache via preemption-enabled `pmap_sync_page_attributes_phys()` (`_flush_dcache(..., TRUE)`) on `COPYBACK/INNERWBACK/WTHRU -> non-cacheable` (`VM_WIMG_WCOMB`) transitions (with corrected `WTHRU &&` guard).
   - `native-legacy-display-uncached-read.patch`: clean 3-site `kIOMapInhibitCache` read fix for GPU-written scanout surfaces in `NativeLegacyDisplay.cpp`.
   - `libAdreno740.a`: 100% pristine Run 26 (`NativeAdrenoMemory` matches Run 26 instruction-for-instruction, zero extra per-submit overhead).
2. **Run 38 USB CDC speedup (`17-20 MiB/s`)**:
   - `qcom-dwc3-chain-pipeline.patch` (`QcomDwc3.h` + `QcomDwc3.cpp`), `elish-ufs-debug-frame-continuity.patch`, `elish-debug-device-512k-ring.patch`, and `native-elish-debug-binmode-persist.patch`.
   - In `-nodog.img` (`elish-debug=0`), both kernel `/dev/elish_dbg` and `adrenoprobed` hotdebug server remain strictly dormant (verified by Stage 2 Codex audit).
3. **Run 26/29/30 verified base**:
   - `NativeAdrenoMetal` (`bc1e5db1...`) with clean de-duplicated Safari patch chain (`safari-bridge-host-policy.patch` de-duplicated against `safari-bridge-wait-submitted.patch`), Wi-Fi `route-wb-rssi-bounds.patch`, and Run 25/30 peripheral archives.

## Paired Images and Exact SHA-256 Provenance

Both images share byte-identical `kernel.macho`, `kernel.macho.gpuaddon`, `kernel.macho.trustcache`, `kernel.macho.adt`, and `scratch-data.img` inside their FAT32 ESPs, differing only in `EFI/UniXNU/unixnu.toml` (`elish-gui-probe-seconds=600 elish-debug=1` vs `elish-gui-probe-seconds=0 elish-debug=0`).

| Artifact | Path (WSL `sprint-hil-40-daily-nodog`) | SHA-256 |
|---|---|---|
| Daily release image (`-nodog.img`) | `images/elish-v2-b2-persist-v4-sprint-hil-40-daily-nodog.img` | `ac8df5748d4628ec5e0359ee08e300acb2284f59e4ae45d4dbbba1fe6bf347bc` |
| Verification image (`-debug-hil.img`) | `images/elish-v2-b2-persist-v4-sprint-hil-40-daily-debug-hil.img` | `4d1d8e2c3427498b7f31c5fd4cb6c21a1939aea4f9efe169d06685d967a652d4` |
| Baseline image (`sprint-hil-26`) | `sprint-hil-26-gfx-wifi/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| Kernel | `images/kernel.macho` | `318411d66378b53d0e03c7477da523b962d919366262c89a16204c72117f1708` |
| GPU addon | `images/kernel.macho.gpuaddon` | `acbb06f569b56e094f97e242a1b8595c7a2191d83333d3601ef03c7db574d957` |
| Trustcache | `images/kernel.macho.trustcache` | `4cad51099d6edae01b2de6e571901d80ee5a0be0079c2c8054d26fdaf1674fa7` |
| Release recipe | `images/release-recipe.toml` | `6a8840d37d291e53882e596a0c5399dc7496e99a6b0d9a849c229507c458b0f2` |
| `NativeAdrenoMetal` | `signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | `bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f` |
| `adrenoprobed` | `signed/adrenoprobed` | `5c6df77086e4299f215798c06e8169a96739d5c19e5d283c56a3a685027ab65d` |

## Strict Dual-Gate Verdicts

- **Stage 1 (`verify-release-invariants.py`)**:
  - `-debug-hil.img`: `PASS (0 blocks)` ([preflight-debug-hil/report.md](./preflight-debug-hil/report.md))
  - `-nodog.img`: `PASS (0 blocks)` ([preflight-nodog/report.md](./preflight-nodog/report.md))
  - Ordered patch-chain proofs: [evidence/kernel-patch-chain-check.txt](./evidence/kernel-patch-chain-check.txt) and [evidence/metal-patch-chain-check.txt](./evidence/metal-patch-chain-check.txt).
- **Stage 2 (Fresh independent read-only Codex `codex exec --sandbox read-only --ephemeral`)**:
  - Round 1: `VERDICT: BLOCK (3 BLOCKs)` ([stage2-verdict-r1.md](./stage2-verdict-r1.md)) — caught missing `.img`/bundle files in audit workspace, Run 27 vs Run 38 `elish_debug_device.inc` / `QcomDwc3.h` patch mismatch, and duplicate `nmb_command_buffer_wait_submitted` hunk.
  - Round 2 (after closing all 3 BLOCKs + `WTHRU &&` cleanup and rebuilding from source): **`VERDICT: PASS (0 BLOCKs)`** ([stage2-verdict.md](./stage2-verdict.md)).
- **Stage 3 (Orchestrator verification)**:
  - `stage3=PASS` at `2026-12-06T10:58:01Z` ([evidence/stage3-verdict.txt](./evidence/stage3-verdict.txt)).
  - Protected WSL trees (`wt-b2-persist` `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` clean, `UniXNU` unstaged `773f342b...` / staged `e3b0c442...`) verified untouched before and after.

## Live HIL Verification on `551038f4` (`-debug-hil.img` via temporary `fastboot boot`)

- **Wi-Fi & System**: `en0 192.168.1.92` autojoin active, `tu-get` empty (default Turnip GMEM + UBWC), `usb-live.log` (`285,650 B`) confirmed `[elish-debug] devfs /dev/elish_dbg ready` and `[elish-debug] open pid=58 rc=0`, zero kernel panics or hangs.
- **Touch**: `[touch-latency] irq=20 gaps=0 fallback=0 n=129 max_us=1406 overflow=0 hid_err=0`.
- **Safari Scrolling (`scale=1` `512x512` crops, 0.15s pairs)**:
  - `bars.html` (4 rounds, 8 crops, `scroll_dy = -280, -292, -294, -336`): **0** dashes across all 8 crops.
  - `list.html` (4 rounds, 8 crops, `scroll_dy = -184, +196, -338, -304`, rows `050..072` visually inspected): **0** dashes across all 8 crops.
- **Post-Run Cleanup**: Clean TCP `reboot` returned `551038f4` to `fastboot` (`fastboot_back=true`); `C:\hil-staging\run40-daily\candidate.img` deleted (`staged_image_exists=false`, `lock_exists=false`).

## Flash Gate Status

`fastboot flash` has **NOT** been executed. Ready for `fastboot flash boot` of `elish-v2-b2-persist-v4-sprint-hil-40-daily-nodog.img` (`ac8df5748d4628ec5e0359ee08e300acb2284f59e4ae45d4dbbba1fe6bf347bc`) upon explicit user approval.

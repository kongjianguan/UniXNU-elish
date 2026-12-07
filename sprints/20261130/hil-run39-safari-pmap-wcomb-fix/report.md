# HIL Run 39: Safari 64-Byte All-Zero Dashes Root Cause and Fix

## Executive Summary

Root-caused and fixed the 64-byte (`16px x 1px`, `x % 16 == 0`, `0x00000000`) horizontal dash corruption on scrolling Safari web pages (`list.html`, `bars.html`, and real Bilibili playlist tiles) on Xiaomi Pad 5 Pro (`elish`, SM8250, iPadOS 17.7.11 `21H461`).

- **Root Cause**: XNU `pmap_batch_set_cache_attributes_internal()` (`osfmk/arm/pmap/pmap.c:10820`) only triggered Pass 3 D-cache maintenance when `wimg_bits_new == VM_WIMG_RT`. On non-Apple ARM64 (`!defined(APPLE_ARM64_ARCH_FAMILY)`), multi-page `VM_WIMG_WCOMB` allocations (`vm_object_set_pmap_cache_attr` -> `PMAP_BATCH_SET_CACHE_ATTR`, used by Safari tile `IOSurface`s) switched freshly zero-filled cacheable pages to write-combined without flushing/invalidating CPU L1/L2/L3 cache lines. When stale dirty `0x00000000` zero-fill lines later evicted to DRAM, they permanently overwrote `WebContent`'s non-cacheable write-combined pixel stores in 64-byte cache-line strips.
- **Secondary Read-Side Fix**: Replaced three cached `IOMemoryDescriptor::readBytes()` calls on GPU-written scanout surfaces in `NativeLegacyDisplay.cpp` (`snapshot()`, `reportScanout()`, `half` center pixel) with `kIOMapInhibitCache` (`cacheInhibitedSurfaceMap()`).
- **Result on Live Hardware (`551038f4`)**:
  - Restored `NativeAdrenoMemory.cpp` to 100% pristine `wt-b2-persist` (zero extra per-submit cache maintenance overhead).
  - `list.html` (5 aggressive scroll rounds, 10 `scale=1` `512x512` crops across rows `012..105`): **0** dashes (down from `287` / `1,167` before fix).
  - `bars.html` (4 aggressive scroll rounds, 8 `scale=1` `512x512` crops): **0** dashes (down from `166` before fix).

## Diagnostic Chain That Isolated the Root Cause

1. **Eliminated GPU/display read-side & write-combined BOs (`096c1c00`, `mempub4`)**:
   - `wc-bars-r3-1/2.png` (`0.15s` apart) showed all 40 black 64B dashes moving upward together by exactly `+18px` with unchanged `(x, length)`, proving the `0x00000000` strips were permanently written into the tile DRAM rather than transient scanout/display-read glitches.
   - `[mempub4]` telemetry (`8545d673...`) proved:
     - 100% of `IOSurface` pages were inside `NativeAdrenoKernelDram` (`nondram=4000` was exclusively the 16 MiB GOP framebuffer at `0x9c000000`).
     - During Safari scrolling, `cached` imports remained static (`112 -> 112`) while `owner_uncached_` (`VM_WIMG_WCOMB`) imports grew (`9 -> 37`, `+28` new Safari tiles).
     - Forcing `dc civac` on `owner_uncached_` BOs amplified dashes from `1..19` (pristine) to `273..1,052` with a strong top-to-bottom density gradient (`050`: ~5 dashes -> `055`: ~200 dashes), directly matching stale dirty `0x00000000` zero-fill cache lines clobbering uncached write-combined pixel stores.
2. **Machine-code verification (`osfmk/DEVELOPMENT/pmap.o` & `caches.o`)**:
   - Single-page `pmap_set_cache_attributes_priv()` (`pmap.c:11051`) calls `pmap_sync_wimg()` -> `pmap_sync_page_attributes_phys()` -> `flush_dcache(ptoa(pn), PAGE_SIZE, TRUE)` -> `FlushPoC_DcacheRegion()` (`dc civac`).
   - Multi-page `pmap_batch_set_cache_attributes_internal()` (`pmap.c:10820`) only checked `wimg_bits_new == VM_WIMG_RT` (`cmp w22, #0x17`) and skipped D-cache flush completely for `VM_WIMG_COPYBACK/INNERWBACK/WTHRU -> VM_WIMG_WCOMB`.

## Patches

- [pmap-batch-wimg-flush.patch](./pmap-batch-wimg-flush.patch):
  - Pass 1: on `!defined(APPLE_ARM64_ARCH_FAMILY)`, sets `rt_cache_flush_pass_needed = true` under the exact same cache-attribute transition condition as `pmap_sync_wimg()`.
  - Pass 3: on `!defined(APPLE_ARM64_ARCH_FAMILY) && !XNU_MONITOR`, runs a preemption-enabled loop calling `pmap_sync_page_attributes_phys(pn)` (`flush_dcache(..., TRUE)` -> `dc civac` + `dsb sy`), avoiding both stale clean lines (`dc cvac`) and > 6.25 ms preemption-disabled panics on large surfaces.
- [native-legacy-display-uncached-read.patch](./native-legacy-display-uncached-read.patch):
  - Clean 3-site `cacheInhibitedSurfaceMap()` (`kIOMapInhibitCache`) replacement for `snapshot()`, `reportScanout()`, and `half` center pixel reads.

## Build, Gate, and Live Verification Provenance

- **Candidate image** (`elish-v2-b2-persist-v4-sprint-hil-39-safari-cache-debug-hil.img`): `1b767e0449e9472debd1f7395b2e805c01c147d3c593a5ed7a4e28756d63acea`
- **Baseline image** (`sprint-hil-26-gfx-wifi`): `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`
- **Candidate kernel** (`kernel.macho`): `eded55d115ca6c613e979b00b2c4fd214288fe54904c7379214f44838aa36270`
- **Recipe** (`release-recipe.toml`): `e0c3e09fb0498dd3a6ec469b8fc7a2139a713fff47672a11dcce550b0042784a`
- **Gates (Fast-Iteration Tier)**:
  - Stage 1 (`verify-release-invariants.py`): `PASS (0 blocks)`
  - Stage 3 (`verify-run39-stage3.sh`): `PASS` (`2026-12-06T05:37:17Z`)
  - Protected WSL trees (`wt-b2-persist` `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, `UniXNU` `773f342b...` / `e3b0c442...`) verified untouched before and after.
- **Disassembly check**: `images/kernel.macho` `_pmap_batch_set_cache_attributes_internal` invokes `bl <_flush_dcache>` with `w2 = 1` (`phys=TRUE`, `dc civac`); `NativeAdrenoMemory` functions match Run 26 baseline.
- **Live HIL on `551038f4`**:
  - `tu-get`: empty (default Turnip GMEM + UBWC active).
  - `list.html`: `0/10` crops had any `(0,0,0)` `len>=16` runs (scrolling verified `dy = -290, +248, +88, -276, +194`, rows `012..105`).
  - `bars.html`: `0/8` crops had any `(0,0,0)` `len>=16` runs inside white/blue bars (scrolling verified `dy = -282, -218, -260, -310`).
  - `[touch-latency]`: `gaps=0 fallback=0 max_us=2006 overflow=0 hid_err=0`; zero kernel panics or hangs.
  - Post-run cleanup: `fastboot_back=true`, staged `.img` deleted, `hil.lock` removed.

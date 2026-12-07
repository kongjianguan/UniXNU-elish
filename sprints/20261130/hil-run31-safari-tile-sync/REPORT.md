# Run 31 Safari `commitAndWaitUntilSubmitted` Tile-Sync & Cache-Line Forensics (`sprint-hil-31-safari-tile-sync`)

## Summary

- Candidate image: `elish-v2-b2-persist-v4-sprint-hil-31-safari-tile-sync-debug-hil.img` (SHA-256 `6c9bd2754a293284afc4f0174b66c24f514ef9942f8b6e08906342b789261f1c`, 971 boot-argument bytes).
- Baseline: `elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` (`72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`).
- Kernel: `5ec2abf3470900b9c026517b29a4ade90c43a270b080d3db72435024079fe131` (Run 29 Wi-Fi `GET 106`, untouched `adrenoprobed` `8aad4555e56637e14aa310674b64db26ac88fc21431ff961eba357c9d21ba365`).
- `release-recipe.toml` SHA-256: `4868891b9709cd788be75261fd266d785ea377e278d804e68c322c33f1604704`.
- `NativeAdrenoMetal`: unsigned `0939fb1d57896e4f10fb2260e96bd748337d2b391e7a5192a3bd1733f69a75e7`, signed `2a1bd513d062b52cd46559cd0dd70b04d117b0a08c03bf9014bf3035a59f26e1` (CDHash `bb720b4dd167c92444b302b153a88d3cbfd6e103`, Page size 4096).
- `libadreno_metal_bridge.a` SHA-256: `abfff875f493cb452dd7a2defd090e86851507676d7de31912dd69f7a3e3e67e` (exports `_nmb_command_buffer_wait_submitted`).
- Patches archived: [safari-bridge-wait-submitted.patch](safari-bridge-wait-submitted.patch), [safari-tile-sync.patch](safari-tile-sync.patch).

## Implemented Change

1. Added `all_submitted` tracking and `CommandBuffer::wait_until_submitted_for(timeout)` (`command_buffer/mod.rs`, `submit.rs`) plus C ABI `nmb_command_buffer_wait_submitted(NmbCommandBuffer *, uint64_t timeout_ms)` (`NativeMetalObjects.h`, `NativeMetalObjects.rs`). Calling `waits_for_completion()` marks `WAITED_FOR` so `Group::keeps()` flushes held coalesced batches onto `vkQueueSubmit`, and `publish()` wakes parked waiters on `batch.last` before completion watch without stalling on GPU completion.
2. Updated `-[NBCommandBuffer commitAndWaitUntilSubmitted]` in `NativeBridgeMetalFrontend.mm` uniformly across all processes to invoke `encodeDrain()` and `nmb_command_buffer_wait_submitted(_handle, 2000)`.

## Live HIL Verification & Root-Cause Findings (`551038f4`, Fast-Iteration Tier)

- Stage 1 (`verify-release-invariants.py`, [stage1-report.md](stage1-report.md)) returned `PASS (0 blocks)`.
- Stage 3 SHA-256 and protected WSL tree checks passed (`stage3=PASS utc=2026-12-04T06:25:52Z`).
- Wi-Fi auto-joined without opening Settings (`en0 = 192.168.1.92`, `seconds = 16.748`, `within_30_seconds = true`).
- `debug-state.txt` confirmed `flush-get = enabled` (`surface-flush` absent, `/private/var/ngpu/debug` empty), `tu-get` empty; `ioreg IOAcceleratorES` reported `name=AGXAccelerator registry_id=0x1000001e6 NativeTurnipDebug=nocb`.
- Safari Tab 2 (Bilibili MyGO, muted, `4K 超高清` verified in `safari-tile-video-overlay.png`, playing at `09:27 / 10:41` in `safari-tile-playhead.png`, advancing across `safari-tile-frame-1..4.png`):
  - **Negative result on hypothesis**: `commitAndWaitUntilSubmitted` (`wait_until_submitted`) + `gSurfaceFlush=false` did **not** eliminate the horizontal strip corruption.
  - `safari-tile-playlist-cross.png` (`512x505` at `x=1000`) shows the sharp boundary at `x_crop=88` (`screen x = 1088`): `x < 1088` has corrupted glyphs while `x >= 1088` is crisp.
  - `safari-tile-comments.png` (`512x512` at `x=100, y=1350`) exhibits horizontal white/gray strips across the comments input box, avatars, and text.
  - **Live pause + scroll isolation (`safari-paused-scroll.png`, `safari-paused-comments.png`, `safari-paused-playlist.png`)**: after pausing the 4K video and scrolling down 100 px, `safari-paused-comments.png` (`x < 1088`) became crisp, while `safari-paused-playlist.png` (`x >= 1088`, which repainted as the active row switched from row 61 to row 62) acquired the exact same horizontal strip corruption across the entire playlist: row 61 (`#F1F2F3`) retained `#FFFFFF` horizontal strips from its previous active highlight, and row 62 (`#FFFFFF`) retained `#F1F2F3` horizontal strips from its previous gray background.
  - **Pixel-level measurement**: in `safari-tile-comments.png` (`dy=60..65`), every corrupted run length is an exact multiple of `16` BGRA8 pixels (`64` bytes: `W16`, `G16`, `W48`, `G80`, `W32`, `W64`, `G64`) aligned to `16`-pixel (`64`-byte) boundaries (`x_crop = 50 + 16*k`).
  - **Implication**: The artifact is ARM64 `64`-byte cache-line persistence of prior-frame contents on repainted WebKit `IOSurface` backing stores (independent of 4K playback, independent of `gSurfaceFlush`, and independent of frontend `commitAndWaitUntilSubmitted` coalescing). Next diagnostic targets are `HostPageTexturePolicy::InPlaceWrites` (`NativeMetalObjects.rs:270`) vs `Shadow`, and CPU/GPU cache maintenance across shared `CGIOSurfaceContext` / `WebKit::ImageBufferShareableMappedIOSurfaceBackend` backing stores.
- Clean return to `fastboot` verified (`fastboot_back = true`, `staged_image_exists = false`, `lock_exists = false`).

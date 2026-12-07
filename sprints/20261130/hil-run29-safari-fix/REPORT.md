# Run 29 Safari Surface-Flush Investigation (`sprint-hil-29-safari-fix`)

## Summary

- Candidate image: `elish-v2-b2-persist-v4-sprint-hil-29-safari-fix-debug-hil.img` (SHA-256 `b0cd5ac36fc0a4972f919e0c0f6469c0dd37819e0c3172832e04b103d50dd1be`, 971 boot-argument bytes).
- Kernel: `5ec2abf3470900b9c026517b29a4ade90c43a270b080d3db72435024079fe131` (Run 29 Wi-Fi `GET 106` bounds).
- Patch archived: [safari-surface-flush-fix.patch](safari-surface-flush-fix.patch).
- Change: Changed `flushSurfaces()` gating in `NativeBridgeMetalFrontend.mm` from always-on `kSurfaceFlush = true` (`no-surface-flush` opt-out) to default-off `gSurfaceFlush` (opt-in via `/private/var/ngpu/debug/surface-flush` when `no-surface-flush` is absent).

## Live HIL Verification (`551038f4`, Fast-Iteration Tier)

- Stage 1 (`verify-release-invariants.py`) and Stage 3 (`stage3=PASS utc=2026-12-04T04:31:30Z`) passed.
- Wi-Fi auto-joined without opening Settings (`en0 = 192.168.1.92`, `seconds = 0.053`, `within_30_seconds = true`).
- Debug state confirmed `flush-get = enabled` (`surface-flush` absent, `/private/var/ngpu/debug` empty), `tu-get` empty.
- Safari Tab 2 (Bilibili MyGO 4K, muted) actively playing:
  - Right column (`x >= 1088`) rendered crisp.
  - Left region (`x < 1088`, comments and the leftmost strip of the playlist crop starting at `x = 1000`) still showed horizontal light-gray strips during active 4K playback (`safari-fix-frame-1..4.png`, `safari-fix-playlist.png`), motivating Run 31's `commitAndWaitUntilSubmitted` investigation.
- Clean return to `fastboot` verified (`fastboot_back = true`, `staged_image_exists = false`, `lock_exists = false`).

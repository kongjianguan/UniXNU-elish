# Run 30 widgets — simplified kern_exec.c + Dual-Gate + live HIL

## Result

Simplified `kern_exec.c` produced and gated. Stage 1 PASS (0 blocks), Stage 2 PASS (0 BLOCKs, 1 round), Stage 3 pre-boot PASS for candidate `e9ecd2da...` / kernel `e5841d28...`. The tablet booted the candidate and ran (console evidence). LIVE GUI verification was not obtained because the EDBG command channel did not answer during the boot window (USB CDC console worked, framed command server silent); display frame counters were 0 in the sampled window. Run was cleaned up safely; tablet back in fastboot.

## Change

Removed the multi-boot quarantine/manifest/rollback (`ls-drop.tmp`) state machine from `kern_exec.c`; kept the staged-apps copy+verify (and closed the marker-vs-directory identity gap in the already-published branch); replaced LS-store handling with a single-pass direct unlink of confirmed `com.apple.LaunchServices-*.csstore*` regular files plus fsync and an atomic `ls-store-rebuilt-2` marker guarded by `lsd_containers>0 && unconfirmed==0 && zero unlink errors`. Wi-Fi GET 106 `{1,-100,-20,-75}` and the clean Metal userspace baseline are unchanged.

Diff: `kern_exec-simplified.patch` (742 lines, 7 hunks; orig `513965...` -> new `3222c342...`).

## Gates and hashes

- Candidate: `e9ecd2da672af3762b94ed14927b0d8804947e58ff04f60ea7a76aff581a28c9`
- Kernel: `e5841d287b69170499f3bb7d18d09a98cae8f077296e485274cf0576a9f8bb89`
- Baseline: `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`
- Recipe: `206861c6961be6982c0ae21f4772c4a25167f168e23b735ba1f5700cdd3f398e`
- Stage 2 verdict: `stage2-verdict-round1.md` (sha256 `180d06fc733a2ed66494a4c42326c3356bb6991d25e66f95182b25f762ab9d2d`), final line `VERDICT: PASS (0 BLOCKs)`.

## Hygiene

`fastboot_back=true`, `staged_image_exists=false`, `lock_exists=false`, `551038f4 fastboot`; protected trees `c581af28` / `773f342b` / `e3b0c442` intact; WSL build 6.72 GiB; Mac repo 26 GiB.

## Open gap

Live widget/staged-app/restored-app verification not obtained (EDBG command server silent; display frames 0). Recommend debugging the debug transport (`adrenoprobed` / `/dev/elish_dbg` command responder) before another capture, or a manual guided capture with the user present.

## Boot #2 (e9ecd2da) — LAN EDB2 live capture

Second temporary `fastboot boot` of the same candidate (`e9ecd2da...`) reached a live GUI and a working LAN EDB2 server; the Boot #1 transport failure did not reproduce.

- Stage 3 re-run before boot: PASS (`stage3=PASS utc=2026-12-04T18:17:09Z`); staged SHA matched.
- `cdc.log`: `[c3-gpu-addon] files=81 wr=0 same=81 s3=1/2` (staged-apps already migrated, no re-copy, no deferred errors); `[elish-debug] open pid=58 rc=0`; `[c3-display] direct` advanced to 214/220 while `sent=0`; `[c3-gui] accepted/retired` ~215-221; `[c3-gpu-publish]` 16000 KiB.
- LAN EDB2 connected at +90.76 s, `en0=192.168.1.92`, `settings_opened=false`.
- `/private/var/staged_system_apps`: 29 restored `.app` bundles (Weather, MobileCal, Stocks, Maps, MobileNotes, MobileTimer, Reminders, Tips, MobileStore, etc.).
- `pluginkit com.apple.widgetkit-extension`: 10 widget extensions registered.
- `ps`: `SpringBoard` 27, `backboardd` 59, `lsd` 100, `chronod` 105, `WidgetRenderer_Default` 225, `adrenoprobed` 58.
- Widget rendering: clock widget renders (date/time) and the unlocked Home Screen widget row is captured as 512x512 tiles (`homeU-r0c0..r0c2.png`). Home Screen app icons are present; restored-app icons mostly render as blank white squares while the App Store icon renders its real artwork.
- Restored-app launch: App Store foregrounded to a blank white frame; a second tile tap did not foreground an app. Completed app UI was not captured.

Transport symptoms on this boot: full `screenshot` over EDB2 kills the debug responder silently; `screenshot-crop` is stable. Recovery from a dead EDB2 listener uses a raw `panic`/`reboot` line over the USB CDC console, which returns the temporary boot to fastboot.

Marker note: `stat /private/var/ngpu/ls-store-rebuilt-2` reports no such file; `stat /private/var/db/.sheng-staged-apps-v2` reports `size=14`.

Evidence: `.local/elish-display/mac-night-cache/run30-widgets-boot2/cdc.log` and `.local/elish-display/mac-night-cache/run30-widgets-boot2c/` (cdc.log, staged-apps.txt, pluginkit-widgets.txt, ps.txt, ls-rebuild.txt, 55 PNGs).

Hygiene: `fastboot_back=true`, `551038f4 fastboot`, staged image deleted, lock absent; protected trees `c581af28` / `773f342b` / `e3b0c442`; WSL build 6.72 GiB; WSL filesystem 106 GiB used; Mac repo 26.06 GiB.

## Run 30 lsfix2 — LaunchServices drop fixed and live-verified

`native_ls_store_drop()` now completes on `551038f4`. Final candidate `ac00d3143478770cfe5fc97bad79a5ee928d241870867eb8ad3eb2df815026d5`, kernel `a6e3f91e554ab96efbd1f2e81919b9aa36b54ef33dac5fafa33ccb4cbc268b58`, baseline `72a1768a...`, recipe `a5f6a5b1...`. Stage 1 `PASS (0 blocks)`; fresh Stage 2 `VERDICT: PASS (0 BLOCKs)` (`stage2-verdict-lsfix7.md`, sha256 `30c42911...`); Stage 3 PASS before staging.

Console evidence from the rebuild boot: `[c3-ls-drop] path=mobile/Containers/Data/InternalDaemon ierr=0 lsd=1 unconf=0 rm=1 fail=0 err=0 status=1`. `stat /private/var/ngpu/ls-store-rebuilt-2` reports `size=0 inode=359831`. A second boot of the same image sees the marker and reports `status=-2`.

The Home Screen still shows solid white widget cards and only App Store and Settings; Page 2 is the App Library. `pluginkit com.apple.widgetkit-extension` returns the same 10 `/Applications` extensions, with no staged extension. The 29 bundles remain under `/private/var/staged_system_apps`; `installcoordinationd`, `datamigrator`, `installd`, `lsd`, and `SpringBoard` run. The restored-app launch test could not be performed because no restored icon is visible. The remaining blocker is the separate install/registration path for `staged_system_apps`, not the LaunchServices store.

Patch: `kern_exec-lsfix2.patch`. Evidence: `.local/elish-display/mac-night-cache/run30-widgets-lsfix2/` (`cdc.log`, `cdc-boot2.log`, `widgets-home-stitched.png`, `home-page2-stitched.png`, `run5/`). Hygiene: `fastboot_back=True`, `551038f4 fastboot`, staged image deleted, lock absent, both protected trees intact, WSL build 6.69 GiB, WSL filesystem 106 GiB used, Mac repository 26.16 GiB.

# HIL Run 42 (`sprint-hil-42-clear-migration`) Verification and `boot_a` Flash Report

## Summary

Run 42 cleared the stalled `datamigrator` progress bar left by Run 41 (`LastSystemVersion = 1A999` -> `21H461`), verified the unlocked iPadOS 17.7.11 (`21H461`) Home Screen with all 28 migrated iPad system apps and live widgets on `551038f4`, and flashed the Strict Dual-Gate certified `188 MiB` daily `-nodog.img` to `boot_a`.

## Certified Artifacts

- Build root (WSL): `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-42-clear-migration`
- Reused `kernel.macho` (verbatim from Run 40): `318411d66378b53d0e03c7477da523b962d919366262c89a16204c72117f1708`
- Reused `NativeAdrenoMetal.bundle` (verbatim from Run 40): CDHash `fbc86af0192f79fc99b39a7aea9dcba09b7da9c1`
- `signed/adrenoprobed`: SHA-256 `27ed5bf3d488e3728ffab9c21989cc72673252eada1bc794898a786444fc5dfd`, CDHash `310966096c2df8beeb4e1008efec5dbf94d1672e` (adds `clear-migration`, strictly gated behind `elish-debug=1`, dormant in `-nodog.img`, zero new entitlements)
- `188 MiB` `-debug-hil.img`: `199,307,264` bytes (`190.07 MiB <= 192.00 MiB`), SHA-256 `d8af37f1bb7e5ee54c15ede9828992b8a7d74002012e77252b6aec493cb52888`
- `188 MiB` `-nodog.img` (flashed to `boot_a`): `199,307,264` bytes (`190.07 MiB <= 192.00 MiB`), SHA-256 `fe7e8c5f158a27e5dac2918a0dabf296bdb5ef1576451baf9297c1b75accb138`
- Strict Dual-Gate:
  - Stage 1 (`verify-release-invariants.py`): both images `PASS (0 blocks)` (708/708 checks)
  - Stage 2 (fresh read-only Codex): Round 1 `VERDICT: PASS (0 BLOCKs)` (`stage2-verdict.md`)
  - Stage 3: `PASS` (verified before Boot A, Boot B, and `fastboot flash boot_a`)

## Live Verification (`551038f4`, Temporary `fastboot boot` of `-debug-hil.img`)

Evidence archived locally under `.local/elish-display/run42-clear-migration/evidence/{boot-a,boot-b}/`.

### Boot A (`run42-boot-a`)

- EDB2 LAN `ping` (`192.168.1.92:4822`): OK (`pid=58`).
- `LastSystemVersion`: `1A999` -> `clear-migration` (`rc=0`) -> `21H461`.
- Container state: `/private/var/containers/Bundle/Application` has 28 UUID entries; `/private/var/staged_system_apps` is empty (`0` bytes); `SystemAppInstallState.plist` has 29 keys (28 iPad system apps `= 1`, `com.apple.Fitness = 2`).
- Boot 3 `.tracev3` decode (`Persist/c5`, `Persist/c7`, `Special/d5`, `Special/d6`): confirmed `MISystemAppMigrator` ran to completion (`Set SystemAppMigrator complete requested by client com.apple.migrationpluginwrapper (pid 184)` and `service inactive: com.apple.migrationpluginwrapper`), and the stall happened in a later migrator plugin (`migrationpluginwrapper` pid `280`, after `SystemAppMigrator` had already finished).
- Clean `reboot` (`fastboot_back=True`, staging deleted).

### Boot B (`run42-boot-b`)

- Booted directly to live Lock Screen (`lock.png`, no migration progress bar); `LastSystemVersion = 21H461` persisted across reboot.
- Unlocked Home Screen (`home-unlocked.png`, `home-page2.png`, `home-page3.png`):
  - All 28 migrated system apps present across Page 1, Page 2, and App Library.
  - Home Screen widgets:
    - Clock (`com.apple.mobiletimer.WorldClockWidget`): rendered live.
    - Calendar (`com.apple.mobilecal.CalendarWidgetExtension`): rendered live.
    - Weather (`com.apple.weather.widget`): rendered authentic blue SwiftUI/RenderBox redacted placeholder waiting for location/network data.
    - Notes (`com.apple.mobilenotes.WidgetExtension`, pid `195`) & News (`com.apple.news.widget`, pid `199`): both launched cleanly with zero `Unknown extension process` or `extensionNotFound` errors (`d8.tracev3` confirms `com.apple.news.widget` hit `CHSErrorDomain Code=1001 "Watchdog provision violated for getTimelines(1)"` due to Apple News network timeout in mainland China; Notes had never been opened yet).
  - Remaining non-blocking observation: `/Applications/*.app/PlugIns/*.appex` (`PhotosReliveWidget`, `BatteriesAvocadoWidgetExtension`, `ScreenTimeWidgetExtension`, `SafariWidgetExtension`, `AppStoreWidgetsExtension`) still log `plug-ins outside containing apps must be in /System.` (141x) in `pkd` because `.csstore` lacks parent-app links for `/Applications/*.app` (`PlugInKitDaemon` `0x22325` itself notes `Maybe run 'mobile_install rebuild system user' to register the app containing your plugin with LS?`).
- Live kernel & hardware health at `t=573s`:
  - GPU/Display: zero faults (`f=0`), `accepted=904 rejected=0 retired=904`, `prepare calls=17230 failures=0`.
  - Wi-Fi: `en0 192.168.1.92`, `packets in 8233 out 15446`, `refused 0`.
  - Bluetooth & Sensors: `BlueTool`/`bluetoothd` active (`discovery replies=73`), `SSC gyro/accel #13750`.
  - Thermal/Power: `tsens_deci_c=748,608 thermal_valid=1 throttle=0`, SMB5 charging healthy.
- Clean `fastboot_back=True` and Windows staging deleted.

## `boot_a` Flash Receipt

- Target device: `551038f4`, `current-slot: a`, `partition-size:boot_a: 0xC000000` (`201,326,592` bytes).
- Staged image verified on Windows: `C:\hil-staging\run42-flash\nodog.img`, `199,307,264` bytes, SHA-256 `fe7e8c5f158a27e5dac2918a0dabf296bdb5ef1576451baf9297c1b75accb138`.
- Flash output:
  - `Sending 'boot_a' (194636 KB) OKAY [ 4.692s]`
  - `Writing 'boot_a' OKAY [ 1.122s]`
  - `Finished. Total time: 6.315s`
- Staging directory `C:\hil-staging\run42-flash` deleted immediately after flash.
- `fastboot -s 551038f4 reboot` succeeded (`OKAY [ 0.000s]`).
- Protected WSL source trees (`wt-b2-persist` & `UniXNU`) verified unchanged post-flash.

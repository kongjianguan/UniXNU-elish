PASS (0 BLOCKs)

| Artifact | Recomputed SHA-256 |
|---|---|
| Run 3 candidate | `77fc0b1e65043829509a37a58661468e7905a8439b25773aca7fdc123a999bda` |
| Actual Run 2 baseline | `516a830a62333468c934be2595224a557827f8c0c96488e379c85c805a98db0b` |
| `release-recipe.toml` | `7a114b8116aab72776d1b6b0bd08233b3807fa2f43c3d5a6a442d5476d66f0bb` |
| `kernel.macho` | `17ee59df8f3540379855581e431e77a15ac519e57757f79f34ed2fc1291f7a3f` |

- The hashes agree with the applicable receipt and preflight fields. The packed configuration retains every Run 2 argument in order, including the 300-second watchdog and `data-persist=2`, and adds only `t970-sensors=20` and `elish-haptics=1`. All 11 checked text fixups are retained. ADT, Data seed, and firmware transport digests match Run 2.
- All 44 added SLPI assets match the donor manifest. Turnip and all 2,561 prior owner-trust entries are retained. The rebuilt plugin and daemon passed signature-page checks, and the bundle seals match. The packed launchd job runs `/private/var/ngpu/bin/adrenoprobed`.
- The linked kernel retains thermal 90/95/84, en0 notification, bounded Wi-Fi tracing without a VFS hook, the APR fix and asynchronous amp worker, and guarded 1500 mA SMB5 charging with 39-register telemetry. The four sensor inputs, build deduplication, strong entrypoints, SMMU Guard ordering, read-only haptics probe, and merged locationd/Bluetooth policy check out. The graphics patch preserves Apple1/Apple2, gates presentation on successful completion, uses the imported IOSurface range, and emits per-process traces.

For the single temporary boot, pass the explicit Run 3 image path and verify its SHA-256 before the call. `run_win_hil.ps1:3` defaults to an older image. Line 121 issues one `fastboot boot`. Device outcomes remain outside this offline verdict.
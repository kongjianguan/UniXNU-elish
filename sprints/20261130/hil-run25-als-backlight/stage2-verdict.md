PASS (0 BLOCKs)

## Offline findings

- **ALS.** The patch reverse-check matched all three supplied source files. `ElishAmbientLight` sets the requested `backboardd` grant, HID behavior and user-client properties, built-in usage pair `0xff00/4`, placement `1`, and orientation `0`. It registers immediately after a successful start. `copyEvent()` takes a consistent sample snapshot under `sampleLock` and returns `nullptr` when the timestamp is zero. The `tcs3701` path prefers `513` with the advertised rate bits, applies a two-second backoff and a 15-failure limit to configuration enqueue attempts, and invalidates the cached sample on matching QMI/SNS error, sensor error, or four seconds of silence before switching to `514`. In `514` mode, the worker polls at two-second intervals during silence and invalidates the cache after three quiet intervals. The work is paced by deadlines and the sensor worker’s wait loop.
- **Backlight.** `setProperties()` stores allowlisted display properties, limits those diagnostics with an atomic log counter, and returns explicit errors for iterator allocation or property storage failure. The `brightness` path retains its lock, KTZ8866 write and readback verification, and I/O error handling.
- **Kernel and build provenance.** Direct archive comparison found exactly three changed members across the seven archive pairs: `ElishBacklight.o`, `T970Sensors.o`, and `NativeHidInput.late.o`. They match the supplied objects, allowing for archive padding. All three objects identify Clang 24 in their debug metadata. The recorded commands contain `-Werror` and `-mgeneral-regs-only`, the compiler logs are empty, and the objects disassemble without FP or SIMD instructions. The embedded kernel is ARM64 `EXECUTE` with `NOUNDEFS`, zero undefined symbols, and zero DIT encodings across its executable segments. All 26,488 Run 20 exports are present, including the four requested backlight and ALS entry points.
- **Run 20 replay.** The replay matches 50 of 51 Mach-O sections byte for byte and retains all 30,674 text symbols. The remaining section differs in `_PrelinkKCID`. Outside the sections, the differences are linker metadata, including the UUID and seven debug paths for the Bluetooth archive. The recorded replay and candidate links use the same repacked Bluetooth archive. The packet supports this comparison through the supplied binaries and archive pairs, with the original Bluetooth archive and full compile inputs outside the evidence scope.
- **Image and Stage 1.** I reconstructed the embedded kernel from the FAT cluster ranges and verified that `EFI/UniXNU/Payloads/kernel.macho` is the sole changed FAT file. DarwinBoot, `unixnu.toml`, ADT, GPU add-on, trust cache, and `scratch-data.img` match Run 20 byte for byte, as does the separate `board.toml`. Both FAT copies agree and the Android boot checksum recomputes correctly. The build and pack receipts bind to the computed hashes, the Run 25 recipe input pins match, and all ten kernel safety fingerprints reproduce. The Stage 1 report records 624 passes. The protected-state snapshots match before and after, and the mount records consistently list the protected paths as read-only.

## Independently computed SHA-256

| Artifact | SHA-256 |
|---|---|
| Run 25 candidate image | `eb2d4fe042129a2003c50b95be9e20b6974f2a00a30fc2f72e2d6d227469033b` |
| Run 20 baseline image | `830582d37e3a8018e6f1f355b575b62d37860d5db10c299a07701a98bb8196ec` |
| Embedded Run 25 `kernel.macho` | `4d7ecadd9f5788172a79887feac6c431ffdb4090c8f3537da47e153f38c8e2bc` |
| `release-recipe.toml` | `5f21a899cfdc0dbcc76b1bc1cdb6c064b21107cf275f1892e284a1bcd0ed0e18` |
| `als-backlight-run25-v1.patch` | `b73adf5cfe4dbb32c13b41977f7a557a204758e5b74b6750f021476a960a2024` |

## Hardware-only observations

Candidate boot, `backboardd` service matching and event delivery, the live SSC sample rate, recovery from darkness or sensor silence, and CoreBrightness requests reaching the physical KTZ8866 remain unverified by this offline audit.
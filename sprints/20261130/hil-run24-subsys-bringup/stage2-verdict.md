PASS (0 BLOCKs)

## Offline findings

- **Camera Stage-C0.** The patch matches the three supplied source files. The linked backlight hook calls `_elish_camera_start`, which requires `elish-camera=1`. An atomic compare-and-swap allows one successful worker launch. The worker runs asynchronously, and the caller releases its thread reference. The four MMIO bases and all requested register offsets match the audit specification. Every GCC, CAMCC, GDSC, and CCI poll is bounded.
- **Teardown.** The success and error paths mask and clear IRQs on each probed CCI controller, disable newly enabled CAMCC branches, restore modified clock roots, collapse TITAN_TOP if the probe enabled it, and disable newly enabled GCC branches. Cleanup continues after individual failures and reports failed teardown. The worker releases the MMIO maps in reverse order, including after partial mapping failure. The camera delta contains no SMMU, DMA, GIC IRQ, TLMM GPIO, or sensor PMIC regulator writes. The host log records 12 passing ASan/UBSan simulation tests. I independently syntax-checked the test source.
- **Link and compiler.** Both rebuilt objects identify Clang 24 in DWARF. Their recorded commands include `-Werror` and `-mgeneral-regs-only`, and the compile and link diagnostic logs are empty. Archive extraction confirmed that `libElishPowerUx.a` adds `ElishCamera.o`, replaces `ElishBacklight.o`, and preserves its six other members byte-for-byte. The six other supplied Run 20 archives and the 1,006-entry link file list are byte-identical. The reconstructed Bluetooth archive and all seven member hashes match the replay evidence.
- **Replay and kernel binary.** The Run 20 replay matches all 30,674 `__TEXT_EXEC,__text` symbols and 50 of 51 sections byte-for-byte. The remaining differences are `LC_UUID`, `_PrelinkKCID`, and seven Bluetooth `N_OSO` paths with their associated string-table offsets, sizes, and padding. The candidate is ARM64 `EXECUTE` with `NOUNDEFS`, zero undefined symbols, and zero DIT encodings in executable segments. It retains every Run 20 global symbol and adds exactly `_elish_camera_start` and `_elish_camera_status`. I recomputed all five changed function fingerprints directly from the binaries. Their opcode sequences and control flow match, with changes confined to address operands.
- **FAT and provenance.** I extracted and hashed all six files from both embedded FAT volumes in memory. Only `EFI/UniXNU/Payloads/kernel.macho` and `EFI/UniXNU/unixnu.toml` differ. DarwinBoot transport, ADT, GPU add-on, trust cache, and `scratch-data.img` are byte-identical to Run 20. The default XNU entry preserves every Run 20 argument and appends only `elish-camera=1`, for **996 ASCII bytes**. The independently computed hashes agree with the build and pack receipts, the recipe and board changes, and the Stage 1 report. Stage 1 records 625 passing checks and zero blocks. The protected snapshots match byte-for-byte, and the mount records consistently list the protected inputs as read-only.

## Independently computed SHA-256

| Artifact | SHA-256 |
|---|---|
| Run 24 candidate image | `3b357936cda852419ebc146cd0e9b234330eab2809eb0d1e8deb039c5d44824f` |
| Run 20 baseline image | `830582d37e3a8018e6f1f355b575b62d37860d5db10c299a07701a98bb8196ec` |
| Embedded Run 24 `kernel.macho` | `1f51ffbc439ecc74677e00c9ac6dc98a4d15f708446cc2640d6daa40730b3310` |
| `release-recipe.toml` | `92ffcbf19f9dbb082c63d22131d40fc69795391e3729e60c780aa9d2690ed674` |
| `camera-cci-stage0-v1.patch` | `944f581553e52560a2b354436d6ea39ff2c5c46c3aab1dba2ce253e05ffb1c28` |

## Hardware-only observations

Run 24 boot behavior, CCI0 and CCI1 silicon version reads and reset acknowledgments, physical clock and power-state restoration, and live peripheral behavior remain unobserved in this audit. No hardware calls were made.

I read the local preflight skill outside the evidence directory for workflow guidance. All release findings came from the supplied evidence and installed inspection tools. The sandbox denied temporary-file attempts by the system patch dry run and tool wrappers. The direct Git executable verified patch correspondence in check mode. No files were written.
PASS (0 BLOCKs)

## Offline findings

- **Transport and FAT.** I hashed the DarwinBoot transport directly from the candidate image. It matches `141921672733add82fb4b47ec1fd1a29a422bca9747543e1dfca7f5380cd12ac` and the release recipe. The unpacked firmware, loader, boot shim, and DTB hashes match the transport receipt. The DarwinBoot loader was replaced, and the other **111 UEFI modules** were preserved byte-for-byte. The Android header passed the recipe checks, and both FAT volumes were labeled `ELISHESP`. Exactly four FAT files changed: `kernel.macho`, `kernel.macho.adt`, `kernel.macho.gpuaddon`, and `unixnu.toml`. The trustcache and Data seed were byte-identical across the two images. I verified the baseline Data seed directly from the Run 17c image.
- **ADT and addon.** Reversing the two `/chosen` edits reproduced the entire baseline ADT byte-for-byte. The candidate prepends `0x86e00000+0x500000` to `darwinboot-memory-outside-kept`, adds `elish-venus-carveout` as `00000000`, and preserves `elish-peripherals = 3`. The embedded DarwinBoot code writes `1` after it verifies the reservation. All 82 baseline addon entries retained their bytes and modes. The 15 additions are under `firmware/venus/` and all use mode `0o644`. They include 13 firmware files, `venus.avc-test` at 29,480 bytes, and `venus.hevc-test` at 24,007 bytes.
- **Boot arguments.** The embedded diagnostic argument string is **981 ASCII bytes**. Its only token changes are the removal of `t970-wifi-ajtrace=1` and the addition of `elish-venus-probe=3`. All ten requested coexistence flags are present, `elish-peripherals` stays in the ADT, and all 57 packed arguments have their declared consumer markers in the linked binaries.
- **Link inputs and ADSP handover.** The 1,006-entry linker filelist is byte-identical. The complete manifests show six archive replacements and one addition, `libElishVenus.a`. Direct archive inspection confined the changed members to `ArmCpu.o`, `T970Adsp.o`, `ElishRpmh.o`, `QcomDwc3Host.o`, `ElishHaptics.o`, `ElishPeripherals.o`, `ElishPenCharger.o`, and `ShengPlatformPower.late.o`. The standalone ADSP and RPMh objects match their archived members. `T970Audio.o` is byte-identical to Run 17c. The linked kernel has one call to `elish_venus_probe_start()`. It requires the SMP2P handover bit and a successful `vote(0, 0)`, which releases `rpmhLock` before returning.
- **Compiler and kernel.** The ADSP object’s DWARF identifies Clang `24.0.0git`. The captured compile command includes `-Werror` and `-mgeneral-regs-only`, and the compile and link captures contain zero warnings or errors. LLVM inspection confirmed ARM64 `EXECUTE`, `NOUNDEFS`, zero undefined symbols, and zero DIT instructions across all file-backed executable segments. All 26 feature exports and all 52 Stage 1 integration symbols were present. I reproduced all five changed fingerprints from the actual kernels. The disassembly preserves instruction mnemonics, relative branch targets, and call targets by symbol. The changed operands track relocated code and data addresses.
- **Stage 1 and provenance.** `stage1.log` and the image-bound report record `PASS (0 blocks)` across 637 checks. The available artifacts matched their recipe pins, receipts, and report hashes. The recipe retains the baseline patch inventory and adds the expected inputs. I checked the packed launchd jobs, Jetsam policy, cache signature, and overlay paths for the reported no-op and shadowing conditions. The captured WSL mount listings and protected before/after attestations agree. Compiler diagnostics and WSL state are supported by the supplied captures.

## Independently computed SHA-256

| Artifact | SHA-256 |
|---|---|
| Run 18b candidate image | `062e2465653d965398538628786c5e215d81e9ce245639909afb5b4ac619b5e9` |
| Run 17c baseline image | `af5d25bd9ab1f906e15e41c0c7f885960bc6c469d1883d960427ddc525fd0be7` |
| Embedded candidate `kernel.macho` | `f79ebfe07033027f88754bafdbcaf9c54d0bafbe696d7b90d7b9b21014ab9ade` |
| `release-recipe.toml` | `dc68739c96aa47d730591c99c8c55af4966a8681e45d936c780dc29889b68350` |
| `venus-init-hook.patch` | `bf91d8c901ec9e67be48d1b7a0247e2ac7c49e43acd81ffdf84a076d768b3482` |
| `mic-wcd938x-fix-v2.patch` | `ef8c0c5476f3bf56b7d95ef15fc741092f0ffd1016afdcefce26c4321694e491` |
| `pogo-xhci-bringup-v5.patch` | `3fc4a17cc8b10d54be0b2e444558619755149a2b7c4bdee7f2fc2d08f288b7a1` |
| `haptics-stylus-bringup-v1.patch` | `cd15c4c60ddc4a579f51b7d499e65a56e67a7826273f64ad87fdb776856abf0b` |
| `source/libElishVenus.a` | `1d9328fe810d2927679bf6d3c9ec3f4ad4ceeae49130773b7fc5e84af5d5ee75` |

## Hardware-only observations

This verdict covers the offline release gates. Actual carveout handoff on the tablet, microphone capture, Pogo HID interrupt delivery, haptics and stylus charging, and three-cycle AVC/HEVC decoding with all four subsystems active remain hardware-only observations for the unified image.
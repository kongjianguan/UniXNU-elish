PASS (0 BLOCKs)

### Independently computed SHA-256

| Artifact | SHA-256 |
|---|---|
| Run 17e candidate image | `adae36d8c525b45b10471dfac55f09ecbbb7e2c4ad291a725236d4d3664d46a0` |
| Run 16 baseline image | `e7dc723cae965c2250b4955e06bcccf1c5ee6dfc0d279e6b8ef6a5840a0bcd2e` |
| Run 17e kernel Mach-O read from the FAT image | `a5cf1bbf960c37728fb06b4b65fe3981ec2548c21e7a96fd3e7c7503590ab1b0` |
| `pogo-xhci-bringup-v5.patch` | `3fc4a17cc8b10d54be0b2e444558619755149a2b7c4bdee7f2fc2d08f288b7a1` |
| `release-recipe.toml` | `7c592c907c517b9281059ee569e40f3e7709596dc20e1c5c9f666159e0a829f2` |

### Offline findings

- **Boot images.** Both embedded volumes are clean FAT32 filesystems labeled `ELISHESP`. Their FAT copies agree, and all allocated clusters are accounted for without cross-links. The sole changed file is `EFI/UniXNU/Payloads/kernel.macho`. The ADT, addon, trustcache, `unixnu.toml`, and persistent Data seed match across the images. The standalone copies and both copies of `board.toml` agree. Every byte of the Android header page outside the 20-byte ID matches. The payloads recompute to `9ea6783f7dace8dd25ac15449d4575d9533c5644` for Run 16 and `09d0a08b5fe3b0fd6ed7b367e7ce3d1cd414a0f2` for Run 17e. Both DarwinBoot transports hash to `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58`. The boot arguments are 981 ASCII bytes, retain all three required settings, and contain zero forbidden flags. `/chosen/elish-peripherals` is `3` in the ADT.

- **USB1 and xHCI.** The patch checks forward against the baseline source and in reverse against the candidate source. The new hardware writes are scoped to the USB1 core and PHY, `USB30_SEC` controls, and the SID `0x20` SMMU entry and selected context bank. The driver installs guarded 4 KiB Stage-1 translation for a 64 KiB-aligned device-visible DMA window. It verifies readback and retains DMA backing if halt or SMMU restoration cannot be verified. The source implements the bounded reset and enumeration sequence, the read-only `PAGESIZE` check, the polled event ring, and `PORTSC` writes that preserve `PP` and leave `PED` clear. Configuration reads stay within 512 bytes and descriptor reads are bounds-checked. The no-data requests use an IN status stage. HID setup configures `0x82`/DCI 5 and `0x83`/DCI 7 with Full-Speed interval encoding, distinct rings and report buffers, bounded event draining, and TRB re-arm. Disconnect disables the slot. Timeout and SMMU-fault paths halt the controller before releasing DMA. The header comments still describe the earlier register-only probe, though the linked caller invokes these entry points from its sleepable keyboard worker.

- **Relink.** The six unchanged archive pairs are byte-identical, including `libElishAudio.a`. Its `T970Audio.o` and the supplied Run 16 microphone patch match their pins. `QcomDwc3Host.o` is the sole changed member of `libUsbCdcAcm.a`. The ordered 1,006-entry file lists and corresponding object hash records match. Those shared object bytes are outside the evidence directory, so their identity is supported by the matching records and Mach-O comparison. The candidate is ARM64 `EXECUTE` with `NOUNDEFS`, zero undefined symbols, zero DIT instructions, and the same 26,487 defined externals, including the required audio, peripheral, RTC, and Pogo exports. Fresh disassembly reproduced all five changed fingerprints and preserved instruction mnemonics and control-flow targets, with changes in linked address operands.

- **Stage 1.** The captured report records 616 passing checks and zero blocks. The recipe diff matches the supplied recipes, retains the inherited patch and script lists, and adds the pinned Run 17e inputs. The image, recipe, kernel, patch, and script hashes agree with the corresponding receipts and logs. Independent checks reproduced the boot argument consumer markers, addon inventory, executable and launchd cache trust hashes, and launchd and plugin overlay checks. The protected before/after records match across all five phases, and the captured mount records consistently show the protected inputs mounted read-only. The historical WSL state and donor-cache bytes are supported by the captured evidence.

### Hardware-only observations

This audit made zero hardware calls. Physical enumeration, keyboard and touchpad report delivery, disconnect and recovery timing, and concurrent USB0, charging, audio, Wi-Fi, and Data behavior remain hardware observations for Run 17e. Two utility probes attempted automatic scratch-file creation and the sandbox denied both. The completed checks used read-only commands and wrote zero files.
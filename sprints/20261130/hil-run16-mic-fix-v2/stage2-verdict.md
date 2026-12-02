PASS (0 BLOCKs)

## Offline findings

- **Boot image.** Both images contain valid `ELISHESP` FAT32 volumes with matching FAT copies and no orphaned or cross-linked clusters. Of the six FAT files, only `EFI/UniXNU/Payloads/kernel.macho` changed. The ADT, GPU/audio/Wi-Fi/launchd addon, trustcache, `unixnu.toml`, and persistent Data seed match Run 13 byte for byte. The standalone `board.toml` also matches. The ADT retains `/chosen/elish-peripherals=3`. The 981-byte ASCII boot arguments retain `t970-audio-mic=1`, `data-persist=2`, and `elish-gui-probe-seconds=300` and omit all forbidden flags.
- **Android transport.** The Android v1 headers match outside the 20-byte ID at `0x240`. Both IDs match independently recomputed payload SHA-1 values. Run 13 is `506c324fe34e66e255569bebd922f868b9a7071c` and Run 16 is `9ea6783f7dace8dd25ac15449d4575d9533c5644`. Both DarwinBoot payloads have SHA-256 `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58`.
- **Microphone patch.** The patch matches the source diff. Source and disassembly both require the target SoundWire bank **and** an empty write FIFO before `swrBankSwitch()` succeeds. The completion interrupt permits early success, and both conditions remain mandatory after ten polls. `micSleep()` processes APR completions and pumps active playback. Step 7 reports SoundWire failures, and step 8 records the DEC0 readback and bus status. The setup path saves at most 35 of 48 register entries. Both capture callers reach teardown after setup failure. Teardown attempts to disable mic bias, asserts codec reset, disables SoundWire, restores saved MMIO state, and releases the clocks and votes. The step 1 diagnostic relies on compiler-inserted initialization of `AprAnswer`. I verified the zero stores in the shipped kernel.
- **Relink.** The two 1,006-entry filelists match byte for byte. The link manifest and both link receipts agree on the six unchanged archive hashes. Within the supplied audio archives, only `T970Audio.o` differs, and each archive member matches its standalone object. Direct Mach-O comparison supports the single-TU scope. Outside that object’s code, the instruction differences follow address relocation and linker relaxation. All five changed fingerprints recompute from the two binaries and preserve instruction sequences, control flow, and referenced targets. The candidate is ARM64 `EXECUTE` with `NOUNDEFS`, zero undefined symbols, zero DIT instructions, and all required audio, peripheral, and RTC exports.
- **Stage 1 and provenance.** The Stage 1 log and report record `PASS (0 blocks)`. The image, recipe, and artifact hashes agree across the supplied receipts and report. The patch and all three recipe-pinned Run 16 scripts match their pins. The recipe retains the baseline patch list, and packed addon inspection confirms the launchd jobs and stock plugin paths remain intact. The captured WSL records agree on protected-tree state and read-only mounts. The 1,006 input objects and six unchanged archives are represented by the recorded manifest and receipts, so their original bytes were outside the independent comparison.

## Independently computed SHA-256

| Artifact | SHA-256 |
|---|---|
| Run 16 candidate image | `e7dc723cae965c2250b4955e06bcccf1c5ee6dfc0d279e6b8ef6a5840a0bcd2e` |
| Run 13 baseline image | `c28e025fb7a89ce465515c85227a4fdae745ff4fca0919edd92a71f2cf9ec2df` |
| Embedded Run 16 kernel Mach-O | `075898417b94781c2a88fe7bde94898c14766fad4719ec05f5bae44e923e2635` |
| `mic-wcd938x-fix-v2.patch` | `ef8c0c5476f3bf56b7d95ef15fc741092f0ffd1016afdcefce26c4321694e491` |
| `release-recipe.toml` | `d438958f53ead0184f2736e21d3f183eba3c64beac61fd74261b899e66fcdaae` |

## Hardware-only observations

Physical reset and SoundWire timing, microphone signal quality, uninterrupted duplex playback, and codec behavior across capture stop and restart remain unverified on hardware.
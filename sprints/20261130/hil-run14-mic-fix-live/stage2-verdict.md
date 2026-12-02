PASS (0 BLOCKs)

### Offline findings

- **Packed image.** I read both FAT32 volumes directly. Each is labeled `ELISHESP` and has six files, with no cross-linked or orphaned clusters. `EFI/UniXNU/Payloads/kernel.macho` is the sole file whose contents changed. The ADT, addon, trustcache, `unixnu.toml`, persistent Data seed, and standalone `board.toml` match Run 13. The Android v1 header is identical apart from the correctly recomputed image ID. DarwinBoot is byte-identical, with SHA-256 `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58`.
- **Boot configuration.** The default XNU entry points to the audited kernel and Data seed. Its 981 ASCII bytes retain `t970-audio-mic=1`, `data-persist=2`, and `elish-gui-probe-seconds=300`. All 57 arguments match `board.toml` and have linked consumer markers. The packed arguments contain no forbidden flags, and `/chosen/elish-peripherals` is `3` in the ADT.
- **Microphone code.** The patch matches the source diff. I checked the GPIO reset sequence, SoundWire masks and bank addresses, codec bias and ADC setup, TX decimator writes, and delay and failure paths. The maximum is 35 saved MMIO addresses for 48 slots, so the guarded overflow panic is unreachable during normal setup. Both capture callers reach teardown after a setup failure. Teardown requests bias-off, asserts codec reset, disables the owned SoundWire master, restores saved registers in reverse order, and releases mappings, clocks, and votes. The shipped kernel zeroes both APR vote reply buffers before either failure path can read them. The new waits service playback completions and pump output on the existing audio worker.
- **Relink scope.** `T970Audio.o` is the only changed member of the two supplied audio archives. The other 12 members match byte for byte, and both standalone audio objects match their archive members. The ordered 1,006-entry filelists are byte-identical. The shared objects and six other replacement archives are supported by the captured digest and read-only mount records. Direct comparison of the linked kernels locates the code growth inside `T970Audio` and accounts for the differences elsewhere through address fixups, linker instruction relaxation, and regenerated metadata.
- **Kernel checks.** LLVM reports ARM64 `EXECUTE`, `NOUNDEFS`, zero undefined symbols, zero DIT instructions, and all 14 required audio, peripheral, and RTC exports. I recomputed all ten function fingerprints. The five changed fingerprints cover the UFS guard caller, Wi-Fi operation 12, launchd mount order, mount preparation, and the read-only union mount. Their instruction operations, branch structure, and resolved targets agree after relocation.
- **Stage 1 and provenance.** The captured run reports `PASS (0 blocks)` across 612 checks. The independently computed hashes agree with the applicable recipe pins, receipts, report, and logs. The patch and all three pinned Run 14 build scripts match, and the recipe retains every Run 13 input. All five WSL before/after pairs are identical and the protected mount records show read-only access. I replayed 111 overlay and launchd policy checks against the packed addon and independently verified 11 CodeDirectory hashes against the trustcache.

### Independently computed SHA-256

- Run 14 candidate image `b50c4e6f8629f1fe59919f964d2d0ae861523f1eb54c4d7a7fd7d7a9ba6a3a7c`
- Run 13 baseline image `c28e025fb7a89ce465515c85227a4fdae745ff4fca0919edd92a71f2cf9ec2df`
- Embedded Run 14 kernel Mach-O `19bf0d0d4179c03de18b008a2ded46a9fe486796b1be5b3cac4b6c2019e95bce`
- `mic-wcd938x-fix.patch` `fa90fa8abca557d59d80698d2fd33654e76898c9c58afd864dcb233b9fe28192`
- `release-recipe.toml` `34de320b598319515d0cbfa82d74a4291458ce604108e1655fcff85a32a91edb`

### Hardware-only observations

Boot success, physical reset and SoundWire enumeration, usable microphone samples, uninterrupted simultaneous playback, and capture restart after sleep or failure remain unverified on hardware.
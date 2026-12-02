PASS (0 BLOCKs)

### Offline findings

- **Transport and FAT.** The embedded DarwinBoot transport SHA-256 is `141921672733add82fb4b47ec1fd1a29a422bca9747543e1dfca7f5380cd12ac`, matching the recipe, pack receipt, and Stage 1 report. The extracted firmware volume, loader, boot shim, and DTB hashes match `images/transport-receipt.json`. The DarwinBoot loader is the sole changed UEFI module. All 111 other modules are byte-identical. Exactly four FAT files changed in diagnostic mode: `kernel.macho`, `kernel.macho.adt`, `kernel.macho.gpuaddon`, and `unixnu.toml`. The trustcache and Data seed are byte-identical across both images and match the supplied loose copies.
- **ADT, GPU addon, and boot arguments.** Reversing the two `/chosen` edits in memory reproduced the baseline ADT byte for byte. The edits prepend `0x86e00000+0x500000` to `darwinboot-memory-outside-kept` and add `elish-venus-carveout` as `00000000`. `elish-peripherals` remains `3`. The loader contains the handoff code that writes `1` after validating the reservation. All 82 baseline addon records are byte-identical, including their compressed bytes. The 15 new `firmware/venus/*` records are mode `0o644` and include 13 firmware files, the 29,480-byte AVC fixture, and the 24,007-byte HEVC fixture. The packed boot arguments match `board.toml` and total 981 ASCII bytes. They replace `t970-wifi-ajtrace=1` with `elish-venus-probe=3`, preserve every requested coexistence flag, and omit `elish-peripherals`.
- **Kernel and link inputs.** The hook patch, source, object relocation, and linked kernel agree. The sole direct call to `elish_venus_probe_start()` follows the SMP2P handover bit and a successful `vote(0, 0)`. The vote routine releases `rpmhLock` before returning, so this path schedules Venus after the ADSP startup and handover votes. The USB archive and both 1,006-entry link filelists are byte-identical. Only `T970Adsp.o` and `ElishRpmh.o` differ within `libElishAudio.a`. `T970Audio.o` is byte-identical and matches the Run 16 pin. The supplied ArmCpu, Venus, ADSP, and RPMh inputs match their recorded hashes. The captured Clang 24 invocation uses `-Werror` and `-mgeneral-regs-only`, and the compile and link diagnostic streams are empty. LLVM independently confirmed ARM64 `EXECUTE`, `NOUNDEFS`, zero undefined symbols, zero DIT instructions, and all required symbols. All five changed function fingerprints reproduced from fresh disassembly. Their instruction sequences and branch destinations agree after accounting for relocated addresses.
- **Stage 1 and provenance.** The report records 635 passing checks and zero blocks. The recipe retains all 112 baseline kernel patch entries in order and adds the Venus hook. Recomputed hashes match the applicable recipe pins, receipts, and report. Packed boot consumer markers, launchd and Jetsam policy, trust membership, and overlay paths passed offline inspection. The captured WSL before-and-after attestations agree and list the protected inputs as read-only. Full build replay and filelist-referenced objects outside the packet remain attested by the supplied records.

### Independently computed SHA-256

| Artifact | SHA-256 |
|---|---|
| Run 18 candidate image | `0a795f750fbc094f0d9c152f2872649b6cbe68b9aacb4d60cee8f4e339cc915a` |
| Run 17c baseline image | `af5d25bd9ab1f906e15e41c0c7f885960bc6c469d1883d960427ddc525fd0be7` |
| Embedded candidate `kernel.macho` | `ddbb9ab44bafb81668cd477ad3c680f4d3a13a58b1a34fe4fa9480259f84300c` |
| `release-recipe.toml` | `02bf3efae99b9ba21cb19540b519138453176fc4e11d45d719ff3e260843f492` |
| `venus-init-hook.patch` | `b934e102468f4a91a96e75098dc1c4ee6e16fba92f4ead20dd506b0b684b174f` |
| `mic-wcd938x-fix-v2.patch` | `ef8c0c5476f3bf56b7d95ef15fc741092f0ffd1016afdcefce26c4321694e491` |
| `pogo-xhci-bringup-v3.patch` | `f3d05ef7d1ed94add70b44b1ae87c97fbc1b6e62ed2dd93c2af88de4901bd6b4` |
| `source/libElishVenus.a` | `985c2fc6024cf5d699a57f9f358a983177da4c23aa3d8c81b71b5748fa84de53` |

### Hardware-only observations

Live carveout ownership and handoff, WCD938x capture, Pogo enumeration and SID `0x20` DMA, Venus AVC and HEVC decode and teardown, and simultaneous operation of the three subsystems remain unobserved on Run 18 in this audit.
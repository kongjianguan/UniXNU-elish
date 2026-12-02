PASS (0 BLOCKs)

## SHA-256

| Artifact | Recomputed SHA-256 |
| --- | --- |
| Run 6g Android image | `feba823ce5f06c2b34a936e10dec6fc4931841371d19b6cb4f86985789b82c79` |
| Run 5b Android image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6g `kernel.macho` | `bf77e56936cf9388f12df58a8b300e8cf97b656cb7c528e3bf0d99c575cebb5a` |
| Run 6g `release-recipe.toml` | `f4846a214b6c96246ac8d0c378e161f581fc6cbea3fc9880d5409d21411299a4` |

All four match the applicable build and pack receipts and the Stage 1 report. The recomputed Run 6f image hash also matches the supplied reference and its receipts. All 536 checks recorded in `images/preflight/report.json` passed. (`images/build-receipt.json`, `images/pack-receipt.json`, `baseline/pack-receipt.json`, `run6f/pack-receipt.json`, `stage1.log:17–18`)

## Source and linked kernel

- The two 320-entry source manifests differ only at `ElishVenusPlatform.cpp`. Both copies hash to their respective entries and match the diff, which is byte-identical to the recipe patch. The worker verifies firmware, allocates metadata, then copies metadata. The respective failure branches at `worker+0x20c`, `+0x224`, and `+0x230` log `refused before hardware access:` followed by `firmware verify`, `metadata allocate`, or `metadata copy`. Each path releases metadata and firmware, frees the probe, and returns before Venus hardware access. The rebuilt object at `0x2b0` and linked worker at `0xfffffff00c0d3fc8` both supply `w2 = 0x30` to `Buffer::allocate`. (`run6f-to-run6g.diff`, `source.sha256:98`, `platform-object.asm`, `linked-worker.asm:114–198`)
- The 8,220-byte allocation uses a 64-bit `1 << 48` limit and the `0xfffffffff000` physical mask. It requires a prepared, contiguous segment with a nonzero, 4 KiB-aligned physical address and sufficient length. The `physical <= limit - size` check bounds the entire buffer. The address is the third argument to `pas()`, which would use `x2` at an out-of-line C++ call. In the linked, inlined `PAS_INIT_IMAGE` sequence, `ldr x21` at `0xfffffff00c0d4680` loads the full address and `mov x3, x21` passes it through `smc #0` at `0xfffffff00c0d46a8`. At the SMC boundary, `x2` holds PAS ID 9. ADSP and SLPI use the same ID/address register order. (`ElishVenusDma.cpp:66–89`, `ElishVenusPlatform.cpp:77–89,278`, `T970Adsp.cpp:193–201,247–257`, `T970Sensors.cpp:147–155,285–295`)
- The linked worker still binds to the boot CPU, calls `thread_block`, and clears the binding on exit. Scoped SPI 174 / INTID 206 handling, RPMh locking, power, APPS SMMU, PAS, HFI, and teardown are preserved. `runProbe`, `onInterrupt`, and `exchange` have identical object instruction words. The other 18 packet objects are byte-identical, and only `ElishVenusPlatform.o` changes among the five archive members. The recorded compile uses `-Werror`, the link uses `-fatal_warnings`, and the build records zero warnings. The prelink log records unchanged executable bytes during prelink. Local LLVM checks found zero DIT instructions in the rebuilt object and delivered Mach-O, and zero undefined kernel symbols. (`object-delta-6f-to-6g.log`, `commands/`, `kernel-build.log:6–12`)

## Packed contracts

- `tools/inspect-packed.py` passed. Reading all three FAT inventories from the images confirmed that only `EFI/UniXNU/Payloads/kernel.macho` changes from Run 6f to Run 6g. The 2,164,428 Android firmware transport bytes are identical. The Android header differences are confined to the boot ID at `0x240–0x253`. Relative to Run 5b, the boot shim and DTB match, and replaying the DarwinBoot replacement preserves 111 FD modules byte-for-byte. The extracted candidate loader retains the watchdog setup, readback, and handoff path. (`images/fat-inventory.json`, `run6f/fat-inventory.json`, `images/transport-receipt.json`, `loader/firmware-report.json`, `loader/DarwinBoot-candidate.efi` at `0x4170`)
- The packed ADT adds the `0x86e00000–0x87300000` Venus range to the kept ranges and initializes `elish-venus-carveout` to zero for the loader’s runtime check. The persistent `PackedRAMDisk` mapping and Data seed match Run 5b. The 56 arguments occupy 963 bytes and consist of the 55 Run 5b arguments plus `elish-venus-probe=1`. All 11 ordered fixups match the board, recipe, packed ADTs, recorded donor bytes, and Stage 1 donor checks. (`images/kernel.macho.adt`, `images/unixnu.toml`, `donor-fixup-bytes.json`, `images/preflight/report.md:389–401`)
- All 79 original addon entries, including 44 SLPI entries, match Run 5b in order, mode, and bytes. The 13 read-only Venus entries match the recipe and firmware verification source. The Metal bundle seal, detached launchd signature, launchd policy, and all 10 CDHashes verified against the preserved trustcache. `ActiveSoftMemoryLimit` and `InactiveHardMemoryLimit` are both `512` in both the J120 `Daemon` and `XPCService` overrides for `com.apple.WebKit.GPU`. (`images/kernel.macho.gpuaddon`, `images/kernel.macho.trustcache`, `images/preflight/report.json`)

## Recipe and fingerprints

The recipe retains Run 6f’s inherited inputs, source pins, order, and policy. The new patch and four ordered scripts hash to their recipe entries and build receipt. All 47 recipe inputs supplied under `inputs/` match their declared hashes. (`release-recipe.toml:1749`, `run6f/release-recipe.toml`, `images/build-receipt.json`)

All ten fingerprint rules and all 12 required kernel symbols match the linked candidate and Stage 1. Five digests are identical. The five changed rules are `ufs_persist_uses_guard`, `wifi_op12_tkip_and_wpa1`, `launchd_mount_order`, `mounts_prepared`, and `union_readonly`. The supplied comparison reproduced the relocation receipt, including 146 references to identical constant or string bytes. Independent branch comparison confirmed the same target symbols and offsets after relocation. (`images/fingerprint-relocations.json`, `images/kernel-fingerprints.json`, `images/preflight/report.md:257–302,405–407`)

## Open hardware observations

Live boot and watchdog handoff, EFI reservation and XNU unmanaged-page readback, metadata allocation and PAS results, INTID 206 delivery for HFI initialization and firmware version replies, and teardown readbacks for PAS, GIC, SMMU, and power remain open.
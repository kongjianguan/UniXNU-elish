PASS (0 BLOCKs)

| Artifact | Recomputed SHA-256 |
|---|---|
| Run 6h image | `2da65ea4a93efaafd332abf928ee62ae25b572006e19f39fc5d4e9f3e2d70eff` |
| Run 5b release image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6h `kernel.macho` | `803aedac3f533e405749d7ec8f12f0382465b76edd9e63dff2e694d076a51b3c` |
| Run 6h `release-recipe.toml` | `1be69108019bee4eb55a60eb623226efa4de8a05a1ddf7688d0b38f17a13aa7c` |

The hashes match the corresponding build and pack receipts and `images/preflight/report.json`. The Run 6g image also matches the supplied reference pin.

### Venus IRQ guard

- The two 320-entry source manifests differ only at `ElishVenusPlatform.cpp`. Both supplied source copies match their manifest hashes and the blob IDs in `run6g-to-run6h.diff`. The source edit matches that diff, which is byte-identical to `inputs/run6h/venus-gic-readback.patch`.
- The guard changes from `(readback & 0xff07) == 0xa001` to `(readback & 0xff06) == 0xa000`. The only newly ignored bit is bit 0, the `GICD_IGROUPR` readback documented as RAZ/WI. The mask still requires bit 1 clear for disabled, bit 2 clear for level-triggered, and bits 8–15 equal to `0xa0`. The router comparison remains a full 64-bit equality check. The bit numbering agrees with `spiAttachUnlocked` in `run5b-to-run6.diff:1961` and the linked readback at `0xfffffff00c043f90–0xfffffff00c044004`.
- Run 6g logged `attach=0 readback=0xa000 router=0 expected=0`, followed by `GIC config`. Its old comparison rejected `0xa000` because it expected `0xa001`. Run 6h accepts that same tuple. Fresh disassembly confirms the mask and router checks in `objects/run6h/ElishVenusPlatform.o` at `0x3fc–0x414` and in the linked worker at `0xfffffff00c0d4114–0xfffffff00c0d412c`. The nonzero attach branch at `0xfffffff00c0d4058` still reports `GIC attach`. The successful branch still reaches power validation, SMMU installation, and `runProbe`. Both paths retain cleanup, including scoped IRQ detach, PAS shutdown when touched, DMA removal, and power restoration. See `run6g/run6g-gic-serial.log` and `source/drivers/ElishVenus/ElishVenusPlatform.cpp:252–402`.

### Build and provenance

- `ElishVenusPlatform.o` was the sole changed object among 19 supplied pairs and the sole changed member of the five-member Venus archive. The compile, link, and prelink records differ only at the expected archive and intermediate output paths. Both builds use the same read-only link inputs, with 1,006 reused XNU objects recorded. The candidate records show Clang 24 with `-Werror` and zero compile or link diagnostics. Fresh LLVM inspection found zero DIT accesses in the object and packed kernel, and zero undefined kernel symbols. See `commands/`, `clang-version.log`, and `kernel-build.log`.
- The recipe and ordered build receipt append one patch and three scripts. All four input hashes match the packet bytes. The preceding patch and script order, source pins, and non-kernel component receipts match Run 6g. All ten protected function fingerprints reproduced from both linked kernels and matched the recipe. See `release-recipe.toml`, `images/build-receipt.json`, and the two `kernel-fingerprints.json` files.

### Packed image and release invariants

- The actual Run 6g and Run 6h Android images carry identical firmware transport bytes. Their headers differ only in the payload-derived image ID, which recomputed correctly. Both FAT volumes contain the same six files. `EFI/UniXNU/Payloads/kernel.macho` is the only changed file, and the raw FAT differences are confined to its data clusters, directory entry, and allocation bookkeeping. See `tools/inspect-packed.py` and both `fat-inventory.json` files.
- Against Run 5b, the shim and DTB match and 111 FD modules are byte-identical. Replaying the DarwinBoot replacement reproduces the candidate FD. Both packed EFI loaders retain the watchdog setup, readback checks, and entry trampoline. The packed ADT adds the kept range `[0x86e00000, 0x87300000)` and a zero-initialized flag that DarwinBoot sets after validating the reservation. The kernel requires that flag before probing. See `loader/firmware-report.json` and `loader/source/DarwinBoot.c:703–738,1173–1175`.
- The packed boot configuration has 56 arguments and occupies 963 bytes. The sole addition over Run 5b is `elish-venus-probe=1`, which the linked parser consumes at `0xfffffff00c0d3e34`. All 11 inherited text fixups match the packed ADT, board ledgers, and offset-specific donor bytes recorded in `donor-fixup-bytes.json` and Stage 1.
- All 79 Run 5b addon entries, including 44 SLPI files, match byte-for-byte. The 13 Venus files match the recipe. The Data seed, Metal bundle seal, trustcache and launchd signature validate against the packed bytes. The launchd jobs have effective J120 entries, and the read-only union preserves visibility of the protected stock plugins. Both the `Daemon` and `XPCService` entries for `com.apple.WebKit.GPU` retain `ActiveSoftMemoryLimit=512` and `InactiveHardMemoryLimit=512`. See `images/preflight/report.json` and the linked mount checks at `0xfffffff00bd8e114–0xfffffff00bd8e130`.

The serial log establishes Run 6g’s observed guard failure. Run 6h’s boot, IRQ delivery, PAS and HFI behavior, teardown, and watchdog behavior remain unverified on the device.
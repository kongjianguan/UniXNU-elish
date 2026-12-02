PASS (0 BLOCKs)

## Offline findings

| Artifact | Independently computed SHA-256 |
|---|---|
| Run 12 candidate Android image | `79e310af18d6126d5a6c619e313064b0f2ce2ef8741f9fd3ed63a1d3f44c9948` |
| Run 10b baseline Android image | `d72345563873f0901abd21ec3cdb2c53492c05620f0511fb86d3728839f497ac` |
| Embedded candidate kernel Mach-O | `7d3f96c1f0f202cb4b016870e09f37e40f2cab575ff10ccdc298f08000f3f5f2` |
| Run 12 release recipe | `4a7e5af1ac8fb1a740446e13efe94ea7b22fd864335ca8c076190e56fc6b024f` |
| DarwinBoot transport, both images | `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58` |
| GPU addon, both images | `d391ad45a8f8300b2f1e51fe5f4b051807fd979ca4ff17ab65e3365ed9dca15b` |
| Trustcache, both images | `0d24bbef49850f6e3d6eff73c90194f84dd541c6ac21b1db2cd25495bb9b693a` |
| Persistent Data seed, both images | `5b220d2a15a1b21a945b00fc2513ed4e01f3386e6b58007457548d8d98298bb6` |

- **Boot images.** The Android v1 header fields match apart from the payload-derived image ID, which recomputes correctly for each image. Both `ELISHESP` FAT32 filesystems passed read-only allocation and file-content checks. All six file hashes match `fat-inventory.json`. The only changed file contents are `EFI/UniXNU/unixnu.toml` and `EFI/UniXNU/Payloads/kernel.macho.adt`. The kernel, addon, and trustcache match byte for byte across both images and their loose copies. The Data seed matches byte for byte across both images and `images/scratch-data.img`, using the packed Run 10b image as the baseline copy.
- **Boot arguments.** The only addition is `t970-audio-mic=1`, appended in both configurations. The actual ASCII lengths are **964 → 981 bytes**, correcting the `959 → 976` figures in the request. Both lengths match the pack receipt, and the candidate is 19 bytes below the 1000-byte cap. `data-persist=2` and `elish-gui-probe-seconds=300` remain present. The argument list contains neither `elish-peripherals` nor any recipe-forbidden flag. The kernel disassembly confirms that the audio code parses `t970-audio-mic` and uses value `1` to enter the capture path.
- **ADT.** `tools/adt-chosen.py`, the raw comparison, `board.toml`, and `evidence/adt-delta.json` agree. Exactly one byte changed at `0x2b14`, taking `/chosen/elish-peripherals` from `00000000` to `01000000`. The kernel checks bit 0 for Stylus/P9418 and bit 1 for Pogo/USB1. Run 12 sets only bit 0. `PackedRAMDisk`, `display-scale=2`, all 11 text fixups, and the memory reservations are byte-identical. `ephemeral-storage` is absent in both trees.
- **Stage 1 and provenance.** `stage1.log` reports `PASS (0 blocks)`, and the JSON contains 606 passing checks. The recipe and configuration diffs match the supplied evidence. The independently computed hashes agree with the recipe pins, receipts, report, and pack log wherever those values are recorded, including both pinned Run 12 scripts. All ordered patch entries were retained. The 82 addon entries match both report inventories, and direct checks of the recipe’s launchd jobs and overlay paths found no no-op keys or shadowed plugins. The seven protected-tree snapshots agree on a clean `wt-b2-persist` at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, a UniXNU diff SHA-256 of `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and an empty staged diff. Those snapshots corroborate the protected-tree state during pack, Stage 1, and final verification.

## Hardware-only observations

No hardware observations were made. Run 12 boot and GUI behavior, microphone capture, Stylus/P9418 operation, Pogo/USB1 inactivity, and Data persistence across reboot remain unverified on hardware.
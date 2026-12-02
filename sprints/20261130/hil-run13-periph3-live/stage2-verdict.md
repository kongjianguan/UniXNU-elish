PASS (0 BLOCKs)

## Offline findings

| Artifact | Independently computed SHA-256 |
|---|---|
| Run 13 candidate Android image | `c28e025fb7a89ce465515c85227a4fdae745ff4fca0919edd92a71f2cf9ec2df` |
| Run 12 baseline Android image | `79e310af18d6126d5a6c619e313064b0f2ce2ef8741f9fd3ed63a1d3f44c9948` |
| Embedded Run 13 kernel Mach-O | `7d3f96c1f0f202cb4b016870e09f37e40f2cab575ff10ccdc298f08000f3f5f2` |
| Run 13 release recipe | `3fdd54e8f3a1006932e357d38c235ba4ce3455135b79bfc9fdf7e8811700d45c` |

- **Android transport and payloads.** The Android v1 transport fields match. The 20-byte content-derived image ID is the sole header difference, and recomputing it from each image matched its stored value. DarwinBoot is byte-identical with SHA-256 `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58`. Both `ELISHESP` FAT32 volumes passed read-only structural checks. All six packed file hashes match `fat-inventory.json`. Only `EFI/UniXNU/Payloads/kernel.macho.adt` changed. The kernel, addon, trustcache, and `unixnu.toml` match their standalone copies byte for byte. The Data seed matches between both packed images and the supplied standalone seed.
- **ADT and board.** The full 17,608-byte ADT differs at exactly offset `0x2b14`, where `/chosen/elish-peripherals` changes from `01000000` to `03000000`. The packed RAM disk mapping, `display-scale=2`, text fixups, and memory reservations are identical. `ephemeral-storage` is absent in both. The board diff changes only the matching setting. The kernel reads the property from `/chosen`, retains bit 0 for stylus and P9418, and uses the newly set bit 1 for Pogo HID and the USB1 xHCI probe.
- **Boot arguments and safety gates.** The identical XNU argument string is 981 ASCII bytes and retains `t970-audio-mic=1`, `data-persist=2`, and `elish-gui-probe-seconds=300`. It contains neither `elish-peripherals` nor any recipe-forbidden flag. The boot-argument consumer checks and the launchd and overlay policy checks reproduced locally. The recipe preserves the ordered patch lists, and the unchanged payloads preserve the baseline launchd, plugin, and storage-policy bytes.
- **Stage 1 and provenance.** `stage1.log` records `PASS (0 blocks)`, and the JSON and Markdown reports agree. The recipe delta, build receipts, pack receipt, and pack log agree with the measured hashes. Both Run 13 scripts match their recipe pins. The supplied protected-tree records show a clean `wt-b2-persist` at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, a UniXNU diff of `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and an empty staged diff. The mount records show both trees mounted read-only. Historical tree state is supported by those records.

## Hardware-only observations

No hardware observations were made. Boot completion, Pogo HID operation, USB1 behavior, stylus and P9418 operation, microphone capture, and Data persistence across reboot remain unverified on-device.
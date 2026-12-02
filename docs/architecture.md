# UniXNU elish architecture

English | [中文](architecture.zh.md)

The port targets iPadOS 17.7.11 (21H461) Darwin on Xiaomi Pad 5 Pro `elish`, with Snapdragon 870 (SM8250). The inspected UniXNU checkout was at `8542980d02b4d2cc5c32ee3542de1760b2562aac` with local changes; its board directory had no Git metadata. See the [source audit](../tasks/unixnu_hw_probe_execve_launchd/DISPLAY_USB_TOUCH_ARCHITECTURE_REPORT.md).

The intended path is UEFI `uefi-elish` and DarwinBoot, `boot_args`, XNU Mach-O `arm_init`, an APFS RAMDisk selected as `md0`, then an EL0 PID 1 at `/sbin/launchd`. The image contains a standalone diagnostic executable at that path. RAMDisk root mounting, trust acceptance and its execution have not been established on hardware. See the [hardware report](../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_HARDWARE_BOOT_REPORT.md).

## Patch ledger

| Artifact or change | Recorded evidence and boundary |
|---|---|
| Six DIT instructions | `kernel_dit_fixed.macho` changes six instructions in `__TEXT_EXEC`; its SHA-256 is `51d29b1180e7bd584eb4ca46a767e28e2c3bae7bf21fa2b3f305c3bbee390e01`. The [full comparison](../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_RESTORE_AND_FULL_AUDIT_REPORT.md) records offsets and replacement bytes. |
| Console entry | At `0xfffffff00bf91ea8`, this DIT-fixed kernel contains `mov w0, #0; ret`. Restoration requires matching the original bytes and kernel hash; see the [incident](postmortem/2026-11-24-console-stub-investigation.md). |
| GUI hook | The GUI build places a branch at `0xfffffff00b9cdd44` in `_initialize_screen`, with code at `0xfffffff00bfd6000`; its source and hashes are recorded in the [build report](../tasks/unixnu_hw_probe_execve_launchd/GUI_BOOT_IMAGE_BUILD_REPORT.md). The DIT-fixed source still has the console stub. |
| Root and trust | The candidate combines an APFS image, an ad hoc signed executable with 4096-byte signature pages, and a version 2 TrustCache module. Their inclusion does not establish successful root mounting or trust acceptance. See the [procedure](cookbook/reproducible_build_and_boot.md). |

The console-restored GUI image has SHA-256 `b65f9f36939b8b5ac2303a242881ec158ba7c808d7b56a61f219ffe2f645a2d9`; its embedded kernel restores the console instructions and retains the DIT changes. The [audit](../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_RESTORE_AND_FULL_AUDIT_REPORT.md) records its build and static checks; hardware execution remains unverified.

The [display](subsystems/display.md), [touch](subsystems/touch.md), and [USB](subsystems/usb.md) references own their hardware boundaries. The [decision record](../.agents/notes/implemented/architecture/2026-11-24-unixnu-elish-port-reproducibility.md) describes evidence preservation.

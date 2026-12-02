# Build and boot the elish RAMDisk candidate

English | [中文](reproducible_build_and_boot.zh.md)

This procedure reproduces the recorded diagnostic candidate. It needs the original inputs and a macOS machine with Apple clang, `ld`, `vtool`, `codesign`, `hdiutil` and `diskutil`. Laptop-Misaka provides Ubuntu 24.04 under WSL, Python 3.12, AArch64 clang, `ld.lld`, `abootimg`, mtools, `fsck.fat` and Windows `fastboot.exe`. The checkout is `/home/misaka/workspace/unixnu-elish-build/UniXNU`; board files are at `/mnt/d/devv/UniXNU-elish`. Record revisions, local modifications and input hashes before building.

1. On macOS, from the task directory, build the diagnostic executable from the previously copied source:

   ```sh
   clang -target arm64-apple-darwin -c .scratch/apfs-sdk/native-user.S -o .scratch/apfs-sdk/native-darwin.o
   ld -arch arm64 -static -e _start -platform_version ios 17.0 17.0 .scratch/apfs-sdk/native-darwin.o -o .scratch/apfs-sdk/native-darwin-linked
   vtool -set-build-version ios 17.0 17.0 -replace -output .scratch/apfs-sdk/launchd.macho .scratch/apfs-sdk/native-darwin-linked
   codesign --force --sign - --pagesize 4096 --identifier org.blu-sharky.native4k-fixture .scratch/apfs-sdk/launchd.macho
   codesign --verify --strict --verbose=4 .scratch/apfs-sdk/launchd.macho
   codesign -dvvv .scratch/apfs-sdk/launchd.macho
   ```

   Record the CDHash. The recorded input yielded `2acb520dcd53095dbbd11cfd7ebe09c717d6f69e`; a changed executable requires its own CDHash. The source is an executable probe, not a full system launchd. See the [fixture report](../../tasks/unixnu_hw_probe_execve_launchd/APFS_MOUNTROOT_AND_STANDALONE_LAUNCHD_REPORT.md).

2. In a fresh task-local working directory on macOS, create and populate the APFS image. Replace `PROBE` with the absolute path of the signed executable and `MOUNT` with an existing empty directory:

   ```sh
   hdiutil create -size 32m -layout NONE -fs APFS -volname UniXNU-Root -type UDTO ramdisk.cdr
   hdiutil attach -readwrite -nobrowse -owners off -mountpoint MOUNT ramdisk.cdr
   mkdir -p MOUNT/sbin
   cp PROBE MOUNT/sbin/launchd
   chmod 0755 MOUNT/sbin/launchd
   codesign --verify --strict --verbose=4 MOUNT/sbin/launchd
   hdiutil detach MOUNT
   cp ramdisk.cdr scratch-data.img
   shasum -a 256 scratch-data.img
   ```

   Reattach read-only and verify the file, permissions and APFS volume as described in the [RAMDisk report](../../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_PREPARATION_AND_USERLAND_VERIFY_REPORT.md). Copy `scratch-data.img` to the board directory on Laptop-Misaka.

3. In WSL, append the recorded CDHash to the input bundle. Substitute the new CDHash when the executable differs:

   ```sh
   cd /home/misaka/workspace/unixnu-elish-build/UniXNU
   python3 scripts/trust-append-module.py out/elish/experiments/node22-userland-launchd-v1/runtime-node22-zlib-exec-v2/esp/EFI/UniXNU/Payloads/kernel.macho.trustcache /mnt/d/devv/UniXNU-elish/kernel.macho.launchd-2acb.trustcache 2acb520dcd53095dbbd11cfd7ebe09c717d6f69e
   ```

   This appends a version 2 module. Verify the input bundle's provenance and the resulting entry; the recorded input was a candidate whose relationship to the hardware image was unconfirmed.

4. The recorded builder checks fixed input hashes and refuses existing outputs. Preserve existing outputs and inspect its paths before executing:

   ```sh
   python3.12 /mnt/d/devv/UniXNU-elish/build_ramdisk_userland.py
   ```

   Inspect the generated `sha256.txt`, `fat-check.txt`, `esp-directory.txt`, and `boot-verification.txt` under `out/elish/experiments/hw-ramdisk-userland-v1`. The image contains `rd=md0`; ADT identity generation is random, so output hashes may differ. The [build report](../../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_BOOT_IMAGE_BUILD_REPORT.md) records the original inputs and checks. For GUI builds, consult the [GUI report](../../tasks/unixnu_hw_probe_execve_launchd/GUI_BOOT_IMAGE_BUILD_REPORT.md) and [console incident](../postmortem/2026-11-24-console-stub-investigation.md).

5. With the device in Fastboot, run the recorded RAM boot command from WSL:

   ```sh
   python3.12 -u /mnt/d/devv/UniXNU-elish/hil_runner.py /mnt/d/devv/UniXNU-elish/uefi-elish-ramdisk-userland.img --timeout 90
   ```

   The runner targets serial `551038f4` and observes Fastboot reconnect, not kernel logs. Preserve its output and image hash. Its prior timeout did not establish root mounting or PID 1 execution; obtain independent runtime evidence for each. See the [hardware report](../../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_HARDWARE_BOOT_REPORT.md).

# 构建并启动 elish RAMDisk 候选镜像

[English](reproducible_build_and_boot.md) | 中文

此流程复现已记录的诊断候选产物。需要原始输入和一台提供 Apple clang、`ld`、`vtool`、`codesign`、`hdiutil` 和 `diskutil` 的 macOS 电脑。Laptop-Misaka 提供 WSL Ubuntu 24.04、Python 3.12、AArch64 clang、`ld.lld`、`abootimg`、mtools、`fsck.fat` 和 Windows `fastboot.exe`。源码目录为 `/home/misaka/workspace/unixnu-elish-build/UniXNU`；板级文件位于 `/mnt/d/devv/UniXNU-elish`。构建前记录版本、本地修改和输入哈希。

1. 在 macOS 的任务目录中，使用此前复制的源码构建诊断程序：

   ```sh
   clang -target arm64-apple-darwin -c .scratch/apfs-sdk/native-user.S -o .scratch/apfs-sdk/native-darwin.o
   ld -arch arm64 -static -e _start -platform_version ios 17.0 17.0 .scratch/apfs-sdk/native-darwin.o -o .scratch/apfs-sdk/native-darwin-linked
   vtool -set-build-version ios 17.0 17.0 -replace -output .scratch/apfs-sdk/launchd.macho .scratch/apfs-sdk/native-darwin-linked
   codesign --force --sign - --pagesize 4096 --identifier org.blu-sharky.native4k-fixture .scratch/apfs-sdk/launchd.macho
   codesign --verify --strict --verbose=4 .scratch/apfs-sdk/launchd.macho
   codesign -dvvv .scratch/apfs-sdk/launchd.macho
   ```

   记录 CDHash。已记录输入生成 `2acb520dcd53095dbbd11cfd7ebe09c717d6f69e`；程序更改后需要使用新的 CDHash。该源码生成可执行探针，完整系统 launchd 需要其他组件。参见[程序报告](../../tasks/unixnu_hw_probe_execve_launchd/APFS_MOUNTROOT_AND_STANDALONE_LAUNCHD_REPORT.md)。

2. 在 macOS 的任务目录中新建工作目录，创建并填充 APFS 映像。将 `PROBE` 替换为已签名程序的绝对路径，将 `MOUNT` 替换为已存在的空目录：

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

   重新以只读方式挂载，并按照 [RAMDisk 报告](../../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_PREPARATION_AND_USERLAND_VERIFY_REPORT.md)核对文件、权限和 APFS 卷。将 `scratch-data.img` 复制到 Laptop-Misaka 的板级目录。

3. 在 WSL 中向输入 bundle 追加已记录的 CDHash。程序更改时，替换为新的 CDHash：

   ```sh
   cd /home/misaka/workspace/unixnu-elish-build/UniXNU
   python3 scripts/trust-append-module.py out/elish/experiments/node22-userland-launchd-v1/runtime-node22-zlib-exec-v2/esp/EFI/UniXNU/Payloads/kernel.macho.trustcache /mnt/d/devv/UniXNU-elish/kernel.macho.launchd-2acb.trustcache 2acb520dcd53095dbbd11cfd7ebe09c717d6f69e
   ```

   命令追加版本 2 模块。核对输入 bundle 的来源和输出条目；已记录的输入属于候选文件，其与硬件镜像的对应关系尚未确认。

4. 已记录的构建器检查固定输入哈希，并在输出已经存在时停止。保留现有输出，并在执行前检查其路径：

   ```sh
   python3.12 /mnt/d/devv/UniXNU-elish/build_ramdisk_userland.py
   ```

   检查 `out/elish/experiments/hw-ramdisk-userland-v1` 下生成的 `sha256.txt`、`fat-check.txt`、`esp-directory.txt` 和 `boot-verification.txt`。镜像包含 `rd=md0`；ADT 身份使用随机值，因此输出哈希可能不同。[构建报告](../../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_BOOT_IMAGE_BUILD_REPORT.md)记录原始输入和检查结果。图形构建参见[图形报告](../../tasks/unixnu_hw_probe_execve_launchd/GUI_BOOT_IMAGE_BUILD_REPORT.md)和[控制台事件](../postmortem/2026-11-24-console-stub-investigation.zh.md)。

5. 设备处于 Fastboot 状态时，在 WSL 执行已记录的内存启动命令：

   ```sh
   python3.12 -u /mnt/d/devv/UniXNU-elish/hil_runner.py /mnt/d/devv/UniXNU-elish/uefi-elish-ramdisk-userland.img --timeout 90
   ```

   运行器使用序列号 `551038f4`，观察 Fastboot 重新连接，未采集内核日志。保留运行器输出和镜像哈希。此前的超时结果不能证实根挂载或 PID 1 执行；各阶段需要独立的运行时证据。参见[硬件报告](../../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_HARDWARE_BOOT_REPORT.md)。

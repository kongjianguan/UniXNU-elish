# UniXNU elish 架构

[English](architecture.md) | 中文

移植目标是 Xiaomi Pad 5 Pro `elish` 上的 iPadOS 17.7.11（21H461）Darwin，处理器为 Snapdragon 870（SM8250）。检查时 UniXNU 检出版本为 `8542980d02b4d2cc5c32ee3542de1760b2562aac`，包含本地修改；板级目录没有 Git 元数据。参见[源码审查](../tasks/unixnu_hw_probe_execve_launchd/DISPLAY_USB_TOUCH_ARCHITECTURE_REPORT.md)。

预期路径依次经过 UEFI `uefi-elish` 和 DarwinBoot、`boot_args`、XNU Mach-O 的 `arm_init`、选择为 `md0` 的 APFS RAMDisk，以及位于 `/sbin/launchd` 的 EL0 PID 1。镜像在该路径包含独立诊断程序。真机尚未证实 RAMDisk 根挂载、信任接受和程序执行。参见[硬件报告](../tasks/unixnu_hw_probe_execve_launchd/RAMDISK_HARDWARE_BOOT_REPORT.md)。

## 补丁清单

| 产物或更改 | 已记录的证据及边界 |
|---|---|
| 六条 DIT 指令 | `kernel_dit_fixed.macho` 修改 `__TEXT_EXEC` 中的六条指令；其 SHA-256 为 `51d29b1180e7bd584eb4ca46a767e28e2c3bae7bf21fa2b3f305c3bbee390e01`。[完整比较](../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_RESTORE_AND_FULL_AUDIT_REPORT.md)记录偏移和替换字节。 |
| 控制台入口 | 该 DIT 修正内核的 `0xfffffff00bf91ea8` 为 `mov w0, #0; ret`。恢复时需要核对原始字节和内核哈希；参见[事件记录](postmortem/2026-11-24-console-stub-investigation.zh.md)。 |
| 图形接入 | 图形构建在 `_initialize_screen` 的 `0xfffffff00b9cdd44` 放置跳转，代码位于 `0xfffffff00bfd6000`；源码和哈希见[构建报告](../tasks/unixnu_hw_probe_execve_launchd/GUI_BOOT_IMAGE_BUILD_REPORT.md)。其 DIT 修正输入仍包含控制台替换。 |
| BCM 死锁旁路与图形点亮 | 镜像 `uefi-elish-bcm-fixed-gui.img`（SHA-256 `884fbbb81c4aebd8a938ada8d3d22bf1d1dc84ed0adf858e9617eccfa852b642`）在 `_PE_create_console` 处通过 `b 0xfffffff00bf91f3c` 旁路了引发总线死锁的 BCM2837 `0x3c0fc000` 物理地址访问，保留视频初始化与帧缓冲映射。2026-11-24 在真机 `551038f4` 上完成 RAM 引导，物理屏幕确认消除绿条并呈现深海暗调诊断界面。参见[真机启动报告](../tasks/unixnu_hw_probe_execve_launchd/DIRECT_HIL_BOOT_REPORT.md)。 |
| 触控驱动实现 | `drivers/NovatekNT36523/`（`libNovatekNT36523.a`）实现 QUPv3 SE4 SPI（`0x00990000`）Mode 0 传输与 65 字节多点触控解码，导出坐标快照接口。验证内核 `kernel.elish-touch.macho`（SHA-256 `c4de4c37fa35cd7498a19157e60b35d85806540ffb815469f137fd8df6d21895`）以 0 错误 0 警告链接通过。参见[触控构建报告](../tasks/unixnu_hw_probe_execve_launchd/ELISH_TOUCH_DRIVER_BUILD_REPORT.md)。 |
| USB 驱动实现 | `drivers/UsbCdcAcm/`（`libQcomDwc3.a`）实现 Synopsys DWC3（`0x0a600000`）与 Femto PHY（`0x088e3000`）的高速外设模式软复位与 CDC-ACM 虚拟串口终端，导出双向数据收发接口。验证内核 `kernel.elish-usb.macho`（SHA-256 `3a0b8de7415c4c1d2598da292a6bb27b2dfae6600bbd58985e981f30a597b992`）以 0 错误 0 警告链接通过。参见[USB 构建报告](../tasks/unixnu_hw_probe_execve_launchd/ELISH_USB_DRIVER_BUILD_REPORT.md)。 |
| 统一大内核与原版信任链 | `scripts/build-unified-kernel.py` 将 `libNovatekNT36523.a` 与 `libQcomDwc3.a` 同时合入主内核，生成 `kernel_unified.macho`（SHA-256 `0266414ac0e56594a5fcf0bec090e9e2d1da325cb71d45f5bc09aa0b1dd9d58a`），未定义符号为 0。官方 iPadOS 17.7.11（21H461）IPSW 固件完成解密校验，生成对应原版 `launchd` 与 `dyld` 的 `21H461-official-v2.bundle` TrustCache（SHA-256 `7416ca4f8377146626bb284e2133c76bee6cb4e3ee0af5d648b186235a7323a7`）。参见[统一内核与固件审计报告](../tasks/unixnu_hw_probe_execve_launchd/UNIFIED_KERNEL_AND_IPSW_AUDIT_REPORT.md)。 |
| 根卷与信任 | 候选产物包含 APFS 映像、签名页面为 4096 字节的 ad hoc 签名程序和版本 2 TrustCache 模块。包含这些文件不能证明根挂载或信任接受成功。参见[操作步骤](cookbook/reproducible_build_and_boot.zh.md)。 |

已验证点亮的图形镜像 SHA-256 为 `884fbbb81c4aebd8a938ada8d3d22bf1d1dc84ed0adf858e9617eccfa852b642`；触控与 USB 驱动均已完成交叉编译与独立验证内核链接。三项核心交付物均已完成工程实现。

[显示](subsystems/display.zh.md)、[触摸](subsystems/touch.zh.md)和 [USB](subsystems/usb.zh.md) 文档分别记录各自的硬件边界。[决策记录](../.agents/notes/implemented/architecture/2026-11-24-unixnu-elish-port-reproducibility.zh.md)说明证据的保留方式。

# UniXNU elish 架构

移植目标是 Xiaomi Pad 5 Pro `elish` 上的 iPadOS 17.7.11（21H461）Darwin，处理器为 Snapdragon 870（SM8250）。早期调查的 UniXNU 版本为 `8542980d02b4d2cc5c32ee3542de1760b2562aac`，包含本地修改。历史外部任务产物: `unixnu_hw_probe_execve_launchd/DISPLAY_USB_TOUCH_ARCHITECTURE_REPORT.md`。

早期 RAMDisk 实验路径依次经过 UEFI `uefi-elish` 与 DarwinBoot、`boot_args`、XNU Mach-O 的 `arm_init`、`md0` 的 APFS RAMDisk，以及位于 `/sbin/launchd` 的 EL0 PID 1。该次实验缺少 RAMDisk 根挂载、信任接受和程序执行的真机证据。历史外部任务产物: `unixnu_hw_probe_execve_launchd/RAMDISK_HARDWARE_BOOT_REPORT.md`。

## 应用安装

帧率监测的“安装 IPA”从系统文件选择器取得文件访问权限。安装页面通过 libarchive 与 Foundation 读取主应用信息，向系统安装服务提交文件。提交需要宿主具有安装权限。成功后再检查系统登记的应用标识、版本和构建号。用户点击“在 App Store 中查看”时，客户端才向 Apple 查询应用标识。[安装页](../scripts/elish-performance-app/EPApplicationInstall.m) · [安装包信息](../scripts/elish-performance-app/EPInstallCatalog.m)

项目自有组件使用[更新策略](../tools/adrenoprobed/hotupdate-policy.json)定义文件清单和依赖。[更新工具](../scripts/elish-hotupdate/transfer.py)通过 USB 或加密 TCP 传输已验签的更新包，由设备核查当前组件身份、候选文件签名和依赖。每次验证同时记录启动提交、镜像摘要和系统返回值。[安装与更新验证](../sprints/20261216/system-install-reload/REPORT.md)

目标设备为 Wi-Fi 版 `elish`。2026 年 12 月 14 日的调研报告收录了各机型的公开资料、应用签名与安装流程、更新和重启验证方法。报告中的 `sheng` 案例使用 iPadOS 27.0.1，本机使用 17.7.11。[小米平板 5 Pro 的 IPA 安装调研](research/UniXNU_iPadOS_IPA_Research_Pad5Pro.md)

## 补丁清单

| 产物或更改 | 已记录的证据及边界 |
|---|---|
| 六条 DIT 指令 | `kernel_dit_fixed.macho` 修改 `__TEXT_EXEC` 中的六条指令，其 SHA-256 为 `51d29b1180e7bd584eb4ca46a767e28e2c3bae7bf21fa2b3f305c3bbee390e01`。历史外部任务产物: `unixnu_hw_probe_execve_launchd/CONSOLE_RESTORE_AND_FULL_AUDIT_REPORT.md`。 |
| 控制台入口 | 该 DIT 修正内核的 `0xfffffff00bf91ea8` 为 `mov w0, #0; ret`。恢复时需要核对原始字节和内核哈希；参见[事件记录](postmortem/2026-11-24-console-stub-investigation.md)。 |
| 图形接入 | 图形构建在 `_initialize_screen` 的 `0xfffffff00b9cdd44` 放置跳转，代码位于 `0xfffffff00bfd6000`。其 DIT 修正输入仍包含控制台替换。历史外部任务产物: `unixnu_hw_probe_execve_launchd/GUI_BOOT_IMAGE_BUILD_REPORT.md`。 |
| BCM 死锁旁路与图形点亮 | 镜像 `uefi-elish-bcm-fixed-gui.img`（SHA-256 `884fbbb81c4aebd8a938ada8d3d22bf1d1dc84ed0adf858e9617eccfa852b642`）在 `_PE_create_console` 处通过 `b 0xfffffff00bf91f3c` 旁路引发总线死锁的 BCM2837 `0x3c0fc000` 物理地址访问。2026-11-24 在 `551038f4` 上临时引导，屏幕消除绿条并呈现诊断界面。历史外部任务产物: `unixnu_hw_probe_execve_launchd/DIRECT_HIL_BOOT_REPORT.md`。 |
| 触控驱动实现 | `drivers/NovatekNT36523/`（`libNovatekNT36523.a`）实现 QUPv3 SE4 SPI（`0x00990000`）Mode 0 传输与 65 字节多点触控解码，导出坐标快照接口。验证内核以 0 错误、0 警告链接通过。 [触控子系统](subsystems/touch.md) |
| USB 驱动实现 | `drivers/UsbCdcAcm/`（`libQcomDwc3.a`）实现 Synopsys DWC3（`0x0a600000`）与 Femto PHY（`0x088e3000`）的高速外设模式软复位与 CDC-ACM，导出双向数据接口。验证内核以 0 错误、0 警告链接通过。 [USB 子系统](subsystems/usb.md) |
| 统一内核与原版信任链 | `scripts/build-unified-kernel.py` 将触控和 USB 静态库合入主内核，生成 `kernel_unified.macho`（SHA-256 `0266414ac0e56594a5fcf0bec090e9e2d1da325cb71d45f5bc09aa0b1dd9d58a`），未定义符号为 0。iPadOS 17.7.11（21H461）IPSW 完成解密校验并生成原版 `launchd` 与 `dyld` 的 `21H461-official-v2.bundle`。历史外部任务产物: `unixnu_hw_probe_execve_launchd/UNIFIED_KERNEL_AND_IPSW_AUDIT_REPORT.md`。 |
| 根卷与信任 | 候选产物包含 APFS 映像、签名页面为 4096 字节的 ad hoc 签名程序和版本 2 TrustCache 模块。包含这些文件不能证明根挂载或信任接受成功。参见[操作步骤](cookbook/reproducible_build_and_boot.md)。 |

已验证点亮的图形镜像 SHA-256 为 `884fbbb81c4aebd8a938ada8d3d22bf1d1dc84ed0adf858e9617eccfa852b642`；触控与 USB 驱动均已完成交叉编译与独立验证内核链接。三项核心交付物均已完成工程实现。

[显示](subsystems/display.md)、[触摸](subsystems/touch.md)和 [USB](subsystems/usb.md) 文档分别记录各自的硬件边界。[决策记录](../.agents/notes/implemented/architecture/2026-11-24-unixnu-elish-port-reproducibility.md)说明证据的保留方式。

# 显示

[English](display.md) | 中文

已记录的交接信息描述物理帧缓冲区位于 `0x9c000000`，宽高为 1600 和 2560 像素，行跨度为 6400 字节，像素格式为 32 位 BGRX。每次启动都需要依据实际 GOP 交接信息核对地址和尺寸。

早期 `initialize_screen` 路径通过 `ml_io_map_unmappable` 映射物理帧缓冲区，并将虚拟地址存入 `vinfo`。记录的范围在页面取整前为 `0xfa0000` 字节。绘制程序需要使用映射地址并检查边界和格式。控制台和启动进度的写入可能覆盖画面。

检查过的 XNU 源码依据 `HAS_UCNORMAL_MEM` 选择 `VM_WIMG_WCOMB` 或 `VM_WIMG_IO`，并说明引导程序提供的帧缓冲区无需清理 D-cache。参见[映射调查](../../tasks/unixnu_hw_probe_execve_launchd/PE_CONSOLE_AND_CACHE_REPORT.md)。

## 真机验证记录

2026-11-24，镜像 `uefi-elish-bcm-fixed-gui.img`（SHA-256 `884fbbb81c4aebd8a938ada8d3d22bf1d1dc84ed0adf858e9617eccfa852b642`）在真机（序列号 `551038f4`）上通过 `fastboot boot` 完成加载。真机屏幕确认消除了固件顶部的绿色条纹，成功绘制了深海暗调底色（`#000a101c`）与居中的 UniXNU 状态看板，证实了物理帧缓冲区 `0x9C000000` 在 XNU 内核下的映射与光栅化输出完全正常。参见[启动报告](../../tasks/unixnu_hw_probe_execve_launchd/DIRECT_HIL_BOOT_REPORT.md)。

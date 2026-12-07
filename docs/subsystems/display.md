# 显示

已记录的交接信息描述物理帧缓冲区位于 `0x9c000000`，宽高为 1600 和 2560 像素，行跨度为 6400 字节，像素格式为 32 位 BGRX。每次启动都需要依据实际 GOP 交接信息核对地址和尺寸。

早期 `initialize_screen` 路径通过 `ml_io_map_unmappable` 映射物理帧缓冲区，并将虚拟地址存入 `vinfo`。记录的范围在页面取整前为 `0xfa0000` 字节。绘制程序需要使用映射地址并检查边界和格式。控制台和启动进度的写入可能覆盖画面。

检查过的 XNU 源码依据 `HAS_UCNORMAL_MEM` 选择 `VM_WIMG_WCOMB` 或 `VM_WIMG_IO`，并说明引导程序提供的帧缓冲区无需清理 D-cache。历史外部任务产物: `unixnu_hw_probe_execve_launchd/PE_CONSOLE_AND_CACHE_REPORT.md`。

## 真机验证记录

2026-11-24，镜像 `uefi-elish-bcm-fixed-gui.img` 通过 `fastboot boot` 在 `551038f4` 上完成加载。真机屏幕去除了顶部绿色条纹，显示 `#000a101c` 底色与 UniXNU 状态看板，证实 XNU 能通过物理地址 `0x9C000000` 的帧缓冲区输出。 [镜像与路径](../architecture.md)

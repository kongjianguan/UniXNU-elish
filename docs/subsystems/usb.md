# USB

板级调查记录 Synopsys DWC3 控制器地址为 `0x0a600000`，Synopsys Femto USB 2 PHY 地址为 `0x088e3000`。

## 驱动实现与构建验证

2026-11-24，驱动源码已在 `drivers/UsbCdcAcm/`（`QcomDwc3.h`、`QcomDwc3.cpp`）完成实现，支持 Femto PHY 配置、QSCRATCH 切换、DWC3 外设模式软复位及 High-Speed 枚举。驱动实现了标准设备/配置描述符、CDC 控制接口与数据接口，并提供 EP0 控制请求状态机与 Bulk IN/OUT 虚拟串口双向数据读写接口（`elish_usb_cdc_start`、`elish_usb_cdc_stop`、`elish_usb_cdc_poll`、`usb_cdc_write`、`usb_cdc_read`）。

在 XNU 交叉工具链（Clang 24，`-Wall -Wextra -Werror`）下完成静态库 `libQcomDwc3.a` 与验证内核 `kernel.elish-usb.macho` 的全量构建与链接，结果为 0 错误、0 警告，未解析符号为 0（`NOUNDEFS`）。历史外部任务产物: `unixnu_hw_probe_execve_launchd/ELISH_USB_DRIVER_BUILD_REPORT.md`。

## 验证与验收要求

- Run 37 在真机读到 USB 2.0 High-Speed 与 512 字节 Bulk 包，CDC 可以执行 `ping`、截图和读取日志。 [Run 37 报告](../../sprints/20261130/hil-run37-usb-cdc-fast/REPORT.md)
- Run 38 验证了 Bulk IN 链式流水线与调试帧完整性，16 MiB 传输达到 17.05 MiB/s。 [Run 38 报告](../../sprints/20261130/hil-run38-usb-ceiling/REPORT.md)
- Run 43d 在连续传送 299,682 字节时记录到零 `[usb-dbg] cmd err` 与零 `[usb-restore]`。物理拔插后仍须验证重新枚举与通信恢复，避免冻结或重启。 [Run 43 报告](../../sprints/20261130/hil-run43-daily-fixes/REPORT.md)

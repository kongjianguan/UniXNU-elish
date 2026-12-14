# 触摸

板级配置记录 Novatek NT36523 连接 Qualcomm QUPv3 SE4 SPI，地址为 `0x00990000`，长度为 `0x4000`，使用片选 0 和 TLMM GPIO 39 中断。

## 手指和触控笔采样率

小米平板 5 Pro 的手指触控采样率为 120 Hz，触控笔采样率为 240 Hz，屏幕最高刷新率为 120 Hz。`551038f4` 的 1691 条真实手指上报中，连续同组触点的中断间隔中位数为 8.334 毫秒。触控笔数值来自产品规格。[小米官方规格](https://www.mi.com/xiaomipad5pro/specs) · [真机测量](../../sprints/20261215/edge-input/REPORT.md)

## 触点编号与事件传递

驱动按控制器原始编号和本次接触的生命周期跟踪手指。持续接触期间沿用同一个 HID 编号。新接触在 1 至 29 之间循环分配，保留编号 11 给笔，避开上一份报告和当前报告仍占用的编号。编号空间能同时容纳两组十指和笔。监测录制中的 `single_path` 记录单指按下及移动时的 HID 编号。`active`、`began` 使用控制器原始编号。

GPIO 中断唤醒触摸工作线程，完成 SPI 读取后通过 IOKit 事件源通知 HID。中断到 HID 的统计覆盖这段路径。自动点击从调试接口进入同一个触点队列，使用屏幕截图和无障碍选中状态核对应用响应。[驱动补丁](../../scripts/wsl/patches/elish-performance.patch) · [触摸与画面复核](../../sprints/20261215/edge-input/verify-interrupt.py)

## 驱动实现与构建验证

2026-11-24，驱动源码已在 `drivers/NovatekNT36523/`（`NovatekNT36523.h`、`NovatekNT36523.cpp`）完成实现，并链接 `QcomGeniSpi` 支持 SPI Mode 0 及 19.2 MHz 传输。驱动完整实现了 `0x02fe00` 的 65 字节触点报告解码，支持最多 10 个触点、接触宽度与压力解析，并提供一致性坐标快照接口 `elishTouchCopyFrame`。

在 XNU 交叉工具链（Clang 24，`-Wall -Wextra -Werror`）下完成静态库 `libNovatekNT36523.a` 与验证内核 `kernel.elish-touch.macho` 的全量构建与链接，结果为 0 错误、0 警告，未解析符号为 0。历史外部任务产物: `unixnu_hw_probe_execve_launchd/ELISH_TOUCH_DRIVER_BUILD_REPORT.md`。

## 报文与坐标格式

触点 `i` 的 `p = 1 + 6*i`，编号为 `point_data[p] >> 3`，状态为 `point_data[p] & 7`。坐标分别为 `(point_data[p+1] << 4) | (point_data[p+3] >> 4)` 和 `(point_data[p+2] << 4) | (point_data[p+3] & 15)`，压力为 `point_data[p+5]`。通过实际控制器报告、面板方向和坐标范围确认解码结果。

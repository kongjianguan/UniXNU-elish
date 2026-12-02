# 触摸

[English](touch.md) | 中文

板级配置记录 Novatek NT36523 连接 Qualcomm QUPv3 SE4 SPI，地址为 `0x00990000`，长度为 `0x4000`，使用片选 0 和 TLMM GPIO 39 中断。

## 驱动实现与构建验证

2026-11-24，驱动源码已在 `drivers/NovatekNT36523/`（`NovatekNT36523.h`、`NovatekNT36523.cpp`）完成实现，并链接 `QcomGeniSpi` 支持 SPI Mode 0 及 19.2 MHz 传输。驱动完整实现了 `0x02fe00` 的 65 字节触点报告解码，支持最多 10 个触点、接触宽度与压力解析，并提供一致性坐标快照接口 `elishTouchCopyFrame`。

在 XNU 交叉工具链（Clang 24，`-Wall -Wextra -Werror`）下完成静态库 `libNovatekNT36523.a` 与验证内核 `kernel.elish-touch.macho` 的全量构建与链接，结果为 0 错误、0 警告，未解析符号为 0。参见[触控驱动构建报告](../../tasks/unixnu_hw_probe_execve_launchd/ELISH_TOUCH_DRIVER_BUILD_REPORT.md)。

## 报文与坐标格式触点 `i` 的 `p = 1 + 6*i`，编号为 `point_data[p] >> 3`，状态为 `point_data[p] & 7`。坐标分别为 `(point_data[p+1] << 4) | (point_data[p+3] >> 4)` 和 `(point_data[p+2] << 4) | (point_data[p+3] & 15)`；压力为 `point_data[p+5]`。这些解码规则需要通过实际控制器报告、面板方向和坐标范围确认。

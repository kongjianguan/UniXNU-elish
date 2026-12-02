# Touch

English | [中文](touch.zh.md)

Board configuration identifies a Novatek NT36523 on Qualcomm QUPv3 SE4 SPI at `0x00990000`, length `0x4000`, chip select 0, with interrupt on TLMM GPIO 39. Power, clocks, reset, firmware and input publication remain unverified; the driver is incomplete. See the [implementation report](../../tasks/unixnu_hw_probe_execve_launchd/NOVATEK_TOUCH_DRIVER_IMPLEMENTATION_REPORT.md).

The requested 65-byte `point_data` layout allows ten contacts. For contact `i`, `p = 1 + 6*i`, ID is `point_data[p] >> 3`, and status is `point_data[p] & 7`. Coordinates are `(point_data[p+1] << 4) | (point_data[p+3] >> 4)` and `(point_data[p+2] << 4) | (point_data[p+3] & 15)`; pressure is `point_data[p+5]`. This is a proposed decoding contract that needs confirmation against actual controller reports, panel orientation and coordinate limits.

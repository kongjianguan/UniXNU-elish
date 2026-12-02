# USB

English | [中文](usb.zh.md)

The board investigation identifies a Synopsys DWC3 controller at `0x0a600000` and a Synopsys Femto USB 2 PHY at `0x088e3000`. Power, clocks, reset, DMA, interrupts and Type-C role must be established for the running kernel. CDC-ACM serial is a target; the inspected checkout did not establish a functioning elish controller driver or CDC gadget. See the [USB audit](../../tasks/unixnu_hw_probe_execve_launchd/USB_DRIVER_STATUS_AND_SCAFFOLD_REPORT.md).

Verification requires device enumeration on a host, descriptor inspection, bidirectional data transfer and reconnect testing, with the image and logs retained.

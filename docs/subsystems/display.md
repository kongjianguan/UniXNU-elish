# Display

English | [中文](display.zh.md)

The recorded handoff describes a physical framebuffer at `0x9c000000`, 1600 by 2560 pixels, 6400 bytes per row, and 32-bit BGRX. The address and geometry must be checked against the actual GOP handoff for each boot.

The early `initialize_screen` path maps the physical framebuffer through `ml_io_map_unmappable` and stores its virtual address in `vinfo`. The observed span is `0xfa0000` bytes before page rounding. A renderer must use the mapped address and validate its bounds and format. Console and boot-progress writes can overwrite its output.

The inspected XNU source selects `VM_WIMG_WCOMB` or `VM_WIMG_IO` depending on `HAS_UCNORMAL_MEM` and states that its bootloader framebuffer needs no D-cache cleaning. Actual cache coherency and scanout on this hardware remain unverified. See the [mapping investigation](../../tasks/unixnu_hw_probe_execve_launchd/PE_CONSOLE_AND_CACHE_REPORT.md).

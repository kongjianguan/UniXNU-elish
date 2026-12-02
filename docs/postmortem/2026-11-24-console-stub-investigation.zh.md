# 控制台入口绕过调查

[English](2026-11-24-console-stub-investigation.md) | 中文

图形绘制程序接入了 `_initialize_screen`，观察到的屏幕仍显示 DarwinBoot 绿色进度条和日志。已记录的硬件尝试没有采集实时调用轨迹，也没有确认设备运行的镜像，因此屏幕现象的运行时原因尚未确定。

对指定 DIT 修正内核的静态检查显示，`_arm_init` 在 `0xfffffff00bfcf144` 调用 `_PE_create_console`；位于 `0xfffffff00bf91ea8` 的被调用函数包含 `mov w0, #0; ret`。较早的离线绕过实验写入这些字节，DIT 构建保留了它们。因此该镜像无法通过这条正常调用路径到达 `_initialize_screen`。绕过实验记录为 `hardware_tested: false`。参见[历史记录](../../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_STUB_HISTORY_AND_SOLUTION_REPORT.md)和[调用路径证据](../../tasks/unixnu_hw_probe_execve_launchd/PE_CONSOLE_AND_CACHE_REPORT.md)。

为每个镜像记录输入哈希、修改地址、原始与替换字节以及输出哈希。设置接入位置前，检查该镜像中从 `_arm_init` 到目标位置的完整调用路径；随后在设备上验证调用和可见画面。正常控制台路径建立[显示参考文档](../subsystems/display.zh.md)所述的帧缓冲区映射和状态。

# Elish TOUCH 离线验证

2026 年 11 月 30 日，在 Laptop-Misaka 的 WSL `/tmp/elish-touch-irq.NQ2ue8z6` 完成最终回放。Run 3 的 304 个跟踪文件全部通过 SHA-256 核验，冻结树为 `304748b1569617c04cca22f109e810385bf8a06f`。补丁通过 `git apply --check --whitespace=error`，应用后生成的差异与交付文件逐字节一致。

补丁 [touch-irq-10finger.patch](touch-irq-10finger.patch) 的 SHA-256 为 `a7013392972a725a58c6cfc189d5b746a25cf40b085f10b5699cc08db030c765`。

## 中断与触点

- `ElishUfs.cpp` 管理 TLMM 南区 GPIO 39（`0x0f527000`）。本地引脚使用上升沿，共享 TLMM 父中断使用高电平触发的 SPI 208，对应 GIC INTID 240。新注册路径核验使能、触发模式、优先级 `0xa0` 和路由 `0`。Run 3 的 GPU 在同一 GIC 上以读回值 `0xa002` 成功收到中断，因此允许 `IGROUPR` 位读为零。父中断已有注册时使用 `armcpu_spi_share`，沿用已注册的电平路由。依据见[原厂 DTS](../../b13-work/source/elish-active.dts#L12003)、[触控挂接](../../b13-work/source/elish-active.dts#L33493)及 [Run 3 串口第 171 行](../hil-run3-gfx-sensors/run-output/usb-live.log#L171)。
- `elish-touch-irq=1` 默认生效，`elish-touch-irq=0` 选择轮询。中断处理函数只确认 GPIO 39 的锁存状态，记录时间和代数并唤醒线程。SPI 仍由原工作线程以 19.2 MHz 读取。中断模式空闲时每 25 ms 检查锁存状态，每 500 ms 保底读一次事件缓冲区。注册或读回失败、锁存未清除、短窗口中断过多或检测到中断失联时，屏蔽 GPIO 39 的摘要上报并恢复约 2 ms 的 GPIO 轮询。GPIO 映射失败时每 8 ms 直接读取事件缓冲区。
- 系统睡眠通知先屏蔽本地中断，再排队释放触点。唤醒后复核固件状态，重配 GPIO 并读取一帧。连续读错满 100 ms 时释放活跃触点，固件复位信号同样触发释放。原有固件重启最多三次，注册过的中断回调及映射保持有效。
- `TouchState` 用 32 帧固定容量队列保留输入顺序。生产线程入队后唤醒 HID 工作循环，`handleReport()` 在工作循环内同步执行。消费端每轮最多处理八帧。队列溢出记录计数并要求重新同步，成功提交全抬起后再应用控制器当前状态。
- 控制器 ID 消失时生成抬起事件。同一 ID 从移动状态 `0x02` 返回进入状态 `0x01` 时，分配新的 HID ID。已接受的触点继续使用原 HID ID，笔保留 `11`，手指使用 `1–30` 中的其余编号。换组超出单份报告的十条记录时，第一份报告发送旧触点抬起与保留触点，第二份发送新的完整触点集合。第二份提交失败时保留已确认的抬起结果，以原顺序重试第二份。
- `[touch-latency]` 从 ISR 的 `mach_absolute_time()` 统计到该帧最后一次成功的 `handleReport()`。八个桶的上界为 `125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 µs` 和超出范围。日志还记录最大值、IRQ 代数缺口、读错误、回退原因、队列溢出和 HID 错误。轮询读、代数积压和读取期间出现新中断的帧没有确定的 IRQ 时间归属。独立诊断线程每五秒最多输出一行，最多 64 行。

## WSL Clang 24

编译使用 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`，目标为 iOS 17 ARM64 Mach-O。四个对象按 Run 3 `IOPlatformExpert.cpo.json` 与原驱动编译助手重建参数，`NativeHidInput.o` 采用 Run 3 保存的专用命令。HID 命令的 `-Wno-error=missing-designated-field-initializers` 改用触屏和 UFS 构建已使用的 `-Wno-missing-designated-field-initializers`，用于 XNU 头文件及分配宏的初始化器诊断。其余警告继续受 `-Werror` 约束。

| 受影响对象 | 错误 | 警告 | SHA-256 |
| --- | ---: | ---: | --- |
| `ElishUfs.o` | 0 | 0 | `b191bff776d459529b50f963bbba9811296761d3e3ef277d687516c5e3417dba` |
| `NovatekNT36523.o` | 0 | 0 | `e8ab10d1df06758c6353e5cfde4a791b9ddbd8ed07da3474d10a91a99b7a7813` |
| `ElishTouchBridge.o` | 0 | 0 | `4f5f166a9317f52f6a08a32ec6b5a2f010c054f28f443b8e3795f369acb2dcad` |
| `TouchState.o` | 0 | 0 | `f8ff13250e934d13d074b2915077f6ac703b2156f101b309d13d263b67cfe052` |
| `NativeHidInput.o` | 0 | 0 | `4f0f455f6e3b3953de7cb99e7771a20dbf7eef12f88341d1c0612a12687193db` |

五份 Clang 输出都是空文件。各对象通过 ARM64 Mach-O 文件头和无 DIT 指令检查。源码、应用补丁后的源码和编译依赖副本在编译前均设为只读。编译命令、依赖清单和产物均使用 WSL `/tmp` 中的独立目录。`wt-b2-persist` 与 `UniXNU` 的 HEAD、暂存区差异、未暂存差异和状态在回放前后逐字节一致。

- [回放日志](evidence/replay.log) · [304 项文件校验](evidence/frozen-verification.log) · [对象与配方指纹](evidence/objects/objects.json) · [交付文件校验清单](SHA256SUMS)
- [受保护工作树回放前记录](evidence/protected-before.txt) · [回放后记录](evidence/protected-after.txt)
- [回放脚本](evidence/replay.sh) · [编译脚本](evidence/replay.py)。将脚本、`evidence/source.sha256` 和补丁放入一个新建的 WSL `/tmp` 目录，从该目录运行 `bash replay.sh /home/misaka/workspace/unixnu-elish-build`。`evidence/objects/` 收录每个对象、完整 Clang 参数、依赖清单、诊断输出和符号表。

## 验收范围

本轮验证覆盖补丁重放和对象编译。整核链接、GPIO 39 实际中断、睡眠恢复、UIKit 十指换组和 IRQ 到 HID 的实测分位数待验收。Run 3 尚未包含 `PMERGE` 的 Elish 手写笔采集，补丁中的笔编号保留可供该节点合并使用。

当前固件报告没有已确认的帧号。相同内容的连续读取按同一帧处理。如果触点抬起时的报告丢失，且之后对应的控制器 ID 与状态均相同，输入数据无法区分新旧触点。已归档的约 120 Hz 采集记录属于旧版本，240 Hz 仍须原厂固件模式与硬件实测支持。平板及 Fastboot 操作次数均为零。

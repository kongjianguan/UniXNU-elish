# Run 9 外设与麦克风集成预检报告

2026 年 11 月 30 日 · 基线源码：WSL `build/sprint-hil-07b/review-input-final/source`

## 1. 待检补丁输入与 SHA-256

| 序号 | 补丁路径 | SHA-256 | 基线假设 |
| --- | --- | --- | --- |
| 1 | `mic-capture-impl/mic-capture.patch` | `2437f85ba269f52fc548daab64a569154c3ac70a47a8e6f5baba34e7b962a6e2` | `wt-b2-persist` Audio ABI v3（Run 7b 已升级至 ABI v4） |
| 2 | `dag-next-venus-periph/peripherals-merge.patch` | `e9a500000f575bb26b37d23d1a19bf7dfaeef76a96bc2270d4a6ffd284656acf` | Run 3 触控单帧轮询架构（Run 7b 已升级至 `touch-irq-10finger` 队列架构） |
| 3 | `usb1-xhci-pnub/usb1-xhci-pnub.patch` | `d9a78410262a25254aa8d6d1f4eea282286260ef04643a7fbad33002e31d79e2` | 依赖补丁 2 新增的 `QcomDwc3Host.{cpp,h}` 与 `ElishPogo.cpp` |

## 2. `git apply --check` 逐一叠加结果与精确冲突清单

在 WSL `/tmp` 只读副本上基于 Run 7b 已审查源码逐一测试：

### 2.1 补丁 1：`mic-capture-impl/mic-capture.patch`（存在真实 ABI v3 vs v4 逻辑冲突，禁止机械重基）

- **干净文件（3/7）**：
  - `package/T970Apr.c`（PASS，Hunk #2/+6 行、Hunk #3/+6 行偏移）
  - `package/T970Apr.h`（PASS，0 偏移）
  - `package/T970MicBoard.inc`（PASS，新增文件）
- **冲突文件（4/7，共 19 个拒绝 hunk）**：

| 文件 | 拒绝 Hunk 原行号 | 冲突根因 |
| --- | --- | --- |
| `package/T970AudioAbi.h` | `5`, `48`（2 hunks） | Run 7b 已合入 `audio-lowlatency` / `rc7b-touch-audio-sleep-loc`，将 `T970_AUDIO_VERSION` 升至 `4u`，并在 `T970AudioControl` 新增 `out_generation`、`T970AudioPeriod` 周期描述符/覆盖位图及 `T970AudioLatency` 直方图；补丁 1 仍基于 ABI `3u`。 |
| `package/T970Audio.cpp` | `664`, `672`, `906`, `1391`, `1413`, `1438`, `1498`, `1528`, `1650`（9 hunks） | Run 7b 的异步功放/APR 路径、低延迟 240-frame 周期提交、`setupShared()` 与 `t970_audio_request()` 已按 ABI v4 重构。 |
| `package/T970AudioService.cpp` | `94`, `117`（2 hunks） | `T970AudioUserClient` 的 `initWithTask` / `clientClose` / `clientMemoryForType` 已随 ABI v4 更新。 |
| `hal/T970AudioPlugIn.c` | `43`, `66`, `125`, `312`, `637`, `751`（6 hunks） | HAL 映射检查、`latencyFrames()`、`DoIOOperation` 写入与延迟统计已按 ABI v4 重构。 |

**结论**：补丁 1 属于 **Audio ABI v3 与 Run 7b Audio ABI v4 的语义/接口冲突**，非轻微上下文偏移，故本轮不产出机械重基补丁；后续 Run 9 需将 `mic-capture` 的输入环（`T970AudioMemoryInput`、`in_channels`、`T970MicBoard.inc` 及 `t970-audio-mic=1` 门控）正式移植到 ABI v4 上。

### 2.2 补丁 2：`dag-next-venus-periph/peripherals-merge.patch`（22/27 干净，3 文件上下文偏移，2 文件与 `touch-irq-10finger` 架构交汇冲突）

- **直接干净文件（22/27）**：`board.toml`、`drivers/NovatekNT36523/ElishStylus.{cpp,h}`、`drivers/QcomDwc3Host/QcomDwc3Host.{cpp,h}`、`package/ButtonProbe.cpp`、`package/ButtonsCore.h`、`package/ElishPenCharger.{cpp,h}`、`package/ElishPeripherals.{cpp,h}`、`package/ElishPogo.{cpp,h}`、`package/ElishPowerI2c.{cpp,h}`、`package/HidInputProbe.cpp`（Hunk #2/+8 行偏移）、`package/ShengPlatformPower.cpp`、`scripts/build-elish-power-ux.py`、`scripts/build-elish-touch.py`、`scripts/build-elish-usb.py`、`scripts/verify-b2-persist.py`、`tests/elish_peripherals_test.cpp`。
- **冲突文件（5/27，共 23 个拒绝 hunk）**：

| 文件 | 拒绝 Hunk 原行号 | 冲突分类与根因 |
| --- | --- | --- |
| `drivers/ElishUfs/ElishUfs.cpp` | `23`（1 hunk） | **轻微上下文偏移（无逻辑冲突）**：Run 7b 在 `#include "PersistOverlay.h"` 后新增了 `#include "../NovatekNT36523/NovatekNT36523.h"`，仅影响 3 行外设头文件插入位置。 |
| `drivers/NovatekNT36523/NovatekNT36523.h` | `35`, `44`（2 hunks） | **轻微上下文偏移（无逻辑冲突）**：Run 7b `touch-irq-10finger` 修改了 `elishTouchRefresh(uint32_t, uint64_t)` 签名并新增队列 API，与补丁 2 追加的 `elishTouchSetPenSuppressed` / `native_pen_set_sink` / `elishTouch*Pen` 声明互不重叠。 |
| `drivers/NovatekNT36523/TouchState.cpp` | `7`, `19`（2 hunks） | **轻微上下文偏移（无逻辑冲突）**：Run 7b 已重构为 32 槽位 `gQueueLock` 队列，与补丁 2 新增的独立 `gPenLock` / `native_pen_set_sink` / `elishTouch*Pen` 状态正交。 |
| `drivers/NovatekNT36523/NovatekNT36523.cpp` | `76`, `672`, `743`, `952`, `970`, `1007`, `1014`（7 hunks） | **真实架构交汇冲突**：Run 7b 的 `touch-irq-10finger` 已将 `elishTouchRefresh(uint32_t irqGeneration, uint64_t irqTime)` 与 `decodeReport` 改为中断代数/时间戳入队模型；补丁 2 试图删除 `decodeReport` 改调 `elish_stylus::decodeFingerReport` 并在旧签名中叠加手写笔报告读取。 |
| `drivers/ShengHidInput/NativeHidInput.cpp` | `2`, `140`, `153`, `299`, `372`, `403`, `412`, `525`, `538`, `840`, `854`（11 hunks） | **真实架构交汇冲突**：Run 7b 已将 `NativeHidInput` 升级为 `IOInterruptEventSource` + `elishTouchTakeFrame` 动态 HID 触点 ID 10 指队列（含 `kPenContact = kElishPenContact`）；补丁 2 仍基于旧 `native_touch_seq` 轮询路径修改触控与 `penMergedSend`。 |

### 2.3 补丁 3：`usb1-xhci-pnub/usb1-xhci-pnub.patch`（叠加在补丁 2 之上 100% 干净）

- 单独作用于 Run 7b 源码时：3 个目标文件均报 `No such file or directory`（`drivers/QcomDwc3Host/QcomDwc3Host.cpp`、`drivers/QcomDwc3Host/QcomDwc3Host.h`、`package/ElishPogo.cpp`，均由补丁 2 引入）。
- 叠加在补丁 2 之上时：`git apply --check` **3/3 文件 0 冲突、0 偏移完全通过**。

## 3. WSL Clang 24 隔离编译验证（非架构冲突对象）

由于补丁 1（ABI v3 vs v4）和补丁 2 的 2 个触控文件（`NovatekNT36523.cpp`、`NativeHidInput.cpp`）存在真实架构/语义冲突，按要求不盲目强行重基整体补丁；同时在 WSL `/tmp` 中对全部 **12 个无逻辑冲突的受影响对象**（含补丁 2+3 叠加后的 USB1/Pogo/P9418/外设核心、3 个纯上下文合并文件以及补丁 1 的 `T970Apr.c`）使用真实板级 Clang 24 配方验证编译：

- 编译器：`clang version 24.0.0git`（`58c46bae21181fb4240cf964461bea738d96d50e`）
- 校验标准：0 错误、0 警告（含 `-Werror`）、ARM64 Mach-O 目标格式、无 `DIT` 指令

| 对象文件 | 来源补丁 | 诊断输出 | ARM64 Mach-O 字节数 | SHA-256 |
| --- | --- | --- | ---: | --- |
| `drivers/QcomDwc3Host/QcomDwc3Host.cpp` | Patch 2 + Patch 3 | 0 err / 0 warn | 127,800 | `accc48471113023ad685098adb7191b8830a1579cc51b12e1d924cd94f3d9deb` |
| `package/ElishPogo.cpp` | Patch 2 + Patch 3 | 0 err / 0 warn | 206,528 | `96b1bd7f98aad6cad65fcb98ddfc22ac51016877f51caaa7be7b5b095000fdbb` |
| `package/ElishPeripherals.cpp` | Patch 2 | 0 err / 0 warn | 55,952 | `c322ac7c4f8c344cd8cd06a7427cd72a7d20e64e0ed6208c95491e4a75e5589b` |
| `package/ElishPenCharger.cpp` | Patch 2 | 0 err / 0 warn | 102,296 | `4ee35137648a8eb7df744b4f9b5ab0e6acd69d7028d99fc68957d284bcc92bf6` |
| `package/ElishPowerI2c.cpp` | Patch 2 | 0 err / 0 warn | 95,808 | `4ddf96e2d92ec12c4f79a0f6cd3c65e6fad44f52a494a047036626a95a3b3ac2` |
| `package/ButtonProbe.cpp` | Patch 2 | 0 err / 0 warn | 203,016 | `5252a6c7bcbb2be754a68f2cfe729d8b23c48431b7422272e94c54de17ee2332` |
| `package/HidInputProbe.cpp` | Patch 2 | 0 err / 0 warn | 184,792 | `47dd5e3a923e5f65423a1d900446645ea27a531800f6d049d56aa2b0b76d1a6a` |
| `package/ShengPlatformPower.cpp` | Patch 2 | 0 err / 0 warn | 260,488 | `d6cf44dc2c57ce1a3fd0377296e9905661f04b9176b0fd11e1da1a5885032795` |
| `drivers/NovatekNT36523/ElishStylus.cpp` | Patch 2 | 0 err / 0 warn | 18,744 | `ec5a01d49d9b21240a1a0a20eeda16b2103126500582dc9ad5a3666cbe968fb5` |
| `drivers/NovatekNT36523/TouchState.cpp` | Patch 2（Run 7b 上下文合入） | 0 err / 0 warn | 40,904 | `81dc79c0897cd1c52d0e7f152ee4c1c481fdb1baa98a6411ce854e2a8e9f159b` |
| `drivers/ElishUfs/ElishUfs.cpp` | Patch 2（Run 7b 上下文合入） | 0 err / 0 warn | 594,208 | `516cc3482fd6d7acd6f3620865c0c7e6684a0b7ef763791dc13845276714a9d6` |
| `package/T970Apr.c` | Patch 1（Run 7b 干净合入） | 0 err / 0 warn | 111,192 | `bab4e823f7ddcef5d310a70a9d91f7b6f0ba40e07b96e5e256b4a12e6b18f00c` |

## 4. Run 9 集成前移建议

1. **优先项 A（手写笔 + 10 指 IRQ 触控融合）**：在 `NovatekNT36523.cpp` 保留 Run 7b 的 `elishTouchRefresh(irqGeneration, irqTime)` 与队列逻辑，仅在 `gPenEnabled` 时扩展 SPI 读长并调用 `elish_stylus::parsePenPacket`；在 `NativeHidInput.cpp` 保留 `elishTouchTakeFrame` 10 指队列与动态 ID 分配，仅叠加 Pogo 键盘/消费键 sink 与 `elish_stylus::putStylus`。
2. **优先项 B（麦克风采集 ABI v4 迁移）**：保留 `T970Apr.{c,h}` 与 `T970MicBoard.inc`（已与 Run 7b 干净兼容），将 `T970AudioAbi.h` / `T970Audio.cpp` / `T970AudioService.cpp` / `hal/T970AudioPlugIn.c` 的录音环路直接适配到 `T970_AUDIO_VERSION 4u`。
3. **USB1 xHCI + Pogo（Patch 2 非触控部分 + Patch 3）**：已确认在 Run 7b 基线上零冲突通过 Clang 24 编译，可直接进入 Run 9 集成。

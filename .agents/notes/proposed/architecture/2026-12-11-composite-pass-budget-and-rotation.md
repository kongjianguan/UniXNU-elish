# Agent Note: 合成帧的 pass 预算与消除逐帧旋转

Status: proposed

## 问题

`backboardd` 每显示帧占 52 ms GPU 时间（`[gpu-perf]` 按 pid 分账，游戏本体 8 ms），GPU 忙时 97%，预算与分配拒绝为 0。52 ms 相当于 4.1 Mpx BGRA8（16.4 MB）在 18 GB/s 上往返约 29 次，而单次往返约 1.82 ms。因此需要先判定 52 ms 由「pass 数 × 整屏往返」构成，还是由每 pass 的固定开销构成，再决定合并 pass、取消中间 pass 的落 DRAM，或者降低每 pass 固定开销。

同时存在一个待验证的前提：120 fps 需要这一帧完全不经过合成、由 DPU 直接扫描应用图层，而当前实现里该路径被「图层方向与扫描方向相差 90°」挡住。

## 提案

1. 用已有计数器取一次同快照读数，不改代码：内核行的 PS（`nmb_device_pass_counts()`：`ins` 实例数、`inl` 内联拆分、`bar`/`tile`/`ml`/`pend` 四项拆分原因）、S（commits）、R（Metal pass 数），并列 `METAL2VULKAN_ENCODER_TIMES` 的每 encoder 毫秒与 Turnip `PassRec.gpuBegin/gpuEnd`。以同一窗口的显示帧数相除，得到每帧 `N_vk`、`N_metal`、拆分倍率与每 pass 毫秒。启动参数 `diag=1` 打开这条通道（`NativeAdrenoMetalPlugin.mm` 在 `SHENG_DIAG` 下设置 `METAL2VULKAN_ENCODER_TIMES=8ms` 并起 telemetry 线程）。
2. 依据读数决定下一步：若每 pass 毫秒接近整屏往返的带宽下限，合并 pass 与取消中间 pass 的 store 是主线；若每 pass 固定开销占主导，先砍 descriptor 重建与每 pass 同步。
3. 中间 pass 的 `storeAction` 改为 don't-care、下一个 pass 用 `Load`，整帧只有最终写回必须 store；附件保持 8 位，不引入 16F 中间层，分辨率与 4x MSAA 不变（LRZ fast-clear 512 B 上限下 2560×1600 @4x 已用 500 B）。
4. 旋转问题按「先定性再改」处理，见风险一节。
5. 合成面像素格式以实测为准，不按代码注释推断。`fmt a/b/c` 三元组是交换被接受为 BGRA / 压缩 BGRA / half-float 的**计数**，`fmt 4782/0/0` 只说明四十七百多次交换全部按 8 位被接收，不是格式码。整树 835 个三元组里压缩面与 half-float 的接受计数最大值都是 0，因此「合成面是 16F、改成 8 位可省带宽」目前是未证实假设，禁止实施。重新立项的条件是上机日志里直接读到合成面的 Metal 像素格式为 16F。

## 考虑过的替代方案

- 低分辨率合成（整帧按 1/4 面积合成后一次放大）：能直接验证「每 pass 整屏往返」模型，但当前架构里显示模式固定为 `LCD 1600 x 2560 @120Hz internal_panel (fixed)`（`display-info`），DPU 直接扫描合成面，改成半尺寸需要同时改上报给用户态的模式与 DPU 缩放器通路，工作量远超一次启动参数，且缩放不是最终方案。per-encoder 毫秒已经能在全分辨率下判定同一模型，先用它。
- 用 GMEM 承载整帧附件：A650 的 GMEM 只有 1 MB，2560×1600@4x 颜色附件 65.5 MB，三组实测无差异，已放弃。
- 把合成面从 16F 换成 8 位附件：证据不支持（见提案第 5 条），降级为未证实假设，不实施。防回退基线与格式实测各一次启动完成，不改代码。
- 保留旋转、让 DPU 在扫描时旋转：SM8250 的 rotator 挂在 writeback 通路，扫描输出不能旋转，走 writeback 需要多一次整屏写回。

## 已测读数（2026-12-12 00:06 引导，`edb25-q4-debug-hil.img`）

- 合成面像素格式：pass descriptor 读出的全屏颜色附件 `MTLPixelFormat` 为 80（`BGRA8Unorm`），一帧内 103 个 pass 全部 `memoryless`；`[c3-display]` 同窗口 `fmt 1492/0/0`、`direct 1491`、`prepare 312915`、无 GPU/CPU 拷贝、120 Hz。16F 未出现。
- 呈现开销：`[gpu-perf]` 末行 `59=2713ms/52`（`backboardd` 52.2 ms/帧）、`312=413ms/52`（游戏进程 7.9 ms/帧），窗口 3.26 s 内 GPU 忙时占约 84%。
- 桌面空闲窗口（49 commits / 41 s，1.19 commit/s）：passes/commit 均值 2.1、最大 12，每 pass CPU 建 pass 用时 41.2 µs，桥侧累计 `ins=12 inl=27 ml=26 pend=1 bar=0 tile=0`。
- 游戏窗口的 pass 计数缺失：`backboardd` 在游戏启动时重启，日志文件被新进程截断，随后设备掉出 USB 总线。

## 验收标准

- 同一次启动、同一时刻取到每帧 `N_vk`、`bar`/`tile`/`ml`/`pend` 占比与每 encoder 毫秒，三者来自同一快照表。
- 改动后 `[gpu-perf]` 的 `backboardd` 每帧毫秒下降，同时 `fmt`/`direct` 呈现链读数不回退，画面无可见变化（毛玻璃、透明、动效、HDR 保持）。
- 旋转相关改动必须给出扫描链读数（模式、方向、DPU 窗口 stride）与一帧截图的对照。
- 格式实测：同一启动里读到 `fmt` 三元组（防回退基线）与合成面的 Metal 像素格式（`native-metal: texture-log ... fmt <n>`，由 `NativeAdrenoMetal.bundle` 在 `/private/var/ngpu/debug/texture-log` 存在时记录，经 `oslog-query` 读取）。现有显示层启动参数只有 `fb-diff`、`fb-half`、`dpu-scanout`、`vsync-fixed`、`dot-pitch`、`early-retire`，不存在 `fb-bgra`。

## 风险

- `diag=1` 会打开前端帧 trace（上限 64 MiB）与 Turnip pass 戳记，CPU 侧有额外开销，绝对毫秒会偏高；pass 计数与拆分占比不受影响，比较必须同口径。
- 合成面像素格式实测（2026-12-11 23:41 引导，`edb25-q2-diag-debug-hil.img`）：前端从 pass descriptor 读出全屏颜色附件的 `MTLPixelFormat` 为 80，即 `BGRA8Unorm`，`memoryless` 为真；同窗口 `[c3-display] fmt 0/0/0` 说明该次引导没有发生呈现交换，因此这条读数只用于格式判定，不作为合成带宽证据。XR10 结论维持：没有读到 16F，不实施。
- 当前显示链上未见逐帧旋转的证据：`video.v_rotate` 必须为 0 才会被 legacy display probe 接受（`LegacyDisplayProbe.cpp`），模式是 1600×2560 竖屏，DPU 窗口 stride 6400 即 1600 像素宽，说明合成面与扫描面同向。若确实存在 90°，它位于合成器内部（逐图层变换或一次旋转拷贝），需要先在 `NativeBridgeMetalFrontend` 的 pass 记录里定位，再谈消除；把旋转当作既定前提会在没有证据时改错层。

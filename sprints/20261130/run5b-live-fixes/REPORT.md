# Run 5b 横屏与背光故障

实测输入为 iPadOS 17.7.11（21H461）Run 5b 的第二次交互串口记录，341,556 字节，SHA-256 为 `0a0a8f1fdb1b910ba22273c264e1b97f5f1ee3392e448a9867a5bd40bcc395ca`。源码基线为该镜像的 `sprint-hil-05b/candidate/overlay` 和构建时选择的 GOP 模块。WSL 对原始源码清单和 GOP 文件分别校验 SHA-256。 [串口原件](../hil-run5b-full/run-output-interactive-2/usb-live.log) · [Run 5b 构建收据](../hil-run5b-full/review-input/images/build-receipt.json) · [源码清单](../hil-run5b-full/review-input/source.sha256)

## A　横屏画面冻结

| 串口行号 | 姿态或探针时间 | 接受 / 拒绝 / 退役 | 直扫 | GPU fence 已提交 / 完成 |
| --- | --- | --- | --- | --- |
| 1733–1735 | `t=72` | 100 / 0 / 100 | 98 | 799 / 799 |
| 1770 | 横屏向右 `0x10` | | | |
| 1801–1803 | `t=75` | 157 / 0 / 157 | 155 | 809 / 809 |
| 1838–1840 | `t=78` | 308 / 0 / 308 | 306 | 811 / 811 |
| 1922–1924 | `t=84` | 553 / 0 / 553 | 551 | 811 / 811 |
| 1992–1997 | 回竖屏 `0x2`，`t=90` | 830 / 0 / 830 | 828 | 采样时锁忙，`f=0:0/0(0,0,1)` |
| 2138–2141 | 横屏向左 `0x8`，`t=102` | 1111 / 0 / 1111 | 1109 | 1022 / 1022 |
| 2178–2180 | `t=105` | 1203 / 0 / 1203 | 1201 | 1059 / 1059 |
| 2214–2216 | `t=108` | 1296 / 0 / 1296 | 1294 | 1059 / 1059 |
| 2415–2417 | `t=132` | 1888 / 0 / 1887 | 1885 | 1615 / 1614 |

`T970Sensors` 和 `NativeHidInput` 的报告到达方向服务，用户观察到触摸已按横屏布局生效。`NativeLegacyDisplay::validateSwap` 只接收符合物理面板矩形、选项为零的单层全屏提交。`kickSwapQueue` 使用固定的 GOP 宽高和 IOSurface 行距准备直扫。该区间的验证、退役和直扫计数同时增长，拒绝及准备失败均为零。没有观察到旋转提交因宽高、transform 或格式被拒，也没有观察到 framebuffer 提交队列整体停止。`client_pid=232` 表示最近打开用户客户端的进程，计数汇总无法标记单个 swap 的提交者。 [方向事件](../hil-run5b-full/run-output-interactive-2/usb-live.log#L1770) · [显示验证](work/baseline/drivers/GopFramebuffer/NativeLegacyDisplay.cpp#L973) · [探针字段](../hil-run7b-rc7-fix/review-input/baseline/source/drivers/ElishUfs/ElishUfs.cpp#L1390)

Run 5b 的 Elish 板级显示由 GOP 模块中的 `NativeLegacyDisplay`、原厂 `IOMobileFramebufferLegacy` 和 `ElishUfs` 下的 `DpuWindow` 共同实现。构建输入里的 Elish 源码和 GOP 模块均无独立的 `ElishDisplay` 类。`DpuWindow` 使用显示 SMMU 的映射槽，`NativeLegacyDisplay` 写 VIG0/VIG1 取帧地址后等待 CTL flush。原实现等待至 50 ms 后也能沿同一退役路径返回，进一步限制了退役计数对面板的证明范围。 [原厂 ABI 绑定](work/baseline/scripts/build-gop-legacy-display.py#L255) · [板级 DPU 映射](../hil-run7b-rc7-fix/review-input/baseline/source/drivers/ElishUfs/DpuWindow.h#L179) · [显示退役](work/baseline/drivers/GopFramebuffer/NativeLegacyDisplay.cpp#L478)

`vsync hz=60 start=1 sent=0 arms=0` 在 `t=3` 已出现，并跨过竖屏与横屏。它表明软件 VSync 定时器已创建，依赖客户订阅的发送路径未启动。`NativeLegacyDisplay` 记录了合成端在没有注册该订阅时使用自己的 60 Hz 定时器。两段横屏采样里 GPU fence 暂停增长时，直扫分别增加 245 和 93 次，说明驱动仍有提交可退役。`dir` 中三个映射槽反复使用，映射数量和翻转次数都无法证明每帧像素有变化。窗口中 GPU fault 采样 `flt=0`，长 fence 等待计数和直扫回退计数为零。 [定时器启动后的首个采样](../hil-run5b-full/run-output-interactive-2/usb-live.log#L338) · [VSync 定时器](work/baseline/drivers/GopFramebuffer/NativeLegacyDisplay.cpp#L504) · [合成端帧率](work/baseline/drivers/GopFramebuffer/NativeLegacyDisplay.cpp#L637)

**最直接的冻结机制是 Run 5b 打开的 `wallpaper-freeze=1`。** 镜像使用的 `NativeAdrenoMetal` SHA-256 为 `838065536f37fbf10175f8c321f6e14e1de3e2f2ce7e74ea8d83ea23e92b55ac`，与归档二进制一致。该开关进入签名插件后，会让进程名包含 `Poster` 的渲染器在完成首个至少两百万像素的 IOSurface 绘制后，保留该输出，并暂停后续 GPU 命令和它们的 scheduled/completed 回调。串口第 1563–1564 行的 `CollectionsPoste` 符合这条规则的进程名匹配，并且打开了 framebuffer。这条机制可以让渲染器保持旧画面，同时系统继续处理方向、触摸和扫描输出。串口缺少该进程的逐命令记录和横屏像素，无法确认本次旋转实际等到了哪个回调，也无法排除 DPU 端一直扫描旧内容。 [实际引导参数](../hil-run5b-full/review-input/images/unixnu.toml#L13) · [进程打开记录](../hil-run5b-full/run-output-interactive-2/usb-live.log#L1563) · [插件开关](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm#L456) · [命令暂停入口](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L3730)

`rotation-live-fix.patch` 移除板级引导参数中的冻结开关。显示诊断启用时，新日志 `[c3-scanout]` 每秒最多采样一次常规直扫，记录物理尺寸、行距、槽号、IOVA、VIG 地址及 CTL flush，并在 flush 清除后取 16 个像素生成指纹。未清除的超时事件单独报告。采样反映提交缓冲区内被读取的位置，面板是否展示这些像素仍需实测。 [旋转补丁](rotation-live-fix.patch)

## B　自动亮度骤降及手动亮度失效

第 863、868 行确认 `tcs3701` 与 `rohm_bu27030_back` 的身份。后置先以 `0 lux` 注册，之后采到 `2、3、5 lux`。前置以 `121 lux` 注册，随后采到 `103、68、90 lux`。两者用同一组 HID 用途 `0xFF00/0x0004` 进入 21H461 的匹配范围。Run 5b 的 `NativeHidInput.cpp` 实际设置了 `Placement=1/2`，原厂 `CBALSNode` 读入该属性，`CBABModuleiOS` 将 `Placement==2` 分给后置处理。双服务与后置抢先注册均已确认。CoreBrightness 最终选用哪个节点计算 `5` 只凭这段串口无法确定，照度值与背光硬件码也是不同量。 [注册与首份样本](../hil-run5b-full/run-output-interactive-2/usb-live.log#L880) · [前置后续样本](../hil-run5b-full/run-output-interactive-2/usb-live.log#L1481) · [后置后续样本](../hil-run5b-full/run-output-interactive-2/usb-live.log#L1768) · [位置判定反汇编](../als-autobrightness/cb-ab-add.asm#L59)

**照度单位与 21H461 相符。** SSC 的 `data[0]` 是校准后的 lux。驱动将符合状态及数值范围的样本转成整数 lux，用事件类型 `0x0C` 和字段 `0x000C0000` 分发，并用同一个构造入口实现 `copyEvent`。在 21H461 中，`CBALSNode` 请求 `0x0C`，`CBALSEvent` 用 `IOHIDEventGetIntegerValue` 读取 `0x000C0000`。`copyEvent` 在锁内复制样本，在锁外分配和返回事件，分发也在样本锁释放后进行。当前源码和供体反汇编支持保留现有编码。用户开关默认开启来自 `BKEnableALS` 偏好默认值，串口没有默认开启时 CoreBrightness 实际采用的节点、照度或亮度目标。 [SSC 定义](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/proto/sns_ambient_light.proto#L33) · [iPadOS 读取照度](../als-autobrightness/cb-alsevent.asm#L88) · [当前事件请求](../als-autobrightness/cb-ab-node-copy.asm#L44) · [开关及偏好读取](../als-autobrightness/REPORT.md#L55)

**`5` 是已确认的背光硬件码，之后的请求去向仍缺证据。** 第 2958、2967、2968 行记录 `1597 → 1568 → 5`，后续直到 `t=297` 没有新的背光成功记录。21H461 传统流程将 `brightness` 和淡入淡出参数通过 `IORegistryEntrySetCFProperties` 传给 `AppleARMBacklight`。物理亮度转换有量化和相同值短路，流程还存在亮度上限状态。旧 `ElishBacklight::setProperties` 对数字先约束到 `2…2047`，持锁写 `0x04`、`0x05` 并读回，释放锁后才记录成功。KTZ8866 手册要求该寄存器顺序，`5` 处于有效区间。源码没有进入亮度 `5` 后永久拒绝写入的条件。旧代码对缺失或类型错误的 `brightness` 静默成功，I2C 写入及读回失败也没有背光层日志，故现有记录无法区分 CoreBrightness 未继续发出物理亮度请求、请求缺字段、I2C 出错或寄存器读回不符。启动读到的 `cfg1=0x33` 还说明 PWM 参与实际光输出，寄存器读回本身只覆盖 I2C 码。 [最后一次写入](../hil-run5b-full/run-output-interactive-2/usb-live.log#L2968) · [结束时 GUI](../hil-run5b-full/run-output-interactive-2/usb-live.log#L4086) · [21H461 写入路径](../als-autobrightness/cb-legacy-tail.asm#L38) · [原驱动写入](work/baseline/package/ElishBacklight.cpp#L37)

`als-live-fix.patch` 只允许 `ambient_light` 的 `tcs3701` 建立前置 HID ALS 服务，后置继续在 SSC 层采样。补丁记录前四次 `copyEvent` 的样本和返回状态。背光侧在任一步寄存器写入或读回失败后清除缓存的验证状态，相同数值的下一次请求也会重新写入。缺失或错误属性、进入或退出低亮度区间、I2C 失败及 IORegistry 发布失败均产生可区分的记录，成功响应要求硬件码和发布状态均有效。实机手动滑块恢复仍待验证。 [亮度补丁](als-live-fix.patch)

## 补丁与编译

| 补丁 | SHA-256 |
| --- | --- |
| [rotation-live-fix.patch](rotation-live-fix.patch) | `fa3fff5459b20c81822c76fb02b961a12c485a681b8b7ef1d5025d125df4cedb` |
| [als-live-fix.patch](als-live-fix.patch) | `7e30194f401fdb738930c58dcb822589199dd6534f436f2ca02baed8fe1e1e5d` |

应用根目录为 Run 5b 的源码副本。先将构建采用的独立 GOP 模块实体复制为 `drivers/GopFramebuffer`，再依次应用旋转和亮度补丁。两份补丁涉及的文件互相独立。旋转行为变更由引导配置生效，后续制作镜像时应让 `unixnu.toml` 使用移除 `wallpaper-freeze=1` 后的参数列表。Run 5b 原打包脚本直接复制 Run 4 的 `unixnu.toml`，因此使用那份脚本时需要更新其引导配置输入。 [隔离验证脚本](verify-wsl.sh) · [原打包脚本](../hil-run5b-full/pack-sprint.py#L190)

Clang `24.0.0git`（LLVM `58c46bae21181fb4240cf964461bea738d96d50e`）以 `arm64-apple-ios17.0` 和 Run 5b 的编译配方重建 `NativeLegacyDisplay`、`NativeHidInput`、`HidInputProbe`、`T970Sensors`、`ElishBacklight`。五个对象的诊断输出均为空，保留 `-Werror` 和项目用于既有 XNU 宏的 `-Wno-missing-designated-field-initializers`。更新两个静态归档后，使用 Run 5b 的链接清单和 `-fatal_warnings` 重链内核。链接零错误、零警告、零未定义符号，Mach-O 标志包含 `NOUNDEFS`。 [完整编译日志](compile.log) · [命令与原始诊断](build-evidence) · [编译和链接脚本](replay-build.py)

本次从新目录 `/tmp/run5b-live-fixes.XCwpGK8b` 重放源码校验、补丁应用、编译和链接。链接产物 SHA-256 为 `c47b012f88ddc5e5339b8eb7596f2b56bb901bd7708bcbc93133b35deb352aeb`，完整编译日志 SHA-256 为 `be03097b3408cac09c8bb830653015eae8af8c2bc73b879bb49b91db0904880c`。 [补丁应用记录](compile.log#L7) · [编译与链接结果](compile.log#L32)

编译期间，WSL 的补丁源码和既有构建输入副本挂载为只读，所有新的对象、归档、链接输出和中间文件均位于 WSL `/tmp`。`wt-b2-persist`、`UniXNU` 及 Run 5b 输入也以只读挂载，前后记录逐字节相同。交付范围为可应用补丁和离线编译证据，横屏视觉结果、CoreBrightness 的最终节点选择与低亮度后的手动调节均未做新增真机验证。 [构建前记录](build-evidence/protected-before.txt) · [构建后记录](build-evidence/protected-after.txt)

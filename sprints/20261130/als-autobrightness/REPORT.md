# UniXNU Elish 自动亮度调查

2026 年 11 月 30 日。Xiaomi Pad 5 Pro，Snapdragon 870，iPadOS 17.7.11（`21H461`，iPad7,1 / J120AP）。

## 核查对象

| 对象 | 已核验的版本 |
| --- | --- |
| WSL `wt-b2-persist` | HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树状态为空。该树有 `package/ElishBacklight.cpp`、`package/HidInputProbe.cpp` 和 `drivers/ShengHidInput/NativeHidInput.cpp`，没有 `package/T970Sensors.cpp`。 |
| WSL `UniXNU` | HEAD `8542980d02b4d2cc5c32ee3542de1760b2562aac`。既有暂存区差异为空，未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`。 |
| `sensors-merge.patch` | SHA-256 `cb90dd4c54f045c0c3e60e31a5820f7e4595351a26f835bdccddb3a853ce0352`，新增 `T970Sensors.cpp`、`T970Ssc.c`、SLPI 文件服务与马达实现，同时接入原有 HID 启动路径。 |
| Run 3 | 使用 `wt-b2-persist/build/sprint-hil-03/candidate/overlay` 的构建快照及 `candidate/uniXNU-core`。远程 `T970Sensors.cpp`、`T970Ssc.c`、`HidInputProbe.cpp`、`NativeHidInput.cpp` 的哈希与 Run 3 `source.sha256` 记录相符。候选镜像 SHA-256 `77fc0b1e65043829509a37a58661468e7905a8439b25773aca7fdc123a999bda`，内核 SHA-256 `17ee59df8f3540379855581e431e77a15ac519e57757f79f34ed2fc1291f7a3f`。 |
| Apple 供体镜像 | `SystemVersion.plist` 给出 `17.7.11` / `21H461`，基础 OS DMG SHA-256 `3f99b859c9728379110b66657c7b15285bcb1925ad8b5726542e2cdcf8b1028d`，本地只读挂载后直接读取两个进程的二进制。共享缓存 UUID `590D839A-82D2-30F1-A17D-0CC053420F73`，主文件 SHA-256 `354ac39e0c5ac36d9c2652c6d092ec4f3cbcdc2655879f6cc3bc16b36bc927d4`。内核缓存 SHA-256 `f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7`，J120AP 设备树 SHA-256 `3f612f64819fbf6a8aacc03fabeda08ba897c4bf5385df995c59815c0c80c8f0`。 |

下文的源码行号以对应 WSL 工作树或 Run 3 构建快照为准。候选内核、启动后采集的串口证据和供体镜像是独立输入。供体 `AccessibilitySettings.bundle/AccessibilitySettings` 的 SHA-256 为 `17477f66ffaa03c024123a17cec01ee9b22664a20893d02cf7e8579d1b021591`，`/usr/libexec/backboardd` 为 `6e362a46a2b46eb2741ecc6fcb50ffecb2fbc299641159045475361e62b34634`。 [传感器补丁](../usb-sensors/sensors-merge.patch) · [Run 3 源码清单](../hil-run3-gfx-sensors/review-input/source.sha256) · [镜像传输校验](../hil-run3-gfx-sensors/run-output/stage3-staging.log#L23) · [供体镜像记录](../../venus-hwdec/apple-evidence/EVIDENCE-HANDOFF.md#L44)

## SLPI 与光照样本

### 缺口一：Run 3 在 SLPI 门铃中断注册时终止

- 既有串口记录第 116 至 120 行显示 ADSP 已完成 PAS 1、SMP2P、GLINK 和 APR 启动。第 122 至 125 行显示主处理器能读取四个 SLPI 配置文件。第 126 行随即记录 `[c3-sensors] failed stage=5 rc=-536870203 detail=`。此处是 `StDoorbells`，错误位型 `0xe00002c5` 对应 `kIOReturnExclusiveAccess`。 [Run 3 串口记录](../hil-run3-gfx-sensors/run-output/usb-live.log#L116) · [IOReturn 定义](../../mac-gpu-addon/sdks/iPhoneOS17.5.sdk/System/Library/Frameworks/IOKit.framework/Versions/A/Headers/IOReturn.h#L105)
- `package/T970Sensors.cpp:59,765–776` 和 `package/T970Adsp.cpp:50,471–484` 都对 `32 + 229 = 261` 调用 `armcpu_spi_attach()`。`uniXNU-core/drivers/ArmCpu/ArmCpu.cpp:1290–1299` 对已经登记的同一个中断返回独占错误。两条路径都读取并清除同一 IPCC 接收队列。ADSP 在分类 LPASS/AOP 消息后调用 `t970_ipcc_forward()`，Run 3 链接的符号为弱空实现。根据源码和启动顺序，ADSP 是本次先登记中断的一方。 [传感器代码](../dag-next-venus-periph/work/run3/package/T970Sensors.cpp#L765) · [音频中断处理](../dag-next-venus-periph/work/run3/package/T970Adsp.cpp#L118) · [音频中断注册](../dag-next-venus-periph/work/run3/package/T970Adsp.cpp#L471)
- `start()` 在此处返回，后续 SLPI PAS 12、GLINK、FastRPC、SSC SUID 查询和数据采样均未到达。Run 3 对共用 SMMU 锁的链接验证属于另外一层证据，无法覆盖这个更早的中断故障。串口记录中没有 ALS SUID、ALS 属性应答或 lux 样本。 [SLPI 启动顺序](../dag-next-venus-periph/work/run3/package/T970Sensors.cpp#L821) · [SMMU 链接证据](../hil-run3-gfx-sensors/review-input/linked/sensors.asm#L59) · [串口记录](../hil-run3-gfx-sensors/run-output/usb-live.log#L122)

### 缺口二：代码只查询 ALS 身份属性

- `T970Sensors.cpp` 在 `gAls` 登记 `ambient_light`、`ambient_light_back`、`cct_front`。`askSuid()` 要求返回默认 SUID 并订阅 SUID 更新。收到 SUID 后，`askAlsIdentity()` 在本地 QRTR 端口 `0x4004` 发送属性请求 `1`，收到属性事件 `128` 时仅记录 `NAME`、`VENDOR` 和 `TYPE`。`onEvent()` 对这个端口提前返回。常规事件 `1025` 的现有处理只接纳已配置的加速度计和陀螺仪。 [补丁](../usb-sensors/sensors-merge.patch#L3108) · [ALS 属性请求](../dag-next-venus-periph/work/run3/package/T970Sensors.cpp#L462) · [事件分派](../dag-next-venus-periph/work/run3/package/T970Sensors.cpp#L579) · [消息定义](../dag-next-venus-periph/work/run3/package/T970Ssc.h#L71)
- 原厂 `sns_std_sensor.proto` 确认定频流配置 `513` 的字段 1 为 float Hz，变化通知配置 `514` 使用空消息，传感器数据事件 `1025` 的字段 1 是 `repeated float data`，字段 2 是必需的样本状态 `0` 至 `3`。`0` 表示不可靠。原厂 `sns_ambient_light.proto` 进一步规定 `data[0]` 为工厂校准后的 lux，`data[1]` 为原始 ADC 值。`T970Ssc.c` 已有 packed / unpacked float 解码。 [通用消息定义](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/proto/sns_std_sensor.proto#L20) · [照度字段定义](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/proto/sns_ambient_light.proto#L33) · [Run 3 数据解码](../dag-next-venus-periph/work/run3/package/T970Ssc.c#L292)
- 原厂 ELISH 配置给出前置 `sns_tcs3701` 的 SLPI `bus_instance=4`、从设备地址 `57`（`0x39`）、配置的 IRQ `126`；后置 `sns_bu27030_back` 为 `bus_instance=5`、地址 `56`（`0x38`）、配置的 IRQ `67`。原厂配置同时标注前置 `.als.is_dri=0`、后置 `.ambient_light.is_dri=1`。这些是 SLPI 注册表字段。两颗芯片对 SSC 发回的实际 `NAME`、SUID、样本顺序和实际更新频率仍缺运行时记录。`tcs3701` 是已核实的硬件配置名，当前源码查询的数据类型是 `ambient_light`。 [前置配置](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/config/sm8250_tcs3701.json#L6) · [后置配置](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/config/sm8250_bu27030_0_back.json#L6) · [前置采样配置](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/config/tcs3701.json#L8) · [后置采样配置](../../mac-hil/runs/b2.5-sensors/work/stock-sensors/sensors/config/bu27030_0_back.json#L7) · [Run 3 传感器载荷清单](../hil-run3-gfx-sensors/review-input/sensor-donor.json#L135)
- 与 Run 3 addon 哈希一致的 `slpi.mbn` 包含 `tcs3701` / `ambient_light`（文件偏移 `0x670788` / `0x670790`）和 `rohm_bu27030_back` / `ambient_light_back`（`0x672308` / `0x672320`）。后置实现还有一条 `lux_report[0]` 诊断字符串。字符串确认芯片名称和固件中的光照实现，样本数组的实际封包仍需查看数据生产位置或真实事件。 [固件字串与哈希](stock-slpi-als.txt#L1) · [Run 3 addon 哈希](../hil-run3-gfx-sensors/review-input/images/addon-receipt.json#L57)

## 21H461 的系统接口

### 缺口三：CoreBrightness 收不到 ALS HID 服务和事件

Run 3 的 `t970-sensors=20`（十进制 `0x14`）同时打开 SSC 第 4 级和运动 HID。启动代码分配加速度计、陀螺仪和方向设备，传感器线程也只登记这三类接收函数。`NativeHidInput.cpp` 中的 `PrimaryUsagePage` / `PrimaryUsage` 设置属于既有触控或运动设备。本次检查的发布路径没有独立 ALS `IOHIDDevice` 或 ALS `IOHIDEventService`，也没有发布 `AmbientLightSensor` 或 `als-colorCfg`。 [启动参数](../hil-run3-gfx-sensors/review-input/images/unixnu.toml#L13) · [HID 发布](../dag-next-venus-periph/work/run3/package/HidInputProbe.cpp#L151) · [现有 HID 用途](../dag-next-venus-periph/work/run3/drivers/ShengHidInput/NativeHidInput.cpp#L641) · [接收函数](../dag-next-venus-periph/work/run3/package/T970Sensors.cpp#L947)

| 条件 | `21H461` 证据 |
| --- | --- |
| 让系统枚举到 ALS | `-[BLControl startHIDSystemClient]` 在 `0x1b626a4ec–0x1b626a4f4` 创建 `0xFF00 / 0x0004` 匹配。`0x1b626a718` 设置多重匹配，随后登记设备匹配和事件回调。`-[BLControl waitForALSArrival]` 在 `0x1b626b9ac–0x1b626b9d8` 单独使用同一对数值。 |
| 匹配属性的形状 | `-[BLControl newDevicePariMatchingDictionaryWithPage:andUsage:]` 在 `0x1b6269ccc–0x1b6269d60` 构造 `DeviceUsagePairs = [{DeviceUsagePage: NSNumber(0xFF00), DeviceUsage: NSNumber(4)}]`。`IOHIDServiceClientConformsTo` `0x18ffb699c` 逐对比对数值。`-[CBABModuleiOS addHIDServiceClient:]` 在 `0x1b625f3d0–0x1b625f3e4` 再次要求此配对。`0x0020` 单独发布无法通过这个检查。只写设备对象的 `PrimaryUsagePage` / `PrimaryUsage` 缺少最终事件服务的匹配保证。 |
| 让系统收到可消费的 lux | `-[CBALSEvent initWithHIDEvent:andService:]` 在 `0x1b619dbbc–0x1b619dbc8` 检查事件类型 `0x0C`，在 `0x1b619dc3c–0x1b619dc58` 以 `IOHIDEventGetIntegerValue` 读取字段 `0x000C0000`，写入 `_illuminance`。事件类型与 HID 用途是不同字段。此入口以整数 lux 接收照度，且使用 HID 时间戳。 |
| 读取当前样本 | `-[CBALSNode copyEvent]` 在 `0x1b620f9f0–0x1b620f9f8` 请求类型 `0x0C` 的当前事件，并传入前面创建的匹配事件。持续事件和 `copyEvent` 都应返回真实样本。 |
| 前后位置及颜色 | `-[CBALSNode initALSProperties]` 在 `0x1b620e9a8`、`0x1b620eb10` 读取 `Orientation`、`Placement`，并检查是 `CFNumber`。`CBABModuleiOS` 在 `0x1b625f424` 将 `Placement == 2` 分给后置处理，其余进入前置处理。第一个前置服务参与 AABC 建立。`CBALSEvent` 在 `0x1b619dc88–0x1b619dc9c` 根据字段 `0x000C0006` 选择颜色读取分支，照度在此前已经取出。 |

[HID 匹配](cb-hid-match.asm) · [匹配属性](cb-matchkeys.asm) · [用途比较](cb-event-conforms.asm) · [前后位置分流](cb-ab-add.asm) · [位置属性](cb-side-init.asm) · [事件字段](cb-alsevent.asm) · [当前事件读取](cb-ab-node-copy.asm)

供体内核的 `AppleALSColorSensor` 中，`AppleTCS3490` 匹配 `AppleARMIICDevice` 和 `als,tcs3490` / `als,ct709`。J120AP 设备树的 `als-1-c4` 与 `als-2-c3` 都声明 `IOHIDPlacementType=1`，方向分别为 `6` 和 `5`，并包含 `als-colorCfg`、`alsCalibration=syscfg/CSCI` 和 `alsAuxCalibration=syscfg/ACCI`。这些是原厂传感器节点的属性。已核验的 CoreBrightness ALS 匹配和照度读取函数使用上表的 HID 属性及事件字段。`AmbientLightSensor` 或 `als-colorCfg` 作为 Elish 的注册表开关，目前没有调用点证据。供体 `IOHIDFamily` 的 `IOHIDEventServiceUserClient` personality 给 `IOHIDEventService` 合并 `HIDServiceSupport=true`、`IOUserClientClass=IOHIDEventServiceUserClient` 和插件信息，提供了事件服务到用户空间的标准入口。 [供体内核 personality](../../venus-hwdec/apple-evidence/kernel-kexts-21H461.json) · [供体设备树](../../team-20261130/graphics-video/scratch/donor-adt/dtree.json)

### 缺口四：设置开关与实时能力分别判定

| 环节 | `21H461` 证据 |
| --- | --- |
| 设置页面显示开关 | `AccessibilitySettings.bundle` 的 `-[AXDisplayController specifiers]` 在 `0x96070–0x96078` 调用 `MGGetBoolAnswer(CFSTR("ambient-light-sensor"))`。返回假时跳过 `AUTO_BRIGHTNESS` 整组。供体 `libMobileGestalt.dylib` 的该键处理函数 `0x1a02279bc` 通过 `IOServiceGetMatchingService` 查找同时具备 `PrimaryUsagePage=0xFF00`、`PrimaryUsage=4` 的服务。 |
| 用户开启或关闭 | `-[AXDisplayController setAutoBrightnessEnabled:specifier:]` 在 `0x963e0` 调用 `BKSDisplayBrightnessSetAutoBrightnessEnabled`，随后发 `kAXSAutoBrightnessChangedNotification`。BackBoardServices `0x18f68cad4` 通过 `com.apple.backboard.hid.services` 发送请求。`backboardd` 的 `setAutoBrightnessEnabled:` 在 `0x100082a88` 调用 `BKSDefaults setALSEnabled:`。 |
| 设置页读取状态 | 值通过 `autoBrightnessEnabled:` `0x96408` 读取。`libAccessibility` 的 `AXSAutoBrightnessEnabled` `0x193e5d040` 读取 `com.apple.backboardd` 域的 `BKEnableALS`。偏好值不存在时默认真。 |
| `backboardd` 查询实际能力 | `BKDisplayBrightnessController` 持有 `BrightnessSystem`。`isALSSupported` `0x100082a18` 调用 `BrightnessSystem isAlsSupported`，后者读 `BLControlAlsSupported`。`isAutoBrightnessAvailable` `0x100082960` 读取 `CBAutoBrightnessAvailable`，独立的 `isBrightnessLevelControlAvailable` `0x1000829bc` 读取 `CBBrightnessControlAvailable`。前两项属于 CoreBrightness 的状态，设置页面的显示分支用的是 MobileGestalt 查询。 |

供体 `backboardd` 以 `mobile` 运行，镜像中已有 `com.apple.private.hid.client.event-monitor`、`com.apple.hid.system.user-access-service` 和 `com.apple.internal.display-params-access-privileged` 等权限。运行时仍需要新 ALS 事件服务实际通过系统的匹配和访问检查。 [设置页面反汇编](donor-settings-specifiers.asm#L360) · [设置开关](donor-settings-toggle.asm#L2) · [BackBoardServices](cb-brightness-bks.asm#L2) · [偏好读取](cb-brightness-ax.asm#L2) · [backboardd 查询](donor-backboardd-ab.asm#L6) · [CoreBrightness ALS 支持查询](cb-supported.asm#L2) · [二进制权限](donor-backboardd-entitlements.plist)

### 缺口五：已有背光输出，仍缺 ALS 驱动该输出的证据

- 供体 `AppleMobileDispH9G` 将 `AppleCLCD` 匹配到 `disp0,t8010` / `disp0,t8011`。该 personality 的 `BacklightMatching` 是 `IOPropertyMatch = {backlight-control: true}`。供体 `AppleARMBacklight` 同样发布这个布尔属性。Elish 当前使用 `drivers/GopFramebuffer/NativeLegacyDisplay.cpp` 的 `IOMobileFramebufferLegacy` 实现和 `package/LegacyDisplayProbe.cpp`，后者在第 518 行核查两级 framebuffer 类型。已有串口记录显示该兼容实现提供客户端打开与合成画面。 [供体类与属性](../../venus-hwdec/apple-evidence/kernel-kexts-21H461.json) · [Elish 显示探针](../dag-next-venus-periph/work/run3/package/LegacyDisplayProbe.cpp#L518) · [既有显示记录](../hil-run3-gfx-sensors/run-output/usb-live.log#L625)
- `BLControl::findBacklight` 在 `0x1b6267230–0x1b62672fc` 按 `IOPropertyMatch = {"backlight-control": kCFBooleanTrue}` 查找服务。`CBDisplayContaineriOS::findBacklight` 在 `0x1b62a0e10` 检查 `AppleARMBacklight` 类。供体 `IOMobileFramebufferGetMainDisplay`（`0x1b63d8994`）枚举显示并用 `IOMobileFramebufferIsMainDisplay` 判断主屏。显示端需要可用的主屏连接和相应的 CoreBrightness 显示对象。 [背光查找](cb-backlight-find.asm) · [类匹配](cb-container-bl.asm) · [主显示查找](cb-fb-main.asm)
- CoreBrightness 的 `AABC::SetBrightness` 在 `0x1b62e80b0` 进入 `DisplaySetVirtualBrightnessWithFade`，逻辑亮度经显示亮度路径转换。传统物理亮度函数 `0x1b62c3964` 的属性键表为 `brightness`、`FadePeriod`、`backlight-level`，在 `0x1b62c3dd4` 调用 `IORegistryEntrySetCFProperties`。共享缓存还可见 `CBBrightnessProxyCA` 的 `commitBrightness:` 和 IOMobileFramebuffer 的亮度能力接口。静态证据支持保留 Elish 已经运行的传统写入路径，尚无证据要求 ALS 通过新增 framebuffer 方法直接写背光。 [AABC 输出](cb-aab-write.asm) · [逻辑亮度转换](cb-set-logical.asm) · [传统背光写入](cb-legacy-tail.asm#L32) · [亮度键表](cb-brightnesskeys.txt) · [CA 提交](cb-backlight-commit.asm) · [IOMobileFramebuffer 符号](fb-inventory.txt)
- `package/ElishBacklight.cpp:82–108` 发布 `backlight-control=true`、`NativeSandboxGrantProcess="backboardd"` 和 `IODisplayParameters.brightness.{min,max,value}`。第 131 至 147 行接收顶层 `brightness` 数字。驱动将值约束到 `2…2047`，通过 SE11 的 KTZ8866 `0x11` 写 `0x04` / `0x05` 并读回验证。现有实现只应用 `brightness`，`FadePeriod` 和 `backlight-level` 未被该入口单独处理。串口第 41、42 行记录 KTZ8866 读回和服务发布，第 638 行记录 `brightness=1248 verified`。这次记录紧邻显示启动，且同一次启动中 SLPI 已于第 126 行终止，因此只能证明系统亮度请求到背光硬件的路径可用。 [背光硬件与属性](../dag-next-venus-periph/work/run3/package/ElishBacklight.cpp#L16) · [亮度写入入口](../dag-next-venus-periph/work/run3/package/ElishBacklight.cpp#L131) · [服务发布记录](../hil-run3-gfx-sensors/run-output/usb-live.log#L41) · [写入读回记录](../hil-run3-gfx-sensors/run-output/usb-live.log#L638)

## ALS 补丁

应用顺序为 Run 3 `candidate/overlay`、`sensors-ipcc-shared-irq.patch`、`als-autobrightness.patch`。IPCC 补丁 SHA-256 为 `ee99b8267344bf2397eabc6d58a5b3ec4154b99a6f77d294ddb6232187ade03f`，ALS 补丁 SHA-256 为 `7b96c88c5c45af4933b26e11ad1faf443d2fe93fbb232001bb401d4cf1c475aa`。两份补丁均通过顺序应用检查，ALS 补丁应用后通过反向应用检查。 [ALS 补丁](als-autobrightness.patch) · [IPCC 补丁](../sensors-ipcc-fix/sensors-ipcc-shared-irq.patch) · [应用记录](evidence/verification.txt#L1)

- 前后传感器使用独立 QRTR 端口。根据 SSC 返回的 `STREAM_TYPE` 选择定频订阅 `513` 或变化订阅 `514`。定频时从 `RATES` 选择最小的至少 `5 Hz` 的速率，所有支持速率低于 `5 Hz` 时选择其中最高值。`cct_front` 用于身份核查。通过 `1025` 取得 `data[0]`，过滤不可靠状态及负数、无穷大和 NaN，将有效照度取整为整数 lux。事件时间戳使用主处理器收到样本时的 `mach_absolute_time()`。SUID 失效时清空当前样本。 [补丁](als-autobrightness.patch)
- 前后 ALS 各自使用 `IOHIDEventService`，分别以 `Placement=1` 和 `Placement=2` 发布。`Orientation=0` 对应 CoreBrightness 的默认值。前后服务各自在收到首个有效样本后注册，提供 `DeviceUsagePairs`、`PrimaryUsagePage`、`PrimaryUsage` 和 `Built-In`。事件类型为 `0x0C`，整数照度字段为 `0x000C0000`，`copyEvent` 可读取最近的有效样本。Run 3 供体 `IOHIDEventService` 的实例大小为 `0xc8`，虚函数表包含 219 项，分发与读取位于第 198 和 201 项，以零为起点。构建脚本验证实际继承的方法和绑定地址。 [HID 服务反汇编](evidence/event-service.asm) · [事件构造反汇编](evidence/event-construction.asm) · [ABI 核查](evidence/hid/abi-audit.json)
- `ambient-light-sensor` 在 `21H461` 对应内部键 `lo3szoQ4sLy7o3+ZD0GcAQ`。哈希表条目 `1204`（`0x1e7c6aa18`）指向 `0x1a02279bc`，该函数在 `0x1a0227ab0` 调用 `IOServiceGetMatchingService`，匹配字典为 `IOPropertyMatch = {PrimaryUsagePage: 0xFF00, PrimaryUsage: 4}`。补丁通过服务属性提供这两个数值。首次有效样本到达前服务尚未注册，设置进程对早期查询的实际行为待运行验证。 [键规范化](evidence/mg-lookup.asm) · [索引计算](evidence/mg-index.asm) · [哈希表条目](evidence/mg-row.txt) · [处理函数](evidence/mg-ambient-answer.asm) · [匹配键](evidence/mg-match-keys.txt)

## WSL 编译与链接验证

Laptop-Misaka WSL 的 `/tmp/elish-als-20261130.C67tDm` 保存本次验证。补丁应用在 `source/` 副本，`tree/` 保存 Run 3 的编译输入副本。两份副本在编译及链接期间均通过独立挂载空间设为只读，生成文件只写入 `output/`。检查前后两棵共享工作树的 HEAD、状态、暂存及未暂存差异校验值逐字节一致。 [验证记录](evidence/verification.txt) · [验证前](evidence/worktrees-before.txt) · [验证后](evidence/worktrees-after.txt)

使用 `/opt/unixnu-linux/llvm/bin/clang-24`（`24.0.0git`，`58c46bae21181fb4240cf964461bea738d96d50e`）重用 Run 3 的 `IOPlatformExpert.cpo.json` 与 `startup.o.json`。全部 ALS 对象编译退出码为 `0`，错误和警告均为 `0`。 [验证命令脚本](evidence/verify-run3.sh) · [编译和链接脚本](evidence/verify-run3.py)

| ALS 对象 | SHA-256 |
| --- | --- |
| `T970Sensors.o` | `3c1dc399e29dfd448c75c6b405e99359f48c0f737f0b5f6068fcbbf94328ba93` |
| `T970Ssc.o` | `7b424b9d154997340fba7af33e99d58fdb6d60f8283b2d2bd8079b28da93179d` |
| `HidInputProbe.o` | `be5b9fe626d632dd7a35f3cac6f13733b974b16d5e4664c12783f38fd05870ea` |
| `NativeHidInput.o` | `80a7b11e3218faa5957a0bccf79a8302031bab62e7485628ecf92f66d246bc96` |
| `NativeHidInput.late.o` | `053a8eced7840830b7cd925ec3747eeede2039e7413a45f44b6c3a6c0e876873` |
| `hid-original-bindings.o` | `4dc9e0a88d901a3d61828e372501bcbce517fe918769e8fac732871e4b678c24` |

使用 Run 3 原有链接输入重链源内核，将 ALS 和 IPCC 对象放入对应归档。`ld` 退出码为 `0`，错误和警告均为 `0`。Mach-O 设置 `NOUNDEFS`，`llvm-nm -u` 输出为空，ALS 发布、样本、失效、`copyEvent` 与供体绑定符号均存在。链接产物 `mach.development.bcm2837.als-link-check` SHA-256 为 `bc202a35cce98230e8dd7d04273a6c4f7a7d569e6f8ed9ae5e2877ca7d893057`。 [链接命令](evidence/link.command.txt) · [Mach-O 头](evidence/macho-header.txt) · [符号](evidence/linked-symbols.txt)

## 复查命令

`DSC` 指向上文 UUID 对应的共享缓存主文件，`KERNEL` 指向供体 `kernelcache.decompressed`，`SETTINGS` 指向从只读基础 OS 镜像取得的 `AccessibilitySettings`。使用现有的 `ipsw` 工具驱动反汇编，把工具的地址缓存指定到调查目录。

```sh
ipsw kernel kexts "$KERNEL" --json
ipsw dyld macho "$DSC" CoreBrightness --symbols --strings --stubs
ipsw dyld disass "$DSC" --cache "$DYLD_SYMBOLS" --vaddr 0x1b625f3d0 -c 7
ipsw dyld disass "$DSC" --cache "$DYLD_SYMBOLS" --vaddr 0x1b619dc38 -c 11
ipsw dyld dump "$DSC" 0x1ee884388 -a -c 3
ipsw macho disass "$SETTINGS" --cache "$SETTINGS_SYMBOLS" --vaddr 0x9606c -c 15
```

## 设备验证范围

本次验证止于离线编译和源内核链接。实际 SSC 采样、用户空间收到事件、MobileGestalt 返回值、设置开关及 KTZ8866 自动调光均待设备运行验证。平板与 Fastboot 均在本次验证范围之外。

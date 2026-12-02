# UniXNU Elish v4 破音、USB 供电与温控

目标系统为 iPadOS 17.7.11（21H461）。Windows WSL 的 `wt-b2-persist` 在只读检查时为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，`git status --short` 输出为空。平板保持离线于本次操作。报告使用现有日志和已归档的编译产物。

## 破音与性能

| 日志 | TSENS 样本 | 最高温度 | 降频生效样本 | 最大热限制 | 各集群 `l=100` 次数 |
| --- | ---: | ---: | ---: | ---: | --- |
| v4 交互 | 21 | 77.1 °C | 2 | 2 档 | 0 / 2 / 0 |
| v4 HIL | 140 | 82.2 °C | 24 | 4 档 | 9 / 9 / 2 |
| Wi-Fi 诊断看门狗运行，11 月 30 日 12:00 | 57 | 79.8 °C | 15 | 2 档 | 8 / 6 / 0 |

- 交互日志第 886 行显示 `l95/l100/l95`，三个集群实际约为 `1708/2342/2841 MHz`，热限制为 1 档。第 1049 行为 `l9/l100/l61`，实际 `1612/2246/2745 MHz`，热限制为 2 档。重负载和降频在同一个样本出现，但滑块动作和破音没有对应时间戳。HIL 采到两次至少 80 °C，三个日志均未采到 88 °C。`thermalStep` 约每 200 ms 执行一次，打印间隔更长。打印低于 80 °C 时仍可看到此前进入的热限制，74 °C 是原策略开始逐档恢复的门槛。 [交互负载](../../mac-hil/runs/b2-persist/v4-interactive-20261129-200947/usb-live.log#L886) · [HIL 峰值](../../mac-hil/runs/b2-persist/v4-hil-01/usb-live.log#L2522) · [热限制和采样周期](../../mac-hil/runs/b2-persist/v4-stage1/metal-build/release-inputs/package/CpuFreqProbe.cpp#L60)
- v4 启用 `armcpu-edge=1 cpufreq=4 cpufreq-cap=3200`。DVFS 验证 `4+3+1` 拓扑和 CPU 编号 `0–3 / 4–6 / 7`，从 EPSS LUT 选择普通档位。每档结合约 200 ms 的繁忙计数和调度需求，负载达到 80% 可请求本域热限制允许的最高档，普通降档需要连续约 30 次循环。日志 `l` 是域内最忙单核的繁忙比例，`q` 是调度需求，`n` 是累计改档次数，`edge=1` 对应 `armcpu_cpu_init_completed`。`3187/2841 MHz` 表示请求与瞬时硬件读回不同。现有日志没有逐核在线位图，也没有音频、解码、合成线程实际跑在哪个集群的记录。 [镜像参数](../../mac-hil/runs/b2-persist/v4-stage1/v4-nodog-report.md#L224) · [CPU 策略](../../mac-hil/runs/b2-persist/v4-stage1/metal-build/release-inputs/package/CpuFreqProbe.cpp#L136)
- v4 HIL 开机接管 `5,022,547,968` 字节，约 4.678 GiB，额外纳管 `308704` 页，`refused=0`。这是内核管理容量。归档 USB 日志缺少故障时刻的可用页、压缩页、压缩速率、回收和 Jetsam 事件，无法核实内存是否饱和。现场媒体文件、编解码路径及控制中心合成耗时也缺少同期记录。Venus 的设备端硬解仍待验证，软件解码与控制中心合成同时增负载是具体待测假设。 [RAM 记录](../../mac-hil/runs/b2-persist/v4-hil-01/usb-live.log#L8) · [Venus 验证状态](../../team-20261130/graphics-video/README.md#L64)

### v4 供数路径的确定性风险

| 环节 | 源码行为 | 时间预算或风险 |
| --- | --- | --- |
| HAL | `WriteMix` 使用音频服务器传入的时间戳写环形缓冲区，诊断采样读取当前优先级和 `THREAD_TIME_CONSTRAINT_POLICY`，该代码没有设定调度策略 | 交互日志只证明 `audiomxd` 打开服务，缺少现场线程优先级和写入时间 |
| 内核音频线程 | `kernel_thread_start` 启动 `t970-audio`，无显式实时设定或绑定。`serveDevice` 消费 APR 回执、准备 PCM、发送 DSP 写入，并调用 `applyVolume` | 服务线程与 HAL I/O 线程分离。音量操作占用处理回执的同一个内核线程 |
| 周期和缓冲 | 正常设备模式 48 kHz、480 帧，每次 10 ms，最多 4 个待 `WRITE_DONE` 提交。PCM 环形缓冲区 65,536 帧，初始 `lead_frames` 为 14,400 帧，约 300 ms，稳定后按测得提前量调整 | `WRITE_DONE` 表示 DSP 已复制。四个待回执提交与 HAL 提前量都无法直接换算为扬声器端仍可消耗的时长 |
| 音量与状态 | GPIO 模拟 I2C 每个时钟半周期 5 µs。音量变化时最多 8 次读改写。第 100 个回执会在提交下一轮 PCM 前读取最多 32 个状态寄存器 | 仅位时钟就约 13.68 ms 和 28.80 ms。还要加上起停条件、GPIO 操作、时钟等待、保护状态的清除写入和线程被抢占 |
| APR 唤醒 | 生产者在 `gRingLock` 下入队，消费者在另一个 `gLock` 下检查 `gCount` 后调用 `IOLockSleepDeadline` | 已从目标 XNU 核对 `IOLockWakeup` 直接调用 `thread_wakeup_prim`。包在检查和登记等待之间到达时，通知可丢失。播放循环的等待上限是 100 ms |
| 发送背压 | `send` 失败时最多重试 50 次，每次睡眠 10 ms。`submit` 先清除取走的 PCM，再调用 `send` | 发送队列持续忙碌时可阻塞约 500 ms。失败后再次提交原时间位置时，原 PCM 已可能清除。v4 日志没有故障当时的重试证据 |

[内核线程及播放循环](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L1355) · [HAL I/O](../../b2-daily-v2/device/hal/T970AudioPlugIn.c#L618) · [周期常量](../../team-20261130/audio/target-inputs/kits/elish/T970AudioAbi.h#L21) · [I2C 事务](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L176) · [APR 等待与发送](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L575) · [提交与回执](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L1139)

### 音频改动与观测设计

1. 正常播放时把音量和第 100 个回执触发的功放状态读写交给一个独立的普通优先级线程。音频线程只更新最新命令及状态读取请求，连续拖动时合并中间级别，最终请求需逐路成功。对每路功放缓存最后确认的生效值，失败保留待更新状态，按有上限的频率重试。保持 `AMP_DIG_VOL` 的原掩码、硬件软过渡和 HAL 的 PCM 精度。同步音量提交与起停、诊断模式、重启关机路径，特别核对 `BusHold` 现有的 5 ms 强行接管是否会在异步化后与已开始的 I2C 事务重叠。待关机标志后禁止接纳新事务，并在独占总线后执行静音和关机。 [音量编码](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L1222) · [总线及停机](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L210)
2. APR 在保护 `gCount` 的同一把锁下检查队列并登记带截止时间的等待，释放锁后再阻塞。将相同等待协议用于会话启动的 `gUp`。保留 `WRITE_DONE` 的原有顺序并检查停止时仍能接收控制回执。发送背压单独测量，若要改变此处，应同时保证待提交的 DMA 槽保留有效 PCM、重试能够被唤醒、提交成功后才占用一个待回执名额。 [APR 回执队列](../../team-20261130/audio/target-inputs/kits/elish/T970Audio.cpp#L566)
3. 已交付的音频探针以 `t970-audio=32 t970-audio-timing=1` 开启。每次启动记录最多四段播放，每段保留最初 24 秒及有限的功放操作记录。它记录 APR 到达、入队和处理等待、DMA 提交间隔、处理耗时及已有 PCM 晚到、缺口与对时修正计数，停止播放后打印。`out_written` 是最高已写位置，无法证明中间帧连续。`WRITE_DONE`、PCM 缺口和 DSP 确认的 underrun 应分别记录。合并独立功放线程时，功放操作的开始及结束时间应由实际执行者记录，避免把投递时间当成 I2C 耗时。 [音频探针](v4-audio-timing.patch) · [探针验证](../../team-20261130/audio/build/verification.log)
4. CPU 与内存遥测复用 DVFS 线程已有的约 200 ms 采样，保留每核忙闲差分、有效数据掩码和各域瞬时频率。低频查询内存压力等级与 `HOST_VM_INFO64` 的空闲、压缩器占用、压缩及解压累计页。使用同一 `mach_absolute_time` 时间基准和单位关联音量序号、HAL 写入、APR 到达与 DMA 提交，给现有音频探针增加绝对时间锚点。汇总和输出安排在音频线程之外。目标 XNU 的 `PROCESSOR_BASIC_INFO.running` 反映逻辑可用状态，并将临时关闭的 CPU 计为可用，需与原始处理器状态及逐核忙闲差分分别记录。Jetsam 需要独立的 memorystatus 事件证据。 [现有 DVFS 线程](../../mac-hil/runs/b2-persist/v4-stage1/metal-build/release-inputs/package/CpuFreqProbe.cpp#L237)
5. 保持同一媒体、音量、屏幕亮度和供电条件，记录固定音量播放、只打开控制中心、播放时拖动滑块、纯音频拖动滑块。用相同时间基准对比功放操作、APR 处理等待、DMA 间隔、HAL 写入提前量与压力峰值，另留同步音频录音。功放操作移出后，若 APR 处理仍晚且 PCM 提前量充足，优先检查可运行到上核的调度等待。若 HAL 时间戳与供数空洞先出现，检查生产者。若日志供数连续但录音仍破音，检查 PCM 饱和和功放状态。原线程含毫秒级 I2C 和睡眠重试，实时提升或增大 HAL 提前量无法消除这些阻塞。实时提升需基于拆分后的执行时间与调度等待，增加 DMA 待回执深度前需确认 DSP 队列行为和端到端延迟。

## 笔记本 USB 与净放电

| 日志 | SMB5 寄存器 `USBIN/path/state/enabled` | 完整采样轮次 | 净放电轮次 | 净放电范围 |
| --- | --- | ---: | ---: | --- |
| v4 交互 | `10/95/03/99` | 46 | 45 | −1323 至 −458 mA |
| v4 HIL | `10/95/03/99` | 30 | 29 | −1149 至 −445 mA |
| Wi-Fi 诊断看门狗运行，11 月 30 日 12:00 | `10/95/47/98` | 13 | 12 | −1393 至 −479 mA |

`ElishBattery` 将两个电量计 `0x0c` 的有符号 mA 相加。交互首轮为 +51 mA，v4 HIL 首轮为 +56 mA，12:00 首轮为 +36 mA。12:00 的第 1594–1596 行分别为 −332 和 −305 mA，总计 −637 mA。这些归档可以验证净放电及寄存器状态，98% 到 25% 的连续过程来自现场描述。 [电量计读取和上报](../../mac-hil/runs/b2-persist/v3-offline-01/work/device/package/ElishBattery.cpp#L43) · [交互采样](../../mac-hil/runs/b2-persist/v4-interactive-20261129-200947/usb-live.log#L935) · [12:00 样本](../../mac-hil/runs/b2-persist/v4-wifi-watchdog-exec-20261130-1200/usb-live.log#L1594)

- `USBIN=0x10` 表示检测到插入。`path=0x95` 的位 4 和位 0 表示选择 USB 输入且输入有效，位 6 未置位。`state=0x03` 为 `FULLON_CHARGE`，`enabled=0x99` 的位 0 为全速充电阶段使能。USB 有效和充电阶段开启可以与电池净放电并存，判断方向以电量计为准。 [驱动状态判断](../../mac-hil/runs/b2-persist/v3-offline-01/work/device/package/ElishBattery.cpp#L79) · [Qualcomm 状态位](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-reg.h#L30)
- `0x47 & 0x07 = 7`，Android 参考定义为 `DISABLE_CHARGE`。`0x98 & 0x07 = 0`，三个充电阶段的使能位均未置位，足以解释驱动为何上报 `charging=0`。12:00 运行第一次取样就处于该状态。v4 HIL 同样有 APSS 看门狗且全部 30 轮显示 `charging=1`。现有证据支持进一步查 PMIC 充电看门狗、充电指令状态及保护状态。Android 板级配置要求 bark 16 秒，驱动配置 bite 8 秒和 bite 禁止充电，并通过 `wdog-bark` 中断喂 PMIC 看门狗。APSS 启动看门狗由另一套代码控制，当前日志缺少 SMB5 的 bark/bite 状态和触发时间，无法确认其因果关系。 [12:00 启动](../../mac-hil/runs/b2-persist/v4-wifi-watchdog-exec-20261130-1200/usb-live.log#L5) · [v4 HIL 启动](../../mac-hil/runs/b2-persist/v4-hil-01/usb-live.log#L3) · [Android 看门狗配置](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/qpnp-smb5.c#L4225) · [Android 喂狗](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L10899)
- v4 只读四个基础状态字节，没有配置或采集 USB ICL、AICL、APSD 和 Type-C。当前限流是由引导固件设置、硬件自动检测、USB 枚举未完成、输入塌陷还是其他保护所决定，现有样本无法区分。`0x1370` 为配置限流，`0x1108` 为 PM8150B 的 AICL 稳定限流，Android 参数表对两个值使用每步 50 mA，配置范围 0–5000 mA。输入瞬时电流需要 `USBIN_I` ADC，板级 Android 以 `MID_CHG` 电压通道观测输入电压。 [PM8150B 参数](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/qpnp-smb5.c#L126) · [板级通道](../../mac-hil/runs/b2.3-power-ux/work/ref/elish-active.dts#L4587)

### `ElishBattery.cpp` 只读诊断设计

由现有电池线程执行，沿用 `elish_power_spmi_read` 及 SID 2。`ButtonProbe.cpp` 的只读入口目前只允许 `0x210`、`0x211`、`0x213`，因此补丁还需增加 `0x215` 与 `0x216` 两个只读外设，否则相关读取会在查找 APID 前失败。Observer 路径对访问加锁，单次读取最多轮询 100,000 次。诊断按 10 秒采样周期运行，遇到外设不可达或超时，结束本轮对该外设的扩展读取。按采样轮次和单调时间关联原来两路电量计及以下状态。每个寄存器保留原始字节及读取错误标记，失败时记录该寄存器的缺失，继续使用原有四项状态与电量计更新电源属性。用采样前后的 `USBIN_RT` 和 Type-C attach/role 识别途中拔插或换角色。对仅有命令语义或读取行为未有参考证据的地址，先核对可读性，再决定是否加入快照。

| 外设 | 寄存器与用途 |
| --- | --- |
| CHGR，`PPID 0x210` | `1006/100B` 阶段与使能，`1007` 电池过压，`100D` 电池硬软温度保护，`1042` 充电使能指令读回，`1043` 暂停指令读回 |
| DCDC，`PPID 0x211` | `1106` ICL 上限状态、`1107` 原始 ICL 状态、`1108` AICL 稳定限流、`110A` AICL 完成与 soft limit、`110B` 供电路径 |
| USBIN，`PPID 0x213` | `1307/1308` APSD 完成、枚举和来源类型，`1309` QC 电压状态，`1310` 插入和欠压/过压/塌陷，`1340/1342` 挂起和覆盖控制，`1362/1363/1365/1366` 检测及限流模式，`1370` ICL，`1380/1381/1384` AICL 配置与门槛 |
| Type-C，`PPID 0x215` | `1506/1507/1508/1509/150B/150D`，覆盖供电端 Rp、调试配件、角色与连接状态、旧式线缆。仅在 CC 已连接且平板为受电端时解码 Rp |
| MISC，`PPID 0x216` | `1607–160A` 芯片、机身、接口及充电器热状态，`1610` 实时中断状态，`1651/1653` 看门狗配置，`1661` AICL 重跑周期 |

[寄存器定义](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-reg.h) · [受电端 Rp 解码](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L6012) · [SPMI 入口](../../team-20261130/sensors-peripherals/source/persist/package/ButtonProbe.cpp#L369)

### 恢复或提高输入限流的条件

先比较笔记本端口和已确认规格的 USB-C 供电端，在相同屏幕亮度和负载下读取有效输入电流、输入电压、两电池电流、来源类型和故障状态。普通 SDP 以 USB 枚举、USB 版本和端口授权为准。Android 也在 SDP 枚举前使用受限值，枚举后由 USB 驱动投票允许 500/900 mA。Rp 只说明 Type-C 供电端公布的档位，PD 电压与电流以已生效合约为准。 [Android 来源类型与限流策略](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L9144)

若 `1370` 高而 `1108` 低并伴随欠压或塌陷，先定位供电端和线缆。如果电源额定值、活动合约或枚举许可、AICL 和板级限制均明确，才可恢复到这些上限中的最小值并监测回读和 VBUS。若输入有效但阶段为 `DISABLE_CHARGE`，检查 `1042/1043`、电池安全温度、SMB 温控以及看门狗。仅在证实 bite 禁止充电且明确软件应接管该 PMIC 的情况下，复用厂商驱动的受控喂狗机制。10 秒一次的电池轮询无法提供可证明的中断响应时限。输出保持为只读诊断方案。 [Android ICL 编程和 AICL 重跑](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L1866)

## 温控补丁与适用性

温控补丁只改变 `CpuFreqProbe.cpp` 三个阈值。传感器有效时，达到 90 °C 每轮增加一档限制，达到 95 °C 每轮增加两档，低于 84 °C 每轮恢复一档。已经降频时，84 至低于 90 °C 保持当前限制。任一控制器没有有效结果时仍选择 39 档保护值。它对 CPU 限频和设备功耗有直接影响，验收需观察频率、内核热保护与外壳温度，以及同一视频负载下的电池电流。归档最高 82.2 °C，无法验证新阈值路径。

| `wt-b2-persist` 文件 | 只读核对的 Git blob |
| --- | --- |
| `package/CpuFreqProbe.cpp` | `eb06b9b1141e0cea377f06ab6b5ffb3d50dd8678` |
| `package/T970Audio.cpp` | `53db7ea062b2a60bb7363dd1dad3ede5246e9a1c` |
| `package/ElishBattery.cpp` | `18b913bc8cefacdab6f7ad1f027b420bbf4febf1` |
| `package/ButtonProbe.cpp` | `5d2d87603f9a6c9078525490bda9ce659b2fc950` |
| `hal/T970AudioPlugIn.c` | `15800f90713327292bd042395bae6f8c151b5795` |
| `package/T970AudioAbi.h` | `89410bcfa133e9ce6b158131ade9f8312b2f9a2b` |

两份现成补丁的只读应用检查已在该工作树通过。它们修改不同文件，可以并用。将来在同一 `CpuFreqProbe.cpp` 增加 CPU 与内存采样时，避开阈值段以及 `thermalStep` 的上下文。测试音频根因时保持温控相同，再单独比较新阈值，否则改变温控会同时影响时序和功耗。 [温控补丁](cpu-thermal-90-95-84.patch) · [温控 ARM64 编译与反汇编](../../team-20261130/power-thermal/README.md#温控编译验证)

在独立副本的仓库根目录运行以下只读适用性检查。音频组既有补丁使用构建展开目录 `kits/elish`，`-p3 --directory=package` 将其映射到设备源码。

```sh
git apply --check /path/to/cpu-thermal-90-95-84.patch
git apply --check -p3 --directory=package /path/to/v4-audio-timing.patch
```

| 已交付补丁 | SHA-256 |
| --- | --- |
| `cpu-thermal-90-95-84.patch` | `21e583d43c3135826920c72335f92441ac00b189eca448103ccd46bd75fc8372` |
| `v4-audio-timing.patch` | `3925410d70ad22201590948494febee0af66222958e29bcc752879ff926e4a66` |

原有 ARM64 编译记录验证了音频探针及温控常量改动。新写的驱动补丁待设计确认，范围为异步功放控制及 APR 唤醒修复、CPU 与内存遥测、SMB5 只读诊断。供电端能力、故障窗口内的系统压力与声音波形，以及 90/95/84 °C 的板上行为仍待测量。

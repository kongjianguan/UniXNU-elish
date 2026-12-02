# Elish PM8150B USB 输入限流

2026 年 11 月 30 日。目标设备为 Xiaomi Pad 5 Pro Elish，iPadOS 17.7.11（`21H461`）。补丁以 `wt-b2-persist` 的 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 为基线，已合入 39 寄存器遥测。直接应用这一份补丁即可。写入路径由启动参数 `elish-battery=1 elish-smb5-icl=1` 启用，默认运行电池遥测。 [合并补丁](battery-smb5-icl-fix.patch) · [遥测基线](../audio-power-impl/battery-smb5-diag.patch)

## 真机数据和寄存器依据

`hil-run1` 三轮共读取 117 项，三轮读数一致。两块电池的净电流分别为 `+63`、`−484` 和 `−527 mA`。此前的 v4 交互采样曾到 `−1323 mA`。`CHGR=FULLON_CHARGE` 和充电使能位说明充电器处于充电阶段，系统负载仍可使电池净放电。`0x1370` 与 `0x1108` 都指向 500 mA 限流。若 VBUS 为 5 V，该配置对应约 2.5 W 的输入功率上限。采集没有直接测量输入电压、电流或 PD 合约，500 mA 上限的设置来源也未确定。 [真机报告](../hil-run1/REPORT.md) · [寄存器 CSV](../hil-run1/run-output/smb5-registers.csv) · [v4 交互采样](../perf-audio-power/REPORT.md#L42)

| 地址 | 真机值 | 依据和补丁行为 |
| --- | --- | --- |
| `0x1310` `USBIN_INT_RT_STS` | `0x10` | bit 4 插入置位，bits `3:0` 的 OV、UV、VASHDN、塌陷均清零。 |
| `0x1509`、`0x150B`、`0x150D` | `0x23`、`0xAB`、`0x04` | 状态机已附着。`0x150B & 0x59 = 0x09` 表示 CC 已附着、去抖完成、本机为受电端、VBUS 错误清零。方向取 bit 1。`0x150D & 0x03 = 0` 排除 legacy 和 noncompliant 标记。 |
| `0x1506` `TYPE_C_SNK_STATUS` | `0x02` | 以 `0x7F` 掩码判定供电端类型。只接受 `0x04`（Rp 1.5 A）或 `0x02`（Rp 3 A），两种均将配置上限设为 1.5 A。默认 Rp、短路标记、调试附件和多位组合都无法通过。 |
| `0x1307`、`0x1308` | `0x11`、`0x01` | APSD 完成位和枚举完成位置位，APSD 结果为 SDP。此路径只处理已观测到的 SDP 情形。 |
| `0x110B`、`0x1340` | `0x95`、`0x00` | USB 输入已被选中、有效、未暂停。`USBIN_CMD_IL` 的 bit 0 是暂停命令，只读取。 |
| `0x1342`、`0x1365`、`0x1366` | `0x00`、`0xB5`、`0x03` | Android `SW_OVERRIDE_HC_MODE` 要求的三个位置已正确配置。`CMD_ICL_OVERRIDE.bit0=0`、`ICL_OVERRIDE_AFTER_APSD.bit4=1`、`USBIN_MODE_CHG.bit0=1`。补丁验证这些位后才提流。 |
| `0x1362` `USBIN_OPTIONS_1_CFG` | `0x18` | 该寄存器承载 BC1.2 和 HVDCP 检测配置，只保留遥测。`USBIN_ICL_OPTIONS` 位于 `0x1366`。 |
| `0x1370` `USBIN_CURRENT_LIMIT_CFG` | `0x0A` | PM8150B 从 0 开始，每步 50 mA。`0x0A` 为 500 mA，`0x1E` 为 1500 mA。唯一允许写入的 SMB5 地址，写后经观察通道读回。 |
| `0x1106`、`0x1107`、`0x1108`、`0x110A` | `0x0A`、`0x0A`、`0x0A`、`0x41` | `0x1108` 是 AICL 稳定后的限流值，`0x110A.bit0` 为 AICL 完成，bit 6 为软限流。开始提流前要求 AICL 已完成且稳定值等于 500 mA，避免盖掉已降至更低的当前输入能力。 |
| `0x1380`、`0x1381`、`0x1384`、`0x1661` | `0xD4`、`0x00`、`0x00`、`0x02` | 要求 `0x1380 & 0x94 = 0x94`，即 AICL、周期重跑、塌陷暂停都开启。阈值、周期和 AICL 命令 `0x1644` 保持硬件当前设置。Android 的正常 HC 路径跳过手动重跑。 |
| `0x1006`、`0x100B`、`0x1042`、`0x1043` | `0x03`、`0x99`、`0x01`、`0x00` | 全速充电阶段、全速使能、充电命令已开启、暂停命令清零。用于解释基线遥测。 |
| `0x1007`、`0x100D`、`0x1607–0x160A` | `0x08`、`0x00`、全零 | 电池过压、JEITA 软硬温控以及芯片、外壳、连接器、次级充电器的上限和关闭保护作为只读检查。 |

Android `smblib_set_icl_current()` 对默认 Rp、legacy 或 Micro-USB 的 SDP 走 USB51 档位。对有效高 Rp 的 Type-C SDP 可走 HC 路径，经 `smblib_set_charge_param()` 整字节写 `0x1370`。Xiaomi 的 `update_sw_icl_max()` 另有 USB 枚举和电流投票逻辑，PD 生效时由 PD 控制 ICL。补丁以 Elish 当前的 SDP 配置为触发范围，使用 CC 所公布的电流档位，并保留 AICL 等硬件保护。 [Android 寄存器](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-reg.h#L214) · [Android HC 配置](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L175) · [Android 设置流程](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L1866) · [Android 电流投票](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L9144) · [PM8150B 参数](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/qpnp-smb5.c#L126) · [Android AICL 初始化](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/qpnp-smb5.c#L4181)

`0x150B=0xAB` 含 bit 7，参考头文件定义为原始水检测状态。Elish Android 的板级配置有 `qcom,lpd-disable`。对于启用液体检测的设备，参考驱动的 `smblib_lpd_ra_open_work()` 在 CC 已完成去抖时退出该检测流程，确认液体还需状态机和 SBU 电阻测量。补丁按已附着规则使用原始位，并继续要求有效 Rp、标准线缆和无 VBUS 错误。板上三次 bit 7 置位的物理原因仍待确认。 [Elish Android 设备树](../../mac-hil/runs/b2.3-power-ux/work/ref/elish-active.dts#L4618) · [Android Type-C 解码](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L6012) · [Android 水检测处理](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-lib.c#L12127)

## 写入和撤销条件

- 写入前要求连续八次一致的 Rp 和方向，目标采样间隔为 20 ms。最后一次检查 AICL 已完成、稳定限流为 500 mA，再读取 Rp 和连接状态。仅在执行环境拥有 USBIN PPID `0x0213` 的写通道，且当次 `0x1370` 仍等于 `0x0A` 时写入 `0x1E`。
- 调高后立即再检查连接。处于调高状态时每轮检查 Rp、方向、供电状态、AICL 配置及温控。Rp 从 3 A 降到 1.5 A 时，现有上限仍在公布范围内。Rp 降到默认档、拔线、输入故障、配置被改动或 SPMI 读取失败时撤销本次提流。异常触发撤销后等待完整拔线，防止同一次连接反复提流。
- 写入结果异常时，即使总线返回失败也跟踪已尝试的写入。撤销时在读到 `0x1E`、`0x0A` 或读取失败的情况下写回基线 `0x0A` 并校验读数，防止提流命令超时后才完成。其他已读出的限流值交由设置该值的一方控制。恢复失败后，监控线程在系统运行期间继续尝试降流，写入错误锁定本次启动的提流路径。
- 睡眠、关机和重启由 XNU 优先电源通知同步发起撤销。电源通知与限流线程共用互斥锁，收到唤醒通知后重新累计稳定样本。采样使用 XNU 的高优先级等待计时器。USB-IF Type-C R2.0 §4.5.2.3 和表 4-29 要求随 Rp 降档降低电流，`tSinkAdj` 上限为 60 ms。20 ms 是软件定时目标，调度、SPMI 传输和 PMIC 实际降流延迟须实机测量。 [USB-IF 表 4-29](work/usb-type-c-r2.0.pdf#page=237) · [XNU 电源通知](work/IOPMrootDomain.cpp#L893)

离线检查验证了旧采集的三个独立快照各通过 22 项静态检查。三个快照之间的采样间隔为 10 秒，因此这些数据无法替代程序要求的连续 20 ms 样本。目标是提高配置上限，AICL 仍可选择更低的电流。 [静态核验记录](work/evidence/capture-check.json)

## WSL 隔离编译

在 `LAPTOP-MISAKA` 的 WSL 中使用 `/opt/unixnu-linux/llvm/bin/clang-24` (`24.0.0git`，LLVM `58c46bae21181fb4240cf964461bea738d96d50e`)。编译沿用 v4 `IOPlatformExpert.cpo.json`、XNU 头文件以及 `build-sheng-source-drivers.py` 的参数，启用 `-Wall -Wextra -Werror`，沿用 v4 的指定警告抑制项。编译输入为从基线独立检出后应用最终补丁得到的真实源文件和头文件。WSL 使用 `unshare -Urnm --propagation private`，把原工作树绑定为只读，将源码和对象文件放在原工作树外的独立目录。记录中的原工作树 HEAD、Git 状态及五个输入文件的 SHA-256 在前后完全一致。 [构建机凭据](work/evidence/build-host.json) · [可复现构建脚本](work/verify-build.py) · [WSL 构建脚本](work/compile-on-build-host.py)

| 编译对象 | 错误 | 警告 | 补丁版对象 SHA-256 |
| --- | ---: | ---: | --- |
| `ButtonProbe.cpp` | 0 | 0 | `1694edfccc5fdfc6a419090e1ebaac82be71aa41566d4bdcade0c593df143190` |
| `ElishBattery.cpp` | 0 | 0 | `4dfc16b33b0ed96450cd90e5cf9d18432ae080679b7b81650e6c55f1b9043427` |

原版和补丁版四次编译均返回 `0`，编译器标准错误均为 0 字节，全部生成 arm64 Mach-O 可重定位对象。八个新增 XNU 引用在 v4 内核对象中均有定义，新增的 `_elish_power_spmi_set_usb_icl` 由补丁中的 `ButtonProbe.o` 提供。原有导出符号均保留。反汇编确认写入数据只选 `0x0A` 或 `0x1E`，单字节 SPMI 写命令的偏移为 `0x70`。最终补丁通过 `git apply --check --index`、实际应用和 `git diff --check`。 [按钮编译凭据](work/evidence/patched/ButtonProbe.json) · [电池编译凭据](work/evidence/patched/ElishBattery.json) · [符号比较](work/evidence/symbol-delta.json) · [写入反汇编](work/evidence/usb-icl-write.asm#L154)

补丁 SHA-256 为 `75415c0711af11bee1efa05f470f2806d396bdd2bab66bb9d05f91bdd1663ddb`。

## 实机验证边界

本次运行范围为补丁应用、旧采集静态复核和 WSL 对象编译。真机仍需确认 USBIN 写通道权限、`0x1370=0x1E` 后 `0x1108` 是否回升、VBUS 电流及电池净电流、Rp 降档与拔线的实际降流时序和睡眠后恢复。正常电源通知覆盖有序关机与重启。突然复位、看门狗复位或总线完全不可访问时，软件恢复写入无从保证，PMIC 配置是否跨复位保留也未测量。当前写入路径以显式启动参数限定在受控运行中。

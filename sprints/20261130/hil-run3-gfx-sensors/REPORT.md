# Elish HIL Run 3

2026 年 11 月 30 日，Xiaomi Pad 5 Pro `551038f4`，iPadOS 17.7.11（`21H461`）。

## 发布关卡

| 关卡 | 结果 | 证据 |
| --- | --- | --- |
| Stage 1 | `PASS (0 blocks)`，450 项通过。 | [预检报告](review-input/images/preflight/report.md#L3) · [执行日志](stage1-final.log#L2) |
| Stage 2 | 指定模型的两次独立只读会话均在服务端调用阶段中止，裁决文件为空。 | [首次会话](stage2.log#L25) · [重试](stage2-retry.log#L25) |
| Stage 3 | 候选镜像、配方和工作树已复核。正式关卡等待 Stage 2 裁决，Windows 暂存目录尚未创建。 | [本机审查材料哈希](review-packet.sha256) · [WSL 哈希复核](preboot-state.log#L5) · [暂存状态](preboot-state.log#L8) |

两次会话均指定 `auto/deepseek-v4.1-flash`、`ultra`、`--sandbox read-only` 和 `--disable async_compaction`。CodeArts 返回 `TM.00001050`，表示积分耗尽。WorkBuddy 已配置的两个账号均用完该模型额度，配额记录显示最早于北京时间 **2026 年 12 月 1 日 02:48:39** 重置。 [会话配置](stage2.log#L3) · [路由记录](stage2-router-evidence.txt) · [配额记录](stage2-quota.json)

## 镜像构建

- 内核在 WSL 的 `wt-b2-persist/build/sprint-hil-03` 隔离目录完成重编译和链接。基线 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。内核和 addon 构建使用 `unshare -Urnm --propagation private`，原始输入以只读方式挂载。保留了 Run 2 的温控、Wi-Fi 接口通知和安全诊断、音频 APR 与异步功放、SMB5 补丁。 [内核构建](build-final.log) · [补丁应用](review-input/patch-application.log) · [构建凭据](review-input/images/build-receipt.json)
- 四份传感器补丁按交付顺序应用。完整编译发现传感器和蓝牙补丁同时修改 XNU 的 `elish_launchd_policy_prepare()`，在隔离目录内合并为按传感器模式启用 `locationd`、按蓝牙就绪状态启用 `bluetoothd`。Wi-Fi 安全诊断的一处补丁位置偏移两行，逆向应用检查通过。链接后的 SLPI DMA 在扫描 SMMU 之前调用共用的 `elish_apps_smmu_lock()`。 [完整差异](review-input/integration.diff) · [位置偏移](review-input/patch-application.log#L75) · [合并后的 XNU 函数](review-input/linked/source-context.txt#L1) · [实际链接调用](review-input/linked/sensors.asm#L59)
- 从已核对 SHA-256 的 B2.5 Sensors R3 镜像提取并校验 44 个 SLPI 文件。打包后的引导配置为 943 字节，含 `t970-sensors=20`、`elish-haptics=1`、`elish-smb5-icl=1`、`elish-gui-probe-seconds=300` 和 `data-persist=2`。预检确认保留 Run 2 的引导固件、ADT、文本修正列表、Data 种子和其余引导参数。 [引导配置](review-input/images/unixnu.toml#L13) · [打包凭据](review-input/images/pack-receipt.json) · [SLPI 文件与哈希](review-input/images/addon-receipt.json)
- addon 使用通过 `codesign --verify --strict` 的图形 bundle 和 `adrenoprobed`。信任缓存增加插件 CDHash `0a0f184695ae24b87ef1952d4b000b99a4b64fed` 和守护进程 CDHash `11009900fee2780b253d1cfb520a4199d28bc61c`。Turnip 与 Run 2 逐字节相同，CDHash 为 `1eeb828b66952126485fcd96e5a772bf9313a4c9`。图形补丁包含 Apple1/Apple2 例外、完成状态检查、统一 IOSurface 范围，以及 `NativeAdrenoMetal.trace/state-<pid>.log`。 [签名验证](graphics-signature.log) · [CDHash](review-input/images/addon-receipt.json) · [图形补丁](review-input/graphics-widgets.patch)

| 文件 | SHA-256 |
| --- | --- |
| Run 3 候选镜像 | `77fc0b1e65043829509a37a58661468e7905a8439b25773aca7fdc123a999bda` |
| Run 2 实机基线 | `516a830a62333468c934be2595224a557827f8c0c96488e379c85c805a98db0b` |
| Run 3 内核 | `17ee59df8f3540379855581e431e77a15ac519e57757f79f34ed2fc1291f7a3f` |
| Run 3 发布配方 | `7a114b8116aab72776d1b6b0bd08233b3807fa2f43c3d5a6a442d5476d66f0bb` |

## 真机验收

Windows 设备查询识别 `551038f4` 处于 Fastboot。Run 3 临时启动次数为 **0**，启动记录和串口采集目录均未生成。本轮分区刷写次数为 **0**。原发布工作树状态为空，核心仓库暂存区为空，核心未暂存差异 SHA-256 保持为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`。 [工作树检查](preboot-state.log#L1) · [启动和采集状态](preboot-state.log#L7) · [设备状态](preboot-state.log#L10)

| 验收项目 | Run 3 证据状态 |
| --- | --- |
| `t=297` 无崩溃，`fastboot_back=True` | 无本轮 `usb-live.log` 或 `run-meta.txt`，待真机验证。 |
| SLPI 加速度计、陀螺仪、光感与音频、蓝牙、Wi-Fi 并行运行 | 已验证 SLPI 共用 SMMU 分配锁的链接结果。各设备的实际 bank 编号、CB6 冲突和运行时存活待验证。 |
| Haptics 探测 | 内核强链接 `elish_haptics_start`。SPMI 寄存器读回和探测完成标记待验证。 |
| `backboardd` / `SpringBoard` 加载新版 Metal | 已校验镜像内的插件、资源签名和信任记录。逐进程加载、`clients=12`、`accepted>0` 和 `bad=0` 待验证。 |
| SMB5 1500 mA 与净充电 | 已校验引导参数和内核遥测标记。1500 mA 配置读回、两路电池电流及稳态净充电待验证。 |

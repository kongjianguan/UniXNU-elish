# 高优先级上游同步与并行真机验证实测报告

- 会话 `win73pre01`，日期 `20261218`。
- 提交 `e90b2398422f81eaefd677485a1b96fd02239b71`。
- 会话 SHA-256 `31814a034ef93cbe41a6761078a539f7ec45faf1802b5cf2ed1a2841917b9798`。
- 镜像 `.local/images/door-73reuse/door-73reuse-debug-hil.img`。
- 镜像 SHA-256 `5670d5fd95c5af43027fcf399d36ac12405886218adf24cd7c55697cc9fde9c4`。
- 单次窗口至多 900 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 原神开门动画使用 R45 的 900 秒看门狗，确认画面出现后连续观测 300 秒，分别记录游戏渲染帧、合成帧和面板刷新次数。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

本场止于启动前的来源核对，未执行临时启动。`P0-UPSTREAM-GFX` 和 `P0-UPSTREAM-CORE` 均未验收。没有本场串口日志、截图、应用帧或自动恢复记录，`results.json` 保留空的观测和恢复字段。只读 `finalize` 未通过，不写回 DAG。

Windows 直连设备 `551038f4`，产品 `elish`，USB `18d1:d00d`。`preflight upstream` 返回 `go=true`、`boot_authorized=false`。以干净的 `e90b239` 运行 `tier_2 pre_review`，状态、补丁、Stage 3、文档、DAG 和回归测试全部通过，补丁 198/198。随后建档。本地证据在 `.local/images/door-73reuse/win73pre01/`，含 `live-preflight.json`、`status.json`、`pregate.json` 和 `gate.log`。回执 SHA-256 为 `da1fb897d17e8b58e9f3f75ab937cfee35823f4b870a7d33eced6d89d7cee9ce`。

单独调用 `scripts/wsl/windows_hil.py` 的 `check_run` 在 `tools/adrenoprobed/TextureResidency.mm` 处拒绝。该旧文件在 `18d8532` 可取，不能填入当前源码冒充本次构建。完整来源另缺旧镜像和五份原始配套文件，见[本机复核](../windows-hil/REPORT.md)。本场没有向 `C:\hil-staging` 传输镜像，不存在要清理的本场候选或应释放的设备锁。此会话和门禁不可用于下一场。

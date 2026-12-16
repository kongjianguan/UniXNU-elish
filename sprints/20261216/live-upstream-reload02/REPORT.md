# 高优先级上游同步与并行真机验证实测报告

- 会话 `reload02`，日期 `20261216`。
- 提交 `49b80e8b40d9a5b51a686e9154b376128a64d4c2`。
- 会话 SHA-256 `436f9a94e74b729a8a195c4448ee4a73d755efe46bfe0f0ba241931eeb43276a`。
- 镜像 `.local/images/hotapp02/hotapp02-debug-hil.img`。
- 镜像 SHA-256 `bdcba4be82437583321726465e3e94bd4a385b7195083ac012bc4ad071e1b80c`。
- 单次窗口至多 300 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

监测应用完成同次开机热更新、提交和手动回滚，三个阶段均收到采集样本。

启动会话 `BA8757BE-CD90-46D7-9F66-91FC050FEACC`，采集服务 PID 239，应用进程依次为 [271, 305, 324]，确认样本序号为 [2, 6, 50, 54, 68, 72, 92, 96]。从临时启动完成到自动返回 fastboot 用时 346.805 秒，重新核实了设备序列号、型号和 USB 标识。

`P0-HIL-PIPELINE` 整体验收为 FAIL。本次仅验证监测应用热更新，完整队列利用率、受控提前重启和动态调参未覆盖。串口记录包含看门狗启用、300 秒采样和到期信息，缺少最早的 APSS 交接及启动时长两行。

原始串口记录与截图保存在 `.local/gfx-hil/reload02/`。各项证据摘要见 `results.json`。

- `pregate.json`
- `console.log`
- `boot.log`
- `timing.json`
- `events.jsonl`
- `transaction/apply.json`
- `transaction/before-status.json`
- `transaction/before.json`
- `transaction/before.png`
- `transaction/clean.json`
- `transaction/committed-status.json`
- `transaction/committed.json`
- `transaction/committed.png`
- `transaction/companion.json`
- `transaction/manifest.json`
- `transaction/manifest.sig`
- `transaction/package.json`
- `transaction/restored-status.json`
- `transaction/restored.json`
- `transaction/restored.png`
- `transaction/rollback.json`
- `transaction/verified.json`

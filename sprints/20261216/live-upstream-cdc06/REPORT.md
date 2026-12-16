# 高优先级上游同步与并行真机验证实测报告

- 会话 `cdc06`，日期 `20261216`。
- 提交 `379a30906ed994801cb89671966810afb739433c`。
- 会话 SHA-256 `d3fc29409d9d53b442607726094ad2adb691edb91c7b5c8a367ba4cf0de61b99`。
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


P0-HIL-PIPELINE 验收结果为 FAIL。提前重启、自动归还和完整遥测通过。服务首次自检未收到完整 XPC 回复，队列停止，未执行更新。

通过同一场次的 TCP 连接重新读取注册和采集状态。冷启动和热启动的应用 PID 均为 374，确认序号为 216 和 236。悬浮窗从关闭到开启再关闭，刷新间隔从 500 毫秒调整至 250 毫秒后恢复，确认序号递增至 300。

主场原始串口和移除无线设备信息的逐行遥测均通过 check_telemetry。原件路径和摘要见 originals.json，保留每行原始字节。前置检查与来源见 preflight.json 和 sources.json。

- `pregate.json`
- `queue.jsonl`
- `status.json`
- `early/boot.log`
- `early/first-open.json`
- `early/timing.json`
- `early/requests.jsonl`
- `early/events.jsonl`
- `early/before-boot.json`
- `early/controlled.log`
- `boot.log`
- `first-open.json`
- `timing.json`
- `requests.jsonl`
- `events.jsonl`
- `before-boot.json`
- `telemetry.log`
- `originals.json`
- `first-check.txt`
- `startup.png`
- `springboard.json`
- `failure.log`
- `verified.json`
- `continued/003.txt`
- `continued/009.txt`
- `continued/cold.png`
- `continued/017.txt`
- `continued/warm.png`
- `continued/019.txt`
- `continued/settings.png`
- `continued/027.txt`
- `continued/030.txt`
- `continued/changed.png`
- `continued/034.txt`
- `continued/reset.png`
- `continued/039.txt`
- `continued/complete.png`
- `continued/requests.jsonl`
- `continued/timing.json`
- `continued/boot.log`
- `continued/registration.json`
- `continued/cold.json`
- `continued/warm.json`
- `continued/initial.json`
- `continued/active.json`
- `continued/changed.json`
- `continued/reset.json`
- `continued/off.json`

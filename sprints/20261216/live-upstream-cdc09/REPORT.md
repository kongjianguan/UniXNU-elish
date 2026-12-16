# 高优先级上游同步与并行真机验证实测报告

- 会话 `cdc09`，日期 `20261216`。
- 提交 `d31d083a543050d1edb12a6f1f66ef2fd6228170`。
- 会话 SHA-256 `f77c13864e97e2c1b22d5f0788c24ea313c9937b260bc031e539ef122aca9657`。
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


P0-HIL-PIPELINE 验收结果为 FAIL。提前重启成功，第二场的历史复算工具因旧场次遥测错误文本变化而停止。未执行更新，设备按时自动归还。

在相同启动会话中经 TCP 关闭 inventory 窗口。刷新用户应用索引前后各 189 项且摘要相同。服务两次自检未收到完整 XPC 回复，随后注册成功，保留冷启动和热启动观测。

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
- `component.log`
- `failure.log`
- `startup.png`
- `early/inventory.png`
- `observed/boot.log`
- `observed/inventory-before.json`
- `observed/requests.jsonl`
- `observed/timing.json`
- `observed/003.txt`
- `observed/end.png`
- `probe/boot.log`
- `probe/cold.json`
- `probe/inventory-after.json`
- `probe/inventory-before.json`
- `probe/queue.jsonl`
- `probe/registration.json`
- `probe/requests.jsonl`
- `probe/springboard.json`
- `probe/timing.json`
- `probe/warm.json`
- `probe/startup.png`
- `probe/011.txt`
- `probe/020.txt`
- `probe/022.txt`
- `probe/024.txt`
- `probe/028.txt`
- `probe/029.txt`
- `probe/030.txt`
- `probe/cold.png`
- `probe/036.txt`
- `probe/037.txt`
- `probe/038.txt`
- `probe/warm.png`

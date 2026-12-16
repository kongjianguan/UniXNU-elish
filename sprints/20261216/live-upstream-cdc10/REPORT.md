# 高优先级上游同步与并行真机验证实测报告

- 会话 `cdc10`，日期 `20261216`。
- 提交 `d31d083a543050d1edb12a6f1f66ef2fd6228170`。
- 会话 SHA-256 `e94c6403f815dcbf7938a6fa90485fcd4d14c7be5580ccb2ac24debef61a0455`。
- 镜像 `.local/images/hotapp02/hotapp02-debug-hil.img`。
- 镜像 SHA-256 `bdcba4be82437583321726465e3e94bd4a385b7195083ac012bc4ad071e1b80c`。
- 单次窗口至多 300 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [x] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [x] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

P0-HIL-PIPELINE 验收结果为 PASS。提前重启和看门狗自动归还各完成一次，队列利用率 91.7165%，任务丢失、违规更新和归还失败均为 0。应用从 1.0 更新到 1.1 并恢复 1.0，采集服务 PID 307 保持不变。

## 设备和时间线

仅验收本节点。两次均在 Mac 独占设备后使用同一份带看门狗的调试镜像临时启动，未刷写分区。门禁检查了全部 157 个补丁。每次均在启动前和归还后核实同一序列号、产品 elish 及 USB 标识 18d1:d00d。USB 与加密 TCP 在每次启动后均收到探测回复，两个启动 UUID 不同。

- 提前重启场 cdc10early 的 inventory 窗口已结束，唯一的 reboot 请求收到 orderly reboot。首次打开有 1020 字节等待读取，两行区间为 `[137,201)` 和 `[201,239)`。最后采样 t=75，启动成功后 99.966261 秒回到 fastboot。
- 完整场 cdc10 覆盖 inventory、cold、warm、hotupdate 四个窗口，记录唯一到期事件，未发送重启请求。首次打开有 1020 字节等待读取，两行区间为 `[70,134)` 和 `[134,172)`。最后采样 t=300，启动成功后 346.700708 秒回到 fastboot。
- 原始串口在 `.local/gfx-hil/cdc10early/console.log` 和 `.local/gfx-hil/cdc10/console.log`。两份归档仅移除无线设备信息，每行换行符保留。原始文件路径和摘要见 originals.json。来源和预检见 sources.json 与 preflight.json。
- 单调时钟从队列登记到分析完成共 497.092633 秒。设备占用 455.915759 秒，从每次启动命令调用计至归还后身份复核。有效测试阶段合计 228.457987 秒，其他占用 227.457773 秒，设备空闲 41.176874 秒。构建、计划校验、历史恢复分析和设备运行同时进行 35.688 毫秒。各阶段耗时见 measurement.json。

## 应用和采集

事务 `hu-20261216-091046-e284bb98`。应用 PID 依次为 [356, 367, 375]，同一启动 UUID 为 `BA1E954E-4C76-4FCC-9DFC-41EA3CD08F67`，八次确认序号为 [73, 77, 107, 111, 123, 127, 146, 150]。验证所有者签名、代码身份、路径、版本及服务凭据后，应用目录原子交换。激活、提交、回滚及清理均有设备回执。自动恢复使用 [reload01 的实际激活失败](../live-upstream-reload01/verify01/failure.json)和恢复后的样本独立复算。服务及其他组件没有执行替换。重启范围见[组件说明](../hil-pipeline/REPORT.md)。

- 冷启动的应用 PID 356，打开请求 384.889 毫秒。窗口 2432.722 毫秒，38 个帧间隔，平均 37561 微秒，最长 372976 微秒，按时 10 个，错过 134 次刷新。
- 热启动的应用 PID 356，打开请求 113.692 毫秒。窗口 2139.743 毫秒，33 个帧间隔，平均 51114 微秒，最长 523915 微秒，按时 1 个，错过 167 次刷新。
- 打开请求时长为主机从发出命令到收到回复的间隔。帧窗口包含命令后的两秒观察时间，按显示完成事件计算，未测量应用首次可交互时间。
- 悬浮窗从关闭到开启再关闭，刷新间隔依次为 [500, 500, 250, 500, 500] 毫秒，采集确认序号为 [28, 47, 156, 185, 194, 204, 215, 221, 253, 285, 317]。最终恢复原设置。
- 场内核对了 189 项应用，桌面进程连续六次读到 PID 290。启动稳定性由 BOOT-STABILITY 节点单独验收。

## 证据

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
- `early/online.json`
- `early/inventory-before.json`
- `early/replies/002.txt`
- `early/replies/003.txt`
- `early/early.png`
- `early/replies/022.txt`
- `early/replies/024.txt`
- `early/replies/025.txt`
- `boot.log`
- `first-open.json`
- `timing.json`
- `requests.jsonl`
- `events.jsonl`
- `before-boot.json`
- `telemetry.log`
- `online.json`
- `replies/002.txt`
- `replies/003.txt`
- `startup.png`
- `replies/030.txt`
- `replies/038.txt`
- `replies/040.txt`
- `replies/042.txt`
- `replies/044.txt`
- `replies/045.txt`
- `replies/047.txt`
- `replies/048.txt`
- `replies/049.txt`
- `replies/050.txt`
- `cold.png`
- `replies/052.txt`
- `replies/055.txt`
- `replies/056.txt`
- `replies/057.txt`
- `replies/058.txt`
- `warm.png`
- `replies/060.txt`
- `replies/061.txt`
- `restored.png`
- `replies/064.txt`
- `replies/065.json`
- `replies/066.json`
- `replies/067.txt`
- `replies/068.txt`
- `replies/069.json`
- `replies/070.txt`
- `settings.png`
- `replies/072.txt`
- `replies/073.json`
- `replies/074.txt`
- `replies/075.txt`
- `changed.png`
- `replies/077.json`
- `replies/078.txt`
- `replies/079.txt`
- `reset.png`
- `replies/081.txt`
- `replies/082.json`
- `replies/083.txt`
- `replies/084.txt`
- `replies/085.json`
- `replies/086.json`
- `replies/088.txt`
- `replies/090.txt`
- `replies/092.txt`
- `replies/094.txt`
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
- `samples/active.json`
- `samples/changed.json`
- `samples/cold.json`
- `samples/initial.json`
- `samples/inventory-after.json`
- `samples/inventory-before.json`
- `samples/off.json`
- `samples/processes.json`
- `samples/registration.json`
- `samples/reset.json`
- `samples/springboard.json`
- `samples/steady-87.json`
- `samples/steady-89.json`
- `samples/steady-91.json`
- `samples/steady-93.json`
- `samples/warm.json`
- `originals.json`
- `build.log`
- `dag.log`
- `recovery.json`
- `verified.json`
- `packed.json`
- `policy.json`
- `signing.json`
- `parallel.json`
- `analyze-history.json`
- `measurement.json`

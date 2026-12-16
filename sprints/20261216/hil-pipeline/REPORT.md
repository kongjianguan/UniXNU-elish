# Mac 串口首次接收与 P0-HIL-PIPELINE 真机验证

## 完整队列 cdc10

2026 年 12 月 16 日在 Xiaomi Pad 5 Pro 上执行 [upstream 实测](../live-upstream-cdc10/REPORT.md)。[建档](../live-upstream-cdc10/session.json)使用提交 `d31d083` 的计划和设备客户端，套件时长上限 600 秒，候选为已验证的 300 秒 `hotapp02-debug-hil.img`。主机使用同一物理设备锁、仓库磁盘独占预留和两次启动前的全仓状态复查。[七项门禁](../live-upstream-cdc10/pregate.json)通过，封闭清单 157/157。两次均使用临时启动。设备每次返回均复核序列号、产品 elish 和 USB 标识 `18d1:d00d`。

| 场次 | 两行所在的字节区间 | 首次积压 | 末次采样 | 启动成功至归还 | 证据 |
| --- | --- | --- | --- | --- | --- |
| cdc10early | `[137,201)`、`[201,239)` | 1020 | 75 秒 | 99.966 秒 | [串口](../live-upstream-cdc10/early/controlled.log) · [截图](../live-upstream-cdc10/early/early.png) · [受控重启](../live-upstream-cdc10/early/boot.log) |
| cdc10 | `[70,134)`、`[134,172)` | 1020 | 300 秒 | 346.701 秒 | [串口](../live-upstream-cdc10/telemetry.log) · [截图](../live-upstream-cdc10/transaction/committed.png) · [自动归还](../live-upstream-cdc10/boot.log) |

第一场在清单窗口结束后请求重启，得到 `orderly reboot`。第二场取得不同的启动 UUID，USB 和加密 TCP 均重新连接。第二场没有主机重启请求，记录唯一的到期事件，原件和归档均通过 `check_telemetry`。GPU 和 SMMU 故障均为 0。原始路径为 `.local/gfx-hil/cdc10early/console.log` 与 `.local/gfx-hil/cdc10/console.log`，详见[原件清单](../live-upstream-cdc10/originals.json)。

按[队列事件](../live-upstream-cdc10/queue.jsonl)的单调时钟计算，登记到最终分析完成共 497.092633 秒，包含 31.956036 秒前置门禁、两次启动前复查和全部等待。两次从发出临时启动命令到复核归还身份合计 455.915759 秒，利用率 **91.7165%**。任务丢失、违规更新、归还失败均为 0。设备空闲 41.176874 秒。占用时间内有效测试 228.457987 秒，启动、等候看门狗与归还等其他占用 227.457773 秒。不同阶段按未舍入的纳秒值计算。

首次启动期间，[编译应用](../live-upstream-cdc10/build.log)、DAG 校验、恢复分析与真机运行重叠 35.688 毫秒。第二次启动期间分析第一场串口，并行完成[策略、签名和历史原件核对](../live-upstream-cdc10/parallel.json)。[实测值](../live-upstream-cdc10/measurement.json)逐项符合节点规则。[预核验](../live-upstream-cdc10/checked.json)与[正式写回](../live-upstream-cdc10/finalize.json)仅涉及 P0-HIL-PIPELINE，登记 123 份证据，没有新增就绪节点。

## 应用更新、采集与启动

新签发的[事务](../live-upstream-cdc10/transaction/apply.json)为 `hu-20261216-091046-e284bb98`。依次查询状态、创建事务、上传并复核摘要、准备、激活、确认采集、提交、回滚和清理。应用包由所有者签名，核对代码签名、路径、版本、配对服务和运行中进程身份。[目录交换](../../../tools/adrenoprobed/ElishHotUpdate.inc)使用 `renamex_np` 的 `RENAME_SWAP`，交换后同步目录。应用 1.1 未预装进启动信任模块。实际环境、系统支持要求和授权细节见[热更新报告](../hotupdate/REPORT.md)。

| 阶段 | 版本 | 应用 PID | 确认序号 |
| --- | --- | --- | --- |
| [更新前](../live-upstream-cdc10/transaction/before.json) | 1.0 | 356 | 73、77 |
| [激活后](../live-upstream-cdc10/transaction/apply.json) | 1.1 | 367 | 107、111 |
| [提交后](../live-upstream-cdc10/transaction/committed.json) | 1.1 | 367 | 123、127 |
| [回滚后](../live-upstream-cdc10/transaction/restored.json) | 1.0 | 375 | 146、150 |

四个阶段共用启动 UUID `BA1E954E-4C76-4FCC-9DFC-41EA3CD08F67`，采集服务 PID 307 和采集会话均未变化。回滚恢复原应用文件摘要、路径和容器。[实际激活失败](../live-upstream-reload01/verify01/failure.json)及[自动恢复后的采集](../live-upstream-reload01/recovered.txt)来自 reload01，由当前队列独立复算。手动回滚在 cdc10 实际执行。

| 组件 | 更新生效所需操作 |
| --- | --- |
| ElishPerformance.app | 仅重启应用，本次完成实测 |
| elish-performanced | 重启服务并重新连接 XPC |
| adrenoprobed | 由 launchd 重启服务后重新连接 |
| ElishForecast | 重启天气应用，主屏小组件需重启 SpringBoard |
| NativeAdrenoMetal 及内置转译器 | 整体替换签名包，按使用场景重启设置、游戏、天气或 SpringBoard |
| 内核、驱动、启动参数 | 重启设备并载入对应镜像 |

[本次设备清单](../live-upstream-cdc10/online.json)中应用和采集服务通过身份检查，后者没有替换。调试服务、天气扩展和 Metal 包的签名检查返回 `-66996`，未获准更新。

桌面进程反复退出时刷新一次 UID 501 的应用索引，前后 189 个标识符及路径排序后的摘要一致。随后连续六次读到 PID 290。两次 XPC 自检未收到完整回复，等待注册完成后才启动应用。该处理只验证当次恢复，连续启动稳定性由 BOOT-STABILITY 验收。

| 启动 | 打开请求耗时 | 窗口 | 帧间隔数 | 平均间隔 | 最长间隔 |
| --- | --- | --- | --- | --- | --- |
| [冷启动](../live-upstream-cdc10/cold.png) | 384.889 毫秒 | 2432.722 毫秒 | 38 | 37.561 毫秒 | 372.976 毫秒 |
| [热启动](../live-upstream-cdc10/warm.png) | 113.692 毫秒 | 2139.743 毫秒 | 33 | 51.114 毫秒 | 523.915 毫秒 |

冷启动前进程列表没有应用，滑动回到桌面后 PID 356 仍在，重新打开时 PID 相同。打开请求计至主机收到回复，显示完成事件窗口含打开后的两秒观察时间。热启动请求返回更快，本次窗口内最长帧间隔更长。单次观测不代表启动延迟分布。

通过真实界面开启悬浮窗，将 500 毫秒间隔[调整为 250 毫秒](../live-upstream-cdc10/changed.png)后[恢复](../live-upstream-cdc10/reset.png)并关闭。三次生效编号为 9、17、24，其他选项保持原值。后续四次采集确认序号为 221、253、285、317。

## 两条早期日志的去向

同一份 `hotapp02` 镜像在 [reload02](../live-upstream-reload02/REPORT.md) 的原始串口从半行 `3-retire]` 开始，后面仍有 `t=0` 和到期事件。主机已在启动前建立采集线程，设备枚举与用户进程打开端口之间存在时间差。USB 配置完成后，设备即可向主机发送数据。

- `.local/images/door-k01/door-k01.source.sha256` 中的 `drivers/ElishUfs/ElishUfs.cpp` 摘要为 `7161425d64340a49ef0c6539b9c8eebaa18b947c843cfaee407c0d576bc99db9`。第 1435 至 1451 行依次输出 APSS 寄存器读回结果和探测时长，均调用 `ramoopsWriteLine`。两条日志使用相同的输出路径，没有单独的日志级别开关。
- Mac 依赖 `.local/elish-display/mac-night-cache/deps/serial/serialposix.py` 为 pySerial 3.5，文件摘要见各场次 `sources.json`。第 344 行在打开串口时调用 `_reset_input_buffer()`，第 677 行执行 `termios.tcflush(fd, TCIFLUSH)`。第 374 行才把 `is_open` 设为真。已经进入主机接收缓冲区的前缀会在第一次读取前被丢弃。
- [串口客户端](../../20261130/hil-run27-hotdebug-gfx/elish_dbg.py) 在提交 `379a309` 中限定了修复范围。仅在 macOS 首次打开、日志为空且 pySerial 仍处于初始化阶段时保留输入，记录端口、单调时钟和 `in_waiting`。重连和显式清空按原行为执行。应用授权、看门狗、内核日志级别和验收规则均保持原样。
- [复算工具](verify.py) 从原始字节定位两条完整行，核对首次积压字节数、事件时钟、USB 就绪时刻和成对的设备身份。读取前两行所在的字节区间为左闭右开。诊断的 12 次启动中，首次积压 688 至 1020 字节，两行的结束位置最迟为第 239 字节。两行均在首次打开时已经到达。重新打开端口或延长结束时的采集时间无法取回已被清空的前缀。

## 诊断记录

每个场次的 `originals.json` 保存原始串口的路径与 SHA-256，以及设备请求、截图等原件的摘要。原始串口位于 `.local/gfx-hil/<场次>/console.log`。提交的串口逐行移除 Wi-Fi 和蓝牙内容，保留换行符。原件和公开版本的完整度量逐项相等。下表的时间从临时启动命令成功返回计至重新核实 fastboot 身份。表内各队列均独立建档并保留 FAIL，未用于写回节点。

| 队列 | 受控提前重启 | 看门狗自动归还 | 实际观察与截图 |
| --- | --- | --- | --- |
| [cdc01](../live-upstream-cdc01/REPORT.md) | [94.718 秒](../live-upstream-cdc01/early/controlled.log) | [346.924 秒](../live-upstream-cdc01/telemetry.log) | 提前场缺少完整帧窗口。[应用](../live-upstream-cdc01/application.png)首次自检时注册尚未完成。 |
| [cdc02](../live-upstream-cdc02/REPORT.md) | 未发出重启请求 | [346.506 秒](../live-upstream-cdc02/telemetry.log) | `cdc02early` [桌面未就绪](../live-upstream-cdc02/startup.png)，等待看门狗。 |
| [cdc03](../live-upstream-cdc03/REPORT.md) | [105.271 秒](../live-upstream-cdc03/early/controlled.log) | [346.686 秒](../live-upstream-cdc03/telemetry.log) | [桌面](../live-upstream-cdc03/startup.png)在加载应用列表时退出，两份[崩溃报告](../live-upstream-cdc03/crashes.json)均指向 `SBApplicationController`。 |
| [cdc04](../live-upstream-cdc04/REPORT.md) | [193.802 秒](../live-upstream-cdc04/early/controlled.log) | [346.729 秒](../live-upstream-cdc04/telemetry.log) | 刷新 UID 501 的应用索引后[显示锁屏](../live-upstream-cdc04/recovered.png)，四份应用清单相同。 |
| [cdc05](../live-upstream-cdc05/REPORT.md) | 未发出重启请求 | [346.739 秒](../live-upstream-cdc05/telemetry.log) | `cdc05early` [桌面反复退出](../live-upstream-cdc05/startup.png)，刷新索引后进程稳定。 |
| [cdc06](../live-upstream-cdc06/REPORT.md) | [100.713 秒](../live-upstream-cdc06/early/controlled.log) | [346.763 秒](../live-upstream-cdc06/telemetry.log) | XPC 首次回复不完整。后续同次启动的[动态调参](../live-upstream-cdc06/continued/changed.png)保留独立的 TCP 记录。 |
| [cdc09](../live-upstream-cdc09/REPORT.md) | [91.359 秒](../live-upstream-cdc09/early/controlled.log) | [346.717 秒](../live-upstream-cdc09/telemetry.log) | 历史检查工具依赖错误消息原文。现场经 TCP 结束采集窗口并验证注册等待和[热启动](../live-upstream-cdc09/probe/warm.png)。 |

[cdc07](preboot/cdc07/queue.jsonl) 在提交发生变化时停止。[cdc08](preboot/cdc08/queue.jsonl) 在设备客户端文件变化时停止。两次均未启动设备。正式队列使用同一提交的独立工作树建档、执行机器门禁和加载设备客户端，共用物理设备锁。现场 TCP 客户端使用工作区已有的 macOS `nc` 传输，使用的完整文件摘要和提交中客户端摘要分别记录，启动前核对串口实现相同。

[热更新历史复算](../hotupdate/verify_hil.py) 对旧场次验证完整日志摘要、度量、最后采样和确实缺失的两条启动日志，记录通用遥测 FAIL，不依赖错误消息原文。当前场次须直接通过通用检查。提前重启场独立检查窗口、唯一重启请求和设备回复，禁止将它计作覆盖整个看门狗周期的场次。

## 复算方法

在仓库根目录运行下列命令。第一项只读取仓库内的凭据、签名、遥测及计划，不操作平板。第二项在验证机上逐个核对原始文件、应用包、镜像内容、补丁来源和启动信任模块。两种方式应输出相同的诊断和验收数据。

```sh
export DEVELOPER_DIR=/Library/Developer/CommandLineTools
python3 -B sprints/20261216/hil-pipeline/verify.py
.local/dag-bangdream/turnip-build/venv/bin/python -B sprints/20261216/hil-pipeline/verify.py --local
python3 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

[队列程序](run_pipeline.py)与[并行检查](audit_cdc.py)保留实测版本，文件摘要见 [sources.json](../live-upstream-cdc10/sources.json)。运行时的 `.local/hot-live/tree-queue` 和 `tree-session` 使用同一提交，分别用于源码门禁和独立建档。镜像、清单及 Stage 1 报告为原件的硬链接，设备锁指向主仓同一文件。镜像构建来源为 `tree-hotapp02`，配对服务为 `tree-hotapp01/.local/scene-app`。重新上机需按当时提交的计划重新预检和建档，使用新的场次与签名事务。

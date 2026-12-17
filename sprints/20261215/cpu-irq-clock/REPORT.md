# CPU-IRQ-CLOCK 实测复核

**BLOCK。** 2026 年 12 月 15 日按 `NEXT_DAG_PLAN.json` 的 `CPU-IRQ-CLOCK` 核对。主窗口来自 `owner-1412` 首份录制，连续 300.037201 秒内八个核心均有负载和周期增量，采样时钟倒退 0 次。逐核唤醒、交互线程就绪延迟、中断丢失与服务延迟仍缺直接测量。图形服务异常退出后的恢复证据为 0 组。13 次启动中有 3 次观察到 `bluetoothd` 短暂缺席并更换进程。

## 正式指标

| 指标 | 要求 | 核验结果 | 判定 |
|---|---|---|---|
| `window_seconds` | 连续 300～600 秒 | 300.037201 秒，1,201 个连续间隔 | 通过 |
| `active_cores` | 8 | 核心 0～7 均有负载和周期增量 | 执行负载通过，唤醒缺测 |
| `scheduler_p99_us` | ≤5,000 µs | 缺少同一交互线程就绪与实际调度时刻 | 缺测 |
| `irq_p99_us` | ≤2,000 µs | 缺少同一事件源端触发至中断处理入口的时间 | 缺测 |
| `lost_interrupts` | 0 | 缺少独立源端计数和服务序号 | 缺测 |
| `clock_reversals` | 0 | 主窗口 `CLOCK_UPTIME_RAW` 采样倒退 0 次 | 采样范围通过 |
| `service_boots` | ≥10 | 13 份独立启动和返回回执，26 份完整进程快照 | 数量通过 |
| `missing_services` | 0 | 核查范围内 1 个服务在 3 次启动中缺席过 | 按本文范围未通过 |
| `service_restarts` | ≥1 | 0 组 launchd 管理的图形服务异常退出与恢复配对 | 证据不足 |

`checks.passes` 逐项比较已观测值和节点规则，缺测为 `null`。`coverage` 记录窗口上限、唤醒、清单范围和参考时钟证据。服务检查使用所有指定轮次，未筛掉有缺席的启动。正式节点没有枚举必需服务名称，本文公开所查的 14 项，最终清单需由验收方确认。

## 连续时间和逐核读数

复用项目的 `verify.py` 校验录制格式、检查点、字节数、结束行和 SHA-256，用 `analyze.py` 的 `timing_gap` 区分采样中断。遇到 `break`、序号跳变、`gap_us`、无效跨度、相邻时间差与跨度不符或跨度达到 1 秒即分段。每份文件独立选择最长连续段，从该段首个采样点取到满 300 秒的首个采样点。每次统计只计入两端都落在窗口内的间隔。15 份原始录制合计 22,452 个样本，文件内部相邻时间戳倒退和相等均为 0 次。

- `owner-1412` 首份录制 2,497.328151 秒，9,985 个样本，1 个 `break`，`lost_total=0`。两段序号为 23～9231、9232～10007。主窗口位于第一段，序号 23～1224，录制相对时间 0.020608～300.057809 秒，最大采样间隔 280.685 毫秒。
- 第二份 1,147.568525 秒，4,591 个样本，0 个 `break`。独立复核窗口为序号 10645～11846，0.008878～300.207142 秒，持续 300.198264 秒，最大间隔 261.927 毫秒。两个窗口各自覆盖八核。
- ui38～48 的 13 份录制均为一个连续段。最长的 `ui38-scene` 文件持续 243.099726 秒，首末样本相距 242.940466 秒。各次服务、触控和频率观测只归属于自身启动。

主窗口每核都有 1,201 个占用和频率样本。忙碌间隔要求同一行 `pct > 0` 且 `cycles > 0`。`pct` 来自每核忙碌及空闲计数差，频率由三个频率域分别提供。零占用转正次数仅描述采样变化。确认唤醒需要记录每核实际退出空闲并执行工作的事件。

| 核心 | 忙碌且周期增长的间隔 | 零占用转正次数 | 频率范围 MHz |
|---|---:|---:|---:|
| 0 | 1183 | 11 | 1344～1804 |
| 1 | 1179 | 11 | 1344～1804 |
| 2 | 1180 | 11 | 1344～1804 |
| 3 | 1183 | 9 | 1344～1804 |
| 4 | 1197 | 0 | 1958～2419 |
| 5 | 1201 | 0 | 1958～2419 |
| 6 | 1197 | 0 | 1958～2419 |
| 7 | 1179 | 16 | 2457～2841 |

两份完整录制的 UTC 起止差减去单调时长，分别为 −10.151、−0.525 毫秒。UTC 字段精度为毫秒，受写入时刻与系统校时影响。该差值只用于整份录制的时钟比较。ui 串口均报告 `cntfrq=19200000`，另有 2,912 行三域 `elish-cpufreq`，`second_mhz_ranges` 保留每域斜线后读数的范围。独立参考时钟的同步误差仍需在同一窗口内测量。

## 中断和调度的证据范围

`ui45-library` 的录制中，触控 IRQ 计数增加 1,122，`irq_gaps` 增加 0。项目 `TouchStats` 只对来源标为 `irq` 的事件计算 `irq_to_hid_us`，得到 1,097 个读数、P99 为 621.04 µs、最大值 874 µs。串口末条 `touch-latency` 的样本数为 1,097、最大值 875 µs。两者覆盖从中断处理到 HID 的路径，无法确定源端触发到处理入口的延迟。IRQ 与 HID 报告之间缺少逐次对应的源端序号，计数差不能用于计算中断丢失。

`ui44-library` 的触控 IRQ 增量为 10，末条串口中延迟样本数为 0。`ui48-flow` 录制内 IRQ 增量为 0，整次启动串口末条却有 573 个 IRQ 和 509 个延迟样本。两种范围单独保存。`owner-1412` 两份录制均缺触控字段。录制的 `lost_total` 统计丢失的录制样本。采集耗时、线程运行时间和画面间隔均缺少线程就绪时刻。

## 启动存活与图形服务恢复

逐次核验 `boot.log` 的启动前后设备身份、传输和启动成功、自动返回记录，核对每份 `console.log` 只对应一个 `c3-boot` 起点。13 份启动日志、串口摘要和起点各自互异。`c3-procs` 的第 60、150 秒快照均校验分块序号、进程数和编号唯一性。核查清单为 `launchd`、`logd`、`runningboardd`、`SpringBoard`、`backboardd`、`adrenoprobed`、`mediaserverd`、`thermalmonitord`、`powerd`、`configd`、`notifyd`、`wifid`、`BlueTool`、`bluetoothd`。26 份快照各自包含全部 14 项。

另核对 `c3-bt` 的 430 次检查。每项从首次出现后开始检查缺席。10 次启动中所查服务在对应观测点均有同一进程，另 3 次存在以下变化。各秒数沿用蓝牙日志自身的 `t`，与 `c3-procs` 各自计时。检查点之间的确切停机时长和退出原因未知。

| 启动 | `bluetoothd` 首次出现 | 缺席 | 新进程出现 |
|---|---:|---:|---:|
| ui40-final | 20 秒 | 58 秒 | 71 秒 |
| ui43-flow | 21 秒 | 49 秒 | 64 秒 |
| ui48-late-flow | 20 秒 | 48 秒 | 65 秒 |

`owner-1412` 的 8 份 `ps` 回执逐份通过 SHA-256 验证，14 项均可见且进程号稳定。两份 `service-logs.jsonl` 分别包含 128,035、187,307 行。用 macOS `log show` 查询同一次启动的四份原始归档，按启动内时钟、线程、事件、子系统和消息去重。与 `adrenoprobed` 相关的 26 条 launchd 事件中，3 条直接关联该进程或作业，其中 1 条记录进入运行状态，退出候选为 0。其余 22 条引用该名称，另 1 条记录该进程发送 SIGTERM。没有证据证明该图形服务在异常退出后由 launchd 恢复。

## 历史 perf 核验

`.local/gfx-work/perf*.hil.log` 共 44 份，43 份同时留有成功启动和返回记录。`perf12-weather.hil.log` 缺少完整回执。44 份中均无 `c3-procs` 总数行。`sprints/20261214/elish-performance/` 的 `evidence.json`、`login-300s.json` 和 `composition.json` 共引用 29 份录制，其原目录内的 `.elishperf` 在本机均缺失。以下时长由原统计中窗口结束减开始复算，并与记录的毫秒值核对。前三组另有主机第 15、16 条请求的整秒时间可核对。原逐核数据缺失，未将这些统计计入主窗口。

| 场景 | 窗口秒数 | CPU 样本 / 登录样本 | 主机回执间隔 |
|---|---:|---:|---:|
| perf32 | 300.610975 | 1203 / 1203 | 301 秒 |
| perf33 | 300.604021 | 1203 / 1203 | 301 秒 |
| perf34 | 300.597844 | 1202 / 1202 | 300 秒 |
| perf44 | 300.622246 | 1203 / 1203 | 缺测 |

## 受控采集实现

模块 04 的受控实现位于 `scripts/wsl/performance/cpu-irq/`，当前状态见 `STATUS.json`，离线核验回执见 `verified.json`。采集代码只使用 ARM 通用定时器只读寄存器和每核事件记录。普通线程在 `ci_arm()` 后等待 60 秒预热，观察 310 秒，再等待 1 秒排空并调用 `ci_finish()` 输出 28 条 `[ci-*]` 记录。

1. `ml_set_decrementer()` 在写入 `CNTV_TVAL_EL0` 前后读取计数器，并在写入后读取 `CNTV_CVAL_EL0`。实现按半开窗口核对每个截止时间的 `programmed`、`cancelled`、`overdue`、`uncertain`、`pending` 和 `matched`。不同截止值、控制状态异常及自定义回调路径分别计入异常项。
2. `ArmCpu::interrupt()` 在 INTID 27 分支入口调用 `ci_ppi27(logicalId)`，读取 `CNTVCT_EL0`、`CNTV_CVAL_EL0` 和 `CNTV_CTL_EL0`。延迟覆盖中断屏蔽、GIC 等待及到达采集点的开销。PPI 27 以外的 SGI、触控、GPU、存储和其他 SPI 不在本次统计范围。
3. `thread_dispatch()` 在既有 `latency = last_dispatch - last_made_runnable_time` 之后统计有效 QoS 为 `THREAD_QOS_USER_INTERACTIVE` 且两端均位于窗口内的就绪等待。各核同时记录调度数、空闲切出数、`machine_idle()` 返回数和调度时间戳倒退数。
4. 19.2 MHz 下延迟按 1 微秒桶上取整。P99 取累计样本达到 99% 的首桶。`ci_finish()` 等待每核在途写入归零后，只在普通线程输出记录。中断上下文不获取锁、不分配内存、不输出日志。
5. 比较器记录不能独立证明硬件产生的中断总数，`lost_interrupts` 仍保持 `null`。独立源端产生计数、合并与回绕处理需要额外的硬件侧观测，当前不能从本探针推导为零。

本机离线核验已实际应用 `elish-managed-ram.patch`、ArmCpu SPI 补丁及本模块差异，核对 `perf-k46` 内核中的真实指令位置，并以 Apple clang 对 `arm64-apple-darwin` 分别编译头文件的 C 与 C++ 翻译单元。该检查没有链接 XNU，目标统一构建和真机采集仍待主工程负责人执行。共享入口所需修改全部记录在模块 README 和 `STATUS.json`。

## 复算与真机入口

既有历史统计由 `verify.py` 逐字节复核，结果保存在 `results.json`，结论保持 BLOCK。新的采集模块由 `recompute.py` 只使用 `measure.py` 解析真实串口记录，不重复实现解析逻辑。真机会话通过 `exercise(request, directory)` 运行 350 秒真实前台、触控、截图、AX 树和进程枚举负载。

```bash
.local/elish-display/.pixvenv/bin/python -B sprints/20261215/cpu-irq-clock/verify.py
.local/elish-display/.pixvenv/bin/python -B scripts/wsl/performance/cpu-irq/instrument.py
.local/elish-display/.pixvenv/bin/python -B scripts/wsl/performance/cpu-irq/verify.py
.local/elish-display/.pixvenv/bin/python -B sprints/20261215/cpu-irq-clock/recompute.py .local/gfx-hil/<run>/console.log
```

`.local/gfx-hil/ui48-flow/console.log` 不含新的 `[ci-*]` 记录，`measure.py` 与 `recompute.py` 均明确拒绝并报告缺少 PPI 27 采集记录。正式采集结果写入 `collection-results.json` 时使用 `recompute.py --write`。公开结果只保留计数、分桶、摘要和相对路径，不写入原始串口全文、设备标志或进程编号。[历史复算脚本](verify.py) · [历史统计结果](results.json) · [新采集复算脚本](recompute.py)

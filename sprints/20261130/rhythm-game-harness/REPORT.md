# GAME 离线验收工具包

## Run 5b 基线回放

解析了原始串口日志的 3379 行，解析错误为零。串口判定为 `FAIL`。1500 mA 配置下出现五次净放电。触控、音频时延及计数和双 DSP 同期活动仍缺证据。[Markdown 报表](run5b-baseline.md) · [JSON 报表](run5b-baseline.json) · [原始串口](../hil-run5b-full/run-output/usb-live.log)

| 项目 | Run 5b 观测 |
| --- | --- |
| 触控与输入 ID | 缺少 IRQ 到 HID 直方图和逐份 HID 触点报告 |
| ABAS / ALOW | 第 283 行 APR 就绪。缺少单调时钟时间点、直方图和故障计数 |
| 温控与三集群 | 140 份有效温度记录。两路 TSENS 峰值 85.3 °C 和 63.6 °C，分别见第 1649、1394 行。全部记录 `throttle=0`。`d0/d1/d2` 峰值负载 100/100/95 |
| 显示与 GPU | 第 3369 行显示接受/拒绝/退休为 31/0/31。第 3371 行 `f=1:909/909(38d,0,2)` |
| SMB5 | 第 92 行设置 1500 mA。其后 29 份完整采样，24 份净充电。净电流范围 −309 至 +601 mA。第 1125、1381、1577、1691、1817 行分别为 −225、−309、−211、−138、−29 mA |
| ADSP 与 SLPI | 第 283 行前两路的 PAS、SMP2P、GLINK 及音频 APR 均有就绪证据。之后有 62 份 SLPI 加速度计和陀螺仪 HID 样本，最后序号均为 6750。缺少同期 ALOW `WRITE_DONE` 进度 |

## 复跑方法

在 `rhythm-game-harness` 目录执行。脚本使用 Python 3.10 或更新版本的标准库。用原始启动日志生成报表，输入 SHA-256 和证据行号会写入 JSON。

```sh
python3 -B analyze_rhythm_hil.py ../hil-run5b-full/run-output/usb-live.log \
  --baseline --json run5b-baseline.json --markdown run5b-baseline.md
python3 -B selfcheck.py > selfcheck.log
shasum -a 256 -c SHA256SUMS
```

正式验收省略 `--baseline`。退出码 `0`、`1`、`2` 分别对应串口项目通过、失败和证据不足。基线模式在解析无错误时退出 `0`，报表保留原始判定。支持每次输入一份单启动日志。

## 串口字段与判定

| 来源 | 解析与判定 |
| --- | --- |
| `[touch-latency]` | 直接读取 TOUCH 的累计 `irq/gaps/read_err/fallback/n/max_us/bins/overflow/hid_err`。至少 1000 个 IRQ 到 HID 关联样本，按成功提交的帧计数。以最新累计快照及最近秩计算 p50/p95/p99 的保守上界。p95 ≤1000 µs，p99 ≤2000 µs，桶上界含等号。IRQ 缺口、读错、转入轮询、溢出及 HID 错误需要为零。 |
| `[touch-hid]` | 逐份核验成功 HID 报告的 `seq/fingers/released/pen`，检查序号连续、ID 唯一、单报告容量及每次抬起集合。手指 ID 为 1–30 并保留 11，笔的活动 ID 为 11。需要首尾空触点状态、十指与笔同场及完整释放。 |
| `[ABAS]` 和 `[ALOW]` | 校验 19.2 MHz 时钟、稳定偶数序号及 `mix_host ≤ ring_host ≤ apr_host ≤ done_host`，换算成四段时延。优先使用累计阶段直方图，保留去重后的时间点快照统计。音频桶使用严格小于 1/2/5/10/20/40/60/500 ms 的边界。GAME 要求 ALOW 的 240 帧周期和有效测量。 |
| 音频计数 | `late_periods`、`late_frames`、`underrun_periods`、`underrun_frames`、`stale_done` 必须为零。若导出 `deadline_misses` 或 `transport_faults`，它们也必须为零。拒绝累计计数回退。最后一次音频计数采集须覆盖最后一次时延采集。 |
| `[elish-cpufreq]` | 用 `thermal_valid` 过滤 TSENS 峰值，报告 `throttle`、三个集群的请求与实际频率、峰值负载和需求。温控项目要求有效样本覆盖三集群，限频等级随报表记录。 |
| `[c3-gui]` 和 `[c3-gpu-diag]` | 分别读取显示计数和 `f=1:` GPU 栅栏计数。要求可观测到正数退休计数，计数单调、退休数不超过对应的接受或提交数，显示拒绝为零。 |
| `[c3-battery]` | `config=1500mA` 表示 SMB5 输入限流设置。连续的主电量计、副电量计和 SMB5 状态组成一份样本，主副电量计电流相加得到净电流。1500 mA 区间内，每份有效样本须为正净电流，且 `external=online=charging=1`。解除设置后结束该区间。 |
| `[c3-adsp]`、`[c3-audio]` 和 `[c3-sensors]` | 检查 ADSP PAS 1、SLPI PAS 12、双方 SMP2P 和 GLINK、APR 就绪与显式故障。双路就绪后，同一条 SLPI HID 流的两份递增样本之间须观察到两次 ALOW 采集的 `WRITE_DONE` 进度增长。 |

### 候选串口需要补齐的记录

TOUCH 补丁直接输出 `[touch-latency]`，诊断线程的输出窗口最长 320 秒。30 分钟混合负载需要归档覆盖完整验收窗口的累计数据。逐份 `[touch-hid]` 与 `[ABAS]` / `[ALOW]` 是此工具接受的导出格式。现有补丁的音频数据位于 `T970AudioLatency`，Run 5b 未带这些串口导出。后续采集需从同一启动的实际 HID 投递与音频共享内存写出以下记录。[TOUCH 报告](../touch-irq-10finger/REPORT.md) · [ABAS / ALOW 报告](../audio-lowlatency/REPORT.md)

```text
[touch-hid] seq=21 fingers=1,2,3,4,5,6,7,8,9,10 released=- pen=11
[touch-hid] seq=22 fingers=- released=1,2,3,4,5,6,7,8,9,10 pen=0
[ALOW] config clock_hz=19200000 period_frames=240 lead_frames=2400
[ALOW] timing sequence=4 period=11 mix_host=4800000 ring_host=4800000 apr_host=4838400 done_host=4953600
[ALOW] stage name=apr_to_done n=3 max_ticks=364800 bins=0/0/0/2/1/0/0/0/0
[ALOW] counters late_periods=0 late_frames=0 underrun_periods=0 underrun_frames=0 stale_done=0
```

- `fingers` 和 `released` 分别是报告里的活动手指与抬起手指，使用逗号分隔，`-` 为空。`pen=0` 对应笔离场。采集开始时输出空触点状态，保留每份成功报告的序号和全部抬起。
- `timing` 从一致性读取的 `last_sequence`、`last_period` 和四个 `last_*_host` 字段导出。共享结构读取前后的序号须相同且为偶数。`stage` 逐阶段导出 `mix_to_ring`、`ring_to_apr`、`apr_to_done`、`mix_to_done`，相同阶段的快照保持累计。`[ABAS]` 使用同样语法。
- `WRITE_DONE` 表示 APR 完成。GAME 实机仍需记录声学起点、实际输入到声音、Phigros / Arcaea / Muse Dash 各 300 秒，以及包含路线中断与恢复的 30 分钟混合负载和屏幕证据。稳定播放的声学验收要求 p50 ≤50 ms、p95 ≤60 ms，并记录 p99。[扩展 DAG](../dag-next-venus-periph/NEXT_DAG_PLAN.md#L123) · [图形参考](../graphics-widgets/REPORT.md)

## 自检与指纹

45 项离线端到端场景通过。自检通过命令行运行分析器并核对退出码、JSON、Markdown 和日志指纹。覆盖 Run 5b 两种执行模式、p95/p99 恰好达标及分别超限、空或回退的累计数据、十指换组及释放、保留 ID、音频时钟逆序及计数异常、温控缺项、GPU 退休边界、充电为正或零及双 DSP 进度。合成样本仅用于解析器验证。[自检脚本](selfcheck.py) · [自检运行记录](selfcheck.log)

| 文件 | SHA-256 |
| --- | --- |
| [analyze_rhythm_hil.py](analyze_rhythm_hil.py) | `634d558f2f91573fda08779b1fe2027260b4ae4e851c8826d006b4965c4be838` |
| [selfcheck.py](selfcheck.py) | `bb086554dc46ca0957b5256488ea74766cea56e87181af217c1f78d0311c367a` |
| [synthetic-pass.log](synthetic-pass.log) | `c652958041d52ec42a9dfaaeda621d5a64c66e908af39f4a1f3f45b9904267e1` |
| [synthetic-fail.log](synthetic-fail.log) | `bb6edf0ef051168e9f9afdeb0d8b20359a25000c1a61da1fa9332f4fb59b2c38` |
| [run5b-baseline.md](run5b-baseline.md) | `e898f823db5f2916fc760f6e3eda96f65576c907c730123b8fe449b5eefacaa2` |
| [run5b-baseline.json](run5b-baseline.json) | `3b38a77c1868f1d07996bae392adb2054dcafa3141bceddeff3aabac11a49ccd` |
| [selfcheck.log](selfcheck.log) | `fc98410805e462a7333c2b199aa2eb02f8f880c66792a6d68c9af1ad5e10ce2f` |
| [Run 5b 原始串口](../hil-run5b-full/run-output/usb-live.log) | `b132f35075ccb3e2218c8480703775f62c216ea5968e41556410461685a987f9` |

[校验清单](SHA256SUMS)包含本报告、工具包文件和原始串口日志。本次仅在本机 `rhythm-game-harness` 目录写入产物。WSL `wt-b2-persist`、`UniXNU` 工作树以及平板和 Fastboot 均无操作。

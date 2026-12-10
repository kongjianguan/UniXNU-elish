# 运行启动与帧间隔度量

本指南说明如何从 `elish` 的串口日志生成 Schema 2 指标，以及如何在本地复算 Run 45 历史窗口和验证滚动驱动。

## 1. 生成日志

镜像的内核显示路径在每次 GUI 探针循环输出 `[c3-boot]` 和 `[c3-retire]`。Schema 2 需要同一次启动中的 `[c3-window] event=start` 和 `event=end`。结束标记记录窗口累计的完成帧数、超过 50 毫秒的间隔数、长空档、最长间隔和刷新率。`[c3-retire-gap]` 保留超过 50 毫秒的每个退役间隔的单调时钟起止值、前后帧路径和窗口名称。真机采集遵循[发布检查](../../.agents/skills/elish-release-preflight/SKILL.md)。Windows 运行器把该次尝试的 `usb-live.log` 和 `run-meta.txt` 保存在 `C:\hil-runs\<run>\<attempt>\`。原始日志应保存在本地忽略目录。

## 2. 汇总为 JSON

```sh
python3 -B scripts/elish-run-metrics.py .local/usb-live.log --json .local/run-metrics.json \
  --budget first_frame_ms=60000 \
  --budget gpu_faults=0 \
  --budget no_frames=0
```

退出码 `0` 表示采样有效且预算满足，`1` 表示采样有效且出现超限，`2` 表示缺少标记、时间倒退、计数不一致、缺少样本或参数无效。省略 `--json` 时，JSON 写入标准输出。

使用 `--start-ms` 和 `--end-ms` 选择一段完整窗口。时间支持三位小数，必须和起止标记精确匹配。截取窗口内部或选择跨窗口范围会返回 `2`。`--budget long_gaps=0` 限制长空档次数，`--budget longest_us=50000` 限制最长间隔。`longest_ms` 支持以整数毫秒指定预算。

## 3. 字段

| 字段 | 含义 |
| --- | --- |
| `boot_ms.*` | 五个启动时间点，单位毫秒，取自同一个启动时钟 |
| `derived_ms.display_start_to_first_frame` | 显示驱动启动到第一帧完成 |
| `derived_ms.first_client_to_first_frame` | 第一个显示客户端到第一帧完成 |
| `derived_ms.first_swap_to_first_frame` | 第一次接受的交换到第一帧完成 |
| `pacing.on_time` | 间隔小于 1.5 个刷新周期 |
| `pacing.one_miss` | 间隔在 1.5 到 3 个刷新周期之间 |
| `pacing.multi_miss` | 间隔在 3 到 6 个刷新周期之间 |
| `pacing.stall` | 间隔在 6 个刷新周期以上 |
| `pacing.long_gaps` | 整次启动中达到 250 毫秒的空档次数 |
| `pacing.missed_refreshes` | 按 `vsync` 折算的累计丢失刷新 |
| `pacing.mean_us` | 累计平均完成间隔 |
| `windows[].long_gaps`、`windows[].longest_us` | 窗口独立累计的长空档次数和峰值间隔 |
| `swaps.*` | 校验、接受、拒绝、拷贝与完成的交换数量 |
| `scanout.*` | 直接扫描提交、GPU 交接和 CPU 拷贝计数 |
| `retirement_paths.*` | 按直接、黑屏、CPU、GPU 路径统计的退役计数，四类之和必须与总退役数一致 |
| `windows[].retirement_gaps` | 超过 50 毫秒的每次间隔，含窗口相对时间与前后帧的退役路径 |
| `gpu.faults`、`gpu.fault2` | 两类 GPU 故障标记各自报告的最大计数，预算取两者最大值 |
| `metal.*` | `[c3-gpu-metal]` 的最后一次打开、授权与调用计数 |

`vsync` 取自镜像启动参数；本仓库当前镜像是 60 Hz。丢失刷新按这个值计算，改动刷新率后预算需要同步调整。

## 4. 采样范围

每个窗口的第一次完成交换建立帧间隔的计时起点。窗口外的待机空档不计入窗口指标。固定滚动的持续时间、方向和实际页面响应需要用操作记录与录像复核。看门狗的运行时间还包含开机和收尾。

## 5. 离线复算历史窗口和预算

```sh
python3 -B scripts/replay-r45-driver.py --verify
python3 -B scripts/replay-r45-driver.py
```

回放使用历史记录对应的冻结解析器重新计算窗口、验证独立选窗与预算临界值，并在 JSON 中记录各输入文件的 SHA-256。第一条命令通过时退出 `0`。第二条按连续 600 秒要求核对同一批归档，预期退出 `1`。[历史证据与来源](../../sprints/20261208/hil-run45-metrics/evidence/r45-replay/README.md)

v4 对照记录了四个调试进程 ID，窗口数为零。v5 缺少结束标记，解析退出 `2`。v6 两段竖屏窗口分别持续 `60.014 s` 和 `106.823 s`，有四项帧间隔预算超限，解析退出 `1`。v6 重连发生在滚动窗口及收尾时限之后，同名关闭记录只能确认该窗口后来收到结束标记。

## 6. 连续滚动驱动

```sh
python3 -B sprints/20261208/hil-run45-metrics/build/run45_hil_driver.py --help
python3 -B scripts/e2e-r45-driver.py
```

默认模式依次运行竖屏、横屏各 60 秒，要求终端确认旋转。`--continuous-600` 选择单次竖屏窗口 `portrait-scroll-600`。必须用 `--evidence-dir` 指向工作树 `.local/` 下的一个新目录。开始标记前，操作者根据前后截图确认目标页面，以及一次验证滑动引发的内容移动。连续模式的前 200 秒用于开机、连接、页面检查及确认开始标记，随后连续发送滑动 600 秒，结束标记最多用 15 秒，静默采样 10 秒。连续模式在窗口结束或失败后，于第 825 秒前收集退出证据并关闭调试连接，为 900 秒看门狗保留 75 秒。看门狗到期后，驱动只读取原尝试的 Windows 回执。回执核对包含 `fastboot_back=True`、设备序列号、镜像路径以及锁记录至回执写入间隔允许的耗时。

解锁后，驱动点击入口并采集页面，把每次尝试写成 `entry-N.png`。截图只包含状态栏且内容区域没有任何活动行时，驱动发送 `key home` 回到主屏再点击，最多三次；仍然空白时以明确错误退出，不再把空白页交给操作者确认。两次人工确认都发生在 `window-start` 之前，等待期间驱动按 18 秒间隔向惰性点发送点击保持屏幕唤醒，这些点击不计入窗口。连续模式默认使用状态栏中央 `(800, 20)` 作为惰性点，`--keep-awake` 可以覆盖。

驱动从匹配尝试的 Windows 看门狗锁记录取得起点。滚动中允许的最大滑动发送间隔为 1.1 秒。开始标记、滑动或结束标记的回执不明时，驱动拒绝本次采样。未知动作不重发，必要时在截止时间内发送一次同名结束标记。

离线端到端命令使用实际 TCP 客户端、回环连接和历史 Windows 回执验证连接失败、动作回执丢失、单次关窗和看门狗耗时校验。真机轮次须核对同次尝试的镜像与锁、Mac 和 Windows 的时钟差值、调试连接、实际页面响应、原始串口的成对窗口标记、录像、指标预算及 Fastboot 回收。

## 7. 仓库前置门禁

```sh
mkdir -p .local/gate-tmp
TMPDIR="$PWD/.local/gate-tmp" python3 -B scripts/elish-pregate.py \
  --tier tier_0 --out .local/r45-pregate-tier0.json
```

`tier_0` 使用 `git merge-base main HEAD` 取得完整分支基线，运行文档、DAG 和门禁测试。镜像送验另需与制品绑定的回执、有效现场状态和适用的独立审查。

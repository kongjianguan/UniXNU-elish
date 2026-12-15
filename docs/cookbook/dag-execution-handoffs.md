# Elish 任务交接与现场测试

在仓库根目录运行命令。先读[正式计划](../../NEXT_DAG_PLAN.md)中的依赖、状态与 `done_means`。用户在平板旁边准备配合时，按[现场测试技能](../../.agents/skills/elish-live-test/SKILL.md)引导操作。测试工具对设备只读，建档和登记结果只写入仓库。

## 安排并行工作

按[计划设计](../research/elish-dag-overhaul-and-live-test-plan.md)分配六个方向的工作。交接时注明节点编号、源码提交、已完成的前提、镜像来源、可复验命令和证据路径。

- **L1 图形与游戏**负责显示节奏、零拷贝、视频解码、字形和实际游玩。通过直接扫描输出验收后，通知 L5 与 L6 检查各自前提。
- **L2 无线与音频**负责 Wi-Fi、蓝牙外设、耳机、八扬声器与麦克风。与 L1 共用影音素材，与 L5 共同核验录影音画同步。
- **L3 系统与电源**负责存储、内存、多核、中断、时钟、多协议快充与温控。记录负载及电源条件，供日用验收复核。
- **L4 传感器与 USB**负责按键、旋转、自动亮度、GPS 卫星定位和 USB-C 外设。记录每次方向变化、定位和设备插拔的实际结果。
- **L5 相机与编码**分别验证硬件编码、前摄与后摄，收齐音频证据后检查切换、录像与图库。
- **L6 应用与发布准备**负责构建、启动稳定性、日常应用、多任务、安全与隐私。将各项结果交给 M3 的 `AUDIT` 综合检查。

[定时调度](../../scripts/autonomous-loop.py)和[派发工具](../../scripts/elish-dag-dispatch.py)从 `offline` 与 `hil_auto` 中选取依赖已满足的任务，按 `model_tier` 分配模型。同批任务须分属不同方向，资源锁互不重叠。例如 L6 的离线构建可与 L1 的显示采集并行。`hil_human` 等待现场操作，`manual_release` 由所有者主持。

```sh
python3 -B scripts/elish-dag-dispatch.py next CACHE-PACK P2-DISPLAY-120HZ UNITY-DATA
python3 -B scripts/elish-dag-dispatch.py status
python3 -B scripts/autonomous-loop.py --dry-run
```

`next` 默认读取 `main`，加 `--working-tree` 可预览当前工作树。查看 `batch` 中可同时领取的任务、`blocked` 中的原因和 `manual` 中的人工入口。定时调度的 `--dry-run` 还列出拟提醒的任务 `nudges`。两种预览均可加 `--offline` 只看本地记录，此时 `alma_checked` 为 `false`。正式派发会核对在途任务。

使用 `dispatch` 派发时，按节点顺序逐个提供独立的 `--worktree` 和 `--brief`，并指定已启用的 `--lead`。各工作树共用主工作树的 `.local/dag-dispatch/attempts.sqlite3`。

通过 `status` 查阅尝试编号和资源占用。回执不明确时使用 `reconcile "$attempt"` 核对原任务，保留资源锁。核实执行端已经关闭且线程缺失后，才用 `recover "$attempt" --reason "$reason"` 记录依据。已结束任务使用 `block "$attempt" --reason "$reason"` 记录缺项，消除阻碍后用 `retry "$attempt" --reason "$reason"` 解除记录。

验收时用 `accept "$attempt" --gate "$gate" --report "$report"` 关联门禁与报告，报告中写明尝试编号和完整提交。后继任务依据 `main` 的计划状态领取。

## 选择测试包

```sh
python3 -B scripts/elish-live-test.py list --json
```

从 `suites` 选择目标。`ready` 列出前提已满足的节点，`done` 列出已完成节点，`missing_deps` 和 `blocked` 说明其他节点的限制。按 `prereq_summary` 准备物品，查看 `human_steps` 中需要配合的动作，按 `auto_probes` 确认采样工具。`parallel_lanes` 提示可并行准备的方向。

- `display-120` 需要在不同方向观察画面比例、色彩、滑动和撕裂。桌面第二页返回首页时单独标记时间，记录小组件是否正常显示。
- `bangdream-120` 由用户完成登录、选曲和实际游玩。分别记录账号登录界面、谱面、文字、触控和背景音乐。
- `media-audio` 准备 AVC 与 HEVC 素材，旋转设备检查扬声器方向，录音后回放。
- `wireless-audio` 准备两个无线接入点、蓝牙输入设备和耳机，检查漫游、重连、播放与通话。
- `core-daily` 按节点分场景采集。检查按键、旋转、温控、文件、多任务、天气数据和小组件。外设占用 USB-C 前先确认本机采集已开始。
  - `LOCATION-GNSS` 在开阔地点用已知坐标点核对 GPS 冷启动、热启动和联网辅助定位。冷启动需证明接收器已清除可用辅助数据，热启动保留有效星历。步行时按同一时钟和坐标系比对卫星定位与参考轨迹，每秒至多计一次新位置，保留遮挡、唤醒和权限变更记录。公开材料仅列时间差、距离误差与覆盖率。
  - `POWER-FAST-CHARGE` 使用原装 67 W 套装、PD、PPS、QC 和普通 5 V 电源。记录电源与线缆能力、协商报文、温度及电芯状态。功率表测量输入端电压和电流，按时间积分后除以实测时长，各协议分别与原厂同条件曲线核对。每组快充连续采集至少 300 秒，逐项记录降档与恢复。
- `camera-enc` 检查对焦、前后镜头切换、拍照、录像和图库回放。
- `release-gate` 按节点执行离线检查或带看门狗的无人值守采集，连续启动逐次记录进入桌面与自动恢复的时间。

同一提交、镜像和采样条件可以共用一次临时启动。先根据各包 `max_seconds`、实际看门狗剩余时间和恢复用时排定顺序。每个包独立建档，连续窗口必须完整采集。无法容纳的项目安排独立轮次。包内只选择自动采集节点时，按节点的 `test_mode` 安排工作。

## 只读预检与建档

以邦多利为例。`image` 指向仓库内待核实的镜像，`run_id` 由本轮指定，长度 1 至 64 个字符，以英文字母或数字开头，其余字符可用英文字母、数字、下划线和连字符。

```sh
suite=bangdream-120
python3 -B scripts/elish-live-test.py preflight "$suite" --json
python3 -B scripts/elish-live-test.py preflight "$suite" --img "$image" --json
```

预检通过[环境检查](../../scripts/elish-status.sh)读取 Mac、Windows 与 WSL 的连接、配额、锁和设备状态。核对 `551038f4`、`elish` 和 fastboot。镜像同目录需要有 `<标签>.manifest.json` 和 `report.json`，用于核实镜像名称、大小、SHA-256、启动参数和看门狗标记。

省略镜像时 `go=false`，退出码 `0` 仅表示检查执行完毕。逐项解决 `missing` 中的问题，重新核对 `go` 和 `next_step`。常规场次的 `max_seconds` 取测试包时限与看门狗时限中的较小值。即使 `go=true`，`boot_authorized` 仍为 `false`，上机还须通过[发布检查](../../.agents/skills/elish-release-preflight/SKILL.md)。

常规场次核实带看门狗的 `-debug-hil.img` 后，用同一路径建档。纯离线场次可以省略 `--img`，其报告仅用于离线节点。

```sh
python3 -B scripts/elish-live-test.py scaffold "$suite" --run-id "$run_id" --img "$image" --json
```

只有用户明确表示**本次在场、同意免看门狗且能配合主动恢复**，才可为真人测试包使用以下两条命令。此模式要求 Mac 直连。用 `drivers/AdrenoMetal/bridge/build-display.sh` 在带有 `--kernel-tag` 的游戏构建命令中加上 `--attended-no-watchdog`，将 `image` 指向生成的 `-nodog.img`。核实构建来源、看门狗配置与二进制标记。预检满足条件后再建档。授权只适用于当次临时启动。

```sh
python3 -B scripts/elish-live-test.py preflight "$suite" --img "$image" --attended-no-watchdog --json
python3 -B scripts/elish-live-test.py scaffold "$suite" --run-id "$run_id" --img "$image" --attended-no-watchdog --json
```

建档可用 `--date YYYYMMDD` 指定实测日期。以返回的 `run_dir` 为准，目录形式为 `sprints/<日期>/live-<测试包>-<轮次>/`，重名时更换轮次。保留 `session.json` 原文，核对提交、计划摘要、镜像、`attended_no_watchdog` 和待测节点。保留 `REPORT.md` 的完整模板，用 `[x]` 标记完成的事项，在“实测结果”下追加现场记录，测量结果填入 `results.json`。

## 采集与恢复

上机前按[工作区规则](../../AGENTS.md)核对检查级别、提交、镜像、完整补丁清单与各项机器检查。临时验证使用全部机器检查通过的 `pre_review` 回执，或 `ready_for_hil=true` 的 `pre_boot` 回执。免看门狗的真人场次必须通过 `tier_2` 完整机器检查，核对构建来源及零秒配置，使用设备端录制和加密网络通道。此配方关闭 USB 日志，需要串口的项目另用带看门狗的场次完整复验。

确认资源独占、串口与遥测采集就绪后，按[平板操作](../../.agents/skills/ipados-use/SKILL.md)临时启动本次核实的镜像。按 `human_steps` 逐项引导，每次给用户一到两个动作，等用户确认后继续。记录时间、当前页面、方向与实际反馈。账号凭据由用户本人输入，采集避开敏感页面。

常规场次等待看门狗自动退回，记录 `recovery` 为 `watchdog`。免看门狗场次在结束、出现异常或用户准备离场时主动请求 `reboot`，设备失去响应时由用户协助恢复，记录 `recovery` 为 `manual`。两种场次都要在直连主机核实实际恢复结果。

```sh
fastboot devices
fastboot -s 551038f4 getvar product
```

将序列号 `551038f4`、产品 `elish` 和主机 USB 枚举 `18d1:d00d` 的读回结果与时间一并保存。确认返回 fastboot 后核实锁释放和暂存清理情况。两个连续轮次得到完全相同的读数时，停止重复启动，检查源码和实际执行路径。

## 填写结果与核验

用[运行度量工具](../../scripts/elish-run-metrics.py)按[度量手册](run_metrics.md)复算本轮串口数据。将 `run_dir` 设为建档返回的目录，文件路径以该目录为基准。

- 保留 `results.json` 中的 `session_sha256`。在 `nodes` 中为已测节点填写 `verdict` 和 `observation`，未测节点留空。在报告的“实测结果”下，按节点分别写入编号、`PASS` 或 `FAIL`、观察原文与证据路径。真人节点或免看门狗场次另填 `human_observation`，将用户的观察写入报告。
- 根据 `metric_rules` 的名称和单位填写 `metrics` 数字。附上采集程序输出的测量 JSON，其中 `metrics` 保留相应数值，`log_sha256` 指向本次原始日志的 SHA-256，涉及多份日志时填摘要列表。核对 `done_means` 中其余条件，全部满足时才填写 `verdict` 为 `PASS`。
- 邦多利账号登录和游玩各保存一份原始指标 JSON。两份文件都填写 `source` 为 `foreground_app`、`bundle_id` 为 `com.bilibili.star`，`scene` 分别为 `login` 和 `gameplay`。帧率取自对应前台应用的有效帧，面板刷新、系统合成和 GPU 计数另行记录。
- 在 `evidence` 中将每个原始文件的相对路径映射到实际 SHA-256。使用本轮建档后采集的普通文件。离线节点附真实 `.log` 日志。真机节点附串口原件 `telemetry.log` 或 `console.log`、可解码的 `.png` 截图和本次启动的 `pregate.json`，另按节点要求保存录像、统计与恢复凭据。工具自动登记 `session.json`、`REPORT.md` 和 `results.json`。

`finalize` 对真机记录会重新读取设备恢复状态，核验结束前保持直连。先用第一条命令检查全部已有结论的节点，包括未达标的结果。将建档时已就绪且本轮通过的节点填入 `passed`，以英文逗号分隔。新解锁的后继节点重新建档。证据缺失、跨包、依赖未完成或验收条件发生变化时，依据错误提示核实本轮记录。没有通过项时仅执行第一条检查。

```sh
python3 -B scripts/elish-live-test.py finalize "$suite" --run-dir "$run_dir" --json
python3 -B scripts/elish-live-test.py finalize "$suite" --run-dir "$run_dir" --pass-nodes "$passed" --json
```

`session.json` 用 `plan_sha256` 记录建档时的计划摘要。多个包共用一次临时启动时，先分别建档和核验，再在同一提交上逐包执行 `--apply`。工具核对其他包新增的完成报告、测量记录和证据摘要，保留已登记的成果。全部写回后再提交。提交、目标包、依赖或验收条件发生变化时，重新核对测试范围。

确认核验通过后，使用 `--apply` 将本包通过的节点和证据一并登记到[计划数据](../../NEXT_DAG_PLAN.json)，同步生成工程计划。复核 `applied`、`evidence` 与 `unlocked`，再检查后继任务。

```sh
python3 -B scripts/elish-live-test.py finalize "$suite" --run-dir "$run_dir" --pass-nodes "$passed" --apply --json
python3 -B scripts/validate-dag.py
python3 -B scripts/elish-live-test.py list
```

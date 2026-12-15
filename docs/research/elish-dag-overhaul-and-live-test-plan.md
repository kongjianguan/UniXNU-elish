# Elish 工程计划与现场测试设计

目标设备为小米平板 5 Pro `elish`（`551038f4`，SM8250），目标系统为 iPadOS 17.7.11（`21H461`）。最终验收要求用户能脱离电脑，连续使用同一候选系统完成日常任务。邦多利 120 FPS 是图形与游戏方向的阶段目标。

[正式计划](../../NEXT_DAG_PLAN.md)列出每个节点的依赖、完成条件和证据。[操作手册](../cookbook/dag-execution-handoffs.md)说明如何安排工作、组织现场测试和登记结果。

## 范围与终点

本次工程改造覆盖计划数据、校验与生成、并行调度、测试工具、技能和文档。实施期间保留工作区已有业务改动，设备操作限于只读预检。临时启动、持久刷写和远端推送均在本次改造范围之外。

设计包含 46 个节点，其中 42 个必需节点最终汇入 `DAILY`。九个基线节点属于 `M0-BASE`，六个研发方向共 27 个节点，`M3-RELEASE` 从 `AUDIT` 开始，共六个节点。主路径含 15 个节点、14 条依赖边，具体顺序由[计划校验器](../../scripts/validate-dag.py)核验。

`OPT-LIMITS` 单独记录四项选配与限制。外接触点键盘、触控笔和保护盖取决于实物，专项应用取决于账号或网络，苹果云服务取决于官方认证。Wi-Fi 机型缺少蜂窝基带和受支持的 Apple 生物认证硬件。最终报告逐项披露可用范围，四项均独立于必需节点的验收。

## 并行研发与实测顺序

1. **从基线分开展开研发。** 首批十个节点涵盖显示与 Unity 数据、无线与蓝牙、存储与多核、传感器、GPS 与 USB，以及离线构建。各方向在独立工作树准备源码与检查材料。缓存验证和启动可靠性归入发布准备，驱动研发按自身依赖启动。
2. **直接扫描输出通过后扩展并行工作。** 硬件解码与 Unity 提交、前后相机与硬件编码、日常应用与安全验证可分别推进。登录可在主数据核验后单独测试。实际游玩还需要有效帧计量与音频。相机录像汇合前后摄、编码和音频证据。
3. **合并可共用的镜像，依次采集。** 将已通过离线检查且构建条件相同的改动放进同一候选镜像。每个测试包保留自己的操作记录、采样起止和结果。常规采样窗口为 180 至 600 秒，根据实际看门狗期限预留启动和恢复时间。连续指标使用完整窗口，多次启动各自留存回执。
4. **汇总验收并进入人工发布。** 六个研发方向的必需项在 `AUDIT` 汇合，检查构建来源、各阶段门禁、启动可靠性、隐私保护与调试口配置。后续依次验证救援和备份、持久安装与十次脱机冷启动、升级与中断恢复，再由用户在 `FIELD` 连续七天脱机使用，每天亮屏至少四小时。验收期间内核崩溃、异常重启、数据丢失和主机救援次数均须为零。`DAILY` 要求同一候选满足全部必需条件，严重故障全部解决。

## 计划数据与调度约束

[NEXT_DAG_PLAN.json](../../NEXT_DAG_PLAN.json) 是唯一维护入口。保留 `version: 1`，正式计划以 `terminal: DAILY` 指明终点。`lanes` 登记所属方向，`test_suites` 登记测试包。节点通过 `lane` 和 `suite` 引用它们，测试包反向列出成员。一个包可以跨方向，例如视频解码和扬声器可以共用一段播放素材。`parallel_hint` 用于提示可并行的工作，实际派发取决于依赖、模式和资源占用。

`test_mode` 指定执行方式。`offline` 只占用 `build:wsl`。`hil_auto` 在看门狗保护下自动采集。`hil_human` 需要现场配合，`manual_release` 由所有者主持发布与跨天验收。两个自动调度入口都只选取前两种模式。真机使用 `board:551038f4` 和 `windows:hil` 两把资源锁，同一时刻只允许一个执行者控制设备。

调度按节点的 `model_tier` 选择模型。内核、驱动、编解码、安全和发布工作使用 `auto/gpt-6.3-astra`，常规采集、校验和离线构建使用 `auto/deepseek-v4.1-flash`。

七个测试包中，六个包含真人操作。`release-gate` 汇集可复现构建、连续二十次临时启动、安全检查与发布预检。包内按节点依赖分别验收。用户明确表示当次在场并同意免看门狗时，可以为真人测试选择 `--attended-no-watchdog`，核实临时镜像并在结束时主动恢复。无人值守测试保留看门狗自动退回要求。

## 证据与验收边界

合并节点时保留九个已完成基线节点以及 `P2-*`、`REL-BANGDREAM-120`、`UNITY-DATA`、`UNITY-BLACK`、`AUDIT` 的全部原始 `evidence` 和 `report` 路径。历史报告证明其实际覆盖的范围。新增硬件条件逐项补充现场证据。

- 显示先验收 `P2-DISPLAY-120HZ`，再验收 `P2-ZEROCOPY-SCANOUT`。横屏和竖屏各连续采集 300 秒，分别统计桌面两个翻页方向。滑动与动画的平均间隔上限为 8,500 微秒，按时比例至少 95%，漏刷比例至多 0.15%。同时核对直接扫描计数持续增加、拷贝次数为零、GPU 与 SMMU 故障为零，并检查比例、撕裂和花屏。
- `REL-BANGDREAM-120` 保留 `tier_2`，依赖休眠与自动亮度、直接扫描输出、硬件解码和实际游玩。账号登录界面和实际谱面各连续采集 300 秒，每段有效帧率至少 116 FPS，平均间隔至多 8,600 微秒，P99 至多 12,000 微秒。有效帧排除重复、纯黑和遮挡画面，与录像计数偏差至多 1%。三款音游的十指触控与背景音乐、连续 30 分钟混合负载另留实测记录。
- 长时负载、夜间待机和续航按正式计划的连续时长取证。每段需连续的测量都保留原始起止记录。只在多次启动场景中汇总各次结果。
- `LOCATION-GNSS` 覆盖独立 GPS、联网辅助定位、地图和应用权限。小米规格列出 GPS L1、北斗 B1I、GLONASS G1、Galileo E1、QZSS L1 与 A-GNSS。按 elish Wi-Fi 机型验证接收通路和固件，分别记录卫星解算和 `locationd` 回调。验收独立定位时，关闭网络并排除缓存、模拟位置和外接接收器。结果交给 `SECURITY-PRIVACY` 复核。[小米平板 5 Pro 规格](https://www.mi.com/xiaomipad5pro/specs)
- `POWER-FAST-CHARGE` 在基础充电温控和 USB 供电角色验收后执行，结果交给 `AUDIT`。原装 67 W 套装、PD 固定档、QC 各自保留握手报文和实际输入曲线。PPS 需核实电源提供的 APDO 和平板发出的请求。以相同条件下本机原厂各档实测平均输入功率为基准，逐项计算比值。67 W 是原装套装标称值。[电源硬件核查](../../notes/designs/SLEEP_POWER_LID_AUDIT.md)

## 实施与复核

1. 从现行计划提取需要继承的完成条件、报告和证据路径，逐项比对改造结果。游戏证据包括 [bd11-02](../../sprints/20261212/rel-bangdream-120/bd11-02/results.json)、[bd12-direct](../../sprints/20261212/rel-bangdream-120/bd12-direct/results.json) 和 [bd13-direct](../../sprints/20261212/rel-bangdream-120/bd13-direct/results.json)。
2. 扩展[校验器](../../scripts/validate-dag.py)，检查方向、范围、模式、模型、锁、测试包双向引用和关键路径。新增正式计划约束由 `terminal` 启用，保留小型无终点计划的回归覆盖。
3. 更新计划数据，运行 `python3 -B scripts/validate-dag.py --write-markdown`，生成并行安排、测试包索引和各方向节点。
4. 将[现场测试工具](../../scripts/elish-live-test.py)与[真人配合流程](../../.agents/skills/elish-live-test/SKILL.md)连接，统一查询、预检、建档和结果核验。
5. 在[定时调度](../../scripts/autonomous-loop.py)和[任务派发](../../scripts/elish-dag-dispatch.py)中执行模式筛选与资源互斥，复核独立方向的并发安排。
6. 更新[操作手册](../cookbook/dag-execution-handoffs.md)和[仓库入口](../../README.md)，让执行者从正式计划取得当前任务。
7. 使用[门禁回归](../../scripts/test-gates.py)覆盖正式计划约束与现场工具的隔离目录操作。[发布检查](../../scripts/elish-preflight-stage3.py)将校验器和门禁回归脚本列为门禁代码，修改后在仓库根目录依次执行以下检查。

```sh
python3 -B scripts/validate-dag.py
./scripts/check-docs.sh
python3 -B scripts/test-gates.py
python3 -B scripts/elish-live-test.py list
python3 -B scripts/elish-live-test.py preflight bangdream-120
env DEVELOPER_DIR=/Library/Developer/CommandLineTools git status --short
```

核对计划与生成文档同步、文档和门禁回归全部通过、七个包均可查询，以及预检结果符合实际设备与镜像条件。工作区差异应只包含预期文件和原有改动。预检返回的 `go` 只表示当前准备情况，硬件通过须有对应轮次的实测报告。

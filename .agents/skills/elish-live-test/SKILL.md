---
name: elish-live-test
description: 用户表示准备好实测、可以上机、正在平板旁边，或要求测试 Elish 的显示、邦多利、影音、无线、日用、相机或发布条件时使用。负责选择测试包、核查准备情况、引导现场操作、核实设备恢复和登记证据。
---

# Elish 现场测试

在仓库根目录执行[实测工具](../../../scripts/elish-live-test.py)。按[操作手册](../../../docs/cookbook/dag-execution-handoffs.md)填写参数和证据。工具对平板只读，启动与恢复由现场操作者负责。仅要求整理计划、查询进度或预检时，在对应步骤结束。

## 1. 选择当次测试包

运行 `python3 -B scripts/elish-live-test.py list --json`。用户指定功能时直接查看对应包。否则用简短中文列出已有可测节点的功能、所需物品和时间。读取 `ready`、`missing_deps`、`blocked` 和 `parallel_lanes`，指出哪些项目可以使用同一候选依次完成。按[正式计划](../../../NEXT_DAG_PLAN.md)核对每个节点的完整条件。

## 2. 核查设备与镜像

选择纯离线节点时直接建档。上机前运行 `python3 -B scripts/elish-live-test.py preflight "$suite" --img "$image" --json`。核实目标为 `551038f4` 的 `elish`，检查连接、配额、资源锁、构建凭据及现场配件。`go=false` 时逐项处理 `missing`，把确实需要用户配合的事项一次说清。

常规测试使用带看门狗的 `-debug-hil.img`。仅当用户明确说明当次在场并同意免看门狗，且能够全程配合恢复时，才可为真人测试包选择 `--attended-no-watchdog`。该模式要求 Mac 直连，预检和建档都传入该选项及同一份已核实的 `-nodog.img`。根据工作区临时启动规则核实 `tier_2` 的完整机器检查回执、构建来源和设备锁。记录本次授权、结束条件和主动恢复方式。无人值守任务和 `release-gate` 使用常规模式。

## 3. 建档并准备采集

运行 `python3 -B scripts/elish-live-test.py scaffold "$suite" --run-id "$run_id" --img "$image" --json`，记下 `run_dir`，核对会话中的提交、计划、镜像与模式。离线节点可以省略镜像，保存构建和检查日志后按操作手册填写结果，进入第六步。

需要上机时，依照[工作区规则](../../../AGENTS.md)与[发布检查](../elish-release-preflight/SKILL.md)核实当前镜像通过适用门禁、设备独占且采集已就绪。按[平板操作](../ipados-use/SKILL.md)从实际连接的主机临时启动。此流程只使用临时镜像。持久安装由 `manual_release` 单独处理。

## 4. 引导动作并记录现场

按 `human_steps` 每次说明一到两个具体动作和可见结果。等用户确认动作完成，再继续下一步。同步执行 `auto_probes`，为每段操作记录时间、方向、页面、串口日志与截图。连续窗口预留足够的启动和恢复时间。用户登录时由本人操作，避开密码与个人信息。

## 5. 核实恢复并判定结果

常规模式等待看门狗自动退回。免看门狗模式在完成、异常或用户准备离开时立即停止采集并主动请求重启，失去响应时由现场用户协助恢复。两种模式都要从主机重新读到 `551038f4`、`elish` 和 `18d1:d00d`，保留实际返回 fastboot 的证据。未确认恢复时优先处理设备状态。

用[运行度量](../../../docs/cookbook/run_metrics.md)复算串口数据，按 `done_means` 和 `metric_rules` 核对每个节点。在报告中写入实测值、用户观察、恢复方式和原始证据路径，填写 `results.json`。将通过、未达标和证据不足的项目分别告知用户，对未达标项给出实测值和定位依据。

## 6. 核验报告并更新计划

运行 `python3 -B scripts/elish-live-test.py finalize "$suite" --run-dir "$run_dir" --pass-nodes "$passed" --json`，`passed` 只包含本次逐项核实通过的节点编号。确认核验成功后，使用相同参数增加 `--apply`。没有通过项时省略 `--pass-nodes` 和 `--apply`，保留本次实测记录。

复查 `applied`、`evidence` 和 `unlocked`，运行 `python3 -B scripts/validate-dag.py`，再查询可测项目。向用户提供报告路径、未完成条件和新可测功能。

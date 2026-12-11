# UniXNU Elish 工作区规则（无人值守精简版）

目标设备为 Xiaomi Pad 5 Pro `elish`（`551038f4`，SM8250），目标系统为 iPadOS 17.7.11（`21H461`）。工程计划与量化验收标准见 [NEXT_DAG_PLAN.md](NEXT_DAG_PLAN.md)。

## 核心硬件安全红线（不可逾越）

1. **禁止未经主人明确批准执行 `fastboot flash` 写入设备分区**（尤其是持久化刷写与 `-nodog.img`）；日常验证一律使用带看门狗的 `-debug-hil.img` 执行临时 `fastboot boot`，并确认验证结束后设备自动回到 `fastboot`（`18d1:d00d`）。
2. **禁止写入 Windows `D:` 盘**，只读调用 `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1`；暂存统一放在 `C:\hil-staging\` 与 `C:\hil-runs\`，跑完清理暂存镜像。
3. **单一源码真值原则**：所有驱动修改（`Adreno650`、`GopFramebuffer`、`ElishPogo`、`NovatekNT36523`、`QcomDwc3`、`T970Audio` 等）必须收拢进受控源码树并及时合入 `main`，禁止只留在分支或零散临时脚本中。

## 无人值守执行与防缩水铁律

1. **禁止“下一轮再做”或询问是否继续**：目标已明确，自主解决构建、路径与链接问题并推进到底；仅在需要主人物理操作（按键/插拔）或最终 `fastboot flash` 审批时停下。
2. **反盲试规则**：同一测试连续两次读数完全一致时，立即停止重复刷镜像，转向代码/反汇编根因分析。
3. **严格机器验收**：每个 DAG 节点必须满足 `NEXT_DAG_PLAN.json` 中 `done_means` 的量化指标，并将原始串口日志/截图路径写入 `sprints/` 报告后，方可标记为 `done` 并触发 `python3 scripts/validate-dag.py --write-markdown`。
4. **审查机制简化**：临时 `fastboot boot` 验证取消独立审稿线程等待和 SHA-256 绑定流程，由 `autonomous-loop.py` 定时巡检 + 机器指标断言完成闭环验收。

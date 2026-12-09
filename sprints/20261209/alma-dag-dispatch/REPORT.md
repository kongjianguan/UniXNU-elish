# Alma 与工程 DAG 真实派发

2026 年 12 月 9 日，使用已启用的 Alma lead `alma:mxfysoz3se3rxoelhz`，通过 `scripts/elish-dag-dispatch.py` 派发工程节点 `AGENT-DAG-RUNTIME`。计划版本为 `7b3cfc779f553b5a5ef546c4dcb5f15b90e6f3a9`。执行端使用同仓独立工作树 `.local/alma-dag-dispatch`。

| UTC | 操作 | 实测结果 |
| --- | --- | --- |
| 10:51:31.297 | 领取尝试 `1f136589f082445dbd1849131643a787` | 登记 `agent:dag-dispatch` 资源锁。Alma 回读第 3 个线程 `herdr:hc:t12`。 |
| 执行期间 | 重复派发与提前派发后继 | 两条命令均退出 1。后继报告等待上游通过且共享锁正被持有。独立进程回读了同一尝试和线程。 |
| 10:55:57.397 | lead 核验并验收 | Alma 线程已结束，绑定 `08df73915b0520bb23a25fa21e203cd43f3abef0` 的仓库门禁通过。台账写入 `accepted`，释放资源锁。 |
| 11:00:42.419 | 领取后继 `ce6aa409e7e646dea0246679227a7df1` | `main` 已快进至 `d45ca4a0f9e5b33d184c6b18743903fe68a88535`，运行节点状态为 `done`。后继在同一台账取得 `agent:dag-dispatch`，Alma 派发到第 5 个线程 `herdr:hc:t13`。 |

线程执行时，已绑定的记录回查因尝试写共享 SQLite 而遇到只读错误，使用获准的权限重跑成功。修正提交 `ee9487354f512997f57ecf594f5f47469b4bf2f1` 使已绑定记录仅执行查询。修正后的仓库门禁通过。

原始派发、回查、重复领取拒绝、独立报告、验收和门禁回执保存在隔离工作树的 `.local/dag-checks/`。共享台账位于主工作树的 `.local/dag-dispatch/attempts.sqlite3`。独立报告 `runtime-worker-report.md` 的 SHA-256 为 `703b7ecbaaa597030735e796bfa5b2df9515d70372069831c7f69264b1fe642f`，独立门禁 `runtime-worker-gate.json` 的 SHA-256 为 `247cb343d5026e9e5715419437f1765b91f04a4f61ab12d2b7b0df9742a1ec08`。

## 领取台账复核

第 3 个线程已经结束，`1f136589f082445dbd1849131643a787` 保持 `accepted`。第 5 个线程已结束并交付 `successor-worker-report.md`，SHA-256 为 `a1a6fd4b60a3bbc8f3bce9ea8fca0df26dc5c3221992cfc07d528eb3ea95b24b`。复核发现上游在 10:55:57.397 UTC 验收，`main` 在 11:00:22 UTC 快进至 `d45ca4a`，后继在 11:00:42.419 UTC 取得资源锁。

11:07:08.417 UTC，lead 将 `ce6aa409e7e646dea0246679227a7df1` 记录为 `blocked`，附上首轮报告路径和剩余条件。复查确认两个线程都已结束，SQLite 中 `reserved` 和 `dispatched` 记录数为零，`agent:dag-dispatch` 和执行工作树已释放。`AGENT-DAG-LIVE-ACCEPTANCE` 的 DAG 状态仍为 `ready`，调度器因阻断记录跳过该节点。用户启动持续执行并明确验收范围后，lead 记录解除依据，再调用 `retry` 后重新领取。完整验收须覆盖至少 24 小时、3 个真实完成节点且至少一对为直接依赖，以及并发互斥、服务重启恢复和失败重试。

## R45 交接状态

截至本次台账复核，第 2 个线程已结束，后台动作已停止。该线程报告候选冻结在 `a938b7dfc6a98ac5ee1294b67dcc26c626e2078b`，900 秒调试镜像 SHA-256 为 `7738d0bfe11ee764eb60db9919c87783c7c72142bf79527559bc341f803a334c`，`tier_2 pre_review` 已通过。第 6 个线程正在 Alma 只读复核同一冻结候选。两项手动交接均无 SQLite 派发记录。`R45-METRICS-WINDOW-FIX` 在 DAG 中可领取，但其源码和采集工具仍待复核验收及合入。候选的下一步是接收第 6 个线程的原始 Stage 2 裁决，核对提交、基线和镜像哈希。`pre_boot` 和真机验收尚未启动。

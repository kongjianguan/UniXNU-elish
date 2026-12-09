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

`AGENT-DAG-LIVE-ACCEPTANCE` 的完成标准仍为至少 24 小时连续运行及至少 3 个实际完成的工程节点。本轮仅记录派发、执行、验收和接力的集成证据。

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

11:07:08.417 UTC，lead 将 `ce6aa409e7e646dea0246679227a7df1` 记录为 `blocked`，附上首轮报告路径和剩余条件。两个线程均已结束，`agent:dag-dispatch` 和执行工作树已释放。用户已经明确启动本轮持续执行，lead 可以继续收集证据并推进获准的可执行节点。该次整体验收记录继续阻止重复领取。完整验收仍须取得至少 24 小时连续运行和 3 个真实完成节点的证据，其中至少一对存在直接依赖，也须保留并发互斥、恢复和失败重试的证据。

## 隔离并发与失败重试

使用共享 Git 对象的隔离仓库 `.local/dag-runtime-probe` 和独立 SQLite，运行两个真实派发客户端，退出码分别为 `1`、`0`。只有 `e273e15f30074cc38ed121b29c60bbb3` 取得资源锁并绑定 Alma 第 7 个线程。派发进程退出后，新进程通过 `reconcile` 读回同一尝试和线程。

第 7 个线程停在 Codex 的信任及 hook 审查提示。本线程关闭了测试页面，Alma 显示 `missing`，父线程收到 `pane_not_found`。11:24:44.791 UTC，`recover` 保留该线程与启动失败原因，释放隔离锁。`retry` 记录改用 Alma 原生线程的解除依据。11:24:54.317 UTC，新尝试 `9d9adc600fca439daedcdda0b5c90fb9` 取得同一资源锁并绑定第 8 个线程。该线程实际读取隔离仓库和恢复回执，报告 HEAD `802be34cebc3fbb6c461a983ab5c843d4aaa4d01`，回执 SHA-256 `4a57210882500a78dfad41bbed9bebb3abbb1b22d1e5bdf71a30add1b2af24ed`。11:29:36.858 UTC，lead 回读该线程为 `done`，记录局部证据并释放资源锁。

原始输出位于 `.local/dag-runtime-probe/.local/evidence/`，包括 `dispatch-exits.txt`、`reconcile-after-process-exit.json`、`worker-blocked.json`、`retry-release.json`、`retry-worker-report.md` 和 `retry-closed.json`。本轮验证覆盖派发客户端重新进入和已关闭线程的恢复。Alma 与 Herdr 服务保持运行，服务重启证据仍缺。隔离探针计入运行证据，完整持续验收仍待后续核验。

## R45 交接状态

第 2 个线程重新领取了源码和证据的阻断修复。原候选仍冻结在 `a938b7dfc6a98ac5ee1294b67dcc26c626e2078b`，900 秒调试镜像 SHA-256 为 `7738d0bfe11ee764eb60db9919c87783c7c72142bf79527559bc341f803a334c`。第 6 个线程已结束只读 Stage 2 审查，原始裁决为 `BLOCK`，后续澄清首次启动仍受看门狗失败分支和原始证据缺件阻断。两项手动交接均无 SQLite 派发记录。`pre_boot` 和真机验收尚未启动。

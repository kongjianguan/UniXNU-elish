# Run 45、发布审查与任务调度交接

任务完成条件和依赖以[工程计划](../../NEXT_DAG_PLAN.md)为准。下表按责任分工指定交接人。正式发布的独立复核身份由所有者认可。

| 节点 | 负责人 | 当前进度和下一步 |
| --- | --- | --- |
| `R45-METRICS-WINDOW-FIX` | Run 45 度量开发代理 | `1824046` 在旁支通过归档回放。以当前 `main` 为基线在隔离工作树集成该提交的度量工具和 `ee09ea8` 的设备端窗口源材料，复验归档并交付可供构建的源码提交。 |
| `R45-HIL-CANDIDATE` | Windows／WSL 构建代理 | 旧参考内核与 Run 26 基线已核对。等度量源码交付后，在 WSL 独立工作树按 `0ae7757` 的配方构建 900 秒调试候选，核对新内核指纹并交付冻结清单和 `tier_2` 回执。 |
| `R45-LIVE-HIL` | Windows 真机验证代理 | 等待冻结候选及放行回执。核对本轮暂存状态、双机时钟和锁记录后，仅对 `551038f4` 临时启动，使用 `--continuous-600` 验收完整滚动窗口。 |
| `ORCA-MIGRATION-APPROVAL` | Alma lead 与门禁变更的独立审查线程 | 使用真实 Alma 子线程和冻结提交验证原始裁决回读，保留放行和拒绝回执。 |
| `ORCA-MIGRATION` | 发布门禁维护代理 | 独立裁决回读通过验收后，使用两类真实镜像验证发布门禁并更新正式入口。 |
| `AGENT-DAG-RUNTIME` | 当前 Alma lead 与执行代理 | 通过仓库派发入口领取任务，核验真实执行记录及回执，随后更新 main 的状态并继续领取。 |
| `AGENT-DAG-LIVE-ACCEPTANCE` | 独立调度验收代理 | 在用户启用的 Alma lead 中选择可按节点条件取得真实证据的任务，核对 24 小时连续运行、资源互斥、阻断报告及后续领取记录。 |

## Run 45 构建输入与现场交接

`0ae77576b5d22a0528e5b45fb67673110e774cef` 的 `sprints/20261208/hil-run45-metrics/build/watchdog-900/README.md` 记录构建输入、应用顺序和门禁命令。2026 年 12 月 9 日通过 `elish-ssh.sh wsl-run` 在 WSL 构建根目录 `/home/misaka/workspace/unixnu-elish-build/build` 实际读取并计算 SHA-256。

| 文件 | 实测 SHA-256 | 用途 |
| --- | --- | --- |
| `sprint-hil-45-metrics/tmp/run45-v1/kernel.macho` | `28588960503772737dd8c90cf034ae082ded7e92e9d6285ab761bc77d7cf758d` | 匹配配方要求的旧内核，用于 `fingerprint-review` |
| `sprint-hil-26-gfx-wifi/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` | 匹配配方和 Stage 1 要求的基线镜像 |
| `sprint-hil-45-metrics/images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img` | `43bb1ca60e578ffc450daaf0a88e283c877dfcbbdfaf6df56284536bf1836414` | 现存同名镜像，未匹配配方要求的 `4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15` |

在 `1824046` 所属工作树运行 `python3 -B scripts/replay-r45-driver.py --verify`，9 项归档回放检查通过。v6 归档的看门狗耗时 600 秒，连续滚动字段为 `false`，原预算退出码为 `1`。这份回放可供集成复验。新候选须从冻结提交重建，真机通过以相同候选和尝试编号的串口、动作、录像、预算和 Fastboot 回执为准。Run 44 随后按各自预算验收竖屏和横屏窗口。[Run 45 历史报告](../../sprints/20261208/hil-run45-metrics/REPORT.md) · [发布检查](../../.agents/skills/elish-release-preflight/SKILL.md)

## Alma 发布审批接入

`572e30b8a8b53d3572e635b9b1da3cd60271841b` 中的 `docs/release-review-handoff-migration.md` 记录了 Alma 裁决回读和 OpenSSH 文件签名试点。20 项离线检查使用临时密钥。在需要防范本机同账户伪造时，文件签名方案只有在私钥独立保管、验证配置由发布方控制的情况下才能提供身份隔离。

本机发布流程采用独立 Alma 子线程和本机原始记录。正式切换须分别核验真实 `tier_1` 增量镜像和 `tier_2` 候选的来源、独立裁决、两阶段门禁和拒绝回执。启用看门狗的临时启动按对应门禁与裁决放行。刷写和无看门狗构建另需所有者对具体操作的明确授权。[工作区规则](../../AGENTS.md)

## Agent 调度操作

用户通过 Alma 控制连续运行的开始和停止。活跃 lead 从当前 `main` 选择授权节点，持久记录位于主工作树的 `.local/dag-dispatch/attempts.sqlite3`。同仓隔离工作树共用该记录。Alma lead 负责启动 Herdr 执行端和回传结果，手工任务与其他入口持有的设备锁仍按工作区规则核对。

```sh
python3 scripts/elish-dag-dispatch.py next AGENT-DAG-RUNTIME AGENT-DAG-LIVE-ACCEPTANCE
python3 scripts/elish-dag-dispatch.py dispatch "$node" --lead "$lead" --worktree "$worktree" --brief "$brief"
python3 scripts/elish-dag-dispatch.py reconcile "$attempt"
python3 scripts/elish-dag-dispatch.py accept "$attempt" --gate "$gate" --report "$report"
```

`dispatch` 抢占节点与全部资源锁后才调用 Alma，尝试编号出现在任务标题和执行说明中。重复领取或共享资源冲突都会拒绝。进程退出后可用 `status` 查回编号，用 `reconcile` 回读原线程。派发回执不明时保持锁。lead 核实线程从未启动，或已绑定的线程显示 `missing` 且对应执行端确已关闭后，使用 `recover --reason` 记录依据。已结束的线程使用 `block --reason` 保存失败或缺项，确认清理和解除条件后使用 `retry --reason`，再次派发会获得新编号。支持 Alma 原生工具完成的任务可用 `dispatch --agent alma`。

lead 核对节点要求的实际证据与门禁，验收报告须列出尝试编号和完整提交。通过 `accept` 后保存报告和门禁的哈希并释放资源。lead 在隔离工作树更新 DAG JSON、生成 Markdown、运行仓库门禁并合入 `main`，随后再次运行 `next`。后继以 `main` 中的状态为准。真实发布或设备操作继续走对应门禁和授权。

## Alma 裁决回读

前置检查退出 `0` 且输出 `PREGATE_STATUS=PASS` 后，lead 通过 `alma lead spawn --agent alma` 将冻结源码与制品交给独立审查线程。请求首行由以下命令生成，随后说明审查和输出要求。审查者在最后一个步骤只输出一份 JSON，保留 `review_binding` 的字段并给出 `verdict`、整数 `blocks` 及审查发现。lead 归档原始 JSON，末尾保留一个换行，并在放行时提供 lead 引用和该审查线程的原生编号。

```sh
jq -r '"ELISH_REVIEW_BINDING=\(.review_binding | tojson)"' "$pre_review_receipt"
```

运行 `--phase pre_boot` 时，复用原审查的源码和制品输入，增加 `--alma-lead "$lead_ref" --alma-review-thread "$review_thread_id"` 及原始 JSON 的 `--delta-verdict` 或 `--stage2-verdict`。门禁核对本机 Alma 服务进程、lead 派发记录、请求和最终回复间的关系、提交及差异哈希、三种制品角色的哈希以及裁决字节。仅涉及门禁脚本的审查使用空制品清单。保留两阶段门禁回执和原始裁决。

发布操作者从当前 Alma lead 选取审查引用并负责核对审查分工。来源校验依赖本机 Alma 服务及同一用户的执行环境，提供会话和内容的可追溯记录。同一系统账户的程序仍共享权限。刷写或无看门狗构建继续要求所有者明确授权。

## Agent 连续调度验收

验收代理从 Alma 和台账复核领取、证据验收、释放资源和再次领取的顺序。至少有一对真实任务的先决节点与后继节点在本轮执行。至少记录一次任务领取竞争、一次共享资源锁竞争、一次重启恢复，以及一个受阻节点与其余工作继续推进的证据。对设备或发布任务仍按对应节点取得回执。完成状态由实际制品与节点验收凭据确定。[工程计划](../../NEXT_DAG_PLAN.md)

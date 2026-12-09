# Run 45、发布审查与任务调度交接

任务完成条件和依赖以[工程计划](../../NEXT_DAG_PLAN.md)为准。下表按责任分工指定交接人。签批账户和公钥主体由所有者指定。

| 节点 | 负责人 | 当前进度和下一步 |
| --- | --- | --- |
| `R45-METRICS-WINDOW-FIX` | Run 45 度量开发代理 | `1824046` 在旁支通过归档回放。以当前 `main` 为基线在隔离工作树集成该提交的度量工具和 `ee09ea8` 的设备端窗口源材料，复验归档并交付可供构建的源码提交。 |
| `R45-HIL-CANDIDATE` | Windows／WSL 构建代理 | 旧参考内核与 Run 26 基线已核对。等度量源码交付后，在 WSL 独立工作树按 `0ae7757` 的配方构建 900 秒调试候选，核对新内核指纹并交付冻结清单和 `tier_2` 回执。 |
| `R45-LIVE-HIL` | Windows 真机验证代理 | 等待冻结候选及放行回执。核对本轮暂存状态、双机时钟和锁记录后，仅对 `551038f4` 临时启动，使用 `--continuous-600` 验收完整滚动窗口。 |
| `ORCA-MIGRATION-APPROVAL` | 仓库所有者指定独立签批人和发布验证服务账户 | 等待所有者指定账户、受信公钥及主体标识。发布验证服务账户接收公钥后核对权限隔离、批准、拒绝和撤销回执。 |
| `ORCA-MIGRATION` | 发布门禁维护代理 | `572e30b` 已完成 20 项独立批准离线复验。等正式身份配置齐备后，在隔离工作树接入验签，使用两类真实镜像完成发布门禁验收并更新正式入口。 |
| `AGENT-DAG-RUNTIME` | Agent 调度实现代理 | 核对 Alma 现有计划和定时入口与离线试点的持久记录，接入读取当前工程 DAG 的服务和真实执行端，并交付部署与运行回执。 |
| `AGENT-DAG-LIVE-ACCEPTANCE` | 独立调度验收代理 | 等待服务和执行端部署。选择已授权、能按节点条件取得真实证据的一组任务，核对 24 小时连续运行、资源互斥、阻断报告及后续领取记录。 |

## Run 45 构建输入与现场交接

`0ae77576b5d22a0528e5b45fb67673110e774cef` 的 `sprints/20261208/hil-run45-metrics/build/watchdog-900/README.md` 记录构建输入、应用顺序和门禁命令。2026 年 12 月 9 日通过 `elish-ssh.sh wsl-run` 在 WSL 构建根目录 `/home/misaka/workspace/unixnu-elish-build/build` 实际读取并计算 SHA-256。

| 文件 | 实测 SHA-256 | 用途 |
| --- | --- | --- |
| `sprint-hil-45-metrics/tmp/run45-v1/kernel.macho` | `28588960503772737dd8c90cf034ae082ded7e92e9d6285ab761bc77d7cf758d` | 匹配配方要求的旧内核，用于 `fingerprint-review` |
| `sprint-hil-26-gfx-wifi/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` | 匹配配方和 Stage 1 要求的基线镜像 |
| `sprint-hil-45-metrics/images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img` | `43bb1ca60e578ffc450daaf0a88e283c877dfcbbdfaf6df56284536bf1836414` | 现存同名镜像，未匹配配方要求的 `4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15` |

在 `1824046` 所属工作树运行 `python3 -B scripts/replay-r45-driver.py --verify`，9 项归档回放检查通过。v6 归档的看门狗耗时 600 秒，连续滚动字段为 `false`，原预算退出码为 `1`。这份回放可供集成复验。新候选须从冻结提交重建，真机通过以相同候选和尝试编号的串口、动作、录像、预算和 Fastboot 回执为准。Run 44 随后按各自预算验收竖屏和横屏窗口。[Run 45 历史报告](../../sprints/20261208/hil-run45-metrics/REPORT.md) · [发布检查](../../.agents/skills/elish-release-preflight/SKILL.md)

## Alma 发布审批接入

`572e30b8a8b53d3572e635b9b1da3cd60271841b` 的 `docs/release-review-handoff-migration.md` 记录真实 Alma 裁决回读和 OpenSSH 验签方式。20 项离线复验使用临时密钥，同一系统账户执行，覆盖裁决来源、签名绑定和拒绝路径。独立签批人保管私钥，发布验证服务管理信任配置与裁决归档，送审方交付冻结源码和制品。正式切换需要 `tier_1` 增量镜像和 `tier_2` 候选各自的来源记录、签批、门禁和拒绝回执。切换验收结束前，正式审查使用 Orca。[工作区规则](../../AGENTS.md)

## Agent 连续调度验收

当前 Alma CLI 提供 `alma plan` 的领取、提交、审查和阻断命令，也提供 `alma cron` 的定时触发。本工作区的 `alma plan status --json` 返回 `exists: false`。`19bda323e32654a4b9b1787a8846501fa2d5642a` 的 `docs/cookbook/run_metrics.md` 和 `scripts/elish-r45-pilot.py` 记录 SQLite 持久化领取、尝试和回执的离线试点，执行对象是 Run 45 归档回放。

调度实现代理先核对现有入口的并发领取及重启语义，明确由同一持久状态记录工程 DAG 的版本、执行身份、任务尝试和资源锁。领取要覆盖该节点所需的全部锁，并遵守实际主机和设备门禁。服务恢复时，先核对已登记的任务进程、外部执行回执和资源占用，再决定接续或重试。遇到等待授权的任务，记录所缺授权和解除条件，继续处理其他可执行工作。

验收代理从运行记录复核领取、证据验收、释放资源和再次领取的顺序。至少有一对真实任务的先决节点与后继节点在本轮执行。至少记录一次任务领取竞争、一次共享资源锁竞争、一次重启恢复，以及一个受阻节点与其余工作继续推进的证据。对设备或发布任务仍按对应节点取得回执。工作区的计划存在状态和定时触发记录可用于检查运行入口，完成状态由实际制品与节点验收凭据确定。[工程计划](../../NEXT_DAG_PLAN.md)

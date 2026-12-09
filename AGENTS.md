# UniXNU Elish 工作区规则

目标设备为 Xiaomi Pad 5 Pro `elish`（`551038f4`，SM8250），目标系统为 iPadOS 17.7.11（`21H461`）。工作依赖和验收条件见 [NEXT_DAG_PLAN.md](NEXT_DAG_PLAN.md)。

## 审查传输边界（2026-12-09）

本项目的独立审查由协调本任务的 Alma lead 派发并收取回执。禁止调用 Orca CLI 或应用、创建 Orca 终端、向旧审查机器人送审，或执行 `.local/**/request-stage2.sh` 等旧入口。Alma 审查通道不可用时，停止送审并报告协调线程。

审查请求首行必须包含 `pre_review` 回执中的 `ELISH_REVIEW_BINDING=<JSON>`。每次送审由 lead 派发独立只读 Alma 或 Codex（herdr）子线程。审查线程须独立于编码与构建线程，允许在原线程补充澄清和修正 JSON 格式。Codex 审查在派发时记录会话标识、首条请求标识和请求内容哈希，放行时重新核对。门禁以会话记录中最新的有效 JSON 裁决为准，核对原始裁决 SHA-256 及提交、差异和制品绑定。禁止自审、签署自己的裁决或伪造回执。

审查时优先使用只读工具查看文件。必须执行哈希复算、反汇编片段检索或离线测试时，尽量合并为一条只读汇总命令，减少重复人工确认。`pre_boot` 通过 `--alma-lead` 和 `--alma-review-thread` 指定派发者与独立审查线程。完整步骤见 [发布检查](.agents/skills/elish-release-preflight/SKILL.md)。

## 构建与主机

- 通过 [elish-ssh.sh](scripts/elish-ssh.sh) 的 `check`、`win-ps`、`wsl-run`、`wsl-push`、`wsl-pull`、`win-hil` 操作 Windows 与 WSL。构建和打包前后运行 `./scripts/elish-status.sh --gate`。
- `--gate` 返回 `0` 表示通过，`1` 表示违反保护树、配额或暂存约束，`2` 表示探测不可用。`--allow-offline` 仅用于离线检查，`--from-json` 用于离线复核；检查真机暂存时必须取得 Windows 的暂存和锁状态。
- WSL 的 `wt-b2-persist` 和 `UniXNU` 为受保护只读源码树，构建须使用独立工作树。配额上限：Mac 仓库 30 GiB，WSL `build/` 15 GiB，`ext4.vhdx` 220 GiB，由 [状态脚本](scripts/elish-status.sh) 核查。
- 接近配额时清理已结束且已合入的旧构建并执行 `fstrim`；Mac 侧清理 `.local/` 过时镜像，保留活动供体、`dsc-21H461`、`wifid`、`WidgetRenderer_Default`、`debug-token.txt`、活动证据和 `mac-night-cache`。
- 补丁、报告、裁决和 ABI 规格等文本纳入版本管理；镜像、供体和原始真机日志存放在 Git 忽略的 `.local/`。

## 真机与三级门禁

- 标准验证仅对 `551038f4` 使用临时 `fastboot boot`：启用看门狗的 `-debug-hil.img` 镜像与临时 `fastboot boot` HIL 运行在通过对应前置门禁与审查后即可执行，无需所有者批准；仅 `fastboot flash` 刷写或无看门狗（`-nodog.img`）构建必须完成全套离线检查、目标镜像真机验证并获得所有者明确批准。
- Windows `D:` 禁止写入，只读调用 `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1`。暂存使用 `C:\hil-staging\<run>\`、`C:\hil-runs\<run>\` 和 `-LockPath C:\hil-runs\hil.lock`，暂存前运行 `./scripts/elish-status.sh --gate --require-clean-hil`，确认 `fastboot_back=True` 后立即删除该轮暂存 `.img`。
- 所有交付按风险分级，统一通过 [前置门禁](scripts/elish-pregate.py) 执行确定性检查。**`elish-pregate.py` 必须退出 `0` 并输出 `PREGATE_STATUS=PASS`，lead 才能派发独立审查**。确定性检查失败时直接退回编码代理修复。
  - **`tier_0`（纯文档/DAG/非门禁辅助脚本）**。仅改文档、DAG 或不涉及门禁与主机护栏的脚本，基线覆盖至分支分叉点（`merge-base main HEAD`，禁止 `--diff-base` 收窄基线）。运行 `check-docs.sh`、`validate-dag.py`、`test-gates.py`，无需审查代理（`reviewer_required=false`）。凡修改门禁、护栏、测试或 hook 文件（`scripts/elish-pregate.py`、`scripts/elish-preflight-stage3.py`、`scripts/verify-release-invariants.py`、`scripts/elish-status.sh`、`scripts/elish_status_gate.py`、`scripts/elish-ssh.sh`、`scripts/elish_win_ps_guard.py`、`scripts/elish_wsl_extract.py`、`scripts/elish_win_hil.ps1`、`scripts/validate-dag.py`、`scripts/check-docs.sh`、`scripts/test-gates.py`、`.agents/hooks.json`、`.codex/hooks.json`）均须至少走 `tier_1`，由 Alma lead 派发独立增量审查。
  - **`tier_1`（受限快速实验 / 门禁增量审查）**。覆盖 `-debug-hil.img` 的 `userspace_metal`、`userspace_gpu`、`debug_tooling` 或 `read_only_kernel` 变更，以及 `gate_scripts`（上述 14 个文件与同步更新的 `AGENTS.md`/`README.md`/`NEXT_DAG_PLAN.*`/`docs/`/`specs/`/`.agents/notes/`/`.agents/skills/**/*.md`，无需镜像和 Stage 1 报告）。两类均不得触及 `data`、`ufs`、`pmic`、`power`、`pcie`、`mmu`、`irq`、`milestone`、`nodog`、`flash`。工作树须干净并绑定 `--diff-base`。镜像另须提供绑定提交的 `--fast-manifest` 与完整的 `--patch-root`/`--patch-dir`。`--phase pre_review` 通过后，由 Alma lead 派发 `delta_diff` 独立审查。`--phase pre_boot` 使用 `--delta-verdict` 提交原始 JSON，并提供 `--alma-lead` 和 `--alma-review-thread`。纯数值调参可在 `--diff-base` 和 `--numeric-only-tweak` 通过 Git 校验后免审。
  - **`tier_2`（完整双重门禁）**。覆盖内核电源、MMU、PCIe、IRQ、持久化 Data、UFS、里程碑及所有 `-nodog.img` 与刷写候选。先通过 `--phase pre_review`（`--require-clean-hil`、不变量校验、Stage 3 `--pre-stage2` 与仓库校验），再由 Alma lead 派发独立只读 Stage 2 审查。`--phase pre_boot` 使用 `--stage2-verdict` 提交原始 JSON，并提供 `--alma-lead` 和 `--alma-review-thread`。通过放行检查后方可按本节的设备与所有者授权规则暂存或启动。

## 调查与移植

- 调查子系统或编写驱动前检索 GitHub 和上游 `elish`、`SM8250`、`pipa`、`sheng`、`gts7xlwifi`、`AdrenoMetal`、`QcaBluetooth`、`ath12k` 提交，维护 [上游观察记录](notes/upstream-github-watch.md)。
- `21H461` 用户态、框架与 IOKit 契约以 `/Users/he/workspace/git_repo/iPadOS-21H461-wiki` 为准，缺失条目再补充二进制验证。
- 从操作系统、内核和驱动修复共同问题，避免按应用堆叠特例，以原厂 iPad 的横竖屏帧节奏、内存稳定性和响应时间为基准，量化并消除重复拷贝、阻塞与额外内存开销。

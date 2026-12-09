---
name: elish-release-preflight
description: 在暂存或启动 Elish b2-persist 镜像前执行发布检查，适用于重建的内核、GPU、Wi-Fi、音频覆盖层、launchd 策略和 ADT 改动。
---

# Elish 发布检查

按 [工作区规则](../../../AGENTS.md) 判定 `tier_0`、`tier_1` 或 `tier_2`，统一以 Git 提交哈希与确定性门禁回执为锚点。通过 `./scripts/elish-ssh.sh` 执行 WSL 命令与文件传输，受保护源码树、旧镜像和供体文件只读，生成文件留在工作树忽略目录。

## 审查渠道：Alma（2026-12-09 起）

本技能的 `bot:elish-reviewer` 仅表示独立审查职责。实际送审必须交由当前 Alma lead 派发至独立只读审查线程；不得调用 Orca CLI、启动 Orca、创建 Orca 终端，或执行旧的 `request-stage2.sh`。Alma 渠道不可用时停止并报告，不回退到 Orca。旧文中的 Orca 邮件交叉核验改为核验真实 Alma 审查记录；不得伪造 `msg_...` 或绕过校验器。若校验器尚不接受该记录，保持阻断，由门禁集成工作完成兼容和验证。

前置门禁 PASS、四项交接契约、独立裁决、制品 SHA-256 绑定和 `pre_boot` 放行条件保持不变；构建者不得自审放行。

## 三级门禁路由

| 级别 | 适用范围 | 确定性门禁 | 审查路由 |
|---|---|---|---|
| `tier_0` | 纯文档、DAG、非门禁辅助脚本（修改 `GATE_SCRIPTS` 14 个门禁/护栏/测试/hook 文件须走 `tier_1`+） | 分支基线（`merge-base main HEAD`）与工作树守卫、`check-docs.sh`、`validate-dag.py`、`test-gates.py` | 不唤醒审查代理（`reviewer_required=false`） |
| `tier_1` | `-debug-hil.img`（`userspace_metal` / `userspace_gpu` / `debug_tooling` / `read_only_kernel`）或纯 `gate_scripts` 增量改造（14 个门禁/护栏/测试/hook 文件及 `AGENTS.md`/DAG/`specs/`/`docs/`/`.agents/notes/`/`.agents/skills/**/*.md` 文档） | 干净工作树、`--diff-base` 绑定、状态门禁、仓库校验（镜像候选另须完整补丁校验、Stage 1 `.json`、Stage 3 `tier_1`） | 增量 `delta_diff`：`bot:elish-reviewer`（简单指标 `auto/gpt-6-luna`，门禁脚本与用户态图形推荐 `auto/gpt-6.2-sol`）；经 `--phase pre_boot --review-message-id` 放行（纯数值调参经 `git diff` 核实后 `reviewer_required=false`） |
| `tier_2` | 内核电源/MMU/PCIe/IRQ、Data/UFS、里程碑、`-nodog.img` 与刷写候选 | 干净工作树、`--require-clean-hil`、`--provenance` 构建凭据、完整补丁校验、Stage 1 `.json`、Stage 3 `tier_2`（先 `--pre-stage2`，后校验 `stage2-verdict.md` 与 `--review-message-id`） | 完整 Stage 2 只读审查：`bot:elish-reviewer`（`auto/gpt-6.2-sol`），交付 `stage2-verdict.md` 后经 `--phase pre_boot` 放行 |

## Stage 1 构建者与不变量检查

构建工作树按固定配方与顺序应用补丁并生成构建凭据（`image_sha256`、`recipe_sha256`、`components`）以及 Stage 1 `report.json`（必须包含 `target.boot_configuration` 与非空 `target.binary_markers`）。无看门狗镜像使用 `-nodog.img` 后缀。

使用 [不变量检查](../../../scripts/verify-release-invariants.py) 校验 `release-recipe.toml` 的 `patches.closed_inventory` 完整性、全部封闭清单补丁 SHA-256（`verified_patch_count == closed_inventory_count`）及构建凭据 / Stage 1 `report.json` 一致性。其产物统一命名为 `invariants-receipt.json`（避免与包含 `target`/`baseline` 表的 Stage 1 `report.json` 混淆）：

```sh
python3 scripts/verify-release-invariants.py --recipe "$recipe" \
  --candidate "$candidate" --baseline "$previous_release" \
  --provenance "$build_receipt" --stage1-report "$stage1_report_json" \
  --patch-root "$worktree_root" --out build/release-preflight/invariants-receipt.json
```

要求退出 `0` 且输出 `INVARIANTS_STATUS=PASS`（`PASS (0 blocks)`）；仅离线诊断抽查允许额外传入非门禁参数 `--allow-partial-patches`，门禁流程严禁使用。

## 确定性前置门禁（Fail-Fast）

唤醒 `bot:elish-reviewer` 前与暂存/启动前均须运行 [前置门禁](../../../scripts/elish-pregate.py)。任何脏工作树、状态漂移、配额超限、`closed_inventory` 缺失、补丁校验不全、看门狗标记冲突、非 `.json` Stage 1 报告或文档/测试失败都会立即以 `PREGATE_STATUS=FAIL` 非零退出，直接退回编码代理修复；传入 `--skip-repo-tests` 只会产出 `PREGATE_STATUS=INCOMPLETE`（退出 `2`），不得用于正式放行。

```sh
# tier_0（仅文档/DAG/非门禁辅助脚本；自动对齐 merge-base main HEAD 严防收窄基线）
python3 scripts/elish-pregate.py --tier tier_0 --out .local/pregate-tier0.json

# tier_1 门禁脚本增量模式（仅修改 GATE_SCRIPTS 14 个文件及配套文档时，无需虚拟镜像与 Stage 1 报告）
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_review \
  --diff-base "$base_sha" --out .local/pregate-tier1-gatescripts.json

# tier_1 镜像实验阶段一（--phase pre_review，必须提供 --diff-base 或绑定提交的 --fast-manifest 以及 --patch-root/--patch-dir）
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_review \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --patch-root "$worktree_root" \
  --diff-base "$base_sha" --out .local/pregate-tier1-prereview.json

# tier_1 阶段二（--phase pre_boot，校验增量裁决回执与 --review-message-id；纯数值调参须同时通过 --diff-base 与 git diff 数值校验）
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_boot \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --patch-root "$worktree_root" \
  --diff-base "$base_sha" --delta-verdict "$delta_verdict" \
  --review-message-id "$review_msg_id" --out .local/pregate-tier1-preboot.json

# tier_2 阶段一（唤醒 bot:elish-reviewer 前执行 --phase pre_review，必须提供 --provenance）
python3 scripts/elish-pregate.py --tier tier_2 --phase pre_review \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --provenance "$build_receipt" \
  --patch-root "$worktree_root" --diff-base "$base_sha" \
  --out .local/pregate-tier2-prereview.json
```

## Stage 2 持久化独立审查（`bot:elish-reviewer`）

已废除每次从零冷启动的一次性审查会话；Stage 2 独立只读审查与 `tier_1` 增量审查统一由持久化审查代理 `bot:elish-reviewer` 承担，并严格仅在 `elish-pregate.py` 输出 `PREGATE_STATUS=PASS` 后唤醒。

送审交接契约必须提供以下四项，提供完整增量契约时**严禁重复冷读全仓**：

1. **Git 提交与增量范围**：`HEAD` 提交 SHA 与增量 diff 区间（`<base_sha>..HEAD`）。
2. **变更清单**：变更文件路径与涉及的函数/符号列表。
3. **确定性回执路径**：`elish-pregate.py` 回执路径、Stage 1 `report.json` 路径、`invariants-receipt.json` 路径及 Stage 3 回执路径。
4. **目标制品锚点**：`candidate`、`baseline`、`recipe` 的路径与 SHA-256（来自 Stage 1 与前置门禁回执）。

`tier_1` 仅对增量语义 diff 与关键边界做轻量复核并交付增量裁决回执（优先采用结构化 `.json` 裁决以实现 `git_head`/`diff_range` 字段严格等值绑定，优于仅作子串匹配的 Markdown 裁决；涉及 `.agents/skills/**/*.md` 的 `tier_1` 审查必须同步审阅技能提示词正文）；`tier_2` 由 `bot:elish-reviewer` 核对真实汇编分支、边界检查、错误返回、清理顺序、launchd/Jetsam 策略与签名后，交付包含 `VERDICT: PASS (0 BLOCKs)` 及三角色 SHA-256 绑定的 `stage2-verdict.md`（或结构化 JSON）。发现阻断直接交回编码代理，修订后重新执行前置门禁。`--review-message-id` 在离线门禁仅作 `msg_...` 格式校验及与裁决文本对齐，事后通过 `pre_boot` 回执记录的 `verdict_sha256` 与 Orca 邮件记录交叉核验。

## Stage 3 与暂存前放行

[Stage 3 检查](../../../scripts/elish-preflight-stage3.py) 接受 `--tier tier_1|tier_2`，严格要求 `.json` 格式的 Stage 1 报告、完整补丁校验、看门狗 `boot_configuration` / `binary_markers` 与 `-debug-hil.img` / `-nodog.img` 一致性、干净工作树、UTC 状态快照新鲜度（默认 `--max-status-age-sec 600`）和受保护源码树指纹。`tier_1` 必须由 `--diff-base`（或绑定 `git_head` 的 `--fast-manifest`）验证变更路径，并拒绝 `data|ufs|pmic|power|pcie|mmu|irq|milestone|nodog|flash` 路径。

`tier_2` 在 `bot:elish-reviewer` 交付 `stage2-verdict.md` 后执行阶段二放行校验（`--phase pre_boot`），确认 `PREGATE_STATUS=PASS` 与 `STAGE3_STATUS=PASS` 后才允许暂存或启动：

```sh
python3 scripts/elish-pregate.py --tier tier_2 --phase pre_boot \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --provenance "$build_receipt" \
  --patch-root "$worktree_root" --stage2-verdict stage2-verdict.md \
  --review-message-id "$review_msg_id" --out .local/pregate-tier2-preboot.json
```

采样启动耗时和帧间隔时，使用 `./scripts/elish-run-metrics.py` 对原始串口日志执行约定预算检查并保留 JSON。

就人工放行边界而言，带看门狗的 `-debug-hil.img` 与临时 `fastboot boot` 真机运行经对应分级门禁及审查放行即可执行，无需所有者签批；只有 `fastboot flash` 刷写或 `-nodog.img` 无看门狗构建才须取得所有者明确批准。

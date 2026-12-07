---
name: elish-release-preflight
description: 在暂存或启动 Elish b2-persist 镜像前执行发布检查，适用于重建的内核、GPU、Wi-Fi、音频覆盖层、launchd 策略和 ADT 改动。
---

# Elish 发布检查

按 [工作区规则](../../../AGENTS.md) 判定 `tier_0`、`tier_1` 或 `tier_2`，统一以 Git 提交哈希与确定性门禁回执为锚点。通过 `./scripts/elish-ssh.sh` 执行 WSL 命令与文件传输，受保护源码树、旧镜像和供体文件只读，生成文件留在工作树忽略目录。

## 三级门禁路由

| 级别 | 适用范围 | 确定性门禁 | 审查路由 |
|---|---|---|---|
| `tier_0` | 纯文档、DAG、仓库脚本 | `check-docs.sh`、`validate-dag.py`、`test-gates.py` | 不唤醒审查代理（`reviewer_required=false`） |
| `tier_1` | `-debug-hil.img` 且仅改 `userspace_metal` / `userspace_gpu` / `debug_tooling` / `read_only_kernel` | 状态门禁、不变量校验、Stage 3 `tier_1` 与仓库校验 | 增量 `delta_diff`：`bot:elish-reviewer`（`auto/gpt-6-luna` 或 `auto/gpt-6.2-sol`；`--numeric-only-tweak` 可跳过） |
| `tier_2` | 内核电源/MMU/PCIe/IRQ、Data/UFS、里程碑、`-nodog.img` 与刷写候选 | `--require-clean-hil`、不变量校验、Stage 3 `tier_2`（先 `--pre-stage2`，后校验 `stage2-verdict.md`） | 完整 Stage 2 只读审查：`bot:elish-reviewer`（`auto/gpt-6.2-sol`），交付 `stage2-verdict.md` |

## Stage 1 构建者与不变量检查

构建工作树按固定配方与顺序应用补丁并生成构建凭据（`image_sha256`、`recipe_sha256`、`components`）。无看门狗镜像使用 `-nodog.img` 后缀。使用 [不变量检查](../../../scripts/verify-release-invariants.py) 校验 `release-recipe.toml` 的 `patches.closed_inventory` 完整性、配方不变量、补丁文件 SHA-256 及 Stage 1/构建凭据一致性：

```sh
python3 scripts/verify-release-invariants.py --recipe "$recipe" \
  --candidate "$candidate" --baseline "$previous_release" \
  --provenance "$build_receipt" --stage1-report "$stage1_json" \
  --patch-dir "$patches_dir" --output build/release-preflight
```

要求退出 `0` 且输出 `INVARIANTS_STATUS=PASS`（`PASS (0 blocks)`）。

## 确定性前置门禁（Fail-Fast）

唤醒 `bot:elish-reviewer` 前必须运行 [前置门禁](../../../scripts/elish-pregate.py)。任何状态漂移、配额超限、`closed_inventory` 缺失、补丁哈希不匹配、看门狗标记冲突或文档/测试失败都会立即以 `PREGATE_STATUS=FAIL` 非零退出，直接退回编码代理修复，严禁空耗审查上下文。

```sh
# tier_0
python3 scripts/elish-pregate.py --tier tier_0 --out .local/pregate-tier0.json

# tier_1（支持 --diff-base / --changed-paths / --fast-manifest）
python3 scripts/elish-pregate.py --tier tier_1 \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report" --diff-base "$base_sha" \
  --out .local/pregate-tier1.json

# tier_2 阶段一：唤醒 bot:elish-reviewer 前执行（--phase pre_review）
python3 scripts/elish-pregate.py --tier tier_2 --phase pre_review \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report" --diff-base "$base_sha" \
  --out .local/pregate-tier2-prereview.json
```

## Stage 2 持久化独立审查（`bot:elish-reviewer`）

已废除每次从零冷启动 `codex exec` 会话；Stage 2 独立只读审查统一由持久化审查代理 `bot:elish-reviewer` 承担，并严格仅在 `elish-pregate.py` 输出 `PREGATE_STATUS=PASS` 后唤醒。

送审交接契约必须提供以下四项，提供完整增量契约时**严禁重复冷读全仓**：

1. **Git 提交与增量范围**：`HEAD` 提交 SHA 与增量 diff 区间（`<base_sha>..HEAD`）。
2. **变更清单**：变更文件路径与涉及的函数/符号列表。
3. **确定性回执路径**：`elish-pregate.py` 回执路径、Stage 1 `report.json` 路径及 Stage 3 回执路径。
4. **目标制品锚点**：`candidate`、`baseline`、`recipe` 的路径与 SHA-256（来自 Stage 1/前置门禁回执）。

`tier_1` 仅对增量语义 diff 与关键边界做轻量复核；`tier_2` 由 `bot:elish-reviewer` 核对真实汇编分支、边界检查、错误返回、清理顺序、launchd/Jetsam 策略与签名后，交付包含 `VERDICT: PASS (0 BLOCKs)` 及三角色 SHA-256 绑定的 `stage2-verdict.md`（或结构化 JSON）。发现阻断直接交回编码代理，修订后重新执行前置门禁。

## Stage 3 与暂存前放行

[Stage 3 检查](../../../scripts/elish-preflight-stage3.py) 接受 `--tier tier_1|tier_2`，校验 `patches.closed_inventory`、Stage 1 看门狗 `boot_configuration` / `binary_markers` 与 `-debug-hil.img` / `-nodog.img` 的一致性、UTC 状态快照新鲜度（默认 `--max-status-age-sec 600`）和受保护源码树指纹。`tier_1` 可通过 `--fast-manifest`、Stage 1 JSON `changed_paths` 或 `--changed-paths` / `--diff-base` 核验范围，并拒绝 `data|ufs|pmic|power|pcie|mmu|irq|milestone|nodog|flash` 路径。

`tier_2` 在 `bot:elish-reviewer` 交付 `stage2-verdict.md` 后执行阶段二放行校验（`--phase pre_boot`），确认 `PREGATE_STATUS=PASS` 与 `STAGE3_STATUS=PASS` 后才允许暂存或启动：

```sh
python3 scripts/elish-pregate.py --tier tier_2 --phase pre_boot \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report" --stage2-verdict stage2-verdict.md \
  --out .local/pregate-tier2-preboot.json
```

采样启动耗时和帧间隔时，使用 `./scripts/elish-run-metrics.py` 对原始串口日志执行约定预算检查并保留 JSON。

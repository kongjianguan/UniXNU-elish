---
name: elish-release-preflight
description: 在暂存或启动 Elish b2-persist 镜像前执行发布检查，适用于重建的内核、GPU、Wi-Fi、音频覆盖层、launchd 策略和 ADT 改动。
---

# Elish 发布检查

按 [工作区规则](../../../AGENTS.md) 判定 `tier_0`、`tier_1` 或 `tier_2`，统一以 Git 提交哈希与确定性门禁回执为锚点。通过 `./scripts/elish-ssh.sh` 执行 WSL 命令与文件传输，受保护源码树、旧镜像和供体文件只读，生成文件留在工作树忽略目录。

## Alma 独立审查

当前 Alma lead 负责派发独立只读审查并归档原始裁决。使用独立的 Alma 或 Codex（herdr）子线程，审查线程须独立于编码和构建线程。禁止调用 Orca CLI 或应用、创建 Orca 终端、向旧审查机器人送审、执行旧的 `request-stage2.sh` 或伪造回执。Alma 渠道不可用时停止送审并报告。

优先使用只读工具阅读文件。需要复算哈希、检索反汇编片段或运行离线测试时，将相关校验尽量合并为一条只读汇总命令，集中返回相关片段、校验结果和退出状态。

## 三级门禁路由

| 级别 | 适用范围 | 确定性门禁 | 审查路由 |
|---|---|---|---|
| `tier_0` | 纯文档、DAG、非门禁辅助脚本（修改 `GATE_SCRIPTS` 14 个门禁、护栏、测试或 hook 文件须走 `tier_1` 或以上） | 分支基线（`merge-base main HEAD`）与工作树守卫、`check-docs.sh`、`validate-dag.py`、`test-gates.py` | 无需独立审查（`reviewer_required=false`） |
| `tier_1` | `-debug-hil.img`（`userspace_metal` / `userspace_gpu` / `debug_tooling` / `read_only_kernel`）或纯 `gate_scripts` 增量改造（14 个门禁、护栏、测试或 hook 文件及配套文档） | 干净工作树、`--diff-base` 绑定、状态门禁、仓库校验。镜像另须 `--fast-manifest`、完整补丁校验、Stage 1 JSON 和 Stage 3 `tier_1` | Alma 独立 `delta_diff` 审查，凭原始 JSON 和 Alma 来源通过 `pre_boot`。纯数值调参经 Git 核实后可免审 |
| `tier_2` | 内核电源/MMU/PCIe/IRQ、Data/UFS、里程碑、`-nodog.img` 与刷写候选 | 干净工作树、`--require-clean-hil`、`--provenance` 构建凭据、完整补丁校验、Stage 1 JSON 和 Stage 3 `tier_2` | Alma 独立只读 Stage 2 审查，凭原始 JSON 和 Alma 来源通过 `pre_boot` |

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

送审前与暂存或启动前均须运行 [前置门禁](../../../scripts/elish-pregate.py)。脏工作树、状态漂移、配额超限、`closed_inventory` 缺失、补丁校验不全、看门狗标记冲突、非 JSON 的 Stage 1 报告或文档与测试失败都会输出 `PREGATE_STATUS=FAIL` 并非零退出。传入 `--skip-repo-tests` 会输出 `PREGATE_STATUS=INCOMPLETE` 并退出 `2`，不得用于正式放行。

```sh
# tier_0 使用分支基线
python3 scripts/elish-pregate.py --tier tier_0 --out .local/pregate-tier0.json

# tier_1 门禁脚本增量模式（仅修改 GATE_SCRIPTS 14 个文件及配套文档时，无需虚拟镜像与 Stage 1 报告）
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_review \
  --diff-base "$base_sha" --out .local/pregate-tier1-gatescripts.json

# tier_1 镜像实验阶段一
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_review \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --patch-root "$worktree_root" \
  --diff-base "$base_sha" --fast-manifest "$fast_manifest" \
  --out .local/pregate-tier1-prereview.json

# tier_2 阶段一
python3 scripts/elish-pregate.py --tier tier_2 --phase pre_review \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --provenance "$build_receipt" \
  --patch-root "$worktree_root" --diff-base "$base_sha" \
  --out .local/pregate-tier2-prereview.json
```

## 派发独立审查并归档裁决

`pre_review` 退出 `0` 且输出 `PREGATE_STATUS=PASS` 后，依据回执的 `reviewer_required` 和 `recommended_model` 派发审查。每次送审使用新建的独立子线程。以本轮 `pre_review` 回执为 `pre_review_receipt`，用下列命令生成请求首行，再附上交接材料与审查要求。

```sh
jq -r '"ELISH_REVIEW_BINDING=\(.review_binding | tojson)"' "$pre_review_receipt"
```

交接材料包含以下四项。纯门禁脚本审查使用空制品清单和仓库检查回执。

1. 冻结的 Git 提交、差异范围和差异 SHA-256。
2. 变更文件路径与涉及的函数或符号。
3. 前置门禁回执，以及适用的 Stage 1 报告、不变量检查回执和 Stage 3 回执。
4. 镜像的 `candidate`、`baseline` 和 `recipe` 路径及对应 SHA-256。

lead 将完整请求保存为 `review_request`，将 `review_agent` 设为 `alma` 或 `codex` 并派发。`tier_1` 核对差异与关键边界，涉及技能时同时审阅技能正文。`tier_2` 核对真实汇编分支、边界检查、错误返回、清理顺序、launchd/Jetsam 策略与签名。

```sh
alma lead spawn --lead "$lead_ref" --agent "$review_agent" --cwd "$worktree_root" \
  "发布独立审查" --file - < "$review_request"
```

Codex 审查在 `alma lead spawn` 返回后立即生成派发回执。该步骤从实际会话记录读取会话标识、首条请求标识、请求时间与内容哈希，并与 `review_request` 比对，供 `pre_boot` 复核会话确属本次派发。复用旧窗格会话或首条请求不一致时，回执生成失败。

```sh
python3 scripts/elish-pregate.py --tier tier_1 --write-review-dispatch \
  --alma-lead "$lead_ref" --alma-review-thread "$review_thread_ref" \
  --review-request "$review_request" --out "$review_dispatch"
```

审查者在最终回复中输出一个 JSON 对象，保留 `review_binding` 中的 `tier`、`git_head`、`diff_range`、`diff_sha256` 和 `artifacts`，并给出 `verdict`、整数 `blocks` 及审查发现。允许在原线程补充澄清或修正 JSON 格式，待回复完整后重新归档。门禁从完成的回复中选取最新可解析的 JSON 裁决，再核对绑定和 `PASS`、`blocks=0`。源码或制品发生变化时，重跑 `pre_review` 并重新派发。

lead 将裁决原文保存为 `.json`，保留原始空白与字段顺序，末尾缺少换行时补一个换行。门禁从已验证的本机 Alma 服务读取派发和会话记录，并核对裁决 SHA-256。`lead_ref` 使用 `alma:<lead线程编号>`。`review_thread_ref` 使用派发回执中的 `alma:<线程编号>`、`herdr:<会话窗格编号>` 或 `herdr:<计算机编号>/<会话窗格编号>`。

## Stage 3 与暂存前放行

[Stage 3 检查](../../../scripts/elish-preflight-stage3.py) 接受 `--tier tier_1|tier_2`，严格要求 `.json` 格式的 Stage 1 报告、完整补丁校验、看门狗 `boot_configuration` / `binary_markers` 与 `-debug-hil.img` / `-nodog.img` 一致性、干净工作树、UTC 状态快照新鲜度（默认 `--max-status-age-sec 600`）和受保护源码树指纹。`tier_1` 使用 `--diff-base` 到冻结提交的 Git 路径执行分级。`--fast-manifest` 的 `changed_paths` 必须与该范围的 Git 路径集合完全一致，缺少或多出路径都会阻断。包含 `data|ufs|pmic|power|pcie|mmu|irq|milestone|nodog|flash` 的路径会阻断 `tier_1`。

放行时复用送审的基线与输入。以下命令中的 `--alma-lead` 和 `--alma-review-thread` 用于核对 Alma 或 Codex 审查的派发记录与原始回复。Codex 审查另需传入 `--review-dispatch` 和 `--review-request`，核对会话标识、首条请求标识与请求内容哈希。原线程修正 JSON 格式后，传入新归档的裁决复核。纯门禁脚本审查通过后，核对 `PREGATE_STATUS=PASS` 和回执中的 `ready_for_merge=true`。镜像须取得 `PREGATE_STATUS=PASS`、回执中的 `stage3_status=PASS` 与 `ready_for_hil=true`，再按设备和所有者授权规则执行。

```sh
# tier_1 门禁脚本放行
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_boot \
  --diff-base "$base_sha" --delta-verdict "$delta_verdict_json" \
  --alma-lead "$lead_ref" --alma-review-thread "$review_thread_ref" \
  --review-dispatch "$review_dispatch" --review-request "$review_request" \
  --out .local/pregate-tier1-gatescripts-preboot.json

# tier_1 镜像放行
python3 scripts/elish-pregate.py --tier tier_1 --phase pre_boot \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --patch-root "$worktree_root" \
  --diff-base "$base_sha" --fast-manifest "$fast_manifest" \
  --delta-verdict "$delta_verdict_json" \
  --alma-lead "$lead_ref" --alma-review-thread "$review_thread_ref" \
  --review-dispatch "$review_dispatch" --review-request "$review_request" \
  --out .local/pregate-tier1-preboot.json

# tier_2 镜像放行
python3 scripts/elish-pregate.py --tier tier_2 --phase pre_boot \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report_json" --provenance "$build_receipt" \
  --patch-root "$worktree_root" --diff-base "$base_sha" \
  --stage2-verdict "$stage2_verdict_json" \
  --alma-lead "$lead_ref" --alma-review-thread "$review_thread_ref" \
  --review-dispatch "$review_dispatch" --review-request "$review_request" \
  --out .local/pregate-tier2-preboot.json
```

`tier_1` 的纯数值调参在两个阶段均使用 `--diff-base` 和 `--numeric-only-tweak` 通过 Git 校验，只有确认免审时才省略裁决与 Alma 来源参数。

采样启动耗时和帧间隔时，使用 `./scripts/elish-run-metrics.py` 对原始串口日志执行约定预算检查并保留 JSON。

就人工放行边界而言，带看门狗的 `-debug-hil.img` 与临时 `fastboot boot` 真机运行经对应分级门禁及审查放行即可执行，无需所有者签批；只有 `fastboot flash` 刷写或 `-nodog.img` 无看门狗构建才须取得所有者明确批准。

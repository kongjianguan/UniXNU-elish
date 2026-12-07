---
name: elish-release-preflight
description: 在暂存或启动 Elish b2-persist 镜像前执行发布检查，适用于重建的内核、GPU、Wi-Fi、音频覆盖层、launchd 策略和 ADT 改动。
---

# Elish 发布检查

按 [工作区规则](../../../AGENTS.md) 选择快速迭代或严格双重检查。使用分配的独立工作树和 `release-recipe.toml`，通过 `./scripts/elish-ssh.sh` 执行 WSL 命令与文件传输。受保护源码树、旧镜像和供体文件只读。生成文件留在工作树的忽略目录。真机操作和发布各自需要授权。

## Stage 1 构建者检查

按配方固定源码版本并顺序应用补丁。构建时记录实际输入，生成包含 `image_sha256`、`recipe_sha256`、`components` 的 JSON 凭据。组件记录 `source_pins`、`artifact_sha256`、`patches`、`scripts`，有序输入使用含 `id` 和 `sha256` 的对象。保留补丁应用、源码和构建证据。

在构建工作树使用 Python 3.11 或更新版本、Android `unpack_bootimg`、mtools、dosfstools 与 LLVM 18 的 `llvm-nm`、`llvm-objdump`。

```sh
python3.12 scripts/verify-release-invariants.py "$candidate" \
  --baseline "$previous_release" \
  --provenance "$build_receipt" \
  --dyld-cache-dir "$original_21H461_cache" \
  --output build/release-preflight
```

要求退出 `0`，同时保留带 `PASS (0 blocks)` 的 `report.md` 和 `report.json`。无看门狗镜像使用 `-nodog.img` 后缀。内核函数指纹变化时，逐项核对源码、控制流与反汇编，再更新配方。挂载和启动证据由实际观察该行为的授权运行记录。

## Stage 2 独立只读审查

启动新的 `codex exec --sandbox read-only --ephemeral` 会话，只提供实际语义差异、Stage 1 报告与目标二进制。审查遗漏补丁、无效参数、未核实的指令修正、无效 launchd 配置、同名插件抢占和回归。使用反汇编核对真实分支、调用、边界检查、错误返回和清理顺序。

保留审查原文和会话来源。由独立审查者交付 JSON，包含 `"verdict": "PASS"`、`"blocks": 0` 和 `"artifacts"` 对象。`artifacts` 分别以 `candidate`、`baseline`、`recipe` 为键，记录三个实际文件的 SHA-256。发现阻断时交回构建者，修订后的候选重新执行 Stage 1 和 Stage 2。

## Stage 3 暂存前复核

暂存或启动前生成最新的 `./scripts/elish-status.sh --json`，并复查受保护源码树。将 Stage 1 的 `report.md` 或 `report.json` 传入 `--stage1-report`。严格模式还须传入独立审核的 JSON。状态快照时间必须为 UTC，默认有效期为 600 秒，可用 `--max-status-age-sec` 调整。

```sh
python3 ./scripts/elish-preflight-stage3.py --tier strict \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-report "$stage1_report" --stage2-verdict "$stage2_json" \
  --status-json "$status_json" --out "$stage3_report"
```

要求退出 `0` 和 `STAGE3_STATUS=PASS`。Stage 3 证明提交给检查器的裁决、报告、实际文件摘要与新鲜状态一致。独立性与审查来源由执行者核对审查会话和其原始记录。启动与刷写授权遵循工作区规则。

快速迭代必须在 Stage 1 中标明 `-debug-hil.img` 候选，并在 Stage 1 JSON 顶层提供完整的 `changed_paths`（相对源码树的规范路径数组）和 `touch_surface`（`userspace_metal`、`userspace_gpu`、`debug_tooling` 或 `read_only_kernel`）。外部 `--fast-manifest` 使用同样两个字段，并增加按角色绑定三个 SHA-256 的 `artifacts`。基于构建的完整实际变更清单判断资格，包括配方引用的补丁和产物变化。允许范围由 [Stage 3 检查](../../../scripts/elish-preflight-stage3.py) 定义。接触持久化 Data 或低层控制、里程碑与发布镜像时使用严格模式。

采样启动耗时和帧间隔时，用 `./scripts/elish-run-metrics.py` 对原始串口日志执行约定预算检查，保留 JSON。预算超限时，本轮验收未通过。

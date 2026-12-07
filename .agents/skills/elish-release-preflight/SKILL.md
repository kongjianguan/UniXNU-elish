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

启动新的 `codex exec --sandbox read-only --ephemeral` 会话，只提供实际语义差异、Stage 1 报告与目标二进制。审查遗漏补丁、无效参数、未核实的指令修正、无效 launchd 配置、同名插件抢占和回归。针对变更的控制流，使用反汇编核对真实分支、调用、边界检查、错误返回及清理顺序。裁决写明候选、基线和配方 SHA-256，并给出 `VERDICT: PASS (0 BLOCKs)`。发现阻断时交回构建者，修订后的候选重新执行 Stage 1 和 Stage 2。

## Stage 3 暂存前复核

暂存或启动前生成最新的 `./scripts/elish-status.sh --json`，并复查受保护源码树。将 Stage 1 的 `report.md` 或 `report.json` 传入 `--stage1-log`。严格模式还须传入 `--stage2-verdict`。

```sh
python3 ./scripts/elish-preflight-stage3.py --tier strict \
  --candidate "$candidate" --baseline "$previous_release" --recipe "$recipe" \
  --stage1-log "$stage1_report" --stage2-verdict "$stage2_report" \
  --status-json "$status_json" --out "$stage3_report"
```

要求退出 `0` 和 `STAGE3_STATUS=PASS`。快速迭代使用 `--tier fast` 并省略 `--stage2-verdict`。保留检查凭据，核对暂存目标和硬件操作权限。

采样启动耗时和帧间隔时，用 `./scripts/elish-run-metrics.py` 对原始串口日志执行约定预算检查，保留 JSON。预算超限时，本轮验收未通过。

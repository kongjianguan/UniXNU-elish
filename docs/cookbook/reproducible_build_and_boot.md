# 可复现构建与临时引导手册

本手册说明如何从本仓库与固定基线源码树复现最新的 `elish` 调试镜像（`-debug-hil.img`）。面向普通开发者的精简版说明见 [docs/user/guide/building.md](../user/guide/building.md)。

## 前提条件

- 操作系统：Linux / WSL2（Ubuntu 24.04 推荐）或 macOS
- 工具：`git`、`python3`（3.11+）、`patch`、`clang`、`ld.lld`、`llvm-nm`、`mcopy`（`mtools`）、`fsck.fat`（`dosfstools`）
- 可选：`fastboot`（用于临时引导）、`rcodesign`、`zstd`
- 外部输入：见 [scripts/elish-build-lock.json](../../scripts/elish-build-lock.json) 中的 `upstream` 与 `user_supplied_inputs`

## 步骤

### 1. 检查本机环境与补丁完整性

```bash
python3 -B scripts/build-elish.py doctor
python3 -B scripts/build-elish.py verify-patches
```

预期输出：工具均显示 `OK`，且 `PATCH VERIFY OK (32 files verified against elish-build-lock.json)`。

### 2. 导出并应用最新补丁集

将基线板级仓库（commit `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`）导出到一个全新目录，按锁定顺序应用全部 19 项内核/板级补丁、5 项性能源码片段以及 `ElishFairPlay` 驱动：

```bash
python3 -B scripts/build-elish.py prepare-source \
  --base /path/to/elish-base-c581af28 \
  --out  /path/to/elish-prepared
```

预期结果：输出 `SOURCE READY` 并生成 `<out>/elish-source-manifest.json`。

### 3. 编写本地配置并执行构建预检

```bash
python3 -B scripts/build-elish.py init-config --out elish-build.toml
# 编辑 elish-build.toml 填入真实路径
python3 -B scripts/build-elish.py doctor --config elish-build.toml --strict
python3 -B scripts/build-elish.py build  --config elish-build.toml --dry-run
```

预期结果：`DRY-RUN OK`，且 `elish-build.toml` 被 `.gitignore` 忽略不会被误提交。

### 4. 构建内核并打包镜像

```bash
python3 -B scripts/build-elish.py build \
  --config elish-build.toml \
  --tag elish-latest \
  --jobs 8
```

如需验证三簇编码线程软绑定（默认关闭），追加 `--encode-prime`。构建完成后输出目录将包含：

- `<tag>-debug-hil.img`（体积校验 ≤ 195 MiB）
- `<tag>.manifest.json`（含镜像与内核 SHA-256、体积、启动参数）

### 5. 临时引导验证

设备进入 Fastboot（`18d1:d00d`）后，使用内存引导：

```bash
fastboot boot ./.local/build-out/elish-latest-debug-hil.img
```

> 请勿在未获明确批准的情况下使用 `fastboot flash` 写入设备分区。验证完成后确认设备可通过看门狗或重启回到 Fastboot。

## 历史说明

早期（2026-11-24）的 macOS + `build_ramdisk_userland.py` 诊断 RAMDisk 探针流程已由上述流程取代，相关历史证据保存在 `sprints/` 与 [控制台复盘记录](../postmortem/2026-11-24-console-stub-investigation.md) 中。

# UniXNU Elish

**Xiaomi Pad 5 Pro（`elish` / SM8250-AC）原生 iPadOS 17.7.11（`21H461`）移植仓库**

本仓库维护 `elish` 的最新驱动源码、有序内核补丁集、图形桥接补丁、可复现构建工具、工程计划（DAG）与真机验证记录，目标是让开发者**克隆仓库后即可按统一流程准备源码并构建最新进度的调试镜像**。

> **提示**：日常调试请使用带看门狗的 `-debug-hil.img` 执行临时 `fastboot boot`，避免在未充分验证前执行 `fastboot flash`。

## 当前进度（2026 年 12 月 · `v93`）

除 [NEXT_DAG_PLAN.md](NEXT_DAG_PLAN.md) 基础节点外，`origin/main` 已连续推进到 `v78` ~ `v93` 系列（详见 [sprints/](sprints/) 与 `scripts/wsl/elish-v*-recipes/`）：

| 模块 | 当前状态 | 说明 |
|---|---|---|
| 基础启动与早期看门狗 | 已验收 | `early-watchdog.patch` 保障早期死锁时自动回到 `fastboot` |
| 显示、背光与传感器 | 已验证（`v88`–`v91`） | 三态 Fence 消除黑屏；KTZ8866 指数背光曲线、ALS 持续刷新与霍尔皮套休眠/唤醒 |
| 触控与手写笔 | 已验证（`v81`–`v91`） | Novatek NT36523 120 Hz 触控、原生 WGP 手写笔（`v81-pen3` / `pen4`）及唤醒恢复 |
| 充电与日用性能 | 已推进（`v76`–`v80`） | CLPC 调频/功耗、GPU DCVS 20 ms 与 SMB5 快充（最高 22.5W QC 9V） |
| iCloud / App Store / iAuth | 已验证（`v83`–`v93`） | 原生 `AppleAuthImporter.app`、iCloud CloudKit/PCS/Drive/Photos/CalDAV 同步及 `fairplayd` Jetsam 修复 |
| USB（DWC3 / CDC-ACM） | 已实现 | 支持高速外设模式与串口诊断日志采集 |
| AdrenoMetal / Turnip 图形 | 持续迭代 | 已归档 Track 1–5、A650 FP16、LSE 与 IR3 优化配方 |
| 相机 / 蓝牙共存 / 完整发布 | 待推进 | 见 `NEXT_DAG_PLAN.md` |

最近进展详见 [CHANGELOG.md](CHANGELOG.md)。

## 快速开始：克隆并构建最新镜像

完整步骤（含 Linux/WSL 工具安装与用户自备输入清单）见 [构建指南](docs/user/guide/building.md)。

### 1. 克隆仓库并校验补丁清单

```bash
git clone https://github.com/kongjianguan/UniXNU-elish.git
cd UniXNU-elish
python3 -B scripts/build-elish.py doctor
python3 -B scripts/build-elish.py verify-patches
```

### 2. 准备已打好最新补丁的源码树

先准备固定基线 commit（`c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`）的 `elish` 板级树，然后导出并按 [elish-build-lock.json](scripts/elish-build-lock.json) 应用全部补丁：

```bash
python3 -B scripts/build-elish.py prepare-source \
  --base /path/to/elish-base-c581af28 \
  --out  /path/to/elish-prepared
```

### 3. 配置输入并构建 `-debug-hil.img`

```bash
python3 -B scripts/build-elish.py init-config --out elish-build.toml
# 编辑 elish-build.toml，填入 kernelcache、data_ramdisk、base_boot_img、驱动模块与工具路径
python3 -B scripts/build-elish.py doctor --config elish-build.toml --strict
python3 -B scripts/build-elish.py build  --config elish-build.toml --dry-run
python3 -B scripts/build-elish.py build  --config elish-build.toml --tag elish-latest --jobs 8
```

如需启用三簇编码线程软绑定（`elish-encode-prime=1`），在 `build` 命令后追加 `--encode-prime`。

### 4. 临时引导验证

```bash
fastboot boot ./.local/build-out/elish-latest-debug-hil.img
```

> 维护者原有的多机 SSH/WSL 自动化脚本仍保留在 `scripts/build-debug-hil.sh` 与 `scripts/build-performance-kernel.sh` 中，外部贡献者推荐使用上面无私有路径绑定的 `scripts/build-elish.py`。

## 文档导航

- **新用户入门**：[快速上手](docs/user/guide/getting-started.md) · [构建指南](docs/user/guide/building.md)
- **架构与手册**：[系统架构](docs/architecture.md) · [子系统文档](docs/subsystems/README.md) · [可复现构建与启动手册](docs/cookbook/reproducible_build_and_boot.md) · [运行度量](docs/cookbook/run_metrics.md)
- **工程计划与证据**：[工程计划 (DAG)](NEXT_DAG_PLAN.md) · [机器可读计划](NEXT_DAG_PLAN.json) · [实验报告归档](sprints/)
- **参与贡献**：[贡献指南](CONTRIBUTING.md) · [更新日志](CHANGELOG.md)

## 常用校验命令

```bash
python3 -B scripts/build-elish.py verify-patches
python3 -B scripts/validate-dag.py
./scripts/check-docs.sh          # Linux / macOS
```

## 目录结构

```text
drivers/        仓库维护的驱动与桥接补丁（AdrenoMetal、ElishFairPlay）
scripts/        公开构建入口（build-elish.py / elish-build-lock.json）、补丁集与校验脚本
docs/           架构、子系统、操作手册与用户指南
sprints/        按日期归档的实测报告、分析与验证补丁
specs/          规格说明
notes/          补充笔记
.agents/        协作约定与架构决策记录（ADR）
```

## 相关上游与声明

- 上游主框架：[UniXNU/UniXNU](https://github.com/UniXNU/UniXNU)
- 板级参考：[hpadmx/UniXNU-elish](https://github.com/hpadmx/UniXNU-elish) · [wh1stl3/UniXNU-enuma](https://github.com/wh1stl3/UniXNU-enuma)
- 本项目与 Apple Inc.、Xiaomi Corporation 或 Qualcomm Inc. 无关。所有专有固件、操作系统映像与第三方商标均归各自权利人所有。

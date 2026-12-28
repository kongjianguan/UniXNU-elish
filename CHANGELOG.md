# 更新日志

本文件记录 **UniXNU Elish** 仓库的关键里程碑与面向用户的变更。

## [2026-12-28] 仓库门面与公开可复现构建体系升级

### 新增
- 新增脱离维护者私有环境的公开构建入口 [scripts/build-elish.py](scripts/build-elish.py)（支持 `doctor`、`verify-patches`、`init-config`、`prepare-source`、`build`）。
- 新增锁定清单 [scripts/elish-build-lock.json](scripts/elish-build-lock.json)，固定基线 commit `c581af28...` 与 32 个核心补丁/驱动文件的 SHA-256。
- 新增配置模板 [elish-build.toml.example](elish-build.toml.example)（本地 `elish-build.toml` 已加入 `.gitignore`）。
- 新增 [docs/user/guide/getting-started.md](docs/user/guide/getting-started.md)、[docs/user/guide/building.md](docs/user/guide/building.md)、[CONTRIBUTING.md](CONTRIBUTING.md)、Issue 模板与 GitHub Actions CI。

### 变更
- 重写 [README.md](README.md)，更新至 `v93` 最新进度、模块状态表与快速开始。
- 更新 [docs/architecture.md](docs/architecture.md) 与 [docs/cookbook/reproducible_build_and_boot.md](docs/cookbook/reproducible_build_and_boot.md) 至 2026 年 12 月最新架构与流程。
- 精简并现代化 [AGENTS.md](AGENTS.md)，移除特定开发机的固定盘符与硬编码配额约束。
- 移除 [scripts/check-docs.sh](scripts/check-docs.sh) 中硬编码的 macOS `DEVELOPER_DIR` 路径。

## [2026-12-26 ~ 2026-12-28] `v78` ~ `v93` 日用、外设与 iCloud/App Store 里程碑

- `v93`：修复 `idroid-fairplayd` 6 MB Jetsam SIGKILL（提升至 2048 MB 与 32 GiB IO 上限）。
- `v92`：打包原生 `AppleAuthImporter.app` 与 `fairplayd` MCM/LS 自动注册，支持可选 BanGDream 采样。
- `v91`：KTZ8866 指数背光曲线、ALS 514 持续刷新、60 Hz 静止触控心跳与 CloudKit 诊断。
- `v87` ~ `v90`：合入 iOS 17 App Store 认证、iCloud CloudKit/PCS/Drive/Photos/CalDAV 同步、工厂背光标定、霍尔皮套休眠/唤醒与单调 Apple ID 时钟锚点。
- `v81` ~ `v83`：原生 NT36523 WGP 手写笔支持与 `tiann/iauth` 套件移植。
- `v78` ~ `v80`：日用与 60 fps 游戏发布配方、CLPC 调优、GPU DCVS 20 ms 与 SMB5 快充（v2–v2.3，最高 22.5W）。

## [2026-12-19] 图形栈、调度与安全实验归档

- 完成 A650 原生半精度（FP16）整库静态库构建与配对校验（`sprints/20261219/door-fp16/`）。
- 完成可信沙箱策略真机对照并记录止损结论（`sprints/20261219/door-trusted/`）。
- 接入三簇编码线程软绑定补丁 `elish-encode-prime.patch` 与 prime 整核镜像对（`sprints/20261219/door-prime/`）。
- 移除工作区旧版 hook 配置并同步门禁测试。

## [2026-12-11 ~ 2026-12-18] 基础显示、输入、媒体与看门狗收敛

- 合入 `early-watchdog.patch` 与 `elish-ufs-r45-watchdog.patch`，验证异常后自动返回 `fastboot`。
- 合入 `fence-tri-state.patch` 消除冷启动黑屏。
- 合入 `elish-performance.patch`、`elish-gpu-budget.patch`、`elish-gpu-application.patch`、`elish-managed-ram.patch`、`elish-appsync.patch`、`elish-venus.patch`、`elish-audio-hal.patch` 与 `drivers/ElishFairPlay/`。

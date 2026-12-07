# UniXNU Elish 工作区规则

目标设备为 Xiaomi Pad 5 Pro `elish`（`551038f4`，SM8250），目标系统为 iPadOS 17.7.11（`21H461`）。工作依赖和验收条件见 [NEXT_DAG_PLAN.md](NEXT_DAG_PLAN.md)。

## 构建与主机

- 通过 [elish-ssh.sh](scripts/elish-ssh.sh) 的 `check`、`win-ps`、`wsl-run`、`wsl-push`、`wsl-pull`、`win-hil` 操作 Windows 与 WSL。构建和打包前后运行 `./scripts/elish-status.sh --gate`。状态未自动注入时，手动运行 `./scripts/elish-status.sh`。
- `--gate` 以 `0` 表示通过，`1` 表示违反保护树、配额或所要求的暂存约束，`2` 表示探测不可用。`--allow-offline` 仅供离线工作使用，`--from-json` 供离线复核。要求检查真机暂存时必须取得 Windows 的暂存和锁状态。
- WSL 的 `wt-b2-persist` 和 `UniXNU` 为受保护的只读源码树。构建使用指定的独立工作树。Mac 仓库上限为 30 GiB，WSL 的 `build/` 上限为 15 GiB，`ext4.vhdx` 实际磁盘占用上限为 220 GiB。通过 [状态脚本](scripts/elish-status.sh) 的 `--gate` 执行检查。
- WSL 构建目录接近配额时，清理已结束且已合入的旧构建并执行 `fstrim`。Mac 仓库接近配额时，清理 `.local/` 内过时镜像和暂存文件，保留活动供体、`dsc-21H461`、`wifid`、`WidgetRenderer_Default`、`debug-token.txt`、活动证据和 `mac-night-cache`。
- 将补丁、报告、裁决和 ABI 规格等文本纳入版本管理。镜像、供体和原始真机日志存放在 Git 忽略的 `.local/`。

## 真机与发布

- 标准验证仅对 `551038f4` 使用临时 `fastboot boot`。执行 `fastboot flash` 必须完成目标镜像的全套离线检查和真机验证，并获得所有者明确批准。
- Windows `D:` 禁止写入。只读调用 `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1`。使用 `C:\hil-staging\<run>\`、`C:\hil-runs\<run>\` 和 `-LockPath C:\hil-runs\hil.lock`。暂存前执行 `./scripts/elish-status.sh --gate --require-clean-hil`。确认 `fastboot_back=True` 后立即删除该轮暂存的 `.img`。
- **快速迭代检查（Fast-Iteration Tier）**只适用于临时启动的 `-debug-hil.img`，且改动限于用户态 Metal、GPU 或诊断工具，或内核只读且无破坏性的逻辑。执行 Stage 1 与 Stage 3。
- **严格双重检查（Strict Dual-Gate Tier）**适用于持久化 Data 的写入、删除或迁移，UFS、PMIC、电源轨、PCIe 等低层控制，里程碑合并候选，以及所有 `-nodog.img` 和刷写候选。执行 Stage 1、独立只读 Stage 2 与 Stage 3。任何阻断都停止暂存和启动。见 [发布检查](.agents/skills/elish-release-preflight/SKILL.md)。

## 调查与移植

- 调查陌生子系统或编写驱动前，检索 GitHub 和上游的 `elish`、`SM8250`、`pipa`、`sheng`、`gts7xlwifi`、`AdrenoMetal`、`QcaBluetooth`、`ath12k` 提交和修复。维护 [上游观察记录](notes/upstream-github-watch.md)。
- `21H461` 用户态、框架与 IOKit 契约以 `/Users/he/workspace/git_repo/iPadOS-21H461-wiki` 为准。先查同版本记录，再补充缺失的二进制验证。
- 从操作系统、内核和驱动修复共同问题，避免按应用堆叠名单和特例。以原厂 iPad 的横竖屏帧节奏、内存稳定性和响应时间为基准，量化并消除重复拷贝、阻塞与额外内存开销。

# UniXNU Elish 工作区规则（无人值守精简版）

目标设备为 Xiaomi Pad 5 Pro `elish`（`551038f4`，SM8250），目标系统为 iPadOS 17.7.11（`21H461`）。工程计划与量化验收标准见 [NEXT_DAG_PLAN.md](NEXT_DAG_PLAN.md)。

## 核心硬件安全红线（不可逾越）

1. **禁止未经主人明确批准执行 `fastboot flash` 写入设备分区**（尤其是持久化刷写与 `-nodog.img`）；日常验证一律使用带看门狗的 `-debug-hil.img` 执行临时 `fastboot boot`，并确认验证结束后设备自动回到 `fastboot`（`18d1:d00d`）。
2. **禁止写入 Windows `D:` 盘**，只读调用 `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1`；暂存统一放在 `C:\hil-staging\` 与 `C:\hil-runs\`，跑完清理暂存镜像。
3. **单一源码真值原则**：所有驱动修改（`Adreno650`、`GopFramebuffer`、`ElishPogo`、`NovatekNT36523`、`QcomDwc3`、`T970Audio` 等）必须收拢进受控源码树并及时合入 `main`，禁止只留在分支或零散临时脚本中。

## 磁盘配额、清理与构建预留

1. 以 `scripts/elish_status_gate.py` 的字节值为准，1 GiB = 1,073,741,824 字节。Mac 整个仓库按 `du -sk` 乘以 1024 计量，硬上限 **68 GiB**，61.2 GiB 触发、54.4 GiB 停止。WSL 仅按 `du -sb /home/misaka/workspace/unixnu-elish-build/build` 计量，硬上限 **20 GiB**，18 GiB 触发、16 GiB 停止。Windows 按已注册发行版中 `GetCompressedFileSizeW` 返回的最大 `ext4.vhdx` 实占字节计量，硬上限 **220 GiB**，198 GiB 触发、176 GiB 停止。严禁移动目录规避计量。缺失读数不得当作空闲空间。
2. 使用 `python3 -B scripts/elish-clean.py --dry-run` 查看完整本地清理计划。得到单独授权后使用 `python3 -B scripts/elish-clean.py --apply` 处理全部安全候选并复核。90% 和 80% 用于压力告警和解除告警，手动清理以安全候选耗尽为停止条件。`python3 -B scripts/elish_disk.py --dry-run` 配合 `--profile debug`、`--profile no-pull` 或 `--profile venus` 检查构建峰值。`scripts/build-debug-hil.sh --dry-run`、`scripts/build-debug-hil.sh --no-pull --dry-run`、`scripts/build-venus-hil.sh --dry-run`、`scripts/build-bangdream-metal.sh --dry-run` 仅执行磁盘预检。使用 `python3 -B scripts/simulate-elish-disk.py` 复验边界和重建保护。状态钩子、构建预检和 dry-run 均不得删除文件。WSL 与 Windows 只报告压力和缺口，禁止自动删除远端数据或压缩虚拟磁盘。
3. 扫描构建清单、输入依赖与真机凭据。仅对清单和 SHA-256 均通过验证的本机历史调试镜像、内核和图形构建副本使用透明压缩或 APFS 写时复制，保留原路径，原子交换前后核对内容与权限。逻辑大小、配额用量、共享副本分别记录。仅删除明确登记的过期日志、冗余镜像及经构建清单和独立副本双重验证的暂存文件。`.local/disk-disposable.json` 的键为相对于 `.local/` 的顶层或 `images/<标签>/` 中的普通 `.log` 和 `.img` 路径，值须含 `sha256`，镜像还须有 `keep` 指向未登记删除的同内容文件，日志至少 7 天未修改。每次执行重新核实身份、引用与占用状态。归属不清的对象、活动工作树、源码、锁、令牌、测试证据、供体、增量编译缓存、SDK、固件及其他高重建成本依赖全部保护。WSL 的 `wt-b2-persist`、`UniXNU` 保持只读。增量构建目录归属不清或依赖异常时立即停止，禁止删除整个目录后重建。
4. `.local/disk-history.json` 只在执行清理时按批次记录状态变化、相对路径、删除时间与字节数。删除后 24 小时内重建的对象自动保护，禁止反复删除和重建。记录最多 512 项，达到容量时保留保护记录并停止新增删除。不得把预计释放量计入可用空间。
5. 构建先取得独占预留并核对当前用量、硬上限与实际可用空间，再暂存或写入。Mac 拉取镜像至少预留 512 MiB，覆盖 195 MiB 镜像及同时存在的传输归档和附属文件；仅远端构建预留 16 MiB。WSL 按 4 GiB 构建增量预留，虚拟磁盘和所在卷按 6 GiB 预留，包含解包、打包及读回复核。空间不足时列出缺口和可核实候选，阻止新增大写入。磁盘检查独立于原有发布、保护树和真机安全门禁，不能代替任何放行凭据。

## 无人值守执行与防缩水铁律

1. **禁止“下一轮再做”或询问是否继续**：目标已明确，自主解决构建、路径与链接问题并推进到底；仅在需要主人物理操作（按键/插拔）或最终 `fastboot flash` 审批时停下。
2. **反盲试规则**：同一测试连续两次读数完全一致时，立即停止重复刷镜像，转向代码/反汇编根因分析。
3. **严格机器验收**：每个 DAG 节点必须满足 `NEXT_DAG_PLAN.json` 中 `done_means` 的量化指标，并将原始串口日志/截图路径写入 `sprints/` 报告后，方可标记为 `done` 并触发 `python3 scripts/validate-dag.py --write-markdown`。
4. **审查机制简化**：临时 `fastboot boot` 验证取消独立审稿线程等待和 SHA-256 绑定流程，由 `autonomous-loop.py` 定时巡检 + 机器指标断言完成闭环验收。

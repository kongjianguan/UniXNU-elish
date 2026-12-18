# Windows 本机重封装与原神开门对照

日期 2026-12-18。封装源码 `13e02c2b92586cc8066d675107711f18fdf5b891`，采集源码 `4ae0856abf4fcb20c2272fb89aa05c3eaff438cc`。工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`。只读供体 `D:\workspace\git_repo\UniXNU-elish`。目标 `551038f4`、`elish`、`21H461`，只通过 `win-hil` 临时启动 R45 900 秒镜像，不写设备分区。

## 独立来源

四份旧图形配方都依赖 `door-73depth` 的镜像、配方、清单、构建回执、Stage 1 报告和不变量回执。本机输入表按摘要未找到这六份原件。新配方不重用旧放行结果，也不在旧配方中删除依赖。[输入核验](../../../scripts/wsl/door_inputs.py)和[镜像打包](../../../scripts/wsl/door_image.py)从以下来源重建。

- `p2-v11` 提供 boot 容器、原始 FAT、ADT 和 scratch。核实引导区 SHA-256 `a01387f3a61c150696b2ae7d410dea80e27ddff76720c9df3e994cfc7d050bab`，111 个原有模块。引导区摘要与内部加载器文件摘要不同。
- `door-k73ledger` 提供内核和启动配置。内核 `ff0b763720ef74a78d2a89486247c85e113d6fc7bf1efd865f6660c7f172edbe` 与原镜像读回一致。检查 337 条来源记录、30 项构建摘要、81 项 XNU 补丁与原始顺序回执，历史脚本取自 `4d737c0`。未使用当前 WSL 增量目录冒充旧内核。
- `ipa-service01` 提供 135 个附加文件及原九个信任模块。200 项配方输入逐一验证，旧受控文件从 `04ba21f` 按摘要取回并独立保存。服务代码页、签名、授权与第九个模块一致。授权按当时的 `build.py` 在原模板上增加辅助功能及 `InstallForLaunchServices`，未使用当前源码重签服务。
- 从 `profile73reuse` 原始增量恢复签名图形包，在内存替换 Metal 并构造第十个信任模块，六个 FAT 文件的 SHA-256 均与 `door73at` 记录相同。此为文件级复现，不声称容器字节完全相同。未使用 `door-73depth` 或 `door-73reuse` 整机作为构建输入。
- 读取 `win-draw-offset-03` 和 `win-draw-nohoist-03` 实际签名包，验证所有者签名、清单、源码、补丁次序、资源和代码页。只增加 `IR3_SHADER_DEBUG` 的 `nopreamble`，共同保留 `noearlypreamble`。Turnip CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`。两个镜像 FAT 仅附加包和信任缓存不同。附加包只改变 `NativeAdrenoMetal`、`gpu-build.json` 和 `_CodeSignature/CodeResources`。未修改画质、分辨率、采样或温控配置。

## 成品与复现

两组内存预演与正式落盘摘要一致。均通过 `fsck.fat -n`、Android 启动头、完整 FAT 读回、看门狗内核和参数、Stage 1、封闭补丁与构建回执核验。每个标签的原始配方、清单与校验记录在 `.local/images/<标签>/`，独立场次回执另在 `<标签>/<场次>/`。

| 标签 | 输入 / 补丁 | 整机 SHA-256 | 配方 SHA-256 |
|---|---:|---|---|
| `gfx-win73-offset-01` | 473 / 200 | `455e57b6b4cd3d26487a78ea6952b64f7c13c176c470e37cf1f7a09fa30ba520` | `02e904fc0c27388fc52efcc4385c33071b40cf4d61cb794fd48a905519aa4888` |
| `gfx-win73-nohoist-01` | 474 / 201 | `7f6ca8ce4a13f47080e4db98a9a61270b0db8a65e90f8b5514918bfd0b02c79f` | `eb62f1d1a1594315737a38cd699f88613899d438e11264b4fb72307d7d470e0a` |

使用 Ubuntu `misaka`，在 C 盘仓库根目录执行。`--stage` 只增加缺少的、已核对的本机副本，`--check` 不保存镜像。`--pair` 只在已提交的干净源码上接受全新系列号。依赖已签名组件及[离线回放](../upstream-sync/REPORT.md)所列固定来源。没有做内核冷编译。

```bash
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
python3.12 -B scripts/wsl/test-door-image.py
python3.12 -B scripts/wsl/test-windows.py
python3.12 -B scripts/wsl/door_image.py --stage
python3.12 -B scripts/wsl/door_image.py --check
python3.12 -B scripts/wsl/door_image.py --pair 02
```

## 磁盘与本机副本

`no-pull --dry-run` 的 WSL `build` 为 17358813518 字节，上限 21474836480，4 GiB 预留仍缺 178944334 字节（170.65 MiB），清理候选为空。VHDX 实占 161705689088 字节，未超限。未删历史输入、未移动增量树。打包前取得 C、D 两份工作区的独占预留，两仓合计 17557653504 字节，C 卷可用 186295062528 字节，预留 2 GiB。仅写 C 盘，FAT 操作使用内存文件。首次补齐 173 项共 1133001506 字节。下表为新增超过 20 MB 的项目，全部跳过 Git。

| C 盘仓库路径 | 字节 | 用途、副本与重建条件 |
|---|---:|---|
| `.local/images/p2-v11/p2-v11-debug-hil.img` | 199303168 | P2 容器，D 同路径原件，须匹配固定摘要 |
| `.local/images/door-k73ledger/door-k73ledger-debug-hil.img` | 199307264 | R45 内核供体，D 同路径原件，须保留历史版本 |
| `.local/images/door-k73ledger/kernel.macho` | 127713280 | D 同路径副本，可从上一行 FAT 读回 |
| `.local/images/ipa-service01/ipa-service01-debug-hil.img` | 199307264 | 已签名服务，D 同路径原件，须匹配原回执 |
| `.local/dag-bangdream/images/usb-edb25-188m-boot-watchdog-debug-hil.img` | 199307264 | 服务基线，D 同路径原件，不作启动候选 |
| `.local/images/as1/as1-appsync-debug-hil.img` | 199307264 | 服务上游输入，D 同路径原件，需原有清单 |
| `.local/images/gfx-win73-offset-01/gfx-win73-offset-01-debug-hil.img` | 199303168 | 对照组，无保留暂存副本，用固定输入重封装 |
| `.local/images/gfx-win73-nohoist-01/gfx-win73-nohoist-01-debug-hil.img` | 199303168 | 试验组，无保留暂存副本，与对照组一同重封装 |

## 同机开门对照

**连续 300 秒稳定 60 FPS：FAIL。不采用 `nopreamble`。** 两个有效时长的窗口各只有一次，均有整场遥测错误，只作诊断。`door73at` 是历史参考而非本次随机交叉对照。原神 `7.3.0 (1277)` 沿用极高预设仅改 60 帧的既有配置；历史画布 2560×1600、主场景 1638×1024、粒子 819×512 四倍采样。本次未改设置，也未单独导出 `door-state`，不能以截图代替逐步骤规格、崩溃报告或游戏世界验证。

三场均独立完成 `preflight upstream`、建档、`tier_2`、Stage 3、Windows 入口与独占检查。首场 [win73off01](../live-upstream-win73off01/REPORT.md) 未确认画面且 COM 只到 `t=873`，不计入对照。修正主机跟读和计时后，用 [door-confirm.py](../../../scripts/elish-hil/door-confirm.py) 识别锁屏、桌面和连续三张运动画面，再由采集程序确认进程和截图新鲜度。正式窗口每 15 秒截图，三组各 21 张均不同。按设备窗口内同一进程的连续完成序列算 FPS，按相邻完成间隔最慢 1% 和 0.1% 的均值取倒数算 Low。合成与面板另计。

| 场次 | PID / 完成序列 | 秒 / 帧数 | FPS | 1% / 0.1% Low | 合成每秒 / 面板 Hz |
|---|---|---|---:|---|---|
| [door73at](../../20261217/live-upstream-door73at/REPORT.md) | 380 / 974–8913 | 300.457596 / 7940 | 26.426 | 18.090 / 12.394 | 26.430 / 120 |
| [win73off02](../live-upstream-win73off02/REPORT.md) | 371 / 2945–10576 | 301.735073 / 7632 | 25.294 | 12.430 / 6.790 | 25.287 / 120 |
| [win73nh01](../live-upstream-win73nh01/REPORT.md) | 376 / 913–6605 | 301.537562 / 5693 | 18.880 | 11.757 / 7.390 | 18.880 / 120 |

| 组别 | 完成间隔均值 / 中位 / P99 ms | GPU / schedule 均值 ms | 温控档 5 间隔数 / FPS | 档 5 GPU / schedule ms |
|---|---|---|---|---|
| reuse | 37.836 / 39.472 / 48.895 | 29.976 / 11.362 | 3810 / 26.388 | 29.954 / 11.310 |
| offset | 39.534 / 40.309 / 61.106 | 29.482 / 13.917 | 3222 / 25.222 | 29.488 / 14.387 |
| nohoist | 52.964 / 53.136 / 67.470 | 45.709 / 13.334 | 3424 / 19.035 | 45.627 / 13.224 |

只统计两端温度读数都有效、同档且相隔不超过 4 秒的内部间隔。三组共同档位只有 5。相对 offset，nohoist 在该档 FPS 下降 24.53%，GPU 增加 16.140 ms（54.73%）。另两组共有的档 6 为 26.154 对 18.897 FPS，档 7 为 23.550 对 18.636 FPS。样本量和温度分布不等，不外推为所有场景收益。两组都没有超过历史参考。

## 慢帧与证据边界

在上述 WSL 环境执行 `python3.12 -B sprints/20261218/door-image/compare.py win73off02 win73nh01`。复算核对图像和串口摘要、场次、门禁、镜像、内核、参数、图形组件和服务。输出 `diagnostic_only=true`。仅对已登记的截断文件按精确 SHA-256 和尾部特征解析已闭合的窗口，不生成通过回执。下表每个间隔配对其结束帧的 `schedule`、`gpu` 字段，单位毫秒；二者可能重叠，不能相加，也不代表编码线程 CPU 时间。

| 组别 | 最低 GPU | 间隔 ≤16667 µs / 总数 | 超 50 ms 数 / 间隔 / schedule / GPU 均值 | 其余数 / 间隔 / schedule / GPU 均值 |
|---|---:|---|---|---|
| reuse | 28.966 | 0 / 7939 | 61 / 57.119 / 28.709 / 30.050 | 7878 / 37.687 / 11.229 / 29.976 |
| offset | 27.981 | 3 / 7631 | 345 / 59.596 / 27.100 / 29.672 | 7286 / 38.584 / 13.293 / 29.473 |
| nohoist | 43.582 | 6 / 5692 | 3010 / 59.049 / 7.014 / 45.806 | 2682 / 46.135 / 20.421 / 45.599 |

offset 长帧伴随更高的调度读数，GPU 均值只差约 0.20 ms；nohoist 的两类帧 GPU 均高于 45 ms。即使最低 GPU 读数也高于 16.667 ms 预算。保留前导程序，优先定位 GPU 主通路和 offset 的调度长尾；需要在正式窗口外读回逐步骤、线程和新崩溃记录，再与历史第 4、9、13 步对齐。三组串口可见 GPU 故障、重启、SMMU、VM 失败和显存拒绝均为 0，不能据此填报完整回归通过。

- offset 队列为 `failed`。`t=900` 时 `accepted=18607`，`retired=retires=18606`。301 个采样点中 83 个差 1，218 个差 0。[显示路径](../../../scripts/wsl/patches/elish-display-pace.patch)的接收、退休分阶段发生，最后一帧可能在途，不能证明丢帧；不放宽[计数门禁](../../../scripts/elish-run-metrics.py)。
- nohoist 队列为 `blocked`。末次三项均为 14159，Windows COM5 和仓库串口副本都只收到 `[c3-gui] watchdog deadline r`。保留原字节。[到期处理](../../../scripts/wsl/patches/elish-performance.patch)等待 USB 排空的时间有上限，尚不能区分设备发送与主机接收截断。完整到期行检查仍拒绝本场。
- 三份实测报告分别列出串口、截图、门禁和恢复路径。三场均未发送提前重启，Windows 均确认同一 `551038f4`、`elish`、`18d1:d00d` 自动归还，暂存已清理、锁已释放。USB 归还不替代串口完整性。三次 `finalize` 均为 `pass_nodes=[]`、`applied=false`，不修改指标。`P0-UPSTREAM-GFX` 保留 `ready`，邦多利、桌面及冷暖启动完整回归仍待验证。

## 显示提交与长尾分解

`nopreamble` 关闭通用前导提升，不代表所有阶段完全没有前导，也不能把差异只归于片元。[实测开关范围](../door-draw/REPORT.md)与 [Metal 的记录路径](../../../drivers/AdrenoMetal/bridge/door_profile.py)需分开看。实编 `NativeBridgeMetalFrontend.mm` 的 `didSchedule` 取从提交到调度回调的时差，`recordApplicationFrame` 读 GPU 起止时间。显示补丁的 `submit` 则是接受显示请求的时刻，不是游戏提交。`begin→ready` 覆盖首次检查到 `gpuWrote` 放行，包括重试和唤醒；`done` 先于退休记账，不代表物理面板翻转。

用 [compare.py](compare.py) 复用 [stages](../../../scripts/bangdream-offline.py) 的阶段检查。对同一窗口内连续两个显示请求，有 `Δdone = Δsubmit + 本次耗时 − 上次耗时`，每次耗时为 `done − submit`。不将应用完成序列和显示序号按位置强行对应。单位毫秒。

| 组别 | 围栏段均值 / P99 / 最大 | Δdone 超 50 ms 次数 | 其中 Δsubmit 超 50 ms | Δdone 超 100 ms 次数 | 后一组 Δsubmit / 围栏段均值 |
|---|---|---:|---:|---:|---|
| reuse | 14.695 / 33.502 / 69.215 | 2715 | 72 | 4 | 76.504 / 38.166 |
| offset | 12.227 / 33.076 / 36.131 | 2512 | 396 | 21 | 123.627 / 16.359 |
| nohoist | 24.840 / 49.394 / 68.295 | 3062 | 2838 | 107 | 69.926 / 39.703 |

offset 组 21 个超 100 ms 的显示间隔中，两次接受请求的间隔全部超过 50 ms。最慢 `n=7622` 对应 `435.386 + 30.436 − 0.067 = 465.755`，本次围栏段 30.270。独立退休计数的最大间隔 465.768，两类标记时间不同；同理 nohoist 的 `Δdone` 超 50 ms 有 3062 次，退休记录为 3061 次。未用一种计数替代另一种。offset 的极端停顿主要发生在显示请求到达之前，而非当前请求的围栏等待；这不构成提前放行围栏的依据。

每条 `[bd-capture]` 仅有日志顺序，没有设备时间戳。将标记前已有的完成数记为 `k`，以首个完成间隔为 1，按与最近 `k` 的序号距离 ≤5 分组，边缘截断且不重复。offset 中邻近 231 个间隔有 5 个超 100 ms，其他 7400 个中有 8 个。5 个邻近样本集中在一次截图前后，不能当作 5 次独立复现。reuse 对应 0/229、1/7710；nohoist 对应 0/230、15/5462。不足以把卡顿归因于截图，所有样本仍计入 FPS 与 Low。优先补齐提交前的线程时间线和 GPU 步骤采样，不改变截图频率、围栏语义或温控。

`python3.12 -B sprints/20261218/door-image/test-compare.py` 4 项通过，覆盖错序、阶段倒置、截断、越界、跨进程、采集失败和重复计数。整机安全 5 项和 Windows 专项 14 项均通过。上文 `compare.py` 输出 SHA-256 为 `a2e8d89fac7a6d7b163303ee9769a497c545b1540661ce31e6e8b252f4633f48`。归还后 `--gate --require-clean-hil` 通过，巡检仍选中 `P0-UPSTREAM-GFX`。只读复测 VHDX 161721286656 字节；WSL 缺口未变，安全清理候选仍为空。

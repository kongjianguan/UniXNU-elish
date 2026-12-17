# 原神 7.3.0（1277）开门：分块绘制与 IR3 前导对照

状态：诊断，60 FPS **FAIL**。基线仍为 [door73at](../../20261217/live-upstream-door73at/REPORT.md)：300.457596 秒内完成 7,940 帧，26.426 FPS。没有新的上机结论，不据此改变 DAG。游戏世界未验证。

## 工作区与边界

从 `88144ab714fcaccd9fc2a7bf958c58b0b58663bd` 在 `C:\Users\he\.config\alma\scratch\UniXNU-elish` 独立维护 main。`D:\workspace\git_repo\UniXNU-elish` 仅作只读输入，未共享 Git 对象库。Ubuntu/misaka 在 C 盘使用 LLVM 20、Python 3.12、zstd 1.5.5 和 apple-codesign 0.29.0。C 盘 SDK 与 D 盘合法原件逐文件对比，历史 `profile73reuse/readback/build.json` 和 202 项输入、差分与基础文件按摘要核对。仅在 C 盘已忽略目录中构建图形组件，不占用 WSL 内核构建目录。

- WSL `build` 实占 17,358,813,518 字节，20 GiB 上限减去 4 GiB 预留后差 178,944,334 字节（170.65 MiB）。`no-pull` 预检没有可核实的清理候选。不清理、不移动缓存，不生成新 HIL 镜像。
- `.local/images/door-73depth/` 缺 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json` 和 `invariants-receipt.json`。`audit-reuse.py` 可匹配的历史源码候选来自 `18d8532` 及 `.local/images/hotapp02/inputs/door-ram02/scripts/`，不能替代上述原件。现存签名组件基底不等于完整镜像或历史回执。

首次 `win-draw-offset-01` 编译在 `NativeTurnipSmoke.h:15` 因 `vulkan/vulkan_core.h` 缺失中止，未生成组件。旧的 202 项输入中没有这组间接依赖。固定 Mesa 的头文件版本为 354，不能替代旧的 363。将 `KhronosGroup/Vulkan-Headers` 标签 `v1.4.363` 解析至提交 `6802bb4733b63ed5efd3adb308a6c885ef180ea1`，GitHub codeload 的 tar.gz SHA-256 为 `9044fbb356160e43201dc2094acb44c8a906722a63a35f48fc0f051579db9bb6`。归档 `include/` 下的 `vulkan/vulkan_core.h`、`vulkan/vk_platform.h`、`vk_video/*.h` 共 14 份与本机清单和 D 盘副本逐份一致。重建时在 `.local/elish-display/sprint-20261130/hil-run8/metal-input/include/` 保留这三组的相对路径。`verify-metal.py` 固定集合摘要并逐项纳入两组构建身份，不回填旧回执。

第二次 `win-draw-offset-02` 编译在 `NativeMetalBridgePhase.h:10` 缺 `bridge/NativeMetalBridge.h`。按 `scripts/upstream/graphics.lock.json` 的 AdrenoMetal `c9ebd2fb17253996f0a8d835c9ab7c2f740778e1` 核对它和 `bridge/FrontendChecks.h`。另核对 `GpuScanoutPresenter.h` 间接引用的 `NativeGOPWire.h` 与 `NativeHalfCodes.h`。WSL 的 `wifi-ajfix/wt/build/uniXNU-core` 中后者相同，前者缺 `NGP_XR10=4`，不能替换。用本机 Run43 和 Run8 的相应原件，新增 Clang 非系统依赖逐项校验。

## 实验选择

固定 Mesa `85fda3b36405bcaea8bffc64aa4f2651dc90770d`：`ir3_nir.c` 中 `ir3_nir_opt_prefetch_descriptors` 只在第七代及以后进入，A650 不以 `nodescprefetch` 做空对照。A6xx 的 `CP_LOAD_STATE6` 描述符预载不变。`ir3_compiler.c` 对第六代启用 `has_preamble`，`ir3_nir.c` 在 UBO 分析前按 `IR3_DBG_NOPREAMBLE` 决定是否调用 `ir3_nir_opt_preamble`。

以待上机的 `offset` 为对照，`nohoist` 只对原神在 `noearlypreamble` 后附加 `nopreamble`。它关闭通用前导提升，不是清空所有前导：UBO 等降低过程仍可生成前导，工作也可能转回每个线程。该开关影响多个着色阶段，不能直接归因于片元。IR3 的调试位参与管线缓存键。保留 `early=0`、原有工作组选择和全部画质设置，不采用曾重启的 `thread64`。只比较同场景、同温控档位的数据。

## 历史窗口复算

`hotspots.py` 使用 `draw-times.py` 的会话、镜像、摘要、设备自动恢复与分块检查，以及 `pass-timing.py` 的连续 26 步重建。历史原件在 D 盘 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 的 `result.json`、`console.log`、`door-window.json`、`door-state/profile.json`、`boot.log` 和 `timing.json`。截图与异常记录见 [aq](../../20261217/live-upstream-door73aq/REPORT.md)、[ar](../../20261217/live-upstream-door73ar/REPORT.md)、[at](../../20261217/live-upstream-door73at/REPORT.md)。`ar` 有 SpringBoard 异常，仅作诊断。

以下单位为毫秒。按帧排除任一步带 ALU、流量计数或逐绘制探针的样本。跨度为第 1 步开始到第 26 步结束，含步骤间隙，不含前后帧间隔。后三列分别先按同帧求和、求差，再取中位数，不能用列中位数相减代替。

| 场次 | 保留/重建 | 跨度 | 4+9+13 | 三步骤分箱后合计 | 扣掉三整步后 |
| --- | ---: | ---: | ---: | ---: | ---: |
| door73aq | 88/91 | 27.4655 | 16.509 | 15.5635 | 10.878 |
| door73ar | 77/83 | 27.971 | 16.759 | 15.817 | 11.156 |
| door73at | 80/86 | 27.952 | 16.714 | 15.7705 | 11.216 |

`door73at` 步骤 4、9、13 总耗时中位数分别为 4.488、6.398、5.8185，分箱结束到步骤结束分别为 3.8895、6.149、5.737。步骤间隙合计 1.7665。逐帧扣除最慢整步后仍为 21.4865，和旧报告只加步骤、不含间隙的 19.819 口径不同。若其他部分完全不变，逐帧计算 `(跨度−1000/60)/三步分箱后合计` 的中位数为 71.351%。这只是让抽样跨度进入预算的必要削减量，不是优化预测。分箱后还包括分块、同步、存储等工作，并非全部是着色器时间。

三场每场各三次分块采样，以下各组在九次里均排名第一。按着色器散列和状态一起分组。`at` 占比是同槽内该组时间除以全部绘制时间的中位数。计时探针本身有开销，12 个槽不在同一帧，不能据此直接计算 FPS。

| 步骤 | 散列 / flags | 每槽绘制 | aq / ar / at 中位微秒 | at 占比 | FS / 前导 / 寄存器 |
| --- | --- | ---: | --- | ---: | --- |
| 4 | 9d6a2220 / 5639 | 38 | 2957.760 / 2965.300 / 2952.248 | 77.476% | 392 / 493 / 8 |
| 9 | 99641ee0 / 1537 | 28 | 2655.120 / 2637.024 / 2643.420 | 39.944% | 207 / 527 / 10 |
| 13 | da5d17b6 / 1541 | 1 | 1742.364 / 1759.160 / 1780.116 | 33.537% | 833 / 1075 / 16 |
| 26 | f43c5e56 / 1792 | 1 | 422.604 / 430.612 / 430.456 | 35.809% | 2 / 0 / 2 |

第 9 步另两组 `90659ffe` 和 `2cf0105b` 分别为 1301.664 和 1151.488 微秒。前导数是 `info.preamble_instrs_count` 静态记录，不是耗时。第 26 步前三名均无前导，用于观察其他开销是否一起漂移。各槽没有单独的温控配对，不把跨场差别解释为提速。温控档位 5 对应的正式窗口相邻区间为 24.832 / 25.635 / 26.388 FPS。

`ir3.c:525` 对前导按 `1 + repeat + nop` 计数，与正文分开。`ir3_compiler.h:372` 的缓存键排除表不含这两个选项。`tu_pipeline.cc:1570` 和 `tu_pipeline.cc:1590` 分别将调试键纳入图形和计算管线散列；`ir3_disk_cache.c:56` 也使用该键。这只能证明源码路径和组件标志存在。仍需从新进程的 `detail code` 和逐绘制样本确认程序实际变化。

`hotspots.py --compare` 在同一步骤对齐三次采样的状态、绘制位置列表和各组顶点总数，不强求新程序散列等于旧值。`ar` 对 `at` 的 12 个常驻前三名中有 10 个严格匹配，前导差均为零。第 9 步的 `90659ffe`、`2cf0105b` 顶点数变化，明确列为未匹配；第一名 `99641ee0` 均为 28 次绘制、43,008 个顶点。跨场匹配只作诊断，不能代替画面一致性检查。

`host-cost.py` 编码抽样覆盖 `at` 的 6,813 个完成事件。索引绘制估计 187.18 次/帧、每次 78.909 微秒、14.770 毫秒/帧，占抽样批次耗时 57.329%；`aq` 和 `ar` 分别为 17.140 和 16.724 毫秒/帧。`at` 的非索引绘制、结束、创建、状态及其他、提交估计为 1.760、3.847、2.044、2.949、0.228 毫秒/帧。这是批次抽样耗时，不是 CPU 时间。正式窗口编码 CPU 平均 25.224 毫秒和 GPU 平均 29.976 毫秒可并行，两者仍分别超出预算，不能相加。

## 本机组件与签包

`G=.local/gfx-work/yuanshen`。两组均使用 Clang 20.1.8，加入 18 份已核验头。`offset` 与 D 盘旧 `win-offset-02` 的 79 个源码摘要和 36 个补丁一致，新构建身份计入新增依赖，因此二进制摘要不同。实验相对本次对照只新增 `metal-render-nohoist.patch`，221 → 222 项输入、36 → 37 个补丁，79 项源码只有 `NativeBridgeMetalFrontend.mm` 不同。二进制分别检查完整 IR3 标志。Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`，Turnip CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`，未重编这两者。分别核对 5 文件及 Mach-O 签名、密封资源和读回结果。

| 标签 | NativeAdrenoMetal SHA-256 | CDHash |
| --- | --- | --- |
| `win-draw-offset-03` | `1683bf2ad41a270ebd9b4c214fb8297dd4cab72ffba178f772575d3a831dde53` | `2709dccf29c0db85af6bf70db998f37bf79365e5` |
| `win-draw-nohoist-03` | `86623e4d6dcb4c5f45d8cc0c8e2677bec13996b185f3f28455a2c47a6aa84fd4` | `ab3ffb3dbe34d803e9f01eeadb7577521d30e23a` |

`G/<标签>/build.json`、`G/<标签>/offline-package/receipt.json` 仅本机保留。以策略匹配的本机密钥分别签署离线包，版本 7.3.0。两份回执、签名、策略、清单、依赖、代码签名、路径、版本、文件摘要检查全部通过。未下发，未验证装机版本准入、trustcache 或运行结果。

| 归档 | 字节 | SHA-256 |
| --- | ---: | --- |
| offset | 16,780,953 | `56ec8b70dcd93acfdf6e4ab4f260e76254b1222c3a2666c301269669b49a16d5` |
| nohoist | 16,780,984 | `c3e6cc804065ea7efeea82263e28cced8c8f69959dfcdbca378fa92810b4e231` |

### C 盘超过 20 MB 的文件

全部跳过，不提交。D 盘历史登记保留。下表两份新组件各有对应 `offline-package/payload.tar.gz` 的已验证副本，重编均需同一 SDK、Rust、Turnip、签名工具、历史基础包与差分。

| 路径 | 字节 | 用途、副本与重建 |
| --- | ---: | --- |
| `.local/dag-bangdream/turnip-build/mesa-85fda3.tar.gz` | 120910838 | Mesa 固定源码；D 同路径，按 `graphics.lock.json` 取回并验摘要 |
| `G/profile73depth/readback/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 29732608 | 还原 reuse 的签名基底；D 同路径，冷重建未验证，保留原件 |
| `.local/wsl-tools/rcodesign` | 29775664 | 签名工具；D 同路径，按 `scripts/wsl/prepare-host.sh` 固定的 0.29.0 归档提取 |
| `G/win-draw-offset-03/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32033936 | 对照，`verify-metal.py offset` 重编 |
| `G/win-draw-nohoist-03/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32033936 | 实验，`verify-metal.py nohoist` 重编 |

## 重放与验证

`3a25fe2` 逐项收录上述 18 份头文件。Run43 两份与已锁定的 AdrenoMetal 上游归档相同，Run8 两份显示头以 Windows 清单和原件为准，许可见 `scripts/wsl/metal-headers.NOTICE`。`ed8eb6c` 包含模式和编译检查。原历史输入中的其余本地源码与 `graphics.lock.json` 的受控快照或已锁定源码按摘要对应，不重复收录镜像、库、SDK、构建回执或采集材料。

Ubuntu/misaka 在 C 盘仓库根目录执行，第一次准备只从指定 D 盘仓库读取固定摘要对应的输入；`.local` 和专用临时目录须已存在。`--prepare` 先对两份仓库取得独占锁，已有文件不覆盖，SDK 与本机授权原件比较。仅在 C 盘构建，每个编译、签包和验包子命令都保留原有 C 盘锁和检查，外层同时持有 D 盘只读文件描述符锁并复查合计用量及 2 GiB 峰值。已有两组只验不重建；若重编，须用两个新标签，另加 `--build --key "$HOME/.local/share/UniXNU-elish/owner-key.pem"`，不下发。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
suite=sprints/20261218/door-draw
python3.12 -B "$suite/local-pair.py" --prepare
python3.12 -B "$suite/local-pair.py" win-draw-offset-03 win-draw-nohoist-03
python3.12 -B "$suite/hotspots.py" --root "$src" door73aq door73ar door73at
python3.12 -B "$suite/hotspots.py" --root "$src" --compare door73ar door73at
python3.12 -B "$suite/test-hotspots.py" -v
python3.12 -B scripts/wsl/test-windows.py
PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs" python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
```

Windows 专项 6 项通过，包含两个模式的真实前端配置、偏移绑定边界、隐式头变化或缺失拒绝测试。签名篡改用例另需 C 盘 `.local/dag-bangdream/staging/adrenoprobed`（D 同路径，SHA-256 `a8d47bfeb09fd2c24a1c200953dc339961353a180c96a8f96f0cc91984090969`，不入库）。门禁回归 50 项、热点回归 3 项通过。`pass-timing.py door73at` 重构前后标准输出 SHA-256 同为 `991fb10d88b5396bdb223ab96dae51585c5e5f8eb9bccebaf5780ce379338411`。DAG 通过：50 节点，必需 11/46，13 项满足前置条件，8 个套件。原 herdr 工作区 `hc:sp251b597c3876c4cb67e4ebde9ef16ff6` 有 1 个会话，0 空闲；Bun 入口出现 `EPERM`，用已安装的 Node 执行原 CLI 的 `herdr workspaces` 和 `herdr chats` 成功。`autonomous-loop.py --dry-run` 实测 `alma_checked=true`，催办数为零。未新建或抢占会话。

组件及离线包落盘后，`--disk-json` 计 C 仓库 804,745,216 字节，D 仓库 `du -sk` 为 13,988,913 KiB，两者合计 15,129,392,128 字节，距上限 57,885,051,904。最大 VHDX 实占 161,602,273,280 字节，距上限 74,620,928,000。宿主卷可用 188,618,956,800，虚拟磁盘可用 951,331,061,760。WSL `--wsl-check` 仍返回 `allowed=false`，缺口见前文，不将预计清理量算入。

## 真机待验

没有新 HIL 镜像、串口、截图或恢复记录；本次没有启动设备。仅当来源、配额、完整 R45 900 秒镜像及 preflight、scaffold、tier_2、独占和巡检全部通过时，才能经 `win-hil` 临时启动 `-debug-hil.img`。先对比 `reuse` 和 `offset`，再对比同批次 `offset` 和 `nohoist`，每次独立场次、独立游戏进程。核对 `detail offset moves`、`early=0`、前导和正文、寄存器、工作组、每步分箱后耗时及编码线程 CPU。若对应程序未变化，不把它当作有效的前导对照。

同一夜景与温控档位，保持极高预设仅调 60 FPS，画布 2560×1600、主场景 1638×1024、粒子 819×512 四倍采样。确认三维动画持续运动后按同 PID 完成帧连续测至少 300 秒、每 15 秒截图。检查画面、低帧、故障、重启、内存拒绝、新增崩溃及同机自动返回 fastboot `551038f4 / elish / 18d1:d00d`，登记证据后再按 DAG 独立验收。连续两次结果完全相同即停止重启，转入源码及反汇编分析。

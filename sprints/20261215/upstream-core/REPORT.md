# 上游核心与官方驱动调查

## 调查快照与边界

- 实时 GitHub 查询时间：`2026-12-15T15:40:38+00:00`。git 分支复核时间：`2026-12-15T15:47Z`。
- 调查时本地分支 `main`，`HEAD=64fa79f9a0ca8444a693c4ba390cc71b69563bde`，与 `origin/main` 相同。此后其他任务可继续推进分支，复验脚本会重新报告本地 `HEAD`。
- `origin` 为 `git@github.com:kongjianguan/UniXNU-elish.git`。GitHub 查询确认该仓库 `isFork=false`、`parent=null`、`source=null`、默认分支 `main`，远端 `main` 为 `64fa79f9a0ca8444a693c4ba390cc71b69563bde`，另有 `r45-watchdog-fail-closed=511dae2bff08e256410c3b0c651d9e74314a5e00`，开放 PR 数量为 0。
- 本任务只写入 `sprints/20261215/upstream-core/` 与 `.local/upstream/core/`。没有修改共享文件、设备或 Windows，没有读写 `/tmp` 或 `D:`，没有运行清理、提交或推送。
- 原有快照 `.local/upstream/watch/2026-12-15T133218-0000.json` 检查于 `13:32:18Z`，覆盖 1228 个仓库，`errors.discovery` 报告搜索结果不完整。它早于本轮实时查询，遗漏了本轮列出的若干新 PR。完整实时列表保存在 `.local/upstream/core/live-prs.json`。
- 最新拉取的 `.local/upstream/watch/2026-12-15T154002-0000.json` 检查于 `15:40:02Z`，覆盖 2942 个仓库且无错误。所选 10 个官方仓库的默认分支提交和开放 PR 数量与实时查询一致，`15:20:46Z` 至 `15:40:02Z` 窗口内没有这些仓库的变更。

## perf-k47 实际上游输入

- 标签 `perf-k47`，manifest 记录镜像大小 `199307264` 字节，镜像 SHA-256 `02ddd8634517e4062d7840c62bcf46784e11ffa02ad77f4ab7201001ca427f52`。本地没有该镜像文件，只有构建记录中的镜像指纹。
- 本地实际存在 `.local/images/perf-k47/kernel.macho`，大小 `127692800` 字节，实测 SHA-256 `8d8f64572329fd015322a024273694fb031b7bd9fbcf83609e55d499b7796963`，与 manifest 一致。
- recipe SHA-256：`dcf3588adcf161aa3f127f1c4268c768fd57b5bf957c8931cc562e91eb0dd320`。`perf-k47.xnu.json` SHA-256：`c7ea8225b093dc9611729453b067d6e602fe853352d3ba8f5e0d3b4be08e28dc`。
- `source_pins`：`device=0e8d14d277cdfce7a84d3c4ac42601755ec07632`，`core=8542980d02b4d2cc5c32ee3542de1760b2562aac`，`xnu=d8b80295118ef25ac3a784134bcf95cd8e88109f`，`sm8250=a67a9bf33e44b29c275d13225633ec3475c38461`，`wifi=28de7b91d7a880682b777e0e3564245a99dbc3f5`，`bluetooth=a47409377c4f150fa8a92e5c6199a1c9bb376e2b`，`donor=iPad7,1/21H461`。
- XNU 上游为 `apple-oss-distributions/xnu` 提交 `d8b80295118ef25ac3a784134bcf95cd8e88109f`，日期 `2024-08-20T06:08:01Z`，父提交 `2c2f96dc2b9a4408a43d3150ae9c105355ca3daa`，对应 `xnu-10063.141.1`。这不是官方 `UniXNU/UniXNU` 当前主干的 macOS 27.3 `xnu-12377` 基线。
- `perf-k47.xnu.json` 记录 80 个 XNU 补丁。附加补丁为 `t970-memory-outside-pages`、`early-watchdog`、`elish-managed-ram`。变更原有补丁为 `elish-launchd-policy`、`elish-bluetooth-launchd`。XNU 外补丁列表为 `elish-venus-armcpu-spi`、`dpu-gop-guard`、`dpu-cache-clean`、`elish-sleep-gop`、`elish-sleep-uart-sk`。
- `perf-k47` 相对 `perf-k46` 的 XNU 提交相同，recipe SHA 相同，XNU 补丁集合与显示源文件摘要相同。唯一改变的上游相关源码是 `drivers/Adreno650/NativeAdrenoUserClient.cpp`，由 `d19dc66...` 变为 `7d61777...`。新增输入是 `elish-gpu-budget.patch`，另外 `elish_disk.py` 与 `verify-elish-source.sh` 有变化。K47 的差异来自 Adreno650 与 GPU 内存预算输入，没有升级 XNU 核心。
- 从 WSL 只读复制并核对的 `perf-k47` 最终源码：`GopFramebuffer/NativeLegacyDisplay.cpp=3579b8698136e271ee324e6bf93aa7199ce0766c82e580883391b723c5a6babf`，`ElishUfs/ElishUfs.cpp=7161425d64340a49ef0c6539b9c8eebaa18b947c843cfaee407c0d576bc99db9`，`Adreno650/NativeAdrenoUserClient.cpp=7d61777d23922670faf83d83945052469dd24d7e6f37586f47f105ae4bd9b76d`。这三项均与 `perf-k47.source.sha256` 一致。

## 官方仓库、PR 与版本关系

GitHub 查询时各仓库有效开放 PR 如下。完整列表、草稿状态与 `mergeStateStatus` 保存在 `.local/upstream/core/live-prs.json`。

- `UniXNU/UniXNU`：`main=46e733132a52b16fb92f12802cfbe244814e6f2b`，开放 PR 54 个。重点核对的为 `#248`、`#249`、`#371`、`#374`、`#376`、`#377`。`#377` 为 draft。其余多数为文档、设备目录或 macOS 27 工具改动，未作为 `perf-k47` 候选。
- `UniXNU/GopFramebuffer`：`main=f39d82b40cab5a77c9f54c78585e58a6b46dc28e`，开放 `#10` 为 `CONFLICTING/DIRTY/draft`，`#16` 为 `MERGEABLE/CLEAN`。
- `UniXNU/ShengUfs`：`main=c0da442d4ff7fe8c10075dc9b9f802ec8eaf99f9`，开放 `#11` 为 `CONFLICTING/DIRTY`，`#17` 与 `#18` 均为 `MERGEABLE/CLEAN`。
- `UniXNU/ArmCpu`：`main=071fc8efce52268918ce8d839c6a2721ab3d8bbf`，开放 `#1` 为 `CONFLICTING/DIRTY`，`#10` 与 `#11` 为 `MERGEABLE/CLEAN`。
- `UniXNU/DarwinBoot`：`main=59fcf5d493a579d1a8a81b758a06686ff23f3910`，开放 `#6` 与 `#9` 均为 `MERGEABLE/CLEAN`。
- `UniXNU/ArmDTPlatform`：`main=e8bd8d5de395c6cbc00d762c1bef57dbd15a448d`，开放 `#2` 与 `#3` 均为 `MERGEABLE/CLEAN`。
- `UniXNU/RamBlock`：`main=6064725b51e8fcb810558a54d0f2e5e460570ae3`，开放 `#7` 为 `MERGEABLE/CLEAN`。调查过程中该分支由 `00a6e5dd...` 前进到 `6064725b...`，晚于 `perf-k47`。
- `UniXNU/AdrenoMetal`：`main=bfb49d4e7230e03898a51dea0d51c2ba79e69645`，开放 11 个 PR。本轮核查非草稿 `#85` 至 `#90`，全部为 `MERGEABLE/CLEAN`；`#73`、`#82`、`#83` 冲突，`#80`、`#81` 为草稿。
- `UniXNU/Ath12kWifi`：`main=1846d2db2bc0adba9ce5a3de7283a958544ef94c`，开放 6 个 PR。`#19`、`#20` 可合并且非草稿，其余冲突。该控制器面向 `qcc2072/qcn9274/wcn7850`，`perf-k47` 通过 `build-t970-wifi.py` 构建 T970 Wi-Fi，不能直接套用 MHI M3 改动。
- `UniXNU/QcaBluetooth`：`main=745fa8722f8c65e7f63bdd84e4158e7d58d7bfcd`，开放 PR 为 0。此前 PR `#7` 已合入当前主分支。

共同祖先与距离：

| 项目 | perf-k47 实际输入或官方旧基线 | 官方当前分支 | 共同祖先 | 距离与文件差异 |
| --- | --- | --- | --- | --- |
| UniXNU 核心 | `8542980d02b4d2cc5c32ee3542de1760b2562aac` | `46e733132a52b16fb92f12802cfbe244814e6f2b` | `8542980d...` | 官方领先 98 个提交，123 个文件变化。核心仍保留 iPadOS 17 配置，同时新增 macOS 27 与组件更新，不能整体搬入 `perf-k47` |
| GopFramebuffer | 官方 pin `b0d812d578efa2acb005b66f73168891719af09a`，perf 本地最终 `3579b869...` | `f39d82b40cab5a77c9f54c78585e58a6b46dc28e` | `b0d812d5...` | 官方领先 26 个提交，16 个文件变化。perf 本地文件与官方 pin 不同，包含独立显示补丁集合 |
| ArmCpu | 官方 pin `5f3702697ed80fd2e98594de1af7e32b4b77b08b`，perf 本地 `39973f29...` | `071fc8efce52268918ce8d839c6a2721ab3d8bbf` | `5f370269...` | 官方领先 11 个提交，5 个文件变化。perf 本地相对官方 pin 仅 1 个文件增 5 行删 1 行，增加 `UNIXNU_ELISH_PLATFORM_SLEEP_HOOK_SUPPORTED` 条件与 `unused` 属性 |
| DarwinBoot | 官方 pin `5243c68ec332a227fe3680cd5da6d5a0e127035c`，perf 实际文件与该 pin 相同 | `59fcf5d493a579d1a8a81b758a06686ff23f3910` | `5243c68e...` | 官方领先 6 个提交，10 个文件变化。recipe 的 `uefi=1f6a1520...` 在 `UniXNU/DarwinBoot` 和已查询的 `uefi-elish` 仓库中均查不到，来源仍未核实 |
| ShengUfs | perf 没有官方 `ShengUfs`。它使用 `drivers/ElishUfs/ElishUfs.cpp` | `c0da442d4ff7fe8c10075dc9b9f802ec8eaf99f9` | 无同仓库关系。官方当前核心的组件 pin 为 `8f7ea0f20edef952a62233275c2e1ac659f281e2` | 官方主分支相对当前核心 pin 领先 8 个提交，8 个文件变化。`ElishUfs` 与 `ShengUfs` 文件集合不同，不能视为同一驱动的旧版本 |
| ArmDTPlatform | `e8bd8d5de395c6cbc00d762c1bef57dbd15a448d` | `e8bd8d5de395c6cbc00d762c1bef57dbd15a448d` | 同一提交 | `perf-k47` 实际 `ArmDTPlatform.cpp` 摘要与官方主分支一致 |
| RamBlock | `perf-k47` 实际 `00a6e5dd6bb1709e817e13daec7986308cfb6d0f` | `6064725b51e8fcb810558a54d0f2e5e460570ae3` | `00a6e5dd...` | 官方领先 2 个提交，1 个文件变化。perf 实际 `NativeRamBlock.cpp` 摘要 `772d47a0...` 与旧主分支一致 |
| AdrenoMetal | recipe 的 `adreno_metal=c9ebd2fb17253996f0a8d835c9ab7c2f740778e1` | `bfb49d4e7230e03898a51dea0d51c2ba79e69645` | 未直接计算两者距离。`perf-k47` 实际目录来自该 pin，检查确认为核心中的干净子模块目录 | 个别候选已可在该旧基线上应用，见下一节 |

补充的组件 pin 证据来自官方当前核心 `components.toml`：`GopFramebuffer=2bb3503f0d6206a14011abe5104448e82700f19d`，`ArmCpu=7620b6517dd101e13467d1bf7eb27602ea6b2d2a`，`ShengUfs=8f7ea0f20edef952a62233275c2e1ac659f281e2`，`RamBlock=00a6e5dd6bb1709e817e13daec7986308cfb6d0f`，`Ath12kWifi=61c3fac122ccfdc54c4adc70eae93c545918928c`，`QcaBluetooth=a47409377c4f150fa8a92e5c6199a1c9bb376e2b`。这些组件 pin 与各组件仓库当前主分支分别独立前进。

## 补丁兼容性检查

检查方法为在 `.local/upstream/core/work/` 的隔离副本中执行 `git apply --check`，并把 `GIT_CEILING_DIRECTORIES` 设为副本父目录，避免 Git 误用共享仓库。完整文件列表、每个目标退出码和 stderr 保存在 `verification.json`。

- `GopFramebuffer#16`：对官方当前主分支通过。对 `perf-k47` 的 `3579b869...` 失败于 `NativeLegacyDisplay.cpp:60`，且测试文件 `Test/check-scaled-swap.py` 不存在。上游补丁新增弱符号硬件 VBlank 挂钩和 `transferred` 卡住修复。`perf-k47` 本地版本有独立保留的 vsync、命名和 RetirePath 结构，直接套用会破坏现有逻辑。`#10` 对官方主分支和 perf 均失败，GitHub 也标记冲突。两者均未列入可应用候选。
- `ShengUfs#17` 与 `#18`：分别对官方主分支 `c0da442d...` 通过。按 `#17` 后 `#18` 顺序应用时，`#18` 在 `NativeUfs.cpp:1695`、`RootCommands.h:51`、`tests/RootCommands.cpp:176` 失败。两者基于同一旧提交，需要上游重新排序。对 `ElishUfs` 均失败，因为补丁需要的 `NativeUfs.cpp`、`CompletionWait.h` 等文件在该驱动中不存在，且 `RootCommands.h` 与 `SmmuTakeover.h` 上下文不同。`#11` 对官方主分支与 `ElishUfs` 均失败，GitHub 标记冲突。
- `ArmCpu#10` 与 `#11`：对官方当前主分支分别通过，且按 `#10` 后 `#11` 顺序通过。对 `perf-k47` 本地源码和官方 pin 均失败。`#10` 依赖 PSCI 待机状态并保护调试器会合。`#11` 增加可选的平台深睡眠 `CPU_SUSPEND` 等待。`perf-k47` 启动参数有 `armcpu-edge=1` 与 `smp=1`，没有 `armcpu-psci-idle`、`platform-sleep` 或 `platform-sleep-psci`，这两个改动在该镜像默认路径不会启用。它们属于需要为新基线重新移植并单独上机验证的候选。
- `DarwinBoot#9`：对官方当前主分支通过，对 `perf-k47` 实际源码与官方 pin 均失败于 `MemoryWindow.h:469`。上游在后续版本引入 `DarwinOutsideDescriptorRange`，旧版没有该函数，需要补全后重新移植。`#6` 对 `perf-k47` 与当前主分支均通过，但它改变内核能力位与 subtype 的校验，涉及系统安全边界，未列入推荐候选。
- `ArmDTPlatform#2` 与 `#3`：对 `perf-k47` 实际源码和官方主分支均通过。`#3` 增加易失 RAM NVRAM 代理并保留 `/options` 节点，可供运行时保存偏好。`#2` 使用 PSCI `SYSTEM_OFF` 与 `SYSTEM_RESET` 实现关机和重启。
- `RamBlock#7`：对官方最新主分支 `6064725b...` 通过，对 `perf-k47` 实际 `00a6e5dd...` 失败于 `NativeRamBlock.cpp:86`。补丁包含新的 `DirectRun` 批读路径，依赖存储端实现 `readv`，当前 `ShengUfs#18` 才提供对应接口。`ElishUfs` 没有该接口，单独应用只能启用传输限制调整。
- `AdrenoMetal#85`：对 `perf-k47` 的 `c9ebd2fb...` 源码与官方当前主分支均通过。它补上带 `pipelineLibrary` 的 `newFunctionWithName` 同步与异步接口。
- `AdrenoMetal#87`：对两边均通过。它使 `NBFunctionConstant` 继承 `MTLFunctionConstant` 并提供标准 `required` 取值方法，修复调用标准 selector 时的异常。
- `AdrenoMetal#90`：对官方当前主分支通过，对 `perf-k47` 原补丁失败于 `NativeBridgeMetalFrontend.mm:6972`，原因是旧基线行号与局部结构不同。三处替换本身适用于旧文件，已在隔离副本中重新生成仅目标为 `perf-k47` 的统一差异，并通过 `git apply --check`。该补丁检查 `sandbox_check`，只在沙箱允许写入时设置 `MESA_SHADER_CACHE_DIR`，否则设置 `MESA_SHADER_CACHE_DISABLE=true`。
- `AdrenoMetal#86`、`#88`、`#89`：对官方当前主分支均通过，对 `perf-k47` 旧基线均失败。它们依赖后续 Metal 版本变化或额外文件，未列入直接候选。
- `UniXNU#376`：对官方当前主分支完整通过。完整补丁包含 `xnu-10063` 与 `xnu-12377` 两个文件，`perf-k47` 只有前者，因此直接检查完整补丁失败。拆出的 `UniXNU-376-xnu-10063.patch` 只修改 `patches/xnu/native-4k-bootstrap-capacity.patch`，对 `perf-k47` 对应输入与官方当前主分支均通过。它把 4 KiB 启动页表容量由 16 页改到 34 页，面向大于 7 GiB 的内存窗口。`UniXNU#249` 把同一值改为 22 页，已被 `#376` 的 34 页方案覆盖。
- `UniXNU#374` 只面向 `xnu-12377` 与 arm64e，`perf-k47` 的 `xnu-10063` 不适用。`UniXNU#371` 修改构建期 `devicetree.py`，属于多内存银行处理，对当前 `perf-k47` 内核没有直接作用。`UniXNU#248` 与 draft `#377` 围绕 union root vnode 引用修复且内容重叠，未选入直接候选。

## 可验证候选补丁

`candidates/` 中只保存通过 `perf-k47` 目标 `git apply --check` 的补丁。候选区别如下：

- `AdrenoMetal-85.patch`：来源 `AdrenoMetal#85`，SHA-256 `7257b79557d4b6b191b93cfca68997ec26337209d4b8f46ee1b4f3edac39e8a9`，1275 字节，检查结果：perf-k47 通过，main 通过。
- `AdrenoMetal-87.patch`：来源 `AdrenoMetal#87`，SHA-256 `8c75b4724787d5aff6b7632480ab82ad5f2841b4903befbfb24847a61521a6c0`，2589 字节，检查结果：perf-k47 通过，main 通过。
- `AdrenoMetal-90-perf-k47.patch`：来源 `AdrenoMetal#90-perf-k47`，SHA-256 `6284c45ebfad7a899012b3a689400430d19e54b14a31f330f345b9ede82f0ab8`，2573 字节，检查结果：perf-k47 通过，main 失败。
- `ArmDTPlatform-2.patch`：来源 `ArmDTPlatform#2`，SHA-256 `b0e3c4742de4b0126a6a4509aacb20a205eccdc76e70da1c49110d18c4f30dd4`，3434 字节，检查结果：perf-k47 通过，main 通过。
- `ArmDTPlatform-3.patch`：来源 `ArmDTPlatform#3`，SHA-256 `b460bdbc3412464ba3c60de3f8b565520b61aa8d716712c64cb35bed8ffeff1d`，4544 字节，检查结果：perf-k47 通过，main 通过。
- `UniXNU-376-xnu-10063.patch`：来源 `UniXNU#376-xnu-10063-only`，SHA-256 `4af5cbd1141d3c319fc5998a34424ea5cadcf7e35f12ddc0e9e1693d7a6bafd4`，856 字节，检查结果：perf-k47-pin 通过，main 通过。

这些候选仅通过文本级补丁检查。没有编译一个内核、驱动或 UEFI 固件，没有在真机启动，也没有测量帧率、功耗或存储吞吐。

## 复验方式

在仓库根目录执行：

```sh
python3 -B sprints/20261215/upstream-core/verify.py
```

脚本离线运行，只读取 `.local/upstream/core/`、`.local/upstream/watch/`、`.local/images/perf-k47/` 与 git 状态。它核对镜像元数据与 `kernel.macho`、`perf-k47` 实际源码摘要、所有原始补丁与目标副本的 `git apply --check` 结果、六个候选的 SHA-256 与补丁检查结果、原有与最新 watch 快照、实时快照、来源表映射以及两处输出目录总大小不超过 20 MiB。共享工作树的当前 `HEAD` 仅作为信息报告，允许在调查后由其他任务推进。

本次运行结果：158 项检查通过，失败 0 项，输出总量约 12.3 MB，低于 20 MiB。

## 没有验证的范围

- 没有编译补丁，没有运行上游自带的主机测试，原因是隔离目录只保存源码与补丁，未安装内核构建工具链，且任务边界禁止修改共享构建树。
- 没有执行任何真机测试。`perf-k47` 镜像文件不在本地，只验证了本地 `kernel.macho` 与构建元数据记录的镜像 SHA。
- 没有复验 WSL 构建超过本轮只读读取时刻，也没有更新共享 watcher 快照。

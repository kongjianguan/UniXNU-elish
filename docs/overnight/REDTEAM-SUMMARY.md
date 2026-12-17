# 红队报告结论摘要（A–E，83 条）

> **抢救版。** 原文在 `.local/dag-bangdream/redteam/{A,B,C,D,E}.md`（正在被清理）。
> 这里只留"编号 + 一句话 + 置信度"，不复制论证过程。**要看论证/行号，只能看原文；原文没了，这条结论就只剩"某人说过"。**
> 生成时间：2026-12-12 03:4x。所有条目状态均为 **open**（红队只读，没改源码）。

---

## A — 渲染语义（Metal→Vulkan 的 pass / fence / barrier / resource state）· 10 条

| 编号 | 一句话 | 置信度 |
|---|---|---|
| R-A-1 | `latchTick` 把"flip 没落地"当"已落地"，超时后立刻回收仍在扫描的 slot | 代码已证实 / 后果高度可能 |
| R-A-2 | `flip()` 把 stride 硬截 16 位，`native_legacy_surface_bounds` 却不设上限 | 截断已证实 / 可触发=假设 |
| R-A-3 | `'&BGA'`（Apple lossless 压缩）被当平铺 BGRA 直接扫描输出 | 代码已证实 / 真被踩到=假设 |
| R-A-4 | `gpuWrote()` 对"已提交但永不退休"没有任何超时/CPU 兜底（三态补丁只修了一半） | 代码已证实 / 后果高度可能 |
| R-A-5 | 三态补丁的 `bad` 检测只计数，不阻止错误 flip | 已证实 |
| R-A-6 | `validated[]` 满 8 项时静默覆盖 slot 0，被遗忘的 request 不会被清 | 已证实 / 可达性=假设 |
| R-A-7 | presenter 的 `swap.offered` 一次卡住就永不复位 → GPU 合成静默降级成 CPU 拷贝 | 代码路径已证实 / 触发高度可能 |
| R-A-8 | `kickOnce` 里"已验证之后"的每个拒绝都不退休不重试 → 一帧拒绝=5 秒停更 | 代码已证实 / 触达=假设 —— **今晚实测已否掉**（黑屏稳定 15.07 fps，不是 5 秒一帧） |
| R-A-9 | `directToBoot()` 用硬编码 DPU `kBootStride`/`kBootIova`，从不与真实 GOP 模式对账 | 未校验已证实 / 当前设备上错=假设 |
| R-A-10 | CPU 写过的 `MTLBuffer` 没有任何 dcache 维护，而 IOSurface 纹理每帧都刷 | **假设**（附一个能一击定性的实验） |

---

## B — 启动与持久化（打包 / FAT / boot-args / trustcache / 看门狗）· 13 条

一句话总结：**"PASS (0 blocks)" 是离线自洽结论，不是可启动性结论**；至少 10 处检查"看起来在验、其实没验"。

| 编号 | 一句话 | 置信度 |
|---|---|---|
| R-B-1 | `binary_markers.firmware.watchdog` 是**字面量 `True`**，与产物字节无关 → "看门狗存在"是伪造证据 | 已证实 |
| R-B-2 | 复位路径检查只验源码文本，不验二进制（源码注释/死分支也能过） | 已证实（检查弱）；产物本身 OK |
| R-B-3 | **boot-args 与 `board.toml` 严重漂移**（少 7 个功能参数、`vsync` 60→120），打包器只继承基线、不派生 | 已证实 |
| R-B-4 | 看门狗 **30 s 咬合 < 已知启动 46–52 s**，shim 内永不喂狗，靠内核 `[c3-gui]` 兜底，且 `hardware_tested: False` | 已证实（30s/无喂狗/早于 USB）；后果高度可能 |
| R-B-5 | 复位动作是 PSCI，但 shim 阶段 PSCI 可能不可用 | 高度可能 |
| R-B-6 | 看门狗 MMIO 基址假设错误会立刻"自杀" | 假设（基址大概率对，寄存器可写性未证） |
| R-B-7 | FAT 布局当前产物健康，但 release 门禁**不验几何** | 已证实（门禁缺口） |
| R-B-8 | `adt` / `scratch-data.img` 溯源是**循环论证**（用镜像证明镜像） | 已证实 |
| R-B-9 | trustcache 内容在 release 路径**完全不验**（只对文件做哈希） | 已证实 |
| R-B-10 | AMFI 只设 `allow_any_signature`，没设 `get_out_of_my_way` | 假设 |
| R-B-11 | `-nodog` 变体**从未产出**，"双变体对照"是纸面 | 已证实 |
| R-B-12 | `boot_args_max` 永不执行（参数长度不设上限） | 已证实 |
| R-B-13 | `smp=1` 疑似死参数 | 假设（可能由 bootloader 消费） |

> 已独立复核为**真**的检查（避免误伤）：`candidate.firmware_unchanged`、`dtb_unchanged`、`kernel_cdc_counters`、`kernel_debug_node`、`bootshim_matches_compiled_input`（真字节比对）。

---

## C — 并发与生命周期（UAF / 竞态 / refcount / 中断上下文）· 9 条

最可能导致"随机黑屏/卡死"的前三条：R-C-1、R-C-2、R-C-3。

| 编号 | 一句话 | 置信度 / 严重度 |
|---|---|---|
| R-C-1 | GPU 扫描输出服务线程是一次性的；它退出后呈现器仍接受 offer 而没人取 → 显示侧 `transferred` 永久锁死 | 高 / 致命 |
| R-C-2 | 同一个 `transferred` 还有**三条"失败即 return、不清零"**的出口 | 高（纯静态）/ 致命 |
| R-C-3 | `clientClose()` 在全局设备锁里做最多 4 s 等待，把唯一的 GPU 看门狗锁在门外 | 高 / 高 |
| R-C-4 | `early-retire=1`（默认开）在 GPU 拷贝**开始之前**就 retire swap → 合成器可合法重写 GPU 正在读的 surface | 中高 / 中 |
| R-C-5 | handoff 的 WAIT/COMPLETE 没有 owner：任意 Metal 进程都能"完成"别人那一帧 | 高 / 中 |
| R-C-6 | 显示驱动 `stop()` 不回收任何 direct-scanout 资源（每次 teardown 泄漏 ~4×帧大小） | 高 / 中高 |
| R-C-7 | mailbox 轮询线程读 request 与 method/size 之间没有 acquire | 中 / 低-中 |
| R-C-8 | `enableSwitching()` 一次失败 = 本次 boot 永久没有 Metal（没有降级到单 VM） | 中高 / 高 |
| R-C-9 | `recover()` 把"ring 满"当 poison：一次重放装不下就是**终态**，之后连看门狗都不再运行 | 机制确定 / 触发中低 / 致命 |

---

## D — 度量可信度（数字骗人）· 21 条

一句话总结：**只有 `52.33 ms/帧`（墙钟上界）和 `16.583 fps`（单次、场景未证）两个数站得住；占比、字节账、趟数、可省区间、全部 p50/p90/p99 都不站得住。**

| 编号 | 一句话 | 置信度 |
|---|---|---|
| R-D-1 | `encoder_times` 的 `BOTTOM_OF_PIPE` 把要测的东西**改造成它测到的样子** | 高 |
| R-D-2 | `jobs=572` / `ms_per_second=956.43` / `95.78%` 是同一个 **off-by-one**（11 个样本按 10 个间隔求和）；正确占比 **87.0%** | 高 |
| R-D-3 | "合成目标是 8 B/px"被我们**自己的** F6 反证 ⇒ 改法 2 的 −12~−28 ms 很可能就是 0 | F6 读数高 / 推论中等 |
| R-D-4 | 仓库里明写"带宽算式会系统性高估"，而 52ms 文正是拿带宽算式当引擎 | 高 |
| R-D-5 | "一趟全屏 16F 往返"在同一份文档里有**三个字节数**，只有一个是自洽的 | 高 |
| R-D-6 | `R` 不是"Metal pass 数"：只数**带颜色附件**的 render encoder，compute/blit/depth-only 不在里 | 高 |
| R-D-7 | `fmt` 的盲区不是"只记 8 种"，是"只记**最先见到的** 8 种"——启动顺序偏差 | 高 |
| R-D-8 | p50/p90/p99 算法没错，但**样本不存在**（`[c3-window]` 从未在真机触发）；验收脚本也不在仓库 | 高（"脚本不在仓库"=确定） |
| R-D-9 | 每个 fps 数字都是**单次**的；"三次重复 + 离散度 ≤10%"一次都没执行过 | 高 |
| R-D-10 | "游戏内 16.583 fps"的场景锚点是空的：截图 825 B、桌面没呈现、game 日志与全日志同一个文件 | 确定 |
| R-D-11 | "60.22 ms/帧"是 `busy/帧` 不是帧期（此处只差 0.13%，低 busy% 时会大错） | 高 |
| R-D-12 | `S` 行其它字段同类陷阱（`SA target`、`M`、`R/c` 的分母） | 高 |
| R-D-13 | **本轮最重要**：上一版已说"不可分"，下一版没有新数据却**挑了其中一支**，并把 35–45 ms 压在上面 | 高（矛盾原文可引）/ 哪支为真=未知 |
| R-D-14 | "每 pid 的 GPU 时间"是 `retireUs − submitUs` 的**墙钟**，不是 GPU 执行时间 | 确定 |
| R-D-15 | **硬耦合**：`diag=1` 强制 `METAL2VULKAN_ENCODER_TIMES` ⇒「读 pass 计数器」与「测帧时」在这版构建上**互斥** | 确定 |
| R-D-16 | 引用完整性：同一个文件在树里有 **77 份**，`file:line` 不是可复核地址 | 确定 |
| R-D-17 | 下一代 harness 计划吸收了 R-D-1，但偏差是**逐指标**不是**逐 run** ⇒ p50 仍会裸奔 | 高 |
| R-D-18 | "0.61 还是 18 GB/s"——**两个都不是测量值**，30× 是一个退化方程的两种填法 | 确定（两式的来源） |
| R-D-19 | 判别实验设计（扫字节数做线性拟合；步骤 0 = `ΔR/Δretired`） | 设计项，非发现 |
| R-D-20 | 若 N 小（0.61 那支成立）：替代解释排序、收益重估、作废 7 条结论 | 推演项，非发现 |
| R-D-21 | **治理**：main 被直接改动（57 s 内 ff×2 / reset×1 / merge×2），未推送 | 确定 |

---

## E — 工具链自咬（假 PASS / 假 FAIL）· 30 条

一句话总结：**热迭代通道处于"脚本能跑，但跑起来必然失败、且失败原因和文档写的不一样"的状态**；`analysis/hotswap.md` 描述的是一个**尚未写出来**的工具。

| 编号 | 一句话 | 置信度 |
|---|---|---|
| R-E-1 | `hotswap.sh` 与 `hotswap.py` 是两个不兼容 CLI，**所有调用必崩**（假 FAIL） | 确定（已实跑） |
| R-E-2 | 文档宣称的 `--selftest` 与 49,050 B 分块常量**全仓库不存在** | 确定（grep） |
| R-E-3 | 退出码契约是假的：exit 1 声称"已回滚"，实际回滚从未发生 | 高 |
| R-E-4 | 崩溃循环守卫不存在：无限重启被记成 `outcome=respawned` 并 **exit 0** | 确定（已实测） |
| R-E-5 | `content_matches_variant` 只比前 64 KiB，且不 gate 退出码 | 确定（已实测） |
| R-E-6 | `push_file` 的 resume 会拼接两个不同文件，并可能**零写入报成功** | 确定（已实测） |
| R-E-7 | 文档指向的产物（`backup/`、`manifest.json`、`timing.json`、`readback.bin`）从不生成 | 确定 |
| R-E-8 | 残留开关把 `base` 采样成别的实验，全程无声（假基准） | 确定（已实测） |
| R-E-9 | `--resume` 不幂等：中断后重跑追加同名行，同一实验出现两次 | 确定（已实测） |
| R-E-10 | 退出码 0 只表示"没触发 apply/restart 失败"，不表示"拿到了数据" | 确定（已实测） |
| R-E-11 | `BASELINE_OK` 只看镜像**文件名**，不看镜像内容 | 确定（代码即证据） |
| R-E-12 | `open-app` 失败后照样采样并给 `ok`，采到桌面也算这一行成立 | 确定（代码即证据） |
| R-E-13 | `restore_spec` / `unmarker` 永远返回 0，恢复失败无法被发现 | 确定（代码即证据） |
| R-E-14 | `--report` 空表直接抛异常（把"没数据"报成崩溃） | 确定（代码即证据） |
| R-E-15 | **看得见的局部花屏被判 PASS，且一条报警都没有** | 确定（已实测：6 色块 → PASS + 空 reasons） |
| R-E-16 | `fidelity-sweep.sh`：**没有基线 = 退出码 0 = "三屏全 PASS"** | 确定（端到端实测） |
| R-E-17 | `fidelity-sweep.sh` 在 macOS 自带 bash 3.2 上直接崩（整条通道不可用） | 确定（已实测） |
| R-E-18 | `noise_floor` 测了但不参与判定（阈值是绝对值，不是相对噪声） | 确定（代码即证据） |
| R-E-19 | alpha 与颜色空间被静默丢弃（同尺寸/同色彩空间假设） | 确定（代码即证据） |
| R-E-20 | `collect-one-boot.py` **永远 `return 0`**：输入不存在、六项全 missing 都是"成功" | 确定（已实测） |
| R-E-21 | `pick_window` 取**最长**段，docstring 却说取**最后**一段（开机爬坡被当稳态） | 确定（已实测） |
| R-E-22 | `fps-bench.py` 的 PASS 可以建立在 **2 个帧间隔 / 24 ms** 上 | 确定（已实测） |
| R-E-23 | `collect-one-boot.py --json` 输出的不是纯 JSON（后面挂一份人类摘要） | 确定（已实测） |
| R-E-24 | `patch_storeaction.py --check` 对"根本不认识的二进制"返回 exit 0 | 确定（已实测） |
| R-E-25 | Mach-O 结构自检只写进回执、从不拦截（可完全绕过） | 确定（已实测） |
| R-E-26 | 补丁站点没有 sanity offset（`anchor_offset` 只用于 `--list` 展示） | 高（已实测 0x41 偏移被接受） |
| R-E-27 | `backboardd.ms_per_job` 只要 1 个采样就 `status=ok`（同文件 fps 却要求 ≥2） | 高（代码即证据） |
| R-E-28 | 新校验硬要求包里有 `NativeAdrenoMetal`，把 hotswap.sh 的**默认用法**拒掉（假 FAIL） | 确定（已实测） |
| R-E-29 | 符号链接成员逃逸检测不到（`tar -tzf` 不显示 link target） | 确定（已实测：ACCEPTED） |
| R-E-30 | `describe_difference` 在"两边都空"时输出 `identical over 0 bytes` | 确定（已实测） |

### E 的修复状态（今晚做了什么）

| 工具 | 现在可信的部分 | 仍不可信 | 分支/commit |
|---|---|---|---|
| `hotswap` | 参数契约、退出码互斥、全量回读、回滚字节校验、崩溃循环计数、8 条 selftest | `push_file` resume（R-E-6）、symlink 逃逸（R-E-29）、**一次真机都没跑过** | `fix/p0-tool-trust` `e5582c1` |
| `matrix` | 每行采样前环境指纹、恢复复核、退出码分档、`--resume` 幂等 | `BASELINE_OK` 只看文件名（R-E-11）、`collect-one-boot` 永远 exit 0（R-E-20） | 同上 |
| `fidelity` | 整块偏色（块填充率 + 块峰值 + 连通区域）、不再被绝对均值门控短路 | alpha / 色彩空间仍静默丢弃（R-E-19）、`-capture` 缺基线仍 exit 0（R-E-16） | 同上 |

> 判据提醒（红队 E 的核心）：**"检查器在没有数据/遇到错误时返回成功"比没工具更危险。** 所以本文宁可写"未验证"，也不用这些工具的 VERDICT。

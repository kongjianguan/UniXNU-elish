# fence 0 的二义性：三态拆分与正确修法

> 仓库 `/Users/he/workspace/git_repo/UniXNU-elish`，分支 `elish/fence-tri-state`（自 `r45-display-path-fix` 拉出，**未动 main**）。
> 基线：`r45-display-path-fix @ fb5c802`，工作树干净（基线时唯一未跟踪文件是 `.agents/notes/proposed/architecture/2026-12-11-composite-pass-budget-and-rotation.md`，别人的，全程未读写；之后别的线程又落了 `tmp/` 等，同样未碰）。
> 未刷机、未碰设备 `551038f4`、未提交到任何共享分支。

## 0 一句话结论

上次炸不是因为"修得不对"，是因为**补丁把"没有东西可等"这个答案改成了"永远不知道"**：`if(!snapshot)return false;` 让 `PublishedNotSubmitted`（publish 了但一笔都没提交）落进 unknown，而显示侧唯一的消费者 `gpuWrote` 对 unknown 只有"200 µs 后再问一次"，没有超时也没有 CPU 兜底 —— 于是开机第一屏那一帧永不退休。这次的改法不靠"猜 0 是不是已知"，而是把三态显式命名、让写入侧**单调且永不清零**，于是 0 只可能有一个意思；上机看 `[c3-fence] reads/s=` 这一行，4 秒内就能判死活。

---

## 1 这条链：谁写、谁读、0 在每一处是什么意思

三个文件，两类读者。缩写：**P** = `drivers/Adreno650/NativeAdrenoPublish.cpp`，**S** = `drivers/Adreno650/NativeAdrenoSubmit.cpp`，**D** = `drivers/GopFramebuffer/NativeLegacyDisplay.cpp`。

> 行号基准：**出厂（回滚后）树** `.local/elish-display/b27-implementation/drivers/Adreno650/`。失败提交的逐字副本在
> `.local/dag-bangdream/fence-atomic-source/`（下文标 "失败版"），我用它做分析对象，因为提交 `cf600f7` 不在本仓。

### 1.1 写入侧

| 位置 | 做了什么 | 这里的 0 是什么意思 |
|---|---|---|
| S:299 `fenceProgress()`（出厂版，取 `g.lock`） | 权威读：逐 ring 读 `ring(i)->fenceValue()`（真的 `cache_.acquire` 那个 fence 页，`NativeAdrenoRing.cpp:514-521`），再从 `jobs_` 取"最早未完成"作为 `retired` 前缀。返回 `false` = 现在答不了 | 不涉及 word，`retired` 可以是 0（第一笔还没完成） |
| 失败版 S:345 `publishFenceProgress()` | 唯一写点。`word = (retired<<32) \| submitted`，`__ATOMIC_RELEASE` | **0 有两个意思**：① 从未发布；② 发布了但 `submitted==0 && retired==0` |
| 失败版 S:595（`submit()`，`*fence=value` 之后） | 每次提交写一次 | `submitted` ≥ 1（`number=(value=base)+1`，S:545），所以写完就不再是 0 |
| 失败版 S:384（`release()`，`job={}` 之后） | 每次退休写一次 | 同上，单调增 |

失败版的关键事实：**word 只在 submit/release 写**，而 `native_adreno_publish()` 里那条 `checkCpSwitch()` 的 NOP 提交（P:1232/1237）只在 `tableMode()==1|2` 时发生。`table_mode_` 默认 0（`NativeAdrenoSubmit.h:94`），`enableSwitching()` 失败时（P:1226-1231）也会停在 0 —— **所以"发布了、但一笔都没提交"是一个真实可达的状态，不是理论角落**。

### 1.2 读取侧

| 位置 | 做了什么 | 0 的后果 |
|---|---|---|
| P:1192 `native_adreno_fences_detail()`（出厂版） | 取 `g.lock` → `fenceProgress()` → `known=known?2:3`。`!g.published \|\| !g.submit` 直接 `false` | 出厂版没有 word，`known` 只由"能不能读到 ring"决定 —— 冷启第一屏是 `known=true, 0/0`，**正常放行** |
| 失败版 P:1189-1199 | 不取锁，读 word；**P:1194 `if(!snapshot)return false;`** | 冷启第一屏 `snapshot==0` → `known=false` → 永久 unknown |
| P:607 `fencePending()`（出厂版） | 无锁快路径：调 `native_adreno_fences()`，还解引用 `g.ring->poisoned()` | 只影响 WaitFence 走不走锁：`false` 就立刻进权威锁路径，**不影响正确性** |
| 失败版 P:604 | 反过来去抢 `g.lock` + `fenceProgress()` + `g.ring->poisoned()` | 把"无锁快路径"变成"抢锁 + 读 ring 寄存器" |

### 1.3 消费者（只有两个）

| 位置 | 类别 | 用量 |
|---|---|---|
| D:231 | 统计 | `outstanding = submitted - retired`，0/0 时算 0，无影响 |
| **D:435 `gpuWrote()`** | **门** | D:445 取 `known`；D:447-448 `if(known && !fenceCaptured){fenceTarget=submitted;...}`；D:450 `if(known && int32_t(retired-fenceTarget)>=0)` → 完成；否则 D:471 `fenceTimer->setTimeoutUS(200)` + `return false`，调用点 D:750 `if(!gpuWrote(request)){transferred=true;return;}` |

`gpuWrote` 的三条性质决定了这次故障的形状：

1. **只有 `known` 才判完成。** `known==false` 不进 D:447，也不进 D:450。
2. **unknown 没有超时、没有 CPU 兜底。** 只是 200 µs 后重入 `kickOnce`（D:471-472）。
3. **`transferred=true` 让这一帧的 swap 一直挂在队列里**（D:750），所以"这一帧"永远不会被退休 —— 屏上就停在上一帧（开机第一屏 = 引导画面），从外面看就是"内核起不来"。

`directOn` 在 D:376 处无条件置真（`[direct] GOP armed VIG0/VIG1 via CTL0`），而 D:749 的门条件 `directOn && !half && !gpuBypass && !latchRequest` **没有 `!xr`**（这一棵树的版本如此），所以旋转/XR 的 surface 也走同一个门 —— 没有任何形状能绕开它。

---

## 2 上次炸属于哪一类

结论：**(a) 类，但是镜像方向** —— 不是"本该等待的路径变成直接通过"，而是"本该直接通过的路径被永久拦死"。**不是 (b) UAF，也不是 (c) 旋转/另一个 consumer 的相互依赖。**

### 2.1 为什么是 (a)-镜像：语义门 + 无兜底轮询

`snapshot==0` 在失败版里同时表示"从未发布"和"发布了但还没提交"。`gpuWrote` 收到 unknown 的唯一反应是 200 µs 再问（D:471）。于是：

- 冷启第一屏（还没有任何 Metal 客户端提交过，`snapshot==0`）→ unknown → **永不 flip、永不退休**；
- 这不是"等一个慢的东西"，是"永远不判"。`gpuWrote` 里没有任何 `fenceSlow` 之后的分支能自救：D:457-462 的 `fenceSlow` 只加计数（`native_legacy_direct[12]`），不改结论。

证据链闭合点：**P:1194 那一行一去掉，同一份代码在 P:1192 之外的判断完全不变**，D:447/450 就会拿到 `known=true, 0/0`，`fenceTarget=0`、`0-0>=0` 成立，**同一帧在第一次 poll 就完成**（模型第 1 项验证：`reads=1, t_us=0`）。

### 2.2 为什么不是 (b) 提前退休/free 导致 UAF

- 失败版的 diff **没有碰任何生命周期**：`release()` 只在 `job={}`（S:381）之后加了一次 `publishFenceProgress`；`free()`、`poison()`、`retireJobAfterCompletion()`、`vm->holdJob/retire` 一行没动。
- 新增的写点全是"读 `jobs_` + 一次 `__atomic_store`"，不释放、不迁移所有权。
- 反过来说，**真正会 UAF 的那一版是 17:15 的 `fence-snapshot-kernel-final.patch`**，它在 `attach()`、`wait()`、`retireCompleted()`、`observeFence()` 里都调 `refreshFenceSnapshot()` → `ring(i)->fenceValue()` → `cache_.acquire(cookie, fence_, fence_bytes_)`（`NativeAdrenoRing.cpp:518`）。`attach()` 是 probe 早期，`wait()`/`detach()` 可以并发；**在 probe 阶段读 ring 的 fence 页**才是"起不来"的另一种可能形态。**这一版修法把它整个删掉了**：不新增 `refreshFenceSnapshot`，写点只在 `submit()`/`release()` 内部（那时调用者已经持 `g.lock`，ring 一定 attached），一次 MMIO 都不读。

### 2.3 为什么不是 (c) 90° 旋转 / 另一个 consumer 互相依赖

- 这一棵树的门条件（D:749）**不带 `!xr`**，旋转帧和普通帧走同一个 `gpuWrote`，不存在"旋转路径绕过门所以别处能起来"的解释。
- 另一个 consumer D:231 只做减法统计，`known` 与否都不改变任何决策。
- 更重要：失败版**没有改动任何旋转代码**（`convertXrRows`、`native_legacy_prepare_scanout`、`scanout_xr` 全未触及）。一个"新引入的启动失败"不可能由未被改动的代码单独造成 —— 所以 (c) 不能解释这次为什么是**新的**失败。

### 2.4 顺带把历史摆正（避免下次再走同一个弯）

同一个问题上这棵树里存在过方向相反的两版，都不是对的：

| 版本 | 读侧行为 | 后果 |
|---|---|---|
| 17:15 `fence-snapshot-kernel-final.patch` | `fenceProgress()` **恒返回 true**（`return true;` 在末尾，读 word 不看内容） | 0/0 也 `known=true` → D:450 立刻完成 → **提前放行**：提交已经在飞时也会 flip，是真的 (a) 竞态（撕裂） |
| 20:14 / 失败提交 `fence-atomic-source` | `if(!snapshot)return false;` | **永久拦死**（本次故障） |

所以问题不是"要不要读这个 word"，而是"**这个 word 有没有把状态说清楚**"。两版都在用同一个有歧义的编码。

---

## 3 正确修法：把二义状态拆成三态，并且让 0 只有一个意思

设计取舍：**不加新锁、不改锁序、不新增临界区、不动 ABI、不改显示驱动**（显示驱动是旋转/XR 的唯一入口，碰它风险最大，而这次不需要碰）。

### 3.1 三态定义

```
NeverPublished         !g.published                               -> unknown（显示侧保留 CPU 拷贝路径）
PublishedNotSubmitted  g.published && submitted==0 (word==0)      -> KNOWN, (0,0)，这一帧 GPU 不欠东西，立刻放行
Submitted              g.published && submitted>=1                -> KNOWN，等 retired 追到捕获的 submitted
```

`PublishedNotSubmitted` 之所以能**无条件**当成已知，靠三条不变量（写进了代码注释，就在 S:333 上面）：

1. **只在已持锁处写**（`submit()` / `release()`），地址恒定、不分配、不睡眠；
2. **单调**：比已发布更旧的 pair 被拒绝并计数（`native_adreno_fence_publish[1]`），不写入；
3. **永不清零**，包括 `recover()`。这一条是刻意与早先的提议相反的：清 0 会造出一个"重放正在飞、显示却读到 0 → 立刻 flip"的撕裂窗口；而重放的 job 拿的是更大的新 fence 号，word 自己就会继续往前走。

再加一条 ABI 侧的事实兜住"store 落在 submit 之后"这个理论窗口：客户端必须先等 `submit()` 返回，才会把这一帧的 swap 交给显示（同一线程先后），所以显示看到的 0 只可能是"真的还没有任何 fence 发出去"。这条作为假设 A1 列在 §6，并且有计数器兜底。

### 3.2 每处 consumer 怎么改

| consumer | 改法 | 为什么 |
|---|---|---|
| **D:435 `gpuWrote`** | **不改一行** | 它要的只是"known"这个布尔；三态在 P:1240 里就已经收敛成一个 `bool` + 一对数。`Submitted` 与 `PublishedNotSubmitted` 都返回 `true`，前者 D:450 不成立继续 200 µs 轮询（正确：真的在等），后者 D:450 立刻成立（正确：没有东西可等） |
| **P:1239-1261 `native_adreno_fences_detail`** | 三态出口：`!g.published` → `false`（计数 `[3]`）；`pair==0` → `true` + (0,0)（计数 `[1]`，且若 `fence_publish[2]!=0` 再计 `[2]`）；否则 `true` + pair | 0 不再取消 `known`；`detail[0]` 顺带带上"服务的是哪一态"，D:426 的 `GpuTraceDisplayFence` 事件本来就记 `detail[]`，所以 trace 一开就能看到态 |
| **P:637 `fencePending`** | 改读同一个 word，`__atomic_load(ACQUIRE)`；删掉 `IOLockTryLock(g.lock)`、`fenceProgress()`、`g.ring->poisoned()` | 它只是优化：错 `true` 多花一次 200 µs，错 `false` 走 D 之外的权威锁路径（P:677-684 的零超时 `dispatch`），所以唯一不能做的是**解引用可能还没 attach 的 ring**。原版在 probe/detach 期间读 ring 状态，这才是真风险，且它对正确性没有贡献（真 poison 了，权威 dispatch 会返 `kIOReturnIOError`） |
| **S:315 `fenceProgress()`** | 原样保留 | 留给需要 ring 真值的地方（stall 诊断等）；显示侧不再走它 |
| **S:333 `publishFenceProgress()`** | 新增（写点）。`retired` 由 `jobs_` 现算，单调守卫，计数 | 无 MMIO、无分配，`release()`/`submit()` 都安全 |
| **S:625 `submit()` 写点** | 发布 `issued = max(ring(i)->lastSubmitted())`，不是 `value` | 双 ring 会交错：只写 `value` 会让低 32 位回退（失败版就是这么写的，被单调守卫拦下就等于不更新）。`lastSubmitted()` 是纯 CPU 字段（`NativeAdrenoRing.h:225: return seqno_`），不读寄存器 |
| **S:408 `release()` 写点** | 用已发布的低 32 位重算 `retired` | 退休前缀变了就重发；同样纯 CPU |

### 3.3 为什么这次不会重演起不来

1. **冷启第一屏走的就是新分支，而且第一次 poll 就完成。** 模型第 1 项实测：`reads=1, t_us=0`；失败版同一场景 `polls=5000 / 1 s`（第 2 项）。
2. **写侧不再碰 ring 的 fence 页，也不再从 `attach()`/`wait()` 调。** 17:15 那版的 probe 期 MMIO 读被整体删除，`refreshFenceSnapshot` 这个名字在本树已不存在（mirror 检查里是 forbidden 项）。
3. **0 只有一种解释，而且是可判定的**：`submitted` 是 fence 号空间（从 1 起），word 单调、永不清零；所以 `pair==0` ⟺ 真的没有 fence 发出去。
4. **万一哪天不成立，它变成计数器而不是死机**：`fence_publish[1]`（被拒绝的回退）、`fence_state[2]`（0/0 服务了但已有过发布）都必须是 0；上机日志直接打出来。
5. **改动面**：`+122 / -15`，全在"提交/退休路径里的一次原子 store"和"一个只读函数的返回语义"，不进 probe 的关键时序，不加锁。

---

## 4 落地

### 4.1 分支与文件

- 分支：`elish/fence-tri-state`，从 `r45-display-path-fix @ fb5c802` 拉出。**main 未动。**
- 改的源码（出厂树，`.local/` 下，被 `.gitignore` 忽略，所以不是 git diff）：

```
drivers/Adreno650/NativeAdrenoSubmit.h     +4  -1
drivers/Adreno650/NativeAdrenoSubmit.cpp   +49 -1
drivers/Adreno650/NativeAdrenoPublish.cpp  +69 -13
```

- 规范 patch：`.local/dag-bangdream/fence-tri-state.patch`（221 行，9 个 hunk，`-p1`）。

```
$ cd .local/elish-display/b27-implementation && patch -p1 --dry-run --forward < ../../dag-bangdream/fence-tri-state.patch
patching file 'drivers/Adreno650/NativeAdrenoSubmit.h'
Ignoring previously applied (or reversed) patch.
1 out of 1 hunks ignored while patching 'drivers/Adreno650/NativeAdrenoSubmit.h'
patching file 'drivers/Adreno650/NativeAdrenoSubmit.cpp'
Ignoring previously applied (or reversed) patch.
4 out of 4 hunks ignored while patching 'drivers/Adreno650/NativeAdrenoSubmit.cpp'
patching file 'drivers/Adreno650/NativeAdrenoPublish.cpp'
Ignoring previously applied (or reversed) patch.
4 out of 4 hunks ignored while patching 'drivers/Adreno650/NativeAdrenoPublish.cpp'
```
（"已经打过" = patch 与工作树一致；下面是"打到干净基线"的反向验证。）

反向验证（干净的出厂副本 + 应用 patch）：

```
$ cp -r .local/dag-bangdream/no-fence-main/* /tmp/tscheck/drivers/Adreno650/ && cd /tmp/tscheck
$ patch -p1 --forward < .../fence-tri-state.patch
patching file 'drivers/Adreno650/NativeAdrenoSubmit.h'
patching file 'drivers/Adreno650/NativeAdrenoSubmit.cpp'
patching file 'drivers/Adreno650/NativeAdrenoPublish.cpp'
APPLIED CLEAN
$ diff -q drivers/Adreno650/NativeAdrenoPublish.cpp <patched tree>
identical to the patched tree
```

### 4.2 编译证据（以及它覆盖不到什么）

完整的 kext 链接需要在构建机上（`/opt/unixnu-linux/llvm/bin/clang-24` + `build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837` 的 `.o` 与 `.LDFLAGS` 记录，见 `.local/dag-bangdream/tools/relink_edb25_fence.py:14-20,36-44`）。从那台 Mac 现在不可达：`Linux-Online`(100.84.3.107:22) 超时、`WSL`(100.90.130.99:2222) 超时、`jdcloud` 上既无 `/opt/unixnu-linux` 也无这套 build 目录。所以**本轮没有产出可刷的 kernel.macho**，这一点不含糊。

本地做到的两层验证（都在 `.local/dag-bangdream/fence-tri-state-harness/`，可复跑）：

**(1) 真源码文本类型检查** —— `python3 syntax_check.py`：把驱动里**逐字节**的三个函数（`publishFenceProgress` / `native_adreno_fences_detail` / `fencePending`）切出来，配上同形状的 stub 类型，用本机 clang 编：

```
$ clang++ -std=gnu++17 -fsyntax-only -Wall -Wextra -Werror -Wno-unused-function .../fence_units.cpp
PASS  16 + 22 + 7 lines of driver text compile clean at -Wall -Wextra -Werror
```

**(2) 状态机模型（编译 + 执行 + 结论）** —— `fence_state_model.cpp`，`clang++ -Wall -Wextra -Werror -O2`，`./fence_state_model`：

```
PASS  cold boot (PublishedNotSubmitted) flips on the first poll  reads=1 t_us=0 state=1
PASS  19:55 build: the same frame never retires (polls ~5000/s)   polls=5000 in 1000000us = 5000/s
PASS  submitted frame: target 7 captured, not completed while in flight  target=7 polls=3
PASS  submitted frame completes once retired reaches the target  t_us=600
PASS  older pairs are refused and counted, never stored  word=9 refused=2
PASS  NeverPublished: unknown, no flip, counted  s0=5
PASS  30 frames -> 30 display reads (no poll spin)  reads=30

ALL CHECKS PASSED (0 failures)
```

**(3) 模型不漂移** —— `python3 verify_mirror.py`：断言模型里那几条表达式在真源码里逐字存在，且 4 个已知缺陷模式在对应函数体内**不存在**（`if(!snapshot)return false`、读侧 `IOLockTryLock`、`fencePending` 里的 `g.ring->poisoned()`、`refreshFenceSnapshot`），并断言显示驱动 `gpuWrote` 的完成判据未被改动：

```
PASS  ... (21 条正向 + 6 条反向)
PASS  consumer unchanged: gpuWrote still completes only on a known pair
ALL MIRROR CHECKS PASSED (0 failures)
```

**构建机上要跑的命令**（拿真 kext 证据时用，我未执行）：

```bash
# 在 wt-r45-edb25 里，patch 打到 drivers/Adreno650
git apply -p1 --check /path/to/fence-tri-state.patch
python3 scripts/build-adreno650.py          # 需要 UNIXNU_DEVICE 与已建好的 build/xnu/ios-obj
```

### 4.3 交付物

- 本文：`.local/dag-bangdream/analysis/fence-tri-state.md`
- patch：`.local/dag-bangdream/fence-tri-state.patch`
- 验证：`.local/dag-bangdream/fence-tri-state-harness/{fence_state_model.cpp,syntax_check.py,verify_mirror.py,fence_state_model}`

---

## 5 最小可证伪上机实验

**只开一条日志：`[c3-fence]`。** 它由 `nativeAdrenoHangcheck`（P:217 起，本来每 500 ms 醒一次）在 **t=4 s 和 t=10 s** 各打一次，不占设备上的任何开关，不需要 `gpu-trace`。

```
[c3-fence] t=4s reads/s=<R> s0=<a> s1=<b> bad=<c> sub=<x>/<y> pub=<n> refused=<m>
```

字段：`reads/s` = 显示侧过去 1 秒问了几次（`native_adreno_fence_state[0]` 的变化率）；`s1` = `PublishedNotSubmitted` 被服务的次数；`s0` = `NeverPublished`（unknown）次数；`bad` = "word 是 0 但已经发布过 fence"（`fence_state[2]`，**必须恒 0**）；`sub/ret` = 当前发布的 pair；`pub` = 写入次数；`refused` = 被单调守卫拒绝的回退（**必须恒 0**）。

### 判定表（t=4 s 那一行就能判死，远早于引导画面被放弃）

| 读到什么 | 结论 | 立刻做什么 |
|---|---|---|
| `reads/s` ≤ 约 3×帧率（开机阶段个位数到几十），`s1>0`，`bad=0` | **这次对了**：冷启第一屏走 `PublishedNotSubmitted`，一次 poll 完成 | 继续，看 `reads/s` 在 t=10 s 是否保持低位 |
| `reads/s` ≥ 1000（≈1/200 µs 的理论上限）且 `s1>0`、`s2` 早已 >0 | **又炸了，但是另一种**：显示在等一个永远不退休的目标 —— 检查 `sub/ret` 是否卡在某个 `submitted` 不前进 | 停机，取 `[c3-gpu-diag]` 与 `native_adreno_fence_wait[]` |
| `reads/s` ≥ 1000 且 `s1=0`、`s0>0` | unknown 又被生产出来了（`g.published` 没置？） | 停机，查 `publish_calls` |
| `bad>0` | 单调不变量破了 → 随时可能提前 flip（撕裂） | 停机，取 `refused` 与 `pub` |
| `refused>0` | 有调用者发布了更旧的 pair（双 ring 交错） | 记录，不致命，但要查写点 |
| 压根没有 `[c3-fence]` 这一行 | `nativeAdrenoHangcheck` 没起来（`native_adreno_publish` 没走到 P:1310 的 `kernel_thread_start`） | 这是"GPU 根本没 publish"，与本补丁无关 |

### 为什么这条能"在整机起不来之前"看出来

失败版的物理表现是"屏停在引导画面"，而 `[c3-fence]` 在 **t=4 s** 就打出来了 —— 那时候引导画面还在等第一帧。`reads/s=5000` 是 200 µs 轮询的直接指纹（模型第 2 项实测值），和"每秒几帧"的正常值差两个数量级，不存在需要肉眼判断的灰区。

补充一个零成本的旁证：`native_legacy_direct[0]`（direct flip 计数）在失败版里会停在 0 或极小值，因为 D:750 的 `transferred=true` 把第一帧挂死了。如果同时能取到 `[c3-display]` 那一行，`direct=0` 与 `reads/s=5000` 同时出现即为确证。

---

## 6 依赖的假设（必须上机确认的点）

| # | 假设 | 破了会怎样 | 怎么量 |
|---|---|---|---|
| A1 | 客户端不会在 `submit()` 返回**之前**把这一帧的 surface 交给显示 | `PublishedNotSubmitted` 会把一帧正在被 GPU 写的内容放行（撕裂）。只在"第一帧"这一个窗口内可能 | `bad` 恒 0；或临时把 `publishFenceProgress(issued)` 提前到 `submitFramed` 之前做 A/B（会引入失败回滚问题，不建议） |
| A2 | 单/双 ring 下 `retired` 前缀推进时 word 不会回退 | 回退被守卫拒绝 → word 停在旧值 → 显示多等一段（不会撕裂） | `refused` 恒 0；`pub` 随提交/退休线性增长 |
| A3 | `g.published` 的读写不需要锁（写一次、之后只读） | unknown 会短暂出现在 publish 之后 | `s0` 在 t=4 s 之后恒 0 |
| A4 | `recover()` 不清 0 是安全的 | 若某条重放路径复用**旧** fence 号，word 会因单调守卫而卡住 | 人为触发一次 hangCheck 重放，看 `refused` 是否增长、`sub` 是否前进 |
| A5 | `elish_ramoops_log` 在这个 addon 里可解析 | 链接失败（`package/GpuProbe.cpp` 已用同一符号且同一 target，风险很低，但**这条没在构建机上验证过**） | 构建机 link 一次 |

## 7 未做 / 未验证

- **没上机**：按禁令未碰设备 `551038f4`，未刷任何镜像。
- **没做完整 kext build**：构建机不可达（见 §4.2），所以"本地编译通过"的证据是"真源码文本 `-Werror` 通过 + 状态机模型全绿 + 镜像一致性检查全绿"，**不是** kernel.macho 产出。
- **没改显示驱动**：有意为之（旋转/XR 的唯一入口，且这次不需要）。
- **没在 `.agents/` 下留任何文件**：那个目录里有一个别人未提交的 `2026-12-11-composite-pass-budget-and-rotation.md`，全程未读写。

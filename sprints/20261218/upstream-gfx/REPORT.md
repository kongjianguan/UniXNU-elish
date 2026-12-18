# P0-UPSTREAM-GFX：四项 Metal 修复与 A650 双基线复核

2026-12-18，Windows `C:\Users\he\.config\alma\scratch\UniXNU-elish`、WSL2 Ubuntu / misaka。起点 `717b6ffe98ce1ce299a9a0af197455c70cd9ee74`，审查实现 `8738b188433a1f5935b0d80d06764981abf677f7`。`elish-dag-dispatch.py next --offline P0-UPSTREAM-GFX` 预览选中此项，`blocked={}`。这是 `ready` 节点的离线工作，预览不等于占用或获准操作设备。

**结论：离线 `priority_pr_reviews=4`，保留当前图形栈，不重复叠加四份 PR。** 在签名组件中验证了 Metal 方法与 ARM64 分支，在主机编译运行了反射、资源持有和缓存夹具。转译器候选可重放，Mesa 51 份候选中 11 份与实编树重叠。未改生产驱动、锁定版本、画质、分辨率、采样、温控或测试阈值。没有新 FPS 数据，`door73at` 的 26.426 FPS 仍是历史结果，极高画质连续 300 秒稳定 60 FPS 仍 **FAIL**。

## AdrenoMetal 修复来源

用 GitHub 公开的 `UniXNU/AdrenoMetal` 的 `pulls/<编号>`、`compare/<base>...<head>` 和原始 `.diff` 核对。读取时 #87 至 #90 均为 open、未合并，各一个提交。四者共同父提交和相对基线的共同祖先均为 `bfb49d4e7230e03898a51dea0d51c2ba79e69645`，相对 `main` 的 `a28c12ee2abee7ad6297c43f54a2629a6c3c33d1` 各自独有 1 / 1。#91、#92 已合并，核对的头提交分别为 `88f29c2a792cabdce75f3e36dbb31c9128ff37e6`、`5ee25b8164ca7fd448f53183b272b3047326b29f`。从共同祖先到该 `main` 只变动 `README.md`，上游将 `m2v` 列为旧后端，推荐 `UniXNU/NativeMetal` 的 AIR → NIR → IR3 → PM4 路线。这不能证明新后端已适配 elish。

| PR | 头提交 | 文件 / 增删行 | 对锁定原始归档独立试用 |
|---|---|---|---|
| #87 | `d5aa0a56bd75427da741182ff32c74be81719f02` | 2 / +36 −2 | 可应用，已在本地适配 |
| #88 | `c50c839a17cfb0c6a003210a14772f7d54c27a14` | 5 / +26 −9 | 前端上下文不符，缺两个宿主测试文件 |
| #89 | `b077ca6e4ea58119f12c3a5ace4075f52132b988` | 3 / +24 −19 | 无 `bridge/NativeMetalLibrary.rs`，常量缓存在转译器运行时 |
| #90 | `09429d0bbe306374030c4e6010be85065436d476` | 3 / +17 −6 | 前端上下文不符 |

原始归档为 `c9ebd2fb17253996f0a8d835c9ab7c2f740778e1`。四份原始补丁对上述 `main` 的独立 `git apply --check` 均通过，不代表四者组合或当前组件可直接升级。每份 `.diff` SHA-256 固定在 [review.py](review.py) 的 `PATCHES`，不按旧归因表中的 `AdrenoMetal-86.patch` 文件名识别 #88。新版归档存在 32 个锁定路径缺失，见[来源复核](../upstream-sync/REPORT.md)。现行入口使用 `drivers/AdrenoMetal/bridge/metal-adreno-upstream.patch` 和 `translator-adreno-upstream.patch`，不是直接应用这四份原始补丁。

## 签名组件和主机验证

只读 [tablecell](../door-tablecell/REPORT.md) 实现 `8064ebdf33040d22a5b08c98de5eb6456222ecdf` 的 `.local/gfx-work/yuanshen/win-cell-table-01/`。`build.json` SHA-256 `1f748336ffa193a159e771ca227f10c81dd3192cbce0a25d15c808de53578505`，重新验证包内主程序、驱动签名与主程序摘要，主程序 CDHash `a5a0632f73d268baa47d56501aec326f8d0468b4`。重新核对 38 / 17 / 49 份 Metal / Rust / Turnip 补丁及抽取函数所在源码的收据摘要。未用宿主夹具代替整个 iPadOS 二进制执行。

- **#87**：从 `__objc_classlist` 找到 `NBFunctionConstant`，父类绑定指向 Metal 的 `MTLFunctionConstant`。`required` 在 `0xb628`，类型 `B16@0:8`，`setRequired:` 在 `0xb638`，类型 `v20@0:8B16`。两者从同址取字段偏移，分别 `ldrb` / `strb`，方法表无旧 `isRequired`。
- **#88**：`supportsCounterSampling:`、`supportsPlacementSparse` 分别在 `0x43c48`、`0x43c50` 返回否。`newSharedEventWithOptions:` 在 `0x44894`，类型 `@24@0:8q16`，加载 `newSharedEvent` 选择器后尾调用 `_objc_msgSend`。Rust 的 `supportsFamily:` 与 `supportsTextureWriteRoundingMode:` 使用种类 4，前端 `NSInteger`。`0x5608c` 的种类 4 分支传入 `B24@0:8q16` 调 `_class_addMethod`。未实测系统框架调用。
- **#89**：从 `library.rs` 抽取 `function_constants_slice`，从 `NativeMetalPurge.rs` 抽取 `live`、`peek`、`Live` 与解引用逻辑。`NativeMetalObjects.rs` 两处索引使用 `get`。用 [reflection.rs](reflection.rs) 模拟反射来源，8 线程各 128 次，正常、失败、特化三组共 3,072 次，底层调用 1 / 1 / 0。另一个线程释放槽后，已持有的 `Arc` 仍能读取 19，新槽读取 23，旧引用放下后 `Weak` 失效。空槽 `place` 用错误替身，不宣称测过实际内存回收和 GPU 重新分配。
- **#90**：`0x56f20` 的两次 `sandbox_check`、`mkdir`、`stat`、`access`、两次 `setenv` 调用点依次为 `0x56ff0`、`0x57028`、`0x57048`、`0x57060`、`0x57090`、`0x570bc`、`0x57128`。本地比原 PR 多检查目录类型及 `W_OK | X_OK`。从 `SharedShaderCache.h` 抽取真实函数，[cache.cpp](cache.cpp) 模拟系统调用，覆盖空路径、沙箱许可、目录状态与访问权的 48 种组合。3 次请求指定目录，45 次请求禁用，均 `overwrite=0`。这不证明系统沙箱实际许可或缓存命中率。

## 转译器和 Mesa 对照

[历史升级补丁](../../20261215/upstream-translator/translator-upgrade.patch) SHA-256 `2053df44548e5c586b9782b973d53494164ad2f328f39606278e0e2aee3fb729`。历史目标兼共同祖先 `13d88d6e636b3b8052906604d8ec29a11eb212ec`，不是当时重放提交 `bc99f21`。本次目标 `steelbrain/metal2vulkan@2868a1c5a469ece9941a7c93ea940999e08739cd`，目标独有 / 历史目标独有 116 / 0，170 个变更文件中与补丁相交的是 `floor.rs` 和 `cache/mod.rs`。

取未截断的 Git 树并校验 20 个目标的 Git blob，共 1,671,747 字节。路径和 blob 的排序清单摘要为 `2ceede4f54707da5afddf7a4af7e460bceabe6a070f31d329724f2b72a1906ef`。在新目录真实应用后 20 项全变，文件摘要表指纹 `5caf20bd4368774f8f89805a8d83afd3a9128311813ca86720df74d42da846d3`。`storageBuffer8BitAccess` 仅出现于可选能力表，`SEMANTICS_VERSION` 从 2469 改为 `0x8000_0000 | 2469`（2147486117）。补丁可重放不等同桥接 API、半精度舍入、AIR 或缓存兼容。[旧检查](../../20261215/upstream-translator/STATUS.md) 的 240 个错误条目不是本轮测量。未切换生产转译器。

Mesa `85fda3b36405bcaea8bffc64aa4f2651dc90770d`。按[前 29 项](../../20261215/upstream-mesa/manifest.json)和[后 22 项](../../20261215/upstream-mesa/a650-focus/manifest.json)的固定顺序与散列，从同一归档分别抽取目标文件。摘要表采用 `remote_rust.identity`，各行覆盖范围不同，不比较指纹是否相等。

| 组别 | 结果 | 文件摘要表指纹 |
|---|---|---|
| 原始基线 + 候选 | 51 / 51 依次应用，候选目标 | `8d3d982c8acaeed719d37e6f0e1db1a61875dd8f390591449f76f3aa5f273692` |
| 实编顺序重放 | 49 / 49，46 个实编目标 | `634fb7e99655a351b581b4b516139bf75aecaf15a80a05ff9e7109ea137634dc` |
| 实编树 + 不重叠候选 | 按序应用 40 项，跳过下列 11 项，取两组目标并集 | `c262377ac755bab8b7de648dcae69c6c17ddf5188cdd68160d7de9b239123bfc` |

- 追加前，对 0009（IR3 常量偏移）、0020（bindless 失效）、0024（LRZ 清空等待）的 `git apply --check --reverse` 均成功，只检查已存在的上下文，不撤销补丁。
- 另 8 项不能直接追加，也不是逐字相同。实编树断言覆盖 0002 A650 的 `TPL1` 值、0003 `GRAS_MODE`、0004 / 0005 D32S8 的丢弃或模板测试转晚深度、0015 图形和计算的共享常量失效顺序、0018 IR3 跳转同步标志、0021 两处寄存器读取前等待、0034 A650 仅写深度时写 LRZ 方向。只核对 A650 相关代码条件，不外推其他芯片或完整行为。
- 40 项仅在隔离目录应用，不能整组接入。优先单独验证 0035 / 0036 的深度解析与部分清空、0038 的 GMEM 写依赖、0045 的描述符生命周期。不能为了消除等待而删除 A650 的同步保护，不能用补丁个数推断第 4 / 9 / 13 步的 GPU 收益。

## 复现与证据

在 C 盘副本根目录运行，使用本机 Rust 1.100.0、Clang / LLVM 20。`--audit` 指向上轮 `verify-profile.py win-cell-table-01` 的输出。`--head-archive` 使用上轮 `check-metal.py head` 的归档。离线使用 `--inputs`，重新获取公开小文件时改用 `--fetch-proxy` 指定本机代理，头提交或摘要变化即停止。外部下载内容只作数据，宿主编译抽取自已核实的本机实编源码。

```bash
set -e
src=/mnt/d/workspace/git_repo/UniXNU-elish
base=.local/win-draw-work
export TMPDIR="$PWD/$base" GIT_OPTIONAL_LOCKS=0
python3.12 -B sprints/20261218/upstream-gfx/test-review.py
python3.12 -B scripts/upstream/test-profile.py
python3.12 -B sprints/20261218/upstream-gfx/review.py --donor "$src" \
    --head-archive "$base/upstream-inn71vdy/source.tar.gz" \
    --audit "$base/upstream-fw95wbns" --inputs "$base/upstream-pn1zndmk"
```

[审查测试](test-review.py) 9 项、来源回归 12 项全部通过，覆盖错字段、旧 getter、错签名、虚报能力、选择器错误、分支错误和缺失或变动的 blob。最终证据位于 C 盘 `.local/win-draw-work/upstream-mx_tb6hz/`，不同于仅做初步试用的 `upstream-qddk6cig`。下列 SHA-256 对应本次记录，未提交原始输入和产物。

| 文件 | SHA-256 |
|---|---|
| `review.json` | `e0c2df9e2d1cb7362a756d2ddc618c7f735f2f9c86b55c0eb14cdf59aaaf294e` |
| `methods.rs` | `598ee84dc3c4a79d12af7b7bc45a620eb0dd1a0476eef4f4306ab0ea0fcdf26b` |
| `reflection` | `4b59de723c1651ca5d4a08dcbb06d1fc0897bc5e5b162b285d6f26d9ad4947d0` |
| `cache-method.h` | `88c7b6835e5fa5e6d07fa8e46ac791d6c5648c43aade9438b1c778bfc32900c1` |
| `cache` | `db5b79350ff686b64812747c5fb2cce59269fab01bb65b155706fc791e3b0416` |

## 磁盘与验收边界

最后一次审查取得非阻塞独占预留，C 盘工作区与 D 盘只读供体合计 16,408,974,336 字节，预留 128 MiB。三处新输入与试验目录共 285 个文件、27,677,414 字节，最大 4,574,280 字节，无新增超过 20 MB 文件。既有大件用途、副本和重建条件见 [tablecell 报告](../door-tablecell/REPORT.md)和[来源报告](../upstream-sync/REPORT.md)。

`python3.12 -B scripts/elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build` 与 `bash scripts/build-debug-hil.sh --no-pull --dry-run` 均按预期退出 1。WSL `build` 占 17,358,813,518 字节，额度剩 4,116,022,962 字节，4 GiB 预留仍缺 **178,944,334 字节（170.65 MiB）**。最大 VHDX 实占 161,693,761,536 字节，不抵扣构建额度。干跑仅 `wsl_build` 阻塞，`candidates=[]`、`planned_bytes=0`，未清理、移动或压缩。历史 `door-73depth` 的六份整机原件缺失见上次清单，本轮没有补齐。

未占用设备或运行 HIL，无新增串口、截图、恢复记录或冷暖启动对照。`device_measured=false`。不能将 `unverified_changes`、`render_regressions`、`gpu_faults`、`smmu_faults`、`new_crashes` 填为 0。仍需可复建的看门狗整机镜像、邦多利贴图和谱面、桌面横竖屏滑动、小组件、天气、输入法、应用启动及应用 / 合成 / 面板同场景时间线。未执行 `finalize`，节点保留 `ready / hil_auto / tier_2`，不作为真机通过凭据。

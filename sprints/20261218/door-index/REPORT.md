# 原神 7.3.0（1277）：索引绘制对照

## 真机检查

2026-12-18 06:30（UTC+8），在 C 盘独立 main `333786d82dbd9ddadc0c131c7204dce7951619b8` 检查。Windows 唯一 fastboot 目标为 `551038f4`，`getvar product` 返回 `elish`，PnP 状态 OK，`USB\VID_18D1&PID_D00D\551038F4`。没有发现正在执行的 HIL 任务，C 和 D 两份仓库的 `board.lock`、`queue.lock` 以及 `C:\hil-runs` 的 `hil-staging.lock`、`hil.lock`、`hil.owner.json` 均未出现，`C:\hil-staging` 无镜像。未取得或抢占真机锁。`elish-ssh.sh check` 与 `elish-status.sh --gate --require-clean-hil` 通过；`autonomous-loop.py --dry-run` 返回 `alma_checked=true`，催办 0。

`upstream` 无候选镜像预检返回 `go=false`、`boot_authorized=false`。C、D 和 WSL HIL 目录没有 offset、nohoist 对应的完整 `-debug-hil.img`。两份离线签名包不是启动镜像，旧 `door-73reuse` 不包含待测变更，不能用它代替两组。`pack-local-reuse.py` 所需的 `door-73depth` 完整原件和回执仍缺，见[上轮清单](../door-draw/REPORT.md)。WSL `build` 实占 17,358,813,518 字节，4 GiB 预留缺 178,944,334 字节，`--wsl-check` 返回 `allowed=false`。未清理历史数据，未构建整镜像，未启动设备；本次枚举不属于看门狗自动恢复证据。

转入离线对照。没有新真机 FPS、帧时间、串口或截图。基线仍为 `door73at` 300.457596 秒、7,940 帧、26.426 FPS，60 FPS 验收为 **FAIL**，不改 DAG。

## 索引绘制复算

`index-cost.py` 只读重放 D 盘 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 中的 `console.log`、`door-state/profile.json`、`door-samples.jsonl` 及其截图、`boot.log` 和 `result.json`。复用原来的镜像、门禁、采集摘要、恢复、同 PID、运动窗口和绘制布局检查。下表只有「档 5」一列按共同温控档位筛选；其余列来自各场完整窗口或其中的抽样，不能视作恒温受控实验。

|历史场次|全窗 FPS|档 5 FPS|帧间隔 P50 / P99 ms|索引样本|估计次/帧|均值 µs/次|估计 ms/帧|4+9+13 GPU 中位 ms|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|door73aq|24.911|24.832|40.773 / 60.293|37,687|187.61|91.356|17.140|16.509|
|door73ar|25.519|25.635|40.416 / 52.435|43,211|186.86|89.499|16.724|16.759|
|door73at|26.426|26.388|39.472 / 48.895|39,851|187.18|78.909|14.770|16.714|

`door73at` 进程 380，1% Low 18.090、0.1% Low 12.394 FPS。正式窗口内 33 份连续编码快照覆盖 6,813 个完成事件；32 段的索引调用均值范围 73.153–84.607 µs，中位 78.875 µs。三场每帧索引调用量相近。计时为约 1/32 批次内 `Header::run` 的经过时间，含 Rust/Turnip、调度及闭包析构，不含调用侧 `own:`，不是读索引本身的时间，也不是能全部省去的 CPU 时间。第 4、9、13 步按剔除探针后的 80 个完整帧逐帧相加再取中位。编码 CPU 25.224 ms 与 GPU 29.976 ms 可并行，但各自都超过 16.667 ms，不能只优化前端就宣称达到 60 FPS。

## 离线组件对照

06:46，`local-pair.py --experiment indexfast` 构建及签名读回 **PASS**。新模式只在 `offset` 后追加 `metal-render-indexfast.patch`，不叠加 `nohoist`。两边同为 `noearlypreamble`，79 项源码中只改 `NativeBridgeMetalFrontend.mm`，补丁 36 / 37、输入 221 / 222；同一 LLVM、Rust 库、Turnip（CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`）和基础组件。`win-draw-offset-03` 与本次 offset 的源码和输入一致；签名区之前 31,779,984 字节仅 `LC_UUID` 中 8 字节不同，不等同于整文件摘要一致。

`indexfast` 在原有 `_bindings` 作用域内，将直接索引绘制的标量参数打包为 32 字节，arm64 闭包大小 48 字节由编译期断言验证。保留 `self` 与索引缓冲区强捕获、原所有权登记和排队顺序，工作线程仍在执行时读取两个句柄。偏移保留 64 位；图元和索引类型不能无损表示为 32 位时走原路径，其余参数沿用原 C ABI 转换。每次仍调用一次 `nmb_render_draw_indexed`，仅失败时调用原 `check:what:`，不改采样、分辨率、着色器、温控或绘制数。额外的 `detail indexed compact=… fallback=…` 统计按编码器结束发布，不属于 GPU 完成计数。

|C 盘 `.local/gfx-work/yuanshen/` 标签|主程序 SHA-256|CDHash|离线包 SHA-256|
|---|---|---|---|
|`win-index-offset-01`|`eddb8d0b91337215aa9bbac8f7beccdfd1d971f098a6e62847ba0aa6722efa70`|`8e61c7614e8f15ea6718bbebe0343e442caf599d`|`32ede1ca843cecba794c6b30d119237ab3016fbbd15e34872be077e028a321cb`|
|`win-index-fast-01`|`d2294a8fa3c20d0fbc8b5f26a8eaf7d846652a9089e255d02967894516622104`|`26dd4843c82442d5dd626f5df0a6b9d93f58292d`|`a09147466a27fa39b2871e41ef99a8f86927b274830eba4f30b6eaf93f43d753`|

超过 20 MB 的新增持久文件仅为上表两标签各自的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`（各 32,033,936 字节），分别用作控制、实验驱动。各自有同目录 `offline-package/payload.tar.gz` 压缩副本和 `build.json` 回执。两组均不入 Git。重建需本地授权 SDK、已核验基底、Rust 缓存、LLVM 20、真实签名工具与本地授权密钥，参见[准备步骤](../door-draw/REPORT.md)；重编须用新标签，不能依赖新 UUID 或签名与旧文件相同。

驱动与构建脚本提交 `50e111e2aa88d1d77abff30538e3c6469d52a8a0`。从两份已签名 Mach-O 的 `__objc_methlist` 定位 `NBRenderEncoder` 含 `baseVertex:baseInstance:` 的直接索引方法。`llvm-objdump-20 -d` 查看 offset `0x2680c` 到 `0x275e8` 前，在 `0x26ff4`、`0x27178` 均加 `0x60`；indexfast `0x2684c` 到 `0x27d2c` 前，在 `0x27058`、`0x27684` 加 `0x40`，另有 `0x27330`、`0x274b4` 加 `0x60` 的回退。对应 `EncodeBatch` 的 16 字节头和 16 字节对齐，普通命令由 96 缩至 64 字节。**只证实了命令尺寸，不是帧时间下降 1/3**。是否减少批次分块、改善编码或增加分支成本仍需上机。

## 编码线程函数定位

`worker-pc.py` 仅处理 `door73at`。核对镜像和清单内 `profile73reuse/readback/build.json` 后，在内存还原主程序（SHA-256 `8a1865132019f66071f9fe91f0b63b414dbd503dfb5eace489deebdbfa4a2589`）。通过 `rust-3f789dc633b279cc/result.json` 确认原始压缩库与解压后静态库，锁定 `metal2vulkan_runtime` 的 `cgu.7` 对象。用 `LC_FUNCTION_STARTS` 分割实测代码，与目标文件 `__text` 内同长度函数对照，忽略重定位指令，要求至少 32 条其他指令全部相同、且在该对象中唯一命中。只按当前 PC 统计，不把返回地址或最近的公开符号当作执行位置。该方法是单个对象内的匹配证据，并非全库完整符号表。

实测窗口 `4293454382–4593911978 µs` 内，线程抽样覆盖 `4373758449–4404918318 µs`。2,048 次检查中空闲 682、不可用 0、保留 1,366。当前 PC 属于 NativeAdrenoMetal 的 807 项中，该对象可匹配 369 项，另 438 项不归因。Turnip 127 项、`__psynch_cvwait` 234 项、`madvise` 96 项、Objective-C 运行库 15 项。等待和系统调用也可能入样；这些不是 CPU 时间百分比，也不能与 `kind=3` 的 39,851 次抽样一一对应。

|历史主程序函数起点|匹配函数|函数字节|逐条匹配的非重定位指令|PC 命中|
|---|---|---:|---:|---:|
|`0x168b72c`|`RenderLowering::draw_resident`|90,548|21,581|55|
|`0x1620534`|`RenderLowering::draw_rebound`|30,736|7,300|26|
|`0x16b62a4`|`RenderLowering::end_pass`|92,800|21,641|13|
|`0x164f5b0`|`ArgumentTable::set_textures`|1,600|376|12|

核对 Rust 源码清单：WSL `delta/translator/crates/metal2vulkan-runtime/src/render.rs:8971` 为 `draw_resident`。固定上游 `46e7cc96` 中 `render/draw_again.rs:1201` 进入 `render/draw_again/rebound.rs:474`，两文件摘要与 `compiled_sources` 一致。`draw_rebound` 本身已在复用状态，不是全部重新绑定；历史 `draw-times.py` 每提交 `asBefore=0`、`rebound=63.903`、`arguments=54.386`、`carried=5.000`、`moved=8.105`，`setZero` 每提交约 198.255 次推送、593.098 次写入。若紧凑命令命中而 `kind=3` 不降，应优先分开测量 `draw_resident`、`draw_rebound` 的参数表与描述符处理，不跳过资源依赖或合并绘制。当前没有 Rust 全量重编预留，未改 Rust 归档。

## 复核与真机边界

在 `C:\Users\he\.config\alma\scratch\UniXNU-elish` 对应的 WSL2 Ubuntu/misaka 根目录执行，Python 3.12.3。下列命令只复算或验包；构建时给 `local-pair.py` 另加 `--build --key "$HOME/.local/share/UniXNU-elish/owner-key.pem"` 并替换两个新标签。实际构建未向设备下发。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" MAGICK_TEMPORARY_PATH="$PWD/.local/win-draw-work"
export PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
build=/home/misaka/workspace/unixnu-elish-build/build
suite=sprints/20261218/door-index
python3.12 -B sprints/20261218/door-draw/local-pair.py --experiment indexfast win-index-offset-01 win-index-fast-01
python3.12 -B "$suite/index-cost.py" --root "$src" door73aq door73ar door73at
python3.12 -B "$suite/worker-pc.py" --root "$src" --archive "$build/elish-rust-3f789dc633b279cc/libadreno_metal_bridge.a.gz"
python3.12 -B "$suite/test-index.py"
python3.12 -B sprints/20261218/door-draw/test-hotspots.py -v
python3.12 -B scripts/wsl/test-windows.py
PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs" python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
```

Windows 专项 7、绘制热点 3、索引分析 4、机器门禁 50 项通过，DAG 50 节点同步。新增测试抽取真实补丁结构与初始化表达式，108 组参数各测成功和失败，覆盖 64 位偏移、负基顶点、类型范围、零计数和截断边界；另拒绝分片缺失、时间倒退、误用返回地址、非重定位指令不符。最初测试夹具漏引 `initializer_list`，补齐后复跑通过。herdr 原工作区 1 会话、0 空闲，未创建或抢占会话。

06:58 复核设备仍为 `551038f4 / elish / 18d1:d00d`，无占用锁和 HIL 任务。06:59 `no-pull` 预检只因 WSL 构建预留被阻止，差额仍为 178,944,334 字节，候选为空。C 仓库 937,441,280 字节、D 仓库 13,988,913 KiB，合计 15,262,088,192 字节，距 68 GiB 上限 57,752,355,840 字节。最大 VHDX 实占 161,616,691,200，距上限 74,606,510,080；宿主卷可用 188,339,191,808、WSL 可用 951,325,892,608。缺少的 `door-73depth` 6 份输入不能用 `profile73depth` 组件基底替代。历史源码候选 `18d8532` 和 `.local/images/hotapp02/inputs/door-ram02/scripts/` 也不是这些原件。

放行后先测 `offset` 对 `nohoist`，再以相同 offset 对 `indexfast`。仅在有完整 R45 900 秒 `-debug-hil.img`、预检、scaffold、tier_2、独占和巡检通过时由 `win-hil` 临时启动。三维开门动画运动后连续至少 300 秒、每 15 秒截图，同 PID 实际完成帧、相同温控档位；每场核实同机自动回到 fastboot 并记录串口、截图与恢复。索引对照用 `index-cost.py --require-fast <控制场次> <实验场次>` 核对镜像补丁及非零命中，同时复核画质、故障、帧间隔与低帧。若两次读数完全相同即停止重复启动。当前未取得这些新实测数据，游戏世界仍未验证。

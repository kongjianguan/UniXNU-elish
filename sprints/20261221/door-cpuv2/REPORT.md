# Track 2 (`cpuv2` + 4-slot `ds_scratch`) 真机实测报告

- **日期**：2026-12-21（夜间光照窗口，`draws_med = 196`）
- **设备**：Xiaomi Pad 5 Pro `elish`（`551038f4`，SM8250，Adreno 650 @ 670 MHz），iPadOS 17.7.11（`21H461`）
- **目标**：原神 7.3.0（build 1277）极高画质（仅帧率 30→60，未降分辨率/MSAA/画质/温控）登录门 300s 稳态测试
- **代码版本**：`9825bd8`（[translator-gpu-v1.patch](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish/drivers/AdrenoMetal/bridge/translator-gpu-v1.patch) + [translator-cpuv2.patch](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish/drivers/AdrenoMetal/bridge/translator-cpuv2.patch) + [metal-render-cpu-v2.patch](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish/drivers/AdrenoMetal/bridge/metal-render-cpu-v2.patch)）

## 1. 改动摘要

1. **4-slot `ds_scratch` 缓存修复**（`depth_stencil_scratch.rs`、`command_buffer/mod.rs`、`render_pass.rs`、`render.rs`、`render/executions.rs`）：修复 `gpuv1` 单槽缓存被 Pass 5（`819×512`）逐出 Pass 4（`1638×1024`）的问题，升级为按 `(depth, stencil, extent)` 键控的 4 槽 `Vec<CachedDsScratch>`，并移除 `d_kept`/`s_kept` 对 `skip_copy_in` 的前置约束。
2. **Per-`(PassShape, Layers)` 跨帧 `Carried` 复用**（`queue.rs`、`render/carried.rs`、`command_buffer/mod.rs`、`render.rs`）：每个 render encoder 结束时将其 `Carried` 状态按 `(PassShape, Layers)` 去重存入队列（容量 64，`SET_ASIDE = 31`），跨帧直接复用管线/绑定状态。
3. **编码器内存与批处理优化**（`render_state.rs`、`NativeMetalBridge.rs`、`NativeBridgeMetalFrontend.mm`）：`Pool::LIMIT` 扩至 4 MiB（保留 `trim()` 防止饱和）、`mi_option_set(15, -1)` 禁用 mimalloc 频繁 purge、`EncodeThread` 批量上限 64→128 并按批次交换清空（减少锁与唤醒）。

## 2. 同夜间窗口（`draws_med = 196`）实测数据对比

| 指标 | `win73g1ctl01`（`offset` 对照） | `win73g1exp01`（`gpuv1`） | `win73c2exp01`（`cpuv2`） | `cpuv2` vs `offset` |
|---|---:|---:|---:|---:|
| **300s 平均 FPS** | `27.546`（8307 帧） | `27.871`（8417 帧） | **`29.390`（8864 帧）** | **`+1.844 FPS (+6.7%)`** |
| **1% Low FPS** | `18.584` | `18.657` | **`20.163`** | **`+1.579 (+8.5%)`** |
| **0.1% Low FPS** | `14.146` | `14.234` | **`14.723`** | **`+0.577 (+4.1%)`** |
| **GPU mean / med** | `29.341 / 29.354 ms` | `29.174 / 29.181 ms` | **`27.512 / 27.511 ms`** | **`-1.829 ms (-6.2%)`** |
| **GPU p01 / p99** | `28.431 / 30.228 ms` | `28.258 / 30.088 ms` | **`26.615 / 28.343 ms`** | **`-1.816 / -1.885 ms`** |
| **SCHED_us med** | `7.78 ms` | `7.47 ms` | **`6.48 ms`** | **`-1.30 ms (-16.7%)`** |
| **P13 pre-gap** | `418 µs` | `432 µs` | **`3 µs`** | **`-415 µs (-99.3%)`** |
| **P14 pre-gap** | `416 µs` | `426 µs` | **`7 µs`** | **`-409 µs (-98.3%)`** |
| **P13 GPU 耗时** | `5.628 ms` | `5.403 ms` | **`5.375 ms`** | **`-0.253 ms`** |
| **`encode_user` / `sys`** | `~20.5 / ~0.336 ms/f` | `~20.1 / ~0.320 ms/f` | **`18.308 / 0.157 ms/f`** | **`-2.19 ms/f / -53%`** |
| **`noneKept`** | `476,992` | `~477k` | **`26,512`** | **`-94.4%`** |
| **`carried`** | `45,670` | `~46k` | **`294,492`** | **`+545%`** |
| **`rebound`** | `626,560` | `~627k` | **`865,442`** | **`+38.1%`** |
| **`graphics found`** | `578,613` | `~579k` | **`566`** | **`-99.90%`** |
| **`batches`** | `~468k` | `~468k` | **`223,235`** | **`-52.3%`** |
| **GPU/SMMU 故障 & 崩溃** | `0 / 0` | `0 / 0` | **`0 / 0`** | 无异常 |

> **运行说明**：
> - `win73c2exp01`（`gfx-win73-cpuv2-exp-01`、`7eaa972e...`）全程 `0` GPU/SMMU 故障、`0` 复位、`0` 新崩溃报告，`077.png` 人工目检画面完全清晰无伪影；分析阶段仅串口 `console.log` 第 542 行出现 1 条 `[c3-display]` 日志截断（不影响 8864 帧完整统计与 `door-state` 统一日志）。
> - 同批次背靠背对照 `win73c2ctl01`（与 `win73g1ctl01` 相同二进制 `cc3a309e...`）在加载期发生 1 次瞬态 GPU 复位（`rs=1/1`）并按规则中止采样、经 900s 看门狗安全回退 `fastboot`（`551038f4`），因此上表以同夜间窗口完整捕获的同镜像 `win73g1ctl01` 作为精确对照基准。

## 3. 下一步结论

- `cpuv2` 将累计 GPU 耗时自早期基线 `31.55 ms` 降至 **`27.51 ms`（-4.04 ms）**、帧率升至 **`29.39 FPS`**，并已验证 `ds_scratch` 拷贝间隙归零（`418/416 µs → 3/7 µs`）与跨帧 `Carried` 99.9% 命中。
- 当前瓶颈仍是 **Fragment Shader FP32 ALU**（P09 `6.36 ms` 为 87% FP32；P13 `5.38 ms` 为 58% FP32 且 `regs=15, waves=8`；P15/P08/P17/P25 合计 `3.9 ms`）。
- 立即推进 **Track 3 (`gpuv2`)**：在 `metal2vulkan` 增加安全 Fragment `RelaxedPrecision` 反向污点 + 空间坐标前向保护 Pass（[translator-gpu-v2.patch](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish/drivers/AdrenoMetal/bridge/translator-gpu-v2.patch)）。

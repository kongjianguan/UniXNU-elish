# 原神 7.3.0：Batch 1（编码线程批处理 + mimalloc 停 purge + CARRIES/SET_ASIDE + P14 UBWC）真机对照

2026-12-20，基于 `ad0fe5f`（含 `elish-encode-prime=1` 保留项），提交 `a04056a9c00f2888b634965f76256575459305c4`。目标仍是原神 7.3.0（1277）极高画质、仅帧率 60，2560×1600 / 1638×1024 / 819×512 4×MSAA、原温控，连续 ≥300 秒稳定 60 FPS。当前验收仍为 FAIL。

## 改动内容与构建验证

- C++ 前端补丁 `drivers/AdrenoMetal/bridge/metal-render-batch1.patch`（SHA-256 `ac5f0d56f1dabe85788adee6c5e6c69712d9a31b3d7d9c93759d7e9ac3522517`）：`EncodeThread` 批量上限 `64 → 256`，去掉 `[NBEncoder endEncoding]` 无条件 `encodeFlush()`，单锁批量 `swap` 排空队列、每次排空共用一次 `@autoreleasepool`，并按 `sleeping`/`drainWaiters` 条件唤醒 `work`/`idle`。
- Rust 桥接与运行时补丁 `drivers/AdrenoMetal/bridge/translator-batch1.patch`（SHA-256 `398838586fc6ee9180913b5c355666896d10005d9c2c36c2cc3c8b603e9548f8`）：
  1. `NativeMetalBridge.rs`：`Yuanshen` 进程调用 `mi_option_set(15, -1)`（`mi_option_purge_delay = -1`），并禁用 `Pool::trim()` 每 128 批自动回收。
  2. `queue.rs`：`CARRIES` `16 → 64`；`live_bind.rs`：`SET_ASIDE` `15 → 31`。
  3. `texture.rs`：`tiled_target` 补齐 `Format::A2B10G10R10_UNORM_PACK32`（`RGB10A2Unorm`）`view_formats` 收窄。
- Windows 原生 ARM64 静态库构建（`batch1-01/b`，3m15s，523 ARM64 对象、202 `_nmb_*` 导出，SHA-256 `50341560e126287b37629d707dfa3aa05ab82a75f530ebef48e0a53adce49458`）与 `offset` 静态库（`fp16-02/o`）配对签名通过（`PASS: verified signed offset / batch1 pair`）：
  - `win-fp16-offset-01`：`build.json` SHA-256 `bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06`
  - `win-batch1-01`：`build.json` SHA-256 `a49f554f2dd51d220209fcf28e1780511f01af1ad6eed355578b8fcc65319c73`
- 整机镜像对 `pack.py --write --series 01`（基于 `gfx-win73-tail-exp-02`，双侧同开 `elish-encode-prime=1`，`PASS (0 blocks)`，`fsck.fat` 干净）：
  - `gfx-win73-batch1-ctl-01`：SHA-256 `cc3a309e3c72c4aa283a2af1196c0314e1372d707740210a25f49a2b8b6baeba`（489 输入 / 203 补丁）
  - `gfx-win73-batch1-exp-01`：SHA-256 `bf0e495b469d9646df7ff0fdd173fd7899ba35946caf8274983226ac5bfdc20f`（491 输入 / 205 补丁）

## 真机背靠背单变量对照（同黄昏光照窗口，`draws_med = 209.0`）

两场均在干净工作树 `UniXNU-elish-hil-trust-wsl`（提交 `a04056a`）通过 R45 900 秒看门狗临时 `fastboot boot` 执行，均以 `captured []` 零故障、零崩溃报告完成并自动回退 `fastboot`（`551038f4`），21 帧截图均为同黄昏光照、画面正常：

| 指标 | 对照 `win73b1ctl01`（`offset+prime`） | 实验 `win73b1exp01`（`batch1+prime`） | 变化 |
|---|---:|---:|---:|
| 完成率 FPS / 完成帧 | **26.276** / 7928 | 25.955 / 7832 | -0.321 FPS |
| 1% Low / 0.1% Low FPS | 17.043 / 10.322 | **18.269 / 13.708** | **+1.226 / +3.386 FPS** |
| 最长无完成帧间隔 | 212.94 ms | **105.35 ms** | **-107.59 ms** |
| GPU 均值 / 中位 | 31.552 / 31.547 ms | 31.494 / 31.490 ms | -0.058 ms |
| 调度均值 / 中位 | 8.091 / 6.519 ms | 10.783 / 9.658 ms | +2.692 / +3.139 ms |
| 编码线程用户态 / 内核态 CPU（ms/帧） | 20.472 / 0.336 ms | 23.022 / **0.175 ms** | +2.550 / **-0.161 ms (-48%)** |
| `batches` / `cvwait` 采样 | 468,557 / 328 | **102,894 / 252** | **-78% / -23%** |
| `mimalloc` `madvise` / `mprotect` | 9 / 3 | **0 / 0** | **清零** |
| `Pool` 命中 / 命中率 / `held` | 4,737,481 / **68.3%** / 168 KB | 521,296 / **7.6%** / **524 KB（满限）** | **-89% 命中（禁用 trim 导致池饱和）** |
| `noneKept` / `rebound` | 445,870 / 589,126 | 438,043 / 575,172 | 无改善（单 CB 25 步跨步不复用） |
| 温控档分布（`throttle`） | 4:197, 5:30, 6:1 | 4:73, 5:93, 6:143 | 实验组更热 1–2 档 |
| GPU 故障 / 重启 / 崩溃报告 | 0 / 0 / 0 | 0 / 0 / 0 | 均干净 |

## 根因诊断与止损结论

1. **按整包止损（不合入 `batch1` 原包）**：编码用户态 CPU 上升 2.55 ms、平均 FPS 略降 0.32 FPS。
2. **精确拆出有效项与失效/副作用项**：
   - **有效项（保留给 Batch 2）**：
     - `mi_option_set(15, -1)` 彻底清零了 `mimalloc` 的 `madvise`/`mprotect` 抖动（`9/3 → 0/0`）。
     - `EncodeThread` 条件唤醒与批量 drain 将 `batches` 压缩 78%、`encoderSystem` 降低 48%（稳态 -76%），把 `1% Low` 提升 `+1.23 FPS`、`0.1% Low` 提升 `+3.39 FPS`、最大卡顿间隔砍半（`212.9 → 105.4 ms`）。但批量上限 `256` + 取消 `endEncoding` flush 使 `schedule_us` 增加 3.1 ms，下轮应缩回 `128` 并在首批/关键节点及时 flush。
   - **副作用项（立即回退/修正）**：
     - 禁用 `Pool::trim()` 导致 512 KiB 固定上限被冷尺寸永久占满（`held=524,285`），池命中率从 **68.3% 崩跌至 7.6%**，直接多出 420 万次 `mimalloc` 调用，抵消了全部批处理收益。下轮应**保留 `Pool::trim()` 并将 `LIMIT` 从 512 KiB 扩大至 4 MiB**。
   - **架构级新发现（指导 Batch 2）**：
     - `CARRIES` `16→64` 对 `noneKept`（44.6 万）无任何改善，因为原神每帧 25–26 个 Pass 全部编码在 **1 个 CommandBuffer** 内，`queue::CARRIES` 只保留 CB 末尾 Pass 26，而 CB 内部 Pass `k → k+1` 的 `PassShape` 不同导致每步切换全部丢弃 `Kept`。必须改为**按 `PassShape` 索引的跨帧 `Carried` 缓存** + **单 Pipeline 多 `DrawShape` `Kept` 槽位**，才能真正打掉 44.6 万 `noneKept` + 58 万 `draw_shapes_found` 慢路径回退。
     - 本轮 GPU 仍为 31.5 ms（黄昏）/ 29.7 ms（白天），距离 16.667 ms 还有 **13–15 ms GPU 墙**；`texture.rs` 的 `RGB10A2Unorm` 需同时核实 `ELISH_OPTIMIZED_HDR` 生效条件，并重点排查真实原神着色器是否被 `SignedZeroInfNanPreserve 32` / `NoContraction` 锁死了 NIR fast-math 与 `mediump_16bit_alu`。

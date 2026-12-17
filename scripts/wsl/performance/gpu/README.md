# 模块 01 GPU 调度运行时控制

本目录交付 Adreno 650 运行时调频、带宽投票和 GPU 同步等待参数的控制接口、受控补丁、真机采集入口以及历史录制复算工具。现有温控、看门狗、GPU 故障恢复和硬件保护路径保持启用。

## 产物

- `ElishGpuControl.h` 定义用户态和内核共用 ABI。
- `parts/gpu-controller.inc`、`parts/gpu-control-wrapper.inc` 实现 `IOAcceleratorES` 的 selector `0x7111`。
- `parts/A650GmuSetFrequency.inc` 和 `parts/A650GmuSetFrequency.h` 向 `A650Gmu` 增加显式带宽档位的运行时 HFI 投票。
- `parts/daemon-gpu-control.inc` 向 `adrenoprobed` 增加 `gpu-control state|set|restore` 命令。
- `patches/gpu-runtime.patch` 修改设备树中的 `CpuFreqProbe.cpp`、`GpuProbe.cpp`、`NativeAdrenoPublish.cpp`，并新增两份 `ElishGpuControl.h`。
- `patches/A650Gmu-runtime.patch` 修改 `sm8250` feed 的 `kits/Sm8250Platform/A650Gmu.c` 和 `A650Gmu.h`。
- `patches/adrenoprobed-gpu-control.patch` 必须排在 `tools/adrenoprobed/elish-ax.patch` 之后应用。
- `instrument.py` 按固定输入摘要重新生成三份补丁，并在本地逐个应用后复核结果。
- `scripts/elish-hil/gpu.py` 提供原有对比入口 `exercise(request, directory)` 和高压入口 `exercise_genshin(request, directory, bundle=None)`。
- `e2e-request-genshin.json` 描述原神高压游戏的两阶段验证请求、产物和安全边界。
- `sprints/20261215/gpu-scheduling/recompute.py` 对真实录制或真机 `gpu-exercise.json` 复算帧率、GPU、CPU 分核、内存压力与阶段差值。
- `sprints/20261215/gpu-scheduling/baseline/` 保存历史真实录制的只读复算结果。

## 控制接口

设备服务为 `IOAcceleratorES`，打开类型为 `0x4147`，方法 selector 为 `0x7111`，ABI 版本为 `1`，magic 为 `0x45475031`。调用者必须具有 `kIOClientPrivilegeAdministrator`。

`ElishGpuControlRequest` 固定为 32 字节，包含 `action` 和四个参数。动作值为 `1` 查询、`2` 应用、`3` 恢复默认。`ElishGpuControlResponse` 固定为 112 字节，返回当前值、默认值、档位数量、当前频率、GX 就绪状态、温度、HFI 结果、能力位和 generation。

范围校验如下。

- `perfIndex` 为 `1` 到 `min(7, gpuCount - 1)`。当前 A650 表为 `1=305 MHz`、`2=400 MHz`、`3=441.6 MHz`、`4=490 MHz`、`5=525 MHz`、`6=587 MHz`、`7=670 MHz`。
- `bandwidthIndex` 为 `0` 到 `min(bandwidthCount - 1, A650GmuDdrVote ? 1 : 0)`。默认 `pipa-gpu-bw=0` 时表中只有 `0` 档，设置 `pipa-gpu-bw=1` 后表长为 2，才可比较 `0` 与 `1`。
- `waitSleepUs` 为 `10` 到 `1000`，默认 `100`。
- `waitSpinUs` 为 `1` 到 `100`，默认 `20`。

应用和恢复在持锁状态下校验 GX 状态、HFI 状态和温度有效性。调频只发送 GMU 的 `GX_BW_PERF_VOTE` 消息 30，不修改 OOB 上电握手、GPU 安全关键寄存器或温控策略。等待参数通过原子变量立即作用于既有 `naIdle` 路径。恢复动作把频率、带宽和等待参数写回启动默认值并读回；恢复失败会保留明确状态。

## 高压游戏与原神验证

本地真实录制目前只覆盖 `com.bilibili.star`，没有原神录制或安装包样本。两份持续游戏窗口中 Adreno 650 已运行在 670 MHz 最高常规档位，GPU 利用率 P50 分别为 94.433% 和 98.838%，P95 分别为 99.584% 和 100%，应用 FPS 为 74.187 和 78.035。全机 CPU 平均占用分别为 41.477% 和 50.749%，P95 为 68.798% 和 81.122%，没有显示全核饱和。`pipeline-01-title` 选窗内内存占用均值 94.785%、最高 99.83%，压力全部为 `normal`，压缩内存与换页均为 0，pageins 为 582.72 次每秒。当前 Collector 没有 DDR 带宽计数器，内存容量与压力数据不能证明内存带宽饱和。

驱动源码中保留了 2026-10-25 的 DDR 实测说明：当时 DDR 运行在 1555 MHz、LPDDR5 上限 2736 MHz，GPU 拷贝约 16 GB/s，GMU 自带带宽投票没有改变状态。直接 APPS RSC DRV2 顶层 DDR 投票使 scanout copy 从 2.69 ms 降至 1.66 ms，全屏 pass 从 2.40 ms 降至 1.91 ms，渲染线程帧 CPU 从 13.3 ms 降至 10.8 ms。该路径依赖 APPS RSC DRV2 客户端共享锁，缺少运行时恢复并能改变整机功耗，因此保留为默认关闭的独立启动实验，不纳入 `gpu-control` ABI 或高压默认配置。

高压验证接口如下。

- `exercise(request, directory)` 保持原 `star-rail` 对比流程，默认参数、降频、等待参数和可选带宽对比行为不变。
- `exercise_genshin(request, directory, bundle=None)` 等价于 `exercise(request, directory, game="genshin", profile="pressure", bundle=None)`。
- 内置原神候选包名为 `com.miHoYo.Yuanshen` 和 `com.miHoYo.GenshinImpact`，主代理应以真机实际安装包标识为准显式传入 `bundle`。
- `pressure` 模式先采集 45 秒启动默认状态，再一次性应用 `perf_index=limits.perf_max`、`bandwidth_index=limits.bandwidth_count - 1`、`wait_sleep_us=25`、`wait_spin_us=5`，等待 3 秒后采集 45 秒 `performance` 阶段。A650 的 `perf_max=7` 对应 670 MHz，不进行超频或调压。
- 每个高压阶段前后保存 `gpu-stage-<name>-before.png` 和 `gpu-stage-<name>-after.png`，用于核对两阶段为同一游戏场景。
- 退出时在 `finally` 中执行 `gpu-control restore`，读回校验默认档位、带宽、等待参数、GPU 频率和 GX 状态。

## 主代理接入顺序

1. 修改 `scripts/build-performance-kernel.sh` 第 29 行。当前 `performance/*` 会把新增子目录交给 `shasum` 并失败。改为同时枚举 `performance` 下的普通文件，例如：

```bash
(cd "$inputs" && { shasum -a 256 -- *.py *.sh *.patch; find performance -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256; }) >"$out/inputs.sha256"
```

2. 在 `scripts/wsl/verify-elish-source.sh` 中保持既有顺序 `elish-display-pace.patch`、`elish-display-sync.patch`、`elish-performance.patch`，随后在 `$work` 内应用运行时补丁：

```bash
patch -s -p1 --batch --fuzz=0 --forward < "$inputs/performance/gpu/patches/gpu-runtime.patch"
```

3. 在同一个脚本的 `added` 列表加入 `package/ElishGpuControl.h` 和 `drivers/Adreno650/ElishGpuControl.h`。原来的 `performance/${file##*/}` 复制循环只适用于 `performance` 根目录文件，需要把这份头文件显式安装到两个目标路径，再把它们纳入 `performance-inputs.sha256` 和最终的原子安装检查。

4. 在构建 `sm8250` 平台库之前，把 `patches/A650Gmu-runtime.patch` 应用到 feed 根目录中的 `kits/Sm8250Platform/A650Gmu.c` 与 `A650Gmu.h`。本机快照对应 `.local/elish-display/b13-work/source/refs/UniXNU-sm8250-common`，远端默认对应 `$UNIXNU_BUILD_ROOT/refs/UniXNU-sm8250-common`，以 `feeds.toml` 的 `soc` 项为准。`debug-hil-build.sh` 会在构建沙箱里把 `refs` 只读挂载，因此这项修改必须在沙箱外更新，并纳入构建输入摘要。不要覆盖 `A650Gmu.c` 中现有的其他函数。

5. 修改 `tools/adrenoprobed/build.py`，在应用 `tools/adrenoprobed/elish-ax.patch` 后应用 `scripts/wsl/performance/gpu/patches/adrenoprobed-gpu-control.patch`。将该补丁加入 `inputs` 回执，重新编译、签名和打包 `adrenoprobed`，并按现有流程更新安装包与信任校验。`elish-ax.patch` 仍包含 `ElishHotUpdate.inc`，当前生成器已锁定其摘要 `2a9f46e629ddb16e21d0ac1e8f6c0bc7e7dcedccecfd7d1eff51824879ae16c4`。

6. 在 `scripts/elish-hil/scenarios.py` 注册新的 GPU 任务。原对比任务继续调用 `exercise(request, folder)`，原神高压任务调用 `exercise_genshin(request, folder, bundle)` 并传入真机实际应用标识。现有统一导出函数可以接着取出录制：

```python
entry = runpy.run_path(str(Path(__file__).resolve().parent / "gpu.py"))
state = entry["exercise_genshin"](request, folder, bundle)  # 原对比任务用 entry["exercise"](request, folder)
recording = state.get("recording") or {}
if recording.get("stopped") and recording.get("name"):
    export(device, "play-export.py", folder.name, recording["name"], str(recording["game_pid"]))
return state
```

`scripts/elish-hil/run.py` 本身无需改动。目标系统必须已经启用现有 GPU 发布路径，当前运行配置为 `pipa-gpu=11` 或 `12`，并且 `gpu-exercise.json` 预检已要求 `published`、`gx_ready`、`thermal`、`hfi`、`wait` 五项能力全部就绪。

## 真机单启动实验

`scripts/elish-hil/gpu.py` 使用现有请求接口完成以下流程。

1. 查询控制接口，核对默认档位、默认等待参数、温度、能力位与参数范围。
2. 启动 `local.elish.Performance` 录制并保存新录制 UUID。
3. 打开目标应用，确认游戏进程、横竖屏方向与 120 Hz 不变。
4. 对比模式依次采集 `default` 45 秒、可选 `bandwidth_down` 45 秒、`perf_down` 45 秒、`wait_fast`（25/5 us）45 秒。原神高压模式采集 `default` 45 秒和 `performance`（最高频率、最高可用带宽、25/5 us）45 秒。
5. 每个阶段前后读回参数和 GPU 频率，任何不一致、前台变化、方向变化、刷新率变化或覆盖不足都会终止实验并保存原因。
6. 在 `finally` 中执行 `gpu-control restore`，核对频率、带宽、等待参数和 GX 状态，再停止录制。

对比模式单次约 230 秒，启用带宽阶段约 280 秒，建议给统一队列至少 360 秒有效运行时间。原神高压模式约 120 秒，建议有效运行时间 180 秒、看门狗 300 秒并保留余量。真机返回后须导出录制。结果文件是运行目录下的 `gpu-exercise.json`，其中 `recording.export_required` 为 `true`。

复算命令如下。

```bash
python3 -B sprints/20261215/gpu-scheduling/recompute.py \
  .local/gfx-hil/<run>/<UUID>.elishperf \
  --exercise-json .local/gfx-hil/<run>/gpu-exercise.json \
  -o sprints/20261215/gpu-scheduling/<run>.json
```

## 历史真实录制核验结果

以下结果已经由 `sprints/20261215/gpu-scheduling/recompute.py` 从真实录制复算，并与保存的基线逐字段一致。

`audio24-title` 游戏窗口包含 615 个样本，录制时长 184.142 秒，样本时间覆盖率 83.358%。GPU 利用率有 613 个有效值、2 个缺失值，均值 83.42%，P50 94.433%，P95 99.584%，P99 99.965%，最大 100%。615 个频率样本全部为 670 MHz。应用 FPS 为 74.187，帧间隔 P50 12037 us、P95 20007.75 us、P99 24023.35 us，慢帧 3360 个，占 30.956%，错过刷新 5098 次，占 31.958%。`present` 记录 10855 条，GPU 绘制均值 8311.183 us、P99 8844.46 us，队列等待均值 421.391 us、P99 1295.38 us。提交总均值 645.185 us，最慢阶段为 `publish_mapped`，均值 621.544 us。温度均值 76.605 C，最高 84.9 C。

`audio19-title` 游戏窗口包含 614 个样本，样本时间覆盖率 83.333%。GPU 利用率有 586 个有效值、28 个缺失值，均值 86.26%，P50 98.838%，频率全部为 670 MHz。应用 FPS 为 78.035，慢帧占 24.084%，错过刷新占 26.512%。GPU 绘制均值 8155.77 us，队列等待均值 449.493 us。提交总均值 717.559 us，最慢阶段为 `publish_mapped`，均值 694.107 us。温度均值 76.312 C，最高 84.1 C。

`ui48-p2-landscape` 共 342.697 秒，其中游戏样本只有 100 个，时间覆盖率 7.225%，且混有桌面阶段，不能作为持续游戏基线。

`pipeline-01-title` 包含 376 个 `com.bilibili.star` 样本，录制时长 102.163 秒，时间覆盖率 91.769%，应用 FPS 53.641，GPU 利用率 P50 91.51%、P95 100%，670 MHz 占全部 376 个样本；内存占用均值 94.785%、最高 99.83%，压力全部为 `normal`，压缩内存与 swap 为 0，pageins 为 582.72 次每秒。同一运行目录的 `console.log` 出现 CPU throttle 4 至 6，但该日志未通过 `performance.py` 的时间对齐校验，只能作为温控路径存在的旁证。

历史数据表明现有游戏阶段已经运行在 670 MHz 最高常规档位，GPU 繁忙比例中位数达到 91% 至 99%，同时存在明显慢帧。频率下调实验用于量化 GPU 频率敏感度，等待参数实验用于验证同步等待对队列时间和帧间隔的影响。现有提交耗时主要集中在 `publish_mapped`。复算工具的 `evidence`、`cpu.cores` 与 `memory` 字段便于判断 GPU、CPU 与内存压力，其中 `direct_memory_bandwidth_measured` 固定为 `false`。

## 离线核验与边界

运行生成器可以复核输入摘要、补丁应用、补丁回读一致性以及三份补丁摘要。

```bash
python3 -B scripts/wsl/performance/gpu/instrument.py
```

本模块尚未完成目标内核编译、链接、真机 selector 调用、HFI 写回、等待参数 A/B 或恢复读回实测，也没有《原神》真机录制或任何帧率提升结论。当前公开控制范围是 GMU 频率档、GMU 带宽投票和 fence 等待参数，GPU 优先级、抢占老化、电压、温控与功耗策略均未改动，直接 RPMh DDR 投票继续默认关闭。

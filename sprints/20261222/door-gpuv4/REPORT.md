# Track 4 (`gpuv4`) 真机实测报告与驳回结论

- **日期**：2026-12-22（夜间光照窗口，`draws_med = 196`）
- **设备**：Xiaomi Pad 5 Pro `elish`（`551038f4`，SM8250，Adreno 650 @ 670 MHz），iPadOS 17.7.11（`21H461`）
- **候选镜像**：`gfx-win73-gpuv4-exp-01-debug-hil.img`（基于 `cpuv2` + [translator-gpu-v4.patch](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish/drivers/AdrenoMetal/bridge/translator-gpu-v4.patch)）
- **实测场次**：`win73g4exp04`（[console.log](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish-hil-trust-wsl/.local/gfx-hil/win73g4exp04/console.log)、[101.png](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish-hil-trust-wsl/.local/gfx-hil/win73g4exp04/101.png)、[145.png](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish-hil-trust-wsl/.local/gfx-hil/win73g4exp04/145.png)）

## 1. 实测数据对比（同夜间窗口 `draws_med = 196`）

| 指标 | `win73c2exp01`（`cpuv2` 基线，n=18356 稳态帧） | `win73g4exp04`（`gpuv4`，n=5914 稳态帧） | 差值 |
|---|---:|---:|---:|
| **平均 FPS** | `29.528` | `29.473` | `-0.055 FPS` |
| **1% Low FPS** | `21.964` | `21.690` | `-0.274 FPS` |
| **GPU mean / med** | `27.510 / 27.507 ms` | `27.187 / 27.162 ms` | **`-0.323 / -0.345 ms (-1.25%)`** |
| **GPU p01 / p99** | `26.663 / 28.408 ms` | `26.299 / 28.154 ms` | `-0.364 / -0.254 ms` |
| **SCHED mean / med** | `7.708 / 6.455 ms` | `7.783 / 6.502 ms` | `+0.075 / +0.047 ms` |
| **GPU/SMMU 故障 & 复位** | `0 / 0` | `0 / 0` | 无异常 |
| **画面人工目检** | 正常（深蓝夜空 + 流动体积云） | **失败（夜空退化为纯蓝，右上角体积云完全消失）** | **画质退化** |

## 2. 根因与决策

1. **画质破坏**：对比对照截图 [door73at/091.png](file:///D:/workspace/git_repo/UniXNU-elish/.local/gfx-hil/door73at/091.png) 与实测截图 [win73g4exp04/101.png](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish-hil-trust-wsl/.local/gfx-hil/win73g4exp04/101.png)，`gpuv4` 在 `LocalVar` 上放开的 Fragment `RelaxedPrecision` 导致大气/体积云 Raymarching 着色器发生 FP16 精度下溢/溢出，天空退化为平淡浅蓝、流动云层完全消失（亦导致 `door_confirm` 的云层运动检测 `moving()` 持续不通过）。
2. **收益极小**：即使牺牲了天空体积云，GPU 中位耗时也仅下降 `0.345 ms`（`27.507 → 27.162 ms`），整帧 FPS 无提升（`29.47 vs 29.53`）。这表明原神在 Adreno 650 上可安全降 FP16 的着色器已被米哈游/Unity 原生标注 `half`，剩余 FP32 算术确有精度依赖。
3. **结论**：**驳回 `gpuv4`（不合入日常及后续镜像）**；后续 **Track 5（`cpuv3`）** 直接叠在画质完全无损的 **`cpuv2`** 基线上构建。

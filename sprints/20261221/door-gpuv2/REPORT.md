# Track 3 (`gpuv2`) 真机诊断报告与 `gpuv3` 根因修复

- **日期**：2026-12-21（夜间光照窗口，`draws_med = 196`）
- **运行**：`win73g2exp02`（`gfx-win73-gpuv2-exp-01`，`2ed23b0d...`，commit `973b01c`）
- **安全与画质**：`0` GPU/SMMU 故障、`0` 复位、`0` 原神崩溃（新增 `.ips` 为无关的锁屏壁纸后台 `AegirPoster`），`097.png` / `117.png` 人工目检无任何伪影或精度瑕疵，测试结束设备安全回退 `fastboot`（`551038f4`）。

## 1. 实测数据与根因定位

| 指标 | `win73c2exp01` (`cpuv2`) | `win73g2exp02` (`gpuv2`) | 变化 |
|---|---:|---:|---:|
| **300s 平均 FPS** | `29.390`（8864 帧） | **`29.493`（8897 帧）** | `+0.103 FPS` |
| **GPU mean / med** | `27.512 / 27.511 ms` | `27.680 / 27.665 ms` | `+0.168 ms` |
| **P04 hash / full / half** | `aca17156` / `46.98M` / `85.89M` | **`aca17156` / `46.94M` / `85.83M`** | **未命中（完全相同）** |
| **P09 hash / full / half / alu** | `4383c975` / `127.94M` / `18.18M` / `9.61M` | `3a5299c4` / **`118.68M` / `39.73M`** / `10.39M` | 命中但部分 `cov` 往返 |
| **P13 hash / full / half** | `6541b7c5` / `190.46M` / `136.64M` | **`6541b7c5` / `189.94M` / `137.18M`** | **未命中（完全相同）** |
| **P15 / P17 / P25 hash** | `9e417857` / `d8088b7d` / `a8f38e53` | **全部未变** | **未命中** |

### 源码级根因（`lower/stage_io/mod.rs:2933-2951`）

1. **`half4` 输出与 `OpFConvert` 反向锁死**：`stage_io::store` 对所有声明为 `half` 的片段颜色输出均发出 `fb.convert(ConvOp::FConvert, x, vec4<f16>)` 再 `OpStore`；`gpuv2` 中 `Inst::Store` 仅放行 `is_f32_vec` 且 `Inst::Convert` 将 `FConvert` 输入钉死在 FP32，导致 **P04、P13、P15、P17、P25 的整条光照链被 100% 反向污染回 FP32**。
2. **`FSub(Input, Uniform)` 过度污染**：在 P09 粒子着色器中将颜色/透明度差值误判为世界坐标，导致半个着色器在 FP32、半个在 FP16，产生 `cov` 往返（`half +21.5M`、`full -9.3M`、`alu 9.61M → 10.39M`）。
3. **循环累加 `Phi` 全钉死**：循环头 `vec3/vec4` 颜色累加 `Phi` 被无差别钉死，阻断了 P13/P15/P17 光照/模糊循环体的 FP16 化。

## 2. 立即迭代：`gpuv3`（[translator-gpu-v3.patch](file:///C:/Users/he/.config/alma/scratch/UniXNU-elish/drivers/AdrenoMetal/bridge/translator-gpu-v3.patch)）

1. `Inst::Store` 改按输出全局变量 `gv.pointee` 判断 `is_float_vec_ty`（同时放行 `vec2/3/4` 的 `f16` 与 `f32` 输出及分分量写入，继续锁死标量 `R32_SFLOAT` 如 P05 Hi-Z、`FragDepth` 与存储缓冲）。
2. `Inst::Convert` 不再钉死 `ConvOp::FConvert`（仅钉死 `Bitcast` / `ConvertFToU` / `ConvertFToS` / `ConvertUToPtr`）。
3. 移除 `FSub(Input, Uniform)` 误伤启发式，保留 `FragCoord` / 深度纹理前向保护与归一化屏障。
4. 循环头仅钉死非向量 `Phi`（保护标量步进/计数器），放行未受污点影响的 `vec3/vec4` 颜色累加 `Phi`。

# 原神 7.3.0：Track 1 GPU v1 真机背靠背 A/B 实测报告

2026-12-21，`P0-UPSTREAM-GFX`，提交 `3bc5699`。目标仍是极高画质、只改 60 FPS（2560×1600 / 1638×1024 / 819×512 4×MSAA，原温控下连续 ≥300 秒稳定 60 FPS）。当前仍为 FAIL，不构造整机放行凭据。

## 实验变量

在 `offset`（`win-fp16-offset-01`，`build.json` SHA-256 `bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06`）基线上仅追加 1 份受控补丁 `drivers/AdrenoMetal/bridge/translator-gpu-v1.patch`（SHA-256 `8e7b9e45ee82907dd14945ba769612c25c89b83f0ef3a84ffbca454350d524f3`，19 个源文件，无前端 `.mm` 改动）：

1. **纯 `RelaxedPrecision` + 去 `NoContraction` / `SignedZeroInfNanPreserve 32`**（仅对 `getprogname() == "Yuanshen"` 开启 `allow_a650_fast_half`，完全不发 16-bit `FloatControls`，规避此前 `fp16` 的 `+1.72 ms` 退化与 GPU 挂起）：将 `half` 的 `Fma`、`FMix`、`Dot`、`round_texel`、`FNeg`、`Select` 及 `closed_on_narrow()`（`Min`/`Max`/`Clamp`/`Saturate`/`Abs` 等 17 项）全部保持在 `RelaxedPrecision` 16-bit `hr` 链路。
2. **Pass 14 `RGB10A2Unorm` UBWC 视图裁剪**：清除 `A2B10G10R10_UNORM_PACK32` 的不兼容 `view_formats` 与 `MUTABLE_FORMAT`。
3. **同 `CommandBuffer` 内的 `D32S8` 草稿缓存**（单槽原型，待排查命中情况）。

## 签名与整机镜像对

- 签名配对 `sprints/20261220/door-gpu-v1/pair.py`：`PASS: verified signed offset / gpuv1 pair`
  - `win-fp16-offset-01`：`build.json` SHA-256 `bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06`
  - `win-gpuv1-01`：`build.json` SHA-256 `50eeba0078c81d83376cc394de00324efacd0cde1d550dabe0c7c520a0279409`
- 整机 R45 900s 看门狗镜像（均开 `elish-encode-prime=1`，`PASS (0 blocks)`，`fsck.fat` 干净）：
  - `gfx-win73-gpuv1-ctl-01`：`cc3a309e3c72c4aa283a2af1196c0314e1372d707740210a25f49a2b8b6baeba`（199,303,168 B，489 输入 / 203 补丁）
  - `gfx-win73-gpuv1-exp-01`：`812cf1c4b564195752082b2e2c120cc47106417dcf715f14d49b79ed76cf937e`（199,303,168 B，490 输入 / 204 补丁）

## 夜间窗口背靠背真机实测结果（`551038f4`）

干净工作树 `C:\Users\he\.config\alma\scratch\UniXNU-elish-hil-trust-wsl`（`3bc5699`）依次临时 `fastboot boot` 执行，未执行 `fastboot flash`、未写 D 盘，两场均 `captured []`、自动回 `fastboot`（`18d1:d00d`）、`C:\hil-staging` 无新增残留、画质目视核对（`077.png`）零异常：

| 指标 | `win73g1ctl01` (`offset+prime`) | `win73g1exp01` (`gpuv1+prime`) | 变化 |
|---|---:|---:|---:|
| 状态 / GPU 故障 / 崩溃 | `captured []` / `0` / `0` | `captured []` / `0` / `0` | 稳定 |
| 窗口总 FPS / 帧数 | `27.546` (`8307`) | **`27.871`** (`8417`) | `+0.325` |
| 1% Low / 0.1% Low | `18.584` / `14.146` | `18.657` / `13.396` | `+0.073` / `-0.750` |
| 最长静默 `silence_max` | `106.85 ms` | `104.43 ms` | `-2.42 ms` |
| GPU 均值 / 中位 | `29.341 ms` / `29.330 ms` | **`29.174 ms`** / **`29.161 ms`** | `-0.167 ms` |
| P04 / P09 / P13 / P14 / P26 | `4.435` / `6.350` / `5.628` / `0.932` / `2.166 ms` | `4.433` / `6.382` / **`5.403`** / `0.952` / `2.127 ms` | P13 `-0.225 ms` |
| P04 `full` / `half` / `alu` | `64.2M` / `64.1M` / `9.34M` | **`46.9M`** / **`85.8M`** / **`8.97M`** | FP32 `-27%`, FP16 `+34%` |
| P13 `full` / `half` / `alu` | `232.4M` / `99.5M` / `20.76M` | **`188.9M`** / **`134.1M`** / **`19.41M`** | FP32 `-19%`, FP16 `+35%`, ALU `-6.5%` |
| P09 `half` | `8.6M` | **`21.1M`** | FP16 `+145%` |
| `draws_med` / 温控分布 | `203.0` / `{0:126,1:43,2:163,3:81,4:4}` | `196.0` / `{0:110,1:3,2:31,3:158,4:115}` | 夜间窗口 |

## 根因结论与下一步

1. **纯 `RelaxedPrecision` + 去 `NoContraction`/`SZINP 32` 保留**：成功把约 60M FP32 算术/帧转入原生 16-bit `hr` 路径，零 GPU 故障、零画质缺陷，P13 稳定降 `0.225 ms`（且多项着色器 `waves`/`group` 翻倍，如 `cf02fd93→ce9a4d89` 从 `group=64→128`、`a7cfc216→f0ab5395` 从 `waves=8→16`）。
2. **`D32S8` 草稿缓存单槽缺陷定位**：P13/P14 前置间隔仍为 `432 µs` / `426 µs`，原因是 Pass 5（`819×512` 独立 D32+S8）覆盖了单槽 `Option<CachedDsScratch>`，导致 Pass 4（`1638×1024`）缓存被挤出。下一轮 `cpuv2` 将升级为 4 槽 `Vec` 按 `(depth, stencil, extent)` 独立缓存，直接回收约 `0.86 ms`。
3. **Pass 14 `mode=1` SYSMEM 归因**：Turnip 对仅 3 次绘制且加载 D32S8 的 Pass 14 按 GMEM 成本启发式选择了 SYSMEM，并非单纯 `view_formats` 问题。
4. **立刻衔接 Track 2 (`cpuv2`)**：在 `gpuv1` 上叠入 4 槽 `ds_scratch` + `cpu-v2`（`mi_option_set(15,-1)`、恢复 `Pool::trim()` + 扩容 `LIMIT=4 MiB`、按 `(PassShape, Layers)` 跨帧缓存的 `Carried` 队列消灭 `477k noneKept`、`SET_ASIDE=31`、`EncodeThread` 条件唤醒与 128 批上限），一举打穿 CPU 瓶颈并实测 4 槽 `ds_scratch` 收益。

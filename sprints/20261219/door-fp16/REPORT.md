# 原神 7.3.0：Turnip A650 半精度离线对照

2026-12-19，`P0-UPSTREAM-GFX`，基于 `9a21f05a2ef5b0a577bb62c1da12a954de1f3067`。目标仍是极高预设、只改 60 FPS，2560×1600 / 1638×1024 / 819×512 4×MSAA，原温控下连续 300 秒稳定 60 FPS。当前 FAIL。此处不构造整机放行凭据。

文末「整库静态库配对构建（fp16-02）」为稍晚续作，起点 `d48c5fc9a5b4f51bf362437a4c73b8dc12ab4f99`；前段保留 `fp16-01` 主机试验记录。

## 先检验假设

`door73at` 和 `win73sm01` 的 `detail code` 各 441 条，按 `hash` 各只有 22 个不同的短标识，不是 441 份独立着色器。全部 `halfRegs=0`，但 A6xx 的 `ir3_compiler.c` 打开 `mergedregs`，`ir3_shader.c` 传给变体，`ir3.c` 对半寄存器执行 `max_reg = MAX2(max_reg, max >> 3)` 而非更新 `max_half_reg`。**不能用 halfRegs=0 判定没有半精度**。`cov` 也包含非浮点类型转换。

`tu_device.cc` 报告 Float16、RTE、FTZ、SignedZeroInfNanPreserve，不能保持半精度非正规数。原始转译器 `narrow::relaxes` 在默认 AtExits 下对部分结果使用 `RelaxedPrecision`；`tu_shader.cc` 明确设置 `mediump_16bit_alu = true`。没有从 93.9% 的 full 计数倒推其中有多少来自 half。原始本机资料：D 盘只读供体 `.local/gfx-hil/door73at/door-state/profile.json` 与 C 仓 `.local/win-draw-work/sm01/win73sm01-profile.json`。没有找到与热点散列对应的可重放游戏片元模块。

## 隔离实验

受控补丁 `drivers/AdrenoMetal/bridge/translator-a650-fp16.patch`（SHA-256 `3a85afb0c893ef4ea01ccbd8b9dc13a819b743c393619d733f6d772d35e45bf9`）仅在实验源码应用。`DevicePolicy` 新位默认 false，精确策略强制 false。仅 CLI 的 `--profile` 模式可通过 `M2V_ALLOW_A650_HALF_FTZ=1` 显式授权。必须是 MESA_TURNIP、0x5143、0x06050002，Float16、RTE、FTZ、保符号零/Inf/NaN、两项独立性 ALL 且无 Preserve16。派生字段进入 profile 指纹，发出真实 `DenormFlushToZero 16`、RTE16、保符号模式和能力；独立 FMA 路线，不借用 Apple 测量，不将除法和平方根改走原生 half。FTZ 可改变非正规数，不能假定等价；没有为任何应用或系统进程启用。

`sm01/baseline.json` SHA-256 `a3762c254f829af915dbb84e2f0be56978483b252430431d6d09c28cf201450a`，17 份 offset 补丁后源码。独立 Cargo 清单引用真实 CLI、AIR 前端和转译库；Windows Rust 1.100.0，22 个依赖离线解析。offset / fp16 程序 SHA-256 `c92f564c50fec17d84cfa0910b0ec74c49efaf008d7218fcf5bfffedb09f4c8d` / `f535b03d7fdb1d3fb9cdb643b9eaa25da6ce7b127f473a765f221147cdba4ac4`。

Mesa `85fda3b36405bcaea8bffc64aa4f2651dc90770d`，49 补丁的 46 项目标表 SHA-256 `634fb7e99655a351b581b4b516139bf75aecaf15a80a05ff9e7109ea137634dc`。首次 Git 行尾转换导致拒绝，按 LF 复核与历史受控目标相同才继续。原生 Windows Meson 1.9.1 + GCC 16.2.0 + WinFlexBison 2.5.26。独立 Ninja 图只排除无关的 RD 采集文件，链接真实 VTN、NIR、IR3、A650 ISA 编解码库，使用 `ir3_disasm.exe` 目标位置。主机不支持的缓存、覆盖及调试内存流入口若触发则中止。无 Vulkan 设备，没有模拟运行 GPU。仅接受无纹理、无缓冲区的单输出片元，不覆盖游戏资源绑定或真实 preamble。`trial-0` 用库导出筛选丢失入口、`trial-1` 少了槽位分配、`trial-2` 在释放 IR 后用调试器反汇编，均不计结果；改用 Vulkan 入口筛选、分配及重算 I/O，直接解码已生成机器码。

## 磁盘与输入

WSL `build` 一度 17358829630 B，预留 4 GiB 缺 178960446 B，预检拒绝，未启动 WSL 编译。发现 `build/hil-pack/planb1219a-debug-hil.img` 199307264 B，归属不明，不作清理候选。之后独占测量恢复 17159522366 B，变化非本实验操作；应以每次预检为准。此处仅 Windows 原生构建，WSL 只读测量、持两仓锁及提供补丁清单。C+D 合计预留 8 GiB，宿主与 VHDX 另保留 6 GiB。所有新增大件仅在 C 仓 `.local/win-draw-work/fp16-01/`，未提交；历史目录不删不挪。

以下按相对路径逐项登记字节数。NIR 生成源码由固定 Mesa 及 `mesa` 步骤重建；Rust 产物由上述固定源码、工具和 `offset` / `fp16` 分别重建。程序、PDB 在同组 debug 与 build/out 两处，非独立备份；其余无独立副本。路径哈希、调试信息和精确字节数可能随新构建变化。

```text
build/src/compiler/nir/nir_opt_algebraic.c 61499535
target-fp16/debug/door_translate.pdb 32190464
target-fp16/debug/door-translate.exe 33054208
target-fp16/debug/build/door-translate/5456e042c34cde5b/out/door_translate.exe 33054208
target-fp16/debug/build/door-translate/5456e042c34cde5b/out/door_translate.pdb 32190464
target-fp16/debug/build/metal2vulkan/700c83482a37167a/out/libmetal2vulkan-700c83482a37167a.rlib 227485786
target-fp16/debug/build/metal2vulkan/700c83482a37167a/out/libmetal2vulkan-700c83482a37167a.rmeta 62315758
target-fp16/debug/build/metal2vulkan-air/c4e3ee257b9f8070/out/libmetal2vulkan_air-c4e3ee257b9f8070.rlib 51870732
target-offset/debug/door_translate.pdb 32272384
target-offset/debug/door-translate.exe 33052160
target-offset/debug/build/door-translate/e9f8bee0689c1c2c/out/door_translate.exe 33052160
target-offset/debug/build/door-translate/e9f8bee0689c1c2c/out/door_translate.pdb 32272384
target-offset/debug/build/metal2vulkan/ad469a4995dd4bb2/out/libmetal2vulkan-ad469a4995dd4bb2.rlib 227860922
target-offset/debug/build/metal2vulkan/ad469a4995dd4bb2/out/libmetal2vulkan-ad469a4995dd4bb2.rmeta 62288827
target-offset/debug/build/metal2vulkan-air/1086cfecfbe76380/out/libmetal2vulkan_air-1086cfecfbe76380.rlib 51865012
```

## 整库静态库配对构建（fp16-02）

2026-12-19 续作，起点 `d48c5fc9a5b4f51bf362437a4c73b8dc12ab4f99`（`main == origin/main`）。本段不改前段 `fp16-01` 主机试验、也不改既有 `sm01` 输入。目标仍是原神 7.3.0（1277）极高画质、仅帧率改 60，2560×1600 / 1638×1024 / 819×512 4×MSAA、原温控，连续 ≥300 秒稳定 60 FPS。当前仍为 FAIL；本段只完成 Windows 原生整库静态库构建、成对源码/补丁/归档校验和 ARM64 反汇编，未签包、未上真机、未标记 done。

### 接线与输入

`drivers/AdrenoMetal/bridge/door_profile.py` 新增 `fp16` 模式：在 `offset` 的 17 份补丁之后追加两份受控补丁 `drivers/AdrenoMetal/bridge/translator-a650-fp16.patch`（SHA-256 `3a85afb0c893ef4ea01ccbd8b9dc13a819b743c393619d733f6d772d35e45bf9`）和 `drivers/AdrenoMetal/bridge/translator-a650-fp16-runtime.patch`（SHA-256 `c76f079acf918fadc7ab238533fe0f663c482d13dc54deb906738cf2fbcb9ad8`），共 19 份；其余模式不变。两份补丁只改动 14 个已编译源文件：`drivers/AdrenoMetal/bridge/NativeMetalObjects.rs` 与 `translator/crates/metal2vulkan/src/` 下的 `device/{derive,policy,profile}.rs`、`lower/arith/{fma,mod,narrow}.rs`、`lower/emit.rs`、`main.rs`、`spirv/builder/module.rs`、`spirv/ir/module.rs`、`spirv/requirements/mod.rs`、`spirv/serialize/mod.rs`、`spv.rs`。第一份补丁默认关闭新策略位，仅 CLI 试验入口经 `M2V_ALLOW_A650_HALF_FTZ=1` 显式启用；第二份补丁只在 `nmb_device_open_with_policy` 用 `getprogname()` 精确匹配 `Yuanshen` 时设置 `options.policy.allow_a650_half_ftz = true`，不影响其他进程。

`sprints/20261219/door-fp16/reserve.py` 以 `flock(LOCK_EX|LOCK_NB)` 同时持有 C、D 两仓 `scripts/elish_disk.py` 的只读锁，按 `elish-status.sh --disk-json` 与 D 盘 `du -sk` 在每次运行前后测量，要求 C+D 仓库 12 GiB 预留、宿主卷与 VHDX 另留 6 GiB，且 WSL `build` 前后读数不变。实际编译由 `native.py` 在 Windows 上执行，要求 `os.name == 'nt'`、仓库根在 C:、标准输入带 `windows-reserved` 哨兵；未向 WSL `build` 写入，未向 D 盘写入。工具链为 `sm01/toolchain.json`（SHA-256 `086649dd54dfbd907a2c203488765773889c56c3519b518a7b92a3aa82373e62`）：Windows Rust 1.100.0（`rustc` commit `0ef1bc386059596dada8fb65b50425aab2ea637a`，LLVM 23.1.5）、MSVC 14.52.37025、Windows SDK 10.0.26100.0，`D:/tools/mingw64` 的 `clang.exe` / `llvm-ar.exe` 23.1.3 仅只读执行，SDK 为 `.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk`。35 个 vendor crate 共 1721 个文件，清单聚合摘要 SHA-256 `40fb6771929178c4375e82fb8cfd7e3cda4d4783157ef89ca9d7fd82be829c25`。`prepare` 输出 `prepared 6073 baseline and 14 patched sources`；基线 6073 份源码与 17 个 offset 补丁不变，候选树 14 份目标文件与 `candidate` 源码摘要一致，两份补丁均可逆向校验。

### 成对构建结果

两组构建均从 `fp16-02` 临时源码根编译，源码路径写入产物字符串，因此与早先 `sm01` 根构建出的对照库字节不同；两者的源码规格键与导出集合摘要一致，`verify` 同时检查 `sm01` 旧对照回执与本次两组回执。所有产物仅位于 C 仓 `.local/win-draw-work/fp16-02/`，不提交。

| 组别 | 源码规格（`sources.json` SHA-256） | 数据键 | 静态库相对路径 | 字节数 | 静态库 SHA-256 | ARM64 对象 | `_nmb_*` 导出 | 导出集合 SHA-256 | `result.json` SHA-256 |
|---|---|---|---|---:|---|---:|---:|---|---|
| `offset` | `31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732` | `f71a1bc9f48448b0fe9fa01b99959f21e2752e19a6c18ff449c9460b5f8dcb0b` | `o/aarch64-apple-ios/release/libadreno_metal_bridge.a` | 76,605,192 | `1954d7634a8ac75af99a7150a820491e63bbef19e5da189ec6926d8caa9a2b2b` | 523 | 202 | `354a7b55be047302b03b3bf450249543e207bfca91286351d1caf2934e3a435d` | `4668f7526551a13f656188d210c844339878a3c88a619de7f62fb70e87b81a26` |
| `fp16` | `3df96dcb4ed907ea41c7b1b595385627113feba0eb0e61a75a6c97bd7266a6c7` | `cb0a1fe7fae2b0a84534838272af94992d25d5f1040398d84bda789ad4a71bb5` | `f/aarch64-apple-ios/release/libadreno_metal_bridge.a` | 76,627,440 | `36dff4e2dbf90d3227999a721fcd13f7f1849a0548a974cddecac433499a7f8d` | 523 | 202 | `354a7b55be047302b03b3bf450249543e207bfca91286351d1caf2934e3a435d` | `c8a33bfb895830bcf02ff86fbaa4e7ec1dc0992d9f137ae6870f4289ca8df716` |
| `sm01` 旧对照 | `31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732` | `f71a1bc9f48448b0fe9fa01b99959f21e2752e19a6c18ff449c9460b5f8dcb0b` | `.local/win-draw-work/sm01/o/aarch64-apple-ios/release/libadreno_metal_bridge.a` | 76,615,176 | `b252bc7ef0c76834649c6fa2d50b91dc32d52df0665f0031adddd2154687427b` | 523 | 202 | `354a7b55be047302b03b3bf450249543e207bfca91286351d1caf2934e3a435d` | `131437168c6f016a6658d91ecc19b1f02392fd1d7584e6a72fad6da76b496872` |

`verify` 复核 `trial.patches == control.patches + [fp16, fp16-runtime]`、`trial.inputs` 仅多两份补丁摘要、`compiled_sources` 差异精确为上述 14 文件；基线 `NativeMetalObjects.rs` 不含 `getprogname`/`allow_a650_half_ftz`，候选树包含 `getprogname` 两处、`c"Yuanshen"` 一处、`options.policy.allow_a650_half_ftz = true` 一处；补丁含 `allow_a650_half_ftz`、`DenormFlushToZero`、`DeviceDenormals` 标记。最终输出 `PASS: paired source, archive and process gate checks`，退出码 0。

### ARM64 反汇编核对

从两份静态库抽取对应目标文件（每份 7 个、共 14 个，均小于 3 MB）到 `.local/win-draw-work/fp16-02/arm64-probe/`，用本机 LLVM 20 反汇编工具只读检查：

- `nmb_device_open_with_policy` 两组地址均为 `0x3409c`（157,008 字节）。`offset` 组在 `0x342b8` 为 `str xzr, [sp, #0x278]`，未引用 `_getprogname`/`_strlen`；`fp16` 组含未定义符号 `_getprogname`、`_strlen`，`0x342b8` 调用 `_getprogname`，为空则跳过；否则 `0x342c4` 调用 `_strlen`、`0x342c8` 比较长度 8，`0x342d0`–`0x342f0` 按 8 字节比较 `Yuanshen`（立即数 `0x7559`、`0x6e61`、`0x6873`、`0x6e65`），匹配后 `0x342f4` `mov w8, #1`、`0x342f8` `strb w8, [sp, #0x1b0]`；不匹配时保持 0。
- `metal2vulkan::lower::arith::narrow::controlled_modes`：`offset` 在 `0xec624`（676 字节），先检查 `[x1, #0x364]`/`[x1, #0x366]`/`[x1, #0x368]` 的原有 RTE/denorm 条件；`fp16` 在 `0xec758`，`0xec77c` 先读 `[x1, #0x32e]`，`0xec780` `tbz w8, #0, 0xec7d8`，位 0 置位时走 A650 专用分支，清零时才回到 `0xec7d8` 处的原有条件检查。
- `metal2vulkan::device::derive::derive_fields`：`offset` 在 `0xbb898`，`fp16` 在 `0xbb8a4`（偏移 12 字节），已编入两份库；两组 202 个 `_nmb_*` 导出集合完全一致，`_nmb_turn_plane_region` 等入口均存在。

### 磁盘与登记

最后一次 `verify` 前后测量：C+D 仓库 `36,805,423,104` 字节，WSL `build` `17,159,680,536` 字节（前后相同），VHDX `161,718,140,928` 字节，宿主可用 `168,853,671,936` → `168,851,685,376` 字节；运行期间 C+D 预留 12 GiB（`12,884,901,888` 字节）。按 20 GiB 上限扣 4 GiB 构建预留，WSL `build` 可用上限为 `17,179,869,184` 字节，实测缺口 `20,188,648` 字节（约 19.25 MiB）。未删除、未移动任何历史/受保护数据，仅报告缺口；该缺口仍会阻塞 WSL 整库构建，本段全程在 Windows 原生完成。

以下按 `.local/win-draw-work/fp16-02/` 相对路径逐项登记 18 个超过 20,000,000 字节的文件。均为本次 C 盘静态库构建产物，无独立副本；可由固定源码、工具链、vendor 与 `reserve.py prepare|offset|fp16` 重建，不提交。

```text
f/aarch64-apple-ios/release/build/adreno-metal-bridge/f9b56fdc3eff2282/out/libadreno_metal_bridge-f9b56fdc3eff2282.a 76627440
f/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rlib 68057144
f/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rmeta 66650612
f/aarch64-apple-ios/release/build/metal2vulkan-air/095864800e610954/out/libmetal2vulkan_air-095864800e610954.rlib 27512968
f/aarch64-apple-ios/release/build/metal2vulkan-runtime/1f90baed0ec8a8f6/out/libmetal2vulkan_runtime-1f90baed0ec8a8f6.rlib 139011216
f/aarch64-apple-ios/release/build/metal2vulkan-runtime/1f90baed0ec8a8f6/out/libmetal2vulkan_runtime-1f90baed0ec8a8f6.rmeta 32093900
f/aarch64-apple-ios/release/build/metal2vulkan/49833c771845162a/out/libmetal2vulkan-49833c771845162a.rlib 149576496
f/aarch64-apple-ios/release/build/metal2vulkan/49833c771845162a/out/libmetal2vulkan-49833c771845162a.rmeta 72653467
f/aarch64-apple-ios/release/libadreno_metal_bridge.a 76627440
o/aarch64-apple-ios/release/build/adreno-metal-bridge/f7a045655ea71014/out/libadreno_metal_bridge-f7a045655ea71014.a 76605192
o/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rlib 68057144
o/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rmeta 66650612
o/aarch64-apple-ios/release/build/metal2vulkan-air/bda0f8010dda736a/out/libmetal2vulkan_air-bda0f8010dda736a.rlib 27459704
o/aarch64-apple-ios/release/build/metal2vulkan-runtime/6928fcacfa0f5db0/out/libmetal2vulkan_runtime-6928fcacfa0f5db0.rlib 138991000
o/aarch64-apple-ios/release/build/metal2vulkan-runtime/6928fcacfa0f5db0/out/libmetal2vulkan_runtime-6928fcacfa0f5db0.rmeta 32085456
o/aarch64-apple-ios/release/build/metal2vulkan/bbc09e13a854c104/out/libmetal2vulkan-bbc09e13a854c104.rlib 149522256
o/aarch64-apple-ios/release/build/metal2vulkan/bbc09e13a854c104/out/libmetal2vulkan-bbc09e13a854c104.rmeta 72634957
o/aarch64-apple-ios/release/libadreno_metal_bridge.a 76605192
```

### 未达成与限制

- 没有取得可与热点散列对应的可重放原神片元模块；`fp16-01` 的 Mesa 试验只覆盖合成的无纹理、无缓冲区、单输出片元，不能证明游戏真实着色器的 `halfRegs`、`cov`、`preamble`、`waves` 收益，也不能据此直接放行。
- 本段未生成新的整机签名镜像、未做真机 HIL 对照、未取得同温控档位的 GPU 均值 ms / 编码 CPU 均值 ms / 第 4、9、13 步耗时 / 300 秒截图与 60 FPS 证据；`door_profile.py fp16` 只是隔离实验入口，其他模式与默认策略不变。
- `P0-UPSTREAM-GFX` 保持 `ready`，不标 `done` 或 `offline_certified`；原神极高画质连续 300 秒稳定 60 FPS 仍为 FAIL（历史基线 `door73at` 26.426 FPS）。

## 签名配对、整机镜像与真机单变量对照（止损结论）

2026-12-20 续作，提交 `5a008d93ede31fb6d295845d074b1a6341dce95a`：完成 `fp16-02` 两套静态库的受控签名、离线包封装与 R45 900 秒看门狗整机镜像对（基于 `gfx-win73-tail-exp-02`，双侧同开 `elish-encode-prime=1`）：

- 签名包校验 `pair.py` 输出 `PASS: verified signed offset / fp16 pair`：
  - `win-fp16-offset-01`：`build.json` SHA-256 `bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06`
  - `win-fp16-a650-01`：`build.json` SHA-256 `f118e58320525a3ceaa8a31c7134c6f8aca151252342d220efa5d0946c8a5966`
  - 注：前文表格中 `fp16/result.json` 摘要笔误将 `8958` 写为 `9858`，实际文件 SHA-256 为 `c8a33bfb895830bcf02ff86fbaa4e7ec1dc0992d9f137ae6870f4289ca8df716`（已由 `door_fp16.py` 复核）。
- 整机镜像 `pack.py --write --series 01`（`PASS (0 blocks)`，`fsck.fat` 干净，均保留 900 秒看门狗）：
  - `gfx-win73-fp16-ctl-01`（`offset + prime`）：199,303,168 B，SHA-256 `cc3a309e3c72c4aa283a2af1196c0314e1372d707740210a25f49a2b8b6baeba`（489 输入 / 203 补丁）
  - `gfx-win73-fp16-exp-01`（`fp16 + prime`）：199,303,168 B，SHA-256 `f68a6e09115e850525b7dee6cb9ed70d6ea3bc4a6d9e049cedd85e09a1b1c7b6`（491 输入 / 205 补丁）

在干净工作树 `C:\Users\he\.config\alma\scratch\UniXNU-elish-hil-trust-wsl`（提交 `5a008d9`）对设备 `551038f4` 依次执行背靠背 900 秒看门狗临时 `fastboot boot` 实测（未执行 `fastboot flash`、未写 D 盘，两场均自动回 `fastboot` `18d1:d00d` 且 `C:\hil-staging` 无本次暂存）：

| 场次 | 模式 / 场景光照 | 中位 draws | 完成率 FPS | 1% Low / 0.1% Low | GPU 均值 / 中位 | 调度中位 | GPU 故障 / 重启 |
|---|---|---:|---:|---|---:|---:|---|
| `win73fp16ctl02` | `offset + prime`（白天蓝天） | 198.0 | **27.530** | 18.092 / 12.027 | 29.680 / 29.667 ms | 5.751 ms | **0 / 0**（1 份无关壁纸守护进程 `AegirPoster` 报告） |
| `win73trustctl02`（历史同光照对照） | `offset`（黄昏日落） | **209.0** | 25.027 | 16.742 / 12.549 | **31.483 / 31.485 ms** | 8.934 ms | **0 / 0** |
| `win73fp16exp02` | `fp16 + prime`（黄昏日落） | **209.0** | 25.781 | 17.856 / 12.352 | **33.205 / 33.178 ms** | 5.616 ms | **1 次卡死重启**（`t=552s`，`ust=1/20731`，`rs=1/1`，`fsr=400`） |

- **止损结论：放弃 `translator-a650-fp16.patch`（`allow_a650_half_ftz` + `FloatControls`）路线，不合入正式配置。**
  1. 在严格同场景复杂度（黄昏 `draws_med = 209.0`）下，`fp16` 相对基线 `win73trustctl02` 的 GPU 均值不降反升 **+1.72 ms**（31.483 → 33.205 ms）；相对本批对照组 `win73fp16ctl02` 高 +3.52 ms。
  2. `fp16` 触发真实 GPU 卡死与重启（`restarts=1`、`stall_fence_max=20731`），违反 0 故障红线。
  3. 离线 `fp16-01/trial-4/results.json` 已印证根因：显式发出 `RoundingModeRTE 16`、`DenormFlushToZero 16`、`SignedZeroInfNanPreserve 16` 与 `NoContraction` 阻碍了 NIR/IR3 代数融合与指令调度，使 `fma` / `wide` 合成夹具的 `nops` 从 `8` 分别暴涨至 `86`（10.7×）和 `186`（23.2×）；Turnip 已默认开启 `mediump_16bit_alu = true`，强加 16 位 FloatControls 反而得不偿失。
  4. `P0-UPSTREAM-GFX` 保持 `ready`，60 FPS 验收仍为 FAIL；下一步立即转向已定位的编码 CPU 墙（21.08 ms → <13 ms）与运行时 GPU 零回归优化（`depth_stencil_scratch` 跨步复用、`RGB10A2Unorm` UBWC 修复）。

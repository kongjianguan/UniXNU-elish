# 原神 7.3.0：Yuanshen 关闭沙箱隔离（unsafeoff）整库离线对照

2026-12-19，毫秒级主瓶颈任务 2 的离线阶段与后续真机对照。起点 `34e5414f61f2d0cb8b9e8429df6c99f90750b05f`，工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，D 盘供体只读。目标仍是原神 7.3.0（1277）极高画质，仅帧率 60，2560×1600、主场景 1638×1024、粒子 819×512 4×MSAA，连续 300 秒稳定 60 FPS。历史基线 `door73at` 为 26.426 FPS（300.457596 秒 7940 帧，1% Low 18.090），GPU 均值约 29.8 ms、编码线程约 25.2 ms；当前验收仍 FAIL。离线阶段没有真机读数，不把静态库或合成探针结果当作帧率；后续同批整机镜像的真机单变量对照见下文。

## 策略补丁与边界

受控补丁 `drivers/AdrenoMetal/bridge/translator-unsafeoff.patch`（SHA-256 `bb2fa3c6a94d64c3d94be6dd260ae6de34907285b798ddc1421dd17be0bc0e84`）仅改 `drivers/AdrenoMetal/bridge/NativeMetalObjects.rs`，9 行新增。它在 `DeviceOptions::default()` 之后、创建 device 之前读取 `getprogname()`：只有进程名恰为 `"Yuanshen"` 时，才设置 `options.policy.containment = ContainmentPolicy::UnsafeOff`、`options.policy.isolation = GuestIsolation::Off`。其它进程保持默认 `DevicePolicy::UNTRUSTED`。不改变分辨率、采样、画质或温控策略。

固定源码副本 `.local/win-draw-work/sm01/src/translator/crates/metal2vulkan/src/device/enables.rs:655-675` 的 `recommended_enables()` 在 `ContainmentPolicy::UnsafeOff` 时移除 `VkFeature::RobustBufferAccess` 与 `RobustBufferAccess2`；`device/derive.rs:102-110` 要求 `UnsafeOff` 必须同时 `GuestIsolation::Off`。这是本候选预期减少着色器越界/空指针防护指令的直接依据，但移除沙箱防护存在风险：必须在真机验证中确认 0 GPU/SMMU 故障、0 画面破损；本轮尚未做该验证。

`drivers/AdrenoMetal/bridge/door_profile.py` 新增 `unsafeoff` 实验模式：在 `offset` 的 17 份补丁之后再叠加本补丁，供离线候选构建；未接入系统进程、正式签名或整机放行入口。本轮未触碰、未暂存其它并发会话的未提交文件。

## 固定输入与整库对照

编译在 Windows 原生进行，使用 `sm01` 固定工具链（含 iOS 标准库、`toolchain.json` SHA-256 `086649dd54dfbd907a2c203488765773889c56c3519b518a7b92a3aa82373e62`，Rust 1.100.0，提交 `0ef1bc386059596dada8fb65b50425aab2ea637a`）和 35 个离线 vendor crate（1721 文件集合摘要 `40fb6771929178c4375e82fb8cfd7e3cda4d4783157ef89ca9d7fd82be829c25`）。`sm02/src` 与 `sm02/candidate` 各 6073 份源码；候选相对基线只改变 `NativeMetalObjects.rs`（SHA-256 `cbda6626740e0b9387af2daa0674d37ae491863a4ff2eebe0a3ada1e3b62f159d` → `5ec6412dcba86358ed05bfd7e2e360e8bfd41440929d0b09fc23d8d019a4df94`），编译清单为 17 + 1 份补丁。工具为 Windows 本机 Cargo/Rustc、MSVC 链接器与 `D:\tools\mingw64\bin` 的 clang 23.1.3（目标 `arm64-apple-ios17.0`），`--release --frozen --target aarch64-apple-ios`，ThinLTO、8 个代码生成单元、无调试符号。所有输出只落 C 盘忽略目录 `.local/win-draw-work/`。

| 项目 | offset 对照 | unsafeoff 候选 |
|---|---|---|
| 编译清单 SHA-256 | `31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732` | `d0c854d1f0c940b6c447f0107464824425f3e65eaa5dc14972567ac028b29322` |
| spec key | `f71a1bc9f48448b0fe9fa01b99959f21e2752e19a6c18ff449c9460b5f8dcb0b` | `c9054c1c177751e0a404dad14b707701f4259880b1b14b038dc1785a4ba2b98c` |
| `libadreno_metal_bridge.a` 字节 | 76,621,992 | 76,624,936 |
| 归档 SHA-256 | `25d9cf7db3db2cb9e7200c00b1a16283f1040a9eaa345587f14f62cac9c72351` | `732e1af639ad3c99089eddb1b6ed8a8347c35abdf5960aa4d65df95971ed814a` |
| ARM64 成员 / `_nmb_` 导出 | 523 / 202 | 523 / 202 |
| 导出名集合摘要 | `354a7b55be047302b03b3bf450249543e207bfca91286351d1caf2934e3a435d` | 同左 |
| 归档回执 SHA-256 | `284f64cb9166548542483f494eadb6a4973914f6097e64e42747f2a92c4c7539` | `9ca43ff766157887d93170ad5be9b0aef5df1a9727feb5b8baadf7087ead9af0` |
| Cargo 编译耗时（主机记录） | 4 分 14 秒 | 4 分 11 秒 |

`sm01/offset/result.json` 保留的旧对照归档 SHA-256 `b252bc7ef0c76834649c6fa2d50b91dc32d52df0665f0031adddd2154687427b`（76,615,176 字节）与新对照 spec key 相同但归档字节不同：两次构建处于不同源码目录，Cargo 构建 ID、内嵌路径和成员名不同；导出集合摘要一致。不同构建的归档大小差异不代表执行收益。`reserve.py verify` 在当前固定输入与两份归档上重新核验通过（退出码 0），没有修改或替换旧镜像、旧库或历史凭据。

## ARM64 机器码核对

`arm64.py` 逐成员解析 BSD 归档，按符号边界反汇编 `_nmb_device_open_with_policy`，结果通过：

| | offset | unsafeoff |
|---|---|---|
| 成员 | `adreno_metal_bridge-403901e708e34b0d.adreno_metal_bridge.906b638ac4c315bf-cgu.0.rcgu.o` | `adreno_metal_bridge-53728503e817d516.adreno_metal_bridge.b845a2e476037a7b-cgu.0.rcgu.o` |
| 成员 SHA-256 | `6c8e19aa7def3d93ef81166c0819a24852ce03f269e01eda1b90d69bcdd3d456` | `feaef24ac9a05b85bc716d153448ff725fa176e92926aacde41ca2778e0a5f4d` |
| 起始地址 | `0x3409c` | `0x3409c` |
| 函数字节 / 指令数 | 6,960 / 1,740 | 6,996 / 1,749 |

候选在 `0x342b8` 调用 `_getprogname`，在 `0x342c4` 调用 `_strlen`；随后以 `cmp x0,#0x8` 与 4 条 `movk` 组合比较 8 字节 `Yuanshen`，命中后执行 `mov w8,#0x101` 和 `strh w8,[sp,#0x1a8]` 写入两个策略字节。对照中无该调用和策略字节。新增 36 字节 / 9 条指令位于设备打开路径，只执行一次；这只是功能证据，不是性能收益。

`test-native.py` 6 项通过（含补丁清单差异、路径拒绝、源码契约、模式接线、机器码变异负例、归档身份），耗时 18.090 秒；既有 `scripts/wsl/test-windows.py` 15 项回归通过，耗时 242.378 秒。

## 合成 IR3 探针（仅离线夹具）

`.local/win-draw-work/trusted-01/` 中的本机实验 CLI 默认策略未改，仅在进程环境显式 `M2V_POLICY=unsafe-off` 时走同一组策略位。合成片元夹具 `rp_default.frag.spv`（默认策略）与 `rp_unsafe.frag.spv`（unsafe-off）经真实 Mesa IR3 编译器（A650 / `fd_dev_id=650, chip_id=0x06050002`，`mediump_16bit_alu=true`）编译并逐条解码：

| IR3 输入 | instructions | halfRegs | regs | cov | nops | preamble | waves |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rp_default.robust.ir3` | 700 | 0 | 8 | 43 | 274 | 37 | 8 |
| `rp_unsafe.robust.ir3` | 647 | 0 | 6 | 37 | 303 | 20 | 10 |
| `rp_unsafe.unsafe.ir3` | 647 | 0 | 6 | 37 | 303 | 20 | 10 |

在该合成夹具中，默认策略产物经 IR3 编译为 700 条指令、37 条 preamble、8 个寄存器；策略改为 unsafe-off 的产物为 647 条指令、20 条 preamble、6 个寄存器，`cov` 43 → 37；`waves` 8 → 10、`nops` 274 → 303 为上升项。取消 IR3 自身的 robust 选项没有进一步变化，说明差异来自转译器产物本身。`halfRegs` 字段在本轮合成夹具下仍为 0，不能据此判断半精度；该探针没有真实游戏着色器、纹理或缓冲绑定，也没有 GPU 执行，不能外推帧率或 60 FPS 验收。

本轮未改变真机温控、未清理历史数据、未压缩 VHDX、未执行 `fastboot flash`、未写 D 盘。命令和原始输出保存在 C 盘 `.local/win-draw-work/`，不进入 Git。

## 磁盘预留复核

在双只读锁下 `reserve.py verify` 实测前后的 C+D 两仓合计均为 34,399,675,392 字节（其中 C 14,415,915,008 字节，D 只读供体 19,983,760,384 字节；低于 54.4 GiB 停止线）；WSL `build` 实占保持 17,159,680,536 字节（20 GiB 上限，4 GiB 构建预留下余 20,188,648 字节 ≈ 19.25 MiB）；VHDX 读数 161,675,149,312 至 161,681,571,840 字节（低于 176 GiB 触发线，220 GiB 上限）；宿主卷可用 173,061,214,208 至 173,065,732,096 字节。`python3.12 -B scripts/elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build` 返回 `allowed=true, deficit=0`；`bash scripts/build-debug-hil.sh --no-pull --dry-run` 返回 `blocked_by=[]`。与上一轮记录的 170.65 MiB 缺口相比，当前读数已满足构建预检；本轮没有删除、移动、压缩或清理任何目录，也没有据此发起 WSL 整库编译。若后续重建需要，只按预留检查结果操作，不改写旧镜像。

## 超出 20 MB 的本机文件登记

以下文件全部位于 C 盘忽略目录 `.local/win-draw-work/`，未进入 Git；均可在固定输入的合规条件下重建，没有另存的字节副本（同一次 Cargo 或调试构建在不同输出路径下的产物视为同组生成物）。

`sm02` 共 13,215 个文件、1,961,808,644 字节，其中超过 20 MB 的 18 项相对 `.local/win-draw-work/sm02/`：

| 相对路径 | 字节 | 用途与重建条件 |
|---|---:|---|
| `o/aarch64-apple-ios/release/build/adreno-metal-bridge/403901e708e34b0d/out/libadreno_metal_bridge-403901e708e34b0d.a` | 76,621,992 | offset 归档中间件，`reserve.py prepare`、`offset` 生成 |
| `o/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rlib` | 68,057,144 | offset 依赖库，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rmeta` | 66,650,612 | offset 依赖元数据，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/build/metal2vulkan-air/1e58f646b3fe5754/out/libmetal2vulkan_air-1e58f646b3fe5754.rlib` | 27,506,576 | offset 依赖库，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/build/metal2vulkan-runtime/15ed20a287db7470/out/libmetal2vulkan_runtime-15ed20a287db7470.rlib` | 138,990,424 | offset 转译运行库，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/build/metal2vulkan-runtime/15ed20a287db7470/out/libmetal2vulkan_runtime-15ed20a287db7470.rmeta` | 32,081,227 | offset 元数据，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/build/metal2vulkan/bbdf149f6d96580f/out/libmetal2vulkan-bbdf149f6d96580f.rlib` | 149,544,264 | offset 转译器库，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/build/metal2vulkan/bbdf149f6d96580f/out/libmetal2vulkan-bbdf149f6d96580f.rmeta` | 72,631,277 | offset 元数据，同次 Cargo 编译 |
| `o/aarch64-apple-ios/release/libadreno_metal_bridge.a` | 76,621,992 | offset 最终静态库，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/adreno-metal-bridge/53728503e817d516/out/libadreno_metal_bridge-53728503e817d516.a` | 76,624,936 | unsafeoff 归档中间件，`reserve.py unsafeoff` 生成 |
| `u/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rlib` | 68,057,144 | unsafeoff 依赖库，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rmeta` | 66,650,612 | unsafeoff 依赖元数据，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/metal2vulkan-air/f7c809702deee31d/out/libmetal2vulkan_air-f7c809702deee31d.rlib` | 27,512,304 | unsafeoff 依赖库，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/metal2vulkan-runtime/cd8568cfcdb4dd75/out/libmetal2vulkan_runtime-cd8568cfcdb4dd75.rlib` | 139,005,264 | unsafeoff 转译运行库，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/metal2vulkan-runtime/cd8568cfcdb4dd75/out/libmetal2vulkan_runtime-cd8568cfcdb4dd75.rmeta` | 32,089,659 | unsafeoff 元数据，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/metal2vulkan/4e09116618d54e78/out/libmetal2vulkan-4e09116618d54e78.rlib` | 149,552,848 | unsafeoff 转译器库，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/build/metal2vulkan/4e09116618d54e78/out/libmetal2vulkan-4e09116618d54e78.rmeta` | 72,638,597 | unsafeoff 元数据，同次 Cargo 编译 |
| `u/aarch64-apple-ios/release/libadreno_metal_bridge.a` | 76,624,936 | unsafeoff 最终静态库，同次 Cargo 编译 |

`trusted-01` 共 335 个文件、566,833,261 字节，其中超过 20 MB 的 7 项相对 `.local/win-draw-work/trusted-01/`：

| 相对路径 | 字节 | 用途与重建条件 |
|---|---:|---|
| `target-cli/debug/trusted_translate.pdb` | 32,198,656 | 主机实验 CLI 调试符号，`guard.py build.py`，固定 `sm01/toolchain`、`sm01/vendor` |
| `target-cli/debug/trusted-translate.exe` | 33,044,480 | 主机实验 CLI 可执行文件，同一次 Cargo 构建 |
| `target-cli/debug/build/metal2vulkan/dca29347e7dd642c/out/libmetal2vulkan-dca29347e7dd642c.rlib` | 227,388,440 | CLI 的转译器库，同一次 Cargo 构建 |
| `target-cli/debug/build/metal2vulkan/dca29347e7dd642c/out/libmetal2vulkan-dca29347e7dd642c.rmeta` | 62,281,561 | CLI 的转译器元数据，同一次 Cargo 构建 |
| `target-cli/debug/build/metal2vulkan-air/0774c4d6b7378309/out/libmetal2vulkan_air-0774c4d6b7378309.rlib` | 51,859,960 | CLI 的 AIR 前端库，同一次 Cargo 构建 |
| `target-cli/debug/build/trusted-translate/512da475dbcd97e5/out/trusted_translate.exe` | 33,044,480 | 同一 Cargo 构建的输出副本，不另计独立重建 |
| `target-cli/debug/build/trusted-translate/512da475dbcd97e5/out/trusted_translate.pdb` | 32,198,656 | 同一 Cargo 构建的调试符号副本，不另计独立重建 |

探针可执行文件 `ir3_probe.exe` 为 17,168,050 字节，未达 20 MB 门槛；其编译需要本机 `fp16-01/build/host.ninja` 及本地 Mesa 源码。上述调试产物只用于离线交互，尚未接入 `verify-metal.py`、签名、打包或真机流程。

## Windows 原生静态库签名、离线包与整机镜像对

实现提交 `120b8608a68dc7279160789b43541e404fd95cb9` 将上述两套 Windows 原生静态库接入已有签名、离线包和整机镜像封装链路：

- `scripts/wsl/door_trusted.py` 固定 `sm02/{offset,unsafeoff}` 的 `sources.json`、`result.json` 与 `libadreno_metal_bridge.a` 摘要，要求两者仅差 `drivers/AdrenoMetal/bridge/translator-unsafeoff.patch`；`scripts/wsl/verify-metal.py` 增加 `--trusted-pair`，并拒绝同时声明两种原生 Rust 配对。
- `scripts/wsl/door_inputs.py`、`scripts/wsl/door_image.py` 增加 `unsafeoff` 实验档位及输入绑定；`sprints/20261219/door-trusted/pair.py` 使用受控签名工具对两套图形包签名、封装离线包并复核配对；`sprints/20261219/door-trusted/pack.py` 以 `p2-v11` 为基线，在 `p0tail1219b` 内核与 `gfx-win73-tail-ctl-02` 配置上替换图形 addon 与 trust cache，生成整机镜像对。
- 旧 `door_image.py --check --experiment unsafeoff` 依赖的旧本地 `door-k73ledger` 内核与已更新的 R45 看门狗源码摘要不一致，校验按设计拒绝。本轮没有修改或放宽旧 ledger 门禁，改由 `pack.py` 使用上述已有新内核和同内核控制配置，并固定其参数派生规则。旧的 170.65 MiB WSL 缺口不是本轮构建前置；本轮全程在 Windows 原生工具链生成静态库，未在 WSL `build` 中编译，也未清理任何目录。

两套签名图形包已生成到 `.local/gfx-work/yuanshen/`，`pair.py` 两次运行均输出 `PASS: verified signed offset / unsafeoff pair`：

| 项目 | offset 对照 | unsafeoff 候选 |
|---|---|---|
| `build.json` SHA-256 | `3f76c92ec16becb959859979bbad77daea44ebaa1c6059ad2160849fc274ef6f` | `e02d74e32a11a9462ffa706775d47229b9e0e60b5d56fb33fa028f3c813e40fe` |
| `NativeAdrenoMetal` 字节 / SHA-256 | 32,017,584 / `10fdc051e45676c701ee6e673d5d9b811cf4fa6b4990e1be86e3876335b2f9aa` | 32,017,792 / `07918fa06cd07a43d25cda335edbd4e66f9cc598d5acde46fc40406c76ea3396` |
| Metal CDHash | `3e80baa8e9157f9b010737d0f680369cd2c10374` | `d0f6991ea1a18ede64dcdc9bd4b7399c8760bb60` |
| Turnip CDHash（两侧相同） | `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65` | `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65` |
| `payload.tar.gz` 字节 / SHA-256 | 16,781,080 / `cd66f9a8de99ce622dbcb90728a58db222f7c29b9376820d902307a1abb835ac` | 16,780,989 / `74999f524f13c4cdef0382284bfb4e1e162664aa0e0750877e73fa8fe8df8883` |
| 离线包 `manifest.json` SHA-256 | `1a3bc6d24b479f5883a4a72ebb91a3e291620e9d4d61a15db4d128b715def7b2` | `8b19dd907176f9a062a85613e83cca617387e18b32eda75984f7ce07c851f2f0` |
| `receipt.json` SHA-256 | `e5f2088a804916525d58541847c0a138efbe5eaef6c2e3d55ff52a6fa4910a15` | `1dfe45226d3241a03ace8a3777f00a3672b278a9017c3ae3c23a09e19070f08e` |

配对验证确认两套签名的输入只相差 `translator-unsafeoff.patch`，签名 bundle 仅 `NativeAdrenoMetal`、`_CodeSignature/CodeResources`、`gpu-build.json` 三个文件不同，GPU 其余元数据一致。`test-native.py` 的 6 项测试再次通过（6/6，17.953 秒），`pair.py` 回执与离线包摘要、CDHash、Turnip 依赖均通过复核。

`pack.py --write --series 01` 已在双仓只读锁与磁盘预留检查下生成两份整机镜像；`pack.py --verify --series 01` 随后独立读回两份镜像并复核配方、FAT 内容与不变量：

| 镜像标签 | 模式 | 字节 | 镜像 SHA-256 | 输入 / 补丁数 |
|---|---|---:|---|---|
| `gfx-win73-trust-ctl-01` | offset | 199,303,168 | `26fcff567a0abf52eb4a984e23862fe6cfeec1cf8c4063537647f7b41fea6b18` | 491 / 203 |
| `gfx-win73-trust-exp-01` | unsafeoff | 199,303,168 | `9986e0488f82222dfa11a6c348c92aa7e2aaeb76db014a63fdd04e847b694bdb` | 492 / 204 |

两份镜像的 `manifest.json` SHA-256 分别为 `592fee7fa485185a8eeb5f23fbec32149b7a05c076971f1c10d63747e51e2a74`、`e511e8e8f5626641976895095be6313d090dcf86ba4169aef62ab027100cc9b8`；`release-recipe.toml` 分别为 `f09cdff47242db01b4293783fa89e91ddc67f429b7643ea3fa87315a54828857`、`1bb9ea36314a396a9ac94ea4df46fe412f76109deae111ba181e4e98663ff39d`；`report.json` 分别为 `42f9481b283b04c7c5039e9c45ec8dbdb2dbf7c0fbac597fe78924a6fab2dc0c`、`953783a6e51163996b07b823e792154b2dd77f571dbe1c81a2ddb2b3da0e5727`。两份镜像均 `PASS (0 blocks)`，`fsck.fat` 干净，内核和配置一致，仅图形 addon 与 trust cache 不同，并保留 900 秒看门狗启动参数与 `18d1:d00d` 恢复入口。

写入并验证两份镜像后，双只读锁测量 C+D 两仓合计 `34,932,568,064` 字节，宿主卷可用 `171,882,496,000` 字节；只读复核 WSL `build` 为 `17,159,680,536` 字节，`elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build` 返回 `allowed=true, deficit=0`（按当前读数仍有约 19.25 MiB 的 4 GiB 预留余量），未改动、删除或压缩任何历史数据。

本轮新增超过 20 MB 的本地文件共 4 个，全部在 C 盘忽略目录且不进入 Git：

| 相对路径 | 字节 | 用途与重建条件 |
|---|---:|---|
| `.local/images/gfx-win73-trust-ctl-01/gfx-win73-trust-ctl-01-debug-hil.img` | 199,303,168 | offset 对照整机镜像，`pack.py --write --series 01` 在 `p2-v11`、`p0tail1219b` 内核、控制配置与 `win-trust-offset-01` 图形包基础上生成 |
| `.local/images/gfx-win73-trust-exp-01/gfx-win73-trust-exp-01-debug-hil.img` | 199,303,168 | unsafeoff 候选整机镜像，同命令以 `win-trust-unsafeoff-01` 图形包生成 |
| `.local/gfx-work/yuanshen/win-trust-offset-01/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32,017,584 | offset 签名图形二进制，`pair.py --build offset --key ...` 由 `sm02/offset` 静态库与固定 Turnip 依赖签名生成 |
| `.local/gfx-work/yuanshen/win-trust-unsafeoff-01/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32,017,792 | unsafeoff 签名图形二进制，`pair.py --build unsafeoff --key ...` 由 `sm02/unsafeoff` 静态库生成 |

反汇编静态证据已经确认候选在进程名恰为 `Yuanshen` 时才写入 `UnsafeOff`/`GuestIsolation::Off`，其余进程仍保持默认策略；但尚未在真机运行。当前没有新增真机遥测、串口日志、截图或温控对照，稳定 60 FPS 验收仍为 FAIL，不能将本轮离线打包结果当作真机收益。

## 真机单变量对照：`offset` 与 `unsafeoff`

在 C 盘干净 HIL 工作副本 `C:\Users\he\.config\alma\scratch\UniXNU-elish-hil-trust-wsl`（提交 `9cfa0c46b98c161d1463cb2ee032527666c4f76c`）中，分别以 `scripts/elish-hil/run.py` 执行一次受控 R45 900 秒场次。两场都使用本报告上文固定配方生成、并由同批 Windows 原生静态库签名的整机镜像：控制组 `win73trustctl02` / `gfx-win73-trust-ctl-01`（镜像 SHA-256 `26fcff567a0abf52eb4a984e23862fe6cfeec1cf8c4063537647f7b41fea6b18`），实验组 `win73truspexp01` / `gfx-win73-trust-exp-01`（镜像 SHA-256 `9986e0488f82222dfa11a6c348c92aa7e2aaeb76db014a63fdd04e847b694bdb`）。首次尝试 `win73trustctl01` 在 `tier_2` `pre_review` 因缺少 `PROJECT_DOC_LIBRARY_SCRIPTS` 阻塞，未启动设备、未生成运行产物；控制组改用新场次 `win73trustctl02`，不重用旧名。

两场均由 `win-hil` 入口临时 `fastboot boot` 带看门狗镜像，未执行 `fastboot flash`、未使用 `-nodog.img`、未写 D 盘。`run-meta.txt` 均为 `elapsed_sec=960`、`fastboot_back=True`；结束后 `fastboot devices` 唯一返回 `551038f4 fastboot`，`C:\hil-staging` 无本次暂存镜像，`hil.lock`、`hil-staging.lock`、`hil.owner.json` 均已释放。两场 `result.json` 均为 `state=captured`、`problems=[]`、`recovery=watchdog`，每个采集文件摘要均与回执复核一致。

原始串口与采集目录（C 盘忽略目录，不提交）：

- 控制 `win73trustctl02`：`.local/gfx-hil/win73trustctl02/`（Windows `C:\hil-runs\win73trustctl02\169dfd48087f4da9b46f2b3988c0d57f\`），`console.log` SHA-256 `24045e24ee4cbb0c241f1d1f01ebe20455821cb0df43ac36f7025a07d0a78cbb`，`result.json` `7c37800e1c477dc9244f1ba7847fc839dbf8cdea92c3d459d4db3edc2214fc54`，`door-window.json` `8985da49652899ecadf73da307d56a4e069956ba698c790ba7a225775d71fa0d`，`door-frames.json` `1ce15ec2ec117dcfd9e00e266d256c21d97b1bba1498c1e18919027917179b9a`，`metrics.json` `e540e5302f7000b0072c77117a1a6a9052426f0cd39642ecff14d24ea94de81d`。
- 实验 `win73truspexp01`：`.local/gfx-hil/win73truspexp01/`（Windows `C:\hil-runs\win73truspexp01\00fbabf409d443c4b84a229d3533a9fc\`），`console.log` SHA-256 `33176a5b4eaff3a5cd36b8d4bb021178b4000cc83239a3b886ef725b41cfc2bb`，`door-window.json` `76e35bb81f6a00c8cdc0912c85e5ce05b0466a78382cc2e3a927f956b5713c1a`，`door-frames.json` `7e716a247f89a5408c831f71bb7be576b5fe5f5b6724c6616c121497ac1e2099`，`metrics.json` `11c2385f4b45f1407d7a55104f5892de89ec51092e9356d95b252d2cad758904`。
- 两场追踪均由既有解码器 `.local/win-draw-work/trace73-01/target/debug/bangdream-trace`（SHA-256 `ab8929fc398cff36e93edef808916680382fec482e1b5ab7a8f2764562fedf30`）离线解码，原采集文件逐项摘要核验通过；派生 profile 与汇总保存在 C 盘忽略目录 `.local/win-draw-work/trace73-04/`：`win73trustctl02-profile.json`（7286 事件，SHA-256 `a6e16755ecf098d145800af70bae1d921ae445d5342ed6275372b6bdd62429c0`）、`win73truspexp01-profile.json`（7443 事件，SHA-256 `a3c409d9d2b4459e573ffccae129f406da489912789bf1c30f2665e0f03eb0d0`）、`trust-pair-summary.json`（SHA-256 `6ccc8553c2732f0cd98e2e27be2374b32f0f672df5795f165d31581b88a63b38`）。

### 整窗指标（同口径）

两场均确认原神 7.3.0（1277）、锁屏/桌面/开门画面识别通过；控制组 PID 366，实验组 PID 354。每场 21 张定时截图（控制 `077.png`–`117.png`，实验 `079.png`–`119.png`），均无重复、无动画中断，面板 120 Hz，实测画布 2560×1600、主场景 1638×1024、粒子 819×512 四倍采样保持 26 步不变。

| 指标 | 控制 offset `win73trustctl02` | 实验 unsafeoff `win73truspexp01` | 变化 |
|---|---:|---:|---:|
| 开门窗口 / 完成帧 | 301.472923 s / 7549 | 301.460644 s / 7783 | +234 帧 |
| 完成率 FPS | 25.027 | 25.803 | +0.776 |
| 1% Low / 0.1% Low FPS | 16.742 / 12.549 | 16.437 / 11.256 | -0.305 / -1.293 |
| 最长无完成帧间隔 | 100.037 ms | 138.989 ms | +38.952 ms |
| GPU 均值 | 31.460108 ms | 29.405418 ms | **-2.054690 ms** |
| GPU 中位 / P99 / 最大 | 31.459 / 32.466 / 34.008 ms | 29.406 / 30.355 / 32.135 ms | 均值下降 |
| 调度均值 | 13.630372 ms | 13.337901 ms | -0.292471 ms |
| 编码线程 CPU 均值（整窗，样本数） | 28.035040 ms/帧（74） | 27.698477 ms/帧（75） | **-0.336563 ms/帧** |
| host `indexed` 估算 | 17.097693 ms/帧 | 16.759526 ms/帧 | -0.338167 ms/帧 |
| 目标 60 FPS 慢帧 / 丢失刷新 | 7545 / 11453 | 7775 / 10702 | 仍远未达 60 FPS |

### 同温控档与限制

两条串口日志都采样到相同峰温 `TSENS1` 79.4°C，但温控档分布并不相同：控制组档 2/3/4 分别 644/5779/719 个间隔（无档 5），实验组档 3/4/5 分别 381/6732/418 个间隔。因此只能列出共同档 3 与档 4，且不可把整窗差值完全归因于单变量：

| 共同档 | 控制帧数 / FPS / GPU / 调度 | 实验帧数 / FPS / GPU / 调度 |
|---|---|---|
| 档 3 | 5779 / 25.023 / 31.451314 ms / 13.694742 ms | 381 / 26.028 / 29.327619 ms / 13.180165 ms |
| 档 4 | 719 / 24.862 / 31.572928 ms / 13.581065 ms | 6732 / 25.783 / 29.414661 ms / 13.400977 ms |

档 3 实验组只有 381 个帧间隔且没有完整 host 采样区间；档 4 控制组只有 2 个 host 区间、6 个编码线程样本，编码 CPU 档 4 为 28.723275 → 27.744272 ms/帧（-0.979 ms）但控制侧样本不足，不能作为稳定 CPU 收益证据。整窗编码 CPU 仅下降 0.34 ms/帧，低于 2 ms 止损线。温度范围：控制 `TSENS1` 74.4–79.4°C、`TSENS2` 64.3–67.4°C；实验 `TSENS1` 74.8–79.4°C、`TSENS2` 65.5–68.6°C。

### GPU 步骤预算与编码线程

剔除硬件计数器和 12 个绘制探针后，控制组完整帧 76 个、实验组 82 个：

| 指标（中位数） | 控制 | 实验 | 变化 |
|---|---:|---:|---:|
| 第 4 步 GPU | 4.4155 ms | 4.4510 ms | +0.0355 ms |
| 第 9 步 GPU | 8.5090 ms | 6.3675 ms | **-2.1415 ms** |
| 第 13 步 GPU | 5.6115 ms | 5.6550 ms | +0.0435 ms |
| 第 4+9+13 步合计 | 18.5205 ms | 16.4915 ms | -2.0290 ms |
| 扣除分箱后合计 | 17.5755 ms | 15.5590 ms | -2.0165 ms |
| 全步骤跨度 | 29.3935 ms | 27.3450 ms | -2.0485 ms |
| 扣除最慢一步后其余步骤与间隙 | 20.8160 ms | 21.0275 ms | +0.2115 ms |
| 步间间隙 / 其余步骤 | 1.7150 / 10.8145 ms | 1.7650 / 10.8725 ms | +0.0500 / +0.0580 ms |

GPU 总均值下降几乎全部来自第 9 步（`-2.14 ms`），第 4、13 步略升；扣除最慢一步后仍有 21.03 ms，单靠本候选无法把 GPU 拉回 16.667 ms 预算。主机方法（整窗估算 ms/帧）`state_and_other` 3.1677→3.1065、`make` 2.4580→2.2967、`end` 4.1571→4.3129、`indexed` 17.0977→16.7595、`draw` 1.8178→1.8843、`submit` 0.2584→0.2668；编码侧总收益仅 0.34 ms，远不足以缩短 25 ms 级队列墙。

### 安全、画质与止损结论

- 两场 `metrics.json` 的 `errors=[]`、`budget_violations=[]`；GPU `faults=0`、`smmu_fault_samples=0`、`vm_failures=0`、`restarts=0`、`stall_fence_max=0`、`fsr_values=[0]`；图形内存 `refused=0`；`door-state/new-reports.json` 均为 0 项。
- 两场 `door-confirm.py` 均识别锁屏、桌面和开门，21 张截图摘要均不同；截图几何、文字和 UI 一致，但两场整体色调由控制组暖色落日变为实验组冷色夜景（疑为标题画面昼夜光照随时间变化，两场实际时间相隔约 25 分钟），不能宣称逐像素一致，也未据此声称存在破图或渲染回归；后续严格画质验收必须做时间光照匹配。
- **止损：不采用 `unsafeoff`，不接入正式 `offset` 或默认启动配置。** 虽然 GPU 均值下降约 2.05 ms，但编码 CPU 仅下降 0.34 ms（低于 2 ms 阈值），1% / 0.1% Low 反而下降，GPU 29.41 ms 与编码 27.70 ms 仍远高于 16.667 ms 预算，且热档分布不一致、关沙箱会放宽越界保护。保留孤立实验模式与两组镜像仅用于证据追溯，不继续打磨该候选；`P0-UPSTREAM-GFX` 保持 `ready`，稳定 60 FPS 验收仍为 FAIL，下一项继续转向 ms 级主瓶颈（原神/着色器半精度路径与编码侧剩余热点），并按同口径离线证明后再决定是否上机。

## 复现与后续

受控复现（先确保 WSL `build` 与双仓预留读数满足规则；脚本持两仓只读锁并检查 12 GiB 峰值 + 6 GiB VHDX 余量）：

```bash
wsl.exe -d Ubuntu -u misaka --cd /mnt/c/Users/he/.config/alma/scratch/UniXNU-elish --exec bash -c '
set -eo pipefail
SCRIPT_DIR="$PWD/scripts"; source scripts/wsl/host.sh
export TMPDIR="$PWD/.local/win-draw-work"
export PYTHONPATH="/mnt/d/workspace/git_repo/UniXNU-elish/.local/python-wsl:$PYTHONPATH"
export GIT_OPTIONAL_LOCKS=0
python3.12 -B sprints/20261219/door-trusted/reserve.py verify
python3.12 -B sprints/20261219/door-trusted/arm64.py
python3.12 -B sprints/20261219/door-trusted/test-native.py -v
'
```

静态库、ARM64、合成 IR3、签名配对和两份整机镜像读回均已通过；`offset` 与 `unsafeoff` 的受控真机单变量对照也已完成，两场均自动回到 `18d1:d00d`。`unsafeoff` 因编码 CPU 收益不足、Low 帧变差与安全边界放宽而不采用，详见上文止损结论；`P0-UPSTREAM-GFX` 保持 `ready`，稳定 60 FPS 仍未达成，不将该节点标记完成。

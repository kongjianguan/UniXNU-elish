# 原神 7.3.0：slotmask 整库对照

起点 `00f6f1df60160798c308efbd8d1e362a24fae0be`，工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`。延续[实机归因和片段对照](../door-index-hil/REPORT.md)。目标仍为极高画质、相同分辨率与采样、连续运动 300 秒稳定 60 FPS。片段测试不是整库结果，更不能替代实机完成帧。节点 `P0-UPSTREAM-GFX` 保持 `ready`。

## 预留和输入复核

`bash scripts/build-debug-hil.sh --no-pull --dry-run` 返回 1，唯一阻塞项 `wsl_build`。实占 17358813518 字节，20 GiB 上限下剩余 4116022962 字节，不够 4 GiB 构建预留，缺口 178944334 字节（170.65 MiB）。没有已登记候选。`hil-pack`、`elish-cargo-ba78601ebcff239d`、`elish-replay-cache` 分别为 12710174345、2394763389、1089996825 字节，属于历史输入或增量缓存，不计为可回收。VHDX 实占 161749467136 字节，宿主卷可用 183526846464 字节。没有删除、挪动或压缩数据；不在 WSL 发起整库编译。

只读核对 `elish-metal-eca43ba46477c8f7` 种子和 `elish-rust-3f789dc633b279cc/delta`，按编译清单逐项核准 6073 份文件、150314213 字节。`probe/Cargo.lock` SHA-256 `d1ba13b13dcd1d958a143ca572ec4ebebf8bc0c63fa7fe8b9757c4aff168517d`，35 个外部包在本机缓存中的摘要全部相符。Windows 原生已安装 MSVC、Windows SDK，但缺同版 Rust 1.100.0 和 iOS 标准库。可行路线是新建独立的 Windows 原生工具链和构建，在 C 盘仓库内核算两仓总量与完整峰值，WSL 仅作只读来源，不转移既有构建目录，也不将 WSL 的预留判断改为通过。

## Windows 原生编译链

[reserve.py](reserve.py) 以两个仓库的 `elish_disk.py` 只读描述符持有非阻塞独占锁，在启动 Windows 原生 Python 前重新测量两仓、WSL、VHDX、宿主和虚拟卷。C 盘按 12 GiB 峰值预留并额外保留 6 GiB 余量，前后核实 WSL `build` 字节数不变。本次工具链准备前后仓库合计 19017902080 → 19928378368 字节。Windows `rustc` 和 `cargo` 均为 1.100.0，编译器提交 `0ef1bc386059596dada8fb65b50425aab2ea637a`。只在 `.local/win-draw-work/sm01/` 内安装，不改全局默认。发行清单 SHA-256 `71fa0227b8964b88a5e1db8f38a543a85f9d1399835f797cf54eff8bc150a1d9`，四个发行包逐项核对，展开目录的 `toolchain.json` SHA-256 `086649dd54dfbd907a2c203488765773889c56c3519b518a7b92a3aa82373e62`。

以下大文件均相对上述目录，不入 Git。三个发行包由 `static.rust-lang.org/dist/2026-11-12/` 同名文件及本机 Rust 发行清单重取；其余由已验证的相应本地压缩包恢复，`cargo` 包名为 `cargo-1.100.0-x86_64-pc-windows-msvc.tar.xz`。

| 路径 | 字节 | 用途与副本 |
|---|---:|---|
| `rustc-1.100.0-x86_64-pc-windows-msvc.tar.xz` | 77945164 | 编译器，已展开 |
| `rust-std-1.100.0-x86_64-pc-windows-msvc.tar.xz` | 23418404 | 主机标准库，已展开 |
| `rust-std-1.100.0-aarch64-apple-ios.tar.xz` | 29441224 | iOS 标准库，已展开 |
| `toolchain/bin/cargo.exe` | 27367424 | 构建器，cargo 包 |
| `toolchain/bin/rustc_driver-7e26db7803845d2b.dll` | 210539008 | 编译器驱动，rustc 包 |
| `toolchain/bin/rustc_driver-7e26db7803845d2b.pdb` | 45338624 | 调试符号，rustc 包 |
| `toolchain/lib/rustlib/aarch64-apple-ios/lib/libcore-cb424f4f92cd5ca1.rmeta` | 67805828 | 目标元数据，iOS 标准库包 |
| `toolchain/lib/rustlib/x86_64-pc-windows-msvc/bin/rust-lld.exe` | 122674176 | 链接器，rustc 包 |
| `toolchain/lib/rustlib/x86_64-pc-windows-msvc/lib/libcore-4577d92718737b2b.rmeta` | 68796365 | 主机元数据，主机标准库包 |

## 输入落盘

`reserve.py sm01 inputs` 完成。供体 `sources.json` SHA-256 `78aa849ffd5d85f5b24d3f8a9efbc0120306112081216b976069efb999838dd3`，本机重新格式化的 `baseline.json` 为 `a3762c254f829af915dbb84e2f0be56978483b252430431d6d09c28cf201450a`。实际写入 C 盘并读回 `src/` 全部 6073 项、`vendor/` 全部 35 包，未新增单个超过 20 MB 的文件。两仓合计 19928378368 → 20133614592 字节，WSL `build` 前后均为 17358813518 字节。对照和候选均从这里出发，不改供体、旧库或旧的放行规则。

## 对照整库

`reserve.py sm01 offset` 在 Windows 原生重新编译 `probe/Cargo.toml` 的 `staticlib`，使用固定依赖、`--release --frozen --target aarch64-apple-ios`、ThinLTO、8 个代码生成单元、无调试符号、iOS 17.0。Cargo 耗时 4 分 11 秒；两个未调用的断言函数和清单中 `sha2` 未直接使用产生警告。两仓合计 20133626880 → 20887894016 字节。`offset/result.json` SHA-256 `131437168c6f016a6658d91ecc19b1f02392fd1d7584e6a72fad6da76b496872`。归档 SHA-256 `b252bc7ef0c76834649c6fa2d50b91dc32d52df0665f0031adddd2154687427b`，523 个 ARM64 成员，202 个 `_nmb_` 全局定义，保留 `_nmb_turn_plane_region` 引用。`draw_rebound` 的 30736 字节、384 处重定位与原先 7300 条非重定位指令相符，`+0x177c` 至 `+0x17ac` 仍逐项比较三字段，`+0x17b0` 检查 64 项上限。

大件清单以 `.local/win-draw-work/sm01/o/aarch64-apple-ios/release/` 为基准。两条 `.a` 路径为同组 Cargo 成品和构建输出，不视为独立备份。其余为各依赖的编译库及元数据，无另存副本。全表不入 Git，按本报告工具、输入和模式重编。

| 相对路径 | 字节 |
|---|---:|
| `libadreno_metal_bridge.a` | 76615176 |
| `build/adreno-metal-bridge/9f643a7a8f0f2565/out/libadreno_metal_bridge-9f643a7a8f0f2565.a` | 76615176 |
| `build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rlib` | 68057144 |
| `build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rmeta` | 66650612 |
| `build/metal2vulkan/9e072c06fc221b9f/out/libmetal2vulkan-9e072c06fc221b9f.rlib` | 149545648 |
| `build/metal2vulkan/9e072c06fc221b9f/out/libmetal2vulkan-9e072c06fc221b9f.rmeta` | 72631277 |
| `build/metal2vulkan-air/9e324eed9aba64b5/out/libmetal2vulkan_air-9e324eed9aba64b5.rlib` | 27506512 |
| `build/metal2vulkan-runtime/706702ad63f843b0/out/libmetal2vulkan_runtime-706702ad63f843b0.rlib` | 138989128 |
| `build/metal2vulkan-runtime/706702ad63f843b0/out/libmetal2vulkan_runtime-706702ad63f843b0.rmeta` | 32081227 |

## 候选整库与等价性

`reserve.py sm01 slotmask` 完成，Cargo 4 分 10 秒，警告同对照。两仓 20887894016 → 21804868608 字节，WSL `build` 仍为 17358813518。`slotmask/result.json` SHA-256 `f46ec79689f82c1f35681a4cf084a83b6df9ba0a0baac46a01fe011f7c2168c4`。归档 `6d516571f2298439c4b6bf8c50b0d0312b1ab54a24853fee8645bc07e328d585`。`reserve.py sm01 verify` 独立重读通过；两个归档各 523 个 ARM64 成员，202 个 `_nmb_` 导出名集合摘要同为 `354a7b55be047302b03b3bf450249543e207bfca91286351d1caf2934e3a435d`。编译清单在共同的 17 个补丁之后只增加 `translator-slotmask.patch`，6073 项源码仅 `rebound.rs` 改变。不同源目录、构建 ID 与 ThinLTO 会改变代码布局，不能把归档缩小 43912 字节当成执行收益。

[arm64.py](arm64.py) 对每个成员检查 Mach-O 目标，按符号边界反汇编整个函数。`draw_rebound` 为 30736 → 30672 字节，7684 → 7668 条指令，384 → 379 处重定位，静态 `bl/blr` 320 → 315。`draw_resident` 两者均为 90548 字节、22637 条指令、1056 处重定位、931 个调用点。候选在 `+0x18c4` 比较 15×16 字节，达到 16 项才清零两组 128 位寄存器宽度的存储；`+0x1910/1924/194c` 短表或越界回退 `+0x197c`，`+0x1954/195c` 移位查重，`+0x1964` 检查 64 项容量后再写位图。重复项和扫描命中均到 `+0x19f8` 处理偏移。非重定位条数与静态调用点不代表每帧执行次数。

复跑前轮真实片段差分 `.local/win-draw-work/slotmask-1z4ekwix/`，21171 组全部等价，主机程序和 iOS 对象摘要与前轮相同。WSL x86_64 单次轮均值的中位数（ns，对照 → 候选）：8 项 24.190 → 28.491，15 项 52.348 → 56.611，16 项 54.439 → 45.563，32 项 140.876 → 71.615，64 项 613.861 → 108.900，64 次重复 73.410 → 78.352，四阶段各 16 项 534.653 → 139.378。短表和重复输入仍有回退成本；此为片段而非整库执行计时。真实变更长度分布不明，不据此外推游戏帧率。

以下大件相对 `.local/win-draw-work/sm01/s/aarch64-apple-ios/release/`，用途、副本、保护和重建方式同对照表，模式改为 `slotmask`。

| 相对路径 | 字节 |
|---|---:|
| `libadreno_metal_bridge.a` | 76571264 |
| `build/adreno-metal-bridge/49fa99caacd89a3d/out/libadreno_metal_bridge-49fa99caacd89a3d.a` | 76571264 |
| `build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rlib` | 68057144 |
| `build/ash/2f351c98fe63a060/out/libash-2f351c98fe63a060.rmeta` | 66650612 |
| `build/metal2vulkan/5c3dd5a04c17a1d8/out/libmetal2vulkan-5c3dd5a04c17a1d8.rlib` | 149553336 |
| `build/metal2vulkan/5c3dd5a04c17a1d8/out/libmetal2vulkan-5c3dd5a04c17a1d8.rmeta` | 72638597 |
| `build/metal2vulkan-air/3a54ef1981485403/out/libmetal2vulkan_air-3a54ef1981485403.rlib` | 27512272 |
| `build/metal2vulkan-runtime/9e67d2a2366dec67/out/libmetal2vulkan_runtime-9e67d2a2366dec67.rlib` | 138784328 |
| `build/metal2vulkan-runtime/9e67d2a2366dec67/out/libmetal2vulkan_runtime-9e67d2a2366dec67.rmeta` | 32090691 |

## 连接检查

首次 offset 链接被 `missing render symbol` 拦截，未签名。`render-hot.order` 锁定旧 Rust crate 标识 `Cs7FVnaARXApz_`；实际从两份完整库的符号表逐项查出 `Cs16nPVvFtp0B_` 和 `CsXudDXxGzS0_`。仅在新的 `--slotmask-pair` 路径按固定回执替换标识，顺序表本身按 SHA-256 校验，仍要求八个完整符号各唯一且对应实际函数边界。不向链接器传排序参数，不更改旧档案校验。

控制组按完整名复核 8/8，`rcodesign` 签名及代码页、资源、所有者签名和离线包读回通过。`win-mask-offset-01/build.json` 为 `cedd94c768e3e8c418b60937354c00e98acdd8240076a8d260c2074a637d269c`，Metal CDHash `671c81f05a0e926fee17303d816803f1f6c371da`，包 SHA-256 `88b2affc00b44fe77203e9ed5e9633d1e522dc6144d2afd14d5b319d1ebb2145`。新增大件 `.local/gfx-work/yuanshen/win-mask-offset-01/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 32017680 字节，签名对照，副本在同标签 `offline-package/payload.tar.gz`，用对应静态库、固定前端、SDK 与签名工具重建，不入 Git。

`test-native.py` 五项通过，包括错误库、额外源码变动、补丁顺序、路径逸出和九处机器码变异。历史 `profile-cost.py` 输出 `0a25b92de8b44213cd261c67b360dd497d937c03b54d878c966ff817eec924ad`，与上一轮完全一致。历史扫描循环仅有 2 和 3 个 PC 样本，旧设备成绩不是新对照。

候选 `win-mask-slotmask-01/build.json` 为 `28cf1f06f5b6b4f17ce1ccf5cbf5f945ac1d8b586a9b7b85addb2f57f12286b4`，Metal CDHash `3555003b62e28d0fc0ffa5bd3dae3628e23165bc`，包 SHA-256 `9fdd49a366ab77e27c3154c31bc330dccd5d6792070fb309093ab99f956dec82`。新增大件 `.local/gfx-work/yuanshen/win-mask-slotmask-01/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 32031136 字节，签名候选，副本在同标签 `offline-package/payload.tar.gz`，按候选配方重建，不入 Git。虽然归档变小，签名二进制反而大 13456 字节。八个链接后函数中 `draw_rebound` 缩短 64 字节、`settle_draw` 缩短 320 字节，其余六项大小相同。两套 GPU 缓存标识跟随不同 Rust 构建键，不能预设缓存热度相同。

## 复验入口

工作区使用[本机 WSL 环境](../door-image/REPORT.md)，脚本以 C 盘仓库为根，使用 `TMPDIR="$PWD/.local/win-draw-work"`。`sm01` 是本次留存输入与两份完整库。已有回执的阶段只复验；新签名不得覆盖旧目录。签名仅在首次构建时调用，`--key` 传本机受保护路径，不打印内容；重签改变回执后必须重新绑定，不复用原镜像放行记录。

```bash
here=sprints/20261218/door-slotmask
python3.12 -B "$here/reserve.py" sm01 tools
python3.12 -B "$here/reserve.py" sm01 inputs
python3.12 -B "$here/reserve.py" sm01 offset
python3.12 -B "$here/reserve.py" sm01 slotmask
python3.12 -B "$here/reserve.py" sm01 verify
python3.12 -B "$here/arm64.py"
python3.12 -B "$here/test-native.py"
python3.12 -B sprints/20261218/door-index-hil/slotmask.py
python3.12 -B "$here/pair.py" --build offset --key "$owner_key"
python3.12 -B "$here/pair.py" --build slotmask --key "$owner_key"
python3.12 -B "$here/pair.py"
python3.12 -B scripts/wsl/door_image.py --check --experiment slotmask
```

## 整机预演

双签名包单独复验与配对验证通过。`door_image.py --check --experiment slotmask` 核实 135 项服务、原六个 FAT 文件、看门狗和两组信任模块；未暂存输入 0 字节。仅附加包和信任缓存变化，包内仅主程序、GPU 描述和资源签名改变。两份内存镜像各 199303168 字节，`fsck.fat -n` 通过。预演 SHA-256 分别为 `4bb86d2cc4a96f23dc77c664870cc5fabef3f313f75208e4d865b06eeef8f318`、`6efbb118c1b39334a0ec473596d88f7411603c5a65842aaf58913e16a5c4de82`。双锁下两仓合计 21942199296 字节。

镜像测试 7 项通过。首次 Windows 回归遇签包占用磁盘锁，7 项被正常拒绝，未抢锁。签包完成后串行复跑 Windows 14 项、采集 7 项全部通过。DAG 50 节点同步、文档检查通过。`autonomous-loop.py --dry-run` 选择 `P0-UPSTREAM-GFX`；`win-device` 核实唯一 `551038f4 elish 18d1:d00d`。本阶段不代表真机通过。

# CACHE-PACK 离线核查

## cache03 同源复建 PASS

提交 `168de5f128cb72367f1228240ce7daef9d9eb147`。`gfx-cache03a` 和 `gfx-cache03b` 分别在独立目录完成 297 项检查。两轮复用 `perf-k46` 内核、10.1.3 构建 32 的应用包、Rust 桥接库及 Turnip 驱动。整包 SHA-256 均为 `0b2b5ebe943628b44c6d731ea44c100a36bbaaff2401f27802d0c06b8006f50f`。

### 判据与实测

- **同源与隔离**　会话提交覆盖两轮构建时段，输出目录和镜像各自独立。只统一清单中的输出标签，251 项输入摘要一致，108 个受控输入逐一匹配提交。过期依赖 0 项。
- **缓存复用**　构建前后的 Rust 和 Turnip 缓存身份相同，实际产物摘要与两轮清单一致，编译日志均未触发两项重编。每轮同时命中两项记作一次，连续命中 2 次。四类历史失效的判据和证据见下表。
- **实物比对**　两份镜像逐字节一致。独立解包比较 6 个 FAT 文件、9 个文件及目录属性、102 个附加文件的内容和权限、14 个 Mach-O 的 77 个段及其保护属性，差异 0 项。核验日志中的 `reference_changes` 记录相对 `gfx-scene48` 的历史变化，本次同源比对使用 `differences` 和 `container`。
- **磁盘预留**　两次本机打包各检查 1152 MiB，复算上游 `perf-k46` 的 Mac 512 MiB、WSL 4 GiB 和 VHDX 6 GiB 预留，合计 5 项全部通过。保护清单从 178664 个路径增至 178707 个，原有路径删除 0 项。66 个缓存文件全部受保护且身份一致，清理历史未变化。
- **异常拒绝**　真实目录的来源类型错误、旧 Rust 配方与旧 Turnip 依赖分别触发 `guard` 退出码 2。

### 确定性检查

`tools/adrenoprobed/hil_payload.py` 的 `seal()` 沿用基准 FAT 的修改和访问时间。`drivers/AdrenoMetal/bridge/metal_bundle.py` 的 `build()` 为 Apple Clang 添加 `-fno-objc-msgsend-selector-stubs`。使用 `llvm-objdump` 的 `--dyld-info` 与 `--section-headers` 复查两份 Metal 文件，每份只有一个 `_objc_msgSend` GOT 槽，`__objc_stubs` 数量均为 0。文件 SHA-256 均为 `6a9473163bba00eaa9d2c20ff17248c5ee590c68bcccb487218045a53cfa6e75`。

会话报告、逐项核验日志和七项指标分别见 [REPORT.md](../live-release-gate-cache03/REPORT.md)、[cache03.log](../live-release-gate-cache03/cache03.log) 和 [cache03.json](../live-release-gate-cache03/cache03.json)。

## cache01 待查

`gfx-cache01a` 和 `gfx-cache01b` 各完成 297 项打包检查。会话提交为 `3516d0cb359721cedb207d78de08dc8c58a6c32e`，使用 `perf-k46` 和 10.1.3 构建 32。两轮 251 个输入只统一了输出目录标签。108 个受控路径中有 107 个匹配提交。`scripts/elish_disk.py` 的提交摘要为 `80c4f3d40ab707f79ae91f00ce1005669d2b9be18558e75ce75ea62e52253e45`，打包与 `perf-k46/inputs.sha256` 记录为 `78c470042aee22c211f3460c272fa95d29aae1c2f71b447d50ac739e466c0197`。本会话缺少完全同源的构建证明。

两份实物的 6 个 FAT 文件、目录属性、102 个附加文件及权限、14 个 Mach-O 的 77 个段逐项一致。整包有 23 个字节不同。文件偏移从零开始计算。

| 位置 | 字节数 | 复核结果 |
| --- | --- | --- |
| 576 至 595 | 19 | `mkbootimg.py` 的 `update_sha` 重新计算两份启动头标识，均与原包一致 |
| 2959542、2961526、2961718、2961910 | 4 | `unixnu.toml`、内核、信任缓存和附加包的 FAT 写入时间由 17:09:26 变为 17:11:20 |

`gfx-scene48` 与两次打包的 `NativeAdrenoMetal` 在 `__TEXT`、`__LINKEDIT` 两段存在差异，附加包与信任缓存摘要也变化。此项仅作历史参照。逐项摘要、镜像偏移、日志摘要和输入差异见 [cache01-review.json](cache01-review.json)。

## 四类缓存失效

计划给出数量。这里按真实打包组件和输入职责选择四类。逐轮复核旧、新输入和产物摘要，确认新回执在编译时段创建，核对编译日志、打包清单和另一组件的复用记录。历史原始日志位于 `.local/gfx-work/`，对应清单位于 `.local/images/`。

| 类别 | 构建标签 | 发生变化的缓存输入 | 重建证据 |
| --- | --- | --- | --- |
| Turnip 显示平面处理 | gfx-perf22 至 gfx-perf23 | `turnip-turn-plane.patch` | `gfx-perf23.build.log` 第 1256 行链接驱动 |
| Rust 旋转转换 | gfx-perf23 至 gfx-perf24 | `translator-turn-plane.patch` | `gfx-perf24.build.log` 第 83 行编译桥接库 |
| Rust 资源分配 | gfx-perf32 至 gfx-perf33 | `translator-elish-resources.patch` | `gfx-perf33.build.log` 第 83 行编译桥接库 |
| Rust 配方增加显示补丁 | gfx-scene47 至 gfx-scene48 | `rust_bridge.py` 和 `translator-display-pass.patch` | `gfx-scene48.build.log` 第 83 行编译桥接库 |

第四类同时改变配方和补丁集合。历史记录中没有独立改变编译器版本的样本。缓存复用范围为 Rust 桥接库和 Turnip 驱动，前端、服务、签名及镜像仍按各自配方重新生成。

## 复算入口

从仓库根目录执行。`review` 仅复算历史差异。`guard` 校验缓存归属、固定输入、实际产物和当前工具链，失败返回 2。`snapshot` 在打包前校验会话与当前提交，保存保护目录及缓存文件身份。`verify` 检查同一会话的两轮原始日志、清单、配方、实际提交、缓存、保护目录和镜像。审核工具只读访问打包产物，新增快照与复算结果保存在 `.local/gfx-work/cache-pack/`。

```sh
.local/dag-bangdream/turnip-build/venv/bin/python -B scripts/elish-cache-pack.py review --session sprints/20261215/live-release-gate-cache01 --commit 3516d0c
.local/dag-bangdream/turnip-build/venv/bin/python -B scripts/elish-cache-pack.py guard
```

`guard` 对真实 Turnip 目录误作 Rust 输入、旧 Rust 配方和旧 Turnip 依赖分别返回 2。打包前使用 `snapshot` 的退出码控制调度。保护检查覆盖本机镜像、图形缓存、供体、IPA、应用与服务依赖目录，按前后文件清单、缓存文件身份和清理历史核实。远端内核使用 `perf-k46` 留存的 Mac、WSL、VHDX 预留记录、24 个输入、XNU 与显示驱动回执。此次核查范围为本机独立打包。

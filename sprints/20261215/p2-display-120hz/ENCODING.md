# UI48 Metal 编码路径优化与验证

阶段状态为补丁与组件已独立编译，尚未合入完整镜像，也没有候选镜像的真机数据。以下收益尚未实测。

## 改动范围

受控补丁为 `drivers/AdrenoMetal/bridge/metal-encoding.patch`，摘要为 `158f1df3c7a50a6d77509ed4c12a397fba9e080373cb441fc1a9ea575b837f01`，按生产补丁链处理后的四个源码文件生成。

第一项改动复用 Rust 管线绑定后的颜色路由缓存。生产源文件为 `.local/elish-display/mac-night-cache/run32-bridge-work/translator/crates/metal2vulkan-runtime/src/` 下的 `pipeline/render.rs`、`render.rs` 和 `render/draw_shape.rs`。`Program.routed` 继续只保留最近一组 `PassColors`，原缓存值现在同时保存 `Arc<Routing>` 与 `Arc<RoutedColors>`。`zeroed` 与 `dropped` 只依赖不可变的管线描述、路由结果和附件像素格式，命中同一附件格式时一起复用。`render.rs` 绑定管线以及 `draw_shape.rs` 绑定路径均读取同一缓存。附件格式变化仍重算，缓存条目数量没有增加。每个管线程序增加一个 `RoutedColors` 持有项，未新增无界历史。

第二项改动减少 Metal 前端调用线程和延迟编码闭包之间的复制。生产源为 `NativeBridgeMetalFrontend.mm`，所处补丁链为 drawable-store、frame-profile、metal-turn-plane、metal-game-metrics、metal-app-frames、metal-layer-light、metal-display-pass。`setBytes:`、`setViewports:count:` 和 `setScissorRects:count:` 先在调用线程完成输入复制，再把已构造的 `std::vector` 移入 `encodeLater` 闭包，去掉按值捕获产生的第二次复制。附件检查只读取一次 `a.texture`，颜色清空值只读取一次 `MTLClearColor`。编码顺序、延迟执行分支、清空、存储和同步行为保持原有路径。

补丁不改变同步、清空、写回、画质或输出格式。它减少 CPU 编码与提交路径开销，无法单独消除 GPU 执行阶段或同步等待。

## 独立编译核验

编译在 `.local/gfx-work/p2-display/` 的独立副本中执行。`scripts/elish_disk.py` 预检在持有共享配额锁时通过，Mac 配额为 `OK`，预留峰值为 1792 MiB，最终保留的隔离产物约 114 MiB。未修改生产构建缓存。

Rust bridge 使用生产补丁链加独立补丁，执行 `cargo +stable build --release --frozen --target aarch64-apple-ios`，thin LTO 与生产设置一致。编译在 1 分 46 秒完成，归档摘要为 `39e281ff1445e3a03513e8993666a825085744ba3993a1dd8f8a5c26c44abe15`，组件标识为 `175c0f8b1d8f5f399b4e6d458b03afc3faa8529386c5a450cb296ae828b1ff8c`。符号检查保留了 `_nmb_turn_plane_region`。

Metal 前端以 drawable-store 配置、生产补丁链和相同 Turnip 组件独立编译，使用 `-std=c++17`、`-Wall -Wextra -Werror`、`-O2`。产出 `NativeAdrenoMetal` 摘要为 `acce4e81213c4bc5f9495ab69f903db5f7dac0645d63b77c63beb01a3f4cc3a2`，`NativeBridgeMetalFrontend.mm` 编译输入摘要为 `da5463345ee19c82a698b3a570e128c1c2921321c9412b4b0af802dedb7864d8`，Turnip 摘要保持 `46a4c964182767df9394795d2462b0d7df972895969d024858217bb14b1454db`。`codesign --verify --strict` 通过。编译日志、配额回执和完整构建收据位于 `.local/gfx-work/p2-display/encoding-compile.json`，源码摘要见 `.local/gfx-work/p2-display/checked.json`。

## 与 UI48 基线同口径复算

`encoding_recalc.py` 从真实 `ui48-p2-portrait` 与 `ui48-p2-landscape` 重算了运动 DPU 间隔和 Metal 命令阶段。结果保存为 `encoding_baseline.json`。竖屏按首次额外触控前的 129 次离开、128 次返回手势计算，横屏按各 148 次计算。运动 DPU 均值与 `summary.json` 一致。

竖屏离开首页的 Metal 编码均值为 1368.847 µs，提交调用均值为 407.009 µs，完整命令关联 4801/4804。竖屏返回首页分别为 1172.334 µs、401.287 µs，关联 5406/5406。横屏离开首页分别为 1170.816 µs、412.055 µs，关联 5459/5459。横屏返回首页分别为 977.113 µs、392.363 µs，关联 6516/6517。编码均值取完整落在对应手指运动区间内、可唯一关联到提交与绘制批次的整屏命令。

UI48 基线的运动间隔仍超过 P2 要求，横屏离开首页 DPU 均值 14310.19 µs、准时率 40.56%、错过刷新比例 41.77%、P99 41650.16 µs。该基线仅用于候选镜像的同条件比较，不能据此声称优化收益。

## 主会话接入顺序

本补丁同时包含 Rust 与前端文件，构建树分别只包含其中一类文件，接入时按组件筛选文件。

在 `drivers/AdrenoMetal/bridge/rust_bridge.py` 的补丁列表加入 `here / 'metal-encoding.patch'`。`compile_rust` 调用 `git apply` 时加入 `--include=translator/**`，使该补丁只应用三个 Rust 文件。现有 Rust 补丁链保持不变。

在 `drivers/AdrenoMetal/bridge/build-display.py` 的 `build_metal` 中，把 `here / 'metal-encoding.patch'` 追加到 `patches` 末尾，使它在 drawable-store、frame-profile、metal-turn-plane、metal-game-metrics、metal-app-frames、metal-layer-light、metal-display-pass 以及可选键盘诊断补丁之后应用。

在 `drivers/AdrenoMetal/bridge/metal_bundle.py` 的 `extra_patches` 循环中，对 `metal-encoding.patch` 使用 `git apply --directory=<work.relative_to(root)> --include=NativeBridgeMetalFrontend.mm`，其余补丁继续使用现有 `patch -f -p1 -F0` 调用。该筛选方式已在临时源码树中以真实补丁校验通过。也可将同一筛选应用于全部前端额外补丁，但需由主会话重新验证完整构建。

集成构建后核对镜像清单的 `metal.inputs` 含 `drivers/AdrenoMetal/bridge/metal-encoding.patch` 且摘要为 `158f1df3c7a50a6d77509ed4c12a397fba9e080373cb441fc1a9ea575b837f01`，前端源摘要为 `da5463345ee19c82a698b3a570e128c1c2921321c9412b4b0af802dedb7864d8`，运行时组件标识为 `175c0f8b1d8f5f399b4e6d458b03afc3faa8529386c5a450cb296ae828b1ff8c`。

## 真机任务与复算入口

桌面同条件 A/B 继续使用已有的 `capture.py`，入口为 `exercise(request, directory, run)`。主会话在候选镜像上分别运行名称以 `-p2-portrait`、`-p2-landscape` 结尾的任务，例如 `ui49-enc-p2-portrait`、`ui49-enc-p2-landscape`；`.local/gfx-work/run-input.py` 现有分发已覆盖这两个后缀。

```sh
.local/elish-display/.pixvenv/bin/python -B sprints/20261215/p2-display-120hz/measure.py --summary ui49-enc-p2-portrait ui49-enc-p2-landscape
.local/elish-display/.pixvenv/bin/python -B sprints/20261215/p2-display-120hz/encoding_recalc.py --candidate ui49-enc-p2-portrait ui49-enc-p2-landscape
```

第二条命令按方向把候选截取到与 UI48 相同的手势数量，写出 `encoding_comparison.json`，并核对候选镜像清单中的补丁摘要、120 Hz、方向、返回 fastboot、录制完整和 GPU 故障计数。当前没有候选数据，尚不能得出收益。

共享游戏路径使用新增的 `encoding.py`，入口同样为 `exercise(request, directory, run)`。主会话在 `.local/gfx-work/run-input.py` 的分发中加入以下分支，然后在现有 `gfx-scene48` 上运行基线任务 `ui49-base-enc-game`，在候选镜像上运行 `ui49-enc-game`。

```python
if name.endswith('-enc-game'):
    import runpy
    runpy.run_path('sprints/20261215/p2-display-120hz/encoding.py')['exercise'](request, directory, run)
    return
```

`encoding.py` 通过 `ls-info` 定位游戏数据目录，启动 `com.bilibili.star`，等待 30 秒后在游戏前台采集 60 秒，每 10 秒记录一次前台样本，结束时停止性能应用录制、导出 `.elishperf` 并取回 `elish-game.trace`。脚本不自行编译、不启动镜像、不连接设备，只调用传入的 `request` 与 `run`。两次真机采集完成后执行：

```sh
.local/elish-display/.pixvenv/bin/python -B sprints/20261215/p2-display-120hz/encoding_game_recalc.py --baseline ui49-base-enc-game --candidate ui49-enc-game
```

结果写入 `encoding_game_comparison.json`，复核录制完整性以及窗口内游戏前台、PID、方向和 120 Hz 条件，比较同一游戏版本下的命令编码、提交调用、GPU 绘制与应用的帧率样本，并核对候选补丁身份。游戏跟踪、候选桌面采集与最终收益判定仍待主会话真机执行。

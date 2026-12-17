# 转译器升级实作状态

- 工作区 `HEAD`：`183a6c10`。上游目标：`steelbrain/metal2vulkan@13d88d6e636b3b8052906604d8ec29a11eb212ec`，旧语义版本 `2142` 迁移到目标 `2469`，差异位于 `crates/metal2vulkan/src/cache/mod.rs` 的 `SEMANTICS_VERSION`。
- 目标源码基线位于 `.local/upstream/translator/work/translator`，源码树 SHA-256 为 `147158b1314fbb80c7aafb59c926dfffeb8b2582`。旧桥接源码位于 `.local/upstream/translator/work/bridge/`，`NativeMetalBridge.rs`、`NativeMetalObjects.rs` 与 `NativeMetalPurge.rs` 共 4867 行。
- 上一轮已完成目标 `metal2vulkan` 与 `metal2vulkan-runtime` 的 `aarch64-apple-ios` release 基线编译，产物在 `.local/upstream/translator/target/base/aarch64-apple-ios/release/`。桥接编译目标目录为 `.local/upstream/translator/target/bridge`。本轮遵守禁编译约束，没有启动新的编译。
- 规范补丁通过 `Instance::with_drivers(Some(Path::new(loader)), &[], &[])` 加载 Turnip，不需要修改 `instance.rs`。Turnip 导出 `vkGetInstanceProcAddr`，调试产物包含 `VK_KHR_surface`、`VK_KHR_swapchain`、`VK_KHR_portability_enumeration`、`VK_KHR_portability_subset`、`VK_LUNARG_direct_driver_loading` 和 `VK_EXT_external_memory_host`。
- 已保存旧版到目标的 72 项输入差异清单 `.local/upstream/translator/evidence/inputs.json`，并由 `source-manifest.json` 逐项分类。旧桥接对目标运行时的宿主检查记录在 `.local/upstream/translator/evidence/bridge-check-target.log`，共 240 个错误条目，其中 223 个为接口或类型错误，17 个为缺失编译期环境变量。
- 目标公开接口已改为 `Instance::with_drivers`、`Device::new`、`Device::grant_indices` 与显式 `gpuResourceID`、`Device::take_block` 与显式块偏移构造缓冲、`TextureDescriptor::new`、重写后的命令提交和编码器接口，并移除了 `system_default_with`、旧缓存与策略选项、堆、二进制归档及旧诊断接口。
- 规范补丁 `translator-upgrade.patch` 包含 20 个文件：保留本地 `SEMANTICS_VERSION` 标记、大型动态常量表写入 blob、半精度宽松舍入、零控制点补丁反射、iOS `A8_UNORM` 查询跳过、A650 `storageBuffer8BitAccess` 可选化，并补回 `air/src/canon/mod.rs` 的 entry 预裁剪与 `const_loads`/SCCP 固定点循环。`git apply --check --cached` 已对 `bc99f21` 索引通过；补丁尚未在本轮编译。
- 上一轮编译日志位于 `.local/upstream/translator/evidence/translator-check.log` 与 `runtime-check.log`，对应 `evidence/translator-adapt.patch` 的 19 个共同文件以及当时试验性的 `instance.rs` 分支，不包含本轮新增的 `air canon` 修改。
- 尚未完成：旧桥接层按显式资源块、显式索引、新 `TextureDescriptor` 和新提交流程重写，仍有 240 个编译错误条目。目标删除设备身份驱动的策略层、宿主页写入策略、旧旋转与显示补丁依赖，以及大多数旧内存配额和诊断模块。真实 AIR 输入位于 `.local/elish-display/mac-night-cache/run43-bridge-work/build/adreno-metal-bridge/`，包含 `runtime_examples.air`、`scanout_convert.air` 与 `function_constant.air`；裸 `cargo check` 还需要构建脚本设置 `NMB_RUNTIME_ID` 或提供同等环境变量。
- 统一检查命令：`.local/upstream/translator/tools/locked.py 1152 -- ...`，设置 `CARGO_HOME=.local/upstream/translator/cargo-home`，使用离线与 `--locked`，目标目录 `.local/upstream/translator/target/bridge`。
- 完整接手映射、接口替换、未移植项目和真实验证阻碍见 `HANDOFF.md`。
- 本轮规范补丁与来源清单仅位于 `sprints/20261215/upstream-translator/`；临时计算文件仅位于 `.local/gfx-work/translator-resume/` 并在完成后清理。未修改现有缓存、其他目录、Git 状态或设备。

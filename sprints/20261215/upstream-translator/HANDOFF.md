# 转译器 2142→2469 接手记录

## 版本核对

- 工作区 Git `HEAD`：`183a6c10`。
- 上游仓库：`https://github.com/steelbrain/metal2vulkan`。
- 旧参考提交：`46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71`；参考归档 SHA-256 为 `d8be749ef8bef0bbb5e84b4da7162ff161391572a55a7fc5ba07c24579be94c2`。
- 目标上游提交：`13d88d6e636b3b8052906604d8ec29a11eb212ec`；目标归档 SHA-256 为 `e78717ec816bacbb653333baee81697a397ce55466a22d1fa40fce534affb326`。归档顶层目录名同样带有该目标 SHA。
- 可由 Git 直接核实的重放提交：`bc99f219eaf4f500a2d41a6c13f843405ac7c6f3`，提交说明为 `Upstream 13d88d6e636b3b8052906604d8ec29a11eb212ec`。该提交是输入归档的重放树，不等于上游原始 commit 对象。
- 目标源码树 SHA-256：`147158b1314fbb80c7aafb59c926dfffeb8b2582`。
- `2142→2469` 的实际差异是 `crates/metal2vulkan/src/cache/mod.rs` 中的 `SEMANTICS_VERSION`。本地缓存隔离高位标记设为 `0x8000_0000 | 2469`。

## 已保存的输入证据

- `.local/upstream/translator/evidence/inputs.json`：72 项本地变更，其中修改 67 项、新增 5 项；目标中仍有 30 项，已移除或重构 42 项。运行时变更 43 项中，只有 6 项路径仍在目标中，37 项已移除或重构。
- `.local/upstream/translator/evidence/local-translator.patch`：本地相对旧参考的转译器语义差异，共 742 行。
- `.local/upstream/translator/evidence/bridge-check-target.log`：当前桥接层针对目标运行时的真实检查日志，240 个错误条目，其中 223 个为接口或类型错误，17 个为缺失编译期环境变量。
- `.local/upstream/translator/evidence/translator-check.log`：目标转译器适配后的 `aarch64-apple-ios` release 检查日志。
- `.local/upstream/translator/evidence/runtime-check.log`：目标运行时适配后的 `aarch64-apple-ios` release 检查日志。
- `.local/upstream/translator/evidence/translator-adapt.patch`：上一轮目标工作树对 `bc99f21` 的适配记录，464 行，SHA-256 `a2347f78fac058d90001b6eea93b5f30caecc31a79b2c9424cb03c402bc40ee6`。
- `sprints/20261215/upstream-translator/translator-upgrade.patch`：本目录维护的规范升级补丁，504 行、25,025 字节、20 个文件，SHA-256 `2053df44548e5c586b9782b973d53494164ad2f328f39606278e0e2aee3fb729`。已对 `bc99f21` 的索引执行 `git apply --check --cached` 并通过。
- `sprints/20261215/upstream-translator/source-manifest.json`：72 项旧本地输入差异、5 个额外桥接补丁和当前桥接编译阻碍的逐项来源清单。

## 推荐补丁中的转译器与运行时修改

- `crates/metal2vulkan/src/cache/mod.rs`：`SEMANTICS_VERSION = 0x8000_0000 | 2469`。
- `crates/metal2vulkan-air/src/canon/mod.rs`：恢复旧版在 inlining 前的 entry 预裁剪，并把 `const_loads::fold` 与 SCCP 交替到固定点；旧版在 QuartzCore `fixed_frag` 上把 15,700 条内联指令降到 300 条。该项已进入规范补丁，本轮未编译。
- `crates/metal2vulkan/src/memory/plan.rs`：动态索引且分配大小超过 4096 字节的常量表改走只读 blob，保留本地防止每个 shader invocation 复制大表的规则。
- `crates/metal2vulkan/src/lower/arith/`、`pipeline/compile.rs`、`spirv/`：移植半精度宽松精度路径。在具有 `shaderFloat16`、无 16 位 `DenormPreserve` 且 `QuantizeForm::Converted` 的设备上，为可直接使用设备半精度指令的加减乘除、`sqrt`、`rsqrt`、`exp2`、`log2` 结果补 `RelaxedPrecision`，并记录 `NativeHalfConversion`。目标已经删除旧 `DevicePolicy`、`HalfChainPolicy::EachOperation` 和 `DriverDeviation` 测量偏差层，因此规则按能力决定，无法复现旧版对 MoltenVK 的单独豁免；MoltenVK 与 A650 Turnip 在该能力组合上会走同一路径。
- `crates/metal2vulkan/src/reflection/function.rs`：接受 `[[patch(quad, 0)]]`，把 0 control point 作为合法反射值。
- `crates/metal2vulkan/src/ash_interop/query.rs`：在 iOS 跳过 `A8_UNORM` 格式能力查询，强制走本地的 `AlphaInRed` 路径。
- `crates/metal2vulkan-runtime/src/floor.rs`：将 `StorageBuffer8BitAccess` 从必需特性移到可选特性，避免 A650 Turnip 因缺少该扩展而整体拒绝设备。
- 设备实例使用目标上游已提供的 `Instance::with_drivers(Some(Path::new(loader)), &[], &[])`。Turnip 源码在 Apple 平台导出 `vkGetInstanceProcAddr`，`ash::Entry::load_from` 加载该路径并保留库句柄；转译器与运行时不需要额外的无 loader 分支。

检查命令在仓库根目录执行：

```sh
CARGO_HOME=.local/upstream/translator/cargo-home python3 -B .local/upstream/translator/tools/locked.py 1152 -- cargo check --locked --offline --release --target aarch64-apple-ios --target-dir .local/upstream/translator/target/base --manifest-path .local/upstream/translator/work/translator/Cargo.toml -p metal2vulkan
```

规范补丁的集成与静态检查命令：

```sh
git -C .local/upstream/translator/work/translator apply --check --cached /Users/he/workspace/git_repo/UniXNU-elish/sprints/20261215/upstream-translator/translator-upgrade.patch
git -C <clean-translator-root-at-bc99f219> apply /Users/he/workspace/git_repo/UniXNU-elish/sprints/20261215/upstream-translator/translator-upgrade.patch
git -C .local/upstream/translator/work/translator apply --check --include='crates/metal2vulkan-air/src/canon/mod.rs' /Users/he/workspace/git_repo/UniXNU-elish/sprints/20261215/upstream-translator/translator-upgrade.patch
git -C .local/upstream/translator/work/translator apply --include='crates/metal2vulkan-air/src/canon/mod.rs' /Users/he/workspace/git_repo/UniXNU-elish/sprints/20261215/upstream-translator/translator-upgrade.patch
```

上一轮工作树（包含自定义 `instance.rs` 分支、尚未包含 `air canon` 修改）已通过该 `aarch64-apple-ios` release 编译检查，日志保存在 `evidence/translator-check.log` 与 `evidence/runtime-check.log`。规范补丁面向干净的 `bc99f21` 源码树，移除了 `instance.rs` 分支并加入 `air canon` 修改；当前缓存工作树只缺 `air canon` 这一段，可用 `--include` 命令增量应用。规范补丁在本轮完成静态核对和 `git apply --check --cached`，没有执行编译或运行时验证。

## 目标已经覆盖或淘汰的本地语义

- `blob_ptr` 的常量 GEP 偏移：目标 `lower/access/blob.rs` 已通过 `addressed_global`、`memory.offset` 与位移累加实现，覆盖旧本地 `blob_const_offset` 的需求。
- uniform buffer 容量规则：目标 `lower/access` 和 `memory/views.rs` 将描述符槽统一为 `StorageBuffer` 字数组，旧的只读 `Uniform` 块容量补丁已没有对应代码路径。
- 旧运行时首个池块大小与单块上限：目标 `MemoryClass::block_len` 已是固定 16 MiB，单块 16 MiB 上限不再需要旧 `pooled_block_bytes` 补丁。
- `A8_UNORM`：目标格式选择仍保留 `AlphaInRed` 分支，因此 iOS 查询跳过规则已继续生效。
- `DontCare` 存储：目标 `pass.rs` 统一把 `StoreAction::DontCare` 映射为 `VK_ATTACHMENT_STORE_OP_STORE`，自然保留旧 Turnip 设备身份规则要达到的行为。
- `sampled_hdr`：目标 `texture.rs` 已移除 host 映射共享图像，`form` 仅在 `SHADER_WRITE` 时加入 `STORAGE`，`StorageMode::Shared` 的读写统一走 staging 复制，旧 `RG11B10Float` 跳过条件已由新纹理规划覆盖。
- 旧 `skip null pipeline`：目标管线创建返回 `Result`，失败的管线状态不会形成可绑定的空 `VkPipeline`。

## 尚未移植的本地修改与原因

- Turnip/Adreno 740 的设备身份判定：旧本地 `device/driver_facts.rs` 与 `device/policy.rs` 按 vendor/device ID 选择行为；目标明确删除这套机制，`Device::from_queries` 的注释声明任何驱动或 GPU 身份都不参与翻译决策。需要按目标能力查询模型重新表达 `DontCareStoreIsOneOfMetals`，不能把旧 ID 规则直接塞回。
- `HostPageTexturePolicy::InPlaceWrites`、下半精度 `EachOperation` 精确模式、`ShaderCacheOptions`、`PipelineWaitPolicy`、`RenderLoweringPolicy` 与 `Degradation`：目标公开接口已经删除这些策略和选项，桥接层中的对应 C ABI 设置项需要删除或改为目标现有选项。
- 旧旋转平面、显示平面、编码与路由缓存补丁：它们依赖已删除的 `buffer_texture.rs`、`render/inline_first.rs`、`shadow.rs` 旧结构与 `nmb_turn_plane_region` 回调。目标 `TextureDescriptor` 已移除 `rotation` 与 `framebuffer_only`，`Buffer::new_texture` 只接受偏移和行跨度；旋转平面与显示直通需要在新 surface/display 路径重新实现并用真实用例验证。
- 旧内存配额、房间回收、退出保护、缓存和 `stage_trace` 诊断：大部分所在模块在目标中已不存在。目标仅保留 `DeviceOptions::pipeline_cache_dir`、`pipeline_cache_cap`、`host_memory_limit` 等公开选项。
- 桥接层本身尚未迁移。`NativeMetalBridge.rs`、`NativeMetalObjects.rs` 与 `NativeMetalPurge.rs` 共 4867 行，`evidence/bridge-check-target.log` 记录了 240 个编译错误条目，其中 223 个为接口或类型错误，17 个为缺失编译期环境变量。真实 AIR 文件已定位，裸 `cargo check` 仍需构建元数据提供 `NMB_RUNTIME_ID`；不能用编译错误归零代替真实 GPU 验证。

## 桥接层接口映射

- 设备创建：旧 `Device::system_default_with(loader, shader_cache, ...)` 改为 `Instance::with_drivers(Some(Path::new(loader)), &[], &[])`、从 `instance.physical_devices()` 选择 `PhysicalDevice`、调用 `Device::new(&physical, DeviceOptions { pipeline_cache_dir, pipeline_cache_cap, host_memory_limit, ..Default::default() })`。已检查本机已有 `.local/gfx-work/turnip-*/libvulkan_freedreno.dylib` 导出 `vkGetInstanceProcAddr`，字符串包含 `VK_KHR_surface`、`VK_KHR_swapchain`、`VK_KHR_portability_enumeration`、`VK_KHR_portability_subset`、`VK_LUNARG_direct_driver_loading` 与 `VK_EXT_external_memory_host`，不存在扩展缺失阻塞。
- 纹理索引：旧自动分配 `new_texture(&descriptor)` 改为先 `grant_indices(IndexClass::Texture, first, count)`，再 `new_texture(&descriptor, Some(index))`。旧的普通纹理无法继续假定自动获得 `gpuResourceID`。IOSurface 纹理应使用 `Buffer::new_texture_in_place` 或 `Buffer::new_texture`，双平面使用 `Buffer::new_ycbcr_texture`，仅由视图使用的基纹理使用 `Device::new_texture_for_views`。
- 采样器索引：旧采样器自动分配改为 `grant_indices(IndexClass::Sampler, first, count)`，采样器状态创建需要传显式索引。
- 缓冲分配：旧 `new_buffer_with_bytes`、`new_buffer_with_bytes_no_copy` 与 `new_heap` 改为 `take_block(MemoryClass, len)`、`new_buffer(block.id(), offset, length, zero_from)`、`import_host_memory(pointer, len, release)` 与 `Buffer::contents()` 直写共享内存。装入私有内存或从共享内存回读需使用 blit 编码器。
- 纹理描述符：旧 `TextureDescriptor::default`、`texture_2d`、`resource_options`、`is_drawable`、`rotation`、`framebuffer_only` 已移除；改为 `TextureDescriptor::new(TextureType, PixelFormat, width, height)` 加 `storage_mode: StorageMode`。不支持的布尔字段必须通过新路径表达，不能静默丢弃。
- 管线与函数：`Library::new_function_with_name` 改为 `Library::function(name)` 或 `Library::function_at(index)`；函数常量改用 `metal2vulkan::library::Function::function_constants_dictionary`。`new_compute_pipeline_state` 与 `new_render_pipeline_state` 新增 `sampler_ids` 回调；`PipelineOptions` 已被移除。
- 提交流程：`new_command_queue` 需要 `max_command_buffer_count`；旧的 `commit_and_submit`、`wait_until_submitted_for`、`wait_until_completed_for` 被 `commit()`、`wait_until_completed()`、`status()` 和 `error()` 取代。阻塞等待没有超时重载，桥接层需设计清楚的同步等待边界。
- 编码器：所有 `end_encoding()` 返回 `()`；blit 使用 `TexturePlace`、`Origin` 与 `Size` 或目标新的布局类型；旧 `copy_from_texture_to_texture` 与 `copy_from_buffer_to_texture` 需按新封装映射。渲染编码器的 tile、间接 dispatch、部分 draw 重载与设置方法也发生变化，必须按目标签名逐项核对。
- 已移除能力：二进制归档、堆、可清除状态、旧统计/诊断、`shader_cache` 旧接口、旧 `Heap` 与 `BinaryArchive` 不能通过兼容层恢复；桥接层需删除对应 ABI 或返回明确的 unsupported 错误。仍可使用的诊断入口包括 `Counters`、`Gauges`、`Metrics`、`Side` 与各对象的度量方法。

## 真实验证阻碍

- 桥接层尚未按上述接口重写完成，因此无法构建真实静态库，也无法执行 `nmb_selftest`、QuartzCore 转译或任何 GPU 往返验证。`evidence/bridge-check-target.log` 中 146 个 E0599 错误集中在已删除的 Device 诊断、`new_buffer_with_bytes`、`new_heap`、IOSurface 创建、命令缓冲与编码器接口。
- 目标运行时编解码需要真实 AIR、metallib 或框架二进制。真实构建依赖记录指向 `.local/elish-display/mac-night-cache/run43-bridge-work/build/adreno-metal-bridge/`，其中现有 `runtime_examples.air`（8.2 KiB）、`scanout_convert.air`（5.4 KiB）、`function_constant.air`（5.4 KiB），可只读复用为 `NMB_FIXTURE_AIR`、`NMB_SCANOUT_AIR`、`NMB_FC_AIR`。`NMB_RUNTIME_ID` 应由构建记录生成，不能生成假 AIR 或空字节占位。
- 目标 `aarch64-apple-ios` release 编译链已经实际跑通 `metal2vulkan` 与 `metal2vulkan-runtime` 检查；桥接层目前的失败发生在源码接口不匹配和裸检查缺少 `NMB_RUNTIME_ID` 等编译期环境变量，编译工具链不是当前阻塞。
- 本次没有真机、USB、SSH 或任何设备操作，因此不能声称 iOS、A650 Turnip、显示平面或旋转平面已通过运行验证。

## 接手顺序

1. 读取 `.local/upstream/translator/evidence/bridge-check-target.log`，按设备、资源、纹理、函数与管线、命令提交、已删除诊断接口分批改写 `NativeMetalObjects.rs` 与 `NativeMetalPurge.rs`；同时按 `source-manifest.json` 处理 `translator-elish-resources.patch` 中仍需要的 A8 与 CLI 资源策略。
2. 先在宿主或可用 iOS toolchain 下把桥接层编译错误归零；所有缺失扩展与无法表达的能力必须返回明确错误，不得加静默 fallback。
3. 对照目标 `Buffer::new_texture_in_place`、`Buffer::new_ycbcr_texture`、`Buffer::new_texture` 重做 IOSurface 与显示纹理创建；旋转平面和显示直通需要在目标新的 surface/display 路径实现，旧 `descriptor.rotation` 与 `nmb_turn_plane_region` 结构已删除，不再套旧补丁。
4. 接入真实 `runtime_examples.air`、`scanout_convert.air`、`function_constant.air` 与 QuartzCore 样本，运行桥接自检与真实画面捕获；在得到真实 GPU 通过结果前保持任务未完成。

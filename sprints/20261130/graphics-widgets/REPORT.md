# Elish Safari 花屏与桌面小组件空白审计报告

审计日期：2026-11-30

输出目录：`.scratch/elish-display/sprint-20261130/graphics-widgets/`

代码基线：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal`，AdrenoMetal 提交 `c9ebd2fb17253996f0a8d835c9ab7c2f740778e1`。

补丁文件：`patches/0001-graphics-widgets.patch`

补丁 SHA-256：`14de34811bfbc8c3d58b1c325c3561bc6a88eb1b94bd86ef3875ade66b38acc9`

## 证据边界

- 本轮没有接触平板，没有新增设备日志，没有注入进程，也没有修改 `wt-b2-persist` 原工作树。
- 审计材料来自归档源码、归档日志、归档二进制、Mesa 固定提交源码和已经生成的渲染取证报告。
- 两份 A/B 的 `usb-live.log` 没有 oslog 段，也没有 `[dmesg]` 段。日志保留 UART 驱动行、GPU 初始化行、触摸、音频、电池和 USB 记录，缺少用户态 Metal 命令缓冲区、渲染通道、IOSurface 身份和 WidgetRenderer 运行记录。
- `verification/archived-ab.json` 的状态是 `missing_attachment_evidence`，`passes_with_ubwc_attachments` 为 `null`，`pass_trace_available` 为 `false`。两份日志的 `paired_passes` 都是 0，`turnip_flags_by_command_buffer` 为空。
- 现场照片没有提供原生像素块尺寸、Metal 渲染通道、资源格式、tiling 状态或 IOSurface ID。照片可以说明故障形状，不能单独闭合根因。
- 本文中的“已经确认”表示代码行为或归档事实已经确认；“候选”表示当前没有设备证据把这条路径与照片中的具体表面关联起来。

## 版本与启动参数

- v4 的 Turnip 二进制 SHA-256 为 `b04197819c1fbc9d6b51c64005cc5e927ccf2860749275304e24a67d61c71e1f`，UUID 为 `F0F3138E-79B9-3ADB-8C30-96BCBB672259`。
- v4 的 Metal 可执行文件 SHA-256 为 `de1df3acf87fe98db46bdd0e0b35a0379c2d3d0606c0cb9849cb9ffeb21c88cd`。
- 默认镜像的启动参数以 `tu-debug=` 结尾，关闭压缩镜像的启动参数以 `tu-debug=noubwc` 结尾。两份参数的字段数量相同，关闭压缩镜像多 6 个字节。证据：`.scratch/elish-display/mac-hil/wifi-diagnostic/build/audit-2118/build/wifi-diagnostics/images/compression-default/unixnu.toml:13` 和 `.../compression-off/unixnu.toml:13`。
- 两份启动参数只差这一个字段。证据：`.scratch/elish-display/mac-hil/wifi-diagnostic/build/audit-2118/build/wifi-diagnostics/images/pair-comparison.json:3`。
- 两份镜像的插件、Turnip 库和 publish 文件哈希相同。证据：`pair-comparison.json:13-18` 和 `:61-66`。
- v4 内核启动日志都打印 `NativeMetalWithhold=apple-families` 和 `NativeSandboxGrantEntitlement=com.apple.security.ts.opengl-or-metal,com.apple.posterkit.provider`。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-hil-01/usb-live.log:180-181`、默认 A/B 日志 `:162-163`、关闭 A/B 日志 `:161-162`。
- 日志中的 `Turnip options nocb` 来自板级属性的默认值，初始值为 `char turnip[64] = "nocb"`。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v3-offline-01/work/device/package/GpuProbe.cpp:1438-1439` 和 `:1459`。
- 插件不读取 `NativeTurnipDebug`，只读取 `/private/var/ngpu/tu_debug` 和启动参数 `tu-debug=`。`Turnip options nocb` 不能证明 `TU_DEBUG` 已经进入任何目标进程。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm:330-353`。

## 症状与归档事实

### Safari 局部花屏

- Bilibili 照片中的重复图案出现在淡出的播放列表条目、视频上方覆盖层和广告边角。相邻文字和大部分视频保持清晰。
- 重复图案的局部性说明故障可以来自某个中间纹理、某个渲染通道的附件状态、某个混合路径或某段被压缩的存储，也可以来自局部采样错误。单凭照片不能区分这些机制。
- 现有日志没有 Safari、WebKit GPU 或 WebContent 的逐进程 Metal 初始化记录，也没有命令缓冲区、渲染通道、附件格式、tiling、UBWC 或 IOSurface ID 记录。
- 两份 A/B 都没有用户态 pass trace，无法证明 `noubwc` 改变了 Safari 或 WebKit 的任何图像。

### 桌面小组件空白或黑框

- 桌面照片显示多个黑色矩形，图标和壁纸仍然可见。
- 默认压缩和关闭压缩两次测试中，小组件空白都出现。两份 A/B 日志没有 `WidgetRenderer`、`Chrono`、`WidgetKit`、`RenderBox`、`SpringBoard`、`chronod`、`problem`、`no-device`、`no-cachedir` 或 `clientFailure` 文本行。
- 这组零命中不能证明 WidgetRenderer 没有运行，原因是日志通道没有携带用户态记录。
- 历史 HIL 日志直接记录了 `WidgetRenderer_Default(257)` 的三类失败：`file-write-create /private/var/mobile/Library/Caches/org.unixnu.metal.elishshe...` 被 sandbox 拒绝，`iokit-open-user-client AGXDeviceUserClient` 被 sandbox 拒绝，随后越过 98 MB 内存水位。证据：`.scratch/elish-display/mac-hil/runs/b2.3-power-ux/b230000000000004/usb-live.log:1804-1817`。
- 另一份历史日志复现了同一组拒绝：`WidgetRenderer_Default(255)` 的 shader cache 写入被拒绝、`AGXDeviceUserClient` 打开被拒绝、越过 98 MB 水位并进入 corpse 队列。证据：`.scratch/elish-display/mac-hil/runs/b2.2-audio/b220000000000004/usb-live.log:1795-1809`。
- 这些历史日志早于当前的 `t970-sandbox-grant-entitlement` 补丁和缓存回退路径，不能直接证明 v4 仍在拒绝。它们证明 WidgetRenderer 的生产端存在一条真实的 sandbox 失败路径，这条路径会造成没有可用 GPU 设备的 Widget 渲染进程。
- `v4-hil-01` 的聚合计数为 `publish_calls=54`、`publish_kib=882052`、`bad=0`。这些数字只说明发布调用总量和 GPU 诊断聚合状态，没有逐表面、逐进程或逐 IOSurface 的对应关系。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-hil-01/usb-live.log:2748-2749`。

## 已经确认的代码缺陷

### 1. NativeMetalWithhold 发布后没有读取者

- `GpuProbe.cpp` 在默认情况下把 `NativeMetalWithhold` 设置为 `apple-families`，并且只在值非空且不为 `none` 时写入加速器属性。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v3-offline-01/work/device/package/GpuProbe.cpp:1460-1469`。
- v4 的插件和前端没有读取这个属性。插件没有 `NativeMetalWithhold` 或 `NMB_WITHHOLD` 字符串，前端也没有对应分支。归档中的 Metal 可执行文件同样没有这两个字符串。
- 前端实际回答 Apple 家族的位置是 `TARGET_FAMILIES` 和 `supportsFamily:`。`TARGET_FAMILIES` 包含 `Apple1`、`Apple2`、`Apple3`、`Common1`、`Common2`，`supportsFamily:` 只要命中其中一个就回答真。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/bridge/NativeMetalObjects.rs:999-1000` 和 `:1086-1089`。
- `familyForCaller` 只对 `Apple3` 到 `Apple1999` 且直接调用方位于 `/RenderBox.framework/` 的查询回答假。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:5149-5155`。
- 结果是启动日志中的 `apple-families` 只证明属性已经发布，不能证明任何进程的 `supportsFamily:` 回答发生了变化。QuartzCore、Core Image 和 RenderBox 对 `Apple1`、`Apple2` 的查询仍然通过 `TARGET_FAMILIES` 回答真。
- 这项缺陷会改变 QuartzCore 选择混合路径、分帧方式或 Core Image 选择 Metal 上下文的输入。当前没有 Safari 或 WidgetRenderer 的实际 `supportsFamily:` 调用记录，因此不能把它判定为本次花屏或黑框的实际根因。
- 历史记录中，`apple-families` 对 4 x 4 像素块的小组件圆角缺陷没有产生变化，`sysmem,nocb` 修复了那组圆角。这个历史事实说明 Apple 家族策略不能解释当前所有小组件问题。

补丁的处理方式是：

- 插件从加速器服务读取 `NativeMetalWithhold`，把它写入 `NMB_WITHHOLD`。属性缺失时清除继承值。
- 前端在 `NMB_WITHHOLD=apple-families` 时对 `Apple3` 及以上回答假，`Apple1` 和 `Apple2` 保持原有回答。
- `Apple1` 和 `Apple2` 保留的原因写在桥接源码的注释中：Core Image 的 `CIMetalDeviceIsSupported` 需要 `Apple2` 才能建立 Metal 上下文；这个设备没有 OpenGL ES 上下文可供回退。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/bridge/NativeMetalObjects.rs:983-1000`。
- 这个范围意味着补丁没有实现“所有 Apple 家族都回答假”的字面行为。如果 Safari 的故障路径检查的是 `Apple1`，这项补丁不会改变那条路径。设备验证需要记录实际查询的家族号和调用方，才能确认这一点。

### 2. 本地失败的命令缓冲区仍然执行 completed handler 并 present drawable

- `encoder:make:what:` 在运行时 encoder 创建失败时仍然返回 encoder 对象，把空 handle 交给调用方，并通过 `refuse:` 记录第一条失败原因。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:3432-3447`。
- `submit` 检测到 `encodeFailure` 后跳过 `nmb_command_buffer_commit`，设置 `failedLocally` 和 `submitted`，异步执行 `finish`。这条路径不会把渲染通道的 clear 或 draw 提交给 GPU。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:3733-3757`。
- `finish` 在本地失败路径释放运行时命令缓冲区、清理表面集合并执行 completed handlers。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:3631-3697`。
- 旧实现的 `presentDrawable:` 把 `[drawable present]` 注册为 completed handler。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:3598-3600`。
- 这三段代码连起来，会得到一条完整路径：WidgetRenderer 的 render encoder 创建失败，命令缓冲区没有向 GPU 提交任何 clear 或 draw，`finish` 仍然执行 completed handler，drawable 仍然被 present。此时表面内容是分配时的零值或上一帧的旧内容，屏幕表现为空白、黑框或旧帧。
- 归档中的历史注释记录了 `WidgetRenderer_Default` 在 nil render encoder 上连续八次启动崩溃，随后达到打开次数上限并失去设备。当前实现返回空 handle 对象，避免了地址 0 调用，仍然会让命令缓冲区失败。
- 这条路径是当前小组件空白最完整的代码级解释。它解释生产端已经走到 encoder 创建阶段时的黑框，不能解释设备打开之前就失败的 WidgetRenderer。

补丁的处理方式是：

- 两个 `presentDrawable:` 重载都只在 `buffer.status == MTLCommandBufferStatusCompleted` 时调用 `present` 或 `presentAtTime:`。
- 本地失败、提交失败和 GPU 错误状态都不再 present 旧表面。
- 这项修复阻止失败命令把零值或旧内容交给合成器；它没有让 encoder 创建成功，也没有为小组件生成新的内容。如果 encoder 持续失败，小组件仍然会保持空白或旧快照。

### 3. 表面导入范围与提交发布范围的来源不一致

- 纹理创建时，前端从 IOSurface 取得基地址和分配大小，按页大小向上取整，再用这个基地址和长度建立 no-copy buffer 导入。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:1234-1247` 和 `:4761-4770`。
- 纹理实际使用的页是导入时捕获的页。`surfaceBuffer` 的缓存键也包含这个基地址和长度。
- 提交阶段，旧 `flushSurfaces` 重新调用 `IOSurfaceGetBaseAddress` 和 `IOSurfaceGetAllocSize`，没有按页大小取整，也没有使用纹理自己的导入范围。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:1519-1531`。
- 内核 selector 19 按当前 task 的 imported mapping 查找范围。任何一个范围找不到匹配，函数直接返回 `kIOReturnNotFound`，不会进入缓存维护循环。证据：`.scratch/elish-display/b27-implementation/drivers/Adreno650/NativeAdrenoVm.cpp:508-530`。
- 如果 IOSurface 在纹理导入之后发生重映射，提交阶段查询到的新基地址会落在旧 imported mapping 之外。selector 19 返回找不到，GPU 读取的页没有经过 clean，CPU 写入可能留在缓存中，表现为旧内容、局部花屏或黑块。
- 当前归档没有记录 IOSurface 重映射事件，也没有记录同一个 surface ID 的导入地址、提交地址和 selector 19 返回值。重映射是否发生在本次症状中，仍然没有证据。

补丁的处理方式是：

- `surfaceBuffer` 在建立导入时把实际导入基地址保存到 `NBBuffer.wrapped`。
- `flushSurfaces` 使用 `texture.buffer.wrapped` 和 `texture.buffer.length`，不再重新查询 IOSurface 基地址和未取整的分配大小。
- 发布范围与纹理实际使用的导入范围使用同一个来源。同一个表面的多个纹理仍然按基地址和长度去重，多平面表面仍然发布整个分配。
- 纹理没有 buffer 或基地址为空时跳过，保持旧的防御行为。

### 4. BoPublish 失败被吞掉，命令仍然提交

- `publishSurfaceRange` 在 `tu_darwin_note` 缺失时返回 `ENOSYS`，在 note 返回假时返回 `EIO`。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:1509-1517`。
- `flushSurfaces` 对每个失败范围只记录前 16 条日志，然后执行 `continue`。它把成功发布的字节总数返回给调用方，失败范围没有进入返回值。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:1532-1545`。
- `submit` 只把 `flushed` 写进 trace，随后继续注册 handler 并调用 `nmb_command_buffer_commit`。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:3733-3747`。
- 独立二进制审计确认，打包后的失败分支没有拒绝命令，也没有提前退出循环，最终仍然到达 `nmb_command_buffer_commit`。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage2-audit/audit.md:23`。
- 这条路径可能让 GPU 读取没有 clean 的 CPU 缓存内容。它可以直接产生局部花屏，也可以让小组件表面保持旧内容。
- 本补丁没有改变这项行为。补丁消除了已经确认的导入范围来源不一致，并增加了逐进程状态记录；发布失败本身仍然只增加日志计数。

要修复这项缺陷，需要 selector 19 返回失败范围、失败状态和任务身份，前端才能在提交前把具体读取表面的发布失败变成命令错误。当前 selector 19 只返回 IOKit 状态，没有失败范围，前端无法可靠归因。把这项行为改变单独放进本次补丁，会把所有读取表面发布失败直接变成命令错误，影响范围超出已经确认的范围。本次补丁保留现状，并在报告中把它列为下一项代码修复。

### 5. TU_DEBUG 到 Safari、WebKit 和 WidgetRenderer 的覆盖链没有证明

- 插件的 `deviceForPort` 在每个进程第一次调用时读取 `/private/var/ngpu/tu_debug`，再读取启动参数 `tu-debug=`，然后才调用 `clientDevice`。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm:323-353`。
- 启动参数分支使用 `setenv("TU_DEBUG", value, 1)`，会覆盖文件值。文件读取失败、`fgets` 失败和 `setenv` 失败都没有记录。
- Turnip 在第一次创建 Vulkan instance 时调用 `tu_env_init()`。证据：`.scratch/elish-display/sprint-20261130/graphics-widgets/evidence/turnip-audit/mesa-85fda3b36405bcaea8bffc64aa4f2651dc90770d/src/freedreno/vulkan/tu_device.cc:1941`。
- `tu_env_init()` 用 `call_once` 解析一次 `TU_DEBUG`。证据：`.scratch/elish-display/sprint-20261130/graphics-widgets/evidence/turnip-audit/mesa-85fda3b36405bcaea8bffc64aa4f2651dc90770d/src/freedreno/vulkan/tu_util.cc:171-176`。
- 没有 `startup` token 时，Turnip 不会打印解析后的位图。证据：`.scratch/elish-display/sprint-20261130/graphics-widgets/evidence/turnip-audit/mesa-85fda3b36405bcaea8bffc64aa4f2651dc90770d/src/freedreno/vulkan/tu_util.cc:130-135`。
- 直接 IOSurface 别名路径使用 `VK_IMAGE_TILING_LINEAR`。Mesa 对线性 tiling 强制 `TILE6_LINEAR` 并关闭 UBWC。证据：`.scratch/elish-display/sprint-20261130/graphics-widgets/evidence/turnip-audit/mesa-85fda3b36405bcaea8bffc64aa4f2651dc90770d/src/freedreno/vulkan/tu_image.cc:526-529` 和 `:674-680`。`noubwc` 对这条路径没有额外作用。
- 运行时自己的 shadow 和 private 图像使用普通图像计划，请求 `VK_IMAGE_TILING_OPTIMAL`。这些图像从 `ubwc_enabled = true` 开始，只有在目标进程拿到 `noubwc` 且图像创建发生在解析之后时才会关闭 UBWC。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/translator/crates/metal2vulkan-runtime/src/image_plan.rs:277-304`、`tu_image.cc:520` 和 `:664-665`。
- 显式 QCOM 压缩修饰符会在 `noubwc` 已经设置时重新打开 UBWC。证据：`tu_image.cc:690-695`。当前归档运行时源码没有找到使用这个修饰符的路径，目标进程是否使用仍然没有证据。
- 两份 A/B 日志没有 `TU_DEBUG`、`Safari`、`WebKit`、`WidgetRenderer`、`UBWC`、`modifier` 或 `BoPublish` 记录。关闭压缩镜像的启动参数包含 `noubwc`，不能证明 Safari、WebKit GPU 或 WidgetRenderer 加载了插件并执行了这段读取。
- 因此，两次 A/B 症状相同可以排除“直接 IOSurface 线性别名上的 UBWC”作为唯一原因；它不能排除 shadow、private 或 optimal 图像上的 UBWC，也不能排除 GMEM、输入附件、发布失败或呈现路径。

补丁的处理方式是：

- 在每个进程第一次设备打开时写入一行有界状态，位置为 `/private/var/tmp/NativeAdrenoMetal.trace/state-<pid>.log`，同时写一条 os_log。
- 这一行包含进程名、PID、最终 `TU_DEBUG`、来源（`none`、`file` 或 `boot`）、`NMB_WITHHOLD`、选中的缓存目录、设备打开结果和失败原因。
- 文件使用 `O_TRUNC`，每个进程只保留一行，不会无界增长。
- 这项诊断直接回答“`noubwc` 是否进入目标进程”，不需要依赖 Mesa 日志或日志通道。

### 6. 其他已经确认的 API 缺口

- 跨进程 `MTLSharedEventHandle` 始终返回空值。前端没有 `newSharedEventWithHandle:` 的导入路径。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm:2054-2058`。这条缺口会阻止生产者和消费者建立跨进程事件握手。当前归档没有应用调用记录，不能证明它触发了本次黑框。
- `replaceRegion:`、`didModifyRange:` 和 `newBufferWithBytesNoCopy:` 没有立即发布 CPU 写入。`didModifyRange:` 是空实现，`replaceRegion:` 只调用运行时替换入口，`newBufferWithBytesNoCopy:` 只建立 no-copy buffer。证据：`NativeBridgeMetalFrontend.mm:1122`、`:1441-1455` 和 `:4728-4737`。内核提交 sweep 可能在常见 imported mapping 上补做维护，当前没有逐表面证据证明这些写入在本次症状中读到了旧数据。
- `synchronizeResource:` 是空实现。证据：`NativeBridgeMetalFrontend.mm:3105`。
- `finish` 的注释说会失效 CPU 对导入表面的视图，代码只清理表面集合、释放 held imports 并执行 handlers。常规完成路径的失效由内核 `acquireImported` 负责。证据：`NativeBridgeMetalFrontend.mm:3631-3657` 和 `.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/Adreno740/NativeAdrenoVm.cpp:596-618`。
- Turnip 的 host import 使用读写、非 coherent、外部共享映射。证据：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/release-inputs/patches/metal/turnip-darwin-kmd.patch:1166-1213`。
- 内核 `acquireImported` 对可写 imported mapping 执行 clean 和 invalidate，只有 coherent、`owner_uncached_` 或 poison 等分支会跳过。当前没有证据证明同一个 IOSurface 存在可缓存别名而 `owner_uncached_` 仍然为真。

## 症状归因

### Safari 局部花屏

当前没有单一根因可以确认。能够确认的代码缺陷和候选按调查优先级排列如下。

1. **表面发布范围不一致和发布失败被吞掉。** 这两条路径都能让 GPU 读取旧的 CPU 缓存内容。导入基地址与提交基地址来源不一致已经由代码确认；重映射是否发生没有证据。发布失败被吞掉已经由代码和二进制审计确认；本次命令是否命中失败分支没有逐表面记录。
2. **GMEM 输入附件和 framebuffer fetch。** 重复图案出现在局部覆盖层，符合某个中间附件或混合路径出错的形状。前端对 `Load` 附件登记读取，对 `Clear` 和 `DontCare` 不登记；framebuffer fetch 依赖附件状态。当前没有渲染通道记录，无法确认 Bilibili 的淡出层是否使用这条路径。
3. **Apple 家族策略没有生效。** QuartzCore 可能根据 `Apple1` 或 `Apple3` 选择不同的混合或分帧路径。当前 `NativeMetalWithhold` 没有读取者，策略只停留在启动日志。补丁恢复了 `Apple3` 及以上的过滤，`Apple1` 和 `Apple2` 保持回答；如果故障路径检查的是 `Apple1`，这项补丁不会改变它。
4. **shadow 或 private 图像上的 UBWC。** 直接 IOSurface 别名已经使用线性 tiling，UBWC 在这条路径上可以排除。运行时自己的 optimal 图像仍然可能启用 UBWC。两次 A/B 没有证明 `noubwc` 到达 Safari 或 WebKit GPU，也没有逐图像记录。这个候选不能排除，当前也没有证据把它放在第一位。
5. **像素格式、pitch、plane offset 或 sRGB/P3。** 现有代码对 BGRA8、BGRA8_sRGB、双平面 YCbCr 和 `b3a8` 都有明确的映射或拒绝路径。归档没有找到确定的通道交换、全局 sRGB 错误或 stride 越界。照片中的重复图案不能直接对应到这些缺陷。
6. **fence 等待提前返回。** 当前代码的 timeline 等待最终进入内核 `NativeAdrenoMethodWaitFence`，内核在 wait 返回前执行 `release` 和 `acquireImported`。没有找到信号没有插入或等待进入错误队列的证据。这个候选已经排除到当前证据允许的范围。

### 桌面小组件空白或黑框

当前最完整的代码级路径是第 2 项缺陷：render encoder 创建失败，命令缓冲区跳过 GPU 提交，completed handler 仍然执行，drawable 仍然被 present，表面保持零值或旧内容。历史 WidgetRenderer 崩溃注释和 sandbox 日志支持这条路径存在于生产端。

补丁阻止失败命令 present，能够避免把零值或旧内容继续交给合成器。它没有让 encoder 创建成功。如果 WidgetRenderer 每帧都在 encoder 创建处失败，补丁只能把黑框变成旧快照或空白，不能恢复小组件内容。

小组件空白的其他候选：

- 设备打开失败。历史日志记录了 `AGXDeviceUserClient` 和 shader cache 的 sandbox 拒绝。归档 GpuProbe 的进程名白名单不包含 `WidgetRenderer`，WidgetRenderer 只能依靠 `com.apple.security.ts.opengl-or-metal` 或 `com.apple.posterkit.provider` entitlement 放行。归档没有当前 WidgetRenderer 的签名或 entitlement 清单，无法确认它是否持有这些 entitlement。
- 表面发布失败或范围不匹配。这条路径与 Safari 共用，能够解释旧内容或黑块。当前没有 WidgetRenderer 的逐表面发布记录。
- 跨进程共享事件不可用。这条缺口会阻止生产者和消费者建立握手，当前没有应用调用证据。
- snapshot 传输或 SpringBoard 合成失败。当前归档没有同一个 surface ID 的生产端像素、消费端像素或合成器错误记录。这条候选排在后面。
- UBWC 或 Apple 家族策略。历史记录中 `apple-families` 没有修复 4 x 4 像素块的小组件圆角，`sysmem,nocb` 修复了那组圆角。当前空白是整块矩形，形状与那组圆角缺陷不同。UBWC 和家族策略不能作为当前空白的首要解释。

## 补丁内容

补丁路径：`.scratch/elish-display/sprint-20261130/graphics-widgets/patches/0001-graphics-widgets.patch`

补丁基线：`.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/drivers/AdrenoMetal`

补丁哈希：`14de34811bfbc8c3d58b1c325c3561bc6a88eb1b94bd86ef3875ade66b38acc9`

补丁包含以下修改：

1. `NativeBridgeMetalFrontend.mm` 的 `surfaceBuffer` 在建立 IOSurface 导入时保存实际导入基地址到 `NBBuffer.wrapped`。
2. `NativeBridgeMetalFrontend.mm` 的 `flushSurfaces` 使用 `texture.buffer.wrapped` 和 `texture.buffer.length`，不再重新查询 IOSurface 基地址和未取整的分配大小。
3. `NativeBridgeMetalFrontend.mm` 的两个 `presentDrawable:` 重载只在命令缓冲区状态为 `MTLCommandBufferStatusCompleted` 时 present。
4. `NativeAdrenoMetalPlugin.mm` 读取加速器属性 `NativeMetalWithhold`，写入 `NMB_WITHHOLD`；属性缺失时清除继承值。
5. `NativeBridgeMetalFrontend.mm` 在 `NMB_WITHHOLD=apple-families` 时对 `Apple3` 及以上回答假，`Apple1` 和 `Apple2` 保留给 Core Image 的 Metal 上下文。
6. `NativeAdrenoMetalPlugin.mm` 在每个进程第一次设备打开时写入 `/private/var/tmp/NativeAdrenoMetal.trace/state-<pid>.log` 和一条 os_log，记录进程、PID、`TU_DEBUG`、来源、`NMB_WITHHOLD`、缓存目录、设备结果和失败原因。

应用方式：

```sh
cd /Users/he/workspace/agentspace/.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source
git apply /Users/he/workspace/agentspace/.scratch/elish-display/sprint-20261130/graphics-widgets/patches/0001-graphics-widgets.patch
```

已经在干净基线上执行 `git apply --check --verbose`，返回状态为 0；两个目标文件都可以应用。把补丁应用到干净副本后，两个文件与构建工作树逐字节一致。原工作树没有修改。

构建使用独立工作树：

```sh
cd /Users/he/workspace/agentspace/.scratch/elish-display/sprint-20261130/graphics-widgets/work/source
SDKROOT=/Users/he/workspace/agentspace/.scratch/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk \
IPHONEOS_DEPLOYMENT_TARGET=17.0 \
NMB_PREBUILT_BRIDGE=/Users/he/workspace/agentspace/.scratch/elish-display/sprint-20261130/graphics-widgets/work/source/build/adreno-metal-bridge/ios/libadreno_metal_bridge.a.json \
python3 scripts/build-adreno-metal-plugin.py \
  --target ios \
  --ios-sdk /Users/he/workspace/agentspace/.scratch/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk \
  --no-replay \
  --translator-source /Users/he/workspace/agentspace/.scratch/elish-display/mac-hil/runs/b2-persist/v4-stage1/metal-build/source/translator \
  --reuse-bridge \
  --preserve-signed-turnip
```

构建结果：

- 插件 CDHash：`0a0f184695ae24b87ef1952d4b000b99a4b64fed`
- 探测守护进程 CDHash：`11009900fee2780b253d1cfb520a4199d28bc61c`
- 保留的 Turnip CDHash：`1eeb828b66952126485fcd96e5a772bf9313a4c9`
- `codesign --verify --strict` 通过。
- 可执行文件中存在 `NativeMetalWithhold`、`NMB_WITHHOLD`、`apple-families` 和 `NativeAdrenoMetal state` 字符串。
- 构建产物目录：`.scratch/elish-display/sprint-20261130/graphics-widgets/work/source/build/adreno-metal-plugin/NativeAdrenoMetal.bundle/`
- 信任记录：`.scratch/elish-display/sprint-20261130/graphics-widgets/work/source/build/adreno-metal-plugin/trust.json`

这个补丁处理了失败命令的 present、Apple 家族策略的读取和表面发布范围的来源，并增加了逐进程诊断。它没有修复 BoPublish 失败传播、encoder 创建失败、跨进程共享事件或 WidgetRenderer 的设备打开失败。两个症状是否消失需要设备验证。

## 设备验证步骤

这组步骤需要在一台允许安装补丁插件的测试平板上执行。当前没有执行。

1. 使用补丁构建的 `NativeAdrenoMetal.bundle` 和 `adrenoprobed` 生成测试镜像。保留原来的显示器、GPU 和 addon 启动参数。
2. 准备两组启动参数：一组以 `tu-debug=` 结尾，另一组以 `tu-debug=noubwc,startup` 结尾。两组都加入 `log-gpu=1`，让前端的 `NBLOG` 行进入日志；两组使用同一个补丁二进制，只差 `tu-debug` 字段。
3. 每次从干净启动开始，打开同一个 Bilibili 页面和同一个视频时间点，添加同一组桌面小组件。记录 Safari、WebKit GPU、WidgetRenderer 和 `backboardd` 的 PID。
4. 启动后读取 `/private/var/tmp/NativeAdrenoMetal.trace/` 下的 `state-*.log`。每个目标进程应当有一行，包含 `proc`、`pid`、`tu_debug`、`source`、`withhold`、`cache`、`device` 和 `failure`。
5. 在关闭压缩条件中，确认 Safari、WebKit GPU 和负责小组件的进程状态文件都包含 `tu_debug=noubwc,startup`，并且对应的 Mesa 日志出现 `TU_DEBUG=0x20`。如果某个进程没有状态文件，说明它没有加载插件；如果状态文件的 `tu_debug` 为空或不包含 `noubwc`，说明 `noubwc` 没有进入这个进程。两种情况都判定为 A/B 覆盖失败。
6. 收集 `mesa-*.log`，确认其中出现 `TU_DEBUG=0x...` 和该进程的设备枚举行。状态文件和 Mesa 日志应当指向同一个 PID。
7. 收集内核日志中的 `problem`、`no-device`、`no-cachedir`、`BoPublish rejected`、`command buffer refused` 和 `bad=` 行。按 PID 和进程名对应到上面的状态文件。
8. 对小组件，使用 `launchctl print` 查看 WidgetRenderer 服务所在域、可执行路径和 PID。检查同一时段的 sandbox 记录，重点看 `AGXDeviceUserClient`、shader cache 目录和 WidgetRenderer 的内存水位。
9. 对 Safari，保存故障区域的原生分辨率截图和同一时间点的参考截图。记录页面、视频时间点、滚动位置和缩放比例。
10. 对小组件，保存桌面截图，并记录每个小组件的种类、尺寸和位置。小组件进程的输出需要和截图时间一致。

结果判定：

- 状态文件缺失，或者 `tu_debug` 不包含 `noubwc`：`noubwc` 没有覆盖目标进程。两次 A/B 不能作为 UBWC 证据，需要重新做覆盖验证。
- 状态文件出现 `device=refused`、`no-device` 或 `no-cachedir`：生产端设备创建失败。下一步检查 entitlement、sandbox 和 shader cache 路径。
- 状态文件出现 `device=open`，内核日志出现 `problem` 或 `command buffer refused`：生产端设备已经打开，失败发生在 encoder、pipeline 或渲染通道创建。补丁会阻止失败命令 present，下一步需要修复第一条 `problem` 记录。
- 内核日志出现 `BoPublish rejected`：表面发布失败仍然存在。下一步需要 selector 19 的失败范围和状态计数。
- Mesa 日志显示 `TU_DEBUG=0x20`，Safari 仍然花屏：直接 IOSurface 线性别名上的 UBWC 已经排除，调查转向 GMEM 输入附件、framebuffer fetch、shadow 或 private 图像。
- 小组件生产端已经有非零像素，SpringBoard 或 backboardd 读到同一 surface ID 时为黑：调查转向快照传输、完成可见性和合成器消费。

## 没有验证的事项

- 没有在平板上运行补丁，没有验证 Safari 花屏是否消失。
- 没有在平板上运行补丁，没有验证小组件空白是否消失。
- 没有当前 WidgetRenderer 的运行时状态、签名或 entitlement 清单。
- 没有 Safari、WebKit GPU 或 WidgetRenderer 的逐进程 `TU_DEBUG` 记录。
- 没有同一个 IOSurface ID 的生产端像素、消费端像素、selector 19 返回值和完成状态。
- 没有 `shadow.log`，无法判断可疑表面实际走直接别名还是 shadow。
- 没有证明 IOSurface 在本次症状中发生重映射。
- 没有证明 GMEM 输入附件或 framebuffer fetch 是 Safari 花屏的触发点。
- 没有证明跨进程 `MTLSharedEvent` 被 Widget 生产端使用。
- 没有验证补丁对 Core Image、图标渲染、QuartzCore 分帧和现有 Apple 家族查询的回归影响。
- v4 归档的内核源码只覆盖部分文件。selector 19 的内部行为以 `b27-implementation` 的匹配源码和打包内核的独立二进制审计为准；`tree` 目录是提取副本，不能作为补丁基线。

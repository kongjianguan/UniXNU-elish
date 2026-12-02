# Run 5b Safari 网页花屏

## 已确认的代码缺陷

Run 5b 的 `NativeAdrenoMetal` 在提交命令之前，**跳过了所有登记为读取来源的 IOSurface 纹理**。`0001-graphics-widgets.patch` 为缓存发布改用纹理的导入地址和长度，但 `flushSurfaces` 通过 `texture.buffer` 访问它们。Objective-C 点语法调用的是 `-[NBTexture buffer]`。这个公开 Metal 属性在 `_surface` 存在时返回 `nil`，即使内部 `_buffer` 持有有效的 IOSurface 导入。循环因此在构造地址范围之前就执行 `continue`。同一个纹理对象及其视图仍能通过内部导入参与 GPU 工作。已经确认的故障是 CPU 写入 IOSurface 后，预定在 GPU 读取之前执行的 `BoPublish` 缓存维护被整段跳过。证据见 [Run 5b 前端公开 getter](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L1409)、[旧发布循环](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L1519) 和 [旧插件反汇编](replay-evidence/baseline.disasm.txt)。

1. `newTextureWithDescriptor:iosurface:plane:` 获取 IOSurface 的基地址、分配长度、平面偏移与行步长。`surfaceBuffer` 以整页长度建立 no-copy buffer，保存 `NBBuffer.wrapped`，并保留 IOSurface。`textureOnBuffer` 和 `textureOnSurface` 都把导入存到内部 `_buffer`，纹理视图也保留该导入。采样绑定、blit 读取和使用 `MTLLoadActionLoad` 的颜色附件进入 `_readSurfaces`。证据见 [导入](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L1234)、[视图](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L1421)、[采样绑定](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L2643) 和 [附件加载](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L3514)。
2. `submit` 在运行时提交前调用 `flushSurfaces`。有效范围应经过 `tu_darwin_note(0x4250, words, 4)`，内核把 Note 方法 18 转给 BoPublish 方法 19，在调用任务的导入映射里查找地址范围，再对对应的物理区段执行 `NativeAdrenoClean`。Run 5b 的 Turnip 导出 `_tu_darwin_note`，内核也包含这两个处理函数。故障发生在用户态选取范围时，早于动态符号解析、IOKit 传输与内核映射校验。证据见 [前端提交](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L3741)、[内核 Note 分流](../../b27-implementation/drivers/Adreno650/NativeAdrenoPublish.cpp#L803)、[内核范围校验](../../b27-implementation/drivers/Adreno650/NativeAdrenoVm.cpp#L508) 和 [物理区段 clean](../../b27-implementation/drivers/Adreno650/NativeAdrenoMemory.cpp#L407)。
3. 对需要显式缓存维护的共享页，GPU 有可能读到内存里的旧像素，随后正常完成渲染。局部更新的网页图块、覆盖层或软件绘制的画布容易暴露这类问题。GPU fence 和显示翻转能顺利结束，旧像素也能随最终帧直接送显。Vulkan 规范将通过原始 host import 指针写入时的缓存维护交给平台同步机制。内核还有普通提交时的 `publishMapped`，它会根据映射类型、平台一致性和导入页状态跳过部分维护。完成侧的 `acquireImported` 处理 GPU 写入后 CPU 读回的方向。见 [内核提交与完成维护](../../b27-implementation/drivers/Adreno650/NativeAdrenoVm.cpp#L497) 和 [Vulkan Memory Allocation](https://docs.vulkan.org/spec/latest/chapters/memory.html#memory-device-hostaccess)。

这条缺陷与串口的发布计数完全吻合，也是现有材料中对 Safari 花屏最有力的解释。Run 5b 记录了用户看到的花屏和全局计数，缺少故障时刻的画面、生产者 PID、IOSurface ID、CPU 与 GPU 两侧像素。无法确认花屏区域是否确实命中了需要 `BoPublish` 的表面，或是否还有第二处缺陷。

## 串口计数与镜像内容

[Run 5b 串口 L4086](../hil-run5b-full/run-output-interactive-2/usb-live.log#L4086) 到 L4092 对应启动后 297 秒。计数格式来自 [与 Run 5b 源码 SHA-256 一致的 ElishUfs.cpp](../hil-run7b-rc7-fix/review-input/baseline/source/drivers/ElishUfs/ElishUfs.cpp#L1429)，其哈希记录在 [Run 5b 源码清单](../hil-run5b-full/review-input/source.sha256#L80)。

| 字段 | 读取结果 |
| --- | --- |
| `pub=18/12` | 累计打开 18 次、关闭 12 次 GPU 服务连接。另有 `[c3-gpu-publish]` 单独统计 BoPublish。 |
| `imp=562/1323` | 成功导入后，按 `owner_uncached_` 的假值与真值分别累计 562 和 1323 次。计数包括各进程导入的内存，同一个物理表面也可能有多次导入。见 [NativeAdrenoMemory.cpp](../../b27-implementation/drivers/Adreno650/NativeAdrenoMemory.cpp#L294)。 |
| `f=1:4517/4517(11a5,0,2)` | 查询成功，已发 fence 与连续退休序号都为 4517。两条 ring 观察值为 `0x11a5` 与 `0`，诊断值 `2` 表示取得有效结果。 |
| `fw=15416/7660/4517/4516` | 累计等待与轮询 15416 次，其中 7660 次返回超时。最近超时目标为 4517，当时观察到 4516，随后同一采样点的 fence 已退休至 4517。具体调用进程和每次等待预算未随此字段输出。见 [NativeAdrenoSubmit.cpp](../../b27-implementation/drivers/Adreno650/NativeAdrenoSubmit.cpp#L710)。 |
| `dir=4902/3/0/3395/1/0` | 4902 次直接翻转，3 次新建 DPU 映射，0 次映射失败，3395 个请求进入 fence 等待，1 次等待达到 250 ms，0 次从直接尝试退出到备用呈现路径。L4086 至 L4087 同时记录 4904 帧验证、接受及退休，`rejected=0`、`copied=0`。见 [DPU 映射与等待](../hil-run7b-rc7-fix/gop/NativeLegacyDisplay.cpp#L423) 和 [直接翻转](../hil-run7b-rc7-fix/gop/NativeLegacyDisplay.cpp#L789)。 |
| `publish_calls=0 publish_kib=0 publish_us=0` | L4089 为零，整份日志 100 条该诊断均为零。内核在范围匹配后执行维护循环才增加计数，因此单看该值无法区分用户态跳过与早期拒绝。旧插件反汇编证明了 IOSurface 纹理在用户态就被跳过。 |
| `bad=0`、`ext=7/e00002d6/16`、`st=0`、`rs=0/0 flt=0` | `0xe00002d6` 是 `kIOReturnTimeout`。外部 selector 可以承载隧道请求，字段缺少实际方法及进程。该样本的 GPU 停滞标志、重启和 fault 计数为零。 |

Run 5b 插件及 Turnip 从 [实际 addon](../hil-run5b-full/review-input/images/kernel.macho.gpuaddon) 提取，与 `graphics-widgets` 构建产物逐字节相同。旧插件 SHA-256 为 `838065536f37fbf10175f8c321f6e14e1de3e2f2ce7e74ea8d83ea23e92b55ac`，CDHash 为 `0a0f184695ae24b87ef1952d4b000b99a4b64fed`。内嵌源码标识为 `165cafe391ef582b67d29227da5c64b411f63cec010fbff0aedb13c5617cf870`。L431 至 L432 记录 GPU 服务注册和 `NativeMetalWithhold=apple-families`。打包后的 J120 plist 确认 `com.apple.WebKit.GPU` 的 XPC 与 Daemon 限额均为 512/512 MiB，XPC 优先级为 90。串口没有该进程启动、设备选择、命令提交或 Jetsam 事件的记录。见 [镜像复核](../hil-run5b-full/local-packed-proof.json) 和 [签名插件构建记录](../hil-run5b-full/review-input/images/preflight/report.md#L192)。

## 网页渲染路径审查

| 环节 | 源码与本次证据 |
| --- | --- |
| WebKit、CoreGraphics 和 CoreAnimation | WebKit 的 Cocoa 路径可以由 CoreGraphics 向 IOSurface 绘制，再由远程图层提交给系统合成器。Canvas/WebGL 可经 GPUProcess；Apple 的 Safari WebGL 使用 OpenGL ES API 语义，经 ANGLE 的 Metal 后端执行。是否走 CoreGraphics、Core Image、ANGLE 或视频表面，需要按图层与进程观察。本次日志的 `IOAcceleratorES=1` 是 IOKit 服务存在，`[c3-open]` 是显示服务的连接，无法用这两项识别 `com.apple.WebKit.GPU` 的实际后端。见 [WebKit IOSurface 后端](https://chromium.googlesource.com/external/github.com/WebKit/webkit/%2B/bb09dadea639bc4cf5ef573e761c882ca2cfcb7e/Source/WebCore/platform/graphics/cg/ImageBufferIOSurfaceBackend.cpp) 和 [Khronos WebGL 更新](https://www.khronos.org/assets/uploads/developers/presentations/WebGL__WebGPU_Updates.pdf)。 |
| BGRA8、RGBA8、sRGB、ASTC | 桥接运行时保留 BGRA 与 RGBA 的通道顺序，并区分 UNORM 与 sRGB。ASTC 属于块压缩纹理格式，不能从面板直接翻转计数推断网页是否使用了 ASTC。L4087 的 `fmt 4902/0/0` 只覆盖最终送显。 |
| YCbCr、10-bit、平面偏移和行步长 | `newTextureWithDescriptor:iosurface:plane:` 从 IOSurface 取实际平面地址和 `bytesPerRow`。双平面走 `nmb_texture_new_on_surface`，传入 OSType、平面和第二平面的 offset/pitch。YCbCr8/10 可直接采样平面或建立转换图像。`b3a8` 无行步长时走单独的计算，常见 packed 10-bit 也有独立格式。`-[NBTexture iosurfacePlane]` 固定返回 0 是另一个可确认的 API 缺口，创建时传给 Rust 的实际 plane 没经过这个 getter。没有调用记录将该缺口和实机花屏关联。 |
| LINEAR、UBWC 与 blit | 运行时会检查线性图像的 `rowPitch` 和绑定条件，匹配时用 `VK_IMAGE_TILING_LINEAR` 或 `DRM_FORMAT_MOD_LINEAR`，否则可建立 shadow 图像并复制。Turnip 在直接线性图像上关闭 UBWC。`OPTIMAL` 的 shadow/private 图像仍可能用 tiled 或 UBWC。L431 的 `nocb` 是内核发布的选项文字，缺少目标进程的实际 `TU_DEBUG` 和图像布局。现有证据不能把历史 `noubwc` 试验用于排除所有压缩路径。见 [原调查的 Turnip 源码核查](../graphics-widgets/REPORT.md#L114)。 |
| `IOSurfaceLock`、flush、invalidate | `IOSurfaceLock`/`Unlock` 定义 CPU 的访问区间与修改 seed。此处桥接依靠页导入、提交前的显式 `BoPublish` 与内核完成维护。`synchronizeResource:` 在该前端是空实现。没有故障帧的锁调用、seed 和像素差异记录可将问题归结到 GPU→CPU 方向。见 [Apple IOSurfaceLock](https://developer.apple.com/documentation/iosurface/iosurfacelock(_:_:_:))。 |
| sampler、mipmap、scissor、viewport、clip | `setSamplerState` 和 LOD clamps、`generateMipmapsForTexture`、单个及数组版 viewport/scissor 均传入运行时。CSS clip 也可能在 CoreGraphics 绘制时完成。缺少本次的图层、draw 与 attachment 记录，无法判断哪种 clip 或 GMEM feedback 路径参与了花屏。见 [viewport 与 scissor](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L2814) 和 [mipmap](../graphics-widgets/work/source/drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm#L3102)。 |
| 家族策略与内存限额 | `apple-families` 经插件传至 `NMB_WITHHOLD`，过滤 Apple3 及以上，保留 Apple1/Apple2。源码给出的理由是 Core Image 的 Metal 路径依赖 Apple2。修改 WebKit GPU 进程的 Jetsam 限额可以改变该进程的内存压力边界，`flushSurfaces` 的 getter 分支独立于这两项设置。 |

## 补丁与验证

[`safari-render-fix.patch`](safari-render-fix.patch) 以 Run 5b 已应用 `0001-graphics-widgets.patch` 的前端为基线。补丁在 `NBTexture` 增加内部 `surfaceImport` 方法，`flushSurfaces` 用它读取原导入基地址和长度。公开 `MTLTexture.buffer` 仍按原接口返回，视图沿用原导入，每个命令按地址和长度去重，仍在提交前发布。修改只涉及一个 Objective-C++ 文件。既有 `BoPublish` 传输失败分支记录错误后继续提交，本补丁只修复此前所有范围被跳过的问题。

| 交付物 | 验证值 |
| --- | --- |
| 补丁 SHA-256 | `f8ad204f62a67e8c408b5ef4a51bd70d1c4edcc8a8acc1f2160313d8e755b0da` |
| [`NativeAdrenoMetal.bundle.zip`](NativeAdrenoMetal.bundle.zip) SHA-256 | `42fe726e575174c16e8562a8945e9c2f612d5f0807119ce4a48523b5e7c9dbd4` |
| `NativeAdrenoMetal` 可执行文件 SHA-256 | `51f8ce284db7eb751748228bc428dabc14dfbc3cfcabe460d50df2223c99cf1b` |
| 插件 ad-hoc CDHash，4 KiB 签名页 | `742959f5189864b8cdf6d63f583021968c9a01e2` |
| 逐字节复用的 Run 5b Turnip CDHash | `1eeb828b66952126485fcd96e5a772bf9313a4c9` |

- `git apply --check` 和实际应用均通过，应用后的文件与编译输入逐字节相同。前端构建基线文件 SHA-256 为 `f80a0c2d88709ed81bde995d420b11af93e48ddd254ee82bffcd7ac89c7bd495`，补丁后为 `395c132e0625ee2bca7fda1d322db510e5e10d91189075f54ebf21514aad13a4`。
- 在 [独立工作副本](replay-evidence/work/) 使用 iPhoneOS 17.5 SDK、Apple Clang 21.0.0 编译和链接。`vtool` 确认平台为 iOS、最早版本 17.0、SDK 17.5，架构为 arm64。构建脚本校验并复用 Run 5b 对应的 Rust bridge 归档，runtime ID 为 `e3932f98497f5c94f28bf304284450f0`。链接器提示重复的 `-lobjc`，返回成功。见 [构建日志](replay-evidence/build.log)。
- 以匹配 UUID 的 dSYM 对照两个真实二进制。旧 `submit` 在 `0x47a24` 调用 `buffer`，getter 在 `_surface != nil` 时返回零。新 `submit` 在 `0x47a14` 调用 `surfaceImport`，getter 在 `_surface != nil` 时读取 `_buffer`，随后提交代码读取 `wrapped` 与 `length`、加入范围列表，并保留 `0x4250` 调用。公开 `buffer` 的指令语义一致。见 [旧反汇编](replay-evidence/baseline.disasm.txt)、[新反汇编](replay-evidence/fixed.disasm.txt) 和 [selector 重定位](replay-evidence/objc-selectors.txt)。
- Bundle 解包后逐文件比对通过，Bundle 和内置 Turnip 均通过 `codesign --verify --strict`。独立构建生成 [trust.json](replay-evidence/work/build/adreno-metal-plugin/trust.json)，其中包括新插件的 CDHash。将来打包需要登记所使用插件的 CDHash。见 [签名与哈希记录](replay-evidence/verification.log)。

在已经准备好的独立工作副本中重跑构建时，将 `SDKROOT` 指向归档的 iPhoneOS 17.5 SDK，将 `NMB_PREBUILT_BRIDGE` 指向 `graphics-widgets/work/source/build/adreno-metal-bridge/ios/libadreno_metal_bridge.a.json`，并把 `TMPDIR` 指向任务内的构建临时目录。

```sh
IPHONEOS_DEPLOYMENT_TARGET=17.0 python3 scripts/build-adreno-metal-plugin.py \
  --target ios --ios-sdk "$SDKROOT" --no-replay \
  --translator-source "$PWD/translator" \
  --reuse-bridge --preserve-signed-turnip
```

本次仅在本机读取证据、应用补丁、编译和检查签名，运行范围未涉及 WSL `wt-b2-persist` 或 `UniXNU` 工作树，也未连接平板或运行 fastboot。Safari 像素恢复仍需真机验证。硬件验收需要在同一网页与交互下同时获得两个结果：消费表面触发的 `BoPublish` 计数和字节数增加，原花屏区域恢复。若只观察到全局计数增加，仍需用进程、表面 ID 和画面时间对应到该图层。

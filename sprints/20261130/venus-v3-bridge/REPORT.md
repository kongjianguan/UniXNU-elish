# Elish Venus V3 离线桥接

2026 年 11 月 30 日。V3 增量补丁的 SHA-256 为 `0bac9cba973e894654374b8821b397c598b0d4c27150e22d86e4b79dec67ed06`。WSL 在 304 个文件均通过校验的 Run 3 冻结源码上，依次应用 Stage A、V2AVC、V2HEVC 和 D5500，再执行 `git apply --check --index --whitespace=error`、实际应用和 `git diff --check`。Stage A 沿用前置验证的 `--whitespace=nowarn`，另外三份前置补丁使用 `--whitespace=error`。 [V3 补丁](venus-v3-bridge.patch) · [补丁应用回执](evidence/final/patch-apply.log) · [冻结源码清单](evidence/source.sha256)

## 会话和回调

- `elish_venus_probe_start()` 保留诊断模式 `1/2/3`。`elish-d5500=1` 与可信表面提供者都就绪后，入口调用 `publishD5500()`。诊断和常驻后端共享硬件独占标记，常驻后端支持一个活动会话。诊断优先取得硬件，已有会话期间的第二次打开返回 `kIOReturnBusy`。一次会话期间保持 Venus 电源、SMMU、HFI 队列和会话 DMA 有效。
- `CreateDecoder` 从已授权的共享环复制参数。后端复用 Rockchip D5500 实现的 avcC、Annex B 和长度前缀处理代码，把参数集写入驱动自有缓冲。完成固件启动、HFI 会话创建、缓冲需求和工作区配置、输出缓冲投递后才返回成功。响应填写设备类型 `0x0a`、缓冲数量、宏块尺寸和 4:2:0 色度字段。本服务面向 8-bit 逐行 AVC，最大编码尺寸 `1920×1088`，`HEVCSupported` 保持 `false`。
- `DecodeFrameFig` 工作线程从共享环复制位流，转为完整 Annex B 访问单元，再由 `ElishVenusSession::submit()` 写入驱动自有的 SMMU DMA。常驻 AVC 选择 HFI 解码顺序，每次投递一帧，使用内部单调时间戳对应指定的输出表面。固件只访问驱动私有池。输出由 CPU 从已校验的线性 `OUTPUT2` DMA 按行复制到目标 IOSurface 的 Y 和 UV 平面。
- 成功完成要求三项条件全部成立。输入 ETB 已收到 EBD，同一时间戳的 FBD 已写入两平面，若 FBD 带引用标记则对应地址已收到释放通知。然后执行缓存写回、解除映射、完成描述符，用户客户端再写结果环并发送 `[sequence, status, record_index]`。错误和超时使用现有 HFI 中止路径。销毁或关闭先等工作线程交还会话，再按会话结束、硬件停机、SMMU 解除和 DMA 释放顺序清理。硬件静止或映射回收无法确认时，相关资源保持隔离。

[四项后端操作及表面校验入口](work/implementation/drivers/ElishVenus/ElishD5500Service.h) · [平台会话](work/implementation/drivers/ElishVenus/ElishVenusPlatform.cpp) · [回调与关闭](work/implementation/drivers/ElishVenus/ElishD5500UserClient.cpp)

## IOSurface 归属与绑定

Run 3 的 `NativeLegacyDisplay.cpp` 从已有的 IOSurface 对象取得描述符、尺寸、像素格式、平面数和分配长度。显示用的 `native_legacy_surface_stride` 在特定条件下按四字节像素换算，V3 的 NV12 校验直接使用提供者返回的两个实际平面步长。XNU 的 `IOMemoryDescriptor` 提供 `prepare()`、`map()`、缓存操作和 `complete()`。本次从 C++ 使用点、构建脚本和 XNU 接口确认这些能力，Run 3 内核仅用于核对符号表。 [显示源码用法](evidence/independent/legacy-display-source.txt) · [XNU 描述符接口](evidence/independent/xnu-memory-interface.txt) · [Run 3 表面符号](evidence/independent/run3-surface-symbols.txt)

`installSurfaceProvider(const SurfaceProvider &)` 接收一份常驻操作表。`copyOwned()` 的契约要求提供者在 IOSurface 的归属保护下按任务查询 ID，返回实际所有者、实际 ID 和已保留的对象。桥接层再次检查任务指针、ID 和对象类型，使用 `native_legacy_surface_descriptor()` 持有描述符。`describePlanes()` 提供 Y/UV 平面的真实偏移、步长、样本数和行数。桥接层校验 `420v` 或 `420f`、可见宽高、两平面、每行字节数、平面重叠和描述符范围。映射失败与正常完成共用解除映射及 `complete(kIODirectionIn)` 路径。 [提供者接口](work/implementation/drivers/ElishVenus/ElishD5500Service.h) · [NV12 与缓冲生命周期](work/implementation/drivers/ElishVenus/ElishD5500Bridge.h)

**Run 3 服务发布仍需接入供应方。** 冻结源码和可解析符号提供了对象属性读取，但缺少可验证的任务归属查询及完整平面描述入口。本补丁实现了调用与复核，实际所有权查询和逐平面元数据读取由内核提供者注入。当前 Run 3 中单独设置 `elish-d5500=1` 会记录 `resident awaiting IOSurface provider` 并保持服务关闭。两个提供者操作均为已定义注册接口接收的函数指针，局部链接无需新增 Apple 私有符号。

## WSL 验证

| 验证 | 结果 |
| --- | --- |
| ARM64 交叉编译 | Clang `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`。8 个 ElishVenus 源文件均生成 ARM64 iOS Mach-O 对象，使用 `-Werror` 和 `-mgeneral-regs-only`，0 错误、0 警告、0 DIT 指令。 |
| 局部链接 | `ld64.lld-20` 链接驱动与 7 个周边提供者对象。检查到 6 个强入口，局部链接产物 0 DIT。剩余 328 个内核导入逐项匹配冻结 Run 3 定义，缺失符号为 0。 |
| 桥接 ASan/UBSan | 同任务同 ID 允许，跨任务和 ID 不匹配拒绝。覆盖非 NV12、短描述符、越界偏移、重叠平面、短步长，以及默认关闭门控。三个真实 AVC 访问单元和 FFmpeg 参考 NV12 通过生产会话状态机、平面复制、结果记录和通知顺序逻辑。Linux 使用真实的 `memfd`、`mmap`、`mlock` 和 `eventfd` 验证共享数据、绑定失败清理和通知可见性。 |
| V2AVC、V2HEVC 和 D5500 回归 | 三轮 AVC、三轮 AVC/HEVC 交替、B 帧显示顺序、分辨率切换、旧 DMA 引用和错误恢复通过。参考对比匹配 AVC 24 帧、HEVC 24 帧、B 帧和切换后画面各 12 帧的时间戳及 SHA-256。八项 D5500 ABI 长度、跨进程权限、资源清理和结果环回绕通过。 |

[交叉编译日志](evidence/final/clang24-build.log) · [命令、对象和驱动反汇编](evidence/final/objects) · [链接产物](evidence/final/venus-v3-bridge-link.macho) · [Run 3 导入全量核对](evidence/final/run3-resolved-imports.txt) · [ASan/UBSan 日志](evidence/final/host-test.log) · [四份前置补丁的回归基准](evidence/independent/baseline-regression.log)

`libElishVenus.a` SHA-256 为 `17d1e79a10e01221f9f48b3e049ed1f656be79ea11c149abc6b2c0ac35a6da12`。局部链接产物 SHA-256 为 `89754ae0d4e57ef49389c38f32524036a57647e080562d3fff38ecc3d6f77a5f`。 [对象与产物清单](evidence/final/objects.json)

主机重放使用协议报文和软件参考像素。真实 Venus 中断、固件引用归还时序、IOKit 描述符操作、Mach 回调及 VideoToolbox 画面仍属于设备端验收项。本轮平板访问、`fastboot` 调用及原版 Apple kext 或内核反汇编均为零。

## 隔离与复跑

WSL 根目录为 `/tmp/venus-v3-bridge.C8Mpbm3R`。冻结基线、构建输入和应用完成后用于验证的源码均设为只读，日志及产物写入此根目录下的 `evidence/`。`wt-b2-persist` HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，`UniXNU` HEAD 为 `8542980d02b4d2cc5c32ee3542de1760b2562aac`。开始和结束的 HEAD、Git 状态及暂存和未暂存差异摘要经 `cmp` 确认为逐字节一致，两份记录的 SHA-256 均为 `6038e5f867ea947d93bff59467cd58da261bd4ea60c11990594360e400b1ac86`。 [开始记录](evidence/before.txt) · [结束记录](evidence/after.txt)

在上述 WSL 根目录运行 `bash input/verify-delivery.sh recheck`，脚本会新建 `recheck/` 并从冻结基线重放。 [重放脚本](work/verify-delivery.sh) · [编译和链接验证](work/verify-v3.py) · [主机回归入口](work/regress-v3.sh)

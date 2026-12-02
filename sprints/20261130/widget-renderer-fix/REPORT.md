# Run 5b 桌面小组件排查与修复

## 现场证据与根因

Run 5b 的桌面小组件仍然空白。该轮日志可以确认 GPU 加速器注册和放行规则发布，但缺少 WidgetRenderer 的 GPU 打开结果、插件错误和内存终止记录。当前能确认的缺陷是 **Metal 插件没有优先使用 WidgetRenderer 签名允许的 Chrono 缓存目录**。历史记录证实共享 shader cache 曾被拒绝写入。Run 5b 的空白发生在哪一步，仍需该轮缺失的逐进程运行记录才能确认。

| 线索 | 已核实的结果 |
| --- | --- |
| Run 5b 第 432 行 | `NativeMetalWithhold=apple-families` 和 `NativeSandboxGrantEntitlement=com.apple.security.ts.opengl-or-metal,com.apple.posterkit.provider` 已发布。该行来自 `GpuProbe.cpp` 的加速器注册路径。 |
| Run 5b 第 1575 至 1576 行 | `PosterBoard` 的两条 `[c3-open]` 由 `LegacyDisplayProbe.cpp:332–341` 的 `native_legacy_client_enter` 输出，记录 legacy framebuffer 客户端。完整日志有 12 条 `[c3-open]`，缺少 WidgetRenderer 对这条 GPU 调用路径没有判定价值。 |
| GPU 打开权限 | 21H461 的 `WidgetRenderer_Default` 持有布尔值为真的 `com.apple.security.ts.opengl-or-metal`。它符合 Run 5b 加速器的 entitlement 放行条件。运行时是否读到了该值、请求是否到达该服务、是否成功获得 GPU 连接，归档缺少同一个 PID 的记录。 |
| Shader cache | B2.2 PID 255 和 B2.3 PID 257 均曾被拒绝在 `/private/var/mobile/Library/Caches/org.unixnu.metal.elishshe…` 创建文件。Run 5b 换用了 `org.unixnu.metal.t970`，依次尝试共享缓存、`com.apple.metal/m2v` 和临时目录。全部探测失败时仍会尝试允许无持久缓存的设备初始化。因此历史上的单条缓存拒绝无法证明 Run 5b 的设备初始化失败。 |
| 98 MB 与 corpse | B2.2 第 1809 行和 B2.3 第 1814 行均为 `ActiveSoft 98 MB (non-fatal)`。B2.2 第 1808 行记录生成诊断快照。XNU 的 `memorystatus_on_ledger_footprint_exceeded` 对非致命水位走警告分支，终止进程属于另一条分支。归档没有 WidgetRenderer 的 Jetsam 终止记录，不能把小组件空白归因于 98 MB 限额。 |
| 渲染与合成 | Run 5b 已打包 `0001-graphics-widgets`，包括提交失败时阻止 present 的调整。设备初始化成功后，仍可能在 encoder 创建或表面合成时失败。现有归档缺少同一个 WidgetRenderer PID 的设备返回值、命令缓冲区结果和表面记录。 |

原始记录见 [Run 5b 日志](../hil-run5b-full/run-output-interactive/usb-live.log)、[B2.2 历史日志](../../mac-hil/runs/b2.2-audio/b220000000000004/usb-live.log)、[B2.3 历史日志](../../mac-hil/runs/b2.3-power-ux/b230000000000004/usb-live.log) 和 [Run 5b 构建收据](../hil-run5b-full/review-input/images/build-receipt.json)。Run 5b 交互日志 SHA-256 为 `1a8d55fe592f6963dba57aadce7682857085400f334ef7e0aa324958e128cc57`。

## 21H461 的签名与进程名

从 `iPad7,1` 的 `044-76040-038.dmg` 只读提取 `/Applications/WidgetRenderer_Default.app/WidgetRenderer_Default` 和 `Info.plist`。映像内的 `SystemVersion.plist` 显示 `17.7.11 / 21H461`，映像 SHA-256 `3f99b859c9728379110b66657c7b15285bcb1925ad8b5726542e2cdcf8b1028d` 与原件旁的收据一致。`codesign -d --xml --entitlements -` 提取的 plist 通过 `plutil -lint`。原始可执行文件 SHA-256 为 `5ff4b630f4a9dcc2c62c47d9b8923da1d394bdca0b6fa5854371565755377d15`，CodeDirectory CDHash 为 `a35e2b45d31a6fb038ef0b862540b8aecbead6be`。

| 项目 | 值 |
| --- | --- |
| `CFBundleExecutable` 与完整进程名 | `WidgetRenderer_Default` |
| `CFBundleIdentifier`、CodeDirectory `Identifier` 和 `application-identifier` | `com.apple.chrono.WidgetRenderer-Default` |
| Run 5b `native_sandbox_grant` 的 17 字节名称缓冲区 | `WidgetRenderer_D`，即前 16 个字符加终止字符 |
| `com.apple.security.ts.opengl-or-metal` | `true` |
| `com.apple.posterkit.provider` | 签名中没有此键 |
| `com.apple.chrono.widgetRenderer`、`platform-application` | 均为 `true` |
| `com.apple.security.exception.iokit-user-client-class` | `IOHIDLibUserClient` |
| `com.apple.security.exception.files.home-relative-path.read-write` | `/Library/Caches/com.apple.chronod/` 和 `/Library/Caches/com.apple.chrono/` |
| `com.apple.security.ts.tmpdir` | `com.apple.chrono` |

签名详情见 [codesign 输出](evidence/donor/codesign.txt)、[完整 entitlements](evidence/donor/WidgetRenderer_Default-entitlements.pretty.plist) 和 [系统版本](evidence/donor/SystemVersion.txt)。

## GPU 与 sandbox 的检查顺序

1. Run 5b 的 `GpuProbe.cpp:1428–1431` 为 `AGXAccelerator` 发布两个放行属性。进程名单是 `backboardd,iconservicesagent,Preferences,CollectionsPoster,MobileNotes`。`WidgetRenderer_Default` 由 entitlement 分支覆盖。`kern_exec.c:926–945`、`kern_proc.c:1314–1327,1432–1439` 和历史日志共同印证完整进程名与短进程名的差别。
2. Run 5b 构建配方包含 `patches/xnu/upstream/zzw-native-adreno-sandbox-grant.patch`、`zzwb-native-sandbox-grant-set-properties.patch` 和 `patches/xnu/t970-sandbox-grant-entitlement.patch`。从当轮源码副本提取这三份文件，逐项与 `source.sha256` 校验。该轮配方和内核源码中没有独立名为 `elish-sandbox` 的补丁或启动参数。
3. 编译树 `IOUserClient.cpp:4339–4379` 的 `native_sandbox_grant` 先逐项用 `IOCurrentTaskHasEntitlement` 检查布尔值，再比较进程名。放行适用于此服务的 open 检查和 resolver，`set_properties` 使用同一个函数。用户客户端自己的必需 entitlement 检查以及驱动的连接初始化仍然执行。
4. `NativeAdrenoPublish.cpp:1009–1059` 在驱动内部单独调用 MACF 和 resolver 采集诊断，并记录短进程名。诊断返回值、客户端对象上的 `NativeSandboxGrant` 属性，以及 `IOUserClient.cpp` 的最终打开结果是三个不同的信号。`[c3-gpu-metal]` 的 `op`、`gr` 等为聚合计数。判定 WidgetRenderer 打开结果需要同一个 PID 的 `IOServiceOpen` 返回值或成功连接记录。

对应源码见 [GpuProbe](evidence/source/overlay/package/GpuProbe.cpp)、[Adreno 打开路径](evidence/source/overlay/drivers/Adreno650/NativeAdrenoPublish.cpp)、[LegacyDisplayProbe](evidence/source/overlay/package/LegacyDisplayProbe.cpp) 和 [Run 5b XNU 打开路径](evidence/source/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/.cache/xnu-work/iokit/Kernel/IOUserClient.cpp)。

## J120 Jetsam 条目

使用已有 addon 工具从 Run 5b 实际打包的 `kernel.macho.gpuaddon` 提取 `daemons/com.apple.jetsamproperties.J120.plist`。以下四项与 21H461 原件逐项相等，单位为 MiB。本次无需更改 J120。

| `Version4` 下的精确路径 | 活跃限制 | 非活跃限制 | `JetsamPriority` |
| --- | --- | --- | --- |
| `SystemApp.Override.com.apple.chrono.WidgetRenderer-Default` | `ActiveSoftMemoryLimit=98` | `InactiveSoftMemoryLimit=45` | `150` |
| `Daemon.Override.com.apple.chronod` | `ActiveSoftMemoryLimit=98` | `InactiveHardMemoryLimit=45` | `150` |
| `Extension.Override.com.apple.widget-extension` | `ActiveHardMemoryLimit=31` | `InactiveHardMemoryLimit=31` | `90` |
| `Extension.Override.com.apple.widgetkit-extension` | `ActiveHardMemoryLimit=30` | `InactiveHardMemoryLimit=30` | 该条目未指定 |

证据为 [逐项读取结果](evidence/jetsam-entries.txt)、[Run 5b plist](evidence/Run5b-J120.plist) 和 [21H461 原始 plist](evidence/donor/Stock-J120.plist)。Run 5b plist SHA-256 为 `00e923539d9349c4fd92e521ea9b259ab6230a2a9876816e0cb0d1eb522b0447`。

## 补丁和编译

[widget-renderer-fix.patch](widget-renderer-fix.patch) 应用于已依照 Run 5b 收据应用前置补丁的源码根目录。归档的 `NativeAdrenoMetal` SHA-256 `838065536f37fbf10175f8c321f6e14e1de3e2f2ce7e74ea8d83ea23e92b55ac` 与 Run 5b 镜像一致。按原构建脚本重算 `AdrenoMetal` 源码哈希得到 `165cafe391ef582b67d29227da5c64b411f63cec010fbff0aedb13c5617cf870`，与该插件的 `gpu-build.json` 一致。

补丁只改动 `drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm`。iOS 插件用完整 bundle ID 识别 `WidgetRenderer_Default`，先在系统解析出的 `Library/Caches/com.apple.chrono/org.unixnu.metal.t970` 创建专用缓存，以 `0700` 权限创建末级目录。只有该候选无法打开设备时才继续现有候选，以免在正常情况下先触发共享路径探测。还移除了 Clang 24 报告的只写不读全局变量 `gDiagBits`，原本的 `0x6A00` 诊断事件仍直接用 `bits` 输出。

| 校验项 | SHA-256 |
| --- | --- |
| 补丁 | `5bb19b89413d8a1eedc4774a110237aa2ea22b5b61e5d2ed32f956524866c9c7` |
| 补丁后的 `NativeAdrenoMetalPlugin.mm` | `013aee02070b994ce7797f41923727fdd072ab9ec7fdeebd6dc3dbabb7c7645b` |
| Clang 24 可执行文件 | `24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887` |
| ARM64 Mach-O 对象 | `4edce44fc87fd7c2e1c34d59565fd1fa9b657c8e7aba2c595f0d4a8ab5847f2e` |

在 WSL `/tmp/elish-widget-run5b.u99Bp2Bj/metal` 内应用补丁，再将候选源码、原始源码和 iPhoneOS17.5 SDK 副本设为只读。使用 Clang `24.0.0git`（`58c46bae21181fb4240cf964461bea738d96d50e`）以 `arm64-apple-ios17.0`、`-Wall -Wextra -Werror` 编译实际的 Objective-C++ 翻译单元。最终候选使用原插件的弃用声明选项，无额外警告抑制。基线对照编译单独使用 `-Wno-unused-but-set-global`，对应候选中已删除的 `gDiagBits`。

```text
run5b-plugin exit=0 stdout_bytes=0 stderr_bytes=0
widget-renderer-fix exit=0 stdout_bytes=0 stderr_bytes=0
MH_MAGIC_64   ARM64        ALL  0x00      OBJECT
PASS patch application, two Clang 24 objects with zero diagnostics, protected worktree state identical
```

[完整编译日志](evidence/clang24-build.log) 保留编译参数、对象类型和哈希。[复验脚本](verify-metal-wsl.sh) 可在该 WSL 目录用 `bash verify-metal-wsl.sh` 重跑，`frozen/` 中保留匹配 Run 5b 的插件、GPU 及 GOP 头文件、Vulkan 头文件和生成的 `NativeTurnipShaders.h`。

`wt-b2-persist` 和 `UniXNU` 的 HEAD、Git 状态、工作区差异哈希及暂存区差异哈希在编译前后逐字节一致。验证范围为补丁应用及 Mach-O 对象编译。完整插件链接、重签名、镜像组装与真机显示均未验证。这次没有接触平板或运行 fastboot。现有真机归档仍不足以证明 Run 5b 的故障已经由此补丁解决。

# Elish Venus D5500 服务层离线验证

2026 年 11 月 30 日。补丁 [venus-d5500-service.patch](venus-d5500-service.patch) 的 SHA-256 为 `f34fbc6f640afffda5ec66435e5e33cdf3fb80607b066628730414c92a657e69`。它叠加在 Run 3 冻结源码和 [venus-stage-a-probe.patch](../venus-stage-a-impl/venus-stage-a-probe.patch) 上。Stage A 补丁的 SHA-256 为 `b294947595811548f578b2a5deea4793423c6f27d46956f16d69fae99edb44d8`。D5500 补丁在新的 WSL 副本通过 `git apply --check --whitespace=error` 并完整应用。随后在该树检查 V2 AVC 补丁也可直接应用。[补丁校验值](evidence/patches.sha256) · [应用回执](evidence/patch-apply.log)

补丁包含 `ElishD5500Service.{h,cpp}`、`ElishD5500UserClient.{h,cpp}`、ABI 头文件和主机单测。`scripts/build-elish-venus.py` 将两个驱动对象加入 `libElishVenus.a` 的对象列表。服务发布入口 `publishD5500()` 要求 `elish-d5500=1` 和完整的常驻 Venus 操作表。Run 3 与 Stage A 的组合树缺少此操作表的调用者。当前 V2 AVC 代码的入口是使用固定素材并在完成后关闭硬件的诊断程序。还需要将常驻 Venus 会话和从内核证明 IOSurface 归属的查询接入该入口。仅设置启动参数时，服务仍关闭。[Stage A 平台入口](../venus-stage-a-impl/work/source/drivers/ElishVenus/ElishVenusPlatform.cpp) · [V2 AVC 诊断入口](../venus-v2-session/work/source/drivers/ElishVenus/ElishVenusPlatform.cpp)

## 21H461 ABI 核对

原版来源为 iPad7,1 的 21H461 AppleD5500 220.6.1。原版内核 SHA-256 为 `f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7`，分发表位于 `0xfffffff006eaad20`。主机测试打印驱动实际使用的八组长度，验证脚本逐项与 `stock-d5500.json` 比较。[原版分发表和设备类型](../../team-20261130/graphics-video/verification/stock-d5500.json) · [主机分发表](evidence/host-tests.log)

| Selector | 方法 | 原版及补丁输入 / 输出字节 | 实现 |
| --- | --- | --- | --- |
| `0` | `CreateDecoder` | `0x110 / 0x48` | 宽高为 `+0x00/+0x04`，NAL 长度与参数长度在 `+0x08`，共享环 IOSurface ID 在 `+0xa0`。成功时输出 `+0x08 = 0x0a`。 |
| `1` | `DestroyDecoder` | `0x04 / 0x84` | 等候已接收的工作结束，关闭解码器，解除共享环和图像表面的引用。 |
| `2` | `DecodeFrameFig` | `0x858 / 0x410` | 帧长、序号、图像槽位、位流偏移、结果区偏移分别位于 `+0x00/+0x04/+0x08/+0x10/+0x14`。入队被拒绝时输出 `+0x88 = 1`。 |
| `3` | `MapPixelBuffer` | `0x08 / 0x04` | 输入为槽位和 IOSurface ID，校验对应的任务、ID、对象类型和描述符。 |
| `4` | `UnmapPixelBuffer` | `0x04 / 0x04` | 拒绝释放正在排队或处理中的图像。共享环保留到解码器销毁。 |
| `5` | `SetCryptSession` | `0x18 / 0x04` | 返回 `kIOReturnUnsupported`。 |
| `6` | `GetDeviceType` | `0x04 / 0x04` | 忽略输入值，输出 `0x0a`。 |
| `7` | `SetCallback` | `0x10 / 0x04` | 要求异步唤醒端口，输入为 64 位函数和 64 位上下文。队列空闲时允许更换，并释放旧的端口引用。 |

服务和用户客户端的 IOKit 类名分别为 `AppleD5500`、`AppleD5500UserClient`，连接类型为 `1`。原版 `/arm-io/vxd` 的 `vxd-version=10` 对应设备类型 `0x0a`。SEL 3 与 SEL 4 的原版指令以 `0x81` 为排他的上界，槽位 `0x80` 保留给共享环。分发表、设备类型和原版反汇编属于 21H461 证据。位流解释、结果记录和回调顺序同时参考同版 RK3588 实现。其余保留字节填零。现场调用的字段取值、返回码和回调消费节奏仍需 VideoToolbox 验证。[原版 Map/Unmap](evidence/stock-map.asm) · [原版 CreateDecoder](evidence/stock-create.asm) · [原版用户空间打开路径](../../venus-hwdec/.evidence/dsc-disass-aopen.txt) · [RK3588 同版实现](../../venus-hwdec/.evidence/rk3588/Rk3588VdecD5500.cpp)

## 授权、帧完成和资源释放

- 打开连接时要求当前任务就是连接所有者，进程经过平台签名认证，内核取得的可执行路径为 `/usr/libexec/videocodecd`，且签名同时包含硬解码权限和 `AppleD5500UserClient` 的 IOKit 类权限。每次 selector 调用再次比较当前任务与连接所有者。Run 3 归档的内核保留原版 IOSurface kext，预链接清单中没有原版 D5500 kext。入口也检查已发布的同名服务，只允许成功发布一次。`HEVCSupported` 为 `false`。[原版 launchd 配置](../../venus-hwdec/.evidence/21H461-com.apple.videocodecd.plist.xml) · [原版权限清单](../../venus-hwdec/.evidence/21H461-videocodecd-entitlements.plist.xml) · [Run 3 扩展清单核对](evidence/run3-kext-check.json)
- 内核所有权查询必须交回有效的任务、ID 和已保留的 IOSurface 对象。桥接层要求任务与连接所有者相同，ID 与请求相同，再复用 Run 3 的 `native_legacy_surface_descriptor` 从已验证的对象取得并保留其内存描述符。实际所有权查询和输出 NV12 平面校验由待接入的内核后端提供，服务在这些依赖缺失时继续关闭。[接口约定](work/overlay/drivers/ElishVenus/ElishD5500Service.h) · [调用处](work/overlay/drivers/ElishVenus/ElishD5500UserClient.cpp)
- 共享环要求位流与整个结果区互不重叠。每条结果为 `0x410` 字节，共 32 条，计算偏移时用 64 位地址范围并检查末槽边界。首个接收的帧确定该会话的结果区起点。处理线程先把位流复制到内核缓冲区，成功回调须等后端将图像写入目标并归还固件引用。驱动写入结果后执行内存屏障与缓存同步，再按 `[sequence, status, record_index]` 顺序发送三个 64 位参数。缓存同步或通知发送失败时停止接收新帧，应用销毁解码器后可重新创建会话。
- Run 3 的 XNU 源码显示，任务退出清理在最后一个所有者离开时调用 `clientDied()`，基类再调用 `clientClose()`。关闭时停止接收请求、清除待处理队列并等待正在执行的工作退出，随后关闭解码器、解除环映射、配对描述符的 `prepare()`/`complete()`、释放全部图像引用、回调端口和持有的任务引用。`stop()` 和 `free()` 也调用相同的清理路径。[XNU 进程退出路径](evidence/xnu-task-exit.txt) · [客户端清理及回调实现](work/overlay/drivers/ElishVenus/ElishD5500UserClient.cpp)

## WSL 验证

WSL 目录为 `/tmp/elish-d5500.YIhDDXUh`。Run 3 设备工作树 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。从 Run 3 overlay 仅复制已跟踪文件，校验 `source.sha256` 全部 304 条并将冻结副本设为只读。应用补丁、目标编译和主机单测均在该目录完成。`wt-b2-persist` 和 `UniXNU` 的 HEAD、工作树状态、暂存及未暂存差异摘要在操作前后逐字节一致。本轮未接触平板，`fastboot` 调用为零。[冻结文件清单](evidence/source.sha256) · [开始记录](evidence/before.txt) · [结束记录](evidence/after.txt)

| 验证 | 结果 |
| --- | --- |
| 内核目标编译 | WSL Clang `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。使用隔离副本内的 Run 3 `IOPlatformExpert.cpo.json` 和 `compile_command`，编译目标为 ARM64 iOS 17.0.0，启用 `-Werror` 和 `-mgeneral-regs-only`。两个对象均为 ARM64 Mach-O `OBJECT`，零错误、零警告，反汇编未出现 DIT 指令或 `S3_3_C4_C2_5` 寄存器访问。 |
| 内核符号 | 两个对象之间的定义抵消后，249 个外部符号全部能在 SHA-256 为 `17ee59df8f3540379855581e431e77a15ac519e57757f79f34ed2fc1291f7a3f` 的 Run 3 内核中找到定义。 |
| 主机单测 | WSL Clang `20.1.8` 编译 x86-64 ELF，启用 ASan 和 UBSan，进程退出码为 0。覆盖八种结构长度和越界 selector、权限拒绝、父子进程间的表面归属拒绝、真实 `memfd`/`mmap` 资源释放及重复清理、32 槽回绕、溢出和越界、相邻保护字节以及三个回调参数的顺序。 |

[编译与测试日志](evidence/clang24-build.log) · [服务编译参数](evidence/ElishD5500Service.command.json) · [客户端编译参数](evidence/ElishD5500UserClient.command.json) · [服务反汇编](evidence/ElishD5500Service.asm) · [客户端反汇编](evidence/ElishD5500UserClient.asm) · [未定义符号清单](evidence/xnu-imports.txt) · [产物 SHA-256](evidence/objects.sha256) · [主机命令](evidence/host.command.json)

在该 WSL 目录内执行 `python3.12 -B incoming/verify-wsl.py` 可重跑对象编译、符号核查和主机单测。主机测试运行驱动共同使用的 ABI 判断和资源容器，Mach 回调、IOSurface 所有权查询、真实进程退出时的内核清理，以及 VideoToolbox 硬解和软件解码回归均未运行。V3 验收仍需完成常驻会话与 IOSurface 查询接入，并取得真实回调、图像和应用 A/B 结果。[验证代码](work/verify-wsl.py) · [DAG 验收条件](../dag-next-venus-periph/NEXT_DAG_PLAN.md#venus-硬件解码)

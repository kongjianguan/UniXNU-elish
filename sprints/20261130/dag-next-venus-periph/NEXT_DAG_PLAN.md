> 历史计划。当前依赖、状态和验收条件见 [根目录工程计划](../../../NEXT_DAG_PLAN.md)。

# UniXNU Elish 下一阶段工程计划

目标设备为 Xiaomi Pad 5 Pro（Elish、SM8250-AC），系统为 iPadOS 17.7.11（`21H461`、`iPad7,1/j120ap`）。源码和归档核查日期为 2026 年 11 月 30 日。下文的源码相对路径以 Run 3 的设备树目录为基准。新增文件均明确标为拟新增。

## Run 3 基线

| 项目 | 已有证据和剩余验收 |
| --- | --- |
| 源码基线 | `wt-b2-persist` HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，实际构建树为 WSL `wt-b2-persist/build/sprint-hil-03/candidate/overlay`。本次拉取的 304 个跟踪文件全部通过 Run 3 `source.sha256`，本地快照树为 [run3-tracked-tree.txt](evidence/run3-tracked-tree.txt)。后续补丁基于该树。 |
| 镜像基线 | Run 3 `77fc0b1e65043829509a37a58661468e7905a8439b25773aca7fdc123a999bda`，内核 `17ee59df8f3540379855581e431e77a15ac519e57757f79f34ed2fc1291f7a3f`，配方 `7a114b8116aab72776d1b6b0bd08233b3807fa2f43c3d5a6a442d5476d66f0bb`。以独立审查、暂存哈希与运行回执为准。[Stage 2](../hil-run3-gfx-sensors/stage2-accepted.md#L1) · [Stage 3](../hil-run3-gfx-sensors/run-output/stage3-staging.log) · [已有运行回执](../hil-run3-gfx-sensors/run-output/run-meta.txt) |
| 显示与电源 | 已有 Run 3 串口到 `t=297`，`clients=12 accepted=31 retired=31 copied=0`，`direct=30`，运行器记录 `fastboot_back=True`。Stage 2 验证温控 `90/95/84`、图形四处修复和音频异步功放链。1500 mA 在 Run 2 提流后 29 组中有 24 组净充电，Run 3 也记录配置成功。仍需实测小组件内容、Safari 字体与模糊效果、持续音频输出和睡眠电量。[Run 3 串口](../hil-run3-gfx-sensors/run-output/usb-live.log#L2904) · [Run 3 充电](../hil-run3-gfx-sensors/run-output/usb-live.log#L92) · [Run 2 充电读数](../hil-run2/REPORT.md#L26) |
| 传感器 | 单独运行的 `live-09` 已证明 FastRPC、陀螺仪、加速度计和 ALS 端点识别。Run 3 已读出 SLPI 文件，但第 126 行报告 `failed stage=5 rc=-536870203`。对应 `StDoorbells` 和 `kIOReturnExclusiveAccess`，发生在 PAS 12 和 FastRPC 之前。Run 3 LRA 已读取寄存器，物理振动待验收。[Run 3 失败点](../hil-run3-gfx-sensors/run-output/usb-live.log#L122) · [返回码定义](../../mac-gpu-addon/sdks/iPhoneOS17.5.sdk/System/Library/Frameworks/IOKit.framework/Versions/A/Headers/IOReturn.h#L105) · [LRA 读回](../hil-run3-gfx-sensors/run-output/usb-live.log#L29) · [单线归档](../../mac-hil/runs/b2-sensors/live-09/usb-live.log#L573) |
| 无线和有线 | Run 2 未关联到 AP。Run 4 新增速率表、`IFF_RUNNING` 同步和原生 Wi‑Fi 诊断，预检通过 471 项，真机自动关联仍待验收。另有 USB 62078 socket trace 镜像及运行回执，Finder 信任和应用安装仍需实际完成协议验收。[Run 2 Wi‑Fi](../hil-run2/REPORT.md#L13) · [Run 4 报告](../hil-run4-wifi/REPORT.md) · [USB 存档](../../mac-hil/runs/b2-usb/r3-offline-01/report.md) · [协议诊断](../../team-20261130/usb-apps/README.md#L3) |

## 扩展 DAG

箭头从先决节点指向后继节点。节点名称同时用于下列任务卡和验收记录。`R3` 是冻结的基线。`REL` 汇总各项功能验收，并要求对最终合并镜像执行三阶段发布关卡及整机回归。各条路线的实现和离线验证可以同时进行，未来真机操作统一排队。

```mermaid
flowchart TD
    R3["R3 Run 3 基线"]
    R3 --> VPOWER["VPOWER 保留内存、VideoCC、PAS 9 和 SMMU"]
    R3 --> VHFI["VHFI HFI 驱动和固件版本回执"]
    VPOWER --> V1["V1 真机 SYS_INIT"]
    VHFI --> V1
    R3 --> VFIX["VFIX H.264 和 HEVC 验证素材"]
    R3 --> VABI["VABI D5500 ABI、签名环境和适配器"]
    V1 --> V2AVC["V2AVC H.264 逐帧 NV12"]
    VFIX --> V2AVC
    V2AVC --> V2HEVC["V2HEVC HEVC、重排序和分辨率变化"]
    V2HEVC --> V3["V3 VideoToolbox 和应用 A/B"]
    VABI --> V3
    R3 --> GFX["GFX 图形和小组件人工验收"]
    R3 --> PMERGE["PMERGE 0ca2d0d2 合并和编译"]
    PMERGE --> PEN["PEN 压感、倾斜、P9418 和唤醒"]
    PMERGE --> PNUB["PNUB USB1 提供者 ABI 和中断"]
    PNUB --> PHID["PHID Pogo、键鼠枚举和拔插"]
    R3 --> IPCC["IPCC ADSP 与 SLPI 共用中断"]
    IPCC --> SENS["SENS PAS 12、FastRPC、运动和 LRA"]
    R3 --> ALSPROTO["ALSPROTO SSC 订阅、标定和 CoreBrightness ABI"]
    SENS --> ALS["ALS 双光感和自动背光"]
    ALSPROTO --> ALS
    R3 --> ABAS["ABAS 声学基线、8 路功放、APR 时间点"]
    ABAS --> ALOW["ALOW 5 ms 周期、队列控制和声学验收"]
    ABAS --> MIC["MIC 板级麦克风和双工"]
    R3 --> TOUCH["TOUCH GPIO39 中断和十指生命周期"]
    R3 --> WIFI["WIFI 自动加入、流量及断线重连"]
    WIFI --> LOC["LOC 真正的 Wi-Fi 定位"]
    R3 --> SLEEP["SLEEP 蓝牙会话、熄屏与待机电流"]
    WIFI --> SLEEP
    SLEEP --> ALS
    R3 --> USB0["USB0 跟踪 62078、Pair 和 StartSession"]
    R3 --> DATA["DATA 安全持久化和重启读回"]
    USB0 --> APP["APP 自有签名 IPA 安装和启动"]
    DATA --> APP
    PHID --> EXT["EXT Pogo、USB-C、蓝牙外设矩阵"]
    SLEEP --> EXT
    APP --> GAME["GAME 音游端到端验收"]
    TOUCH --> GAME
    ALOW --> GAME
    GFX --> GAME
    WIFI --> GAME
    V3 --> REL["REL 最终镜像三阶段发布和整机回归"]
    PEN --> REL
    EXT --> REL
    ALS --> REL
    LOC --> REL
    MIC --> REL
    GAME --> REL
```

离线工作顺序为 `IPCC`、`VPOWER`、`VHFI`、`PNUB` 同时开工，`ALSPROTO`、`ABAS`、`TOUCH`、`USB0` 按各自输入准备。`VFIX` 的素材、`VABI` 的接口代码以及 `PMERGE` 的源码合并和对象编译已交付。未来允许启动时，优先关闭 Run 3 的 `IPCC → SENS` 阻断，并安排互相独立的 `V1`、`PEN` 和 `PNUB → PHID` 镜像。`ALS` 可在 `SENS` 后验证采样，待 `SLEEP` 完成再验收恢复和自动调节全流程。`GAME` 使用已分别通过 `TOUCH` 和 `ALOW` 的候选衡量组合时延。

## Venus 硬件解码

[蓝图](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md) 已提供 `ElishVenusProto`、共享队列、NV12 布局和部分 HFI 会话包。Run 3 跟踪源码中尚无 Venus/AppleD5500 实现。`ElishVenusProto.h:112–144` 的 `Platform` 和 `VideoDecoderBridge` 仍需 XNU 实现，`ElishVenusProto.cpp:452` 起的会话状态机以单会话为单位。Sheng 的 `drivers/QcomIris/kernel/{VtHost,VtParavirt}.cpp` 可供参考 XNU/IOSurface 接线，协议使用 SM8250 的 HFI 6xx / IRIS2。

| 节点 | 离线施工和输出 | 真机通过条件 |
| --- | --- | --- |
| `VPOWER` | 在隔离设备树拟新增 `drivers/ElishVenus/ElishVenusPlatform.cpp`。复用 `package/QcomMdt.{c,h}`、`package/QcomScm.h:9–19`、`package/ElishRpmh.cpp`、`package/ElishAppsSmmu.h:12–36,57–90` 和 `kits/ArmSmmu4K`。从 [原厂 DTS](../../b13-work/source/elish-active.dts#L7291) 和 [启用顺序](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L42) 固定保留区、寄存器窗口、时钟和 DMA 约束。输出固件来源、分段边界、UEFI/XNU 页归属以及供电和回退顺序检查。 | 独立记录供电、GDSC、时钟、复位和两个 SID 读回，PAS 9 安全世界状态码与传输状态码都可归因，结束后确认硬件静止再归还内存和路由。 |
| `VHFI` | 把已验证的 `ElishVenusProto` 放入同一驱动模块，接入 XNU MMIO 映射、可用于 DMA 的队列、`armcpu_spi_attach`、串行工作循环和截止时间。以 `scripts/build-elish-audio.py` 的目标编译/归档方式新增 `scripts/build-elish-venus.py`，在 [Run 3 构建入口](../hil-run3-gfx-sensors/build-sprint.sh#L61) 对应的设备构建配置中声明归档及强入口，检查配方输入和产物。 | `CTRL_INIT` 成功，三个队列及 SFR 可读，GIC INTID 206 的实际中断与回复对应，`SYS_INIT_DONE` 错误码为零，`SYS_PROPERTY_INFO` 记录固件版本。结束和重试时 DMA 归属可查。 |
| `V1` | 合并 `VPOWER` 与 `VHFI`，预检检查 ADT、保留区、固件内容、强符号、无未定义引用和无 DIT。用默认关闭的板级开关控制探针。 | 单独启动诊断镜像，保存 PAS `INIT_IMAGE`、`MEM_SETUP`、`AUTH_AND_RESET`、关停结果及 HFI 首次响应。保存 APPS SMMU 的相关 SMR、CB、错误寄存器并确认 USB0、UFS 和 GPU 无回归。 |
| `VFIX` | [视频素材](evidence/video-fixtures/SHA256SUMS)已生成，H.264/HEVC 码流的可见尺寸为 320×180，`ffprobe` 报告编码高度分别为 192 和 184。归档 MP4、Annex B、帧哈希与 FFmpeg 版本。 | V2/V3 读取同一批素材和校验文件。 |
| `V2AVC` | 在同一驱动模块拟新增 `ElishVenusSession.cpp`，实现输入与输出池、固件引用、EBD/FTB、EOS、超时和释放。按 HFI `SESSION_INIT`、参数/缓冲需求、内部缓冲区、load/start/submit/drain 顺序。采用 UBWC 参考帧、线性 NV12 OUTPUT2；先把输出写入驱动自有 DMA 页，逐行核对有效区域及两个平面的长度。 | 逐帧对照 [H.264 软件参考](evidence/video-fixtures/avc.frames.sha256)，24 帧、PTS、EOS、校验和、保护字节和提交/返回计数一致。执行三次关闭和重开。 |
| `V2HEVC` | 复用会话驱动，为 HEVC Main 8-bit 增加真实 SPS/PPS/VPS 和格式配置。补齐退场、排空、错误恢复、B 帧重排序、分辨率变化和引用释放。使用已有协议代码和 FFmpeg 封装工具。 | [HEVC 软件参考](evidence/video-fixtures/hevc.frames.sha256) 逐帧一致，连续切换和三次关闭重开通过。另用实际 B 帧、分辨率变化素材验收这些分支。Main10、VP9 和受保护内容按各自格式与资格另立门槛。 |
| `VABI` | 本次交付 [D5500 ABI 补丁](venus-d5500-abi.patch)。拟在驱动模块新增 `ElishD5500Service.cpp` 和 `ElishD5500UserClient.cpp`，参考 [原厂证据](../../team-20261130/graphics-video/verification/stock-d5500.json) 和同版 [RK3588 适配器](../../venus-hwdec/.evidence/rk3588/Rk3588VdecD5500.cpp)。在独立的 ABI 分支安排授权调用者、IOSurface 所有权、共享环、异步回调及退出清理审查。 | 使用实际进程记录服务打开、解码各步骤命中的 selector 和返回结构，单独验证加密接口的清晰拒绝。确认每个回调对应真实 Venus 完成，进程退出时有序释放映射，其他任务的表面和未授权打开按预期拒绝。 |
| `V3` | 让同一内核只发布一份 `AppleD5500`/`AppleD5500UserClient`，使用连接类型 `1`。隔离原版 Apple VXD 硬件驱动的匹配以避免竞争。H.264 能力由 V2AVC 证明，`HEVCSupported` 由 V2HEVC 证明。核对 `H264H8.videodecoder` 到 `videocodecd` 的实际路径和签名，限定项目侧 IOKit 授权范围。 | VideoToolbox 用 `RequireHardwareAcceleratedVideoDecoder` 创建会话、`UsingHardwareAcceleratedVideoDecoder` 为真、逐帧结果与 V2 相同，并通过实际 IOSurface 显示。相同内容、分辨率、亮度、温度与三轮时间窗做软件/硬件 A/B，记录 CPU 核时、帧率、掉帧、功耗和发热。先用本地 H.264 与 HEVC，再用真应用播放。 |

`VPOWER` 需要落实四个边界。

1. Venus 窗口 `0x0aa00000/0x100000`，PIL 子窗口 `0x0aab0000/0x2000`，GIC SPI `174`、INTID `206`。完整保留 `[0x86e00000,0x87300000)`，尾端紧邻 CVP 的音频 DMA 区。将整个区间从 UEFI 与 XNU 可分配页清单排除，并检查 ADT、内核和实际物理布局。 [设备树](../../b13-work/source/elish-active.dts#L37972) · [资源映射](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L24)
2. 读取 `0x0abf0000` VideoCC 和 `0x00100000` GCC，用过往 SM8250 电源代码保持寄存器其他位。按蓝图取得 MMCX/MX 和互连票，核定 MVS0C、MVS0 GDSC、AHB、AXI0 和分支/复位时序。安装并核对映射后才认证固件，关闭时先停止 DMA 再撤销这些资源。 [时钟与 GDSC](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L51)
3. 从已存档的本机原厂镜像提取 `venus` MDT/MBN 与存在的分片，输出相对路径和逐文件哈希。可独立核查 Linux 参考 `vpu20_p4.mbn`，大小 `1980084`，SHA-256 `a66e86e34dc69a870fe631c73ed4a93d9fcfea6f3f2a4ac02cb118cb505bbbb2`，重定位页跨度 `0x500000`。该参考的目标机接受情况待 PAS 回执。拟在 release addon 放置 `firmware/venus/`，使用有界固件读取和同构建凭据。保持签名区和 SCM 元数据，根据相对 `0x0f500000` 的段地址装载、清零 BSS、清理缓存。按 `INIT_IMAGE → MEM_SETUP → AUTH_AND_RESET` 执行，释放前 `SHUTDOWN`。 [原始固件记录](../../venus-hwdec/.evidence/venus-firmware-elf.txt) · [PAS 流程](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L36)
4. 在 `elish_smmu::Guard` 内动态查找并一次安装精确 SID `0x2100`、`0x2500` 到同一独立 context bank，S2CR 先于有效 SMR，读回并同步 TLB。按 `ID2` 决定 4 KiB 页表的地址宽度，HFI IOVA 位于 `[0x25800000,0xe0000000)`。队列区域 `0x300000`，按 XNU 和 SMMU 的实际页大小映射完整 DMA 内存。记录退出时清理和恢复验证。 [SID 清单](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L74) · [HFI 寄存器](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L96)

D5500 选择器 `0..7` 的结构字节数依次为 `0x110/0x48`、`0x04/0x84`、`0x858/0x410`、`0x08/0x04`、`0x04/0x04`、`0x18/0x04`、`0x04/0x04`、`0x10/0x04`。原厂 `/arm-io/vxd` 包含 `vxd,t8011`、`vxd,s5l8920x` 和 `vxd-version=10`。选择器 6 忽略输入，输出设备类型 `0x0a`，`CreateDecoder` 在输出的 `+0x08` 写相同值。实际桥接驱动还要核定 `DecodeFrameFig` 的长度、结果环偏移与槽位，在写出结果后发送异步 `[sequence,status,record_index]`。iPadOS 消费者和 Venus 固件各自持有的帧引用须分别追踪。优先用同版 `videocodecd` 与 `H264H8` 走 D5500；`videodecodeservice.xpc` 的类允许列表需要单独判断。 [21H461 原版取证](../../team-20261130/graphics-video/README.md#L38) · [系统进程和 ABI](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L172)

## 外设

| 节点 | 离线施工和输出 | 真机通过条件 |
| --- | --- | --- |
| `PMERGE` | [peripherals-merge.patch](peripherals-merge.patch) 叠加在 Run 3 冻结树上。合入笔、P9418、Pogo、电源、HID、USB1 初始化和构建入口。`board.toml` 的 `/chosen/elish-peripherals` 为 `u32`，默认 `0`，位值 `1` 选择手写笔，`2` 选择 Pogo。 | 对象编译已通过。完整镜像发布前重编译并链接受影响归档，验收实际 ADT 属性、基准引导参数字节数、强符号、`NOUNDEFS`、信任与发布指纹。 |
| `PEN` | `drivers/NovatekNT36523/{NovatekNT36523,ElishStylus,TouchState}.cpp` 处理 79 字节触控与笔输入，`drivers/ShengHidInput/NativeHidInput.cpp:159,571` 发布十指及笔 ID `11`，`package/ElishPenCharger.cpp` 与 `package/ElishPowerI2c.cpp` 处理 SE8/P9418。始终检查 GPIO 47/22 和电源策略撤销顺序。 | 使用位值 `1`，实际手写验证悬停、落笔、抬笔、压感、倾斜、手掌和十指共存。记录磁吸充电、过流保护和分离后的 GPIO 47 再 22 关断读回，检查睡醒和原有 USB 充电。 [触控和充电前置核查](../../b27-research/phase2-kbd123-periph-precheck.md#L70) |
| `PNUB` | `drivers/QcomDwc3Host/QcomDwc3Host.cpp:591–665` 已映射 USB1 `0x0a800000`、HS PHY `0x088e4000`、切 host role 并在共用锁内准备 SID `0x20`，预留 GIC SPI `138` 即 INTID `170`。从 21H461 原版 `AppleUSBXHCI` personality 和 donor ADT 提取 `AppleEmbeddedUSBNub` 创建时机、资源索引、必要属性和电源回调，跟踪 `AppleNubT8011USBXHCI::start`、`probe`、中断和休眠路径。拟在 `QcomDwc3Host` 模块加入 ABI 已核实的提供者与创建入口。 | 提供者按 `usb-xhci,t8011` 发布并被 Apple 驱动接管，确认 IRQ 计数、读取与写入时间点、设备枚举和实际 DMA 无故障。拔除时先停止 Apple 控制器并等完成，再撤销映射、SMMU、PHY 和电源。 [匹配备忘](../../mac-hil/runs/b2-periph/offline-01/donor-xhci.log#L1) · [控制器 ABI 参照](../../b27-research/storage-evidence/t970-usb/docs/usb-plan.md#L112) |
| `PHID` | 用 `package/ElishPogo.cpp` 的 GPIO 83 与电源状态机验证低功耗通知、键盘报告和拔除释放。根据实际枚举路径协调原生 `IOUSBHostHIDDevice` 与已有键盘报告桥，对同一物理事件只发布一次。 | 使用位值 `2`，验证 Pogo 的枚举、连续按键、多键、快速拔插、休眠恢复和修饰键释放。使用位值 `3` 复测笔/键盘共存，USB0 SID `0x0` 的 CDC 或 Apple mux 模式持续可用。 |
| `EXT` | 从 `PHID` 扩展到 USB-C 主机角色与蓝牙 HID。USB-C 以 [USB0 角色切换调查](../../b27-research/storage-evidence/t970-usb/docs/usb-plan.md#L151) 为入口，按 Elish 板级 Rp/VBUS 和数据角色确认具体实现。蓝牙沿用现有 QCA6390 控制器和蓝牙服务。 | Pogo、USB-C、蓝牙各记录键盘和到手设备适用的鼠标事件、重连、睡醒及长按释放。验证 USB-C 在外设主机与电脑连接两种角色间切换，复验充电和互不干扰。 |

原厂的 host personality 位于 `com.apple.driver.usb.AppleUSBHostT8011`，父级 USB 仲裁器位于 `com.apple.driver.AppleT8011USB`。`/arm-io/usb-complex/usb-xhci` 的 donor `reg` 为相对 `0x00400000/0x10000`，带八个原厂中断条目、`port-count=2`、`publish-criteria=36` 和 `usb3host_setting`。用反汇编确定这些字段何时被读、哪些是索引、哪些是苹果硬件专用资源，然后提供 Elish 的资源。`IODeviceMemory`/中断传递、Apple 专用时钟、DMA 及寄存器调用是 `PNUB` 的离线通过条件。核实 `routeSmmuBypass()` 与系统分配器、DMA 掩码和缓存规则的兼容性。需要翻译时，通过同一 SMMU Guard 为 SID `0x20` 构建有界上下文。当前补丁保留控制器的 `provider=deferred` 标记。 [本次提取的 ADT 与 personality](evidence/stock-j120-xhci-abi.json)

## 传感器与自动亮度

| 节点 | 离线施工和输出 | 真机通过条件 |
| --- | --- | --- |
| `IPCC` | Run 3 `package/T970Adsp.cpp:119–131,469–485` 和 `package/T970Sensors.cpp:115–128,765–777` 都读取/清除 APPS IPCC 队列并注册 INTID `261`。编译所用 `candidate/uniXNU-core/drivers/ArmCpu/ArmCpu.cpp:1293–1300` 对重复 INTID 返回 `kIOReturnExclusiveAccess`。以已有 `t970_ipcc_forward` 工作方式为入口，实现独立于子系统启动顺序的单一注册和清除点。分别按 LPASS、SLPI 的 client/signal 分发 SMP2P/GLINK；AOSS 的 QMP 通知及共享 mailbox 访问按事务归属串行。检查 ADSP 独立、SLPI 独立、并行启动、撤销及失败路径，确认释放时没有仍在执行的回调。 | 组合镜像只注册一次 INTID 261，保存分发计数和两个 DSP 首个回复，保留 APR 音频，同时 SLPI 越过 `StDoorbells` 并收到 SMP2P。若再次失败，保留首条错误和具体 client/signal。 |
| `SENS` | 用 `T970Sensors.cpp:792–864`、`T970FastRpc.cpp:205–275,347`、`ElishSlpiFiles.cpp` 检查 PAS 12、`listener-init2` / `listener-next2`、原厂配置读取和写入隔离。保留 `ElishSlpiDma.cpp` 的共用 Guard 和动态 CB 选择。LRA 初期继续 `ElishHaptics.cpp` 的只读探针，另按 P/N 和原厂设置验证持续时间、幅度与安全状态。 | PAS 12、FastRPC attach、正常 SSC 样本与音频、无线同时工作；SMR/CB 记录可逐设备核对。实测方向更改使 UI 旋转，实测触发 LRA 有物理振动且状态恢复。 |
| `ALSPROTO` | 在 `T970Sensors.cpp:382–489,579` 现有 ALS 身份探测上，用 `T970Ssc.{c,h}` 新增按 SUID 分发的前后照度及 CCT 订阅。收集 `NAME/VENDOR/TYPE/STREAM_TYPE/RATES/RANGES`，按返回值发 `513` 或 `514`。标准事件 `1025` 的 `data[0]` 是 lux、`data[1]` 是 ADC；CCT `882` 的字段 10 是 lux。保留采样时间，拒绝无效和不可靠样本。用原厂四份 JSON 和 `sns_*.proto` 核对单位、来源与标定数据。与同版 donor HID/CoreBrightness 证据核对 usage、属性与 `UInt32 level` 编码。 | 收集真机端点的实际流模式、采样频率和标准/CCT 数据；遮挡与照亮前置 `tcs3701`、后置 `rohm_bu27030_back` 各自应有相应变化。 [原厂配置、协议及验收](../../mac-hil/runs/b2-sensors/phase2-slpi-als.md#L19) |
| `ALS` | 拟新增一个内建设备的 `IOHIDEventService`，从 `ALSPROTO` 接收已核对单位的前置数据，使用转换后的采样时间发布 ambient-light 事件。后置数据供独立校验。复用 `package/ElishBacklight.cpp:131–147` 的 `AppleARMBacklight` `setProperties` 与 KTZ8866 写入；由 CoreBrightness 决定亮度。 | 确认 CoreBrightness 匹配前置服务。自动亮度开启时，关联 lux、`backboardd` 请求及 KTZ8866 读回，手动拖动滑块仍能控制亮度。关闭自动亮度后，遮光期间由手动设置控制。唤醒后重新采样，陀螺仪、加速度计和旋转仍工作。 |

## 音游、触控和声音

| 节点 | 离线施工和输出 | 真机通过条件 |
| --- | --- | --- |
| `ABAS` | `package/T970AudioAbi.h`、`package/T970Audio.cpp:897–929,1105,1321–1366`、`package/T970Apr.c`、`hal/T970AudioPlugIn.c:126,321–324,646` 加入有界单调时钟测量。Run 3 的基线为 48 kHz、480 帧/10 ms、最多 4 个 outstanding，当前 `lead_frames` 约 300–500 ms。测量事件、`WriteMix`、入环、APR 写入/完成、AFE 及声学起点。 | 校准 19.2 MHz 时间换算，用外部声学测量记录冷启动和稳定播放的真实延迟。逐只确认八个 CS35L41 输出、左右相位、保护和同类单元的平衡。 `WRITE_DONE` 是 APR 证据，声学延迟由外部探头记录。 |
| `ALOW` | 将 HAL、共享环和 DSP 使用周期统一为协商值。按真实 callback 间隔和 DSP 提前量实现周期所有权、时间水位、迟交计数、token/slot/generation 校验、停止清理；把功放读写移出 PCM 的期限路径。用 `240` 帧即 `5 ms`、四个 outstanding 作为验证配置，测量结果符合后尝试 `40–60 ms` 写入提前量。若 DSP 旧模式达到不了目标，用原厂路线核对 ASM `0x10000000`、ADM `0x2000` 与对应矩阵/拓扑成套验证。保持 RX `0x9020` 的 48 kHz TDM 配置。 | 稳定播放 `WriteMix` 到声学输出中位数 ≤50 ms、p95 ≤60 ms，记录 p99；组合负载期间零欠载、迟交、陈旧 DMA 完成、DSP/SMMU 错误和时间轴跳转。记录不同游戏的实际 HAL 回调大小和声音延迟。 |
| `TOUCH` | `drivers/ElishUfs/ElishUfs.cpp` 的 `elishTouchWorker` 当前轮询 GPIO 39。根据原厂 DTS 建 TLMM 南区 `0x0f527000`、共享 SPI 208、GIC INTID 240 的中断路径；现有 SPI `19.2 MHz` 和主线程读取保留。移动 `TouchState.cpp` 到 `NativeHidInput.cpp` 的同步投递边界，队列中保存报告顺序与身份生命周期。满十指换组按旧组抬起、新组按下依次发布。 | 至少 1000 个触点，IRQ 到成功 HID p95 ≤1 ms、p99 ≤2 ms，另记录接触到 UIKit。确认十指、复用 ID、全组置换、笔 ID 保留及无丢失抬起。归档约 120 Hz；240 Hz 需对应面板固件模式和真实 IRQ/报告数量。 |
| `MIC` | 根据实际原厂 mixer 配置和 DTS 判定 Elish 的麦克风、供电、引脚和 AFE，复用 `T970Apr.c` 的可用 capture 命令，建立独立 TX COPP、ASM 会话、DMA 及时间轴。`T970AudioService.cpp` 和 HAL 的 `gIn` 只在有效输入流已准备好时发布，按实际采集需求供电。 | 标准录音应用记录 60 秒真实输入，验证录音权限允许/拒绝、双工时钟漂移、零欠读和过载、退出后停止采集。 |
| `GAME` | 用经过签名和安装验证的真实应用，固定图形、触控、音频计时方法与各游戏设置，记录热负载、帧率和按键声音。 | Phigros、Arcaea、Muse Dash 各连续运行 300 秒，另做 30 分钟 GPU、Wi‑Fi、十指触控和音频混合压测，包含路线中断和恢复。按应用记录输入至声音的端到端结果、计数和实际操作录像或屏幕证据。 |

[音游设计与详细门槛](../../phase2-designs/RHYTHM_LOWLATENCY_DESIGN.md)给出 GPIO 中断、十指报告格式、八颗功放的映射、低时延路线和麦克风的代码依据。`ABAS → ALOW` 用真实的 DSP 队列时间和回调间隔决定提前量，避免只缩短每个周期却仍保留过长的总缓冲。48 kHz 立体声由两个 PCM 时隙分别向四个扬声器供给。

## 日用和发布里程碑

| 节点 | 离线施工和输出 | 真机通过条件 |
| --- | --- | --- |
| `GFX` | 冻结 `graphics-widgets/patches/0001-graphics-widgets.patch`、Metal/Turnip 二进制和信任记录。保留各进程 `NativeAdrenoMetal.trace/state-<pid>.log`，测量帧耗时和内存。 | 手工确认 Safari 文本和控制中心模糊、主屏幕五种小组件可见且刷新、持续滑动与应用切换；关联实际进程、样本截图、GPU 故障、内存与 DPU 退休帧。 [图形验收路径](../graphics-widgets/REPORT.md#L226) |
| `WIFI` | 使用 `T970WifiNet.cpp` 和 Run 4 `native-source/`，比对 `ifflags`、能力、扫描事件、`wifid` 自动加入决定及关联和 DHCP。Run 4 的 `wifi-prefs-summary` 已签名，需配置获准的来宾调用和有界串口输出，再用摘要匹配目标网络。 | 已保存的 WPA2 2.4/5 GHz SSID 在冷启动自动加入，产生真实关联、DHCP、DNS 和 HTTPS。再验收断线、恢复和流量并发。 [第二轮诊断](../wifi-autojoin-r2/REPORT.md) · [Run 4 打包](../hil-run4-wifi/review-input/images/pack-receipt.json) |
| `LOC` | 根据 `elish-launchd-policy.patch` 的合并生效策略独立控制 `locationd`，在 `T970WifiNet.cpp:630–655` 追踪发起者、扫描代次和年龄。核对同版 `locationd` 代码签名/权限和扫描结果结构；检查并发 `gScanCursor`。 | Maps、Weather、Safari/测试客户端获得和本轮请求时间对应的 Wi‑Fi 定位，记录精度、两地点与无线关闭对照，以及后台 CPU、进程稳定性和扫描次数。 [定位设计](../../phase2-designs/LOCATIOND_WIFI_DESIGN.md#L39) |
| `SLEEP` | `package/T970Bluetooth.cpp:796–852` 与 `build/QcaBluetooth/src/qbt_transport.c` 将 500 ms grace 归属到断开会话，滚动 session ID 区分已接新连接和控制器就绪。按归档实现 KTZ8866 熄屏码、DPU 停止/恢复、触控空闲、Wi‑Fi IRQ 和待机扫描。长期跟进 Hall 唤醒中断、DVFS/WFI 和 DDR/NoC 票；IFPC 等 CP 状态和 fenced WPTR 有证据后单独验证。 | 快速开合盖和电源键休眠恢复、蓝牙重连/键鼠和 Wi‑Fi 并发。记录唤醒原因、后台扫描、屏幕读回及外部测量的待机电流；保持 UFS/显示/图形无故障。 [睡眠和合盖调查](../../sleep-power-audit/SLEEP_POWER_LID_AUDIT.md#L25) |
| `USB0` | 用已有 `d0868d7b` trace 和相邻源码，逐请求关联 `Connect → QueryType/GetValue → AppleUSBDeviceMux → lockdownd → Bulk IN`，核对跟踪强符号与挂钩点。保持 FSID 处理仅作用于 `lockdownd`，检查 v4 Data 读回。 | Mac 收到 `com.apple.mobile.lockdown` 和 21H461 身份，系统信任后正常 Pair、验证配对、StartSession 和安装代理服务。 [USB0 跟踪镜像](../../mac-hil/runs/b2-usb/r3-offline-01/report.md) · [现有缺口](../../team-20261130/usb-apps/README.md#L3) |
| `DATA` | 沿用 `drivers/ElishUfs/{ElishUfs.cpp,PersistOverlay.h}`、`scripts/verify-b2-persist.py` 和当前已批准的数据窗口。准备容量、刷写边界、两个边缘哨兵、GPT 及原厂分区读写审计，建立保留文件的重启前后校验表。 | 在另行批准的 Run 3 派生持久化模式中，已有 Data、配对记录与测试应用标记跨重启读回，分区表校验和保持一致，所有写入位于批准窗口。 [持久化边界](../../b27-research/elish_safe_persistent_data_and_ipa_plan.md#L25) |
| `APP` | 复用 [自有应用](../../team-20261130/usb-apps/InstallProbe.m)，用包含对应 UDID 的受信开发或 Ad Hoc 签名生成可检验的 IPA。记录包 ID、版本、签名和 provisioning profile，使用现有安装服务。 | 安装代理报告 `Complete`，以正确的 ID 启动，写标记并在重启后读回。再验证用户有授权的音游应用及其资源和初次启动。 [安装验收](../../team-20261130/usb-apps/README.md#L35) |
| `REL` | 冻结所有源提交、补丁 SHA-256、SDK/固件与镜像配方。`verify-release-invariants.py` Stage 1 过零阻断，新会话 Stage 2 明确通过，Stage 3 打包和入队前复查完全相同的候选镜像。复核遗留的 11 项文本修正、内核指纹、ADT、启动参数、Data 种子、trust cache、launchd 和 addon 白名单。 | 在授权窗口内按现有锁顺序临时启动。归档系统启动、首个可交互画面、帧退休、各功能日志和独立返回回执。组合测试温控、充电、待机、音频、图形、网络、USB 和 UFS 数据完整性。 |

## 本轮补丁及可复跑验证

| 文件或结果 | 验证 |
| --- | --- |
| [peripherals-merge.patch](peripherals-merge.patch) | SHA-256 `e9a500000f575bb26b37d23d1a19bf7dfaeef76a96bc2270d4a6ffd284656acf`，27 个文件。在独立的 304 文件原样副本上运行 `git apply --check --index --whitespace=error`，随后实际应用，针对冻结树的 `git diff --check` 通过。三个重叠处有明确合并结果。`ElishUfs.cpp:1780–1782` 保留 LRA 并增加笔/键盘启动，`ButtonProbe.cpp:398,412` 同时保留 USBIN 1500 mA 和 P9418 DCIN 控制，`ButtonsCore.h` 同时保留两个独立声明。 [本地应用记录](evidence/git-apply-check.log) |
| Clang 24 目标对象 | WSL `/opt/unixnu-linux/llvm/bin/clang-24` 为 `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。复用 Run 3 `IOPlatformExpert.cpo.json` 和构建脚本中的 `compile_command`。13 个 iOS ARM64 Mach-O 对象通过，检查了 DIT 和入口符号，包括 `QcomDwc3Host`、`ElishUfs`、`ButtonProbe`、`NativeHidInput`。完整镜像链接、xHCI 提供者接管及物理外设仍需按对应节点验收。 [构建日志](evidence/clang24-build.log) · [对象凭据](evidence/clang24/build/objects.json) · [原树前后状态](evidence/clang24/after.txt) |
| [venus-d5500-abi.patch](venus-d5500-abi.patch) | SHA-256 `1bce2bb9b7651945d5b4e27c19cd2e44c0a27c71fce32e4634815fa026f8d36f`。应用对象是 `venus-hwdec/ElishVenusProto.{cpp,h}` 的隔离副本。新增 `ElishD5500Abi.h`，把选择器 0 和 6 的设备类型集中于同一来源；HFI 版本处理校验属性编号、数量和 128 字节边界，提供有界字符串给后续 V1 日志。重新提取的 stock JSON 与归档逐字节一致，ABI 输出匹配原版，iOS ARM64 编译和现有 UBSan 12 万条命令往返通过。新版本回执的实际固件输入留在 `V1`。 [ABI 结果](evidence/venus-d5500-abi.json) · [离线日志](evidence/venus-replay.log) |
| [视频素材及 SHA-256](evidence/video-fixtures/SHA256SUMS) | 每种编码 320×180、30 fps、24 帧、8-bit 4:2:0。`.mp4` 用于 VideoToolbox 与 D5500；Annex B 用于裸 HFI。FFmpeg 软件解码为 `yuv420p` 并输出逐帧 SHA-256。比较时按可见宽高去掉行填充并将 NV12 UV 解交错，使用一致的像素顺序、时间戳和色彩范围。 [素材生成脚本](build-venus-fixtures.sh) · [验证记录](evidence/venus-fixtures.log) |

在本目录重跑 Venus 离线验证。使用能运行原厂提取脚本的 Python 3.11+、`jq`、Clang、归档的 iPhoneOS 17.5 SDK，以及带有 `libx264` 和 `libx265` 的 FFmpeg。

```sh
bash verify-venus.sh
fixture_output="$PWD/work/video-fixtures-replay"
bash build-venus-fixtures.sh "$fixture_output"
```

在 WSL 构建机的隔离目录放入 `peripherals-merge.patch`、`verify-peripherals.sh`、`compile-peripherals.py` 和 `evidence/source.sha256`（放在脚本旁）。重放会从 Run 3 复制跟踪文件，对原输入只读，并把临时文件放在新建的重放目录。

```sh
bash verify-peripherals.sh /home/misaka/workspace/unixnu-elish-build
```

本次工作只读取已归档的真机材料，所有新验证在本机或构建机隔离目录完成。`wt-b2-persist` 的 HEAD 与 Git 状态、UniXNU 核心的暂存与未暂存差异 SHA-256 在 WSL 编译前后均一致。

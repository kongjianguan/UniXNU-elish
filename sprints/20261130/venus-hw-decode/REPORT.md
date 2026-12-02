# Elish Venus 硬件视频解码调研

核验日期为 2026 年 11 月 30 日。目标为 Xiaomi Pad 5 Pro Wi-Fi（`elish`、SM8250-AC / Snapdragon 870），供体为 iPadOS 17.7.11 `21H461`、`iPad7,1` / `j120ap`。

## 仓库现状

| 检查位置 | 核验结果 |
| --- | --- |
| WSL `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist` | `feat/b2-daily-persist`，`c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，检查时工作树干净。10 个本地分支、1 个标签、10 个工作树均已列出并搜索。分支内容及可见提交历史中的 HFI 命中属于 Adreno GMU，codec 命中属于 ADSP/APR。未发现 Elish Venus VIDC 驱动、VPU HFI、D5500 适配或该设备的驱动 DT 节点。 |
| WSL `/home/misaka/workspace/unixnu-elish-build/UniXNU` | `8542980d02b4d2cc5c32ee3542de1760b2562aac`，浅克隆，本地 `main` 及 `origin/main`、`origin/HEAD` 同指此提交。原有工作树改动保留。`docs/devices/orangepi5.md` 有 D5500 的同版本 ABI 和实机记录，`docs/devices/sheng*.md` 有 QcomIris 和 VideoToolbox 半虚拟化记录，`docs/devices/venus.md` 的 Venus 指 Xiaomi Mi 11 设备代号。可见本地历史范围受浅克隆限制。 |
| WSL `wt-b2-persist/build/uniXNU-core` | 同一核心提交 `8542980d02b4d2cc5c32ee3542de1760b2562aac`，独立构建用副本。`kits/ArmSmmu4K` 当前检出和核心记录均为 `83969cd874503e65997ff7639f7dcf3d0a92cd17`。 |
| WSL `/home/misaka/workspace/unixnu-elish-build/UniXNU-sheng` | `c8f92b208068eeaa4cd2b0f592671f04ee70076e`。存在 `drivers/QcomIris/include/QcomIrisHfi.h`、`src/IrisHfi.c` 与 `kernel/{IrisMedia.cpp,VtHost.cpp,VtParavirt.cpp}`。可参考设备管理和清理顺序。SM8550 固件及其 HFI 包格式独立于 Elish 的 Venus HFI 6xx。 |
| Windows `D:\devv\UniXNU-elish` | 目录中未发现独立 Venus 固件文件或集成驱动。`firmware-inputs\elish-coloros-active-fdt.dtb` 是本次交叉核对的原厂 DTB。 |
| Mac `.scratch/elish-display/venus-hwdec/` | 已有 `VENUS_HWDEC_BLUEPRINT.md`、`ElishVenusProto.{cpp,h}`、Linux v6.12/Xiaomi VideoCC 参考、21H461 kernelcache、dyld 缓存、代码签名凭据及反汇编。原型定义 `Platform` 的供电、MMIO、DMA、PAS、SMMU 接口，实际 XNU 适配尚未实现。历史原型的主机运行记录仅覆盖协议队列等主机内存逻辑。 |

证据见 [refs、工作树和匹配清单](evidence/repo-audit.txt)、[各分支内容和可见提交历史](evidence/history-audit.txt)、[实际工作目录及接入点](evidence/integration-audit.txt)、[Mac 历史设计](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md)。引用到的 WSL 板级相对路径以 `wt-b2-persist` 为根，特别注明的分支除外。

历史交互日志第 886 行的 `l95/l100/l95` 是三个集群各自最忙单核的繁忙百分比，同一行实际频率约 `1708/2342/2841 MHz`。现有记录缺少帧级解码路径、音频下溢和控制中心动作的共同时间戳。硬解能否改善破音需要同媒体文件、同交互动作的后续对照。 [交互日志](../../mac-hil/runs/b2-persist/v4-interactive-20261129-200947/usb-live.log#L886) · [音频和温控调研](../perf-audio-power/REPORT.md)

## 原厂固件和板级资源

### 固件来源与装载格式

WSL 两份本地原厂 modem FAT 镜像 `wt-audio/build/audio-artifacts/firmware-stock/modem.img` 和 `wt-wifi/build/wifi-artifacts/modem.img` 大小均为 `271101952` 字节，SHA-256 均为 `b9f9774b76f3ed134946444bc7d8db3566e89fca22601525d2e980f58b5cf085`。直接用 `mdir` 列出 `::/image/venus.*`，用 `mcopy` 复制到 WSL 独立目录 `/home/misaka/workspace/unixnu-elish-build/build/venus-firmware-audit.cGgIyWyc/`。一共提取 13 个文件，核对过 `venus.b00` 与 `venus.b01` 顺序拼接逐字节等于 `venus.mdt`。该 FAT 目录提供拆分固件。 [镜像和目录核验](evidence/platform-audit.txt) · [解包记录](evidence/stock-venus.txt)

| 固件文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `venus.mdt` | 8,220 | `2071cea28950b6b5621154fd43756b989b57ba38cffb3951f7dbd2c02413b130` |
| `venus.b00` | 692 | `7db9c355f1c3d68172223fd8005933cb251827540d795d7d5fd90aca30bbd2d3` |
| `venus.b01` | 7,528 | `b2aaf63e1a2765d22d9e7f2053787ee3f0db897eebb71a868c547dd3ac343642` |
| `venus.b02` | 300 | `f2525d1c67539ab9f040a5f319f677f9dc6fea9cc18e4ea20ca1117c5aff391e` |
| `venus.b03` | 20 | `5c810efcddb8df1e523c99097d5609a278f722e56b7ce575e5ba1f04726e22f4` |
| `venus.b04` | 20 | `256daa02632b4e3fc8b3d469a5b8fe89f8aca35b37911a24b66e786e24fca942` |
| `venus.b05` | 20 | `7a1b9d5dff73c70276f9b18b6440f9a8d674b446ece36dc3f44dead3da04e5a8` |
| `venus.b06` | 20 | `c047e67c4b16a8630345deae029a22c3b245c35df5485e7e172b23a2380a6bd9` |
| `venus.b07` | 24 | `1881c2584c0e18865c5f1575905251e46795a98a1cbacb78a5ad4b8448cdfbbc` |
| `venus.b08` | 16 | `17b5bbea81099abafc9cf970586f97ee4d198e01dd80a7d63ef129f6407cc808` |
| `venus.b09` | 884,512 | `7d2a1b29c522989aa45a9e37fd8a0538d8cdfe1f4448f0469dfb8ed7cdba3cb9` |
| `venus.b10` | 41,360 | `8760ab0897f050be2a3f690eb89a489088d3082b2ee7ace0280f1dfcc3a5df44` |
| `venus.b19` | 32 | `43b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424` |

`venus.b09` 标识 `VIDEO.VPU.1.0-00099-PROD-1`，变体 `PROD`，OEM `CRM`。`venus.mdt` 是小端 ELF32 Xtensa，20 个 program headers，`PT_LOAD` 携带 `0x08000000` 重定位标记，签名哈希头是索引 1。正长度的载入区间从 `0x0f500000` 到 `0x0f9ff020`，按 4 KiB 向上取整后占 `0x500000`。`.b19` 对应最后 32 字节，必须一起装载。只有 `p_filesz=0` 的实际 BSS 区间需要清零，空占位头可跳过。本地 Linux 参考 `../../venus-hwdec/.evidence/vpu20_p4.mbn` 的版本为 `VIDEO.VPU.1.0-00119-PROD-2`，SHA-256 `a66e86e34dc69a870fe631c73ed4a93d9fcfea6f3f2a4ac02cb118cb505bbbb2`。Stage A 固件输入固定使用上述原厂分段和散列。能提取并核对全部段给出了离线装载依据，PAS 验签结果仍需目标执行证据。 [ELF 程序头及原始标志](evidence/stock-venus-elf.json) · [Linux v6.12 固件加载参考](../../venus-hwdec/.evidence/linux-v6.12/firmware.c)

### MMIO、内存、时钟和电源

Windows 原厂 DTB SHA-256 `b29eaea75088b73e5bc5a37efaef729f2f00f5e12a07ca3d2079676f0156eb9d`。WSL `elish-active.dts` 与 Mac `b13-work/source/elish-active.dts` 的 SHA-256 均为 `7686bce4a5e8199237dd110d9fec8a0b275d6d3c6d6540a39d54dc29e41b9bc6`。以下板级值来自两处 DT 及本地 Xiaomi `elish-r-oss` 时钟实现。Linux v6.12 的 `sm8250.dtsi`、`venus/core.c`、`venus/firmware.c` 用于区分 Android 下游和主线的资源命名。

| 资源 | 核验值 |
| --- | --- |
| VIDC | `qcom,msm-vidc` / `qcom,kona-vidc`，MMIO `0x0aa00000 + 0x100000`。GIC SPI `174`、高电平触发、物理 INTID `206`。Linux v6.12 配置 `HFI_VERSION_6XX`、`VPU_VERSION_IRIS2`。 |
| PIL / PAS | `qcom,pil-tz-generic`，窗口 `0x0aab0000 + 0x2000`，`qcom,pas-id=9`，`qcom,firmware-name=venus`。Linux `VENUS_PAS_ID=9`。 |
| 保留内存 | 原厂 `/reserved-memory/pil_video_region@86e00000`，主线别名 `video_mem`，半开区间 `[0x86e00000, 0x87300000)`、`no-map`、phandle `0x9c`。紧邻的 `[0x87300000, 0x87800000)` 属于 CVP。`package/T970Audio.cpp` 使用 CVP 起始 `0x80000` 字节作音频 DMA。 |
| VideoCC | `0x0abf0000 + 0x10000`。控制器 `mvs0c_gdsc` 偏移 `0x0bf8`，编解码器 `mvs0_gdsc` 偏移 `0x0d18`。MVS0C 分支 `0x0c34`、分频 `0x0c54`，MVS0 分支 `0x0d34`、分频 `0x0d54`。MVS0C reset 位 2。MVS0 RCG `0x0b94`，PLL0 `0x042c`，VideoCC AHB 分支 `0x0e58`，XO 分支 `0x0eec`。 |
| GCC / reset | GCC 基址 `0x00100000`。Video AHB 分支偏移 `0x0b004`，Video AXI0 分支偏移 `0x0b024`、AXI0 reset 位 2。原厂 clock IDs 是 AHB `0xcd`、AXI0 `0xce`、MVS0C `5`、MVS0 `2`。原厂 reset IDs 是 AXI0 `0x2b`、MVS0C `2`。 |
| RPMh / OPP | `mmcx.lvl` 对应 VideoCC 的 MMCX，`mx.lvl` 对应 MX 性能请求。Linux v6.12 VideoCC provider 请求 MMCX `LOW_SVS`，MVS0 源频率 `720/1014/1098/1332 MHz` 对应 MX `LOW_SVS/SVS/SVS_L1/NOM`。实际叶时钟由分频读回决定。原厂 PIL 的 `200 MHz` 属于代理时钟配置。 |
| 互连 | 主线 `cpu-cfg` 为 `MASTER_AMPSS_M0 → SLAVE_VENUS_CFG`，`video-mem` 为 `MASTER_VIDEO_P0 → SLAVE_EBI_CH0`。原厂另有 LLCC 路径及 `vidsc0` 分片。`MVS1/MVS1C` 和 AXI1 属于 CVP。 |

Elish UEFI `uefi-elish/Platforms/Xiaomi/elishPkg/Library/MemoryMapLib/MemoryMapLib.c` 第 20 行把 `[0x86200000,0x92700000)` 声明为 `PIL Reserved`，`AddMem / MEM_RES / Reserv`，完整覆盖原厂 `video_mem`。当前板配置的 `owned_memory_outside_reserved` 只列 `0xBCC00000:0x03400000` 和 `0xFFC00000:0x00020000`。run 3 第 5–8 行记录的内存纳管区间也没有覆盖 `video_mem`。启用前需要把该 UEFI 源码和候选 FD 对应起来，并在 **最终 EFI 内存描述符、DarwinBoot 的有效启动内存窗口和 XNU 分配器** 三处核对完整保留。`darwinboot-memory-outside-kept` 只覆盖外部内存接管过滤，单独添加这一项无法证明 EFI 分配阶段的排除。 [WSL 原厂 DT](evidence/firmware-audit.txt) · [Windows DT 与板级实现](evidence/board-contract-audit.txt) · [UEFI 内存表](evidence/uefi-memory-map-source.txt#L20) · [内存交接实现](evidence/integration-audit.txt#L1589) · [run 3 历史日志](../hil-run3-gfx-sensors/run-output/usb-live.log#L5) · [时钟寄存器来源](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L42)

## SMMU 银行和 SID

`package/ElishAppsSmmu.h` 是 APPS SMMU 公用分配器，寄存器窗口为 `0x15000000 + 0x100000`。`Guard` 的锁来自 `package/ElishRpmh.cpp` 的 `elish_apps_smmu_lock()`。`findFree` 检查**所有有效 SMR** 是否与 SID 掩码重叠，收集 SMR 槽 `[7, 85)`，从 `max(6, secureBanks)` 起找 context bank，排除已有翻译路由的银行、已启用的 `SCTLR.M` 和有故障的银行。设置 `cleanAttributes=true` 时还检查 CBAR/CBA2R。禁用翻译的银行也可能正在为 Bluetooth 提供旁路模拟。

### 已有分配及未定范围

| SMMU | CB | 使用者与 SID | 槽位和证据 |
| --- | --- | --- | --- |
| Adreno 专用 | 0 | GPU `0x0000/0x0001/0x0400/0x0401`，ASID 2 | `package/GpuProbe.cpp` 固定 SMR `0/1/4/5`。run 3 第 163–164 行。 |
| Adreno 专用 | 1 | GMU `0x0005/0x0405`，ASID 1 | `package/GpuProbe.cpp` 的 GMUCTX。run 3 第 154–155 行。 |
| APPS | 0 | 固件交接 SID `0x04a0` | Wi-Fi 历史全量记录 SMR 0，`SMR=0x800004a0`、`S2CR=0`。实际外设身份留待核验，占用已证实。 |
| APPS | 1 | 固件交接 SID `0x00c0` | Wi-Fi 历史全量记录 SMR 1，`SMR=0x800000c0`、`S2CR=1`。实际外设身份留待核验，占用已证实。 |
| APPS | 2、3 | UFS `0x04e0`、`0x00e0` | Wi-Fi 历史全量记录 SMR 2/3 分别指向 CB2/3。当前 `ElishUfs.cpp::adoptSmmu`、`SmmuTakeover.h` 按这两个精确 SID 验证固件已有路由。实际目标启动仍读取现有 S2CR。 |
| APPS | 4 | DPU，`0x0820 / 0x0402`，源码还识别 `0x0821 / 0x0400` | run 3 第 62 行读回 `SMR=0x84020820`、`S2CR=0x00000004`，第二路该次读回为零。 |
| APPS | 5 | USB0 `0x0000`、USB1 `0x0020` | Wi-Fi 历史全量记录 SMR 5/6 都指向 CB5。`wt-b2-periph/drivers/QcomDwc3Host/QcomDwc3Host.cpp` 有 USB1 旁路路由复用或动态分配。USB0 与 Adreno GPU 数值重合，所在 SMMU 不同。 |
| APPS | 6 | Audio，实际编程 `0x1801`，原厂请求组掩码 `0x000f` | run 3 第 120 行读回 `SMR=0x80001801`、`S2CR=0x6`。源代码动态领取一个槽，通用日志没有单独打印槽编号。 |
| APPS | 7 | Bluetooth，`0x05a3` | run 3 第 229、233 行，`0x70803` 解码为 CB7、SMR 8、新建旁路模拟路由。 |
| APPS | 8 | Wi-Fi，Endpoint `0x1c01` 与 Root `0x1c00` | run 3 第 299–303 行，SMR 9/10，读取两个精确 SID 和 `S2CR=0x8`。 |
| APPS | 6 在独立历史运行中为候选 | SLPI FastRPC，`0x0541/0x0542/0x0543` | `wt-sensors/package/ElishSlpiDma.cpp` 和 `live-06` 第 116–118 行，`0x541` 候选 SMR 7/CB6。该次页表分配失败，未获得已提交路由证据。SLPI 代码从 CB6 开始查找。 |
| APPS | 9–73 | 在当前目标启动中待查 | 旧 Wi-Fi 全量记录中无有效 SMR 指向这些 CB，CBAR/CBA2R 均为 0。当前集成配置下的可用性以实际读回为准。 |

Wi-Fi 历史全量记录第 203–365 行覆盖 87 个 SMR、74 个 CB。该次 `ID0=0x4c017e57 ID1=0x6000004a ID2=0x00005111`，IAS/OAS 编码均为 36 位。有效路由为 SMR 0–6，CB0–5 的 `CBAR=0x0001f000`、`CBA2R=1`，CB6–73 的这两个字段均为 0。记录早于音频、蓝牙与 Wi-Fi 集成运行，且未逐银行保存 SCTLR 和 FSR。当前分配表综合这份固件交接记录、run 3 运行记录及源码约束。 [87 SMR / 74 CB 全量原始记录摘录](evidence/apps-smmu-historical-survey.txt) · [当前分配器及各调用方](evidence/smmu-audit.txt) · [run 3 原始日志](../hil-run3-gfx-sensors/run-output/usb-live.log#L120) · [SLPI 独立档案](../../mac-hil/runs/b2.5-sensors/live-06/usb-live.log#L116)

### Venus 和相邻硬件的 stock SID

| DT 路由 | SID / 忽略掩码 | 实际 SID |
| --- | --- | --- |
| `venus_ns` | `0x2100 / 0x0400` | `0x2100`、`0x2500` |
| Venus secure nonpixel | `0x2104 / 0x0400` | `0x2104`、`0x2504` |
| Venus secure bitstream | `0x2101 / 0x0404` | `0x2101`、`0x2105`、`0x2501`、`0x2505` |
| Venus secure pixel | `0x2103 / 0x0400` | `0x2103`、`0x2503` |
| CVP nonsecure | `0x2120 / 0x0400` | `0x2120`、`0x2520` |

Stage A 使用同一个新 CB 和两个精确匹配 SMR，仅处理 `0x2100`、`0x2500`。两者与上述已知客户 SID 集合无交集。以实际 `IDR0/1/2` 和所有有效 SMR/S2CR 为准，检查 `[ ((existingSID XOR sid) AND NOT mask) == 0 ]`、所有银行的占用标志及待启动客户的保留约定。非安全固件队列和缓冲区的 IOVA 取原厂 `[0x25800000, 0xe0000000)`，HFI 指针为 32 位，物理页范围独立受 SMMU IAS/OAS 限制。把每个已固定的 XNU 16 KiB 页描述成 4 个 4 KiB SMMU 页，提交路由前同步 TLB。 [原厂 DT 路由](evidence/firmware-audit.txt#L194) · [公用分配器](evidence/platform-audit.txt)

## iPadOS 21H461 实际接口

| 层 | 从原始二进制或签名凭据读到的接口 |
| --- | --- |
| 供体 kernelcache | `com.apple.driver.AppleD5500` 版本 `220.6.1`，personality `IOClass=AppleD5500`、`IOProviderClass=AppleARMIODevice`、`IONameMatch=vxd,s5l8920x`。同一清单有编码器 `AppleAVE2` `760.31.1`、缩放器 `AppleM2ScalerCSCDriver` `265.0.0` 与 `IOSurfaceRoot`。清单未见独立 `AppleVXD393` 或 `AppleAVD` bundle。 |
| H.264 | dyld 中 `H264H8.videodecoder` `_AppleD5500OpenConnection` 在 `0x20187ffac` 调用 `IOServiceMatching`，前一条指令装载 `"AppleD5500"`，`0x201880068` 调用 `IOServiceOpen`，`w2=1`。`_H264H8Register` 调用 `_AppleD5500CheckPlatform`，根据服务检查注册 D5500 H.264 decoder。 |
| HEVC | `_AppleD5500CheckPlatform` 在 `0x201874ec0` 装载 `HEVCSupported`，`0x201874ec8` 调用 `IORegistryEntryCreateCFProperty`，`0x201874ed4` 调用 `CFBooleanGetValue`。`_H264H8Register` 的 HEVC 分支使用检查结果注册 D5500 HEVC decoder。因此提供二值 `HEVCSupported` 的位置是被匹配的 `AppleD5500` 服务。 |
| UserClient | 供体 kernelcache 和保留的 D5500 提取片段均含 `AppleD5500UserClient`，`videocodecd` 已签名授权列表也有此类。`AppleVXD393UserClient` 在同一二进制中有文字记录，并出现在守护进程的宽于单设备的授权列表。H264H8 的上述实际匹配入口和同供体 Orange Pi 5 运行证据使用 `AppleD5500` / `AppleD5500UserClient`。 |
| 进程 | VideoToolbox 和 MediaToolbox 均为 `3115.7.1.101.6`，H264H8 为 `220.6.1.0.0`。VideoToolbox 包含进程内注册和远程解码会话实现。`/usr/libexec/videocodecd` 在 `CoreMedia/SeparateCodecProcess` 启用时提供 `com.apple.coremedia.videocodecd.decompressionsession` 及 `.xpc`。独立 `videodecodeservice.xpc` 的签名列有 `AppleAVDUserClient`，其例外范围与 `videocodecd` 不同。实际调用主体取决于客户端及会话选项，需在 Elish 路径记录。 |
| 同版本可用参考 | Orange Pi 5 的 `Rk3588VdecD5500.cpp` 实现 `AppleD5500` 服务和 type 1 客户端，并有同版本 H.264/HEVC 参考帧记录。21H461 亦有可选 `AppleVideoToolboxParavirtualizationDriver` 用户态入口，已见匹配、type 0 和共享队列。Stage C 采用已核验的 D5500 路线。 |

`kernel kexts --json` 已对本地原始 kernelcache 重跑；其 SHA-256 与 WSL 供体一致。当前 `ipsw kernel extract` 对这个旧式 prelinked kernelcache 只支持清单读取，保留的 `AppleD5500.macho` 用作历史提取片段和文字检查。服务入口、打开类型及 HEVC 属性均以同构建的 dyld 反汇编交叉核实。 [kext 清单](evidence/media-kexts-21H461.json) · [H264H8 匹配和打开](evidence/h264h8-match-open.txt) · [属性读取](evidence/h264h8-check-platform.txt#L48) · [插件注册](evidence/h264h8-register.txt) · [服务签名凭据](../../venus-hwdec/apple-evidence/EVIDENCE-HANDOFF.md#L55)

同版本相邻项目确认了 8 个 selector 的结构体长度。实现时从原调用点和该参考逐一比对字段、所有权及状态，尤其是观察范围有限的 selector 6。

| Selector | 输入 / 输出尺寸 | 意义 |
| --- | --- | --- |
| 0 | `0x110 / 0x48` | 创建解码器，输入含编解码器、尺寸、NAL 长度字段和 bitstream/results ring 的 IOSurface ID。 |
| 1 | `0x04 / 0x84` | 销毁解码器。 |
| 2 | `0x858 / 0x410` | 提交帧，检查序号、目标 slot、bitstream 和结果偏移，异步完成。 |
| 3、4 | `0x08 / 0x04`、`0x04 / 0x04` | 按 slot 映射及解除映射 IOSurface，`0x80` 为 bitstream/results ring。 |
| 5 | `0x18 / 0x04` | 加密会话接口，本项目各阶段为明文内容。 |
| 6 | `0x04 / 0x04` | 辅助调用，语义须与供体调用点核实。 |
| 7 | `0x10 / 0x04` | 注册异步通知，完成值 `[sequence,status,record_index]`。 |

[同供体 D5500 参考代码](../../venus-hwdec/.evidence/rk3588/Rk3588VdecD5500.cpp) · [ABI 实例与证据边界](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L176)

## Stage A — 默认关闭的固件与 HFI 探测

**补丁准入状态为暂缓。** 原厂固件字节、PAS ID、时钟寄存器和非安全 SID 均已确认。当前缺少目标镜像保留区所有权证明、板级 VideoCC/MMCX/MX/互连获取和恢复的完整实现，以及与 APPS SMMU 后续客户共用的占用约定。直接编译一份使用固定 PA、固定 CB 或空的电源操作的探测，无法证明上述约束。

1. **启动和发布边界。** `elish-venus-probe=1` 的取值必须正好为 1。默认无参数，入口在映射 MMIO、分配 DMA、读取固件和注册中断前返回。接入方式沿用 `scripts/build-elish-audio.py` 的板级对象编译，以及 `drivers/ElishUfs/ElishUfs.cpp` 已有的晚期服务启动位置。实际实现提交时应先确认日志、内存映射及中断控制器已就绪，把操作交给一个独立的串行工作线程。固件来自只读打包输入，观察输出使用现有 `elish_ramoops_log`。本阶段只允许对已取得所有权的 RAM、寄存器和固件状态作易失写入，磁盘和分区写入为零。IOKit 不发布 Apple 解码服务，VideoToolbox 调用路径保持现状。
2. **通过预检才能加电。** 在 EFI 分配之前保证固件区为独占保留区域，核对最终 EFI map、`darwinboot-memory-outside` 和 XNU 管理范围均排除完整 5 MiB。检查固件哈希、ELF 重定位跨度及每段来源，复用 `package/QcomMdt.{c,h}` 的 `qcom_mdt_split/read`、`qcom_mdt_parse`、`qcom_mdt_metadata`、`qcom_mdt_place`。明确每个 RPMh、电源域、互连和时钟状态的原所有者。保持 MMCX、MX、配置互连及 Video AHB，有界等待 `mvs0c_gdsc` 打开，按 provider 顺序处理 AXI0/MVS0C reset 和分支，按需保持 `mvs0_gdsc`、MVS0 和视频 DDR 互连。共享资源使用可归还的请求，保留无关寄存器位以及其他客户的最低性能需求。任何读回或超时异常立即终止，保留已取得资源的恢复记录。
3. **提交两个精确 SMR。** 在 `Guard` 下完成全量读取、重检查和事务提交。取两个合规空槽、一个空且允许接管的银行，确认待启动客户约定，采用 `ArmSmmu4K` 生成 4 KiB 页表。队列使用独立、已固定的内存和明确的缓存属性。完成 TTBR/TCR/MAIR、CBAR/CBA2R、上下文 TLB 同步后，先发布 S2CR，最后置 SMR valid，两个路由均须读回。发生部分失败时仅恢复本次取得的寄存器，禁止全局复位、全局清故障、改动 UFS/DPU/USB/Wi-Fi/Bluetooth/SLPI 或 Adreno 路由。记录分配前后 APPS SMMU 快照，并对照其余客户。
4. **通过 PAS 9 执行签名链。** 用 `package/QcomScm.h` 的 SCM 约定分别保存传输状态与安全世界返回值。PAS SVC `0x02`，`INIT_IMAGE=0x01` 收到 SCM 可达且已清理缓存的签名元数据物理地址，`MEM_SETUP=0x02` 使用独占保留区与跨度，然后按 ELF 逐段放置，清零每段的 `p_memsz - p_filesz`，清理 CPU 缓存，最后执行 `AUTH_AND_RESET=0x05`。原厂非安全路由按 Linux v6.12 SM8250 的非安全参考使用，保留安全视频 context、XPU 范围和其它 PAS 外设。
5. **确认 HFI 有响应。** 复用本地 `ElishVenusProto` 的 HFI 6xx 队列格式并补足目标适配。以 VIDC 基址为零，读 wrapper `0xb0000`，写原厂 preset `0xb0088=0`。`0xa0064/0xa0068` 写 UC 区 IOVA 和 `0x300000` 长度，`0xa0054/0xa0050` 写表地址和 `1`，按原协议写 SFR、IRQ mask、CTRL INIT (`0xa0048`) 并有界读取 `0xa004c`。读 `0xb000c`、在 `0xa001c` 确认 IRIS2 主机中断，以 `0xa0150` 门铃通知。队列表为 192 字节头部加三个 819200 字节 ring，各索引按 32 位字计数，报文长度按字节计。发布索引前做有序写入，环绕消息必须检查完整占用和包长度。先发送 `SYS_INIT [12,0x10001,1]`，再发送 image-version `SYS_GET_PROPERTY [16,0x10006,1,6]`。仅当 `SYS_INIT_DONE 0x20001` 的 error 为 0，且 `SYS_PROPERTY_INFO 0x2000a` 返回有界且匹配的 image version 时，记录握手通过。保存控制状态、IRQ、队列索引、PAS 返回值、SFR、SID/CB/SMR 和精确失败阶段。
6. **停止与失败处理。** 停止新命令，保持时钟和映射，执行 `PAS_SHUTDOWN=0x06` 并确认 DMA 静止。随后失效两条 SMR，完成上下文 TLB 同步、恢复本次修改的 S2CR/CB 状态、释放 DMA、最后归还共享电源请求。若无法证明停止，保留内存和映射并停止重试，避免设备访问已归还页面。归档保留区、队列和结束资源对照作为验收凭据。阶段通过条件还包括未启用路径的同版本构建、警告计数为零、启用路径的完整链接和可靠的单次起停记录。

[现有启动和固件解析入口](evidence/integration-audit.txt) · [PAS 和现有公用接口](evidence/platform-audit.txt) · [HFI 6xx 寄存器及队列细目](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L90)

## Stage B — 最小 H.264 硬解

使用同一个 Venus 设备实例和专属非安全 DMA 上下文，在独立受控会话跑通 8-bit、progressive、明文 H.264。Stage A 成功后创建 `SESSION_INIT [20,0x10007,token,2,0x2]`，等待 `0x20006`、token 匹配和 error 为零。内部接口接受一个完整访问单元、解码时间、显示时间和应用序号，返回完成状态、可见范围、输出平面、分配代次及释放通知。使用既有格式转换逻辑从 avcC 和长度前缀转为 Annex B，恢复开头的 SPS/PPS。先根据固件回包和 6xx 平台规则求 scratch、persist、输入、输出和 DPB buffer requirements。

UBWC `OUTPUT` (`type=2, format=0x8002`) 用于参考图像，线性 NV12 `OUTPUT2` (`type=3, format=0x2`) 用于取帧，FTB 使用 `stream_id=1`。核对 plane stride、扫描行对齐、平面偏移、有效 crop 和 `filled_len`，使用 `LOAD_RESOURCES`、`START`、`FTB` 和 `ETB` 处理队列。按 HFI token/tag 和 DMA 地址关联 EBD/FBD，维护输入所有权、显示顺序和解码参考计数。EOS 后等待完成再 `STOP`、释放资源及结束会话。sequence change 和 `RELEASE_BUFFER_REFERENCE` 必须完整处理，超时沿 Stage A 的可确认停机路径清理。

首次验收用有记录的真实 H.264 样本和独立软件解码参考，对比可见行的 Y/UV 校验值、帧数、PTS、EOS 和三次关闭重开。再覆盖 B 帧、分辨率变化与正常背压。测试输出用可复现的帧校验和、队列计数和 SMMU fault 统计。该阶段的私有测试路径只暴露最小解码契约。 [HFI 会话和缓冲区参考](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L111)

## Stage C — HEVC、D5500 和 IOSurface

在 Stage B 接口上接入 HEVC Main，使用 HFI codec `0x2000` 和 VPS/SPS/PPS；Main10 依据实际固件 capability、P010/压缩参考平面布局及验证样本单独开放。挂载可证实的 `AppleD5500` 服务、type 1 `AppleD5500UserClient` 及已核验的 8 个 selector。`HEVCSupported` 在明文 HEVC 路径通过后发布。验证授权客户端身份和 IOSurface 权利，每个任务各自拥有 session、ring 和 slot。所有 offset/length 都在提交 DMA 之前验证，先发布 `0x410` 字节结果记录再发异步完成。供体 kext 的 `IONameMatch` 适用于 Apple 设备，Elish 适配服务须有自己的硬件 provider，并以已证实的用户态匹配名称注册。

零拷贝依赖真实 IOSurface 行距、平面偏移、页列表及寿命允许其作为 Venus 的线性输出。将合格 IOSurface 的已固定物理页直接映射到独立 Venus IOVA，明确缓存同步和 DMA → VideoToolbox → GPU 消费完成顺序，由各自引用和 fence 决定释放。UBWC 参考图像保持内部池。Orange Pi 5 同供体记录中，插件每个会话反复使用同一输出 IOSurface slot，Stage C 需要逐帧证明复用发生于 GPU/客户端释放之后。若该契约无法证明，H.264/HEVC 可按显式拷贝路径验收，零拷贝仍为独立未通过项。Main10、动态改尺寸与多路会话分别验证，避免复用前一代页面。

测试端要求 `kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder=true`，读取 `kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder`，同时关联 UserClient selector、Venus FBD、IOSurface ID、实际 GPU 消费及拷贝字节数。只有硬件会话、帧校验和、实际画面及拷贝计数为零均有证据，才能验收零拷贝。回归对照需记录相同片段和音量交互下的 CPU 繁忙、帧延迟、AV underrun、温度和功耗，另验证退出、超时和拒绝未授权客户端时的资源释放。 [同供体设备证据](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#L160) · [Apple 创建参数](https://developer.apple.com/documentation/videotoolbox/kvtvideodecoderspecification_requirehardwareacceleratedvideodecoder.md) · [Apple 会话属性](https://developer.apple.com/documentation/videotoolbox/kvtdecompressionpropertykey_usinghardwareacceleratedvideodecoder.md)

## 风险与明确关闭条件

| 风险 | 必需证据 |
| --- | --- |
| 固件写入 XNU、EFI 或音频仍在使用的物理页 | 保留段从 EFI 分配开始被隔离，最终 EFI map 与 XNU 都排除 `[0x86e00000,0x87300000)`，且与 CVP 及音频无重叠。 |
| 错误 RPMh 投票、互连或 reset 顺序影响 GPU/USB/DPU/音频 | 对照原厂 provider 和现有投票实现，保持其他客户已有票值。记录 MMIO 读回、每一步恢复和共享路径状态。 |
| 动态银行、有效掩码或已预留资源冲突 | 针对同一启动的全部 87 SMR、74 CB 实测或读回，并以实际 IDR 数量为界。同步提交，验证原有 SMR/S2CR 与已运行客户保持一致。 |
| PAS 返回异常、IRQ 缺失、固件持续 DMA | 分别记录 transport、secure 返回、HFI 状态和 fault，设置有界等待。静止证据缺失时保留所有已公开 DMA 资源。 |
| 缓存一致性、输出布局及 IOSurface 复用 | 通道记录与逐帧 reference hash 一致。驱动/客户端/GPU 完成顺序正确，直连才允许计入零拷贝。 |
| Apple 服务匹配成功但硬解未真正启用 | 用硬件必需选项、硬件属性、同一帧 Venus 完成与像素比较联合验收，同时确认实际发起进程和类授权。 |

## 编译结果、散列和工作树保护

本次在 WSL `/home/misaka/workspace/unixnu-elish-build/build/venus-proto-audit-20261130-b/` 编译 Mac 历史 `ElishVenusProto.{cpp,h}` 的只读副本。Clang `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`，二进制 SHA-256 `24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887`。使用 `--target=aarch64-none-elf -std=c++17 -ffreestanding -fno-exceptions -fno-rtti -Wall -Wextra -Werror -Wpedantic -c`，**原型编译 0 错误、0 警告**。对象为 ARM64 ELF relocatable，SHA-256 `8213502bbf7cd380c12d4ec72b8ed445de7cb5e4b39e815ae02162936eddf698`，`readelf` 显示未解析的 `memcpy` 和 `memset`。Stage A 补丁与整核链接还未进入编译，`venus-stage-a-probe.patch` 未生成。 [编译记录](evidence/compile-existing-proto.txt) · [复现脚本](evidence/compile-existing-proto.sh)

| 证据 | SHA-256 |
| --- | --- |
| WSL `UniXNU/out/ipsw/21H461/kernelcache.decompressed` 及 Mac 同名文件 | `f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7` |
| Mac `venus-hwdec/apple-evidence/kext-images/AppleD5500.macho` | `db829548128eea872dbb7cf39791253735c6b0a1047ceeabfac2805aed59de85` |
| Mac `venus-hwdec/apple-evidence/dsc-21H461/dyld_shared_cache_arm64`，UUID `590D839A-82D2-30F1-A17D-0CC053420F73` | `354ac39e0c5ac36d9c2652c6d092ec4f3cbcdc2655879f6cc3bc16b36bc927d4` |
| `ElishVenusProto.cpp` | `e6d2d0374879fea3554ecb57482cb76bf6be9c5e78195bbc550b88eaad95c9d7` |
| `ElishVenusProto.h` | `c3c511afd79aebcaf17da3e1bab0c40c0c0daf75ac029d4660e28e07344b7d20` |
| `wt-b2-persist` 受跟踪工作树 diff，核验前后 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `UniXNU` 原有受跟踪工作树 diff，核验前后 | `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` |
| run 3 SMMU 日志 `hil-run3-gfx-sensors/run-output/usb-live.log` | `d0076881fe389c575d7c60c903d0ac4d54b8755c79d484313aa120a46d9a6c66` |
| Wi-Fi 历史全量 SMMU 日志 `mac-hil/runs/b2.1-wifi/smmu-survey-b210000000000005/live/usb-live.log` | `bcd974e9c8dc6f841f47481a82d5f6da17750e22a592992d1410d2d428b18645` |
| 独立 SLPI `mac-hil/runs/b2.5-sensors/live-06/usb-live.log` | `b24fa2d7b04da0a4f3dace048889f9d9f4fd0bbcdbba62abd535e1c2529a2e6e` |
| `v4-interactive-20261129-200947/usb-live.log` | `2e20073859256f6f6863f822e763521284bf1b745625db2262f7af093b22ddb7` |

工作树只读检查使用 `GIT_OPTIONAL_LOCKS=0`。固件解包与编译仅写入上面两个用途各自独立的 WSL `build/` 目录。平板、Fastboot 及 HIL 脚本均未使用，报告中引用的设备记录来自历史归档。 [工作树初始记录](evidence/repo-audit.txt) · [工作树最终核验](evidence/history-audit.txt) · [板级源文件散列](evidence/smmu-audit.txt#L222) · [Apple 输入散列](evidence/apple-and-reference.sha256)

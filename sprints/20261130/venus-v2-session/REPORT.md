# Elish Venus V2AVC 实施报告

[V2AVC 补丁](venus-v2-avc-session.patch)的 SHA-256 为 `e10d97d675ef049f51d624e092da7a4d1da9c08589588e3ddc558969f34d3fc8`。按 Run 3 冻结源码、Stage A、V2AVC 的顺序应用。WSL 逐项核对了 Run 3 的 304 个跟踪文件，验证 Stage A 补丁的 SHA-256 为 `b294947595811548f578b2a5deea4793423c6f27d46956f16d69fae99edb44d8`。在独立副本重放两份补丁后，V2AVC 的 13 个变更文件与测试和编译输入逐字节一致。[基线核验](evidence/prepare-wsl.log) · [补丁校验](evidence/patch.sha256) · [重放日志](evidence/patch-replay.log) · [变更文件](evidence/patch-files.txt)

## 会话状态机

`ElishVenusSession.{h,cpp}` 在单个工作线程内处理 H.264 HFI 6xx 会话。会话使用递增的 `session_id`，每次 `EMPTY_BUFFER` 使用独立的 `input_tag`。启动、释放和正常退场在对应 HFI 回复到达后进入下一阶段。协议字段依据 Elish 原厂开源分支 `MiCode/Xiaomi_Kernel_OpenSource` 的 `elish-r-oss`，重点核对了 `vidc_hfi.h`、`vidc_hfi_helper.h`、`hfi_packetization.c`、`hfi_response_handler.c` 以及 `msm_vidc_common.c`。固件版本读取复用 Stage A 已实现的 VABI 128 字节字段约定。

| 阶段 | 命令和检查 |
| --- | --- |
| 初始化 | 发送 `SESSION_INIT`，确认 H.264 decoder 的 `INIT_DONE`。设置编码尺寸、Annex B、工作模式、单核路由、两个输出格式及平面约束，然后发送 `GET_PROPERTY(BUFFER_REQUIREMENTS)`。 |
| 缓冲需求 | 验证属性、记录尺寸、重复类型、对齐和总容量。按固件要求分配 `PERSIST` 及 `SCRATCH` 工作区。`SCRATCH` 类型对应 BIN、COMV 和线缓冲等用途。注册内部缓冲，发布输入、DPB 和 OUTPUT2 的容量与数量。 |
| 启动 | 依次等待 `LOAD_RESOURCES_DONE` 和 `START_DONE`。通过 `FILL_BUFFER` 投递流 0 的 UBWC DPB 和流 1 的线性 NV12 OUTPUT2。 |
| 转送 | 输入池以 `input_tag` 和 IOVA 匹配 EBD。输出池以流号、IOVA 和所有权匹配 FBD，检查范围与两端保护字节。OUTPUT2 交给同步帧回调。固件标记 `READONLY` 的缓冲等待 `RELEASE_BUFFER_REFERENCE`，随后重新投递。几何和资源保持有效的序列通知通过 `SESSION_CONTINUE` 恢复。序列属性报告尺寸变化、场扫描或重排序时进入错误处理。 |
| 排空 | 发送带 EOS 的零长度 `EMPTY_BUFFER`。等待 OUTPUT2 EOS 和全部输入归还，随后 `FLUSH_ALL → STOP → RELEASE_RESOURCES`。逐项发送 `RELEASE_BUFFERS`，校对释放回执中的 IOVA，再发送 `SESSION_END`。收到 `END_DONE` 且保护字节完好后可以复用 DMA 池。 |
| 恢复 | 控制等待上限为 1 秒，数据和 EOS 为 3 秒。会话失败后尝试 `SESSION_ABORT`，收到 `ABORT_DONE` 后恢复关闭状态并隔离上一会话迟到的回复。ABORT 超时、HFI 系统错误、队列错误、IRQ 看门狗和 SMMU 故障触发隔离，由 Stage A 负责静止总线、关闭 PAS、恢复 SMMU。停机或映射恢复无法确认时保留 DMA 分配。 |

## DMA 和模式 2

- Stage A 的平台层为模式 2 在同一个 APPS SMMU context bank 增加 32 MiB 会话映射。HFI 队列保留在 `0x25800000`，会话窗口从 `0x25c00000` 开始。`ArmSmmu4K` 将 XNU DMA 描述符的物理段映射到连续 IOVA，由 SID `0x2100` 和 `0x2500` 使用。会话数据使用非缓存映射，每段缓冲两端有 64 字节保护区。
- 固定素材有效区为 `320×180`，编码尺寸为 `320×192`。线性 NV12 步长为 384 字节，Y 和 UV 分别分配 192 行和 96 行，UV 偏移为 73,728 字节。解包逐行取有效区并拆分 UV，输出 86,400 字节的 I420。每帧按参考 PTS 和 SHA-256 核对。
- `elish-venus-probe=2` 启动三个依次打开、解码、排空并关闭的会话。每次输出 24 帧、EOS、ETB/EBD、DPB/OUTPUT2 FTB/FBD 和 IRQ 计数。模式 `1` 继续运行 Stage A。板级默认启动参数省略该开关。模式 2 在硬件访问前核对素材文件长度、SHA-256、包边界及时间戳。单次会话的自检上限为 8 秒。
- [venus.avc-test](evidence/venus.avc-test)由 FFprobe 划分 24 个 Annex B 访问单元，并携带原始逐帧参考哈希。其 SHA-256 为 `411adeab91fe87d6877971562d3fec2cb85377d49ac5858cc4dd2ad497ebfed0`。`pack-b2-daily-addon.py --venus-avc-fixture` 将验证过的素材加入固件 addon。用 Run 3 实际 addon 回读，原有 77 条、13 个原厂固件文件和该素材逐项匹配。[素材生成记录](evidence/fixture-build.log) · [启动门控反汇编](evidence/gate-disassembly.txt) · [Addon 回读](evidence/clang24-build.log)

## WSL 主机测试

Ubuntu Clang 18.1.3 使用 `-fsanitize=undefined,address -fno-sanitize-recover=all` 构建和运行生产状态机。测试直接输入按厂商 ABI 编排的 HFI 回复，像素来自 FFmpeg 对用户提供的 `avc.h264` 的实际软件解码。FFmpeg 生成带步长的 NV12，测试用驱动的 `unpackNv12` 转回 I420，再以 `framehash` 核对 24 个 PTS 和参考哈希。三轮输出逐字节相同，ASan 和 UBSan 无诊断。[主机日志](evidence/host-test.log) · [24 帧回算摘要](evidence/unpacked.frames.sha256)

| 验证 | WSL 结果 |
| --- | --- |
| 三次完整生命周期 | `session_id=1,2,3` 各完成 24 帧和一次 EOS。每轮 ETB/EBD 为 `25/25`，DPB FTB/FBD 为 `2/2`，OUTPUT2 FTB/FBD 为 `26/26`，保护字节完整。 |
| 数据归属 | 覆盖输入池满时的返回值、FBD 的流号和地址、`READONLY` 引用归还、逐项内部缓冲释放、EOS 早于最后一次 EBD。 |
| 超时恢复 | 初始化超时发出 ABORT，确认回执后可重开，旧会话回复没有推进新会话。输入完成超时后继续等待 ABORT，ABORT 超时进入隔离。 |
| 边界检查 | 拒绝截短的 `BUFFER_REQUIREMENTS`、截短的 NV12 源和目标、非法几何、被改写的 DMA 保护字节。 |

## Clang 24 编译与局部链接

WSL 使用 Clang `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。沿用 Run 3 的 `IOPlatformExpert.cpo.json` 及 Stage A 的诊断设置，启用 `-Werror`。六个 Venus 对象和同时复验的 `ArmCpu.o`、`ElishRpmh.o` 均为 ARM64 Mach-O，0 错误、0 警告、未发现 DIT 指令。逐项比较了 `ElishVenusProto` 与 Stage A 的实际命令，差异为隔离目录路径。[编译日志](evidence/clang24-build.log) · [对象和归档摘要](evidence/objects.json) · [Session 编译命令](evidence/ElishVenusSession.command.json)

`ld64.lld-20` 把本次对象及 Run 3 的 QcomMdt、固件读取、QcomRpmh 和 ArmSmmu4K 提供者局部链接成 ARM64 Mach-O。11 个指定符号为强定义，262 个剩余引用逐项在冻结的 Run 3 内核查到定义。对局部链接产物复查了 DIT。产物 SHA-256 为 `e99d4c7c4cf9b18e7c474961d3b73be8ad43332e2fb8248fd4a348120058c173`。[局部链接产物](evidence/venus-v2-avc-link.macho) · [链接符号](evidence/linked-symbols.txt) · [Run 3 引用清单](evidence/run3-resolved-imports.txt)

## 复验和范围

在现有 WSL 隔离目录中按顺序运行以下命令。

```bash
cd /tmp/venus-v2-avc.vi9iUj29
bash source/tests/run-elish-venus-avc-host.sh input/video-fixtures evidence
bash input/build-wsl.sh
bash input/export-wsl.sh
```

`wt-b2-persist` 和 `UniXNU` 的 HEAD、工作树状态、暂存与未暂存差异 SHA-256 在施工前后逐字节相同。所有构建、测试和补丁重放均在 WSL `/tmp/venus-v2-avc.vi9iUj29` 中执行。[施工前记录](evidence/before.txt) · [施工后记录](evidence/after.txt) · [隔离副本准备脚本](work/prepare-wsl.sh)

本次验收范围为离线状态机、编译和局部链接。原厂固件实际回复、真实 NV12 像素和 PTS、硬件中断、DMA 静止和 SMMU 恢复读回留待 DAG 的 V1 通过后验收。平板操作和 `fastboot` 调用均为零。

# Elish Venus V2HEVC

[增量补丁](venus-v2-hevc.patch)的 SHA-256 为 `79af42e2c96da750f8a94c71eefd4b05ef2b3275370e31a01497a3d58bc6c233`。应用顺序为冻结的 Run 3、Stage A、V2AVC、V2HEVC。WSL 核对了 Run 3 的 304 个跟踪文件、两份前置补丁的 SHA-256 和 V2HEVC 涉及文件的 Git 索引。交付补丁与 WSL 实际编译和测试的补丁 SHA-256 一致。 [基线核验](evidence/prepare-wsl.log) · [补丁与运行记录](evidence/wsl-run.log) · [证据文件 SHA-256](evidence/SHA256SUMS)

## HEVC 会话

- `ElishVenusSession` 复用现有 HFI 队列、会话生命周期、DMA 保护字节和失效隔离。`SESSION_INIT` 使用解码域 `2` 和 HEVC 编码格式 `0x2000`。`PROFILE_LEVEL_CURRENT` 选择 Main，级别由码流声明。解码图像缓存使用 UBWC，`OUTPUT2` 使用线性 NV12。
- 输入为带显示时间戳的完整 Annex B 访问单元，按解码顺序提交。VPS、SPS、PPS 随原始访问单元交给 Venus 固件解析。主机使用 FFprobe 划分访问单元、读取尺寸和像素格式，并检查参考画面。FFmpeg `trace_headers` 记录素材内三类参数集。驱动通过 HFI 通知检查 Main、8-bit、逐行扫描、编码尺寸和裁剪。参考码流的编码尺寸为 `320×184`，有效画面为 `320×180`。NV12 步长为 384 字节，Y 平面分配 192 行，UV 平面分配 96 行。 [会话实现](work/source/drivers/ElishVenus/ElishVenusSession.cpp) · [参考素材生成器](work/source/tests/build-elish-venus-hevc-fixture.py) · [参数集记录](evidence/host/hevc-parameter-sets.log)
- B 帧由固件按照 `HFI_OUTPUT_ORDER_DISPLAY` 重排序。驱动向每个输入包传递原始 PTS，在同一分辨率内验证 `OUTPUT2` 的 PTS 不倒退，并由同步回调交付显示帧。输入完成时间与输出显示顺序独立。每次打开使用新的 `session_id`，收到 `END_DONE` 或 `ABORT_DONE` 后才允许复用原 DMA 池。
- `elish-venus-probe=3` 核验 AVC 和 HEVC 两份素材的文件长度、SHA-256、尺寸、访问单元边界和 PTS，再启动三轮 AVC、HEVC 交替会话。每次解码进行逐帧哈希、EOS、缓冲区归还和中断计数检查。模式 `1` 运行 Stage A，模式 `2` 运行三轮 AVC。默认启动参数省略该开关。`--venus-hevc-fixture` 将固定素材加入固件 addon。 [平台入口](work/source/drivers/ElishVenus/ElishVenusPlatform.cpp) · [HEVC 自检素材](evidence/host/venus.hevc-test) · [启动门控反汇编](evidence/gate-disassembly.txt)

## 动态分辨率变化

原厂 `elish-r-oss` 通过 `HFI_EVENT_SESSION_SEQUENCE_CHANGED` 报告源格式变化，并使用 `HFI_FLUSH_OUTPUT` 保留输入端状态。V2HEVC 还接受以相同属性列表描述尺寸或缓冲需求的 `HFI_EVENT_SESSION_PROPERTY_CHANGED`。原厂公开处理程序对该事件标记为未使用，主机测试覆盖本实现接受的报文格式。 [原厂事件处理](../venus-v2-session/work/reference/hfi_response_handler.c) · [原厂刷新和继续会话](../venus-v2-session/work/reference/msm_vidc_common.c)

| 阶段 | 会话行为 |
| --- | --- |
| 格式通知 | 检查属性边界、分辨率、裁剪、位深和最小缓冲数量。资源充足且格式相同时发送 `SESSION_CONTINUE`。格式变化或资源不足时暂停提交输入，只刷新输出端。 |
| 等待刷新 | 保留原输入池、在途 ETB 及持久工作区。等待输出刷新确认，逐项解除旧 scratch 工作区注册。固件仍持有的 DPB 或 OUTPUT2 地址保持映射，直到对应的 FBD 或引用释放到达。 |
| 重新分配 | 设置新的 OUTPUT2 编码尺寸，重新查询需求，按新尺寸及固件要求分配 DPB、OUTPUT2 和 scratch。新旧在途输出地址保持独立。分配受 32 MiB DMA 区域限制。 |
| 恢复 | 发送 `SESSION_CONTINUE` 并投递新输出。保留切换边界的输入和原会话编号，使用新 NV12 布局交付后续帧。迟到的旧输出只用于回收所有权。 |
| 异常 | 包长度、DMA 地址及保护字节、像素格式和资源需求越界时发起 `SESSION_ABORT`。ABORT 超时或传输故障进入隔离，后续由平台停机逻辑确认 DMA 可以释放。 |

## WSL 主机测试

Ubuntu Clang `18.1.3` 启用 ASan 和 UBSan，设置错误即终止，运行生产会话实现。测试向状态机直接提交按 HFI 布局构造的报文，并检查实际构造的命令字和 DMA 范围。NV12 像素来自 FFmpeg `6.1.1` 软件解码，输出 I420 由生产 `unpackNv12` 生成。FFmpeg 对输出重新计算逐帧 SHA-256。 [完整测试日志](evidence/host-test.log) · [测试入口](work/source/tests/run-elish-venus-hevc-host.sh)

| 验证 | 结果 |
| --- | --- |
| 原始 HEVC 参考 | 24 帧的 PTS、大小及 SHA-256 全部匹配 `hevc.frames.sha256`。三个 HEVC 会话的输出逐字节一致。 [逐帧回算](evidence/host/hevc.unpacked.frames.sha256) |
| AVC 与 HEVC 反复切换 | 同一个会话对象依次运行 `AVC 1 → HEVC 2 → AVC 3 → HEVC 4 → AVC 5 → HEVC 6`。每次 24 帧、一次 EOS，ETB/EBD `25/25`，DPB FTB/FBD `2/2`，OUTPUT2 FTB/FBD `26/26`。原 V2AVC 回归也通过。 [主机日志](evidence/host-test.log) |
| B 帧和动态分辨率 | 连续 HEVC 码流经 FFprobe 解码确认 `320×180 → 448×256`，前一段包含 7 个 B 帧。比较解码顺序与显示顺序，分别执行属性变化和序列变化通知。各次切换均检查输出刷新、scratch 解绑和注册、旧输出迟到、旧引用释放、切换边界的输入保留和 EOS。两段各 12 个输出帧的 PTS 及 SHA-256 与软件参考匹配。 [真实码流](evidence/host/resolution-change.hevc) · [帧类型与尺寸](evidence/host/resolution-change.json) · [B 帧回算](evidence/host/bframes.unpacked.frames.sha256) · [新尺寸回算](evidence/host/resize.unpacked.frames.sha256) |
| 错误分支 | Main10 通知和倒退的显示 PTS 触发会话中止，随后 `ABORT_DONE` 关闭会话。AVC 回归覆盖截断需求报文、输入池满、ETB 与 ABORT 超时、旧会话回复和 DMA 保护字节。两种 sanitizer 均无诊断。 [主机日志](evidence/host-test.log) |

## Clang 24 编译和局部链接

WSL 使用 `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`，并重放 V2AVC 的六份编译命令。所有 `ElishVenus` 对象均为 ARM64 Mach-O，启用 `-Werror`，每个对象 0 错误、0 警告、0 DIT 指令。归档 `libElishVenus.a` SHA-256 为 `1c5f7230d4170f8eb234884a64e12d8f76a1851c8e368aac8e56d0b039e4e3fe`。 [编译日志](evidence/clang24-build.log) · [各对象摘要](evidence/objects.json) · [命令和对象](evidence/objects/)

`ld64.lld-20` 使用本次六个对象和 Run 3 周边提供者完成局部链接。13 个目标符号为强定义，包含平台入口、会话打开与报文处理、重新分配和输出投递。剩余 262 个引用在冻结的 Run 3 内核中均有定义。链接产物复查无 DIT，SHA-256 为 `8c6090a3eae2a73a4b32032b95cdbf978e834cadebca4bf0691f6f48c3772376`。两份素材均通过打包代码的长度和哈希检查。 [局部链接产物](evidence/venus-v2-hevc-link.macho) · [链接符号](evidence/linked-symbols.txt) · [Run 3 引用](evidence/run3-resolved-imports.txt)

## 复验和验收边界

```bash
cd /tmp/venus-v2-hevc.L9omMcmO
bash input/build-wsl.sh
```

脚本从只读 `avc-base` 创建独立重放目录，校验并应用补丁，运行主机测试、编译、局部链接和共享工作树检查。本次证据来自 `replay.lvS2W9Bh`。`wt-b2-persist` 和 `UniXNU` 的 HEAD、状态、暂存与未暂存差异 SHA-256 在开始与结束时逐字节一致。 [准备脚本](work/prepare-wsl.sh) · [复验脚本](work/build-wsl.sh) · [开始状态](evidence/before.txt) · [结束状态](evidence/after.txt)

本次验收范围为主机协议测试、参考码流检查、交叉编译和局部链接。实际 Venus 硬件输出、固件属性变化事件的报文布局与时序、DMA 归还及真实中断仍待硬件验收。本任务平板访问和 `fastboot` 调用均为零。

# Elish ABAS 与 ALOW

2026 年 11 月 30 日

- 补丁 [audio-lowlatency.patch](audio-lowlatency.patch)
- SHA-256 `b52e65cb0056cbde1e7744cd61ab9178a49af0f6e3d8512bbfab7555dec0e762`
- 基于 Run 3 的 `candidate/overlay` 跟踪树 `304748b1569617c04cca22f109e810385bf8a06f`，底层提交为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。304 个文件逐项通过冻结清单校验。对该基线执行 `audio-async-amp-apr-fix.patch` 的反向应用检查成功，确认异步功放和 APR 唤醒修复已包含在输入树中。[源码清单](evidence/source.sha256) · [构建日志](evidence/clang24-build.log)

## Run 3 核对

| 文件 | Run 3 的行为 |
| --- | --- |
| `package/T970AudioAbi.h` | ABI v3，48 kHz，双声道 16 位 PCM，周期 480 帧，PCM 环容量 65,536 帧。全局 `out_written` 记录最高写入位置。 |
| `package/T970Audio.cpp` | 480 帧即 10 ms，每周期 1,920 字节，最多四个待完成写入。`WRITE_DONE` 后立即补发。`lead_frames` 从 14,400 帧开始，第 100 次完成时根据 DSP 队列估算并限制在 14,400–24,000 帧，即 300–500 ms。 |
| `package/T970Apr.c` | `WRITE_V2` 携带 DMA 地址、映射句柄、负载字节数及序号。`WRITE_DONE_V2` 返回 token、地址、句柄及状态。Run 3 解析这些字段，设备播放按完成条数推进。 |
| `hal/T970AudioPlugIn.c` | `WriteMix` 接受 CoreAudio 回调给出的帧数。设备延迟属性取 `lead_frames`，安全偏移另加 960 帧。CoreAudio 的回调大小与 DSP 周期相互独立。 |

## ABAS 测量

`WriteMix` 入口读取 `mach_absolute_time()`。每段样本写入对应的环周期后记录 `commit_host`，随后通过发布操作使描述符可见。内核在将 `WRITE_V2` 交给 APR/GLINK 发送队列时记录 `apr_host`，并在 GLINK 的接收回调记录 `done_host`。最后一个时间点包括 DSP 和传输耗时，排除了后续 PCM 工作线程取回复的等待时间。共享内存初始化通过 XNU timebase 校验 19.2 MHz，换算为每帧 400 ticks、每毫秒 19,200 ticks。

`T970AudioLatency` 位于控制内存字节偏移 `3648`，内核符号 `t970_audio_latency` 指向同一结构。四组直方图分别记录 `WriteMix → 入环`、`入环 → APR`、`APR → WRITE_DONE`、`WriteMix → WRITE_DONE`。每组保留样本数、最大值和九个固定桶，阈值是 1、2、5、10、20、40、60、500 ms。最后一个匹配周期的四个时间戳与周期编号可通过 `last_sequence` 一致性读取。多个回调写入同一个周期时，时间点关联最近一次成功发布的写入。仅具备 APR 时间点的周期仍纳入 `APR → WRITE_DONE`。

计数包括已越过提交水位的 HAL 写入片段及帧数、写入者竞争、写入超出环容量、PCM 欠载周期及欠载帧数、过期或不匹配的完成、发送队列忙、时限错过和传输故障。覆盖位图将已写入的静音与未写入的帧区分开，重叠写入按实际帧计数。统计使用固定内存、定长直方图和原子记录，PCM 期限路径无需为每个事件分配内存或写日志。统计在当前启动内累积，截取稳定播放区间时可对开始和结束的计数器取差。

## ALOW 周期与停止

| 配置 | 周期 | `lead_frames` | APR 提交 |
| --- | ---: | ---: | --- |
| 默认，或 `t970-audio-lowlat` 未设置为 `1` | 480 帧 / 10 ms | 14,400–24,000 帧 / 300–500 ms | 四个待完成写入，收到完成后可补发 |
| `t970-audio=32 t970-audio-lowlat=1` | 240 帧 / 5 ms | 2,400 帧 / 50 ms | 四个待完成写入，另外限制时间水位 |

- ABI v4 在设备发布时确定周期，并要求内核与 HAL 配套部署。HAL 核对映射大小、采样率、声道数、周期和环容量。PCM 环保留 256 KiB 分配空间，可用整周期容量为默认 65,280 帧或低延迟 65,520 帧。HAL 将真实回调切成传输周期内的片段，共用周期编号、覆盖位图及单调的 HAL 运行代。时间戳回绕仍独立使用原有 65,536 帧。低延迟属性以安全偏移发布 2,400 帧写入提前量。
- 同一周期允许多个 CoreAudio 混音回调依次提交。HAL 写入用非阻塞的每槽互斥，内核验证周期编号、运行代和提交序列，再接受已复制的 PCM。播放日程到达水位时，未完成的帧送静音并计数。低延迟模式沿 19.2 MHz 单调时钟按 5 ms 边界补充，提交周期末尾最多超前 20 ms。发送队列忙时保留已准备的 PCM，1 ms 后重试同一写入。时间水位阻止提前完成的 APR 应答不断扩大排队。
- `WRITE_V2` 的 DMA 长度由协商周期推导，默认 1,920 字节，低延迟 960 字节，两种步长均满足 32 字节对齐。四个 DMA 槽只有在相应回复通过服务、会话、token、代号、地址、映射句柄和状态检查后才能复用。token 的低两位编码槽编号，高位票号在本次启动中持续递增。回复地址、句柄及状态字段按 SM8250 `apr_audio-v2.h` 中 `asm_data_event_write_done_v2` 核对，参见 LineageOS 内核提交 `a04dba03999b36cc8f472c014063395b41fb1022`。
- HAL 最后一位使用者停止时更换运行代，旧 PCM 描述符随即失效。低延迟模式停止发送并执行 ASM 关闭与 DMA 解除映射，清理准备中和待完成槽。即使停止和重新开始请求连续到达，也会按运行代先结束旧会话。关闭或解除映射失败后禁止重新使用 DMA 窗口。低延迟模式遇到播放水位错过或完成超时会终止当前会话并计数。默认配置沿用五秒保温和既有的时钟漂移校正。
- `t970-amp` 负责八颗功放的配置、启停、音量、状态采样和诊断寄存器访问。PCM 提交及完成回调只发布工作请求。首次配置、启动和停止在 PCM 路径启用前或退役后等待功放操作完成。平台最终关机或重启使用独立的 `t970_audio_quiesce()` 同步静音和断电路径，以覆盖关机阶段可能关闭抢占的情况。
- DSP 继续使用 Run 3 的 legacy ASM/ADM 和 48 kHz AFE `0x9020`，复用原有 TDM 布局与功放保护。5 ms 指 HAL/共享环/`WRITE_V2` 的传输周期。DSP 固件内部调度周期和声学输出延迟待硬件测量。

## 延迟预算

| 项目 | 计算或证据 |
| --- | --- |
| HAL 写入提前量 | 配置 2,400 帧，即 50 ms，处在 40–60 ms 目标区间。实际回调提前量使用 `ahead_min`、`ahead_max` 和回调帧数记录。 |
| DSP 写入时间水位 | 四个 240 帧周期共 960 帧，即 20 ms。此值约束主机提交时间，并由 DMA 槽数量单独限制未完成写入。 |
| HAL 回调与调度余量 | 若真实回调提前量为 50 ms，以 20 ms 提交水位计算，HAL 到提交约有 30 ms。历史示例 1,024 帧回调间隔约 21.33 ms，扣除该示例间隔后约有 8.67 ms，调度、切片及发送队列共用余量。实测应记录回调大小、间隔、迟交和欠载。 |
| APR 之后 | `WRITE_DONE` 记录 DSP 消费 DMA 缓冲区的回复。其后的 DSP 音频处理、AFE、TDM、功放和扬声器耗时由外部探头测量。 |
| 验收 | 稳定播放 `WriteMix → 声学输出` 中位数 ≤50 ms，p95 ≤60 ms，另记 p99。冷启动、八个扬声器、实际游戏回调和复合负载连续性仍待硬件验收。 |

## WSL 编译验证

在 Laptop-Misaka WSL `/tmp/elish-audio-lowlatency.Sy1zCYKO/replay` 重放。Run 3 跟踪文件先按 SHA-256 验证，再检查并应用补丁。内核编译所用头文件、生成配置和编译记录也复制到隔离目录。编译前将源文件和头文件副本设置为只读，所有编译产物写入隔离目录。`wt-b2-persist`、`UniXNU` 及 Run 3 overlay 的 Git 状态和差异摘要前后一致。[编译前](evidence/before.txt) · [编译后](evidence/after.txt)

工具链为 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`。内核复用 Run 3 的 `IOPlatformExpert.cpo.json`、`vfs_vnops.o.json` 及 `compile_command`。HAL 复用 Run 3 的 `arm64-apple-ios17.0`、iPhoneOS 17.5 SDK、六个 CoreAudio 头文件和优化参数，由 WSL `ld64.lld-20` 链接。全部编译启用 `-Wall -Wextra -Werror`，四次编译和一次链接均退出成功，标准输出和错误输出均为零字节。[编译命令及产物清单](evidence/build/objects.json) · [重放脚本](verify-wsl.sh) · [编译脚本](compile-wsl.py)

| 产物 | SHA-256 |
| --- | --- |
| `T970Audio.o` | `65c4f2d4dcb01a23971beb047e9e2a78079869a369c138029314f8f7414a781c` |
| `T970AudioService.o` | `6ce23a49d09cd262e7ad544f25afb716399259b6280556062a0ed983bea46961` |
| `T970Apr.o` | `cc34385b61385aa10f59535b21d094559b6df5dca6dd74264508bcc30becbb65` |
| `T970AudioPlugIn.o` | `68f88b228ab47249b13b0605f94e5b3a3f5045332527df39fae30e377d691bf3` |
| `T970Audio.hal` | `819a9712af68ca1c5104db8d4ce808f530730f8a9870245e11cd39df5902b2ba` |

三个内核对象均为 ARM64 Mach-O，已检查反汇编中的 DIT 指令。HAL bundle 的 Mach-O 平台是 iOS，最低系统版本 17.0，SDK 版本 17.5，导出 `_T970Audio_Create`。本次验证覆盖补丁重放、对象编译和 HAL 链接。完整内核链接、HAL 签名及安装、固件应答、播放连续性与声学延迟尚未验收。整个任务未访问平板。[HAL Mach-O 标头](evidence/build/T970Audio.hal.header) · [HAL 导出](evidence/build/T970Audio.hal.exports)

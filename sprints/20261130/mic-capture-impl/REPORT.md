# Elish MIC

2026 年 11 月 30 日。补丁基于 Run 3 的冻结源码，已通过 WSL Clang 24 对象编译和 iOS HAL 插件链接。实机录音、录音权限、双工和睡醒仍待硬件验收。

- 补丁 [mic-capture.patch](mic-capture.patch)
- 补丁 SHA-256 `2437f85ba269f52fc548daab64a569154c3ac70a47a8e6f5baba34e7b962a6e2`
- 源码基线 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。Run 3 overlay 的 304 个跟踪文件全部通过原始 SHA-256，重建索引树 `304748b1569617c04cca22f109e810385bf8a06f`。[Run 3 校验清单](../dag-next-venus-periph/evidence/source.sha256)

## 硬件核查

从小米 CDN 的 `miui_ELISH_OS1.0.2.0.TKYCNXM_da8102b61e_13.0.zip` 读取 OTA 元数据和 vendor 分区所需的字节区间。OTA 元数据标注 Elish，增量版本 `V816.0.2.0.TKYCNXM`。官方 ext4 vendor 分区重建后为 1,503,313,920 字节，SHA-256 `43ca4c47c7eec355cbbf9b3ba0d5ebf7a609fdaeda7b6ad7b0bffba5511c129c` 与 OTA 清单一致。实验室归档里的 `vendor_a` 分区哈希为 `ca012fb5489b386cf504d7d3001a6a9239d282f73a27bba122a5d473c7c0fade`。两份分区中的基础 mixer、静态与动态覆盖文件、`audio_platform_info_intcodec.xml` 逐字节一致。[官方 OTA 元数据](evidence/official-ota/metadata) · [提取记录](evidence/official-ota/extraction.log) · [官方 XML 校验清单](evidence/official-ota/SHA256SUMS) · [实验室归档校验清单](evidence/archive-vendor/SHA256SUMS)

| 核查项 | 原厂配置与实现选择 |
| --- | --- |
| 普通录音 | `audio-record` 将 `MultiMedia1` 接到 `TX_CDC_DMA_TX_3`。`voice-rec-mic` 引用 `handset-mic`，静态覆盖把它接到 `ADC4/INP5 → DEC0` 与 `ADC1 → DEC1`。`mixer_paths_overlay_static.xml` 注释规定顶层路径替换基础路径。当前核查来自 XML、覆盖规则和 DTS，实际运行的原厂 mixer 状态未读取。 [基础 mixer](evidence/official-ota/vendor-files/etc/mixer_paths.xml#L1918) · [静态覆盖](evidence/official-ota/vendor-files/etc/mixer_paths_overlay_static.xml#L1342) · [录音接口](evidence/official-ota/vendor-files/etc/audio_platform_info_intcodec.xml#L281) |
| 实现的板级麦克风 | 采用原厂单声道 `main-mic` 路线。Analog Mic1 经 WCD938x `AMIC1/ADC1`、`SWR_ADC0`、Bolero `DEC0` 与 `TX_AIF1_CAP` 进入 AFE。原厂 `main-mic` 的 ADC1 音量值为 20，静态覆盖中的 `va-enroll-mic` 也使用同一条单路硬件通道，音量值为 12。补丁采用 `main-mic` 的增益，提供单声道 48 kHz S16_LE。 [主麦配置](evidence/official-ota/vendor-files/etc/mixer_paths.xml#L2717) · [单路覆盖配置](evidence/official-ota/vendor-files/etc/mixer_paths_overlay_static.xml#L1357) · [DTS 路由](../../b13-work/source/elish-active.dts#L35413) |
| SoundWire | TX master MMIO `0x03230000`，版本 `0x01050001`，WCD TX slave ID `0x000d01170223`。配置表将 WCD TX 端口索引 0 的 ADC1 通道接到 master 端口 2、通道掩码 `0x01`。Kona 默认 TX1 定时使用 interval `1`、offset `1/0`、data lane `0`。启用前检查 master 版本、空闲状态和从设备枚举 ID。 [原厂 DTS](../../b13-work/source/elish-active.dts#L35223) |
| 引脚与时钟 | TX SoundWire 使用 LPI GPIO 0/1/2，功能 1、2 mA、slew 1，数据脚保持总线电平。WCD 复位为南区 TLMM GPIO 32，功能 2、16 mA。Bolero TX 宏为 `0x03220000`，VA 帧同步寄存器位于 `0x03370000`，TX Core/NPL AFE 时钟为 `0x30c/0x30d`，19.2 MHz。 [引脚](../../b13-work/source/elish-active.dts#L37001) · [复位](../../b13-work/source/elish-active.dts#L14636) · [时钟](../../b13-work/source/elish-active.dts#L39663) |
| 供电 | DTS 将 `AMIC1` 接到 `MIC BIAS1`，配置 2,750 mV。WCD I/O、RX/TX 和 buck 使用 PM8150 S4（`smpa4`，1.8 V），外部 mic-bias 供电来自 PM8150A BOB（`bobc1`，原厂 DTBO 请求 3.296 V）。S4 同时供给 UFS 和 WLAN，BOB 也供相机。采集代码仅控制 WCD 自身的 MICBIAS1 与音频时钟，要求共享电源由平台提供。启动依赖 SoundWire 枚举和寄存器读回，停止时关闭 MICBIAS1，再撤销相关引脚和时钟。 [原厂 DTBO 读回](evidence/official-ota/dtbo-elish-readback.txt) · [WCD 供电](../../b13-work/source/elish-active.dts#L35368) · [S4](../../b13-work/source/elish-active.dts#L5966) · [BOB](../../b13-work/source/elish-active.dts#L6630) |
| AFE 与 DMA | DTS 的 `msm-dai-tx-cdc-dma-3-tx` 端口为 `0xB037`。TX 使用独立 ADM COPP 和 ASM 会话 2，DEC 掩码 `0x01`。采集 DMA 四个 4 KiB 槽位占用物理区间 `[0x87380000,0x87384000)`，与 Run 3 的播放 DMA `[0x87300000,0x87380000)` 相邻。两者使用同一个现有 ADSP SID `0x1801` 的 SMMU 路由，在 DSP 内分开映射。 [DTS 端口](../../b13-work/source/elish-active.dts#L34930) · [Run 3 设计](../../phase2-designs/RHYTHM_LOWLATENCY_DESIGN.md#L79) |

寄存器和 APR 布局交叉核对了 `LineageOS/android_kernel_xiaomi_sm8250@a04dba03999b36cc8f472c014063395b41fb1022` 中的 `kona-port-config.h`、`swr-mstr-ctrl.c`、`wcd938x.c`、`bolero-cdc-registers.h`、`tx-macro.c`、`q6afe-v2.h`、`q6asm.c` 与 `apr_audio-v2.h`。GPIO 32 的南区归属来自 Linux v6.12 `pinctrl-sm8250.c`。合并后的 `elish-active.dts` SHA-256 为 `7686bce4a5e8199237dd110d9fec8a0b275d6d3c6d6540a39d54dc29e41b9bc6`。

从同一官方 OTA 解出了 `dtbo.img`，SHA-256 `4d797a4d3ea9ea16168128a9c189d7f32bf21bd1b049205fe39959a90046b9d7`。其中第 12 项的 `qcom,board-id` 为 `<0x2f 0x00>`，与合并 DTS 的 Elish 板号一致。该项 SHA-256 为 `8d7c8c6666e10e8633d883f7bc4cd3032a262ce4c95959392948270109d13d3b`。在原始二进制上用 `fdtget` 读取了 WCD 的两个电压单元及 MICBIAS1 值。[Elish DTBO 条目](evidence/official-ota/elish.dtbo) · [电压读回](evidence/official-ota/dtbo-elish-readback.txt)

## 采集与发布

`t970-audio-mic=1` 在 `t970-audio=32` 的设备服务模式下启用麦克风。引导时的资格检查要求收到至少两段连续且时间戳有效的 DSP PCM，并观察到样本有变化。探测样本不进入共享环形缓冲区。探测结束后关闭采集会话和偏置。内核仅在探测成功、释放成功且睡眠通知已注册时开放内存类型 2。HAL 成功只读映射后才枚举麦克风设备。

麦克风有独立设备 ID。CoreAudio 的输入 `StartIO`／`StopIO` 控制录音，扬声器仍以原有设备 ID 请求播放。启用麦克风时，IOKit 按连接持有输入所有权与输出计数，录音连接关闭后停止自身采集，播放连接可以继续工作。暂停通知让音频线程关闭 TX，恢复后按当前需求重新打开。输入环在停止时清空。

`READ_DONE_V2` 校验会话、端口、token、序号、映射句柄、地址、大小、偏移、帧字段、时间戳及状态。CPU 通过不可缓存映射读取独立 DMA，与 HAL 通过共享环传递 PCM。输入使用独立的 host 时间锚点和 DSP 相对时间戳，报告初始 latency 480 帧和 safety offset 1,440 帧，记录欠读、覆盖和漂移。异常或命令超时会隔离采集资源，并撤销输入就绪状态。ABI 为 4，须将该内核补丁与本次重新编译的 HAL 配套使用。

## WSL 编译验证

WSL 工作目录 `/tmp/elish-mic.aCcN0sC0`。候选源码和 Run 3 XNU 编译头文件在临时目录复制并设为只读。回放 `IOPlatformExpert.cpo.json` 和 `vfs_vnops.o.json` 的实际记录，使用 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。HAL 沿用 ARM64 iOS 17.0 目标、iPhoneOS 17.5 SDK 以及 Run 3 HAL 配方使用的 CoreAudio 头文件。WSL 用 `ld64.lld-20` 链接 bundle。

| 产物 | SHA-256 |
| --- | --- |
| `T970Audio.o`，含 `T970MicBoard.inc` | `72dd52c8dfc4a193748790bab9339ae20b383234352ec62ca56b48f3caa76bd2` |
| `T970AudioService.o` | `204763c05013c07f9b89fb39d69eca61fb7ea94e9784730baff4bab425114d8f` |
| `T970Apr.o` | `48b307c815bcc1518bed8ba8a3ff8774d372c8de2a12b78db973bd349962d66d` |
| `T970AudioPlugIn.o` | `213b98e32a164f37c87cc022b46fc9e8cbbcf7a179c7f9241d7eaf2e3505494b` |
| `T970Audio.hal` | `0e10edfc0d0cb3d35703c21ccb52de04ba258191c17e3f947dd64ce8a2561ff8` |

编译和链接全部返回 0。五组标准输出与标准错误文件共 0 字节。四个对象通过 ARM64 Mach-O 和 DIT 指令检查。插件通过 iOS `MH_BUNDLE` 与 `_T970Audio_Create` 导出检查。依赖清单记录了实际读取的头文件，未引用受保护工作树路径。另按现有音频配方处理 `T970AudioService` 的延迟初始化入口，三个受影响对象可归档，符号记录中包含该入口和采集 APR 接口。[构建日志](evidence/clang24/build.log) · [配方和对象校验](evidence/clang24/build/objects.json) · [音频依赖](evidence/clang24/build/T970Audio.d) · [归档符号检查](evidence/clang24/archive.log)

`wt-b2-persist`、`UniXNU` 与 Run 3 overlay 的 HEAD、Git 状态、暂存与未暂存差异哈希前后一致。两份记录的 SHA-256 都是 `e20a57f1fcc9a08962a11f7ce184270e06c981991c866bd93972c9f26f3906a9`。[前记录](evidence/clang24/before.txt) · [后记录](evidence/clang24/after.txt)

复现需要将 [verify-wsl.sh](verify-wsl.sh)、[compile-wsl.py](compile-wsl.py)、补丁和 Run 3 `source.sha256` 放进新的 WSL `/tmp/elish-mic.*` 目录。同目录放入 `iPhoneOS17.5.sdk` 和 `hal-headers` 的只读副本，再在该目录执行 `bash verify-wsl.sh`。

## 验收边界

本次通过了板级资料核对、补丁应用、编译与插件链接。真实声音、WCD 供电及寄存器读回、CoreAudio 授权提示与拒绝、单声道录音、同时播放、睡眠恢复、长时间采集的欠读与漂移均需实机验收。上述缓冲参数是实现初始值。平板未接触，未执行 fastboot，也未进行镜像构建或发布预检。

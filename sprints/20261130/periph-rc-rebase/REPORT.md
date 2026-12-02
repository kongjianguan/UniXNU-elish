# Audio ABI v4 与 Run 8 外设补丁重基

2026 年 11 月 30 日

| 补丁 | SHA-256 |
| --- | --- |
| [mic-capture-v4.patch](mic-capture-v4.patch) | `88cff2c6f4f094821c8c83d6a8c1e3269914a41abcaacb1b3d13c2a15fcba180` |
| [periph-merge-run8.patch](periph-merge-run8.patch) | `40eb6e46f8d46535eb193975ca73946815e958fb850dfe1292d6be4e3659219b` |

两份补丁分别通过 Run 7b `build/sprint-hil-07b/review-input-final/source` 和 Run 8 `build/sprint-hil-08/review-input/source` 的 `git apply --check`。在 Run 8 副本顺序应用两份补丁后，两份均通过反向应用检查。构建前后逐文件核对候选源码。 [补丁应用记录](evidence/verify/patch-replay.log) · [候选源码清单](evidence/verify/source.sha256) · [交付校验和](SHA256SUMS)

## 音频与外设

- 麦克风使用单声道 RX DMA、65,536 帧输入环、独立输入选择器及 HAL 设备。仅 `t970-audio-mic=1` 启动输入资格检查，资格检查通过才公布输入环和设备。Clang 的 ARM64 布局报告确认，ABI 版本仍为 `4u`，既有 26 个控制字段的偏移及 6 个其他结构体布局一致。输入字段从偏移 144 追加，`out_generation` 仍在 136。ABAS/ALOW 的播放周期、覆盖位图、延迟统计及单调主机时钟继续使用 Run 8 的实现。 [ABI 布局记录](evidence/verify/audio-abi-v4.json)
- 手写笔开启时，使用 HID 报告编号 11 发送同一组触点与手写笔数据，笔尖接触编号也保留为 11。默认触控报告编号为 3。GPIO 39 / INTID 240 的中断初始化、Run 8 十指解码器和 32 槽有序队列均通过源码检查，候选内核中存在队列接收、交付和刷新入口。 [触控检查](evidence/verify/touch-source.json) · [内核入口](evidence/verify/feature-exports.txt)
- `/chosen/elish-peripherals` 默认为 `0`。位值 `1` 启用手写笔及 P9418 路径，位值 `2` 启用 Pogo 及 USB1 路径。USB1 的代码范围为门控式 DWC3 host 配置、xHCI 停机状态探测和 Pogo 电源管理。 [外设补丁](periph-merge-run8.patch)

## WSL 构建与链接

`clang version 24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。沿用 Run 8 的内核链接命令与目标编译参数，在继承的选项上以 `-Werror` 检查。共重新编译 19 个 ARM64 Mach-O 内核对象，涵盖 16 个直接修改的编译单元及 `ElishTouchBridge.cpp`、`ElishBacklight.cpp`、`ElishBattery.cpp` 三个头文件依赖方。另有 4 个延迟注册对象经过归档前处理和检查。HAL 按 ARM64 iOS 17.0 目标编译与链接。 [Clang 版本](evidence/verify/clang-version.txt) · [19 个对象的逐项哈希](evidence/verify/objects.json) · [构建输出](verify.log)

在同一隔离目录重链接 Run 8 基线，核对原始内容及 prelink 后的 `__TEXT_EXEC,__text`、`__TEXT,__const`、`__TEXT,__cstring`、`__DATA,__data` 与外部符号地址。候选的完整链接使用 1,006 个文件清单对象和 7 个重建归档。 [基线比较](evidence/baseline/baseline-compare.json) · [归档与链接记录](evidence/verify/link.json)

| 产物 | 错误 / 警告 / DIT | 符号检查 | SHA-256 |
| --- | --- | --- | --- |
| [部分链接对象](evidence/verify/partial.json) | 0 / 0 / 0 | 609 个待完整链接解析的导入 | `5324d934003bea8e067ee5350f4611ccde6d3e878983a02b5bfbd5c1a50e8a35` |
| [完整链接内核](evidence/verify/mach.development.bcm2837.unstripped.noctf.headers.txt) | 0 / 0 / 0 | `NOUNDEFS`，未定义符号 0，重复外部符号 0 | `35343eb2188fb3a240aa09f07360f3d9ec8479193f831ea928c114bce7777d46` |
| [Prelink 后的 `kernel.macho`](evidence/verify/kernel.macho.headers.txt) | 0 / 0 / 0 | `NOUNDEFS`，未定义符号 0，重复外部符号 0 | `925a01ef06eb0847704b1988cf1db743c0dda5bf3705a09a8c4a450462ca2c64` |
| [T970Audio.driver 可执行文件](evidence/verify/hal.json) | 0 / 0 / 0 | `_T970Audio_Create`，ARM64 iOS 17.0 | `d8d2f3c7200987d0379d77a91869d5779b18cae9c95a32a43f1d1e25fcca2c76` |

HAL 在 WSL 使用 `rcodesign` 进行临时签名，校验 4 KiB 代码页、`Info.plist` 和资源封印。传回 Mac 后验证所有三个文件的 SHA-256，再运行 Apple 原生 `/usr/bin/codesign --verify --strict --verbose=4`，结果为 `valid on disk` 及 `satisfies its Designated Requirement`。两端 CDHash 均为 `1fa98af1f56dd35e033b5295a4c5d419744a2e93`。 [HAL bundle](out-verify/T970Audio.driver) · [传输校验](evidence/verify/hal-transfer.log) · [严格签名验证](evidence/verify/codesign-strict.log)

## 隔离与复现

WSL 根目录为 `/tmp/periph-rc-rebase.88W8Y9gf`。构建输出保存在其 `out-verify/`，原始输入副本、候选源码及两个受保护目录在构建时均以只读方式挂载。`wt-b2-persist` 与 `UniXNU` 的 HEAD、工作区状态、暂存及未暂存差异哈希的构建前后记录逐字节一致，记录哈希为 `1a8d803442ed551ad23e03cd6477530e1afb3aedd205b9c28527ab13cd7200a3`。 [构建前](evidence/protected-verify-before.txt) · [构建后](evidence/protected-verify-after.txt) · [挂载记录](evidence/mounts-verify.txt) · [候选源码挂载](evidence/verify/source-mount.txt)

从本目录运行 `bash run-verification.sh` 可以在同一个 WSL 隔离目录重跑双基线补丁检查、候选构建、重链接和签名核验。完整编译和链接命令及输出随验证记录保留。 [验证入口](run-verification.sh) · [WSL 隔离脚本](stage-wsl.sh) · [命令记录](evidence/verify/commands)

本次为离线验证。平板未接触，`fastboot` 和 `run_win_hil.ps1` 均未运行。实际录音、触控与笔输入、P9418 充电、Pogo 键盘和 USB 枚举的设备行为未验证。

# Elish Run 7b 离线发布审查

2026 年 11 月 30 日，Xiaomi Pad 5 Pro，iPadOS 17.7.11（21H461）。候选镜像在 WSL `wt-b2-persist/build/sprint-hil-07b` 内完成构建、签名与打包，大小为 203,501,568 字节。

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-07b/images/elish-v2-b2-persist-v4-sprint-hil-07b-hil.img
```

## 发布文件

| 文件 | SHA-256 |
| --- | --- |
| [Run 7b 候选镜像](review-input-abi/images/elish-v2-b2-persist-v4-sprint-hil-07b-hil.img) | `900e9462bd0cffca49fb485e776db2644d622366f2391382c08bc88acba257cb` |
| [Run 5b 基线镜像](review-input-abi/images/elish-v2-b2-persist-v4-sprint-hil-05b-hil.img) | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| [Run 7b 内核](review-input-abi/images/kernel.macho) | `a48f879f96fe7f06dabf2c1debce1b1fcbdf9e8f9aef13d4be91848f2a6f2a26` |
| [Run 7b 发布配方](review-input-abi/release-recipe.toml) | `fd819634fa4c0fce64b9024ffd203488442386f65dc0658343ddb4781259959a` |
| [rc7b-touch-audio-sleep-loc.patch](inputs/rc7b-touch-audio-sleep-loc.patch) | `be99e6718314c24eefeb9aeeed00c086352d38e3e1ae37918d69bf181b52765e` |
| [T970Audio HAL 可执行文件](review-input-abi/images/T970Audio.driver/T970Audio) | `3847bb4e993371ca83e60ca44e1dbf0bee3621b52119ca3d3dd35c99e966fd49` |
| [Addon](review-input-abi/images/kernel.macho.gpuaddon) | `d30895ee5be3d5877288ecd8275912e94b20cbc9f3f2f2b0aa995605e1a7807d` |
| [Owner trustcache](review-input-abi/images/kernel.macho.trustcache) | `9516f7f4d31e2018a1359e60388178efcb378d83b645b7a0449c7640323ce666` |
| [构建收据](review-input-abi/images/build-receipt.json) | `5b606d68037aac3103f7508a68f97ce7345a700070535963a48d17b5b4ae56b6` |
| [Stage 1 JSON](review-input-abi/images/preflight/report.json) | `af26f47848735534478974beefee0d4716243545372d48279964a3fb526d3322` |
| [Stage 2 独立裁决](stage2-abi-verdict.md) | `e018e7b76dd0306e1a29e783fa165b133c52f57166a75d84ef8ea327dd496f8a` |
| [源码配方检查](review-input-abi/evidence/source-recipe-audit.json) | `bb455c13a65c8dc4e99e1e321eedf45ffd363f4a47c41e3c96c2a72103de55fd` |
| [常规 addon 合并产物](review-input-abi/normal-audio-pack/gpu-b2-daily.addon) | `8e64deda5804d28103d9f30697ff43af8be8a5e8344967b14a86c0dea3d9ef51` |
| [常规 owner trustcache](review-input-abi/normal-audio-pack/owner-trust.bundle) | `31678fa94e507b17d267251db05b7c1c9209ac1f9d0e0acd6801fc3f0c83b120` |
| [本机审查包 SHA-256 清单](review-packet-abi.sha256) | `9b86180570a54a6d3c696cd13aff0ff27397f2151876df638f80a3d29fe66fc0` |

## 审查结果

| 阶段 | 结果 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`。原版 `verify-release-invariants.py` 通过 487 项检查，与 Run 5b 的逐项比较通过。同一检查器对源码配方的输入哈希、默认引导参数、内核指纹和常规 addon 执行 273 项检查，全部通过。[执行日志](stage1-abi.log) · [报告](review-input-abi/images/preflight/report.md) · [源码配方检查](review-input-abi/evidence/source-recipe-audit.json) |
| Stage 2 | `PASS (0 BLOCKs)`。全新 `auto/gpt-6.2-sol` 只读会话使用 `ultra`，独立复算候选镜像、Run 5b 基线、候选内核与发布配方的 SHA-256。TOUCH、ABAS/ALOW、SLEEP 和 LOC 的已链接路径均通过。审查包的 1,958 个文件在审查前后通过同一份清单校验。[独立裁决](stage2-abi-verdict.md) · [会话记录](stage2-abi.log) · [审查后校验](review-packet-abi-after.log) |

## 三项修复

1. 显示驱动为状态 1 设置 `inputPowerRequirement = kIOPMPowerOn`，状态 0 的要求为零。父级撤去电源后，IOKit 可以选择状态 0，`elish-display-sleep=1` 时由现有工作循环关闭背光。[显示驱动](review-input-abi/dependencies/NativeLegacyDisplay.cpp#L635)
2. 蓝牙控制会话 ID 在创建 nexus 时写入上下文，再绑定到 channel 和 ring。收发回调在访问 FIFO 前校验会话、nexus 和 ring。UART 工作线程在同一把锁内完成会话校验、FIFO 取数、`qbt_transmit` 和 `qbt_step`。通道完成连接后才允许发送 ring 通知，通知期间持有引用，关闭路径等待通知结束。[UART.SK](review-input-abi/dependencies/src/qbt_transport.c) · [蓝牙工作线程](review-input-abi/source/package/T970Bluetooth.cpp)
3. 每次连接先登记为等待就绪，ring 保留首个命令，直到工作线程完成会话切换并发布该会话的控制器状态。旧会话的半个 H4 数据包会触发控制器重置，ROM 指令发出前清除旧解析状态和缓冲区。上电结果按会话 ID 发布，挂起的显式请求或新会话的自动拉起均可继续。正常断开仍走 500 ms 空闲期限。[上电与故障处理](review-input-abi/source/package/T970Bluetooth.cpp) · [传输核心](review-input-abi/dependencies/src/qbt_core.c)

## 构建与镜像证据

- Run 5b 基线树为 `07ae1052d1fc55e0497af9f1a52ab036b2bb22b1`。新合并补丁影响 27 个跟踪路径，重放后 310 个文件逐项匹配源码清单。常规构建入口使用的四份已修补蓝牙源码与 WSL 编译输入逐字节一致。[补丁重放](review-input-abi/evidence/patch-replay.log) · [源码清单](review-input-abi/evidence/rc7b-source.sha256) · [构建入口复核](review-input-abi/evidence/uart-sk-entry-check.log)
- 使用 Run 5b 的已验证中间产物，Clang 24 重编 20 个对象，编译器诊断为零。完整重链接和预链接后的内核包含 26,447 个外部定义符号，未定义与重复符号均为零。十项内核指纹中，五项与 Run 5b 完全相同，另外五项保留了受控调用、分支和立即数模式。对最终链接的反汇编复核对应地址重定位。[构建日志](build-kernel-abi.log) · [链接清单](review-input-abi/evidence/link-inventory.json) · [指纹](review-input-abi/images/kernel-fingerprints.json) · [地址复核](fingerprint-review-kernel-abi/relocations.log)
- Audio HAL 重新编译并使用 `rcodesign` ad hoc 签名，生成 4 KiB 签名页，标识符为 `org.unixnu.t970.audio`。macOS `codesign --verify --strict` 复核通过。与 Run 7 相比，HAL、addon 和 trustcache 均逐字节相同。与 Run 5b 相比，只有第 4 个 trustcache 模块替换了 HAL 的 CDHash，由 `31b06329bd11fb027da52547c8f84201d9a262d8` 更新为 `b0b2442712f318503d6d6251f65973c877fdef8a`。[签名复核](hal-native-signature.log) · [Addon 收据](review-input-abi/images/addon-receipt.json)
- 常规 `pack-b2-persist.sh` 要求传入签名 ABI v4 HAL，并验证内核的 ABI 符号。用真实 donor 运行 addon 合并和校验步骤，产出 33 文件的 addon 和含 8 个本地 CDHash 的 owner 模块。实际 Run 7b 内核和 HAL 通过校验，从 Run 5b 提取的 ABI v3 内核与 HAL 分别被拒绝。常规产物中的 ABI v4 HAL、系统 Bluetooth HAL、launchd 缓存及 J120 策略与候选镜像内的相应文件逐字节相同。[常规打包日志](review-input-abi/evidence/normal-audio-pack.log) · [打包产物](review-input-abi/normal-audio-pack) · [复现脚本](verify-normal-audio-pack.py)
- 从本机镜像重新读取 FAT 并核对有效载荷。相对 Run 5b，文件内容变化限于内核、含已签名 HAL 的 addon 和 owner trustcache。79 个 addon 路径的顺序与权限通过核对，44 个 SLPI 文件、55 项引导参数（943 字节）、11 项文本修正、ADT 和 Data 种子与基线一致。J120 的 XPCService 和 Daemon 中 `com.apple.WebKit.GPU` 限额均为 512/512 MiB。[FAT 复核](local-packed-proof.json) · [镜像清单](review-input-abi/images/fat-inventory.json) · [Donor 字节](review-input-abi/evidence/donor-fixup-bytes.json)
- 构建和打包以私有挂载空间隔离。构建前后，`wt-b2-persist` 的 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，跟踪工作树状态为空。UniXNU 核心未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空。`build/sprint-hil-06b` 位于只读挂载的构建目录下。Windows SSH 用于连接 WSL，产物保存在 WSL 和本机审查目录。此次验收范围为离线构建、打包与审查，实体平板背光、蓝牙和其他运行行为未测。[构建前](review-input-abi/evidence/protected-before.txt) · [构建后](review-input-abi/evidence/protected-after.txt) · [WSL 终检](wsl-final-recheck.log)

独立审查直接核验了提供的源码、对象、已链接代码与镜像字节。审查包范围以外的构建输入通过构建收据核对，11 项文本修正的 donor 函数身份仍待独立验证。[独立审查范围](stage2-abi-verdict.md)

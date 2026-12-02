# Elish HIL Run 5b

2026 年 11 月 30 日。Xiaomi Pad 5 Pro，iPadOS 17.7.11（21H461）。本次执行 WSL 隔离构建、打包和离线审查。

## 镜像与校验值

WSL 镜像大小为 203,501,568 字节。

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-05b/candidate/images/elish-v2-b2-persist-v4-sprint-hil-05b-hil.img
```

| 产物 | SHA-256 |
| --- | --- |
| Run 5b 候选镜像 | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 4 基线镜像 | `41a64efedd4eabe1cb2bfde7d8b24985db2653d51b8406b4eab682a3567b4a2c` |
| Run 5b 内核 | `938d8ca8eb38c5e3048eb307bfec7c2e1cd53de7b4c2aa389e1ea81dcb72af74` |
| Run 5b 发布配方 | `793bb7f744b613ba8e93ae94a64a05c8f6e02d58b8a454191c95bdeab4321d21` |
| Run 4 内核 | `7a3a59c555f9253c145d9f680ec28e10561d9a01088e1e293f62fa799d59e67a` |
| Run 4 发布配方 | `12053a084cb17ff4988e506ce2df420839bbcbd341400dc169077dc0a5543ac8` |

[本机镜像副本](review-input/images/elish-v2-b2-persist-v4-sprint-hil-05b-hil.img) · [WSL 校验](recheck-wsl.log) · [本机镜像验证](local-packed-proof.json)

## 审查裁决

| 关卡 | 裁决 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`。原版 `verify-release-invariants.py` 通过 479 项检查。额外检查验证镜像内的 XPCService 两项限额均为 512 MiB，Daemon 两项也均为 512 MiB。 [执行日志](stage1.log) · [原版报告](review-input/images/preflight/report.md) · [XPCService 检查](review-input/images/preflight/j120-xpc.json) |
| Stage 2 | `PASS (0 BLOCKs)`。全新 `auto/gpt-6.2-sol` 会话使用 `ultra`、`--sandbox read-only --ephemeral --skip-git-repo-check --disable async_compaction`。独立复算镜像、内核和配方的 SHA-256，按序重放三份补丁并逐字节匹配 12 个变更文件，还重新计算了 10 项受控内核指纹。审查包中 1,150 个文件在审查前后均通过校验。 [独立裁决](stage2-verdict.md) · [会话记录](stage2.log) · [裁决与哈希复核](stage2-check.log) · [审查包清单](review-packet.sha256) |

## 变更与验证

| 顺序 | 内核补丁 | SHA-256 |
| --- | --- | --- |
| 1 | `sensors-ipcc-shared-irq.patch` | `ee99b8267344bf2397eabc6d58a5b3ec4154b99a6f77d294ddb6232187ade03f` |
| 2 | `als-autobrightness.patch` | `7b96c88c5c45af4933b26e11ad1faf443d2fe93fbb232001bb401d4cf1c475aa` |
| 3 | `wifi-autojoin-r3-fix.patch` | `2ba4d57aa8ad5dee09cafa8c60dacc7be578e6991ebc5870865912fdcd056b45` |

- 在 `unshare -Urnm --propagation private` 的挂载空间中按序应用三份补丁并构建。链接的 Mach-O 为 `ARM64 EXECUTE NOUNDEFS PIE`，未定义符号为零。符号表包含共享 IPCC 分发、ADSP/SLPI 入口、前后 ALS HID 提供者与原厂事件服务绑定。 [构建日志](build-sprint.log) · [源码差异](review-input/run4-to-run5b.diff) · [链接证据](review-input/linked-evidence.log)
- 两份镜像的 FAT 文件只有 `kernel.macho` 与 `kernel.macho.gpuaddon` 内容变化。addon 共 79 个文件，唯一内容变化是 J120 plist 的 `Version4.XPCService.Override` 下 `com.apple.WebKit.GPU` 的 `ActiveSoftMemoryLimit` 和 `InactiveHardMemoryLimit` 由 300/300 MiB 改为 512/512 MiB。`JetsamPriority` 保持 90。其余 78 个文件逐项按路径、顺序、权限及内容校验，包含签名资产与 44 个 SLPI 文件。trustcache、ADT 和 Data 种子逐字节一致。 [FAT 文件哈希](review-input/images/fat-inventory.json) · [Addon 收据](review-input/images/addon-receipt.json)
- 55 项引导参数共 943 字节，与 Run 4 逐字节相同，包含 `elish-gui-probe-seconds=300`、`data-persist=2`、`elish-smb5-icl=1`、`t970-wifi-ajtrace=1`、`t970-sensors=20`、`elish-haptics=1` 和原有 `elish-hil-run=b2da7a0000000004`。内核构建使用 Run 4 源码清单中的 `board.toml`。打包使用 Run 4 发布配方附带的 `board.toml`，两个配置的 TOML 内容只在 `payload.kernel_args` 有差异。11 项文本修正保持原有顺序、偏移和字节值，逐项核对 21H461 donor 的原始字节。 [构建配置](kernel-build-board.toml) · [打包配置](review-input/board.toml) · [镜像引导配置](review-input/images/unixnu.toml) · [Donor 字节](review-input/donor-fixup-bytes.json)
- 发布配方记录了三份补丁、构建脚本和实际打包的 J120 策略。四处挂载和 UFS 检查的指纹变化来自链接后的地址变化，相关 `bsd_init.o` 与 `ElishUfs.late.o` 逐字节一致。Wi-Fi op 12 仍返回 12 字节能力响应，共用的 ioctl 分发函数包含此次扫描结果修改。 [指纹复核](reviewed-fingerprints.json) · [反汇编](review-input/images/disassembly) · [发布配方](review-input/release-recipe.toml) · [构建收据](review-input/images/build-receipt.json)

`wt-b2-persist` 的 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树状态为空。UniXNU 核心的暂存差异为空，未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`。构建前后复核一致。 [WSL 保护状态](review-input/protected-state.log)

平板访问、Fastboot 调用和 Windows 暂存写入均为零。ADSP 与 SLPI 并行运行、自动亮度和 Wi-Fi 自动关联的实机表现尚未验证。

# HIL Run 7 离线审查

2026 年 11 月 30 日，Xiaomi Pad 5 Pro，iPadOS 17.7.11（21H461）。在 WSL `build/sprint-hil-07` 构建并打包 TOUCH、ABAS/ALOW、SLEEP 与 LOC 集成镜像。

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-07/images/elish-v2-b2-persist-v4-sprint-hil-07-hil.img
```

镜像大小为 203,501,568 字节。[本机校验副本](review-input/images/elish-v2-b2-persist-v4-sprint-hil-07-hil.img) · [WSL 终检](wsl-final-recheck.log)

| 文件 | SHA-256 |
| --- | --- |
| Run 7 候选镜像 | `1b361e36bb837fe84b8c7a59ab0999376daafca1fa02522ddcf00a6d8353e991` |
| Run 5b 基线镜像 | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 7 `kernel.macho` | `441766d533364a0903eb562dcc033dc780cde694462de97f67289943dcac646b` |
| Run 7 发布配方 | `dcd4b9c122001e66baed3549fb439bc6902328d8aece96fea6c59d35e184345c` |
| `rc7-touch-audio-sleep-loc.patch` | `bf5cc2179263dc10b85a06951079d0e76daa4fcec4f4a84bed96f7cac929096b` |

## 审查结果

| 阶段 | 结论 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`。原版 `verify-release-invariants.py` 通过 487 项检查，镜像与 Run 5b 的逐项比较也通过。[执行日志](stage1.log) · [报告](review-input/images/preflight/report.md) · [JSON](review-input/images/preflight/report.json) |
| Stage 2 | `BLOCK (3 BLOCKs)`。全新 `auto/gpt-6.2-sol` 会话使用 `ultra`、`--sandbox read-only --ephemeral --skip-git-repo-check --disable async_compaction`。独立复算的镜像、基线、内核和配方 SHA-256 均与上表一致。审查包的 1,936 个文件在审查前后通过同一份清单校验。[独立裁决](stage2-verdict.md) · [会话记录](stage2.log) · [清单](review-packet.sha256) · [审查后校验](review-packet-after.log) |

## Stage 2 阻断项

1. 开启 `elish-display-sleep=1` 后，显示驱动登记的两个电源状态所需父级电源标志都为零。父级撤去电源标志时，继承的 IOKit 状态选择仍允许状态 1，父级休眠流程因此无法进入状态 0 并关闭背光。[显示驱动](review-input/dependencies/NativeLegacyDisplay.cpp#L635)
2. 蓝牙通道可能比控制套接字晚关闭。`bt_sk_sync_tx` 和 `bt_sk_sync_rx` 回调使用当前全局连接状态，旧通道可能越过新会话边界。发送线程从队列取出数据后，到提交给 UART 前也存在会话切换窗口。[通道回调](review-input/dependencies/src/qbt_transport.c#L187) · [发送线程](review-input/source/package/T970Bluetooth.cpp#L829)
3. 蓝牙重连遇到旧会话未发完的 H4 数据时，`qbt_set_service(false)` 会留下 `-ECANCELED`。新会话的开机请求可能先收到成功应答，随后被旧错误触发关机，并失去该会话的自动重启机会。[传输状态](review-input/dependencies/src/qbt_core.c#L312) · [会话切换](review-input/source/package/T970Bluetooth.cpp#L796)

三项都涉及指定补丁的代码行为。当前候选保留用于复核，Stage 2 通过需要修正补丁后重新构建并重跑两阶段审查。

## 镜像证据

- 在 `unshare -Urnm --propagation private` 的私有挂载空间重放合并补丁。Run 5b 基线树为 `07ae1052d1fc55e0497af9f1a52ab036b2bb22b1`，补丁影响 23 个文件，应用后 310 个跟踪文件与候选清单逐项匹配。Clang 24 重新编译 20 个对象，编译器无诊断。内核完整重链接并预链接，包含 26,443 个外部定义符号，未定义与重复符号均为零。[构建日志](build-sprint.log) · [补丁重放](review-input/evidence/patch-replay.log) · [链接清单](review-input/evidence/link-inventory.json)
- T970Audio 与内核共用 ABI v4。WSL 使用 `rcodesign` 生成 4 KiB 签名页、SHA-256 ad hoc 签名，标识符为 `org.unixnu.t970.audio`。macOS `codesign --verify --strict` 复核通过。addon 内只有该 HAL 可执行文件的字节发生变化，`Info.plist` 与 `CodeResources` 保持逐字节一致。六个 trustcache 模块中，只有第 4 个模块替换了 HAL 的 CDHash，`31b06329bd11fb027da52547c8f84201d9a262d8` 更新为 `b0b2442712f318503d6d6251f65973c877fdef8a`。[签名复核](hal-native-signature.log) · [Addon 收据](review-input/images/addon-receipt.json)
- 两份镜像的 FAT 文件仅有 `kernel.macho`、`kernel.macho.gpuaddon` 和 `kernel.macho.trustcache` 内容有差异。独立读取 FAT 的本机检查逐项核对 79 个 addon 路径及顺序、权限和内容，含签名 Metal 资产与 44 个 SLPI 文件。55 项引导参数共 943 字节，ADT、Data 种子及 11 项文本修正保持相同。J120 的 XPCService 和 Daemon 两处 `com.apple.WebKit.GPU` 限额均为 512/512 MiB。[本机读取证据](local-packed-proof.json) · [FAT 清单](review-input/images/fat-inventory.json) · [Donor 字节](review-input/evidence/donor-fixup-bytes.json)
- 发布配方登记合并补丁、实际重放的休眠依赖补丁、HAL 源码与签名程序、四个可选引导参数和五项受控内核指纹。镜像与配方的 SHA-256 写入构建收据。[发布配方](review-input/release-recipe.toml) · [构建收据](review-input/images/build-receipt.json) · [内核反汇编](review-input/images/disassembly)

`wt-b2-persist` 的 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树状态为空。UniXNU 核心未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空。构建前后校验一致。[构建前](review-input/evidence/protected-before.txt) · [构建后](review-input/evidence/protected-after.txt) · [WSL 终检](wsl-final-recheck.log)

此次验收范围为离线构建、打包与审查，实体平板运行表现未测。独立会话的构建核验范围为构建记录、对象文件和已链接二进制。签名程序二进制及 21H461 donor 原文件保存在构建环境，审查包附有签名程序哈希与 11 项 donor 字节摘录。[独立审查范围](stage2-verdict.md)

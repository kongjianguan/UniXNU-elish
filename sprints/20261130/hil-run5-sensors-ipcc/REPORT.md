# Elish HIL Run 5

2026 年 11 月 30 日。Xiaomi Pad 5 Pro，iPadOS 17.7.11（21H461）。

## 镜像

WSL 构建产物为 203,501,568 字节。

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-05/candidate/images/elish-v2-b2-persist-v4-sprint-hil-05-hil.img
```

| 产物 | SHA-256 |
| --- | --- |
| Run 5 候选镜像 | `0740149113cbcc8adeb06a0ac46f302d244d266c9257e4e0526fab193581b940` |
| Run 4 基线镜像 | `41a64efedd4eabe1cb2bfde7d8b24985db2653d51b8406b4eab682a3567b4a2c` |
| Run 5 链接内核 | `36085d85a522c6f2962d368a7622285c88cad22a249bd78294ed60f5c3942949` |
| Run 5 发布配方 | `a302b407994ccbbb0792cf00a1d50b730f8925bc775c39cc083111990c96ad28` |
| Run 4 链接内核 | `7a3a59c555f9253c145d9f680ec28e10561d9a01088e1e293f62fa799d59e67a` |
| Run 4 发布配方 | `12053a084cb17ff4988e506ce2df420839bbcbd341400dc169077dc0a5543ac8` |
| `sensors-ipcc-shared-irq.patch` | `ee99b8267344bf2397eabc6d58a5b3ec4154b99a6f77d294ddb6232187ade03f` |

[本机镜像副本](review-input/images/elish-v2-b2-persist-v4-sprint-hil-05-hil.img) · [打包收据](review-input/images/pack-receipt.json) · [构建收据](review-input/images/build-receipt.json) · [WSL 校验](recheck-wsl.log)

## 预检

| 关卡 | 结果 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`，原版 `verify-release-invariants.py` 共通过 476 项。 [执行日志](stage1.log) · [报告](review-input/images/preflight/report.md) · [JSON](review-input/images/preflight/report.json) |
| Stage 2 | `BLOCK (1 BLOCKs)`。全新只读会话使用 `auto/gpt-6.2-sol`、`ultra`、`--ephemeral` 和 `--disable async_compaction`，独立复算候选镜像、基线、内核和配方的 SHA-256。 [独立裁决](stage2-verdict.md) · [会话记录](stage2.log) · [裁决与哈希复核](stage2-check.log) |

独立审查从两版镜像的实际载荷中读取 J120 Jetsam 配置。`com.apple.WebKit.GPU` 由签名的 launchd 配置登记为 `GPUExtension.appex`。两版的 `Version4.XPCService.Override` 均将 `ActiveSoftMemoryLimit` 与 `InactiveHardMemoryLimit` 设为 `300` MiB，发布配方要求两项均为 `512` MiB。Stage 1 校验 `Version4.Daemon.Override` 下的 `512` MiB，因而通过这一条检查。修正 XPCService 条目需要改动 Run 4 继承的 addon，超出本次仅应用指定内核补丁的范围。该候选的独立发布门禁处于阻断状态。 [配方](review-input/release-recipe.toml#L870) · [两版策略复核](jetsam-block-evidence.log)

审查包的 69 个文件在独立会话前后均通过 SHA-256 校验。独立会话还从两版镜像重建了内嵌内核和继承载荷，复核五个 IPCC 路由、AOSS 邮箱等待、RPMh 投票与交接、SMEM 锁，以及 Wi-Fi `IFF_RUNNING` 和 `RATES` 路径。 [审查包清单](review-packet.sha256) · [审查后校验](review-packet-after.log)

## 基线与构建证据

- 构建和打包在 WSL `build/sprint-hil-05` 的私有挂载空间执行。Run 4 源码清单通过验证，Run 4 到 Run 5 的实际源码差异与批准的补丁逐字节一致。完成内核链接和预链接，Mach-O 为 `ARM64 EXECUTE NOUNDEFS PIE`，未定义符号为零。链接结果包含唯一 IPCC 中断分发器、共享入口以及 ADSP 和 SLPI 的启动入口。 [构建日志](build-sprint.log) · [实际源码差异](review-input/run4-to-run5.diff) · [链接符号](reference/local-linked-symbols.txt)
- 两版镜像的全部 FAT 文件逐项比较，唯一内容变化为 `EFI/UniXNU/Payloads/kernel.macho`。Android 引导传输、ADT、Data 种子、信任缓存、launchd、签名图形和小组件载荷、Wi-Fi 诊断资产以及全部 44 个 SLPI 资产通过核验。原有 11 项文本修正通过顺序和原始字节验证。 [文件哈希清单](review-input/images/fat-inventory.json) · [Stage 1 报告](review-input/images/preflight/report.md)
- 全部 55 项引导参数共 943 字节，逐字节保留。参数包含 `elish-gui-probe-seconds=300`、`data-persist=2`、`elish-smb5-icl=1`、`t970-wifi-ajtrace=1`、`t970-sensors=20`、`elish-haptics=1` 和原有 `elish-hil-run=b2da7a0000000004`。 [引导配置](review-input/images/unixnu.toml)
- 复核五处因链接地址变化而更新的函数指纹。对应的 `bsd_init.o`、`ElishUfs.late.o` 和 `T970WifiNet.late.o` 逐字节一致。反汇编保留原始控制流、UFS 尾部保护、挂载顺序和 Wi-Fi op 12 能力响应。Wi-Fi `IFF_RUNNING` 和 `RATES` 修复随原有对象保留。 [对象比对](reference/build-evidence.log) · [两版反汇编](review-input/images/disassembly) · [已复核指纹](reviewed-fingerprints.json)
- 构建前后 `wt-b2-persist` 的 HEAD 均为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树干净。UniXNU 核心的暂存差异为空，未暂存差异 SHA-256 均为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`。 [WSL 校验](recheck-wsl.log)

平板访问、Fastboot 调用和 Windows 暂存写入均为零。ADSP 与 SLPI 的实机并行启动和运行表现尚待验证。

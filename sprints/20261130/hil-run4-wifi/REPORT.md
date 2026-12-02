# Elish HIL Run 4

2026 年 11 月 30 日。Xiaomi Pad 5 Pro，iPadOS 17.7.11（21H461）。

## 候选镜像

WSL 路径

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-04/candidate/images/elish-v2-b2-persist-v4-sprint-hil-04-hil.img
```

文件大小为 203,501,568 字节。SHA-256 在 WSL 原件和本机审查副本上分别复算。

| 文件 | SHA-256 |
| --- | --- |
| Run 4 镜像 | `41a64efedd4eabe1cb2bfde7d8b24985db2653d51b8406b4eab682a3567b4a2c` |
| Run 3 基线镜像 | `77fc0b1e65043829509a37a58661468e7905a8439b25773aca7fdc123a999bda` |
| Run 4 内核 | `7a3a59c555f9253c145d9f680ec28e10561d9a01088e1e293f62fa799d59e67a` |
| Run 4 发布配方 | `12053a084cb17ff4988e506ce2df420839bbcbd341400dc169077dc0a5543ac8` |

## 预检

| 关卡 | 裁决与证据 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`，`verify-release-invariants.py` 共通过 471 项。 [执行日志](stage1.log) · [报告](review-input/images/preflight/report.md) · [JSON](review-input/images/preflight/report.json) |
| Stage 2 | `PASS (0 BLOCKs)`，全新会话使用 `auto/gpt-6.2-sol`、`ultra`、`--sandbox read-only --ephemeral --skip-git-repo-check --disable async_compaction`。审查独立重算四项 SHA-256，复核镜像内的内核、两项 Wi-Fi 修复及原生诊断文件。 [裁决](stage2-verdict.md) · [会话记录](stage2.log) · [裁决与哈希复核](stage2-check.log) |

WSL 源码清单及四项 SHA-256 复核通过，本机审查材料 34 项 SHA-256 复核通过。原 `wt-b2-persist` 的 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树为空。UniXNU 核心仓库暂存区为空，未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，与构建前一致。 [构建日志](build-sprint.log) · [WSL 复核](recheck-wsl.log) · [本机清单](review-packet.sha256) · [本机复核](review-packet-check.log)

## 构建与留存检查

- Run 3 源码在隔离目录重建并通过 SHA-256 清单校验，再应用三份 Wi-Fi 补丁。链接后的 `en0` 在挂接、接口标志变更及无线电源变更时同步 `IFF_RUNNING`。Apple80211 扫描与当前网络结果读取 IE 1 和 IE 50，保留 1024 字节 IE 上限，速率表最多写入 15 项。两处更新的内核函数指纹与源码和反汇编一致。op 12 仍返回原有 12 字节能力响应。 [补丁应用](review-input/patch-application.log) · [接口标志反汇编](review-input/linked/wifi-running.asm) · [速率表反汇编差异](review-input/images/fingerprints/wifi_scan_ie_capacity.diff) · [指纹复核](reviewed-fingerprints.json)
- 温控 90/95/84、音频异步功放和 APR、受条件控制的 SMB5 1500 mA、图形与小组件四项修复、传感器和马达四份补丁链均纳入候选。Run 3 的 77 个 addon 文件逐项保留，包含签名图形 bundle、`adrenoprobed` 和 44 个 SLPI 固件文件。Android 引导传输、ADT、11 条文本修正、Data 种子和 launchd 配置均与基线一致。 [构建收据](review-input/images/build-receipt.json) · [源码差异](review-input/integration.diff) · [链接符号](review-input/linked/kernel-symbols.txt) · [打包收据](review-input/images/pack-receipt.json)
- Run 3 的全部 943 字节引导参数逐字保留，包含 `elish-gui-probe-seconds=300`、`data-persist=2`、`elish-smb5-icl=1`、`t970-wifi-ajtrace=1`、`t970-sensors=20` 和 `elish-haptics=1`。 [打包配置](review-input/images/unixnu.toml)

## 原生 Wi-Fi 诊断

镜像包含 iOS ARM64 只读 `wifi-prefs-summary` 和 `com.apple.MobileWiFi.debug.plist` 模板。CLI 由 macOS 上的 iPhoneOS 17.5 SDK 编译并通过 `codesign --verify --strict`，WSL 打包阶段验证了全部签名页，追加唯一 CDHash `c09c62d2f1026e40442576e97e3373b11a764f7c`，保留 Run 3 的全部 2,563 个信任项。两个文件分别位于镜像 addon 的 `wifi-bin/` 和 `diagnostics/`。对导出的只读 donor 配置，macOS 版本输出预期的 `[wifi-ajprefs]` 错误和缺键摘要，输入哈希复核通过。 [签名与编译](native-build.log) · [addon 收据](review-input/images/addon-receipt.json) · [偏好文件检查](native-smoke.log)

自动采集需要新增来宾启动权限与串口转发路径。本候选保留原有启动策略，模板供诊断配置使用，CLI 未注册为 launchd 作业，因此 300 秒看门狗运行中不会自动输出 `[wifi-ajprefs]`。本次范围为离线预检。Wi-Fi 自动关联、原生偏好摘要的来宾执行及串口输出尚未在平板上验证。

本次平板访问、Fastboot 调用与 Windows 暂存写入均为零。

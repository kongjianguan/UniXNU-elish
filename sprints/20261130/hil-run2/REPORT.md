# Elish HIL Run 2

2026 年 11 月 30 日，Xiaomi Pad 5 Pro Elish `551038f4`，iPadOS 17.7.11（`21H461`）。

## 1. 运行时长

**跑到 `t=297`，前两次在约 30 秒停止的现象本轮未复现。** 串口第 4 行记录 300 秒看门狗启动，第 478 行为 `t=30`，第 526 行为 `t=33`，第 2891 行为 `t=297`，此时已有 12 个 GUI 客户端和 29 帧退休记录。第 1 至 2896 行没有内核 panic 记录。串口没有单独记录看门狗到期时刻。 [看门狗第 4 行](run-output/usb-live.log#L4) · [越过停止位置第 526 行](run-output/usb-live.log#L526) · [最终进度第 2891 行](run-output/usb-live.log#L2891)

Windows 于 `15:31:23 +08:00` 执行一次临时 `fastboot boot`，启动回执为 `OKAY`。COM12 采集了 245,768 字节，运行器于 `15:38:23 +08:00` 确认返回 Fastboot。`run-meta.txt` 第 5 行的 420 秒是主机观测窗口，第 6 行确认 `fastboot_back=True`。锁释放后，独立设备查询再次识别 `551038f4`。 [运行器第 3 行](run-output/windows-hil.log#L3) · [Fastboot 回归第 15 行](run-output/windows-hil.log#L15) · [启动元数据](run-output/run-meta.txt#L1) · [独立查询第 53 行](run-output/orchestrator.log#L53)

此轮无分区刷写命令。串口第 100、101、103 行记录 GPT 检查 `gpt=0`，第 102 行记录 `header=reuse-existing-store generation=1`，第 1192 行记录既有持久化 Data 的正常同步。 [分区表及存储复用第 100 行](run-output/usb-live.log#L100) · [数据同步第 1192 行](run-output/usb-live.log#L1192)

## 2. Wi-Fi 自动加入

**本轮未自动连上。** 在完整 2896 行串口中，`type 20 SET`、`RX AssocResp`、`type 21`、IPv4 和 DHCP 的匹配次数均为零。可观察流程到达 `wifid` 读取已启用的接口和目标扫描结果，尚未出现关联请求。 [完整串口](run-output/usb-live.log)

| 信号 | 观测结果 |
| --- | --- |
| `sifflags` | 第 458、544、545 行各记录一次 `en0 rc=0 up=1`，确认内核成功发布。 |
| `ifflags` | 第 585 行首次记录 `pid=45 rc=0 up=1 running=0`，第 666 行为第 20 次。同一进程的 20 次读取都成功，均报告 `up=1 running=0`。 |
| `scan-result` | 第 846 行为 5 GHz，信道 44、RSSI `−31 dBm`、IE 长度 447。第 853 行为 2.4 GHz，信道 6、RSSI `−35 dBm`、IE 长度 435。两条均为 `rc=0 bssid_valid=1`，两个频段各有 8 条记录。 |
| `aks` | 第 493 行是 `keybagd sel=7 rc=0`。第 551、554 行分别是 `securityd sel=7`、`sel=11` 成功。`wifid` 的 `sel=17` 与 `sel=7` 首次成功分别在第 594、602 行，最后一次 `sel=17` 在第 1568 行。36 条已记录的 AKS 查询均返回 `rc=0`。 |

[首次接口通知](run-output/usb-live.log#L458) · [首次接口读取](run-output/usb-live.log#L585) · [首次 5 GHz 结果](run-output/usb-live.log#L846) · [首次 2.4 GHz 结果](run-output/usb-live.log#L853) · [wifid AKS](run-output/usb-live.log#L594)

## 3. SMB5 提流与双电池电流

**1500 mA 限流配置已生效，两处寄存器均由 `0x0A` 变为 `0x1E`。** 第 25 行确认监测已开启。第 42、43 行的首次采样分别读到 `0x1108=0x0A` 和 `0x1370=0x0A`。第 57 行确认在 `rp=3000mA` 条件下写入并读回 1500 mA 配置。第 212、213 行的第二组采样显示两处均为 `0x1E`，第 2846、2847 行的末次采样仍为 `0x1E`。30 组共 1170 个寄存器读数均有效。第 2 至 30 组的两处限流读数均为 `0x1E`。 [提流第 57 行](run-output/usb-live.log#L57) · [第二组回读](run-output/usb-live.log#L212) · [末次回读](run-output/usb-live.log#L2846) · [寄存器 CSV](run-output/smb5-registers.csv)

Run 1A 的两组负载采样为 `−484 mA` 和 `−527 mA`。本轮提流前首组为 `+60 mA`，提流后首组为 `+578 mA`（第 208、209 行，`+302` 与 `+276 mA`）。其后第 6 至 10 组短暂净放电，最低 `−291 mA`（第 979、980 行）。第 1451、1452 行为 `−65 mA`，随后第 1529、1530 行转为 `+252 mA` 并保持正值至末次 `+182 mA`（第 2842、2843 行）。提流后的 29 组中有 24 组为净充电。1500 mA 是寄存器确认的输入限流值，电池净电流来自两个电量计。 [Run 1A 放电读数](../hil-run1/run-output/usb-live.log#L206) · [提流后首组](run-output/usb-live.log#L208) · [最低净电流](run-output/usb-live.log#L979) · [转为净充电](run-output/usb-live.log#L1529) · [末次双电池读数](run-output/usb-live.log#L2842) · [电流 CSV](run-output/battery-current.csv)

## 构建与发布三关

- WSL 在 `wt-b2-persist/build/sprint-hil-02` 隔离构建，基线提交为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。按顺序应用温控 `90/95/84 °C`、Wi-Fi 接口通知、安全诊断、音频 APR 与异步功放、SMB5 1500 mA 与 39 寄存器遥测五份补丁。原工作树和核心仓库以只读方式挂载。五份补丁均应用成功，安全诊断补丁的逆向应用检查通过。 [补丁哈希](inputs/patches.sha256) · [构建日志](build-sprint.log)
- Run 1A 的 `usb-live.log` 有 476 行和 37,238 字节，第 472、476 行为 `t=30`。Run 1B 有 470 行和 36,543 字节，第 470 行为蓝牙探针 `t=15s`，第 464 行为 GUI `t=27`。两份串口均在首次启动服务的窗口停止。旧 VFS 诊断将 `NULL` 传给 ARM64 `copyinstr` 的长度输出参数，该函数在校验源地址前就执行 `*lencopied = 0`。Run 2 移除了整段 VFS 挂钩，保留 AKS、扫描、`ifflags` 和 `sifflags` 跟踪。源代码和链接结果均已核对。 [Run 1A 第 472 行](../hil-run1/run-output/usb-live.log#L472) · [Run 1B 第 470 行](../hil-run1b/usb-live.log#L470) · [旧挂钩](review-input/review-evidence/run1-vfs-trace.txt#L2) · [XNU 源代码核对](review-input/review-evidence/xnu-trace-context.txt#L1) · [安全版补丁](inputs/wifi-autojoin-diagnostics-safe.patch)
- Stage 1 的 `verify-release-invariants.py` 返回 `PASS (0 blocks)`，385 项校验通过。与 v4 HIL 基线相比，镜像有效载荷的差异集中在内核及引导参数。911 字节的引导参数保留 `elish-gui-probe-seconds=300`、`data-persist=2`，追加 `t970-wifi-ajtrace=1 elish-smb5-icl=1`。 [预检报告](review-input/images/preflight/report.md) · [引导配置](review-input/images/unixnu.toml#L13) · [构建凭据](review-input/images/build-receipt.json)
- Stage 2 的全新只读 `codex exec` 以 `auto/deepseek-v4.1-flash`、`ultra` 和 `--disable async_compaction` 运行，返回 `PASS (0 BLOCKs)`，独立复算了两份镜像、候选内核及配方的 SHA-256。补充只读复核亦返回 `PASS (0 BLOCKs)`。 [独立裁决](stage2-accepted.md) · [会话记录](stage2.log) · [补充裁决](stage2-bounded-verdict.md)
- Stage 3 在复制到 Windows 前、临时启动前和返回 Fastboot 后重新核对 SHA-256。原工作树状态为空，核心仓库暂存区为空，核心仓库差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`。持有设备锁的 `run_win_hil.ps1` 在第 121 行执行 `fastboot -s $Serial boot $ImagePath`。本机归档的串口和启动元数据通过 Windows 原始文件的 SHA-256 校验。 [复制前](run-output/stage3-before-staging.json) · [启动前](run-output/stage3-before-boot.json) · [启动后](run-output/stage3-after-boot.json) · [运行器源码第 121 行](run-output/run_win_hil.ps1#L121) · [串口和启动元数据哈希](run-output/windows-capture.sha256)

| 文件 | SHA-256 |
| --- | --- |
| 候选镜像及 Windows 启动副本 | `516a830a62333468c934be2595224a557827f8c0c96488e379c85c805a98db0b` |
| v4 HIL 基线镜像 | `8454444590ad6d293fab2f839aeb5205cfeb712029174226e0b5828ab0edef51` |
| 候选内核 | `2129e55ccd376c20700034eefd6ee0b60ff160523ede4023e5c53b284841673b` |
| 发布配方 | `a88f3202f5c98ce91fc7ce8e0eaf6777713941555839dfeb5064b35a9d9fd8e1` |

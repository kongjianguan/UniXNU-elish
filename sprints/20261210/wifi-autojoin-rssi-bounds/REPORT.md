# Wi-Fi 自动连接回归：根因定位与最小补丁

2026-12-11 · Xiaomi Pad 5 Pro（elish, 551038f4）· iPadOS 17.7.11（21H461）
本轮全部为静态与归档证据分析，未占用设备、未 fastboot boot、未刷机。

## 结论（按置信度排序）

### 1. 根因（高置信）：当前显示线程构建的镜像缺少 Wi-Fi 自动加入修复集，自动加入在候选评估阶段被 RSSI 阈值全部拒绝

- 自动加入的硬门槛是 `APPLE80211_IOC_RSSI_BOUNDS`（type 106）。驱动缺该 GET 时返回 `EOPNOTSUPP(102)`，21H461 `wifid` 的 `WiFiDeviceOpen` 无法把阈值写入 `WiFiDevice + 0x100`，该字段保持初始值 `7`。候选比较为有符号比较 `rssi < threshold`，现场候选 RSSI 为 −29…−41 dBm，全部小于 7，CoreWiFi 记录 `Below minimum RSSI threshold`，自动加入在发出 type 20 之前退出。
- 该失败链在 Run 28 现场日志被直接观测，Run 29 已确认并给出补丁：`specs/wifi-autojoin-spec.md`、`sprints/20261130/hil-run29-wifi-autojoin/REPORT.md`（证据 `decoded-corewifi-only.txt:172,260,381`、`COM12.log:2805,6313`）。
- 修复（type 106 返回 `{1, -100, -20, -75}`）已编译进 12 月 9-10 日的 R45 交付镜像并在真机上自动加入成功（关联、DHCP、DNS、TCP 全链路）：`.local/r45-watchdog-fail-closed/.local/r45-delivery/r45-diag-900-20261210t0521z/final-capture/usb-live.log:1508-1596`（`[wifi-ajtrace] scan-result ... rssi=-39` 后 type 20 → `join finished: module result 0` → DHCP `192.168.1.92`）。

镜像级证据（strings 检查，本轮实测）：

| 镜像 | `wifi-ajtrace` 字符串 | `t970-wifi-ajtrace=` 启动参数 | 真机自动加入 |
| --- | --- | --- | --- |
| `elish-v2-b2-persist-v4-sprint-hil-45-metrics-900-fail-closed-debug-hil.img`（12-10，R45 交付） | 11 处 | `=1` | 成功（r45-diag-900 运行 E） |
| `usb-edb25-188m-boot-watchdog-debug-hil.img`（12-11 11:40，显示线程 GPU 实验镜像） | 0 处 | 无 | 失败 |

- 12-11 19:00 以后全部 GPU/fence 实验 boot（`fat-boot-compare`、`fence-atomic-live`、`no-fence-control`、`gpu-*`，均使用 188m 镜像）串口一致表现为：PCIe RC0 link up → MHI M0 → `en0 is up` → 连续扫描（`Wi-Fi scan complete APs=` 最多 128），但 **type 20/21/22 关联请求为 0**，EDB2 心跳 `pong ... ip=none`（`.local/dag-bangdream/console/gpu-perf-live.pB3Xy6j1/measure.log`）。串口中的 `type 207` 是误匹配，真实关联请求为零。
- WSL 受保护源码树 `wt-b2-persist/package/T970WifiNet.cpp`（SHA-256 `0f32ed5735a5832609d43e55dc98e0b38702745ff94c08898721122f5b3efbd9`）确认不含 `kRssiBounds` 与 `[wifi-ajtrace]`，与 188m 镜像内容一致。显示线程的镜像构建走 `build-mainline-edb.sh` 直接使用该树，未叠加 sprint-hil-26 之后的 Wi-Fi 修复补丁，回归即来自这条构建路径。

### 2. 已排除的假设

- **USB 通道（ath12k/dwc3/c3-usb/EDB 共用路径）**：排除。Wi-Fi（QCA6390）走 PCIe0 + MHI，所有失败 boot 中 `PCIe RC0 link up elapsed_ms=12`、BDF 下载、station 注册、`en0 is up` 均正常（`no-fence-control.qlRsfU7T/boot/serial.log:251-430`）。
- **电源管理 suspend/resume**：排除。失败 boot 中扫描持续运行且结果完整，无 PCIe 掉链或电源事件。
- **凭据持久化**：排除。手动加入无需重输密码，join 携带 `key len 32` 有效凭据（`edb25-observe-game/serial.log`）。
- **pogo/USB1 host 停止（运行 E 的 SMMU teardown 失败）**：与 Wi-Fi 无关（不同总线），已有 `sprints/20261210/hil-run45-display-path/pogo-sleep-stop.patch` 跟踪。

### 3. 次要观察（不阻断自动加入，暂不处理）

- 同一 188m 镜像在 13:18/13:25 操作员驱动会话中手动 join 成功并走通 DHCP/DNS/TCP；其中 observe-game 第一次 join 硬件关联成功（`RX AssocResp ... status=0 aid=1`）后随即被 `leave`/`DEAUTH_LEAVING` 拆除（type 21 返回 2），第二次 join 成功。该"首连即拆"现象待修复集恢复后复测确认。
- 当前 WSL 树 `fill_result()` 仍置 `rate_count = 0`（缺 RATES 补丁）。Run 2/R3 审计未发现空 RATES 直接拒绝分支，但 `wifi-rates.patch`（`sprints/20261130/wifi-autojoin-r2/`）建议在 RSSI 修复验证后按需叠加。

## 三段判定

| 段 | 判定 | 依据（日志关键字） | 失败时最可能模块 |
| --- | --- | --- | --- |
| 1 扫描 | 正常 | `Wi-Fi scan complete APs=N`；`[wifi-ajtrace] scan-result ... rssi=-39` | — |
| 2 关联 | 无人值守时 0 次 type 20 | `join 21H461 mode`（仅操作员会话出现）；`type 20 set len 856` | 21H461 CoreWiFi/UAJM 候选评估（RSSI 阈值） |
| 3 DHCP/DNS | 关联后正常 | `dhcp in type 5 ... yiaddr 192.168.1.92`；`dns out/in` | — |

## 最小补丁

`wifi-rssi-bounds-rebase.patch`：针对 WSL `wt-b2-persist/package/T970WifiNet.cpp`（SHA-256 `0f32ed57…`，896 行）重新落位的 type 106 修复，内容与 Run 29 `route-wb-rssi-bounds.patch` 一致：

1. 枚举增加 `kRssiBounds = 106`；
2. 增加 16 字节 `rssi_bounds` 结构与编译期大小断言；
3. GET 分支返回 `{version=1, min=-100, max=-20, threshold=-75}`，复用现有 `copy_out`。

安全论证：仅新增一个只读 GET case，不触及关联/扫描/中断/内存路径；代码形状与 R45 交付镜像中已编译并真机验证的实现逐字相同（`.local/review/r45-stage2-alma-a938b7df/compiled/sources/package/T970WifiNet.cpp:916-918`）。应用方式：在显示线程的构建工作树（受保护树只读，禁止原地改）执行 `git apply --whitespace=error-all wifi-rssi-bounds-rebase.patch` 后重建镜像。

离线验证（本轮已完成）：

- `git apply --check --whitespace=error-all` 通过（隔离仓库，基线为 WSL 树当前文件）。
- 应用后文件 SHA-256 `6eba24dbbe1640ce752eee7c3a3b2f8a4a32564d1d5168988e079b921851aa69`，与手改目标文件逐字节一致。
- 未在 Mac 侧编译：需要 WSL 的 XNU 头与 Clang 24，重建镜像时由构建流程覆盖。

## 上机验证清单（全部走 USB CDC 串口，≤6 步）

前置：显示线程构建工作树应用本补丁后重建 `*-debug-hil.img`，镜像 strings 应含 `[wifi-ajtrace]`；临时 `fastboot boot`，`capture_cdc.py` 采集 ≥600 秒。

1. 启动后观察 `[c3-wifi] PCIe RC0 link up`、`en0 is up`（预期照旧）。
2. `key home` 解锁后等待 ≤120 秒，预期串口出现 `[wifi-ajtrace] aks wifid sel=17 rc=0` 突发与 `[wifi-ajtrace] scan-result ... rssi=-3x rates=8/12`（Rates 若为 0 则需叠加 `wifi-rates.patch`）。
3. 预期出现 `join 21H461 mode 2 ... key len 32` 与 `type 20 set len 856 val 0 -> 0`（修复前为 0 次）。
4. 预期 `wlan0: RX AssocResp ... status=0`、`join finished: module result 0`、`type 21 ... val 1`。
5. 预期 `dhcp in type 5 ... yiaddr 192.168.1.92`，随后 `dns out/in` 与 `tcp out/in syn/syn-ack`。
6. EDB2 心跳预期 `pong ... ip=192.168.1.x`（修复前 `ip=none`）；游戏与调试工具联网恢复。

若第 2 步 sel=17 突发出现但无 scan-result/无 join，则阻断点移到已知网络装载或 `DisableWiFiAutoJoinUntilFirstUserJoin` 粘滞，需要 `wifi-prefs-summary` 一次只读输出再定位；若第 4 步出现首连即拆（`leave` 紧跟 `associated`），单独追驱动 join 完成事件路径。

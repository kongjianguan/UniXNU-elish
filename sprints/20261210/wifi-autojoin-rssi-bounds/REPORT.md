# Wi-Fi 自动连接回归：根因定位、构建路径修复与镜像重建

2026-12-11 · Xiaomi Pad 5 Pro（elish, 551038f4）· iPadOS 17.7.11（21H461）
本轮全部为静态分析、离线构建与镜像级验证，未占用设备、未 fastboot boot、未刷机。

## 构建路径差异：修复为什么丢了

历史上带修复的构建路径与当前显示/帧率镜像的构建路径是两条线：

1. **R45 交付线（修复在）**：`build-run44-kernel.py` 把 `sprint-hil-26-gfx-wifi/kernel-build/source/package/T970WifiNet.cpp`（已叠加 run-28/29 修复，SHA-256 `1efc7056…`）拷入 `sources/package/` 后用记录的编译命令重建，并把 `t970-wifi-ajtrace=1` 写进打包配方的启动参数。修复以**文件 overlay + 打包配方**的形式存在，从未提交进受保护树。
2. **显示/EDB 线（修复丢）**：`build-mainline-edb.sh` 直接用 `wt-b2-persist/package/T970WifiNet.cpp`（SHA-256 `0f32ed57…`，最后一次触及该文件的提交早于 run-29）经 `build-t970-wifi.py` 编译，打包时启动参数取自 `usb-edb25.img` 的 `unixnu.toml`，从未包含 `t970-wifi-ajtrace=1`。显示线程 12-11 从 R45 参数行派生自己的参数行时只保留了 `elish-r45-watchdog=1` 等，丢掉了 ajtrace。

即：丢点在于 R45 的修复以 overlay 文件与配方参数存在，而显示路径消费的是受保护树的原生文件与自己的 TOML，两条路径没有共享修复载体。附带发现：显示线程 12-11 11:32 的新版 `wt-usb-install/patches/inputs/prepare-kernel-offline.py` 引用的 `patches/inputs/elish_debug_device.inc` 已不存在（文件被移动未同步路径），显示路径下一次内核构建会在该行失败，需 lead 转告编码侧修复。

## 重建与离线验证

在 WSL 独立副本中重建了显示路径镜像（未触碰受保护树，`git status` 为空；副本内写入均落在新 inode，原树 `kernel.macho`、`libT970Wifi.a` 等构建产物的 SHA-256 与 12-11 03:14 构建一致）：

重建相对显示路径基线的改动（全部在独立副本 `wifi-ajfix/wt`）：

1. `package/T970WifiNet.cpp`：`0f32ed57…` → R45 版 `1efc7056…`（含 type 106 RSSI bounds、ajtrace ioctl/scan-result 探针、扫描速率填充）。
2. `tree/kits/elish/KeyStoreProbe.cpp`：→ R45 版 + 末尾 6 行 shim：`elish_ramoops_enqueue` 转发到现有 `elish_ramoops_log`（R45 版 ElishUfs 的新异步队列 API 在显示路径不存在；ajtrace 行低频且限流，同步写与旧驱动日志路径一致）。该文件同时定义 `elish_wifi_autojoin_trace_enabled`（读启动参数 `t970-wifi-ajtrace`）与 AKS 探针。
3. `build/prepare-kernel-offline.py`：修复显示线程重构后失效的 `elish_debug_device.inc` 引用路径（指向 R45 xnu-work 中的现存文件，内容与 03:14 构建逐字节一致）。
4. 打包：按 `pack_edb25_watchdog` 同一规范流程（`mformat` 同参数重建 FAT + `mkbootimg` + 往返校验），替换 `Payloads/kernel.macho` 并在 `unixnu.toml` 的 args 行追加 ` t970-wifi-ajtrace=1`；gpuaddon、trustcache、ADT（设备树）、scratch-data 与外层 UEFI shim 链逐字节保持基线不变。

产物与三项验证（完整数据见 `.local/wifi-regression/verify-wifi-ajtrace.txt` 与 `offline-pack.json`）：

| 项 | 新镜像 | 188m 基线 | R45 交付（12-10） |
| --- | --- | --- | --- |
| 镜像 | `usb-edb25-wifi-ajtrace-debug-hil.img` `1fb7a4e1…` 199307264 B | `643ad5d9…` | `895e06d` 候选 |
| (a) `wifi-ajtrace` 字符串 | 6 处（aks / enabled / ioctl / scan-result / args 行 / 参数名） | 0 | 11 |
| (b) args 含 `t970-wifi-ajtrace=1` | 1 | 0 | 1 |
| (c) `rssi_bounds{1,-100,-20,-75}` 16 字节常量 | 1 | 0 | 1 |

(a) 的 6 对 11：R45 多出的 5 条是 ifflags/sifflags/visible/file-listener 接口态探针，来自 R45 系独有的 XNU 补丁（`t970-wifi-autojoin-trace.patch` 改 `bsd/net/if.c`、`dlil.c`，及 run26 fileops 补丁）；显示路径的 XNU series 不含它们。判断自动加入成败所需的全部探针（AKS sel=17、type 106 ioctl、候选 scan-result rssi/rates、enabled 门）已齐备；是否把 R45 的接口态探针补进显示路径 XNU series，属显示线程的 series 管理，不阻断本修复。

内核：`fb062698…`（12-11 03:14 显示路径基线）→ `e0a1cedb…`（本重建）。打包收据：`offline-pack.json`（外层 kernel/UEFI shim、gpuaddon `358ea5e0…`、trustcache、ADT 均与基线逐字节相同）。

## 上机后 3 步确认自动加入成功

前置：lead 排期窗口；`fastboot boot` 该镜像后 USB CDC 串口采集。镜像在 WSL：`/home/misaka/workspace/unixnu-elish-build/wifi-ajfix/usb-edb25-wifi-ajtrace-debug-hil.img`。

1. **触发与评估**：`key home` 解锁后 ≤120 秒，串口应出现 `[wifi-ajtrace] enabled`、`[wifi-ajtrace] aks wifid sel=17 rc=0` 突发，以及候选 `[wifi-ajtrace] scan-result ... rssi=-3x rates=8/12`（修复前这段为空，阈值 7 拒掉全部候选）。
2. **关联**：应出现 `join 21H461 mode 2 ... key len 32`、`type 20 set len 856`、`wlan0: RX AssocResp ... status=0`、`join finished: module result 0`、type 21 返回 1（修复前 0 次 type 20）。
3. **联网**：应出现 `dhcp in type 5 ... yiaddr 192.168.1.x` 与 DNS/TCP 流量；EDB2 心跳 `pong ... ip=192.168.1.x`（修复前 `ip=none`），游戏与调试工具联网恢复。

若第 1 步出现但第 2 步无 type 20，则按 `[wifi-ajtrace] ioctl ... type=106 rc=0`（应为 0，非 102）与 scan-result 的 rssi/rates 判断剩余缺口；若第 2 步出现"关联成功即被 `leave` 拆除"（observe-game 13:25 首连现象），单独追驱动 join 完成事件路径。

## 上机风险与显示/帧率影响

- **不涉及显示/帧率路径**：gpuaddon（Turnip/Mesa bundle）、trustcache、外层 UEFI/BootShim、scratch-data 与基线逐字节相同；内核差异仅在 Wi-Fi 驱动对象、KeyStoreProbe 的 ajtrace 门与 kern_exec 调试 include（与 03:14 基线一致）。不触碰 DPU/GPU/提交/围栏代码。
- **开销**：ajtrace 探针仅在 `t970-wifi-ajtrace=1` 时输出，且各有 12–300 条限流；如需零开销可在 TOML 中改回缺失该参数（探针全部静默）。
- **kernel.macho.adt 实为设备树 blob**（含 J120AP/elish/sm8250 属性，无内核哈希绑定），换内核无需重签。
- 最小补丁 `wifi-rssi-bounds-rebase.patch` 仍保留在本分支，适用于只想补 type 106 的场景；本次重建采用整文件换入 R45 版驱动（含 ajtrace），验证面更完整。

## 交付物（本分支）

- `sprints/20261210/wifi-autojoin-rssi-bounds/wifi-rssi-bounds-rebase.patch`：针对 WSL 树当前源的最小 type 106 补丁（第一轮产物）。
- `sprints/20261210/wifi-autojoin-rssi-bounds/wifi-ajtrace-rebuild.patch`：本轮重建相对显示路径基线的完整源级 diff（T970WifiNet.cpp 整文件 + KeyStoreProbe.cpp 整文件 + enqueue shim + prepare-kernel-offline.py 路径修复）。
- `sprints/20261210/wifi-autojoin-rssi-bounds/REBUILD.md`：重建配方、收据与验证原文。
- 离线检查已在本轮通过：check-docs / validate-dag / test-gates（41 项）。

## 根因（高置信）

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

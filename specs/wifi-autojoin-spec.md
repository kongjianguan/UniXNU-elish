# 良定义问题规格书：iPadOS 17.7.11 (21H461) Wi-Fi 自动加入（Auto-Join）未触发

日期：2026-12-03
目标平台：Xiaomi Pad 5 Pro (`elish`, SM8250-AC, QCA6390) · 原生 iPadOS 17.7.11 (`21H461`, `iPad7,1` / `j120ap`)
当前实测基线：Run 25a (`elish-v2-b2-persist-v4-sprint-hil-25-als-hil.img`, `kernel.macho` `4d7ecadd...`, `gpuaddon` `d391ad45...`)
证据来源：
- `21H461` 完整静态逆向报告（`re_wifi_autojoin_report.md`，反汇编供体 `wifid` + `dsc-21H461` `CoreWiFi` / `MobileWiFi` / `WiFiPolicy` / `IO80211` / `MobileKeyBag` + Run 25a 实际打包内核与 `run25a-manual-usb-live.log`）
- 上游 GitHub 调研报告（`notes/upstream-github-survey-2026-12-02.md`）

---

## 1. 问题现象与实测边界

1. **已证实事实**：
   - Run 25a 解锁进入主屏后，持续扫描到已保存的 2.4GHz（Ch 1，`-29 dBm`，`rsn=1 wpa=1`，12 rates）与 5GHz（Ch 44，`-31 dBm`，`rsn=1 wpa=1`，8 rates）热点，共完成 46 次 `wifid` 后端扫描；
   - **但驱动侧收到的 `type 20`（关联）、`type 21`（关联结果）、`type 22`（断开）全部为 0 次**（`T970WifiNet.cpp:925-933` 走独立打印通路，不受 300 条 ioctl 打印上限截断）。
   - 用户进入“设置 -> Wi-Fi”手动点击同一已保存网络时，无需重新输入密码即可立即连上（早期日志已证实手动路径发出 856 字节 `type 20` 并返回 `type 21 == 1`）。
2. **已排除的无效猜测（严禁重复返工）**：
   - `wifi-running.patch`（`up=1 running=1`）、`wifi-rates.patch`（12/8 速率）、`wifi-autojoin-r3-fix.patch`（`read_scan_result` 容量检查）、`type 12` 能力掩码均**已编译生效于 Run 25a 内核中**，重复打这些补丁无效。
   - `service xpc mount 0/-1` 是 `T970WifiStack.cpp:2233-2239` 误读陈旧弱全局符号（`0xfffffff00c2420b8`/`bc`）导致的假报警；真实挂载变量 `_elish_services_stage` (`0xfffffff00c3483e0`) 与 `_elish_services_error` (`0xfffffff00c230f78`) 已在 `_native_gpu_addon_prepare` 中通过 `stage==5, err==0` 断言。
   - `[wifi-ajprefs]` 在 Run 9b / Run 25a 串口零输出的原因已查明：`org.unixnu.elish.wifi-prefs-summary` 定向到 `/dev/console`，而内核 `_console_write` (`0xfffffff00ba56174`) 在 `_disableConsoleOutput` (`0xfffffff00c2b2ae0`) 非零时静默丢弃输出；`COM12` 的可靠通道是 `elish_ramoops_log` (`0xfffffff00c048c18`) -> `ElishUfs` CDC 环形缓冲。

---

## 2. `21H461` 完整自动加入调用链与门控矩阵

### 2.1 手动连网与自动加入的精确分叉
- **手动连网（已可用）**：`WFJoinOperation` -> `associateWithParameters:reply:` (`0x2053b76f8`) -> `wifid` `0x10013f568` -> `0x10013f95c`（显式指定目标，完全绕过 `CWFAutoJoinManager`）。
- **自动加入（当前阻断）**：
  1. **触发与首解**：
     - `WiFiManagerScheduleWithQueue` 在 `0x100084998` 内联执行首次解锁更新（**早于** `0x100084b48`/`0x100084bb0` 的初始接口发现；设备集 `WiFiManager+0x68` 此时为空），因此可能提前消耗一次 `0x1d` (`unlocked`) 触发；
     - 后续 `en0` 就绪可经 UAJM 初始化发 `0x08` (`power_on`, `0x1000eea04`) 或经 `__WiFiDeviceManagerUpdateInterfaceFlags` (`0x1001392dc` `SIOCGIFFLAGS` 检查 `IFF_UP` 置位 `+0x1f00`) 发 `0x26` (`iff_up`, `0x100139340`)；
     - 均汇入 `WiFiDeviceManagerStartAutoJoinAndReply` (`0x100027d14`) -> 校验 `type 254` 非空通道表 (`0x100027e20-0x100027e34`) -> `CWFAutoJoinManager performAutoJoinWithParameters:reply:` (`0x10002849c`)。
  2. **守护进程准入回调（`wifid` `0x100134608`）**：
     - 依次校验：`+0x8e1`（Wi-Fi 启用）、`+0x1460`（UserAutoJoin）或 `+0x1158`（priority-link）、`+0x14 == 1`（设备供电）、无 Ad-hoc/P2P/MIS/BT SCO/AWDL/deferral、`+0x1110`（非零热管理索引）、`+0x1108`（`WiFiBatteryManager isPowerResourceAvailable:` `0x1000ba984`）、`+0x990/+0x994`（Watchdog）、`+0x1f00`（接口就绪锁存）。
  3. **已保存网络发布与逐项适格性（`CoreWiFi` `0x1b260aa74`）**：
     - `WiFiManagerGetKnownNetworksCache` (`0x100080c64`) 按 `CoreWiFi/UnifiedKVS` 与 `Version > 13` (`0x10002fba0`) 选择 `com.apple.wifi.known-networks` 或传统 `SCPreferences` (`com.apple.wifi-networks.plist`, Class C)，经 `setKnownNetworks:` (`0x1000f31f0`) 交给 UAJM；
     - CoreWiFi 在 `0x1b260b238` 检查 `knownNetworks.count`；
     - `__allowKnownNetwork:` (`0x1b2614f5c`) 回调 `wifid` `0x100135390 -> 0x100118e28`，校验 `isAutoJoinDisabled`、`DisableWiFiAutoJoinUntilFirstUserJoin` (`0x100118f20`)、黑名单、位置/实时流量以及**候选密码查询**（`0x100119734 -> 0x1000beb78 -> 0x1000d1aa0 -> MKBGetDeviceLockState (aks sel=17) -> SecItemCopyMatching (0x1000d1d70)`；若返回确定性缺失则走 `0x100119884` 判定不适格）。
     - **高度可疑现场线索**：Run 25a 日志中 10 次重复的 `[wifi-ajtrace] aks wifid sel=17 rc=0` 有 **9 次紧挨在扫描枚举 `EIO` 结束符 2 行之内**（1461–1463、1513–1515、1729–1731），强烈提示 `wifid` 已进入扫描后候选评估/密码凭据路径（`0x1000d1ae4`），需一次性确认该处 `SecItemCopyMatching` 或后续 `0x1b26180cc` 是否拒放。
  4. **扫描、BSS 匹配与最终移交**：
     - `0x1b261244c` 过滤 IBSS/P2P/RSSI/Lockdown Mode 并在 `0x1b2612834` 匹配配置；
     - `__allowJoinCandidate:` (`0x1b2617c7c`) 回调 `wifid` `0x1001365b4`；
     - 通过后经 `0x1b2618170 -> 0x100136ab0 -> 0x100123e8c -> 0x10012472c -> 0x10010bcd0 -> Apple80211AssociateAsync (0x10006fd30)` 发出 856 字节 `type 20` SET。

### 2.2 驱动层已证实缺口（含上游 `kmu1757/UniXNU-t970` 对照）
- `T970WifiStack.cpp:2233-2239` 打印陈旧 `0/-1` 符号（立即可修）。
- 驱动尚未支持：`type 207` (`CHANNELS_INFO`)、`type 423` (country band support)、`type 51` SET 实际状态更新、`type 10` SSID 列表与信道列表解析（上游 `UniXNU/Ath12kWifi#9` 已实现信道列表转发与休眠感知 BSS 老化）；以及 `t970` 证实同硬件 SM8250+QCA6390 上对 `382`/`422`/`481`/`483` 返回 `0`、IE 拷贝限制 384B 等兼容项。
- **但必须诚实区分**：上述驱动缺口均未在当前日志中被证明是阻断自动加入的直接原因；当前缺少的是 `wifid` 内部从触发到首个退出点的关联观测。

---

## 3. 拟定一次性闭环方案（待用户审定后再施工）

### 3.1 第一步：单次精准观测（走 `elish_ramoops_log` -> `COM12`，彻底弃用 `/dev/console`）
在同一次候选测试镜像中，同步完成两件事：
1. **立即修正已知诊断误报**：修正 `T970WifiStack.cpp:2233-2239` 读取真实 `_elish_services_stage` / `_elish_services_error`。
2. **用统一请求 ID 采集 `wifid` / `CoreWiFi` 三段决策检查点并写入内核 `elish_ramoops_log` -> `COM12`**（严禁依赖 `/dev/console`）：
   - **检查点 1（触发与准入）**：`wifid` `0x100008000` 设备集计数、`0x100027d14` 收到的触发码（`0x1d`/`0x08`/`0x26`）、`0x100027e34` `type 254` 计数、`+0x1f00` 锁存态，以及 `0x100134a58` 准入回调返回的布尔值与拒绝原因码。
   - **检查点 2（已保存网络发布）**：`0x1b260b238` `knownNetworks.count`（若为 0 则记录 `0x10002fba0` 所选 store 与 `0x1000f31f0` 数量），以及 `0x1b26152a0` 逐项适格性结果。
   - **检查点 3（BSS 匹配、凭据与移交）**：`0x1b2612834` 匹配结果、`0x1000d1d74` `SecItemCopyMatching` 的 `OSStatus` 与结果存在位、`0x1b26180cc` 候选准入结果，以及是否到达 `0x10006fd30` 与内核 `type 20`。
   - **核验辅助程序与调试模板**：在内核侧对 `_exec_activate_image` (`0xfffffff00bd8c320`) 做路径过滤记录，并在 Data 挂载后只读探测 `/private/var/Managed Preferences/mobile/com.apple.MobileWiFi.debug.plist` 可见性，全部走 `elish_ramoops_log`。

### 3.2 第二步：按精准命中的根因实施原生修复（不走粗糙 hack）
- 若命中 **触发时序/准入拒绝**（如首解早于 `en0` 加入、`+0x1110` 温控索引为 0、`+0x1108` 电源资源拒放、`+0x1f00` 未锁存）：补齐对应内核事件/属性发布或状态同步。
- 若命中 **已保存网络/凭据查询**（如 `UnifiedKVS` / `SCPreferences` / `SecItemCopyMatching` 路径异常或 `DisableWiFiAutoJoinUntilFirstUserJoin` 粘滞）：定向修复对应持久存储/KeyStore 状态。
- 若命中 **驱动 ioctl/扫描兼容**（如 `type 207`/`423`/`10` 信道列表/`382`/`422`/`481`/`483`）：参考 `21H461` 精确线格式与 `kmu1757/UniXNU-t970`、`UniXNU/Ath12kWifi#9` 补齐原生驱动实现。
- （备选兜底策略，仅在确认原生 `wifid` 受不可克服系统限制时才启用，默认不优先）：评估 `kmu1757/UniXNU-t970` 的 Data 持久化 `rejoin` 兜底机制。

### 3.3 确定性验收标准（Definition of Done）
1. **离线双关门禁**：Stage 1 `PASS (0 blocks)`，Stage 2 `PASS (0 BLOCKs)`，受保护 WSL 代码树零变化。
2. **冷启自动连接验收**：平板冷启动进入 iPadOS 并解锁进入主屏幕后，**不打开“设置 -> Wi-Fi”**，30 秒内自动完成已保存 Auto-Join 网络的关联与 DHCP 联网（`COM12` 记录真实 `type 20` -> `type 21 == 1` 成功关联）。
3. **回归验收**：手动切换 Wi-Fi 网络、休眠唤醒后自动重连均正常，且不影响蓝牙共存。

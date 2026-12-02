# Elish b2-persist-v4 Wi-Fi 自动加入调查

2026 年 11 月 30 日 · iPadOS 17.7.11（21H461） · 基线 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`

## 故障位置和已确认的代码缺陷

五份无人值守串口记录里，驱动陆续交付扫描结果，一次 `APPLE80211_IOC_ASSOCIATE`（type 20 SET）也没有收到。手动点击 `CMCC-Zkgy-5G` 后，`wifid` 发出 type 22、type 20，QCA6390 随即完成关联、授权并获得 IPv4 地址。故障已经定位到 **iPadOS 发出关联请求之前**，具体阻断条件仍需启动时取证。

确认了一处直接影响自动加入的接口通知缺陷。Elish 驱动调用 `ifnet_set_flags(..., IFF_UP, IFF_UP)`，该函数更新标志并走路由通知路径。`wifid` 的 BSD 内核事件监听器使用另一路 `KEV_DL_SIFFLAGS`，进入时会读取 `SIOCGIFFLAGS`，然后标记接口就绪并发起自动加入。Elish 的初始化路径缺少该事件。[接口通知修补](wifi-ifup-notification.patch) 在发布 `en0` 的 Wi-Fi 服务后调用原有 XNU `dlil_post_sifflags_msg()`。这一补丁修正了确定存在的通知缺口。

XNU 的协议挂接、`SIOCSIFFLAGS` 和 `wifid` 安装监听器时的主动查询也可以让 `wifid` 得到 `IFF_UP`。历史日志没有记录这些操作的顺序和结果，因此目前**无法确认通知缺口就是这五次启动的共同根因**。独立的[定点诊断补丁](wifi-autojoin-diagnostics.patch)记录事件发送、`wifid` 读到的标志、目标 BSS 的 `copyout` 结果、AKS 查询及 Wi-Fi 偏好文件打开结果。

## 串口证据

手动连接归档为 `v4-wifi-diag-compression-default-20261129-2145/usb-live.log`，第五次无人值守归档为 `v4-wifi-watchdog-exec5-20261130-1335/usb-live.log`。下表行号均指原始日志。

| 阶段 | 手动连接归档 | 第五次无人值守归档 |
| --- | --- | --- |
| 持久存储 | `:83` `seed=match header=reuse-existing-store generation=1` | `:95` 同样复用既有存储 |
| 接口和守护进程枚举 | `:387` `en0 is up`，`:580` `IO80211InterfaceWifidEnumeratedInfra`，`:794` `network attached` | `:440`、`:614`、`:775` 分别出现同样三项 |
| 信道及扫描 ioctl | `:538` type 254 成功，`:539` type 207 返回 `102`，`:595` type 423 返回 `102`，`:609–610` type 27 和 type 10 成功，`:700` type 11 读完本轮结果 | `:571–572` type 254 成功且 type 207 返回 `102`，`:629` type 423 返回 `102`，`:666` type 10 成功，`:705` type 11 成功，`:723` 读完，`:741` type 27 成功 |
| 目标 BSS | `:2533` `CMCC-Zkgy-5G` 5220 MHz、−34 dBm，`:2540` `CMCC-Zkgy` 2462 MHz、−29 dBm | `:493` `CMCC-Zkgy` 2412 MHz、−29 dBm，`:496` `CMCC-Zkgy-5G` 5220 MHz、−32 dBm，`:689` 和 `:692` 再次出现 |
| 关联请求 | 点击前共 0 次。`:2560` type 22 SET 长度 8，`:2564` type 20 SET 长度 856，两者都返回 0。`:2561–2562` 为 WPA2 路径，传入 32 字节 PMK | 全文件共 0 次 type 20 SET |
| 关联完成 | `:2580` `RX AssocResp ... status=0`，`:2582` `module result 0`，`:2589` type 21 `req_val=1`，`:2692` 有 IPv4 地址及收发计数 | 串口最后一条 GUI 时间记录为 `:1584` 的 `t=126` |

第一次到第五次无人值守的 GUI 记录分别到 `t=120`、`297`、`297`、`297`、`126` 秒。每份均为 0 次关联请求。第四次的原始串口已从 Windows 归档只读复制到 [watchdog4.log](evidence/watchdog4.log)，`:2710` 有 `journal_deadline`。300 秒看门狗是配置值，串口提前停止的两次只能证明已捕获的时间段。驱动在常规请求打印达到 300 条以后，仍打印 type 20、21、22 等关联状态请求，见 `T970WifiNet.cpp:636–646`。

手动路径来自 WiFiKit 的 `-[WFJoinOperation _joinWithCoreWiFi]`。它在 `0x2053b76f8` 调用 `associateWithParameters:reply:`，经过 `wifid` 显式关联处理入口 `0x10013f568` 直接进入 `WiFiDeviceManagerAssociateAsync`。这条路径可以在统一自动加入的已知网络筛选尚未通过时发出关联请求。32 字节 PMK 证明手动请求具备有效凭据，凭据究竟由设置进程传入还是从现存 Keychain 取回，串口记录没有给出。

- [手动连接 USB 日志](../../mac-hil/runs/b2-persist/v4-wifi-diag-compression-default-20261129-2145/usb-live.log)
- [第五次无人值守 USB 日志](../../mac-hil/runs/b2-persist/v4-wifi-watchdog-exec5-20261130-1335/usb-live.log)
- [无人值守测试报告](../../mac-hil/wifi-diagnostic/WATCHDOG_UNATTENDED_TEST_REPORT.md)
- [21H461 原始二进制调查](/Users/he/.gemini/antigravity/brain/88351d08-f267-4574-89c7-54bc26bbd69d/scratch/codex_wifi_autojoin.md)

## 接口状态和自动加入触发

1. `T970WifiNet.cpp:873–887` 先把 `en0` 挂入 XNU，再设置 `IFF_UP` 并发布 IOKit 服务。`network attached` 来自 `T970WifiStack.cpp:2172–2177,2239` 的 transport-ready 状态，也用在手动关联之前。
2. XNU `kpi_interface.c` 的 `ifnet_set_flags()` 调用 `if_updown()`。后者通知协议并调用 `rt_ifmsg()`。`dlil.c` 的 `KEV_DL_IF_ATTACHED` 事件编号为 9。`KEV_DL_SIFFLAGS` 事件编号为 1，使用独立的 `dlil_post_sifflags_msg()`。XNU 自有 `SIOCSIFFLAGS` 和 `dlil_handle_proto_attach()` 路径都显式调用这个函数。Elish 初始化没有这个调用。
3. `wifid` 在 `0x1000eea3c–0x1000eea5c` 给内核事件套接字配置 Apple vendor 1、network class 1、DL subclass 2。`0x100139124–0x100139150` 比较事件编号 1 和当前接口名称。它随后调用 `0x100139244`。监听器安装后 `0x1000eeb64` 也主动调用一次该函数。
4. `0x1001392dc` 执行 `SIOCGIFFLAGS`，`0x1001392e0–0x1001392e8` 检查 errno 和 `IFF_UP`。成功后 `0x1001392f0` 置位 manager `+0x1f00`，`0x100139340` 以 `0x26` 触发 `WiFiDeviceManagerStartAutoJoinAndReply`。已经置位时，`0x100139288` 会直接退出。
5. 自动加入准入检查在 `0x100134664` 将 `x26` 设为 manager `+0x1150`，`0x100134a2c` 再读取 `[x26,#0xdb0]`，地址正好是 manager `+0x1f00`。值为零会构造带 `Interface not up` 的错误。手动关联走自己的策略入口 `0x100100678`。

这条因果链说明，`en0 is up` 只能证明内核已经设置标志。若 `wifid` 的首次查询发生在设备或标志就绪前，而且未收到后续 `KEV_DL_SIFFLAGS`，自动加入可以被接口准入条件拦下。现有归档也允许另一种情况，即 XNU 已经补发事件且 `wifid` 读到 `IFF_UP`，随后在另一条件退出。诊断补丁同时观察这两端。

证据文件：[wifid.asm](evidence/wifid.asm)、[kpi_interface.c](evidence/kpi_interface.c)、[if.c](evidence/if.c)、[dlil.c](evidence/dlil.c)。

## ioctl、信道和扫描结果

| ioctl | 21H461 中的用途及检查结果 |
| --- | --- |
| `207 APPLE80211_IOC_CHANNELS_INFO` | `T970WifiNet.cpp:57` 已命名，GET 没有实现，落入 `EOPNOTSUPP`，Darwin 数值 `102`。`IO80211` 在 `0x1dfd96324–0x1dfd96348` 取 `0x2720` 字节。`wifid` `WiFiDeviceUpdateChannelInfo` 在 `0x1000699d8` 发 GET，将结果存入 device `+0x15e0`。`WiFiDeviceOpen` 在 `0x1000696f0` 调用它后继续。`0x10006b628` 一带从该缓存读取 DFS 等属性，刷新失败时该查询返回 false，另外还有 40/80 MHz 查询。当前观察到的 AP 信道在硬件列表内，扫描和手动关联均可越过这一缺口。 |
| `254 APPLE80211_IOC_HW_SUPPORTED_CHANNELS`、`27 APPLE80211_IOC_SUPPORTED_CHANNELS` | `WiFiDeviceManagerStartAutoJoinAndReply` 在 `0x100027e20` 通过 `WiFiDeviceSupportedChannels` 查询 type 254。错误或空数组才在 `0x100027e28–0x100027e34` 提前返回。成功时由 `SUP_CHANNEL`、`SUP_CHANNEL_FLAGS` 构造 `CWFAutoJoinManager.supportedChannels`。CoreWiFi 另有 raw type 27 的查询。Elish 给两者返回同一份 20 信道列表，2427/2437/2462/2412 和 5220 MHz 都在其中。对 5220 MHz，扫描的 `44/0x12` 与支持列表的 `44/0x92` 经 `__basicChannelRepresentation:` 同样归一成 `44/0x12`。 |
| `423 APPLE80211_IOC_COUNTRY_BAND_SUPPORT` | 零字节内核 payload，返回值走 `req_val`。`WiFiDeviceManagerGetCountryBandSupport` 初始化为 0，查询失败仍返回 0。它更新 country-band 缓存，不参与上述 type 254 列表生成。手动关联后 `:2653` 仍返回 `102`。 |
| `51 APPLE80211_IOC_COUNTRY_CODE` | GET 返回 3 字节。基线默认 `XX`，若收到合法 Country IE，就采用符合条件且信号最强的 BSS 的国家代码。SET 长度 8，基线成功确认但不应用值。两段日志没有记录 GET 的返回字符串。手动关联时 `:2575` 出现监管降级信息，随后仍关联成功。 |
| 其他 `102` | 第五次记录含 GET `6/18/57/96/97/106/115`、SET `25/389/419`。这些包括保护模式、干扰缓解、MCS、虚拟接口、RSSI 阈值、调试信息和停止 Host AP 等操作。`389/419` 的确切语义及策略作用尚未确认。手动关联路径随后还出现 GET `29/346/353/386/387` 的 `102`。现有反汇编和日志未建立这组请求与启动时准入失败的因果联系。 |
| `11 -> 5` 和 `1/4/9/16/103 -> 2` | type 11 的 `EIO` 是现有实现结束枚举的标记。`IO80211.__dispatchAsyncScanEvent` 在 `0x1dfd84b80–0x1dfd84b88` 显式接受 `errno=5` 并处理已读列表。其余 `ENOENT` 符合未关联时没有当前 SSID、信道、BSSID、RSSI 或当前网络的状态。日志不能据此判定扫描结果为空。 |

207 的已确认读取布局为 `uint16_t count @ +0x00c`，随后按索引读取 channel、indoor、DFS、passive、40 MHz、80 MHz，分别从 `+0x32e`、`+0x4be`、`+0x64e`、`+0x7de`、`+0x96e`、`+0xafe` 开始。bitmap 为 `+0x12d0 + 4*i`，band discriminator 为 `+0x1aa0 + i`。生产端的剩余字段和 bitmap 含义仍待验证。OpenIntelWireless 的头文件可核对名称，结构偏移属于另一版本，以 21H461 的反汇编为准。

`fill_result()` 复制扫描 BSS 的 BSSID、标称信道、RSSI、beacon interval、capability、SSID、年龄和最多 1024 字节的 IE。`IO80211.__addScanResultToList` 从 `+0x1c` 取 BSSID、`+0x60` 取 SSID 长度、`+0x8a` 取 IE 长度、`+0x8c` 取 IE，并在 `0x1dfd81720` 和 `0x1dfd8173c` 调用 WPA 和 RSN 解析器。21H461 为 type 11 准备 `0x4cc` 字节，其中前 `0x48c` 字节是记录，尾部 `0x40` 字节容纳调用者设置的 scan UUID。现有实现写前 `0x48c`，保留调用者的尾部。基线 `RATES` 为空，公共 flags 字节也为零。两条目标 BSS 实际送达 `wifid` 的 IE 字节、密码套件、Country 字段和筛选结果未归档。手动连通只能证明关联时 QCA6390 的 AP 安全参数可用。

type 10 在日志中为 `5520` 字节。`_Apple80211ScanAsync` 使用 `0x1590`，驱动只读取前部的单 SSID 长度和内容，忽略优化扫描请求中的多 SSID、信道限制和部分标志。这个限制可能影响定向扫描，现有可见网络已经出现在全频段扫描中。`T970WifiStack.cpp:2179–2186` 还会发起一次独立的初始扫描，所以反复见到扫描和 type 11 GET，仍不足以确认某轮扫描由 `CWFAutoJoinManager` 发起。

type 19 返回软件开关和站点电源状态，type 13 和 `SIOCGIFMEDIA` 提供状态及链路，type 383 的多数属性基线只确认请求。`IO80211InterfaceWifidEnumeratedInfra`、外部电源及 `HeartBeat` 在两端已有相关日志。通用 `ifnet` capabilities `0x0` 与 type 12 的无线能力位图属于不同接口。两份日志都未见 type 69/70（WoW）请求，也没有读取 `UserAutoJoin` 状态的结果。驱动中读取 `join.txt` 的 `t970-wifi-aj` 路径是独立模式，基线未启用。

复现反汇编见 [IO80211 扫描请求](evidence/_Apple80211ScanAsync.asm)、[type 11 枚举](evidence/__dispatchAsyncScanEvent.asm)、[BSS 解码](evidence/__addScanResultToList.asm)、[207 消费端](evidence/0x1dfd96320.asm)。

## 首次解锁、Keychain 和偏好存储

- `wifid` 观察 `com.apple.mobile.keybagd.lock_status`（`0x1000848b4–0x1000848d4`）。安装观察者后立即调用 `MKBUserUnlockedSinceBoot(0)` 和 `MKBGetDeviceLockState()`，再进入内部状态处理（`0x10008491c–0x100084998`）。心跳在 manager `+0x548` 尚未置位时再次调用 `MKBUserUnlockedSinceBoot(0)`（`0x100010548–0x100010558`）。因此即使缺少 Darwin 通知，成功的主动查询仍可推进首次解锁状态。
- `MKBUserUnlockedSinceBoot()` 调 `aks_get_lock_state`，取成功结果的 bit 2，失败回 false。`MKBDeviceUnlockedSinceBoot()` 也读取 bit 2，使用独立缓存和 handle 选择。`MKBGetDeviceLockState()` 调设备状态接口，读取解码后的 lock state。构建机 `AppleKeyStoreState/NativeKeyStoreEvents.cpp:250–261` 的 selector 7 成功时输出 `4`，selector 17/35 的状态通过 DER 返回。`KeyStoreProbe.cpp:31–47` 启用 `aks=1`，`aks-sls` 缺省为 0。现有 v4 链接反汇编包括写出 `4` 的指令（`0xfffffff00c08f718–0xfffffff00c08f71c`）。尚缺两次启动中 `wifid` 实际调用的返回码。selector 7 和 `sls` 走不同返回路径，改动 `aks-sls` 无法代替 selector 7 的查询。
- 基线 `AppleKeyStoreState` 注册 IOKit 服务，selector 102 属于无输出的 bookkeeping 成功分支。源码没有发 `notify_post()`。原版 `keybagd` 的 launchd 配置为 `/usr/libexec/keybagd -t 15`、`RunAtLoad=true`，其中 `com.apple.mobile.keybagd.first_unlock` 是一个订阅事件。没有运行记录能确认何时由谁发出 `first_unlock` 或 `lock_status`。`wifid` 对 `lock_status` 的回调和心跳查询均已确认存在。无需伪造首次解锁通知或修改数据保护状态来诊断这条链。
- `wifid` 的首次解锁处理在 `0x1000868bc–0x1000868d4` 标记已解锁并重新装载、分发已知网络。在 `0x100086930–0x100086980`，仅当另一个标志 `+0x8d6` 置位才调用 `UserAutoJoin` 的恢复 setter。后续 `0x100086a10–0x100086a14` 以 `0x1d` 走统一自动加入相关路径。打开状态、首次解锁完成、该标志和用户偏好值均是各自独立的条件。
- 持久 Data 先挂载到 `/private/var`，核对 APFS、设备号和读写状态，完成后才执行 `/sbin/launchd`。路径见 `offline-owner-systemos-mount.patch:200–259,285–301` 和 `elish-launchd-policy.patch:42–49`。因此在这套启动路径中，`wifid` 在 Data 挂载**完成之后**才有机会启动。`seed=match` 证明复用存储，并未记录指定文件是否存在、是否可读。Wi-Fi/Bluetooth 的 XPC 改动挂载在 `/System/Library/xpc`，和 Data 的偏好路径是两处挂载。
- 21H461 `wifid` `0x10007da48–0x10007da50` 使用 `com.apple.wifi.plist`，`0x10007daac–0x10007dad8` 以 `ProtectionClass=C` 创建 `com.apple.wifi-networks.plist` 的 SCPreferences 对象，`0x10009cf94–0x10009cfa4` 构造 `/Library/Preferences/SystemConfiguration/com.apple.wifi-networks.plist`。在 iPadOS 的 Data 视图中还需核对其 `/var` 路径。统一自动加入另有 `CWFKeyValueStore`，在 `0x10007db54–0x10007db74` 以 `CWFKnownNetworksStoreIdentifier` 创建。仅检查同名 plist 无法证明当前 daemon 缓存中有两个 profile。
- 全局准入区分全局自动加入、用户禁用、当前接口、并发、发热和扫描节流。CoreWiFi 分别检查 `supportedChannels.count`、`knownNetworks.count` 和 allowed 列表。每个已知网络还会检查 `isAutoJoinDisabled`、`WiFiNetworkIsAutoJoinDisabledUntilFirstUserJoin`、历史加入状态和密码可用性。在 `0x1001197cc` 有 Keychain 查询超时的明确诊断分支。真实运行中的配置数量、`UserAutoJoin` 值、两个网络的每项自动加入属性，以及密码查询状态均未归档。selector 11 是 unwrap 的内核返回，无论成功与否都只能说明对应进程的一次 AKS 操作，需要和更上层的 profile/密码查询结果一起解释。

本轮复算的 WSL `NativeKeyStoreEvents.cpp` SHA-256 为 `6d564b710c5e2143c2ce99ee456b4d93f588b87b7de5599b79199e82fb497213`，与 v4 归档中的 AKS 源码副本一致。证据文件：[WSL AppleKeyStoreState](evidence/NativeKeyStoreEvents.cpp)、[MKBDeviceUnlockedSinceBoot](evidence/_MKBDeviceUnlockedSinceBoot.asm)、[MKBGetDeviceLockState](evidence/_MKBGetDeviceLockState.asm)、[wifid 的首次解锁轮询](../../mac-hil/wifi-diagnostic/donor/wifid-unlock-heartbeat.asm)。

## 构建、检查和读数

| 产物 | 应用范围 | 校验 |
| --- | --- | --- |
| [wifi-ifup-notification.patch](wifi-ifup-notification.patch) | `package/T970WifiNet.cpp`，复用已链接的 `dlil_post_sifflags_msg()`。无需新增 boot-arg。 | SHA-256 `bd7dbceef744024400374619d2c2341a3cbcd10916e8084c4c40693fac452b43` |
| [wifi-autojoin-diagnostics.patch](wifi-autojoin-diagnostics.patch) | `KeyStoreProbe.cpp`、`T970WifiNet.cpp` 和 XNU 板级补丁序列。以 boot-arg `t970-wifi-ajtrace=1` 启用，记录发送、读取和返回码，使用现有串口日志出口。 | SHA-256 `5940be426a32ce989f808deb1f8b3911a1afb1168e072048245440e073097ee1` |

两个外层 patch 分别通过基于 `c581af28` 的 `patch --dry-run --batch --fuzz=0 -p1`。嵌套 XNU patch 在 WSL 基线实际展开的 XNU 文件副本上通过相同检查。随后将补丁应用到本地隔离副本，用 `cmp` 校验实际结果，同时确认两个外层补丁可以叠加。WSL 的 Clang 24 用 v4 构建记录中的参数实际编译了七个 ARM64 Mach-O 对象，其中包括两份补丁叠加的驱动。源码从标准输入传入，对象从标准输出返回。局部 `ld -r` 解析了新增的诊断开关和 `dlil_post_sifflags_msg` 引用。`elish_ramoops_log` 和 `native_owner_data_stage` 由基线内核其余对象提供，v4 的符号归档已确认二者存在。**完整内核及启动镜像尚未重建。**

- [补丁检查记录](evidence/patch-verification.txt)
- [对象编译记录](evidence/compile-results.txt)
- [局部链接符号记录](evidence/link-symbols.txt)
- [复现编译脚本和编译输入](evidence/verify_compile.py)
- [构建机 HEAD 和工作树状态](evidence/remote-head-and-status.txt)

诊断镜像使用现有 300 秒看门狗，并保留同一个持久 Data。先对基线只应用诊断补丁。`[wifi-ajtrace] enabled` 证明诊断已启用。预期观测如下。

| 串口读数 | 能判定的事项 |
| --- | --- |
| `sifflags en0 rc=0 up=1` 后有 `ifflags ... rc=0 up=1` | 标志事件进入 XNU 事件发布路径，`wifid` 至少成功读到一次 `IFF_UP`。若这个条件在早期已经满足，单补发通知的解释失去支持。 |
| 早期 `ifflags ... rc=6` 或 `up=0`，稳定扫描后仍没有 `up=1` 的读数 | 接口就绪竞态得到运行证据。加上通知补丁后，如果无人干预即出现 `up=1`、type 20 SET、type 21 成功和 IP，可确认该缺口的因果作用。`rc=0` 是内核发布返回值，单独不能证明用户态收到了事件。 |
| `aks wifid sel=7 rc=0` | 当前实现返回 `4`，满足 MobileKeyBag 的 since-boot bit 条件。失败码或持续缺少查询时，再核对 `wifid` 启动及 AKS 服务连接。若 selector 17/35 返回失败，另有锁状态接口问题。 |
| `vn_open ... file=1/2 ... rc=0 data_stage=4` | 既有 APFS Data 已通过校验且偏好文件打开成功。`file=0` 是 `securityd` 的 Keychain 数据库。记录不包含 plist 内容和密码查询结果，成功打开也不说明目标 profile 或钥匙存在。 |
| `scan-result band=5/24 rc=0 ...` | 目标 BSS 已经交给 `wifid` 的 type 11 缓冲区。`rc` 为实际 `copyout` 结果。记录包含信道、RSSI、capability、IE 长度和 BSSID 有效位，不打印地址、IE 内容或凭据。 |

若接口、AKS、文件和 BSS 均通过，但仍没有 type 20，剩余证据应来自 `wifid` 对 profile 数量、用户开关或密码查询的判定。21H461 的 `WiFiLoggingLoadDebugSettings` 在 `0x10007c860–0x10007c96c` 有原生文件日志配置入口，读取 `com.apple.MobileWiFi.debug.plist` 的 `WiFiManagerLoggingEnabled` 字符串。可见原生文件目的地为 `/var/mobile/Library/Logs/CrashReporter/WiFi`（`0x10007d070`）。使用该路径前需单独验证产生日志的时点和配置对偏好的影响。本次定点补丁仅使用 Elish 内核日志，不依赖该配置。

构建机工作树始终只读，最终 `git status --porcelain` 为空。调查期间未连接、启动或操作平板。

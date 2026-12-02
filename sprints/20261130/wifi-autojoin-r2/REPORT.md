# Elish Wi-Fi 自动加入调查

2026 年 11 月 30 日 · iPadOS 17.7.11（21H461） · 板级基线 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`

## Run 2 的故障边界

`wifid` 已经能读到 `en0` 的 `IFF_UP=1`，也收到了两个目标 AP 的扫描缓冲区。`wifid` 的启动准入实际检查 `IFF_UP` 的 bit 0，未检查 `IFF_RUNNING` 的 bit 6。驱动有两处确定的状态报告缺陷，即关联前不置 `IFF_RUNNING`，以及扫描结果始终不填 `RATES`。空速率表会影响 21H461 对 BSS 的传统 PHY 模式分类。当前证据无法判定这两处缺陷中任何一处导致了 Run 2 的全部候选被拒。

剩余最值得验证的是 **当次启动中已知网络是否进入 `CWFAutoJoinManager`，以及是否通过用户开关、逐网络适用性及凭据检查**。串口记录到了目标 BSS 的 `copyout`，没有记录 `knownNetworks.count` 或候选判断结果。驱动修补以真实 AP 的速率通告为输入，并单独提供 `IFF_RUNNING` 修补。原生诊断 plist 与只读偏好摘要工具可以在后续获准的 HIL 中取得缺失证据。

| 观察 | Run 2 原始行号与计数 | 可以确认的事项 |
| --- | --- | --- |
| DLIL 标志通知 | `458`、`544`、`545`，共 3 次 `rc=0 up=1` | 事件发布成功 |
| `wifid` 查询 `en0` | `585–666`，20 次都是 `rc=0 up=1 running=0` | 进程 PID 45 能看到 `IFF_UP`。20 次是探针的全程输出上限 |
| 首次解锁查询 | `602`、`639` 是 selector 7，共 2 次。`594–1568` 是 selector 17，共 12 次，均 `rc=0` | AKS 请求完成。selector 17 的 12 次达到探针上限 |
| 两个目标 BSS | 首次 `846` 和 `853`。5 GHz 为 44/`0x12`、−31 dBm、447 字节 IE。2.4 GHz 为 6/`0x0a`、−35 dBm、435 字节 IE。两种频段各 8 条，全部 `rc=0 bssid_valid=1` | 记录实际复制到 `wifid` 的 type 11 buffer。每个频段的 8 条达到探针上限 |
| 信道及扫描 | `650–807` 记录到 8 次 type 254 GET 成功。`758` type 27 GET 成功。`652–1051` 记录到 4 次 type 207 GET 返回 102。记录到 46 次 scan-complete | 设备和扫描路径工作，`CHANNELS_INFO` 扩展查询缺失 |
| 自动关联 | 整份原始文件 0 次 type 20 SET、0 次 type 22 SET。`2891` 到 `t=297` | `joinState` 请求绕过常规 300 条打印上限，确认没有关联请求到达驱动 |
| 持久 Data | `102` 有 `seed=match header=reuse-existing-store generation=1`。`vn_open` 记录为 0 | 确认可重用 Data。Run 2 的安全诊断补丁省略了 VFS 挂钩，因此文件状态未知 |

串口文件 SHA-256 为 `719b2cdb466d1faa006568128ad497a46a2d309a75ca5d4db8b15b8dcb3599fb`。`t=297` 是串口里最后的客机 GUI 时间。主机 `run-meta.txt` 还记录了 420 秒总等待及 Fastboot 恢复。使用基线源文件和 Run 2 的两份 Wi-Fi 补丁重建 `T970WifiNet.cpp`，得到 `95aa116b5ca2af84f6a66c4167eb591eac29b03cc3e71649e06944182a4d2442`，与 Run 2 构建归档的源码哈希相等。以下驱动判断以该文件为准。[Run 2 串口](../hil-run2/run-output/usb-live.log) · [镜像来源和诊断改动](../hil-run2/REPORT.md) · [驱动源码副本](work/run2/package/T970WifiNet.cpp)

## `IFF_RUNNING` 与接口状态

- **驱动**。`T970WifiStack.cpp:2159–2177` 在 MHI M0、QMI board ID 有效、station 阶段就绪后启动网卡。Run 2 驱动先 attach `ifnet`，再设置 `IFF_UP`，发布 IOKit 接口并调用 `dlil_post_sifflags_msg`。`post_link(bool)` 在关联成功或链路丢失时才改写 `IFF_RUNNING`。这把「接口资源已就绪」和「已经连上 AP」绑在一起。XNU 10063.141.1 把 `IFF_RUNNING=0x40` 定义为资源已分配。Apple 的 `IOEthernetInterface::syncSIOCSIFFLAGS` 也在控制器启用时设置该位。[XNU `net/if.h`](https://github.com/apple-oss-distributions/xnu/blob/xnu-10063.141.1/bsd/net/if.h#L91-L97) · [Apple IONetworkingFamily](https://github.com/apple-oss-distributions/IONetworkingFamily/blob/main/IOEthernetInterface.cpp#L607-L630)
- **21H461 `wifid`**。`0x1000eeb64` 在安装监听器后主动查询，`0x100139124–0x100139150` 在 DLIL 事件 1 命中当前接口时也查询。两路进入 `0x100139244`。`0x1001392dc` 调用 `SIOCGIFFLAGS`，`0x1001392e0` 检查返回码，`0x1001392e8` 执行 `tbz w8, #0`，随后 `0x1001392f0` 写 manager `+0x1f00`，`0x100139340` 用 trigger `0x26` 请求自动加入。`0x100134a2c` 读取同一字节，值为 0 时构造 `Interface not up`。这个明确的准入分支对 `RUNNING` 没有任何要求。探针只记录系统调用结果，manager 字节和触发后的实际执行仍未采样。[21H461 `wifid` 反汇编](../wifi-autojoin/evidence/wifid.asm#L315199)
- **CoreWiFi、SCNetworkInterface、configd**。CoreWiFi 在 `0x1b2614b24–0x1b2614b5c` 将准入交给 daemon 的 `allowAutoJoinHandler`。已核对的该条链路未发现对 BSD bit 6 的检查。`wifid` 在 `0x1000ede78–0x1000ededc` 用 `SCNetworkInterfaceCopyAll` 枚举并按 BSD 名称匹配接口。Apple 公开的 configd KernelEventMonitor 在 link-on/off 后调用 `SIOCGIFXMEDIA`，用 `IFM_AVALID` 与 `IFM_ACTIVE` 更新动态存储。项目 XNU 在 `if.c:3224–3234` 将 XMEDIA 转入普通媒体 ioctl。Elish 的媒体 `IFM_ACTIVE` 只在 station 为 `NW_STA_UP` 时置位。configd 的结论来自公开实现和项目 ioctl 分派，21H461 的私有 configd 插件分支未全部还原。[configd 事件处理](https://github.com/apple-oss-distributions/configd/blob/main/Plugins/KernelEventMonitor/eventmon.c#L439-L453) · [媒体状态读取](https://github.com/apple-oss-distributions/configd/blob/main/Plugins/KernelEventMonitor/ev_dlil.c#L347-L393) · [项目 XNU 分派](../wifi-autojoin/evidence/if.c#L3224)

[`wifi-running.patch`](wifi-running.patch) 在接口 attach 完成后设置 `IFF_UP | IFF_RUNNING`，软件电源和 `SIOCSIFFLAGS` 变化时同步 `IFF_RUNNING`，AP 断开及重新关联由已有 DLIL 事件和 `IFM_ACTIVE` 报告。该补丁修正状态语义。它可以单独用于验证是否有其他消费者依赖 bit 6。

## 从触发、扫描到 type 20 SET

以下地址是 21H461 未加运行时 slide 的虚拟地址。`wifid` 和 dyld shared cache 中的 `CoreWiFi`、`IO80211` 使用各自的地址空间。

| 关口 | 已核对的分支 | Run 2 对分支的解释 |
| --- | --- | --- |
| 启动自动加入 | `WiFiDeviceManagerStartAutoJoinAndReply` 入口 `0x100027d14`。检查 manager、`UnifiedAutoJoin` feature flag 与 UAJM 对象。`0x100027e20–0x100027e34` 请求 type 254，非零 errno 或空数组提前返回。后续可按 trigger 决定目标网络、重试和与交互扫描的并发处理 | 记录到 type 254 正常。`T970WifiNet.cpp` 确实构造非空列表。日志未标记具体 trigger，不能把某条 type 254 与某次 UAJM 启动绑定 |
| daemon 全局准入 | `0x100134608` 起，检查全局使能 `+0x8e1`，用户使能 `+0x1460` 或 priority link setup `+0x1158`，Wi-Fi 电源状态 `+0x14 == 1`，ad-hoc、direct、热点共享、hosted AWDL、defer 或扫描节流、热状态及电池条件，末尾检查接口就绪。网络切换专用路径另查关联、VoIP、通话、播放、最近 link-up 与重试次数 | 软件电源 GET 成功、站点在扫描、硬件温控记录有 `throttle=0`。这些仅证明驱动状态。`wifid` 有独立的热指数、阈值及电池回调，CPU 温度不能证明这些分支已通过 |
| 已知网络集合 | `__performAutoJoin:` 在 `0x1b260b1f8–0x1b260b238` 先检查支持信道数组，再检查 `knownNetworks.count`。`0x1b260d270` 和 `0x1b260d284` 分别处理配置集合为空与过滤后集合为空。`__prepareKnownNetworksContext:` `0x1b260dd58` 根据历史 BSS、最近加入时间和隐藏 SSID 生成扫描范围 | 两个 AP 可见，配置集合及允许集合的数量均未知。`seed=match` 仅证明 Data 存储已复用 |
| 全局用户开关 | `WiFiManagerGetUserAutoJoinState` 在 `0x10000b038–0x10000b04c` 读取 `UserAutoJoinState`，缺省参数为 1。`0x1000eb4b8–0x1000eb4bc` 读取实际 manager 字节。`0x100134668–0x100134674` 两个许可字节均为 0 时跳到用户禁用分支。首次解锁时的恢复 setter 在 `0x100086930–0x100086980` 另受状态字节控制 | 低层解锁成功可以让 daemon 尝试重新加载配置。无法从该调用推导用户开关为真 |
| 单条已知网络 | CoreWiFi `0x1b2614fc8` 检查 `isAutoJoinDisabled`，随后按 trigger 检查 captive、开放或 OWE 网络的使用历史等。`0x1b26152a0` 调用 daemon。`wifid` `0x100135408` 调 `__WiFiDeviceManagerKnownNetworkSuitabilityCheck`，检查用户取消记录、captive、黑名单等。`0x100118f20` 调 `WiFiNetworkIsAutoJoinDisabledUntilFirstUserJoin`，对应 CFBoolean 键 `DisableWiFiAutoJoinUntilFirstUserJoin`，为真时拒绝。另有设备或网络配置策略拒绝及延后分支 | 当前 profile 是否被禁用、是否曾手动加入、历史记录与候选黑名单均未采样。已知网络旧式 plist 和 unified KVS 是两份状态来源 |
| BSS 解码与匹配 | `IO80211.__dispatchAsyncScanEvent` 在 `0x1dfd84b30` 调 `__addScanResultToList`，接受 type 11 以 EIO/5 表示枚举结束。`__addScanResultToList` 提取 SSID、BSSID、信道、RSSI、年龄及能力，用 `0x1dfd81720` 和 `0x1dfd8173c` 解析 WPA 和 RSN。CoreWiFi `0x1b26125d0` 起可丢弃 IBSS，`0x1b26126c4–0x1b26126d0` 取 RSSI 与动态下限。`0x1b26127dc` 预检查按 SSID 索引的已知网络或 Passpoint，`0x1b2612834` 要求 scan result 能匹配已知 profile。还有 Lockdown Mode、缓存时间、预关联扫描、6 GHz 和 seamless transition 的条件 | Run 2 目标 AP 信号较强、BSSID 有效、信道在列表内。`copyout=0` 只保证到达 `wifid` 的 ioctl 缓冲区。没有该轮 `CWFAutoJoinManager` 收到的结果数、RSN 解析判定或 profile 匹配结果 |
| `RATES` 和 PHY | `0x1dfd812c4–0x1dfd81384` 从 `+0x22` 和 `+0x24` 读取数量和速率并分类。从常量位集解出 OFDM 整数值 `6,9,12,18,24,36,48,54`，CCK 值 `1,2,5,11`。数量为零时直接进入 IE 处理，后续仍生成 `PHY_MODE` 和 `RATES=[]`。`0x1b2618ff4` 引用 `compareSupportedPHYModes:` 做候选排序 | 速率表缺失会使传统 PHY 识别信息不完整。已审计的解码、候选匹配和排序路径未发现「空 `RATES` 一律拒绝」的分支 |
| 两套扫描 flags | 探针 `flags=0x12/0x0a` 实际打印 `result.ch.flags`。`fill_result` 清零的另一个字段在偏移 `+0x88`。`0x1dfd80c88` 先测试扫描上下文 bit 6，`0x1dfd80c94–0x1dfd80ca0` 才读取记录里的 bit 2 和 bit 3。全零仍进入普通 SSID 路径 `0x1dfd80ca4` | 两条目标 AP 使用普通 SSID，且实际的 probe channel flags 非零。没有依据给独立 flags 字段随意设置 bit 2 或 bit 3 |
| 国家码、type 207 和 type 423 | type 51 读到强 BSS 的有效 Country IE 时返回对应国家码，否则是 `XX`。Run 2 的 `736`、`739`、`757`、`949`、`977` 只有长度与 errno，`951` 的 SET 确认为现有无操作实现。type 207 在 `0x1000699d8–0x1000699e0` 更新扩展信道缓存，缓存用于查询 DFS、passive、带宽等。启动 UAJM 的硬门槛用 type 254。type 423 失败后 country-band 查询以 0 返回 | 没有当次 `XX` 的实际载荷，也没发现对 `XX` 无条件拒绝普通 2.4 GHz 和非 DFS 5 GHz BSS 的分支。`+0x10fc == 0x66` 容易误认为 207 的 errno。`0x1000f76d4–0x1000f7718` 确认它是与其它共存参数同时存储的事件类型。不能把两个数值 102 连成因果链 |
| Keychain | 合格带密钥网络可走 `0x100119734` 的密码存在性检查。确实未找到密码时，`0x100119884` 进入 `0x100118fec–0x100119000` 返回 false。超时在 `0x1001197cc` 记录后，`0x1001197e8` 转到 `0x1001190e8` 继续检查黑名单，跳过此次存在性拒绝。最终关联参数仍可能因没有可用凭据而构建失败 | `securityd` 其它 selector 11 成功记录和 `wifid` 的 selector 7/17 成功都无法判定目标 Keychain item 是否可用。历史手动连接传有 PMK，只证明那次请求拿到凭据 |
| 最终候选和关联 | `0x1b2613878` 和 `0x1b2613aa0` 调 `__allowJoinCandidate:trigger:defer:error:`，其中 `0x1b26180cc` 调 daemon 的候选回调。`0x1b2618720` 经 `__calloutToAssociateWithParameters:error:` 转交关联。`wifid` 的 `WiFiDeviceManagerAssociateAsync` 最终在 `0x10006fd30` 调 `Apple80211AssociateAsync` | type 20 跨越边界的次数为零。串口没有候选提交、拒绝还是未调度的区别 |

相关反汇编：[wifid](../wifi-autojoin/evidence/wifid.asm) · [CoreWiFi 启动](corewi-fi-evidence/0x1b260aa74.asm) · [已知网络准入](corewi-fi-evidence/0x1b2614f5c.asm) · [BSS 匹配](corewi-fi-evidence/0x1b261244c.asm) · [候选准入](corewi-fi-evidence/0x1b2617c7c.asm) · [调用关联](corewi-fi-evidence/0x1b2618170.asm) · [扫描记录解码](../wifi-autojoin/evidence/__addScanResultToList.asm)。

在首次解锁链上，selector 7 的链接实现成功时输出 `4`。MobileKeyBag 解码 bit 2 后得到 since-boot 为真。`wifid` 的首次解锁处理在 `0x1000868bc` 标记 `+0x548`，随后重载及分发已知网络，`0x100086a10` 以 trigger `0x1d` 请求自动加入。Run 2 的返回码说明底层查询走通。读取结果后 manager 有没有成功加载和分发完整集合，仍是独立的观察项。[AKS 实现](../wifi-autojoin/evidence/NativeKeyStoreEvents.cpp) · [MKB 解码](../../mac-hil/wifi-diagnostic/donor/MobileKeyBag-MKBUserUnlockedSinceBoot.asm)

## 驱动补丁

[`wifi-rates.patch`](wifi-rates.patch) 修正与候选阶段直接相关的已知数据缺失。`fill_result()` 从本次 BSS 已经携带的 Supported Rates 和 Extended Supported Rates IE 生成 Apple80211 速率表。复用 Run 2 内核已链接的 `t970w_cfg80211_find_elem_match` 查找 IE。去掉 basic bit，将半 Mbps 单位转为 21H461 消费者使用的整数 Mbps，跳过成员选择器编码，最多写入 15 项。字段偏移 `+0x22/+0x24` 加入编译期断言。改动覆盖 type 11 和使用同一 `fill_result` 的 type 103。实际两个 AP 的 IE 字节未归档，所以报告只能确认基线会给出空速率表。这个补丁的因果验证应观察加入同一 AP 时是否从扫描走到 type 20。

`wifi-running.patch` 和 `wifi-rates.patch` 可各自叠在 Run 2 的 Wi-Fi 补丁上，也可直接用于 `c581af28`。相互独立的差异便于把一次实机行为变化定位到对应字段。type 207 尚缺生产端 bitmap 及部分布局语义，近端自动加入已用 type 254，当前没有理由发送未经确认的监管信道属性。

## 原生文件日志与偏好摘要

[`wifi-native-diagnostics.patch`](wifi-native-diagnostics.patch) 提供诊断配置模板和 CoreFoundation 只读 CLI，文件可单独应用。模板在独立诊断 Data 中放到 **`/private/var/Managed Preferences/mobile/com.apple.MobileWiFi.debug.plist`**，在 `wifid` 启动前就位。`0x10007c860` 用文件 URL 指向该路径，`0x10007c898` 打开文件流，`0x10007c8c8` 解析 plist。`0x10007c954–0x10007c96c` 对 `WiFiManagerLoggingEnabled` 执行**区分大小写的字符串比较**，值必须是 `<string>true</string>`。`0x1000849a8` 在 `WiFiManagerScheduleWithQueue` 中调用加载函数，随后注册管理域变化通知。启动时的首次解锁回调发生在 `0x100084998`，早于此处的配置加载，已有一次早期触发可能在文件目的地生效前执行。

`0x10007caac–0x10007cb68` 将内部 profile 位设为 1，并设置 `LoggingFileEnabled=true`、`LoggingFileClassC=false`、`WiFiSettingsLogging=true`、`WiFiATJPickerLogging=true` 及 `DiagnosticsEnabled=true`。`0x10007d070–0x10007d080` 调用 `setDestinationFileLocation:fileNamePrefix:runLoopRef:runLoopMode:classC:dateFormatter:maxFileSizeInMB:logLifespanInDays:`，传入 `/var/mobile/Library/Logs/CrashReporter/WiFi` 和前缀 `wifimanager`。缺省文件大小 5 MB，保留期 7 天。另一个 `WiFi/WiFiManager/wifi-buf-*.log` 路径出现在清理代码 `0x10007ce18–0x10007ce74`，不能据此指定本次日志最终文件名。

**这里有两条不同的日志路径。** `wifid` 中的 `0x100176fe0` 选择器解析为 `WFLog:message:`，覆盖 trigger、接口状态和若干 profile/Keychain 原因。CoreWiFi 部分逐 BSS 行经 `_CWFLog`。`0x1b25d8b2c–0x1b25d8bf8` 直接调用 unified logging。比如 `__allowAutoJoinWithTrigger:error:` 的中止理由从 `0x1b2614c6c` 到 `_CWFLog`。配置模板可以拿到 `wifid` 文件日志，无法保证文件含有每一条 `[corewifi]` 消息。验证时应先确认文件新建且包含本次 `wifid` 的 trigger 日志。无需改变 `logd`、`diagnosticd` 或 `wifid` 的权限。原始文件属于私有诊断材料，串口与报告只保留固定原因名称和计数。[配置加载函数](../wifi-autojoin/evidence/wifid.asm#L121997) · [`_CWFLog` 反汇编](corewi-fi-evidence/CWFLog.asm)

CLI 从指定的 SystemConfiguration 目录以只读方式打开 `com.apple.wifi.plist` 与 `com.apple.wifi-networks.plist`，使用 CoreFoundation 解析 binary 或 XML plist。每个输入限于 2 MiB 的普通文件，拒绝文件符号链接。摘要只输出 `UserAutoJoinState`、磁盘 `List of known networks` 条目数，及条目中布尔型 `AutoJoin`、`enabled`、`DisableWiFiAutoJoinUntilFirstUserJoin` 的计数。缺键与 `false` 分开统计，文件不可读与空数组也有不同输出。`UserAutoJoinState` 的整数、字符串读取与 `0x10002fa38` 的取值方向一致。输出格式限定为固定字段名、布尔状态、计数与错误码。工具仅打开这两个偏好文件。

在获准的诊断镜像中，可用现有受信任的诊断进程执行已签名并按项目现有方式加入 trust cache 的 CLI。传入该镜像实际使用的 Data 目录，把 stdout 送入现有串口采集通道。若使用 `/dev/console`，以出现 `[wifi-ajprefs]` 为通道生效判据。可从导出的只读 Data 快照直接使用 macOS 版本。`wifid` 在 `0x10007dad8` 用 `ProtectionClass=C` 建立网络偏好对象，在 `0x10009cfa0` 构造 `/Library/Preferences/SystemConfiguration/…`；实际挂载路径以镜像映射为准。`CWFKnownNetworksStoreIdentifier` 在 `0x10007db54–0x10007db74` 另建 unified KVS。磁盘旧式列表的计数不能当作其进程内的 `knownNetworks.count`。发现在旧式列表有记录但 CoreWiFi 认为为空时，应检查该次启动的 KVS 装载及 PNL 迁移状态。

若只有一次获准的启动且目标是定位 Run 2 的阻断条件，使用 Run 2 驱动，启用原生诊断配置及只读摘要，并保留同一份用户 Data。按照 trigger、已知网络数、逐网络拒绝原因、type 20 的顺序取证。测试驱动修补时，分别使用 `wifi-rates.patch` 或 `wifi-running.patch`。bit 6 实验以 `up=1 running=1` 确认新状态生效。自动加入通过须在无人工输入的窗口看到 type 20 SET、关联成功、授权并取得 IPv4 地址。

## 离线验证和产物

| 产物 | SHA-256 | 验证 |
| --- | --- | --- |
| [wifi-rates.patch](wifi-rates.patch) | `7f160838cef2d9311a0c5b601d69352db8a686d5aad55695d2a769279b06ae72` | 两个源码基线均通过 `git apply --check` 和实际应用。Clang 24 生成 430,368 字节 ARM64 Mach-O 对象 |
| [wifi-running.patch](wifi-running.patch) | `62cff9663b155b503ab5e785c31e17ff94e935f304437357a62a48cff2b2e58e` | 两个源码基线均通过 `git apply --check` 和实际应用。Clang 24 生成 430,320 字节 ARM64 Mach-O 对象 |
| [wifi-native-diagnostics.patch](wifi-native-diagnostics.patch) | `f4b1e5b2b4d6814789584e98daf2768ec45a54653f30ba9ceed40d3aefe9acab` | 独立应用成功，`plutil` 解析且确认键型为字符串。CLI 分别链接成 macOS 和 iOS 17 ARM64 程序。用空目录及真实 donor 启动配置验证缺文件和缺 `List of known networks` 的返回 |

Clang `24.0.0git`（`58c46bae21181fb4240cf964461bea738d96d50e`）复用 WSL 真实板级构建参数，以标准输入提供源文件并经标准输出返回对象。两份驱动补丁叠加后也编译成功，ARM64 Mach-O 对象为 431,984 字节。候选对象引用的 `_t970w_cfg80211_find_elem_match`、`_ifnet_flags` 与 `_ifnet_set_flags` 均可在实际 Run 2 内核的定义符号表中找到。未重新链接内核或生成启动镜像。本轮未接触平板、未修改 `wt-b2-persist`。验证没有使用真实驻留 Wi-Fi 偏好或 Keychain，未观察修补后的自动关联、原生日志写入与串口摘要。[编译收据](work/artifacts/clang24-results.txt) · [编译复现脚本](work/verify_compile.py)

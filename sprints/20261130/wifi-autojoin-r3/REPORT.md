# Elish HIL Run 4 Wi-Fi 自动关联调查

2026 年 11 月 30 日 · Xiaomi Pad 5 Pro（elish）· iPadOS 17.7.11（21H461）

## 故障位置

Run 4 完成了 46 次扫描，`wifid` 成功读取两个目标 AP 的记录各 8 次，整份串口记录中 type 20 SET 为 **0 次**。故障发生在 `wifid` 向驱动发出关联请求之前。现有记录缺少 CoreWiFi 已知网络数量、候选匹配、用户自动加入开关及凭据检查结果，**无法确认唯一阻断条件**。

三个被拒绝的 ioctl 中，207 实际让 `wifid` 的扩展信道缓存无法填充。已核对的基础设施自动加入启动关口读取的是成功返回的 type 254。389 属于 P2P，419 属于 LTE 共存。419 的调用方记录错误后继续，389 失败后又读到了扫描结果。历史手动关联记录也在这三种请求失败后完成了 WPA2 关联。它只证明手动关联可以继续，自动加入的策略分支仍需本次运行的上层证据。[早期手动连接记录](../../mac-hil/runs/b2-persist/v4-wifi-diag-compression-default-20261129-2145/usb-live.log#L2564) · [R2 上层策略分析](../wifi-autojoin-r2/REPORT.md)

## 输入与计数口径

| 输入 | SHA-256 |
| --- | --- |
| `usb-live.log`，3,329 行，281,706 字节 | `af51345b9099fd65fcc2cc9e9e8b8872cba94eb03c6cfa4afc81e7c0bb323352` |
| Run 4 `package/T970WifiNet.cpp` | `6143807a087dd7c805cab08ece460e6683fe1c7147429f968347f4467904d076` |

本地审查副本、WSL Run 4 的 `overlay/package/T970WifiNet.cpp`、编译暂存源文件和 Run 4 构建收据的源码哈希一致。源码和链接指纹都确认 Run 4 已包含 R2 的 `IFF_RUNNING` 和 `RATES` 修复。下文行号按原始串口计算。[串口原文](../hil-run4-wifi/run-output/usb-live.log) · [逐行索引](work/evidence/run4-wifi-index.txt) · [Run 4 源码](../hil-run4-wifi/review-input/overlay/package/T970WifiNet.cpp) · [Run 4 镜像记录](../hil-run4-wifi/REPORT.md)

| 日志 | 数量 | 内容 |
| --- | ---: | --- |
| `[c3-wifi]` | 1,666 | 上电到 `en0` 发布 178 行，后续传输状态快照 45 行，安装及监管复核等 5 行，beacon 4 行，IE 摘要 19 行，scan-complete 46 行，BSS 打印 1,052 行，编号 ioctl 300 行，状态 4 行，属性名 10 行，拒绝请求十六进制 3 行 |
| `[wifi-ajtrace]` | 76 | 启用 1 行，`sifflags` 3 行，`ifflags` 20 行，AKS 36 行，目标 `scan-result` 16 行 |

- `554–748` 记录 PCIe 链路、QCA6390 MHI M0、QMI board ID `0xff`、BDF 下载和 mac80211 station 注册。`593–595` 的 `firmware-2.bin` 缺失后成功使用 firmware API 1。`638–656` 的 `board-2.bin` 缺失后成功使用 `bd_k81a.elf`。`677–744` 的监管过滤后仍发布 `en0`。后续传输状态保持 `network attached`，末次转储 `3304–3308` 的 DMA 分配失败计数为 0。
- `747`、`883`、`884` 三次 `sifflags` 均 `rc=0 up=1`。`916–999` 的 20 次 `ifflags` 均为 PID 45 的 `rc=0 up=1 running=1`，达到探针上限。状态行 `1001`、`1010`、`1082`、`1091` 均为 `sta=1 pending=0 res=0`，即 NW 层空闲、无待处理关联。
- 36 条 AKS 均 `rc=0`。`keybagd` selector 7 一次，`securityd` selector 7 九次、11 十二次，`wifid` selector 7 两次、17 十二次。`108` 确认复用持久 Data。串口中 `[wifi-ajprefs]`、`vn_open` 追踪和原生 `wifimanager` 文件日志证据均为零。Run 4 镜像包含 CLI 和诊断模板，CLI 未注册为启动任务。AKS 返回码只说明这些系统调用成功。
- `785` 是驱动发起的初始全频段扫描。`10 SET` 在可见的编号请求中成功 5 次。46 次 scan-complete 的 AP 计数为 `13×1、17×1、18×1、21×1、23×25、24×3、25×1、27×4、28×2、29×7`。每轮最多打印前 24 个 BSS，`1,052` 是打印行数。`11 GET` 的四轮完整枚举各交付 `17、18、21、23` 条，结束于 `1177、1244、1320、1409` 的 `EIO=5`。第五轮可见 14 条。
- `1494` 的请求 300 达到常规打印上限。未首次出现的常规 ioctl 此后可以不打印。`20/21/22` 关联状态请求绕过上限。全文件 0 次 type 20 SET、0 次 type 22 SET、0 次关联完成。最后一个扫描完成在 `3265`，最后一个客机 GUI 时标为 `3320` 的 `t=297`。[串口与主机采集范围](../hil-run4-wifi/run-output/run-meta.txt)

### 编号 ioctl 全量计数

| 方向 | 返回 | 次数 | type 与次数 |
| --- | --- | ---: | --- |
| GET | `0` | 141 | `2×2, 5×2, 8×2, 11×93, 12×8, 13×2, 14×2, 15×2, 17×2, 19×12, 27×1, 51×5, 254×8` |
| SET | `0` | 19 | `10×5, 51×1, 383×11, 470×1, 473×1` |
| GET | `2 ENOENT` | 112 | `1×6, 4×3, 9×3, 16×2, 103×98`，对应未关联时的 SSID、当前信道、BSSID、RSSI、当前网络 |
| GET | `5 EIO` | 4 | `11×4`，`__dispatchAsyncScanEvent` 在 `0x1dfd84b80–0x1dfd84b8c` 把它当作结束枚举并处理已读列表 |
| GET | `102 EOPNOTSUPP` | 21 | `6×2, 18×2, 57×2, 96×1, 97×2, 106×1, 115×2, 207×5, 423×4` |
| SET | `102 EOPNOTSUPP` | 3 | `25×1, 389×1, 419×1`，type 25 在 `1058` 发出的是停止 Host AP |

`383 SET` 的 11 次成功是属性请求被接口接受，10 条属性名日志经过源码去重。它们不能证明共存策略已由固件应用。三条 `refused` 行是两次 SET 的附加打印，其中 419 有两行。这三种目标 ioctl 共见 7 次失败。

## ioctl 编号与结构体

21H461 `IO80211._convertApple80211IOCTLToString` 以 `0x1eafcb880 + 8*type` 访问名称表。207、389、419 的表项依次指向 `0x1dfdc45c8`、`0x1dfdc5d3b`、`0x1dfdc6128`。使用 `ipsw dyld a2o` 映射后，从 dyld cache `.29` 的 `75171272`、`75177275`、`75178280` 文件偏移读取原始字符串。[名称转换函数](work/evidence/IO80211-ioctl-name.asm) · [表项地址](work/evidence/IO80211-ioctl-table.txt) · [21H461 IO80211 反汇编](work/evidence/IO80211-full.asm)

| ioctl | Run 4 记录 | 已确认的载荷 | 上层用途 |
| --- | --- | --- | --- |
| `207 / 0xcf` `APPLE80211_IOC_CHANNELS_INFO` GET | `981、1179、1246、1322、1411`，request `15、139、176、217、261`，均 `len=10016 val=0 -> 102` | `apple80211_channels_info` 的 21H461 线格式占 `0x2720` 字节。消费者读 `uint16_t count @ +0x00c`，逐项读 `uint8_t` 信道 `+0x32e+i`、室内限制 `+0x4be+i`、DFS `+0x64e+i`、被动扫描 `+0x7de+i`、40 MHz `+0x96e+i`、80 MHz `+0xafe+i`。`uint32_t CHANNELINFO_CH_BITMAP @ +0x12d0+4*i`，另读频段判别字节 `+0x1aa0+i`。剩余字段和位图位值缺生产端证据。 | `WiFiDeviceUpdateChannelInfo` 在 `0x1000699d8–0x1000699e0` 请求该表，缓存为 device `+0x15e0`。打开接口的调用方 `0x1000696f0` 不检查其结果。DFS 查询失败按 false 处理，带宽查询返回基本档位 `1`。已定位的相关消费者包括 `__WiFiDeviceManagerSelectPHChannel` 和热点 MIS 的信道选择。UAJM 启动检查的是 type 254。 |
| `389 / 0x185` `APPLE80211_IOC_USERSPACE_P2P_OPTIONS` SET | `1265–1266`，request 187，`len=16 val=0 -> 102` | 全部 16 字节为 `01 00 00 00 00 00 00 00 20 00 00 00 00 00 00 00`。按 4 字节小端展示，`+0x00/+0x04/+0x08/+0x0c` 为 `1/0/0x20/0`。前 4 字节符合版本 1 的惯例。字段宽度、`0x20` 含义和生产端结构名仍未确定。`Apple80211SetWithIOCTL` 的 389 表项转入默认不支持分支 `0x1dfda04a4`，因此该通用封装无法提供字段定义。 | 用户空间 P2P 选项。日志没有记录调用进程。拒绝后 type 11 继续交付结果，`1329` 再次接受扫描。现有证据未将此请求接入基础设施自动加入关口。 |
| `419 / 0x1a3` `APPLE80211_IOC_LTE_RESTRICTED_CHANNELS` SET | `1074–1076`，request 81，`len=136 val=0 -> 102` | `0x88` 字节，`uint32_t version=1 @ +0x00`，`uint16_t` 元素从 `+0x04` 开始，槽位区 128 字节，`uint32_t count @ +0x84`。封装接受 `0..63` 项。`1075–1076` 只打印前 48 字节，第一槽为 `0xb4c0`，不能从此值推定实际信道，末尾 count 未捕获。 | `WiFiDeviceManagerSetCoexBlacklistedChannels` 在 `0x1000f7a04` 调用设备封装，失败返回后继续读 `+0x18a0`。封装 `0x100071374–0x100071384` 发 SET，失败时记录 LTE 限制信道错误。`IO80211` 在 `0x1dfd9ede4–0x1dfd9ee64` 序列化载荷。`1099` 扫描成功启动，所查路径未将这个 errno 作为自动加入拒绝条件。 |
| `27 / 254` `SUPPORTED_CHANNELS` / `HW_SUPPORTED_CHANNELS` GET | `27` 成功一次，`254` 成功八次，均 `len=4824` | Run 4 `channels_list` 有 `uint32_t version`、`uint32_t count` 和 12 字节的 `channel` 记录。两个 ioctl 共享 20 信道的列表，含信道 6 和 44。 | `WiFiDeviceManagerStartAutoJoinAndReply` 在 `0x100027e20–0x100027e34` 以 254 的成功和非空列表为信道准入条件。 |

本表中的 207 布局来自 21H461 消费端。419 来自同版本序列化端。389 只有同版本名称和完整原始载荷，不能用字面值补足私有字段定义。OpenIntelWireless `itlwm` 的 `include/Airport/apple80211_ioctl.h` 可交叉核对 207、27、254 和基础 ioctl 编号。 [207 消费端](../wifi-autojoin/evidence/0x1dfd96320.asm) · [wifid 的 207 查询](../wifi-autojoin/evidence/wifid.asm#L102609) · [419 调用端](../wifi-autojoin/evidence/wifid.asm#L248045)

## `scan_result` 布局和目标 AP

type 11 在本次均收到 `0x4cc` 字节缓冲区。驱动写入的记录为 `0x48c` 字节。`0x48c–0x4cb` 的 64 字节是调用者放入的扫描标识区。`__dispatchAsyncScanEvent` 在 `0x1dfd84ac8` 写入 IE 容量 `0x400`，在 `0x1dfd84ad4–0x1dfd84ae4` 选填扫描标识。它逐条调用 `__addScanResultToList`，正常枚举结束后可在 `0x1dfd84de8–0x1dfd84e00` 回调上层。串口只观测内核端的 `copyout` 和枚举结束。

| 字段 | 从记录起点的字节偏移 | Run 4 行为与消费端 |
| --- | --- | --- |
| 版本和信道 | `+0x00` 版本。`+0x04` 信道结构，三个 `uint32_t`。其中 `+0x08` 信道号，`+0x0c` 信道 flags | `0x12` 表示 5 GHz 及标称 20 MHz。`0x0a` 表示 2.4 GHz 及标称 20 MHz。`+0x0c` 就是旧追踪的 `flags`，CoreWiFi 的基础信道表示会去掉支持列表中的 `0x80` 额外位。 |
| `CAPS` | `+0x1a`，小端 `uint16_t` | 直接复制 cfg80211 的 `entry->pub.capability`。两个目标分别为 `0x1531`、`0x1431`，都有 ESS 与 Privacy 位，IBSS 位均清零。`IO80211` 在 `0x1dfd81710` 按 Privacy 位决定是否解析 WPA/RSN。这个字段独立于 type 12 的网卡能力位图。 |
| `RATES` | `+0x22` 数量，`+0x23` 保留。`+0x24` 起 15 项 `uint32_t`，每项步长 4 | `fill_rates` 读取 IE 1 和 50，移除 basic 位，把半 Mbps 单位换算为整数 Mbps。消费者在 `0x1dfd812c4` 起读取数量和条目，进行 PHY 分类，并构造 `RATES` 数组。当前记录确认实现已链接，实际目标 BSS 的速率数量和值未进入 Run 4 串口。 |
| 身份及年龄 | `+0x1c` BSSID 六字节。`+0x60` SSID 长度，`+0x61` SSID 32 字节。`+0x84` 年龄毫秒 `uint32_t` | BSSID 有效位、SSID 精确匹配和年龄已由追踪核对。年龄来自 cfg80211 快照时的观察时间差。 |
| 独立 `FLAGS` | `+0x88` 一字节，`+0x89` 保留 | Run 4 的 `fill_result` 清零。21H461 将 bit 0 解释为 `SCAN_RESULT_FROM_PROBE_RSP`，bit 4 为 OWE 多 SSID。扫描上下文允许时，解码器也按 bit 2/3 处理短 SSID 等路径。全零走普通可见 SSID 路径。模块交付的 `nw_bss_info` 没有帧来源字段，当前无法确定某条记录应设置 bit 0。 |
| `IE` | `+0x8a` 小端 `uint16_t` 容量或实际长度，`+0x8c` 起内联 1,024 字节 | GET 前由调用者写容量，返回结果写实际长度。字段中依次存放各 IE 的 ID、长度和载荷。`0x1dfd81720` 和 `0x1dfd8173c` 分别解析 WPA 和 RSN。Run 4 模块输出过对应长度且 `rsn=1 wpa=1` 的日志，未保存逐个 BSSID 的 IE 原始字节、密码套件或上层解析结果。 |

| 目标 AP | 送到 `wifid` | 信道与信号 | 能力、IE 和年龄 |
| --- | --- | --- | --- |
| `CMCC-Zkgy-5G` | 8/8 次 `rc=0 bssid_valid=1`，首次 `1165` | 44，`0x12`，−33 至 −30 dBm | `0x1531`，447 字节，2,163–2,824 ms |
| `CMCC-Zkgy` | 8/8 次 `rc=0 bssid_valid=1`，首次 `1170` | 6，`0x0a`，−32 至 −30 dBm | `0x1431`，435 字节，2,627–2,656 ms |

两个目标的 8 条样本各自达到追踪上限。`806` 和 `810` 的模块 IE 摘要与首次扫描中两个目标的长度相符，但摘要只有 `cmcc` 分类，没有逐 BSSID 的关联字段。用户态仍可能在已知配置、SSID 与安全属性匹配、自动加入策略或凭据检查环节拒绝候选。此前在 `__performAutoJoin:` 核对到的 `knownNetworks.count` 检查，以及 `scanResultWithMatchingKnownNetworkProfile:` 和 Keychain 查询，是当前缺少运行记录的决策点。[解码函数](../wifi-autojoin/evidence/__addScanResultToList.asm) · [异步枚举与回调](../wifi-autojoin/evidence/__dispatchAsyncScanEvent.asm) · [CoreWiFi 候选匹配](../wifi-autojoin-r2/corewi-fi-evidence/0x1b261244c.asm)

## 驱动补丁

[`wifi-autojoin-r3-fix.patch`](wifi-autojoin-r3-fix.patch) 仅修改 `package/T970WifiNet.cpp`。Run 4 的 type 11 只按 ioctl 总长度截取 `copyout`。当调用者提供的 IE 容量或总缓冲区不足时，基线可能返回成功，同时声明比实际交付更多的 IE 字节。补丁读取 `+0x8a` 的输入容量，检查整个记录能否容纳，并在容量不足时返回 `EMSGSIZE`。缓冲区校验失败不会消耗本条扫描记录。正常的 1,024 字节 IE 容量仍返回原记录，扫描标识区由调用者保留。

新增 `CAPS`、`FLAGS`、IE 长度偏移的编译期断言。现有受限 `[wifi-ajtrace]` 样本增加 `rates` 数量、`net_flags` 和 `rsn/wpa` 存在位，复用已链接的 cfg80211 IE 查询函数。这些存在位只确认元素能按 ID 或 OUI 找到。Run 4 的目标 BSS 和 21H461 的调用容量均落在正常范围，修正上述容量缺陷无法解释当次关联缺失。207 的完整生产端布局尚未验证，389 和 419 的实际功能需要模块接口支持。三个请求继续返回真实的 `EOPNOTSUPP`。

## WSL Clang 24 验证

补丁 SHA-256 为 `2ba4d57aa8ad5dee09cafa8c60dacc7be578e6991ebc5870865912fdcd056b45`。本地和 WSL 的 `git apply --check --whitespace=error-all` 均通过。反向检查也通过，基线与修改后源码之间实际生成的统一差异与交付补丁逐字节相同。

WSL 使用 `clang version 24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`。从 Run 4 的 `build-report.json` 取出该文件的真实 `-c` 参数，从 XNU 编译记录取工作目录。将源码、包含目录与 sanitizer ignorelist 路径重定向到 `/tmp/wifi-autojoin-r3.CYpKuIlr`，编译前将两份源码及头文件设为 `0444`，目录设为 `0555`。Run 4 记录中的 `EXPORT_HDRS/libsa` 路径在归档内不存在，复现保留该搜索项的缺目录状态。其余编译参数，包括目标、`-Wall -Wextra -Werror` 及项目已有的告警设置，按原顺序使用。

| 对象 | 退出码 | Clang stdout / stderr 字节数 | ARM64 Mach-O 目标文件 | SHA-256 |
| --- | ---: | --- | ---: | --- |
| Run 4 基线 | 0 | `0 / 0` | 432,424 字节 | `8c326b09518db48466d519195798412e78e1714897c13c52b8387e636d3cd2e5` |
| R3 补丁 | 0 | `0 / 0` | 433,608 字节 | `e63e505b14084e884312c45eb862e3e80a04e3502d200f186243caece6d56880` |

修改后的源码 SHA-256 为 `80980a2ed5bf35411e8050f8ca43932eb9e4d5d8c354dc622bfdaa9b7ae4a5ce`。从 WSL 导回后再次核对对象哈希、Mach-O 文件类型及空诊断文件。两份对象的未定义符号列表逐字节相同。`wt-b2-persist` 和 `UniXNU` 的 HEAD、状态、暂存及未暂存差异指纹在编译前后吻合。本次验证止于对象编译，未接触平板、调用 Fastboot、链接内核或启动镜像。补丁后的自动关联仍无运行证据。 [编译收据](work/replay/clang24-results.txt) · [基线命令](work/replay/baseline.command) · [补丁命令](work/replay/candidate.command) · [复现脚本](work/replay/verify_compile.py)

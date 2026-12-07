# Run 29 Wi-Fi 自动加入 Route W-B 修补报告

## 修补目标

本补丁为 `T970WifiNet.cpp` 增加 Apple80211 type `106` GET，也就是 `RSSI_BOUNDS`。16 字节载荷使用以下候选值。

```text
version        = 1
RSSI_MIN       = -100
RSSI_MAX       = -20
RSSI_THRESHOLD = -75
```

21H461 的 IO80211 在 `Apple80211GetWithIOCTL` 返回成功后，从 `req_data + 4`、`req_data + 8` 和 `req_data + 12` 创建 `RSSI_MIN`、`RSSI_MAX` 和 `RSSI_THRESHOLD` 三个 `CFNumber`。`WiFiDeviceOpen` 在 `/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/wifi-autojoin/evidence/wifid.asm:100069504–1000695c0` 读取这三个值，并把 threshold 写入 `WiFiDevice + 0x100`。

## 已确认的故障链

Run 28 的现场日志显示 `en0` 已发现，已知网络已装载，扫描结果已经匹配到目标网络。候选 RSSI 为 `-29`、`-30` 或 `-31` dBm。日志记录进入 `WiFiNetworkCopyPasswordWithTimeout`，随后 CoreWiFi 多次记录 `Below minimum RSSI threshold`。

- `.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run28-tracev3/decoded-wifi-latest-boot.txt:3648–3652`
- `.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run28-tracev3/decoded-corewifi-only.txt:172,260,381`
- `.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/COM12.log:2805,6313` 两次记录 `type 106 get len 16 val 0 -> 102 (len 16 val 0)`。

21H461 `wifid` 的写入链为：

1. `WiFiDeviceCreate` 在 `0x100066708–0x100066710` 把 `WiFiDevice + 0x100` 初始化为 `7`。
2. `WiFiDeviceOpen` 在 `0x100069504–0x1000695a8` 请求 type `106`。取得字典时，将 `RSSI_MIN`、`RSSI_MAX`、`RSSI_THRESHOLD` 分别写入对象的 `+0xf0`、`+0xf8`、`+0x100`。字典为空时，`0x100069548` 跳过三个字段的写入。
3. `0x1000ede4c–0x1000ede50` 通过 `0x10006e154` 把 `WiFiDevice + 0x100` 复制到 `WiFiDeviceManager + 0x80`。
4. `0x100119e7c` 在 `0x100119ea8` 读取 `WiFiDeviceManager + 0x80`。部分网络条件会在 `0x100119f50` 用 `+0x84` 或 `+0x8c` 的阈值覆盖该值。`0x10011a00c` 返回选定阈值。`0x100136648` 调用该函数时传入 `w2 = 0`，跳过函数内部的 `0x100119fa8` 比较。
5. `0x100136658–0x10013665c` 对候选 RSSI 和返回阈值进行有符号比较，低于阈值时进入 `0x100136934`。`0x100136958` 引用 `Below minimum RSSI threshold`。

Elish 驱动的 `apple80211` GET 分支缺少 type `106`，从默认分支返回 `EOPNOTSUPP`。该失败使 `WiFiDeviceOpen` 无法用驱动值覆盖初始阈值 `7`。Run 28 比较现场的阈值字段尚未直接读取。

## 修补内容

补丁只修改 `package/T970WifiNet.cpp`：

- 增加 `kRssiBounds = 106`。
- 增加 16 字节的 `rssi_bounds` 结构和编译期大小检查。
- GET type `106` 返回 `{1, -100, -20, -75}`。
- 复用现有 `copy_out`，继续使用真实用户缓冲区和 `req_len`。

补丁文件为 `route-wb-rssi-bounds.patch`。

## 其他现场观察

`0x100136660–0x10013667c` 检查候选与已知网络的 Passpoint 状态，失败字符串位于 `0x100136988`。触发值为 `0x27` 时，`0x100136680–0x1001366dc` 还可返回 `Colocated scope ID does not match current network`。两项检查位于最低 RSSI 比较之后。Run 28 记录了 RSSI 拒绝和后续重试。

`GET 207`、`GET/SET 51`、`SET 10`、`GET 11` 和扫描 UUID 仍按现有实现处理。它们分别属于扩展信道信息、国家代码、扫描提交和扫描结果枚举。Run 28 的目标 BSS 已经通过扫描结果交付、RSSI、BSSID、IE 和密码读取，当前没有证据把这些请求接到 `Below minimum RSSI threshold` 这条失败链。

## 补丁验证

从 Mac 仓库根目录执行下列命令，三个补丁片段全部通过 Run 26 真实源码的应用检查。

```sh
DEVELOPER_DIR=/Library/Developer/CommandLineTools git apply --check --verbose --whitespace=error-all \
  --directory=.local/elish-display/sprint-20261130/hil-run26-gfx-wifi/work/kernel \
  sprints/20261130/hil-run29-wifi-autojoin/route-wb-rssi-bounds.patch
```

编译输入见 Run 26 `work/replay-reference/build-report.json` 的 `board` 条目和 `work/build-kernel-run26.py` 的 `wifi_object`。缓存保留了编译参数和 Wi-Fi 源文件。本机缺少原编译使用的 Clang 24、生成的 XNU 内核头文件和构建目录，补丁后的 ARM64 Mach-O 对象待编译。真机验收须记录 type `106` 返回值、`WiFiDevice + 0x100` 读回、候选获准、type `20` 关联及 `en0` IPv4。

## 证据哈希

```text
wifid.asm
4df4022bd57d681888a8d5906115272aefa98ee1f5ec8df53cf2270377b50881

decoded-wifi-latest-boot.txt
9b2992cfebc095ec617e512968a7e3dcff537bf6cd0f3308b2286e9b2b18b2ed

decoded-corewifi-only.txt
2c72772b2bfd937c907d898df347a48c661a225e3e62d47363cbd5f8b99a0552

Run 26 T970WifiNet.cpp
ccb88b4194f80a482923444b7c64e3a4b874ee5295d1e20970cbc23fb5aed7be
```

`-100`、`-20` 和 `-75` dBm 是该补丁选取的候选值。21H461 的字段布局和使用方式来自供体。原厂驱动的具体返回值待取证。

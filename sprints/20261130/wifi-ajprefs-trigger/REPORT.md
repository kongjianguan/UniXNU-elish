# Wi-Fi 自动加入 `[wifi-ajprefs]` 一次性只读诊断触发器报告

2026 年 11 月 30 日 · Xiaomi Pad 5 Pro（elish）· iPadOS 17.7.11（21H461）

## 1. 根因分析：为何 Run 4 / Run 7b 打包后开机未自动输出 `[wifi-ajprefs]`

检查 `wifi-autojoin-r2/wifi-native-diagnostics.patch`、`hil-run4-wifi/pack-sprint.py`、`hil-run7b-rc7-fix/pack-sprint.py` 及 `wt-b2-persist/scripts/pack-b2-daily-addon.py` 后，确认存在 **三层原因**：

1. **未注册任何 `launchd` 任务（主因）**：
   - `wifi-native-diagnostics.patch` 仅添加了 `package/data/com.apple.MobileWiFi.debug.plist` 与 `scripts/wifi-prefs-summary.c`。
   - `hil-run4-wifi/pack-sprint.py` 仅将编译后的 `wifi-bin/wifi-prefs-summary`（`0o755`）与 `diagnostics/com.apple.MobileWiFi.debug.plist`（`0o644`）写入 `kernel.macho.gpuaddon`，并将 CLI 的 CDHash（`c09c62d2f1026e40442576e97e3373b11a764f7c`）追加到 `kernel.macho.trustcache`。
   - Run 4 的 `verify_packed_changes()` 显式断言 `before['launchd'] == after['launchd']`，既未在 `daemons/` 下放置 LaunchDaemon plist，也未向 iPadOS 21H461 实际加载的预签名缓存 `xpc/launchd.plist`（及 `xpc/launchd.plist.sig`）写入任何任务条目。
   - Run 5b 与 Run 7b（`hil-run7b-rc7-fix/pack-sprint.py`）直接继承了该 addon（Run 7b 仅替换 `audio/T970Audio.driver/T970Audio` 与 `_CodeSignature/CodeResources`），因此 `/private/var/ngpu/wifi-bin/wifi-prefs-summary` 虽在镜像中且受 trustcache 信任，但开机时没有任何进程调用它。
2. **缺少 `com.apple.private.security.no-container` 最小 entitlement（潜在阻断）**：
   - 核查 Run 7b `kernel.macho.gpuaddon` 签名槽位发现：`bin/adrenoprobed` 与 `wifi-bin/unixnu-wpa_supplicant` 均带有 slot 5（`com.apple.private.security.no-container = true`），而 `hil-run4-wifi/build-native.sh` 编译签名 `wifi-bin/wifi-prefs-summary` 时未附带任何 entitlement（`slots=[0, 2, 65536]`）。在 21H461 平台沙箱下，由 `launchd` 启动的 root 诊断进程若缺少 `no-container`，读取 `/private/var/preferences/SystemConfiguration` 或写入 `/dev/console` 可能被拒。
3. **21H461 `launchd` 加载机制**：
   - `scripts/pack-b2-daily-addon.py` 与 `release-recipe.toml` 确认：`/private/var/ngpu` 在 `launchd` 启动前（stage 5）挂载完毕，并把 `xpc/launchd.plist` + `xpc/launchd.plist.sig` 联合挂载到 `/System/Library/xpc`，把 `daemons/` 联合挂载到 `/System/Library/LaunchDaemons`。仅放文件到 `daemons/` 不足以触发执行，必须同步将任务写入 `xpc/launchd.plist`、使用 `sign_cache()` 重签 `xpc/launchd.plist.sig` 并将新 CDHash 更新进 `kernel.macho.trustcache`。

## 2. 补丁设计与安全边界

补丁文件：`wifi-ajprefs-trigger/wifi-ajprefs-trigger.patch`

| 新增文件 | 作用与安全边界 |
| --- | --- |
| `package/data/org.unixnu.elish.wifi-prefs-summary.plist` | 极简一次性只读 LaunchDaemon：`Label=org.unixnu.elish.wifi-prefs-summary`，`RunAtLoad=true`，`KeepAlive=false`，`UserName=root`，`ThrottleInterval=30`，`StandardOutPath=/dev/console`，`StandardErrorPath=/dev/console`，参数为 `["/private/var/ngpu/wifi-bin/wifi-prefs-summary", "/private/var/preferences/SystemConfiguration"]`。不声明 `MachServices` 或 `JetsamProperties`。 |
| `package/data/wifi-prefs-summary.entitlements.plist` | 最小只读守护进程 entitlement，仅含 `com.apple.private.security.no-container = true`（与 `unixnu-wpa_supplicant` 一致），不修改 `wifid` 权限，不申请任何写/网络/Keychain 权限。 |
| `scripts/pack-wifi-ajprefs-trigger.py` | 独立可选的 addon + `xpc/launchd.plist` + `kernel.macho.trustcache` 集成脚本：在已有 addon 中写入 `daemons/org.unixnu.elish.wifi-prefs-summary.plist` 与重签名后的 `wifi-bin/wifi-prefs-summary`，向 `xpc/launchd.plist` 注入该一次性任务并调用 `pack-b2-daily-addon.py:sign_cache()` 重签 `xpc/launchd.plist.sig`，同步更新 owner trustcache 模块并做往返一致性校验。 |

只读与一次性保证：
- `wifi-prefs-summary.c` 全程使用 `O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK` 打开 `com.apple.wifi.plist` 与 `com.apple.wifi-networks.plist`（拒绝符号链接及 >2 MiB 文件），只向 `stdout` 打印固定格式 `[wifi-ajprefs]` 摘要行（`user_auto_join`、`disk_known_networks`、`AutoJoin`/`enabled`/`DisableWiFiAutoJoinUntilFirstUserJoin` 计数），不写入或修改任何偏好文件。
- `/private/var`（含 `/private/var/ngpu` 与持久 Data 的 `/private/var/preferences/SystemConfiguration`）在 `launchd` 启动前已就绪；`RunAtLoad=true` + `KeepAlive=false` 确保每次开机仅执行一次后退出。

## 3. 隔离验证结果

| 验证项 | 工具与命令 | 结果 |
| --- | --- | --- |
| 补丁格式与空白检查 | `git apply --check --whitespace=error-all`（Mac + WSL 隔离空仓库） | PASS |
| Plist 语法校验 | `plutil -lint`（LaunchDaemon plist & entitlements plist） | `OK`（两份均通过） |
| Python 语法检查 | `python3 -m py_compile scripts/pack-wifi-ajprefs-trigger.py` | PASS（0 错误） |
| iOS 17 ARM64 编译与签名 | `xcrun clang -std=c17 -D_DARWIN_C_SOURCE -target arm64-apple-ios17.0 -isysroot iPhoneOS17.5.sdk -Wall -Wextra -Werror` + `codesign --pagesize 4096 --entitlements ...` | PASS（0 错误 0 警告；Mach-O arm64；4096B 页；CDHash `3e506ba707fc38f4195c4bb0d132b39cb93b938d`） |
| macOS 只读夹具冒烟测试 | 0555 只读目录 + 0444 合成 plist 运行 `wifi-prefs-summary` 并校验前后 SHA-256 | PASS（准确输出 `user_auto_join=true`、`disk_known_networks=2`、`AutoJoin`/`enabled`/`DisableWiFiAutoJoinUntilFirstUserJoin` 计数；夹具文件字节零改动） |
| WSL Run 7b addon/trustcache 重打包演练 | 在 `/tmp` 对 Run 7b `kernel.macho.gpuaddon` + `kernel.macho.trustcache` 副本运行 `pack-wifi-ajprefs-trigger.py` | PASS（addon 79 -> 80 项；`xpc/launchd.plist` 含新任务且重签通过，CDHash `dfa9589c...` -> `164b84fc9a02d69e653e0c290295aeac81a8e339`；trustcache 5 模块完整包含新 CLI 与 launchd cache CDHash） |

## 4. 产物 SHA-256

| 文件 | SHA-256 |
| --- | --- |
| `wifi-ajprefs-trigger/wifi-ajprefs-trigger.patch` | `4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152` |
| `wifi-ajprefs-trigger/work/verify/wifi-prefs-summary.ios17`（验证产物） | `558839536a410f1aa25d11f43d3f4ec303ab3dc2521818c6270c5a64c177e299` |

## 5. 下次获准 HIL 的集成步骤

1. 在隔离构建树中先应用 `wifi-native-diagnostics.patch`，再应用 `wifi-ajprefs-trigger.patch`。
2. 在 Mac 使用 `iPhoneOS17.5.sdk` 编译 `scripts/wifi-prefs-summary.c` 并附带 `package/data/wifi-prefs-summary.entitlements.plist` 执行 4K 页 ad-hoc 签名：
   ```bash
   xcrun clang -std=c17 -D_DARWIN_C_SOURCE -target arm64-apple-ios17.0 -isysroot "$SDK" \
     -Wall -Wextra -Werror scripts/wifi-prefs-summary.c -framework CoreFoundation -o wifi-prefs-summary
   codesign --force --sign - --digest-algorithm=sha256 --pagesize 4096 \
     --identifier org.unixnu.elish.wifi-prefs-summary \
     --entitlements package/data/wifi-prefs-summary.entitlements.plist wifi-prefs-summary
   ```
3. 在 WSL 打包阶段调用 `scripts/pack-wifi-ajprefs-trigger.py` 更新候选镜像的 `kernel.macho.gpuaddon` 与 `kernel.macho.trustcache`，并相应更新 `release-recipe.toml` 中 `overlay.files`（加入 `daemons/org.unixnu.elish.wifi-prefs-summary.plist`）与 `wifi-prefs-summary` / `xpc/launchd.plist` 的固定校验值。
4. 实机串口中以出现 `[wifi-ajprefs] user_auto_join=...` 与 `[wifi-ajprefs] disk_known_networks=...` 作为触发生效判据。

---
name: ipados-use
description: 操作 UniXNU Elish 的 iPadOS 17.7.11 (21H461) 调试平板。用于临时启动、USB CDC 和 EDB2 诊断、读取前台无障碍控件树、定位与操作控件、截图和触控、GPU 与 WidgetKit 采样，以及离线读取统一日志。
---

# 操作 Elish 调试平板

仅对目标 `elish`（`551038f4`）调试平板使用本技能，设备范围与分级门禁遵循 [AGENTS.md](../../../AGENTS.md) 与 [发布检查](../elish-release-preflight/SKILL.md)；启用看门狗的 `-debug-hil.img` 临时 `fastboot boot` 通过对应前置门禁与审查即可执行，无需所有者批准。设备连接/配额/锁状态由运行时钩子自动注入，跨主机命令统一使用 `./scripts/elish-ssh.sh`。

## 主机与连接

- Mac 直连时使用 Android Platform Tools，确认 `fastboot -s 551038f4 getvar product` 返回 `elish`。完成启动检查后，只执行临时启动 `fastboot -s 551038f4 boot "$image"`。本机证据存入仓库忽略的 `.local/elish-display/`。
- Windows 直连时，在通过对应前置门禁与审查后（`-debug-hil.img` 临时 `fastboot boot` 无需所有者批准；仅 `-nodog.img` 构建与 `fastboot flash` 须取得所有者明确批准），通过 `./scripts/elish-ssh.sh win-hil --run "$run" --img "$image"` 执行临时启动。默认采集 300 秒，`--max-seconds` 接受 60 至 900 秒。在 Windows 运行诊断工具。主机、暂存、清理和构建检查遵循根目录规则。

Mac 从仓库根目录运行。Windows 使用同一份脚本，将 `PYTHONPATH` 设为 `C:\hil-runs\sprint-hil-27-hotdebug-gfx\deps` 或将 `pyserial` 安装到执行脚本的 Python 环境。Windows 的 `--log` 输出路径必须位于 `C:`。

```sh
dbg="$PWD/sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py"
export PYTHONPATH="$PWD/.local/elish-display/mac-night-cache/deps"
out="$PWD/.local/elish-display/mac-night-cache/ipados-use"
mkdir -p "$out"
python3 "$dbg" --usb --log "$out/console.log" ping
```

USB 自动查找 VID `0x1209`、PID `0x0001`。多个端口同时匹配时用 `--port` 指定 `/dev/cu.usbmodem*` 或 `COM` 端口。交互会话会重新发现已重连的 CDC 设备。断线中的命令会报错，先查询实际状态再决定是否重发。

用 USB `ifconfig` 确认 `en0` 的 IPv4 地址，将 `tablet_ip` 设为该地址。EDB2 在调试镜像的 TCP `4822` 端口建立认证和加密会话。令牌保持本地权限 `0600`，用路径传入。

```sh
token="$PWD/.local/elish-display/debug-token.txt"
python3 "$dbg" --tcp "$tablet_ip:4822" --token-file "$token" ping
```

TCP 交互会话在连接中断后，由下一条命令重新握手。IP 变化时重新查询 `en0` 并启动新的客户端。统计延迟时标明是否包含连接和握手。

## 无障碍控件

在 Mac 执行 `bash tools/adrenoprobed/build-ax.sh --dry-run` 检查本机预留，再以未使用的标签执行 `bash tools/adrenoprobed/build-ax.sh ax-<标签>`。构建使用 P1-v7、21H461 调试服务源码、签名工具、现有的 FAT 和 Android 镜像工具，产物在 `.local/images/ax-<标签>/`。完成前置检查后临时启动该目录中的 `-debug-hil.img`。只有包含 AX 服务的镜像提供以下命令。

用 `ax status` 检查服务。系统启动完成且屏幕已解锁时，先用 `ax tree` 查看前台应用和控件。以下示例中的 USB 参数也可以换成上文的 TCP 参数。

```sh
python3 -B "$dbg" --usb --log "$out/console.log" ax status
python3 -B "$dbg" --usb --log "$out/console.log" open-app com.apple.Preferences
python3 -B "$dbg" --usb --log "$out/console.log" ax tree --bundle com.apple.Preferences -o "$out/settings.json"
python3 -B "$dbg" --usb --log "$out/console.log" ax find --bundle com.apple.Preferences --type Button --label 显示与亮度 --visible true -o "$out/match.json"
ref=$(jq -er 'select(.count == 1) | .nodes[0].ref' "$out/match.json")
python3 -B "$dbg" --usb --log "$out/console.log" ax press --bundle com.apple.Preferences --ref "$ref"
python3 -B "$dbg" --usb --log "$out/console.log" ax find --bundle com.apple.Preferences --type Button --label 显示与亮度 --selected true
python3 -B "$dbg" --usb --log "$out/console.log" ax close
```

- `nodes` 按深度优先排列。`index` 是完整控件树中的序号，`parent` 是父节点序号，根节点的 `parent` 为 `-1`。`find` 只返回命中项，保留原序号。`frame` 按逻辑点给出左上角横坐标、纵坐标、宽度和高度。竖屏的逻辑尺寸为 800 × 1280。
- `--bundle` 限定前台应用。`--identifier`、`--label`、`--value`、`--type`、`--ref` 精确匹配。`--enabled`、`--selected`、`--visible`、`--editing` 取 `true` 或 `false`。所有条件同时生效。遇到同名控件，查看类型、可见性和父节点后再选择。引用只在本次会话有效，界面改变后重新查询。
- `ax press` 激活控件。`ax scroll down --ref "$ref"` 从选定控件请求向下翻页，方向可取 `down`、`up`、`left`、`right`。操作要求唯一匹配，收到 `dispatched` 后重新读取状态或位置确认结果。
- 在「设置」侧栏向下拖动露出搜索框，用 `ax press --type SearchField --visible true` 激活。随即用 `ax input 蓝牙 --type SearchField --editing true` 替换内容，`ax input '' --type SearchField --editing true` 清空。输入后核对返回的 `verified` 和搜索结果，空搜索框可以显示占位文字。
- 锁屏时拒绝读取和操作。密码控件隐藏标识符、名称、内容及后代，禁止操作。普通控件树和截图仍可能包含个人信息，原件保存在仓库忽略的本地目录。
- `ax status` 中的 `owned` 表示本服务临时开启了自动化。最后执行 `ax close`，并用 `ax status` 核对开关。45 秒没有新的查询或操作时会释放引用并恢复服务接管的开关。

从已完成启动的中文竖屏系统复验，确保「设置」首次打开位于「通用」，无线网络已连接。关闭其他 TCP 会话，指定一个新的取证目录。脚本执行真实的控件操作、读取前后状态，检查空白密码框的脱敏与操作限制，最后返回「通用」。`evidence.json` 记录请求、耗时、文件名和 SHA-256。

```sh
python3 -B tools/adrenoprobed/verify-settings.py --tcp "$tablet_ip:4822" --out "$out/settings-$(date +%Y%m%d-%H%M%S)"
```

## 截图、触控与运行状态

竖屏以左上角为原点，设备坐标为 `1600 × 2560`。`screenshot --scale 4` 保存 `400 × 640` PNG，从缩小图读取点击点后，将两个坐标分别乘以 4。`screenshot-crop` 使用设备坐标，返回 1:1 PNG，宽和高各最多 512 像素。USB 全屏采集使用 `--scale 4`。

```sh
python3 "$dbg" --usb --log "$out/console.log" screenshot --scale 4 -o "$out/lock.png"
python3 "$dbg" --usb --log "$out/console.log" swipe 800 2450 800 1100 350
python3 "$dbg" --usb --log "$out/console.log" screenshot-crop 600 600 400 400 -o "$out/home-crop.png"
```

- `tap x y [hold_ms]` 点击指定位置。`swipe x1 y1 x2 y2 [duration_ms]` 使用毫秒指定时长。`key home`、`key power`、`key volup`、`key voldown` 可带按住时长，单位为毫秒。
- `ioreg IOAcceleratorES`、`ps`、`ifconfig` 采集图形服务、进程和网络状态。`plist-dump <绝对路径>` 读取 plist，`pluginkit com.apple.widgetkit-extension` 查询扩展。
- 用 `tu-get` 和 `flush-get` 记录原状态。分别用 `tu-set noubwc`、`tu-set sysmem` 或 `flush-disable` 检查单个变量。需要重新加载图形进程时，用 `kill com.apple.WebKit.GPU`，再用 `ps` 确认进程已重启。用 `tu-clear`、`flush-enable` 恢复默认状态，原先已有覆盖值时恢复该值。Safari MyGO 播放测试始终保持静音。
- 用 `reboot` 请求系统正常重启。以主机 `fastboot devices` 的实际读回为恢复凭据。

## 离线读取统一日志

21H461 上禁止使用 `oslog-query` 和 `oslog-stream`，它们会使 `adrenoprobed` 挂起。用 `ls` 枚举 `/private/var/db/diagnostics/` 中的 `Persist`、`Special`、`HighVolume` 和 `timesync`，优先采集覆盖故障时间的 `.tracev3` 及对应 `.timesync` 文件。

先用 `stat` 记录字节数。`cat -o` 把响应写为本地原始字节。每块最多 `65536` 字节，使用不同的块文件名，按实际读到的长度推进偏移。按顺序合并，核对合并大小和源文件大小，记录 SHA-256。归档保留原目录结构、启动 UUID 和主机采集时间。

```sh
python3 "$dbg" --usb --log "$out/console.log" cat "$remote_trace" 0 65536 -o "$out/trace.part-000000"
/usr/bin/log raw-dump --no-pager --file "$local_trace" > "$out/trace-raw.txt"
/usr/bin/log raw-dump --no-pager --timesync "$local_timesync_dir" > "$out/timesync.txt"
```

已有 `.logarchive` 时，用 `/usr/bin/log raw-dump --no-pager --archive "$local_archive"` 读取整份归档。用 `timesync` 对应同一次启动的单调时间与墙钟时间。格式串须按记录的镜像 UUID 和偏移解析，使用本地 `venus-hwdec/apple-evidence/dsc-21H461/` 的共享缓存（`590D839A`）和 `mac-hil/wifi-diagnostic/donor/wifid`（`A01B41F7`），两条路径均相对于 `.local/elish-display/`。其他进程使用同一版本且 UUID 匹配的供体。核对方法见外部 `iPadOS-21H461-wiki/docs/cookbook/static-re-21h461.md`，归档示例位于 `.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run28-tracev3/`。

---
name: ipados-use
description: 操作 UniXNU Elish 的 iPadOS 17.7.11 (21H461) 调试平板。用于临时启动、USB CDC 或 EDB2 诊断、截图和触控、GPU 与 WidgetKit 采样，以及离线读取统一日志。
---

# 操作 Elish 调试平板

仅对获准操作的 `elish` 平板使用本技能。设备连接/配额/锁状态由运行时钩子自动注入，启动前按仓库 [AGENTS.md](../../../AGENTS.md) 与 [发布检查](../elish-release-preflight/SKILL.md) 执行对应检查；跨主机命令统一使用 `./scripts/elish-ssh.sh`。

## 主机与连接

- Mac 直连时使用 Android Platform Tools，确认 `fastboot -s 551038f4 getvar product` 返回 `elish`。完成启动检查后，只执行临时启动 `fastboot -s 551038f4 boot "$image"`。本机证据存入仓库忽略的 `.local/elish-display/`。
- Windows 直连时在 Windows 运行 `fastboot` 和 Python。使用获准的 HIL runner，镜像暂存到 `C:\hil-staging\<run>\`，证据保存到 `C:\hil-runs\<run>\`，锁路径为 `C:\hil-runs\hil.lock`。确认 `fastboot_back=True` 后立即删除该轮暂存镜像。`D:` 只允许只读调用仓库指定的 runner。
- WSL 承担构建时，每次构建与打包前后检查两个受保护源码树。按 `AGENTS.md` 检查 Mac 仓库 `30 GiB`、WSL `build/` `15 GiB`、Windows `ext4.vhdx` 实占 `220 GiB` 上限。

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

已有 `.logarchive` 时，用 `/usr/bin/log raw-dump --no-pager --archive "$local_archive"` 读取整份归档。用 `timesync` 对应同一次启动的单调时间与墙钟时间。格式串须按记录的镜像 UUID 和偏移解析，使用本地 `venus-hwdec/apple-evidence/dsc-21H461/` 的共享缓存（`590D839A`）和 `mac-hil/wifi-diagnostic/donor/wifid`（`A01B41F7`），两条路径均相对于 `.local/elish-display/`。其他进程使用同一版本且 UUID 匹配的供体。核对方法见 [21H461 静态逆向手册](../../../../iPadOS-21H461-wiki/docs/cookbook/static-re-21h461.md)，归档示例位于 `.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run28-tracev3/`。

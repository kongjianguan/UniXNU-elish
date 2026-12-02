# LOC 离线实现与验证

[wifi-scan-cursor-loc.patch](wifi-scan-cursor-loc.patch) 的 SHA-256 为 `37581ee8daba4eb1e7756c948fedc74314a8fd16dfd7513bb51241e538f27dc8`。应用顺序为 Run 4 跟踪树、[`wifi-autojoin-r3-fix.patch`](../wifi-autojoin-r3/wifi-autojoin-r3-fix.patch)、本补丁。目标系统为 `iPad7,1` / `J120AP` 的 `21H461`。

## 并发扫描

Run 4 的 `kScanResult` 使用全局 `gScanCursor`。两个进程交替读取时，后一个进程会从前一个进程留下的位置读取。任一进程发起扫描、读到列表末尾，或收到任意扫描完成回调，均可把全局游标归零。此外，后端的扫描发布与每条结果的读取原先分别加锁，连续两次读取之间可以换代。

- `kScanResult` 使用 XNU 的 `get_current_unique_pid()` 区分进程实例。两进程分别从索引 `0` 开始，各自保存进度。PID 复用会得到新的标识。`ifnet` 回调可取得实际 ioctl 调用进程，同一进程内使用一个结果会话。例如代理进程代发时，日志显示写入 ioctl 的进程。
- 每个会话持有首次读取时的扫描快照。发布后端新一代、另一个进程提交扫描、另一个进程读到末尾，均不改变该会话。只有成功写入用户缓冲区才推进游标。`EMSGSIZE` 和 `copyout` 失败后可重试同一条记录。同一进程并发读取时，后到的调用返回 `EBUSY`。结果末尾返回 `EIO` 并释放会话。同一进程成功提交新的扫描时结束自己的旧会话，在途读取完成后才释放其快照。
- 固定容量为 8 个读取会话和 10 个共享快照位置，每份最多 128 条 BSS。快照约占 1.33 MiB，由接口初始化时一次分配。写入位置始终避开当前快照和被会话持有的快照。自旋锁保护发布和游标状态。复制后端列表、构建结果、访问用户缓冲区和输出日志在锁外进行。会话空闲满 30 秒后，下次读取收到 `EIO`。表满时允许回收已空闲的会话位置，随后再次出现的旧调用者可开始新会话。全部位置都活跃时，新调用返回 `EBUSY`。
- Run 4 的无线工作线程执行 `nw_wifi_step()`。后端更新 BSS 快照并增加 `nw_wifi_stats.scans` 后，同步调用 `scan_done`。驱动在该线程复制列表后一次发布新代次。两秒缓存回执以及后端超时和确认回执沿用已发布的代次与时间。后端收到真实 `NW_CONTROL_SCAN_DONE` 后仍可能带入此前观察到的 BSS，因此代次与单条记录年龄分别追踪。
- `age_ms` 等于后端记录的 BSS 年龄加发布后经过的毫秒数。后续经过时间使用包含休眠的 `mach_continuous_time()`，最大返回值为 `UINT32_MAX`。无线关闭时，新结果读取返回 `ENETDOWN`。已关联时仍沿用 Run 4 的缓存扫描路径，缓存事件不重新计算采集时间，也不启动额外射频扫描。
- 21H461 的记录仍为 `1164` 字节，`age_ms` 位于 `0x84`，IE 长度位于 `0x8a`，IE 内容从 `0x8c` 开始，最大 `1024` 字节。保留 R3 自动加入补丁的容量检查、速率和 RSN/WPA 诊断。结果的实际拷贝长度由调用缓冲区和 IE 容量决定。
- `elish-locationd=1` 或原有 Wi-Fi 自动加入诊断开关启用 `[wifi-loc]`。记录扫描发起进程、PID、进程唯一标识、ioctl 类型、缓存或后端路径、当时可见的代次和年龄，以及读取时的代次、索引、BSS 年龄和返回码。成功读取每 32 条采样一次，请求与读取各有 192 条上限。完成日志保留 `Wi-Fi scan complete APs=` 前缀并追加来源、代次和快照年龄。扫描完成的日志不再逐条输出 SSID。

## 启动配置

Run 4 的 `elish-launchd-policy.patch` 根据 `t970-sensors` 的 `0x10` 位决定是否写入 `com.apple.locationd=true`。后续 `elish-bluetooth-launchd.patch` 加入蓝牙就绪条件并修改同一个函数。本补丁同步更新两份内核补丁和发布配方对应的 SHA-256。

| 配置 | 合并后的 `disabled.plist` |
| --- | --- |
| 缺省、`elish-locationd=0` 或其他值 | 写入 `com.apple.locationd=true` |
| `elish-locationd=1` | 省略 `com.apple.locationd`，由原版启动缓存的 job 定义决定何时启动 |
| 任一定位模式，蓝牙未就绪 | 写入 `com.apple.bluetoothd=true` |
| 任一定位模式，蓝牙已就绪 | 省略 `com.apple.bluetoothd` |

两种定位模式都写入 `watchdogd`、`identityservicesd` 和 `CommCenter` 的禁用项。策略在 Data 准备后、PID 1 启动前写入 `disabled.plist` 和 `disabled.migrated`。`[elish-policy]` 同时报告两次写入结果、定位开关和蓝牙就绪状态。两个写入结果均为 `0` 才符合定位验收条件。启用定位只需传入 `elish-locationd=1`，传感器位不参与该决定。

归档的原版 `xpc/launchd.plist` SHA-256 为 `ff7bedacb12c4d2da087b20e0f81bed07feb690803ad9abdaa37b3458e728f00`。已核对 `/usr/libexec/locationd` 的 `RunAtLoad=true`、`KeepAlive.SuccessfulExit=false`、`ThrottleInterval=3` 和压力退出设置，以及原版 `/usr/sbin/wifid` 已启用。驱动发布的 WLAN 接口已有 `locationd` 的 `NativeSandboxGrantProcess`，控制器仍列出 `configd,wifid`。B2.5 的归档曾在 `identityservicesd` 和 `CommCenter` 继续禁用的情况下观察到 `locationd` 的同一 PID 存活至 `t=291`。该记录只证实进程存活。 [配置设计](../../phase2-designs/LOCATIOND_WIFI_DESIGN.md) · [原版启动缓存](../../mac-hil/runs/b2-persist/v3-offline-01/evidence/packed/xpc/launchd.plist) · [历史进程记录](../../mac-hil/runs/b2.5-sensors/live-06/usb-live.log#L2353)

从现有归档核对了启动配置和 ioctl 结构。21H461 原版 `locationd` Mach-O 的签名和权限、私有请求归属仍缺少直接回执。真正的定位还依赖 Wi-Fi 关联、可用网络和 Core Location 服务。 [DAG 验收条件](../dag-next-venus-periph/NEXT_DAG_PLAN.md#L137)

## WSL 编译证据

编译目录为 `/tmp/elish-loc-direct.jBh1T4eL`，编译器为 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`。使用 Run 4 记录的 `arm64-apple-ios17.0` 构建命令和生成头文件，源码和头文件副本分别以 `0444` 文件权限和 `0555` 目录权限参加编译。工具链记录了一个 Run 4 缺失的 `libsa` 导出目录，重放在孤立目录中提供同名空目录。

| 对象 | 编译结果 | 对象 SHA-256 |
| --- | --- | --- |
| `T970WifiNet.o` | `-Werror`，退出 `0`，标准输出与诊断均为 `0` 字节，ARM64 Mach-O，`453320` 字节 | `073f4e78c4e44d00822d226b120a459d2e8a15845df4a39d7c4ad176cb576986` |
| `kern_exec.o` | `-Werror` 且仅关闭下述 Run 4 已有诊断类别，退出 `0`，标准输出与诊断均为 `0` 字节，ARM64 Mach-O，`469008` 字节 | `e36823f6dd3b55c76e59d8a4aa8687a14c4964941c49a73f7e023fb2010f4b44` |

`kern_exec.c` 先使用未缩减诊断的配方对照编译。Run 4 收集 `489` 条警告，LOC 为 `488` 条，按来源和完整诊断文本比对新增 `0` 条。确认差异后，仅在最终对象重放中关闭 Run 4 已有的 `cast-function-type-strict`、`enum-enum-conversion`、`format-signedness`、`implicit-int-conversion`、`shadow`、`shadow-header`、`switch-default`、`unsafe-buffer-usage` 和 `unused-but-set-variable`。两次候选编译的对象哈希一致。 [Run 4 原始诊断](evidence/kern_exec-run4-raw.stderr) · [LOC 原始诊断](evidence/kern_exec-raw.stderr) · [编译回执](evidence/clang24.log)

- Run 4 的 306 个跟踪文件全部通过 SHA-256 校验。清单 SHA-256 为 `67df8e79d39a52c272c949312272f17afd5ed3bb00ee16bdd5f5c1298def37bf`，自动加入补丁 SHA-256 为 `2ba4d57aa8ad5dee09cafa8c60dacc7be578e6991ebc5870865912fdcd056b45`。
- 在独立的 `kern_exec.c` 副本上先逆向应用 Run 4 的两份启动策略补丁，再按原顺序应用 LOC 版本。发布配方两处补丁哈希与实际字节相符。核对了对象中的定位开关、禁用 plist 条目和合并后日志字符串，以及 Wi-Fi 对象中引用的 XNU 进程标识和连续时钟符号。
- 两棵受保护工作树的 HEAD、Git 状态、暂存区差异和未暂存差异指纹前后逐项一致。构建后再次校验 Run 4 原始跟踪树通过。
- 重放时把 [verify-loc.py](evidence/verify-loc.py)、自动加入补丁和 LOC 补丁放入同一个新建的 WSL `/tmp` 子目录，从 `/usr/bin/python3.12` 运行脚本。归档保存了 [Wi-Fi 编译命令](evidence/T970WifiNet.command) 和 [启动策略编译命令](evidence/kern_exec.command)。

验收范围为补丁应用、编译、对象检查和已有归档的配置核查。真机并发 ioctl、完整内核链接、PID 1 策略读回、定位回调和运行开销待实际环境验证。本轮未连接平板或运行 fastboot。

# Elish USB 62078 与传感器整合交付报告

## 交付结论

- USB 侧已排除当前驱动自行构造完成回调造成的长度错误。`323` 和 `369` 是设备侧 `AppleUSBXDCI` 收到的实际完成长度，数值分别等于 `36 + 287` 和 `36 + 333` 字节，与主机发送的 `QueryType`、`GetValue` 长度一致。完成的转发链路读取同一份 `request + 0x48` 字段。
- USB 侧尚未确定 62078 超时的最终根因。现有证据支持停点位于 Bulk OUT 完成之后、lockdownd 响应头进入 Bulk IN 之前，无法区分设备侧 mux 未交付、lockdownd 未读取、lockdownd 未回包、mux 未写回 IN 这四种路径。
- 现有证据不支持提交功能性 USB 修复。已交付 `usb-lockdown-socket-trace.patch`，它在回环 TCP 62078 的连接两侧记录发送与接收，用一次运行区分上述停点。该补丁已经过应用检查和离线镜像审计，尚未在设备上启动。
- 传感器合并已形成四段可应用补丁链：`sensors-merge.patch`、`sensors-cb6-guard.patch`、`sensors-build-dedup.patch`、`release-recipe-consumers.patch`。在 `c581af28` 上应用后的工作树与独立 Git 合并树逐文件一致。
- SLPI DMA 的 SMMU 扫描、bank 选择、上下文提交和失败回滚已置于 `elish_smmu::Guard` 内，与音频、蓝牙、Wi-Fi 共用 `elish_apps_smmu_lock()`。

## 证据范围

- USB 运行采用 `b26000000000000d`，镜像 SHA-256 为 `b5ef53418ff93709cf9703e201d585b281b9a1f58c4b863f15baadc01ebbd66e`。
- USB 源码与日志位于 `.scratch/elish-display/mac-hil/runs/b2.6-usb-dwc3/scoped-r2/`。
- USB 离线诊断摘要位于 `.scratch/elish-display/team-20261130/usb-apps/usb-diagnosis.json`。
- 独立只读复核位于 `work/usb-audit-independent.md`。
- 传感器基线为持久化分支 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，传感器分支为 `5458c7b88918744ac2a0ec9ba635f11709aa8cd3`，共同祖先为 `da5f23d719796e3d569fa267ea48f7ac922b2ec4`。
- 未接触平板，未修改任何 `wt-*` 原工作树，未创建 Git 提交或推送。

## USB 62078 现象

- Mac 将设备枚举为 `05ac:12ab`、High-Speed 480 Mb/s，序列号为 `8419F630-66AF-5376-AB94-2A87D4E29D17`。
- `AppleUSBDeviceMux` 服务存在，运行日志持续显示 `ifaces=1 mux=1`。
- 主机 `usbmuxd` 可见设备，并记录一次 `Connect Result 3` 和 36 次 `Connect Result 0`。
- 36 次 `Connect Result 0` 之后发送的 287 字节 `QueryType` 全部等待响应头超时。随后直接发送的 333 字节 `GetValue(BuildVersion)` 三次同样超时。
- 第一次超时到末次超时相隔 281 至 282 秒，设备端 `lockdownd` PID 68 至少存活到采样时刻 t=300 秒。

## Bulk 完成字段

- 第二轮源码在 `XDCI_TRACE_IO` 的完成阶段读取 `request + 0x48`。该字段承载实际完成长度：`xdci.asm` 中事件解析函数从 TRB 的剩余长度计算本次传输字节数，`endpointEventOccurred` 再把该值累加到请求的 `+0x48`。
- `iousbdev.asm` 的非等时完成入口在 `iousbdev.asm:1807` 与 `iousbdev.asm:1814` 一带同样把 `[request + 0x48]` 作为字节数传给上层完成回调。日志中的长度与这条 ABI 链路一致。
- t=40 秒的 OUT 最大完成长度为 `323 = 36 + 287`，host 探针同时记录了 287 字节 `QueryType`。t=150 秒的 OUT 最大完成长度为 `369 = 36 + 333`，host 探针同时记录了 333 字节 `GetValue`。
- t=320 秒时 OUT 完成 125 次，最大完成长度 369 字节，零长度完成 1 次。IN 完成 52 次，最大完成长度 73 字节，零长度完成 0 次。
- IN 的 73 字节小于 High Speed Bulk 最大包长 512，本身可以作为一次 Bulk IN 的结束短包。73 只是观测窗口中的最大完成长度，不能推出端点硬件上限为 73，也不能推出 ZLP 缺失。
- 日志记录的 SetStall 命令为 0，状态非成功的完成回调为 0。这两个数字只覆盖诊断代码看到的写寄存器和完成回调，不覆盖超时、未提交、未进入完成回调的请求，也不等于端点实时状态的完整证明。
- `shortPackets` 统计的是完成长度对最大包长取模，能说明非零完成以短包结束；它没有与请求总长度或 mux 帧边界比较，不能证明每个完成的短结束都符合上层请求。
- `event` 字段是每 10 秒采样一次的 `GEVNTCOUNT` 瞬时值。归档中的 `event=0` 只说明采样瞬间没有可见事件积压，不能证明逐次 IMAN、IOC、ERDP 和 TRB 回收正确。

## 驱动职责边界

- `QcomDwc3Xdci` 派生自系统 `AppleUSBXDCI`，当前自定义部分提供寄存器映射、配置列表选择、完成阶段计数、寄存器写计数、供电、控制器复位和电缆连接通知。
- 当前驱动没有自行实现 Bulk transfer completion、短包回调、TRB 提交、TRB 回收或 endpoint 状态机。这些行为由系统 `AppleUSBXDCI` 和 `IOUSBDeviceController` 负责。
- `XDCI_KEEP_CONFIGURATIONS()` 返回 `false`，保留 21H461 的族配置。`standardBringup` 在 `IOUSBDeviceFamily` 的预链接信息中只列出 `AppleUSBMux`，与当前成功枚举的 mux 路径一致。
- 当前源码调用 `notifyHostCableConnected()`，绑定到 `AppleUSBXDCI` 的槽位 204，地址为 `0xfffffff00518285c`。主机枚举成功、mux 服务出现和 62078 建连结果说明电缆通知与配置路径已经越过初始阶段。

## lockdownd 与主机响应边界

- 内核 socket 快照把 62078 监听者记录为 `launchd:1`。这只能说明 launchd 持有监听套接字，不能说明 lockdownd 已完成 accept、读取请求或写出响应。
- `lockdownd` PID 68 出现在 t=231、t=261、t=291、t=300 的进程表中。进程存活不能证明其协议服务正常。
- 内核记录中出现 lockdownd 的 sandbox 路径，以及多条 AKS `rc=0` 调用。这些 AKS 行没有绑定 PID 68，不能证明它们属于 lockdownd。
- `/chosen/unique-chip-id` 的 AKS 读取上下文为 `MobileBackup` 和 `backupd[121]`，没有 lockdownd PID 绑定，不能作为 lockdownd 的密钥服务证据。
- t=285 秒出现一次 AKS `sel=8 rc=-536870201`，日志没有 PID 或调用者归属，不能据此判定 lockdownd 卡在 AppleKeyStore。
- `t970-fsid=1` 的 XNU 补丁已经参与构建。它只对 union 根文件系统上的 lockdownd 改写 `f_fsid`，归档没有记录 `statfs` 调用结果，现有证据无法判定这条路径与 62078 停点的关系。
- 线程采样只有 34 行进程身份记录，`lockdownd-symbolicated.txt` 为 0 字节。镜像中的 `boot_ui_trace_role_rows` 链接到直接返回 0 的弱定义，所以没有真实返回地址序列。
- 现有证据无法区分下列四个停点：
  - mux 收到 Bulk OUT 后没有完成帧解析或没有写入 62078 socket。
  - mux 已写入 socket，lockdownd 没有读取请求。
  - lockdownd 已读取请求，但在密钥、沙盒、配置或其他初始化路径中没有写出响应。
  - lockdownd 已写出响应，mux 没有读取，或 mux 没有把响应提交到 Bulk IN。

## USB 诊断补丁

- 文件：`usb-lockdown-socket-trace.patch`。
- 基线：USB 分支 `4ac9ef5`。应用后的内容与 `d0868d7` 一致。
- 该补丁保留 USB 分支的 HIL 启动参数，直接用于传感器合并树时会与 `c581af28` 删除 `elish-hil=normal` 的结果冲突。跨分支使用时需要按目标分支重做 `board.toml` 的启动参数部分。
- 补丁在 XNU `bsd/kern/uipc_socket.c` 过滤 IPv4 TCP 62078 的回环连接，在 `send` 与 `recv` 返回处记录操作方向、本端端口、PID、字节数和错误。
- 过滤条件要求源地址和目的地址均为 `127.0.0.1`，并要求本端或对端端口为 `62078`。输出上限为每次启动 128 行。
- 启动参数为 `t970-usb=5`、`t970-fsid=1`、`t970-lockdown-trace=1`、`elish-usb-log=0`，运行编号为 `b26000000000000f`。
- 验证脚本：`scripts/verify-lockdown-trace.py`。脚本检查 TUNABLE 开关、双回环地址过滤、发送与接收挂点、128 行上限以及串口写入 ramoops 的路径。
- 远程在 `4ac9ef5` 上执行 `git apply --check` 与 `git apply` 成功。复制后的已应用 XNU 源上，验证脚本六项检查全部通过。
- 已构建 trace 镜像，镜像 SHA-256 为 `5ea3ed9990487f4dbd5317d00e985ac268fbc08ae3d545f0c63aab1c9cfce2e5`，内核 SHA-256 为 `c707047def3f5741c9a4f28a40b6a343d28b8b4b41ec6577c0eb62ebb100520e`。
- 独立离线审计通过。镜像尚未启动，运行时记录为空。
- 一次运行可按首个缺失事件定位后续方向：
  - 有 mux `send`、无 daemon `recv`：检查回环 socket 交付、lockdownd accept 和读取。
  - 有 daemon `recv`、无 daemon `send`：检查 lockdownd 请求处理和密钥服务。
  - 有 daemon `send`、无 mux `recv`：检查 mux 的 socket 读取与待发送队列。
  - 有 mux `recv`、主机无新的 Bulk IN 完成：检查 IN 请求、TRB 完成和事件回收。

## 传感器冲突解决

### board.toml

- 不保留传感器分支继承的 `elish-hil=normal`。该参数在持久化分支已经删除，并且发布规则把它列为禁止参数。
- 新增 `t970-sensors=20` 和 `elish-haptics=1`。
- 合并后 `payload.kernel_args` 为 53 项，没有重复键，`elish-hil=` 前缀不存在。

### drivers/ElishUfs/ElishUfs.cpp

- 保留持久化分支的存储、音频、电源、按键、霍尔、背光、电池和触摸初始化。
- 在 `elish_battery_init()` 声明之后加入 `elish_haptics_start()` 声明，位置为第 35 行。
- 在 `elish_touch_start_thread()` 之后调用 `elish_haptics_start()`，位置为第 1775 行。

### package/ElishRpmh.cpp 与 package/QcomRpmh.h

- 两个文件均采用持久化分支。
- `ElishRpmh.cpp` 保留 `elish_apps_smmu_lock()`、`rpmhLock` 和 `appsSmmuLock`，为 SMMU Guard 提供共享锁。
- `QcomRpmh.h` 保留 `t970_rpmh_lock()`、`t970_rpmh_unlock()`、`t970_rpmh_write()` 的公共声明。
- 传感器分支的 `rpmhBusy` 轮询标志没有 SMMU 共享锁，不采用该实现。

### package/LegacyDisplayProbe.cpp

- 同时保留 `t970_bluetooth_start()` 和 `t970_sensors_start()`。
- 蓝牙调用保持持久化分支的位置，传感器调用放在 `native_touch_probe()` 之后，位置分别为第 611 行和第 616 行。

## 固件去重与构建脚本

- `package/AdspFirmware.c` 与 `package/ElishFirmware.c` 都定义 `sheng_fw_open()`、`sheng_fw_read()` 和 `sheng_fw_close()`，同时参与链接会产生重复全局符号。
- 删除 `package/AdspFirmware.c`，保留使用 `FREAD | O_NOFOLLOW` 的 `package/ElishFirmware.c`。该文件同时服务音频与 SLPI 固件读取。
- `scripts/build-elish-audio.py` 改为编译 `ElishFirmware.c`。
- `scripts/build-gop-legacy-display.py` 不再重复编译 Qcom 共用对象、RPMh 和固件对象，改由 `libElishAudio.a` 提供，内核链接使用 `-force_load`。`T970Ssc.c` 仍由显示脚本编译。
- 上述三项改动位于 `sensors-build-dedup.patch`。

## SMMU CB6 Guard

- 传感器分支的运行记录显示 SLPI SID `0x541` 使用 slot 7、bank 6，提交后 SMR 为 `0x80000541`、S2CR 为 `0x6`。
- 音频使用 bank 6，蓝牙使用 bank 7，Wi-Fi 使用 bank 8。SLPI、音频、蓝牙和 Wi-Fi 共用同一个 apps SMMU，分配器并发扫描空 bank 或空 SMR 槽会产生资源竞争。
- `package/ElishAppsSmmu.h` 提供 `elish_apps_smmu_lock()` 和 RAII 形式的 `elish_smmu::Guard`。
- `sensors-cb6-guard.patch` 在 `package/ElishSlpiDma.cpp` 引入 `ElishAppsSmmu.h`，并在 `elish_slpi_dma_start()` 的空指针检查之后、`gDma.ready` 快速返回之前申请 Guard，位置为第 185 行。
- Guard 覆盖快速返回、寄存器映射、几何检查、SMR 与 S2CR 扫描、候选 bank 选择、上下文表分配、上下文注册、失败回滚和成功提交。
- `gDma.ready` 的判断与写入位于同一临界区，两个并发初始化不会同时通过。
- `elish_slpi_dma_start()` 的唯一调用点在 `package/T970FastRpc.cpp:363`，调用时没有持有同一把锁，不存在同一线程重复获取 `IOLock` 的路径。
- Guard 只串行化 SMMU 分配阶段的扫描与提交。它不能证明四个设备进入持续 DMA 后不会发生其他资源竞争，也尚未经过四设备并行实机验证。

## 发布契约

- `board.toml` 新增了 `t970-sensors` 和 `elish-haptics`，发布校验会要求 `release-recipe.toml` 的 `[boot_args.consumer]` 登记这两个参数。
- `release-recipe-consumers.patch` 增加：
  - `elish-haptics = { binary = "kernel", evidence = "ElishHaptics.cpp" }`
  - `t970-sensors = { binary = "kernel", evidence = "T970Sensors.cpp and NativeHidInput.cpp" }`
- `release-recipe.toml` 的应用后位置约为第 185 行和第 187 行。

## 补丁清单

应用顺序：

1. 检出 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。
2. 应用 `sensors-merge.patch`。
3. 应用 `sensors-cb6-guard.patch`。
4. 应用 `sensors-build-dedup.patch`。
5. 应用 `release-recipe-consumers.patch`。

SHA-256：

- `sensors-merge.patch`：`cb90dd4c54f045c0c3e60e31a5820f7e4595351a26f835bdccddb3a853ce0352`。
- `sensors-conflict-resolution.patch`：`d9c737dd0135bd20dafe4174c23b5ce125c234625fcf50f93ee2623352d40e90`。
- `sensors-cb6-guard.patch`：`b118f885fe4a834c01dce477e40e256853e56d58b49ae2ef575ce59cab13f742`。
- `sensors-build-dedup.patch`：`8fa1353f00d1bf9da29ff1ede78cfc430c59ba610dcd377f2e676c4f9c5e7325`。
- `release-recipe-consumers.patch`：`2aa25ea7964b05d88bb765f055cc54fcf537058111f0665a7c8a7be0d911dea9`。
- `usb-lockdown-socket-trace.patch`：`ea9aab47e0508f6f165a963f93cde0079024622c387731a5d6ddde33aff834b3`。

`sensors-conflict-resolution.patch` 只包含有实际文本变化的 `board.toml`、`drivers/ElishUfs/ElishUfs.cpp` 和 `package/LegacyDisplayProbe.cpp`，用于审阅五个冲突的最终决议，不参与应用链。`ElishRpmh.cpp` 与 `QcomRpmh.h` 采用持久化分支原文，相对 `c581af28` 没有文本差异。

## 验证结果

- 在 `work/final-verify-08` 从 `source.git` 的持久化分支检出 `c581af28`，依次应用四个传感器补丁成功。
- `diff -rq work/final-verify-08 work/merge-repo --exclude=.git --exclude=__pycache__` 没有输出，退出码 0。
- `python3 -m py_compile scripts/build-elish-audio.py scripts/build-gop-legacy-display.py` 返回 `PY_COMPILE_OK`。
- `python3 work/verify_recipe_contracts.py work/final-verify-08` 输出 `PASS args=53 contracts=53`。
- 全部 `.toml`、`.cpp`、`.c`、`.h`、`.py` 文件扫描没有冲突标记。
- `drivers/ElishUfs/ElishUfs.cpp` 与 `package/LegacyDisplayProbe.cpp` 使用远程只读编译参数完成语法检查，错误数为 0。
- `package/ElishSlpiDma.cpp` 独立对象编译成功，对象 SHA-256 为 `c5e987949ad9cb20dec78d2ce531cc5254ff4871d1a7039a5cc2f37da303ed9d`。
- 该对象与归档 `ElishRpmh.o` 执行 `ld -r` 成功，`elish_apps_smmu_lock` 只有一份定义，`elish_slpi_dma_start` 为外部定义。
- USB trace 补丁在远程 `4ac9ef5` 上应用成功，已应用 XNU 源的六项静态检查通过，离线构建与独立审计通过。

## 未验证边界

- 未完成传感器合并后的完整内核构建和完整内核链接。
- 未完成传感器合并镜像的实机启动，未验证振动器、传感器、蓝牙、音频和 Wi-Fi 并行工作。
- 未完成 SLPI、音频、蓝牙、Wi-Fi 四设备持续 DMA 的运行验证。
- 未启动 USB trace 镜像，未取得 mux、lockdownd 和 socket 的逐会话记录。
- USB 最终根因仍未确定，当前没有可依据的功能性 USB 修复补丁。
- `usb-lockdown-socket-trace.patch` 仅用于隔离停点，不能作为 USB 超时已经修复的证据。

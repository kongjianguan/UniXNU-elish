# REL-BANGDREAM-120 真机验收

2026-12-12 至 2026-12-13，时间采用测试主机的 UTC+08:00。设备为 Xiaomi Pad 5 Pro `elish`，序列号 `551038f4`，系统为 iPadOS 17.7.11（21H461）。`p2-v11`、`bd12` 和 `bd13` 均使用带看门狗的 `-debug-hil.img` 临时启动，保留原启动分区。节点状态为 **BLOCKED**。

## bd24 关闭逐次读回后的显示验证

[首次启动](bd24-direct/telemetry.log)在 GPU 服务注册后中断，未记录到崩溃位置，[01:11:23](bd24-direct/boot.log) 回到 fastboot。bd21、bd24 在有无 `bd=1` 的情况下均曾提前中断。原始串口分别位于 `.local/p2-work/bd24-direct/console.log` 和 `.local/p2-work/bd24-repeat/console.log`。

[复测镜像](bd24-repeat/inputs.json)使用与 bd23 相同的内核、启动参数、音频 HAL 和 Vulkan 库。前端从 Run 45 记录对应的源码构建，只应用[可显示颜色纹理的保存修正](../../../scripts/wsl/patches/elish-metal-drawable-store.patch)。修正限定于 BanGDream 的 drawable，要求原始保存方式为 Unknown、没有 resolve 纹理且存储模式允许保留内容。未改变深度和模板附件。该处理只覆盖当前应用的显示路径，完整的延迟指定保存方式接口仍需实现。

[角色动画](bd24-repeat/intro-land.png)、[标题画面](bd24-repeat/title-land.png)和[点击开始](bd24-repeat/tap.log)后的[更新维护公告](bd24-repeat/maintenance-land.png)均可见。原始截图在 `.local/p2-work/bd24-repeat/game-011314/` 和 `bd24-repeat/`，横屏截图仅旋转方向。标题与按钮文字仍有色块。账号登录和游玩未通过。

[统一日志](bd24-repeat/timeline.json)对 157 条目标事件逐条匹配，包含 1 条设备打开成功记录、88 条 Unity 日志、45 条 HTTP 摘要和 23 条 SQLite 事件。没有命令缓冲区读回事件。第 47.666 秒出现 HTTP 426，响应 721 字节，耗时 186 毫秒。之前有四次主数据报错，之后约 23 至 90 毫秒内另有六次。未发现已识别的 CoreAudio 错误。[采集清单](bd24-repeat/capture.jsonl)记录读取期间各文件大小未变化，覆盖游戏运行中采集的日志，不覆盖整个 300 秒窗口。原始文件在 `.local/p2-work/bd24-repeat/diagnostics/`。

[测量结果](bd24-repeat/results.json)中 PID 261 持续 300.396988 秒。全局显示完成 4,341 次，14.4509 FPS，平均间隔 68,973 微秒，完成间隔 p99 为 125,377 微秒。第 30 至 40 秒的标题画面期间，[bd24](bd24-repeat/segments.json) 记录 126 次显示完成，125 次等待超过 50 毫秒，平均等待 54,404 微秒。[bd23 同期](bd23-direct/segments.json)有 155 次完成，平均等待 54,228 微秒。[录像](bd24-repeat/launch.mp4)包含 159 张截图，其中 21 张全黑，后段还出现屏幕旋转和游戏菜单。[触控记录](bd24-repeat/touch.log)中 IRQ 计数增长至 380。测试场景有差异，两次速率差不能直接归因于读回开销。窗口内 297 条输出计数均增长，迟到计数为零，峰值为 24,306/24,306。[音频输入自检](bd24-repeat/audio.log)通过。

[串口](bd24-repeat/telemetry.log)的第 10、2,679 次请求为清屏。第 2,679 次的上一间隔约 37 毫秒，未触发超过 50 毫秒才记录的长间隔日志。随后记录从 blank 到 direct，开始时间 307,208,225 微秒，对应清屏完成后 25 微秒。第 2,657 至 2,688 次累计完成之间，direct 增加 30 次，blank 增加 1 次，仅该请求三个阶段均为零。[4,339 次有效等待](bd24-repeat/timing.json)中有 4,261 次超过 50 毫秒。第 420 秒最后一条显示记录截断，[完整检查](bd24-repeat/gpu.json)在第 13,391 行报告错误，退出 2。此前记录的 GPU 故障、重启、SMMU 故障和 VM 失败均为零。窗口结束标记完整。[启动记录](bd24-repeat/boot.log)确认 01:19:38 返回 fastboot，已核实产品 elish、序列号 551038f4 和 USB 18d1:d00d。

## bd23 标题画面与版本检查

[启动动画](bd23-direct/intro.png)之后出现[标题画面](bd23-direct/title-land.png)。01:04:47 [点击 TAP TO START](bd23-direct/tap.log)，随后出现[更新维护公告](bd23-direct/maintenance-land.png)。公告要求到应用商店更新。公告正文可读，标题、按钮和标题画面上部分文字显示为色块。未进入账号登录界面。原始截图见 `.local/p2-work/bd23-direct/game-010405/`、`bd23-direct/title.png` 和 `bd23-direct/maintenance.png`，横屏图仅旋转方向。

[设备 Info.plist](bd23-direct/installed.json)记录 `com.bilibili.star` 版本 9.4.3，构建号 22。[中国区 App Store 查询](bd23-direct/appstore.json)显示同一标识符的应用版本为 10.1.3，最低系统版本为 13.0，发布时间为 2026 年 9 月 29 日 10:00:27（UTC+08:00）。查询使用 `itunes.apple.com/lookup`，参数为 `country=cn` 和 `bundleId=com.bilibili.star`。工作区与下载目录中可核实的客户端均为 9.4.3。

[统一日志](bd23-direct/timeline.json)按设备时间记录，PID 255 有 304 条匹配事件，其中 88 条 Unity 消息、45 条网络摘要、23 条 SQLite 事件、1 条 Metal 设备状态和 147 条渲染诊断。开始时有 44 条 HTTP 200 和四次主数据错误。01:04:46.505795 记录一次 HTTP 426，响应 721 字节，耗时 156 毫秒，随后约 51 至 111 毫秒内有六次主数据错误。设备与主机时间有偏差。由本次时间基准 625/12 换算，426 发生在窗口开始后约 43.43 秒，与点击时间相符。摘要未包含响应正文或具体 URL，无法逐项判定主数据错误的来源。前四次错误也出现在能够绘制标题画面的进程内。

[bd23 的 300 秒测量](bd23-direct/results.json)持续 300.286635 秒，PID 保持为 255。全局显示完成 4,592 次，15.2921 FPS，平均间隔 65,249 微秒，完成间隔 p99 为 75,338 微秒。窗口内既有动画，也有静止公告，不能作为游玩帧率。[录像](bd23-direct/launch.mp4)包含 165 张低频截图，其中 20 张全黑。[GPU 检查](bd23-direct/gpu.json)通过，故障、重启、SMMU 故障、VM 失败均为 0。[启动日志](bd23-direct/boot.log)确认 01:10:29 回到 fastboot，已核对 `elish`、`551038f4` 和 USB `18d1:d00d`。原始串口为 `.local/p2-work/bd23-direct/console.log`。[Stage 1](bd23-direct/inputs.json)有 49 项阻断。

[bd18](bd18-direct/audio.log)、[bd19](bd19-direct/audio.log)、[bd22](bd22-direct/audio.log) 和 [bd23](bd23-direct/audio.log) 均记录 `verified capture periods; input ready`，且 `audiomxd` 已打开 T970Audio。内核 `T970Audio.cpp` 中 `qualifyInput()` 要求至少两段采集、存在有效信号、没有隔离或故障，分配输入环形缓冲区并设置 `T970AudioInputReady` 后才输出这条消息。该结果覆盖启动自检。bd23 窗口内 300 条输出计数均递增，送出从 209 至 29,984，返回从 205 至 29,980，迟到计数为 0，峰值为 21,360/21,360。未测得游戏录音请求或实际 BGM 听感。

## bd20 至 bd23 的 Metal 证据

[bd20](bd20-direct/inputs.json)仅更换调试服务并增加相应信任记录。FrontBoard [返回 Code 3](bd20-direct/game.log)，调试服务缺少调试启动权限，游戏没有启动。[启动日志](bd20-direct/boot.log)记录 00:43:24 回到 fastboot。bd21 使用原服务，改由插件在游戏进程中请求采样。[首次启动](bd21-direct/telemetry.log)和[复测](bd21-repeat/telemetry.log)分别在 GPU 服务注册和寄存器初始化附近中断，未捕获崩溃位置。分别于 [00:51:19](bd21-direct/boot.log) 和 [00:52:11](bd21-repeat/boot.log) 回到 fastboot。原始串口在 `.local/p2-work/{bd20-direct,bd21-direct,bd21-repeat}/console.log`。

[bd22](bd22-direct/bd22.manifest.json)与 [bd21](bd21-direct/bd21.manifest.json) 的内核和 Metal 插件相同，仅移除 `bd=1`。应用启动成功，不能据此将中断归因于这个参数。原始串口为 `.local/p2-work/bd22-direct/console.log`，截图为 `.local/p2-work/bd22-direct/game-005544/`。[测量窗口](bd22-direct/results.json)为 300.154286 秒，全局显示完成 4,588 次，15.2855 FPS，平均间隔 65,406 微秒，完成间隔 p99 为 75,158 微秒。[录像](bd22-direct/launch.mp4)有 167 个样本，其中 162 张全黑。窗口结束时累计完成 4,597 次。完整串口末尾显示接受 4,669 次，完成 4,668 次，[完整检查](bd22-direct/gpu.json)退出 2。[启动日志](bd22-direct/boot.log)记录 01:02:07 回到 fastboot。

[bd22 逐次读回](bd22-direct/passes.json)和 [bd23 逐次读回](bd23-direct/passes.json)覆盖第 256 至 259 个命令缓冲区。每个缓冲区第一阶段绘制 29 次，第二阶段绘制 1 次。每张 2048 × 1536 纹理均匀抽取 64 行，共 131,072 个像素。两组第一阶段的相机颜色纹理 f92 全部样本均有非零 RGB。深度格式 f260 未读回。

| 检查项 | bd22 | bd23 |
| --- | --- | --- |
| 第二阶段开始时颜色保存方式 | Unknown | Unknown |
| 送给运行库的显示目标保存方式 | Unknown | Store |
| 第二阶段绑定的相机纹理 | 未采样 | 四次均与第一阶段输出为同一对象 |
| 每次 CAMetalLayer f81 非零 RGB 样本 | 0 | 131,072 |
| 每次 CAMetalLayer 透明度均值 | 0 | 1 |

前端读取描述符时保存方式为 `MTLStoreActionUnknown`，未实现 `setColorStoreAction:atIndex:`。Run 43 的 `render.rs` 在编码结束时将仍未确定的颜色保存方式按 `DontCare` 处理。[bd23 的诊断补丁](../../../scripts/wsl/patches/elish-metal-surface-store.patch)要求保留游戏的共享显示目标并采样第二阶段输入。记录显示 `Hidden/Universal/CoreBlit` 绘制一个覆盖全屏的三角形，写入的 IOSurface 编号依次为 16、17、15、16。读回会增加 GPU 工作量，不能由这四个缓冲区推算游戏帧率。

[bd22 采集](bd22-direct/capture.jsonl)期间 Persist 01da 从 6,777,616 字节增长至 6,880,840 字节。[bd23 采集](bd23-direct/capture.jsonl)期间 Persist 01db 从 7,299,112 字节增长至 7,393,840 字节。两次只读取起始长度。原始日志在 `.local/p2-work/{bd22-direct,bd23-direct}/diagnostics/`。在仓库根目录执行 `python3 -B scripts/bangdream-passes.py sprints/20261212/rel-bangdream-120/bd23-direct` 可从时间线复算，替换目录名可复算 bd22。

## 早期 300 秒游戏测试

18:04:13 至 18:09:13，`com.bilibili.star` 从启动到采集结束均为 PID 262，150 次进程采样和窗口前后的独立进程查询一致。游戏进程运行时间达到要求。进入应用后持续黑屏，未看到账号登录界面。

| 检查 | 要求 | 实测 | 判定 |
| --- | --- | --- | --- |
| 系统启动与恢复 | 设备身份匹配，进入系统并回到 fastboot | 18:04:12 收到 `pong`，18:10:33 确认 `551038f4` 返回 fastboot，USB `18d1:d00d` | PASS |
| 连续运行 | 至少 300 秒 | 同一 PID，最后一次进程采样为 300.367 秒，串口窗口 300.500449 秒 | PASS |
| 显示帧率 | 至少 116 FPS | 4,355 次显示完成，14.4925 FPS | FAIL |
| 平均帧间隔 | 不超过 8,600 微秒 | 68,991 微秒 | FAIL |
| 帧间隔 p99 | 不超过 12,000 微秒 | 266,103 微秒 | FAIL |
| 登录画面 | 看见账号登录界面 | 前两张为解锁过渡，其余 148 张全部为黑屏 | FAIL |
| 三款音游 | 十指触控和 BGM 同时运行，零断音 | 设备缺少三款测试应用，未取得十指和音频的同步记录 | BLOCKED |
| 混合负载 | 连续 30 分钟零崩溃 | 当前看门狗窗口 420 秒，缺少单次连续 1,800 秒的组合负载记录 | BLOCKED |
| 前置节点 | 三个直接依赖全部完成 | P1-SLEEP-ALS 已完成，P2-ZEROCOPY-SCANOUT 和 P2-VIDEO-HWDEC 仍为 pending | BLOCKED |

[游戏进程记录](bd11-02/game.log)、[启动与恢复记录](bd11-02/boot.log)、[串口采样](bd11-02/telemetry.log)、[统计结果](bd11-02/results.json)、[截图时间及哈希](bd11-02/launch.jsonl)、[采样录像](bd11-02/launch.mp4)、[中间画面](bd11-02/launch-00075.png)、[结束画面](bd11-02/launch-00149.png)。

串口的 `[c3-window]` 起止时间分别为 98,310,679 和 398,811,128 微秒。帧率使用整个窗口的显示完成次数除以窗口时长。系统切换画面也可能计入显示次数，实际游戏有效画面帧率无法从黑屏中确认。串口配置值 `hz=120` 表示目标刷新率。

4,354 个间隔中有 4,342 个超过 50 毫秒。按最近秩计算，p99 为全部间隔从小到大排列的第 4,311 个，正好是已完整记录的长间隔中第 4,299 个。该值由 `[c3-retire-gap]` 得到。用 `[c3-swap-us]` 的 `done` 时间戳独立计算得到 266,118 微秒。最长间隔为 7,225,598 微秒。

录像按截图时间编码，时长 300.347 秒。每张截图保留采集开始时间、结束时间、最大颜色值和 SHA-256。逐帧核对的时间误差不超过 1 毫秒。显示帧率取自串口。截图之间的画面无法通过录像确认。窗口结束后两次检查崩溃目录，均未看到新的邦多利崩溃报告。

[设备应用清单](bd11-02/ls-apps.txt) 共 188 条。当前计划仅写明三款音游，按提交 `253be03` 中的测试套件核查了 Phigros、Arcaea 和 Muse Dash。设备上未发现这三款应用，当前仓库和 WSL 构建区也未找到对应的可用安装包。现有单项音频、触控和短时启动记录均未计入组合负载验收。

## 显示完成速率与 GPU 等待时间

`NativeLegacyDisplay.cpp` 的 `native_legacy_metrics_window()` 用 `name` 标记时间窗口。`legacyNoteRetired()` 统计整个显示设备的完成事件，没有进程筛选。原窗口的 `global_retires` 从 27 增至 4,382，差值 4,355 除以 300.500449 秒即为 **14.4925 FPS**。GPU 任务提交、显示完成和游戏有效画面分别计量，游戏有效帧率目前未知。

- [原始窗口](bd11-02/timing.json)：4,355 次交换中有 4,324 次等待 GPU 超过 50 毫秒，平均等待 56,867.83 微秒。
- [bd12 直接启动](bd12-direct/timing.json)：4,630 次中有 4,603 次超过 50 毫秒，平均等待 53,785.84 微秒。
- [bd13 直接启动](bd13-direct/timing.json)：4,610 条记录中有 4,609 条具备完整的阶段时间，其中 4,579 次超过 50 毫秒，平均等待 53,751.42 微秒。逐帧校验 **FAIL**。

`ready - begin` 从首次检查 `gpuWrote()` 开始，包含驱动等待和定时器重新调度。驱动第一次取得全局 GPU 提交进度时记录等待目标，直到观察到完成进度达到该目标。这个区间无法单独衡量游戏的 GPU 执行时间。三次启动的[原始窗口 GPU 计数](bd11-02/gpu.json)、[bd12 GPU 计数](bd12-direct/gpu.json)和 [bd13 GPU 计数](bd13-direct/gpu.json)均未记录 GPU 或 SMMU 故障、重启或 VM 失败。

串口在每次 300 秒窗口内记录了 100 个 GPU 进度快照。将已完成编号之后的第一笔未完成任务与提交日志关联，[bd12](bd12-direct/queue.json) 有 84 次指向 backboardd、10 次指向游戏，另有 6 次空闲。[bd13](bd13-direct/queue.json) 有 77 次指向 backboardd、18 次指向游戏、1 次指向 MapKit，另有 4 次空闲。两轮每次采样时最多有 1 笔尚未报告完成的任务。每个快照都记录了原始串口行号。进度读取可能沿用驱动上次公布的值，无法据此计算各进程的 GPU 耗时占比或推断每个显示请求等待的目标。

## 原启动顺序的两次复测

- [bd12 结果](bd12-direct/results.json)：PID 264，170 次采样，末次 300.108 秒。300.175411 秒内全局显示完成 4,630 次，15.4243 FPS，平均间隔 64,643 微秒，p99 为 75,496 微秒。游戏提交 4,617 次，`backboardd` 提交 4,636 次。全进程提交序号 15 至 9,780 连续。19:03:51 返回 fastboot。见[启动记录](bd12-direct/boot.log)、[串口](bd12-direct/telemetry.log)、[图形采样](bd12-direct/graphics.log)和[录像](bd12-direct/launch.mp4)。
- [bd13 结果](bd13-direct/results.json)：PID 261，170 次采样，末次 300.088 秒。300.147375 秒内全局显示完成 4,610 次，15.3591 FPS，平均间隔 64,935 微秒，p99 为 76,085 微秒。游戏提交 4,594 次，`backboardd` 提交 4,615 次。全进程提交序号 15 至 9,887 连续。19:26:44 返回 fastboot，复核产品 `elish`、序列号 `551038f4` 和 USB `18d1:d00d`。见[启动记录](bd13-direct/boot.log)、[串口](bd13-direct/telemetry.log)、[图形采样](bd13-direct/graphics.log)和[录像](bd13-direct/launch.mp4)。

两次复测的进程连续性 **PASS**，显示性能与账号登录画面 **FAIL**。两次分别有 166/170 张截图全黑，全部直接读取已锁存缓冲区，行跨度为 6,400 字节，读取结果与 PNG 一致。每次窗口内另有 541 组独立扫描采样，每组 160 个位置，539 组的 RGB 全零。所有采样点均不透明，两路扫描地址匹配，刷新检查无错误。黑色在 PNG 编码前的显示缓冲区中已经存在。该证据只覆盖复测的采样位置和时刻，无法回查原先 148 张截图对应的全部像素，也不能证明物理面板每次刷新时的画面。

`bd13` 在提交前抽查游戏和 `backboardd` 各自导入的 12,582,912 字节缓冲区。每个进程有 829 组读数，每组 128 个位置，全部读满，RGB 和 alpha 均为零。此处按大小选择缓冲区，没有验证两端属于同一块物理内存，也未取得 GPU 完成写入后的同步读数。无法由此判定游戏输出了完整透明帧。

`bd13` 的 `[c3-swap-us]` 编号依次为 4230、4232、4231、4233，4232 的 `begin`、`ready`、`mapped` 全为零。报告保留原始顺序，`swap_p99_us` 留空，复算脚本返回 1。独立的 `[c3-retire-gap]` 记录了全部 4,602 个超过 50 毫秒的间隔。4,609 个间隔的最近秩 p99 为第 4,563 个，取长间隔中的第 4,556 个。全局计数、均值和该 p99 均未使用异常的阶段时间。

## 游戏初始化与黑屏对照

[bd12 对照启动](bd12-control/boot.log)的[看门狗](bd12-control/watchdog.log)时限为 420 秒，18:55:20 返回 fastboot。[系统设置](bd12-control/settings.png)、[竖屏动画](bd12-control/motion.png)、[横屏动画](bd12-control/wide.png)和[返回设置](bd12-control/recovered.png)均有非黑内容。26 组原始截图响应和 PNG 的 SHA-256 均与[控制记录](bd12-control/control.jsonl)和[冷启动记录](bd12-control/cold.jsonl)一致。

[PID 270](unity/pid-270.log) 和 [PID 495](unity/pid-495.log) 创建设备时均返回 `DeviceRefused`、`VkResultCode(-2)`，Unity 报告 `Null Device`。两个不截图的独立窗口分别持续 15.018033 秒和 15.018239 秒，显示完成数均为零。[串口](bd12-control/telemetry.log)未见这两个 PID 的提交记录。切换为空白显示后，`pitch=0` 代表读取 GOP，不能据此推断游戏缓冲区内容。见[进程采样](bd12-control/control-samples.log)、[返回设置](bd12-control/return.log)和[冷启动日志](bd12-control/cold.log)。

切回设置后出现 [PID 270 崩溃](bd12-control/pid-270.json)和 [PID 495 崩溃](bd12-control/pid-495.json)。两次均为主线程 `EXC_BAD_ACCESS`、`SIGSEGV`，`UnityFramework` 首帧偏移均为 10,370,280。历史 PID 255 的首帧偏移为 2,562,344。两次切换时的崩溃无法解释连续 300 秒存活的黑屏。

[PID 406](unity/pid-406.log) 和 [PID 262](unity/pid-262.log) 均成功打开 Metal 设备，Unity 初始化 `Turnip Adreno (TM) 650`。四个进程均记录了 `TitleController:GameStart()` 和四次 `master data load error.`，涉及标题界面的文案加载。原 IPA 和本次上传的安装包中，Unity `Data` 目录下 [71 个文件的路径与 SHA-256](prior/data.json) 全部一致。设备上的运行时数据和网络下载内容尚未核验，主数据错误与黑屏之间的因果关系未确定。

## 安装与启动复查

- PASS。`p2-v11` 首次测试在 14:19:00 收到 `pong`，成功打开系统设置，14:25:23 回到 fastboot。见[启动日志](prior/p2-v11.hil.log)、[看门狗读数](prior/watchdog.log)和[设置截图](prior/settings.png)。这次启动没有运行游戏。
- PASS。`bd11-01` 在 17:54:48 启动，原设备应用清单没有注册邦多利。上传 125,962,860 字节，解包 580 个文件和 28 个目录，共 507,840,259 字节。游戏可执行文件读回哈希匹配，17:57:33 启动 PID 406。18:02:41 返回 fastboot。重启后 `bd11-02` 再次核对了注册路径和可执行文件。见[安装及启动记录](bd11-01/game.log)和[恢复记录](bd11-01/boot.log)。
- FAIL。首次启动出现系统通知权限请求，选择不允许。接下来的 65.451426 秒有 955 次显示完成，约 14.591 FPS，17 张连续截图全黑，PID 406 仍在运行。该短窗口独立保存。见[首次启动录像](bd11-01/launch.mp4)、[游戏画面录像](bd11-01/gameplay.mp4)、[进程记录](bd11-01/gameplay.log)、[串口采样](bd11-01/telemetry.log)和[统计结果](bd11-01/results.json)。
- PASS。历史安装验收提交 `f06d5f6` 已在本地 `main`，见 `sprints/20261212/p1-app-install/install_tcp_fallback.log` 和 `sprints/20261212/p1-v3-probe/ps_bangdream.txt`。
- FAIL。历史 `p1-v3-probe` 的 `bangdream_launch.png` 全黑，`klog_audio.txt` 第 40 行记录 PID 255 退出。取回的[崩溃报告摘录](prior/pid-255.json)显示 05:36:46 在 `UnityFramework` 出现 `EXC_BAD_ACCESS`。该记录只属于 PID 255。更早的[33 秒统计](prior/metrics.json)仅有 35 次显示完成，另有[历史全黑画面](prior/r03-10-bangdream.png)。

## 门禁与提交

| 检查 | 判定 | 证据 |
| --- | --- | --- |
| 历史镜像检查 | PASS | [44 项检查](prior/overnight-gate.json)仅对应清单中列出的旧镜像 |
| 当前候选镜像身份 | PASS | Mac 和 WSL 的 SHA-256 一致，199,303,168 字节，两个整合补丁在实际构建树通过反向应用检查 |
| 发布清单 | FAIL | [原始校验结果](prior/p2-v11-invariants.json)有 5 项阻断。启动参数缺少调试镜像定义，常规镜像缺少 USB 日志设置。两份启动服务补丁哈希不匹配，完整清单仅通过 89/91 |
| `tier_2` 发布预检 | FAIL | [原工作区](prior/tier2.json)有未提交内容。[干净提交 5c1fef5](prior/tier2-main.json)缺少对应的 Stage 1 报告和构建来源证明 |
| 诊断镜像发布预检 | FAIL | 在干净提交 `9ccd306` 检查 [bd12](prior/tier2-bd12.json) 和 [bd13](prior/tier2-bd13.json)，均缺 Stage 1 报告及构建来源证明。[仓库门禁复查](prior/bd13-gates.log)仍有一项错误 |
| 工作区与设备状态检查 | PASS | [磁盘预留](bd14/disk.json)满足要求，恢复基线后[状态检查](bd14/recovery/status.log)通过 |
| 计划文件一致性 | PASS | `scripts/validate-dag.py` 校验 12 个节点及对应 Markdown，当前节点状态为 `blocked` |
| 仓库门禁测试 | PASS | [41 项测试](bd14/recovery/gates.log)全部通过。旧节点在 `253be03` 计划中核对，当前计划核对发布依赖、三个完整窗口和截短窗口的拒绝行为 |
| 发布 | BLOCKED | `REL-BANGDREAM-120` 的交付物为录像、统计和压测报告。未发布镜像，未写入设备启动分区 |

`elish-bluetooth-launchd.patch` 在构建树中使用传感器配置，发布清单记录的哈希与干净的 `wt-b2-persist` 基线一致。`elish-launchd-policy.patch` 在实际构建树根据 `t970-sensors` 选择是否启用 `locationd`，与清单对应的基线有差异。校验使用构建树里的实际文件，保留原始发布规则。

`3b9d5b6`、`9ccd306` 和 `a6bd963` 记录显示采样、进程提交、日志核对及逐帧校验。两次直接启动属于诊断采集，`tier_2` 预检未通过，未取得发布放行。原始串口的 GPU 检查使用 `scripts/elish-run-metrics.py --budget gpu_faults=0`，三个 300 秒样本的退出码均为 0。

`39d285a` 记录测试镜像构建输入，`5c1fef5` 记录真机启动、游戏采集和统计脚本，`21a0008` 记录进程连续性和录像时间校验。这三个提交都在本地 `main`。复核时 `git ls-remote origin refs/heads/main` 返回 `511dae2bff08e256410c3b0c651d9e74314a5e00`。本次没有推送远端。

## bd14 构建与离线复核

12 月 12 日 22:00，提交 `20cdbbe` 对应的 [bd14 镜像](bd14/bd14.manifest.json)在 Mac 和 WSL 两端的 SHA-256 均为 `a2da11b433def82ba48a7fd0ad7223563e7426c65265f2ecac29f2991dabec56`。打包读回保留 111 个固件模块和 420 秒看门狗。该镜像未启动，设备仍为 `551038f4 fastboot`。

显示计时按请求匹配阶段，在锁内取得完整记录。显示驱动记录等待目标，GPU 驱动在所有已提交任务均已完成时采样导入缓冲区并计算内存布局摘要。摘要相同只能作为共享关系的线索。此前日志不含这些字段，无法确认实际等待对象或游戏内容帧率。

对 [bd12](bd12-direct/results.json) 和 [bd13](bd13-direct/results.json) 复算，超过 50 毫秒的等待分别有 4,603 次、4,579 次，其中 3,024 次、3,284 次在等待期间至少出现一次游戏提交入口调用。入口时间早于实际提交完成时间，不能据此计算 GPU 执行时长。三轮 300 秒的 `telemetry.log` 均保留原始 `[c3-boot]` 行。使用 `scripts/elish-run-metrics.py` 指定起止毫秒并设置 `--budget gpu_faults=0` 返回 0，分别将结束时间提前 1 微秒均返回 2。bd13 的逐帧检查仍返回 1。

[Stage 1](bd14/stage1-summary.json) 对照 WSL 构建树配方报告 51 项阻断。补丁和构建凭据 5 项、镜像与存储 9 项、启动参数 16 项、系统覆盖文件和 Jetsam 21 项。使用 21H461 原始缓存核对 11 处修补，全部通过。原始报告位于 `.local/p2-work/bd14-analysis/report.json` 和 WSL `build/hil-pack/bd14-audit/report.json`，SHA-256 为 `c8b300fb752401b1be7d349da7e10167cc7271566791e5e3959c965e16effe20`。

[与 Run 45 比对](bd14/run45-comparison.json)的 89 项中有 78 项一致，包括 Metal、Vulkan 和 GPU 构建信息。另有 11 项变化及 13 份新增 Venus 固件。WSL 配方要求 Metal 含有 `BoPublish`，[Run 44 配方](../../20261130/hil-run44-os-stability-perf/evidence/release-recipe.toml)明确禁止该标记。历史报告不能用于本次放行。

[全部补丁检查](bd14/bd14-invariants.json)通过 89/91 项。使用 [检查脚本](bd14/check-bd14.py) 读取全部输入和当前 Stage 1 报告。[原工作区](bd14/tier2.json)存在未跟踪文件，[干净提交](bd14/tier2-clean.json)缺少可证明实际补丁顺序的构建凭据。受保护基线的差异保存在 WSL `build/hil-pack/baseline-c581af2.patch`，SHA-256 为 `54dadcf2f8f4600ace7e19ef6c03d7679a6ddcdde1f3c1771b433ca3a34f5383`。构建前后摘要相同。

## 工作树与编译输入核验

12 月 12 日 22:14，经授权将四处修改完整保存在 WSL `build/hil-pack/source-c581af2/edited/`，再用独立文件逐个替换基线中的对应文件。基线提交为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。音频源码和蓝牙补丁的硬链接已分离。四个构建文件的哈希均未改变，`UniXNU` 的差异摘要仍与门禁匹配。

构建前从干净基线复制文件、按顺序应用受控补丁并逐字节比较。[六份文件的摘要](bd14/recovery/sources.sha256)覆盖四个原始文件、传感器策略及内存补丁。

[bd14 的 XNU 输入](bd14/recovery/bd14.xnu.json)核对了镜像、打包内核、编译输出、XNU 提交、构建记录和全部 79 个 XNU 补丁。与清单共有的 77 个补丁顺序一致，其中两份 launchd 补丁哈希不同。其余两项为早期看门狗及内存补丁。发布清单另有 5 个组件补丁在 XNU 列表以外。该记录只覆盖 XNU，完整镜像的构建凭据仍缺失。

## bd15 和 bd16 的构建复核

12 月 12 日 22:48，`bd16` 完成构建和读回。启动参数为 1,000 字节，保留 420 秒看门狗、120 Hz 配置及 111 个 UEFI 模块。显示请求在确认可以释放时记录完成时间，取消事件单独记录。两份候选均未启动，新增记录尚无真机样本。

[bd16 的源码清单](bd16/bd16.source.sha256)来自 `c581af2`、该工作树中三个构建输入、P1、Venus、显示和看门狗补丁。独立目录重建了 326 个文件，与实际设备源码逐字节一致。编译前后清单相同。[编译记录](bd16/bd16.xnu.json)核对 79 个 XNU 补丁、显示编译报告中的 19 个源码输入、5 个目标文件和一个静态库。显示编译器读取的参考内核为 bd15，最终内核由 bd16 构建产生。

[bd15 检查](bd16/bd15-inputs.json)与 [bd16 检查](bd16/inputs.json)均保留 Stage 1 的 50 项阻断，涉及 15 项启动参数、21 项覆盖文件及 Jetsam、9 项二进制与存储检查、5 项补丁与构建来源检查。[仓库检查](bd16/bd16-invariants.json)核实 89/91 个清单补丁。受控的源码重建记录只证明列出的输入与产物，缺少覆盖所有组件的构建凭据。设备和工作树的[状态检查](bd16/status.log)通过。

两次检查均从 EDB25 历史构建记录核对了 P2 基线的设备树、GPU 附加包、信任缓存及数据镜像。P2 基线中的 81 个附加文件内容和权限保留，新增 13 份 Venus 固件。原有信任模块保持不变，增加一个 MediaProbe 签名摘要。原始报告在 Mac `.local/images/{bd15,bd16}/report.json` 和 WSL `build/hil-pack/{bd15,bd16}-audit/report.json`，双端哈希一致。

## bd17 音频输出

[系统日志逐条核对](bd17/timeline-audio.json)覆盖 1,000 条游戏事件，包含 680 条 Unity 日志、208 条网络摘要、101 条 SQLite 日志和 11 条音频错误。四个进程共 10 次 `AUIOClient_StartIO failed`，返回 1852797029（0x6e6f7065）。PID 406 另有一次 IOThread 退出。SQLite 记录涉及关闭连接时仍有未结束的语句，无法据此确定游戏主数据所在的数据库。

[音频插件反汇编](bd17/hal-mapping.log)显示，P2 基线中 T970Audio 的输出映射必须大于 0x4776f 字节。实际内核按 65,536 帧、双声道、每个采样 2 字节分配 262,144 字节，相差 30,576 字节。这两套接口的版本字段都是 4。插件的长度检查发生在读取版本字段之前。

[通过播放验证的 P1 串口](../p1-v7-probe/console.log)记录了 810 次送出、806 次返回、out_late=0 和 peak=4244/4244。对应镜像中音频插件要求的最小长度为 262,144 字节。Mac 使用相同的 [HAL 源码补丁](../../../scripts/wsl/patches/elish-audio-hal.patch)和内核头文件重新编译后，输出与 P1 镜像中的插件逐字节相同。构建入口验证镜像、插件、权限和签名，核对其余 80 个附加文件以及原有的所有信任模块。

[构建清单](bd17/bd17.manifest.json)与[源码清单](bd17/bd17.source.sha256)覆盖 328 个受控文件。镜像 SHA-256 为 5121db89519986f84f7cb89f1dac3985a7e2a0b8d7a4373c5d997482e4e80d52。实际 Stage 1 报告位于 `.local/images/bd17/report.json`，与 WSL 的 `build/hil-pack/bd17-audit/report.json` 相同。[整镜像检查](bd17/inputs.json)仍有 50 项阻断，[补丁检查](bd17/bd17-invariants.json)通过 89/91。

## 12 月 13 日临时启动

[bd17 首次启动](bd17-direct/boot.log)和[复测](bd17-repeat/boot.log)分别在 00:08:48、00:10:23 回到 fastboot。两次串口均确认看门狗已启用。第一次最后记录到 [GPU 服务注册](bd17-direct/telemetry.log)，第二次记录到[内核自检提交 6](bd17-repeat/telemetry.log)。两次都没有捕获崩溃位置，也没有进入游戏。原始串口保存在 `.local/p2-work/bd17-direct/console.log` 和 `.local/p2-work/bd17-repeat/console.log`。

[bd18 清单](bd18-direct/bd18.manifest.json)复用 bd17 内核，启动参数仅移除 `bd=1`。除启动配置外，所有载荷摘要、加载器和音频插件均相同。[Stage 1 检查](bd18-direct/inputs.json)仍有 49 项阻断。GPU 自检通过 36 项，两个回读结果均为 4。00:20:33 [恢复 fastboot](bd18-direct/boot.log)，核对产品 elish、序列号 551038f4 和 USB 18d1:d00d。

[bd18 实测](bd18-direct/results.json)中 PID 259 连续运行 300.167223 秒。全局显示完成 4,588 次，速率 15.2848 FPS，平均间隔 65,412 微秒，完成间隔 p99 为 75,170 微秒。[逐帧记录](bd18-direct/timing.json)中等待阶段平均 54,157.19 微秒，4,565 次超过 50 毫秒。[GPU 记录](bd18-direct/gpu.json)未见故障、重启、SMMU 故障或 VM 失败。[录像](bd18-direct/launch.mp4)的 165 个样本中，前 5 张为启动过渡，后 160 张全黑。未见登录界面，无法计算游戏内容帧率。

[原始音频计数](bd18-direct/telemetry.log)在窗口内出现 300 次，送出从 5 增长到 29,910，返回从 1 增长到 29,906，每次均有增长，out_late 始终为 0，峰值为 21,548/21,548。计数来自系统音频输出，不能确认实际播放曲目及听感。

[系统日志](bd18-direct/timeline.json)覆盖 PID 259 的 00:14:10.090521 至 00:16:29.394239，匹配 60 条 Unity 消息、44 条 HTTP 200 摘要、23 条 SQLite 事件和 1 条 Metal 设备状态。没有匹配到 StartIO 或 IOThread 错误。Metal 和 GameStart 均有记录，未出现 Null Device 或着色器错误。主数据加载错误仍有四次。[采集记录](bd18-direct/capture.jsonl)保留读取前后的字节数。Persist 的 01d7 文件在读取时仍在增长，归档仅包含开始读取时的 7,953,832 字节。原始串口和截图位于 `.local/p2-work/bd18-direct/console.log`、`.local/p2-work/bd18-direct/game-001409/`，系统日志在 `.local/p2-work/bd18-late/diagnostics/`。

## bd19 游戏提交和显示等待

[受控源码](bd19-direct/bd19.source.sha256)与 bd17 比较，328 个文件中仅 NativeAdrenoPublish.cpp 的摘要变化。提交 `e8efda1` 只在用户进程开启提交采样，内核自检仍执行两次。[镜像清单](bd19-direct/bd19.manifest.json)保留 `bd=1`。[Stage 1](bd19-direct/inputs.json)与 bd17 的 50 项阻断相同。[启动记录](bd19-direct/boot.log)确认 00:28:44 回到 fastboot，产品 elish、序列号 551038f4、USB 18d1:d00d 均已核对。

[实测](bd19-direct/results.json)中 PID 266 连续运行 300.331264 秒。全局显示完成 4,489 次，14.9468 FPS，平均间隔 66,684 微秒，完成间隔 p99 为 99,559 微秒。[录像](bd19-direct/launch.mp4)有 163 张截图，最后 159 张全黑。542 次扫描采样中 541 次 RGB 全零，各次均读到 160 个不透明像素。未见账号登录界面。原始文件在 `.local/p2-work/bd19-direct/console.log` 和 `.local/p2-work/bd19-direct/game-002221/`。

[显示日志](bd19-direct/telemetry.log)显示第 9 次请求在相邻的两条记录之间主动清屏，路径由 direct 切换到 blank，随后恢复 direct。驱动清屏时直接填充黑色，未经过 GPU 等待和映射阶段。全局帧统计保留这次完成。[其余 4,488 次等待](bd19-direct/timing.json)平均为 54,192.42 微秒。每个请求的目标编号都对应 backboardd 提交。其中 4,401 次超过 50 毫秒，4,051 次紧接着的下一笔提交来自游戏，3,888 次与该游戏提交调用重叠至少 50 毫秒。游戏提交调用耗时中位数 51,991 微秒。调用耗时和显示等待有重叠，不能相加或直接换算为 GPU 执行时间。

[提交与采样日志](bd19-direct/graphics.log)中，游戏和 backboardd 在驱动报告全部提交完成后分别读到 97 和 196 组样本，三种内存布局摘要相同，每组 128 个位置 RGB 与 alpha 均为零。当前读数无法确认渲染目标、像素布局和缓存可见性。[完整串口检查](bd19-direct/gpu.json)退出 2，420 秒时 USB 断开，最后一条显示记录不完整。此前的 GPU、SMMU、重启和 VM 故障计数均为零。300 秒窗口的结束标记在截断前已完整记录。

窗口内 300 条音频记录显示送出从 5 增长至 29,857，返回从 1 增长至 29,853，out_late 始终为 0，峰值为 24,474/24,474。[系统日志](bd19-direct/timeline.json)覆盖 00:22:22.476607 至 00:24:54.048957，PID 266 的 128 条目标事件均匹配。Metal 初始化成功，44 条网络摘要均为 HTTP 200，记录到四次主数据错误，未发现两种已识别的 CoreAudio 错误。[原始文件清单](bd19-direct/capture.jsonl)对应 `.local/p2-work/bd19-direct/diagnostics/`。

离线复算使用以下命令。系统日志采集程序 `scripts/bangdream-diagnostics.py` 需在游戏进程运行期间使用，保存文件前后均读取源文件大小。

~~~sh
for name in bd18-late bd19-direct bd22-direct bd23-direct bd24-repeat; do
    d=.local/p2-work/$name
    python3 -B scripts/bangdream-archive.py "$d"
    python3 -B scripts/bangdream-network.py "$d/pid.jsonl" "$d/boot.logarchive" .local/elish-display/venus-hwdec/apple-evidence/dsc-21H461/dyld_shared_cache_arm64 --decoder .local/p2-work/logdecode/target/debug/bangdream-trace
done
for name in bd18-direct bd19-direct bd22-direct bd23-direct bd24-repeat; do
    python3 -B scripts/bangdream-report.py .local/p2-work/$name .local/p2-work/replayed
done
~~~

## 内核与构建来源

[上游输入核验](bd17/inputs.json)逐项核对 EDB25 的六个组件、25 个输入和各组件记录的脚本与补丁顺序。其中 18 份输入直接读取历史脚本与补丁，另有基线镜像、内核和五份打包文件。EDB25 内核另从 WSL 受保护目录只读计算摘要。P2 的完整启动配置可由 EDB25 的配置和清单中的七个新增参数复现。历史凭据仅覆盖相应的上游组件。

[内核反汇编对照](bd17/comparison.json)使用 Stage 1 同一套函数检查逻辑复核十个函数。目标内核和 P2 基线的指纹取自同一次预检，另行重新计算了目标、EDB25 和两个历史内核的指纹。十个函数中有两个与当前配方相同。与 EDB25 相同的三个函数负责清理 GPU 缓存、限制导入内存的范围和保护 UFS 分区首尾。

与 EDB25 比较，挂载函数的 105 条指令仅有两条不同，两个地址都指向 `bindfs`。UFS 打开函数两边均为 273 条指令，操作码名称、调用顺序和能解析到的 17 个直接字符串引用相同。其余数据地址尚未逐一核对。挂载准备函数增加了 Venus 初始化调用。GPU 提交、launchd 初始化及 Wi-Fi 的指令序列存在差异。所有检查仍保留原始判定。

在 WSL 构建根目录执行 `.venv312/bin/python -B build/hil-pack/bd17-audit/compare-elish-kernels.py . build/hil-pack/bd17-audit/report.json` 可复算。检查程序在读取反汇编前验证当前内核和配方是否对应这份报告。

## Metal 文件与签名

[bd17 的 Metal 核验](bd17/inputs.json)使用 EDB25 输入中的归档附加包。逐项比较五个文件的内容摘要、大小与权限，均与 bd17 和 Run 45 的预检记录相同。按 Run 45 记录的校验工具摘要核实代码，再检查 18 项二进制标记、资源签名、Info.plist、Vulkan 和 GPU 构建信息。得到的 CDHash 为 `a01a81436f6833099265fac76b732081eda8c89b`，与两个镜像的记录相同。

Run 45 的预检要求 `BoPublish` 不出现，当前构建目录的检查工具要求它存在。两份检查的要求相互冲突。复核只证明这五个文件的身份和签名，整镜像仍以当前 Stage 1 的原始结果为准。

## 游戏网络记录

[逐条核验结果](unity/timeline.json)覆盖 680 条 Unity 动态日志、208 条 CFNetwork 摘要、101 条 SQLite 日志、11 条音频错误和 4 条 Metal 设备状态。使用 macos-unifiedlogs 解析原始 tracev3，将每条记录的启动 UUID、PID、线程和 machTimestamp 与系统日志索引匹配。1,004 条记录均唯一匹配。根据 21H461 的 dyld 缓存核对四种摘要格式中的 response_status 位置。原始记录在 `.local/p2-work/bd12/boot.logarchive/`，索引在 `.local/p2-work/bd12/diagnostics/pid.jsonl`，未覆盖 bd12-direct 和 bd13-direct。

| PID | Unity 设备 | 着色器报错 | 主数据报错 | 首次主数据报错前已记录的 HTTP 200 | 全部 HTTP 200 | HTTP 502 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 262 | Metal | 0 | 4 | 4 | 45 | 0 |
| 270 | Null Device | 66 | 4 | 5 | 47 | 0 |
| 406 | Metal | 0 | 4 | 22 | 66 | 1 |
| 495 | Null Device | 66 | 4 | 4 | 49 | 0 |

PID 406 的最后一次主数据报错发生于 17:58:45.045937。唯一一条 502 摘要记录于 18:00:05.698626，事务耗时 267 毫秒，响应 569 字节。它晚于该进程的四次主数据错误，无法解释已经发生的错误。HTTP 200 无法确认具体文件及业务内容。着色器报错集中在两个 Null Device 进程中，未在正常创建 Metal 设备的两次启动中观察到。

[独立核对记录](bd16/network.json)按秒、线程和程序计数器分为 148 组，208 条摘要均包含 `task success`。原始 `log raw-dump` 退出码为 1。

```sh
export TMPDIR="$PWD/.local/p2-work/logdecode" CARGO_TARGET_DIR="$PWD/.local/p2-work/logdecode/target"
mkdir -p "$TMPDIR"
cargo build --locked --manifest-path scripts/bangdream-trace/Cargo.toml
python3 -B scripts/bangdream-network.py .local/p2-work/bd12/diagnostics/pid.jsonl .local/p2-work/bd12/boot.logarchive .local/elish-display/venus-hwdec/apple-evidence/dsc-21H461/dyld_shared_cache_arm64 --decoder .local/p2-work/logdecode/target/debug/bangdream-trace
python3 -B scripts/bangdream-network.py .local/p2-work/bd12/diagnostics/pid.jsonl .local/p2-work/bd12/boot.logarchive .local/elish-display/venus-hwdec/apple-evidence/dsc-21H461/dyld_shared_cache_arm64
python3 -B scripts/bangdream-inputs.py .local/images/bd17
```

第二条命令在 Stage 1 存在阻断时退出 1。

## 原始输入与复查

原始串口路径为 `.local/p2-work/p2-v11/console.log`、`.local/p2-work/bd11-01/console.log`、`.local/p2-work/bd11-02/console.log`。原始截图分别位于 `.local/p2-work/bd11-01/game-175733/`、`.local/p2-work/bd11-01/gameplay/` 和 `.local/p2-work/bd11-02/game-180413/`。入库的 `telemetry.log` 保留看门狗、显示、故障、游戏进程和逐帧记录。两轮的完整串口文件哈希见各自的 `results.json`。

| 文件 | SHA-256 |
| --- | --- |
| `p2-v11-debug-hil.img` | `ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42` |
| `kernel.macho` | `6829dc37b7ee200cb489699ceef7084d45db9e7f9ec65c22d3c4000f0b7f9769` |
| `.local/dag-bangdream/staging/bangdream-bundle.tar.gz` | `0b22cb0dc5e8419a501039cac71b9c84661374e4b05bc9b519978c4894e85a9d` |
| `BanGDream.app/BanGDream` | `d1017c4f7a88dbf64a7f0915d27536141c9f3d9fb6fc232e8efde59bb65d6b0b` |
| `.local/p2-work/bd11-01/BanGDream-2026-12-12-053646.ips` | `7346e98eefbb75513ba8b19321140aeab854a0587d8e8afe51bc13bc0bd89430` |

新增原始串口位于 `.local/p2-work/{bd12,bd12-direct,bd13-direct}/console.log`。截图位于 `.local/p2-work/bd12/{control,cold}/`、`.local/p2-work/bd12-direct/game-185727/` 和 `.local/p2-work/bd13-direct/game-192023/`。控制组的[原始文件摘要](bd12-control/sha256.txt)包括串口、崩溃报告、tracev3 和 timesync。复测的镜像和串口摘要见各自的 `results.json`。

离线使用 `.local/p2-work/bd12/boot.logarchive`，其中 `Info.plist` 为本地归档元数据。系统工具 `log raw-dump --hexdump` 输出到 `Chunks` 行后返回 1，存在映像格式字符串缺失。仅提取可核对的动态消息。`scripts/bangdream-unity-log.sh` 的输入依次为原始十六进制输出、`log show --info --debug --style ndjson` 的四个 PID 索引和输出目录。按应用 UUID、启动 UUID、PID、Unity 加载地址及发送位置核对 `0x11978` 的消息数，分别为 60、60、280、280，共 680 条。入库文件仅摘录设备状态和标题初始化相关行。该归档没有覆盖两次直接启动复测。

在仓库根目录以原始输入复算。`bd13-direct` 会生成结果并以退出码 1 报告逐帧校验失败。

```bash
python3 scripts/bangdream-report.py .local/p2-work/bd11-01 .local/p2-work/replayed
python3 scripts/bangdream-report.py .local/p2-work/bd11-02 .local/p2-work/replayed
python3 scripts/bangdream-report.py .local/p2-work/bd12-direct .local/p2-work/replayed
python3 scripts/bangdream-data.py "$HOME/Downloads/BanG Dream!-9.4.3.ipa" .local/dag-bangdream/staging/bangdream-bundle.tar.gz
python3 scripts/elish-run-metrics.py .local/p2-work/bd13-direct/console.log --budget gpu_faults=0
python3 scripts/validate-dag.py
python3 scripts/bangdream-report.py .local/p2-work/bd13-direct .local/p2-work/replayed
```

发布清单复查使用 WSL 构建区内 `wifi-ajfix/wt/release-recipe.toml`。将 [verify_inventory.py](prior/verify_inventory.py) 与本仓库的 `scripts/verify-release-invariants.py` 放在同一检查目录，在 WSL 构建区根目录使用 `.venv312/bin/python` 执行 `verify_inventory.py`。显式路径按清单读取，上游补丁来自 `patches/xnu/upstream/`。

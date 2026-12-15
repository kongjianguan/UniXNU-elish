# Scene 性能监测设计与 iPad 交互核查

25 项核查对应 `gfx-scene47` 构建源码。`scripts/elish-performance-app/` 下 44 份输入的 SHA-256 见 `gfx-scene47.manifest.json` 的 `inputs`。`report.json` 的目标镜像摘要与清单一致，295 项构建检查全部通过。下文的 iPad 文件名相对该目录，类名和方法名以点号连接。可选指标依赖设备、权限与有效样本。

真机证据见同目录 `REPORT.md` 与各版本的结果文件。实测范围以对应版本实际执行并读回的操作为准。

- `process-results.json`、`devices-results.json`、`load-results.json` 分别记录 `gfx-scene38` 的进程与趋势、`gfx-scene39` 的硬件监测、`gfx-scene40` 的触控负载与录制回看。`flow-results.json` 记录 `gfx-scene41` 的温度、I/O 与电池分组等操作。
- [session-results.json](session-results.json) 记录 `gfx-scene43` 的进程 PID 唯一性、搜索与清空、快照、滑动、新建手动录制、停止并回看、前台变化、温度悬浮窗、I/O 和电池时段定位。该次录制共 485 个样本，整机功率覆盖 99.148%，点击约 20 秒的连续时段后核对了双图游标。录制列表有文件大小降序读数，时长排序缺少逐条读回。
- [library-results.json](library-results.json) 记录 `gfx-scene44` 的录制关键词搜索、清空恢复、多选两份录制对比和触控负载历史对比。该次录制已停止，自动回看未打开。后续从列表选中分别包含 799 和 485 个样本的两份录制，已用原始数据复算对比页可见数值。负载对比 JSON 有保存画面，文件内容待核验。
- [显示记录](display-results.json)和[回看记录](replay-results.json)覆盖进程排行悬浮窗、回看副图、逐核回看、电池前台标记、排序、关键词检索与多选对比。移除操作仅核对代码。
- [负载记录](start-results.json)和[触控记录](touch-results.json)覆盖 Metal 初始化后的双线程负载、温控停止及独立的调试触点编号。
- [进程排行与线程曲线](ranking-results.json)覆盖 120 FPS 目标选择、前台变化定位、进程快照、拖动线程曲线与慢帧 CSV。[生产读取记录](readback-results.json)覆盖 9985 个历史样本、跨页选区、文件身份变化和带有排行的样本导出。

Scene 为 Android 端设计来源。布局位于 `resources/res/layout/`，菜单位于 `resources/res/menu/`，Java 文件相对 `sources/`，其中 `Activity` 开头的文件位于 `com/omarea/vtools/activities/`。每项保留代表控件的资源编号。

## 电池与录制

### 01 电池卡片与充放电入口

Scene 的 `fragment_home.xml` 使用 `home_battery`（`0x7f0a034c`）。`a/do0.java` 的 `D` 按电池状态打开统计页。`activity_power_stat.xml` 的 `more_charge` 和 `activity_charge_stat.xml` 的 `more_battery_stats` 由 `a/pe.java` 和 `a/z5.java` 的 `onClick` 连接。

iPad 点击概览的「电池 · 净功率」或「监测设置 → 电池统计」，选择全部、放电或充电。外接电源、系统充电状态和电池净流向分别显示。流向取净功率符号，缺少功率时取电流符号。实时页顶部显示当前读数，历史页显示所选时段和流向的末次读数。见 `main.m` 的 `EPDashboard.showPower`，`EPPower.m` 的 `reading`、`EPPowerController.showReading`。

### 02 双曲线与历史时段

Scene 的 `activity_charge_stat.xml` 包含 `view_speed`（`0x7f0a0645`）、`view_temperature`、`power_mode` 和 `action_history`。见 `ActivityChargeStat.java` 的 `onCreate` 和 `com/omarea/ui/charge/ChargeCurveView.java` 的 `onTouchEvent`。

iPad 上下两图默认显示净功率和温度，每图可独立选择功率、电流、电压、温度或电量。拖动任一图同步定位，读数栏显示时间、两项数值和前台分组。实时窗口可选 5 分钟、15 分钟、1 小时或 6 小时，最多保留 2400 条读数，点击「跟随最新」恢复。`Collector.mm` 的 `EPBatteryCache.refresh` 每 10 秒读取电池，超过 25 秒的旧值失效。`EPPower.m` 的 `EPPowerStream.consume` 合并连续重复读数，`EPPowerController.inspect` 同步游标。

可切换「阶梯」「折线」。打开「前台切换」后，两图用橙色短线标记切换时刻。点击标记或时间轴图标同步定位，查看切换前后的应用及该时刻沿用的整机电池读数。相距不足 44 pt 的图标合并显示数量，点击定位首项，可用「上一处」「下一处」逐个查看。支持 VoiceOver，本机记住标记开关。见 `EPPower.m` 的 `EPPowerChart.track`、`EPPowerTimeline.layoutSubviews`、`EPPowerController.prepareCharts`、`locateMarker` 和 `stepMarker`。

仅在连续采样的相邻 Bundle ID 均已知且发生变化时记录切换，按原始样本时间定位。一次电池更新期间可记录多次变化，每条读数最多保留 128 处。报告保留的标记达到 2048 处时减半并加大抽样间隔，界面注明「已抽样」。采样空档和身份缺失处断开判断。见 `EPPowerStream.consume` 和 `EPPowerReport.addMarkers`。

点击「选择录制」打开已取回或导入的本地录制，也可从「录制回看 → 电池统计」进入。历史统计要求完整校验。已设起止时间时可切换「回看选区」和「整段录制」，点击「返回末尾」解除定位。后台逐页计算极值、时间加权均值、净能量和净电荷量。长曲线抽样显示，统计使用全部有效区间。见 `main.m` 的 `EPReplay.powerHistory`，`EPPower.m` 的 `EPPowerController.initWithRecording`、`EPPowerHistory.scan` 和 `EPPowerReport.add`。

录制列表独立读取。选定另一份录制即取消旧任务与文件协调等待。已进入的同步校验返回后检查取消状态，界面更新前复核任务身份、请求版本和页面可见性。见 `EPPower.m` 的 `EPPowerController.chooseRecording`、`cancelReads`、`readPower` 和 `loadHistory`。

### 03 前台分组、连续时段与整机电池统计

Scene 的 `activity_power_stat.xml` 使用 `battery_stats`（`0x7f0a0117`）、`group_by_type`、`sort_by_time`、`view_time`（`0x7f0a0647`）和 `watt_mode`（`0x7f0a0652`）。`a/pe.java` 的 `onClick` 调用 `com/omarea/ui/power/PowerStatView.java` 的 `setLadder`、`setShowIcons` 并处理均值模式。`list_item_battery_record.xml` 显示 `itemAvgIO` 和 `itemTemperature`，见 `a/zi.java` 的 `k`。

iPad 在「前台时段 · 整机电池统计」按 Bundle ID 分组。回看只沿用时间边界，重新读取时段内全部前台身份。同一读数跨应用时计入「混合区间」，身份不完整的时段单列。应用名称仅标记当时的前台。功率和净能量反映整机电池端状态，包含后台活动，无法推算单个应用耗电量。见 `EPPower.m` 的 `EPBatteryReading.observe`、`EPPowerStream.consume` 和 `EPPowerHistory.scan`。

按有效时长或带符号净能量降序排列，每页八组。流入为正，流出为负，按净能量排序时缺少功率的分组排在末尾。达到 256 组后，新增应用计入「其他前台应用合计」。见 `EPPowerReport.add`、`EPPowerController.refresh` 和 `showGroups`。

切换「平均功率」「平均电流」同步更新分组、时段与覆盖说明，本机记住选择。整机功率、电流和温度分别按各自有效秒数加权。历史覆盖率以所选时段总长为分母，充放电筛选另列相应流向的有效秒数。净能量始终按功率积分，电流模式另列功率覆盖。见 `EPPowerTotals.include`、`EPPowerController.changeAverage` 和 `updateCoverage`。

点击分组展开或收起连续时段，每页六段，列出起止时间、时长、所选均值、有效覆盖和整机净能量。采样中断或供电状态、流向、有效字段变化时分段。实时展开期间固定查看窗口，继续接收采样。点击时段滚动到双图，定位原始起点并将无障碍焦点移到读数栏。曲线抽样遗漏的起点按时间补入，超出缓存的明细按需在后台分批读取。见 `EPPower.m` 的 `EPPowerController.toggleGroup`、`showIntervalPage`、`loadIntervalPage`、`locateInterval` 和 `readIntervals`。

### 04 新建录制、定时与停止并回看

Scene 的 `activity_fps_sessions.xml` 使用 `chart_add`（`0x7f0a015f`）打开录制工具。`fw_fps_watch.xml` 提供 `duration_5m`、`duration_10m`、`duration_15m`、`duration_30m`。见 `ActivityFpsSessions.java` 的 `onCreate`、`a/d71.java` 的 `onClick` 和 `a/gi0.java` 的 `a`、`c`。

iPad 在「概览」或「趋势」底部开始或停止录制。开始前长按按钮或进入「监测设置 → 录制时长」，选择手动停止或 1、5、10、15、30 分钟。服务按设备运行时间确定截止时间，允许提前结束。主界面进度栏和悬浮窗显示剩余时间或手动模式的已用时间。窄窗口隐藏进度栏。见 `main.m` 的 `durationActions`、`EPDashboard.interval`、`toggleRecord`，`Sessions.mm` 的 `EPSessions.request`、`tick` 和 `EPHUDSettings.h` 的 `EPHUDClock`。

在「录制记录」点击「新建录制」，选定时长即开始。录制中可点「停止并回看」。从本页启动的定时录制到期后也会尝试打开回看。服务确认保存后，按会话编号匹配目录，取回并校验。自动打开要求记录页仍在前台、目录读取成功且没有多选、搜索输入、弹窗或其他文件操作。打开前后还会核对文件版本。也可从列表手动取回或重新打开本地记录。见 `main.m` 的 `EPLibrary.startRecording`、`stopRecording`、`updateRecording`、`updateCatalog`、`retrieve`、`open` 和 `EPLibraryIndex.m` 的 `EPLibraryFile.isCurrent`。

### 05 趋势与回看的同步游标

Scene 的 `activity_fps_session.xml` 将 `chart_session`（`0x7f0a01a3`）、`chart_ftime_view`、`chart_cpu_loads`、`chart_gpu_frequency` 和 `chart_power_w` 等图表接入同一提示组。见 `ActivityFpsSession.java` 的 `onCreate`。

iPad 在「趋势」横向拖动任一图，主图、CPU 和 GPU 同步定位并暂停跟随，点击「返回实时」恢复。实时窗口最多 240 个样本、60 秒。见 `main.m` 的 `EPDashboard.inspectPoint`、`resumeTrends`，`EPClient.m` 的 `EPClient.poll` 和 `EPViews.m` 的 `EPLineChart.track`。

回看时间轴点击「添加对照曲线」选择副图，选择「单图」关闭。主副图共用 26 项指标，包括帧率、帧间隔、区间慢帧、目标慢帧、错过刷新、CPU、GPU、内存、I/O、温度、放电功率、电池电流、电压与整机净功率。目标慢帧需先指定目标 FPS。副图菜单排除当前主图指标，主图改为相同指标时隐藏副图。本机记住两项选择。

拖动任一图或点击事件，同步更新当前页游标、双项读数和样本详情。「最低」「最高」定位主图当前页极值。跨页摘要见第 14 项，电池双图使用独立游标。见 `main.m` 的 `metrics`、`EPReplay.comparisonOptions`、`compareChanged`、`metricChanged`、`inspect`、`updateReadout` 和 `locateEvent`。

## 进程、硬件与显示

### 06 进程排行、搜索与线程快照

Scene 的 `fragment_home.xml` 使用 `home_process_list`（`0x7f0a0363`）。`activty_process.xml` 提供 `process_search`、`process_sort_mode` 和 `process_group_toggle`，`dialog_process_detail.xml` 显示 `ProcessPID` 与 `ProcessPPid`。见 `a/dn0.java` 的 `onItemClick` 和 `ActivityProcess.java` 的 `onCreate`、`q`。

iPad 概览的「CPU 占用排行」显示进程总数，列出最多四个有 CPU 读数的进程。点击条目进入「进程」，填入 PID 并打开快照。也可从顶部或桌面快捷操作进入列表。应用在概览和进程页请求系统进程列表，间隔至少 0.95 秒。进程排行悬浮窗独立请求前三名，见第 16 项。见 `EPOverview.m` 的 `EPOverview.updateSample`、`openProcesses` 和 `EPClient.m` 的 `EPClient.pollProcesses`。

进程 CPU 占用按单核 100% 显示。`Collector.mm` 的 `EPProcessMonitor.snapshot` 在读取每个进程后分别计时，用同一进程相隔最多 3 秒的两次读数计算用户态与系统态用时增量之和，再除以采样间隔。`Daemon.mm` 的 `processSnapshot` 在枚举完成后记录排行时间，缓存命中时保留原时间。150% 表示这段时间平均占用相当于 1.5 个核心。整机逐核读数见第 07 项。

列表支持搜索进程名、应用标识、可执行文件名或 PID。可按 CPU、内存降序，按 PID、UID 升序，或恢复默认顺序。可筛选应用进程、其他进程或全部进程，按 UID 分组。表头显示去重和筛选后的进程数，各组另列数量。排序、筛选和分组保存在本机。见 `EPProcessList.m` 的 `processSections`、`EPProcessList.menus`、`applySections` 和 `focusProcess`。

顶部表头和分组按钮独立于滚动列表。底部搜索、排序与筛选栏固定在键盘布局区域上方 10 pt，列表底部与工具栏相隔 10 pt。上下两处玻璃效果见第 21 项。`EPProcessCell` 使用 `UIImageView` 显示图标，五个 `UILabel` 分别显示名称、应用标识、PID、常驻内存和 CPU。列表宽度小于 530 pt 时数值移至下方。名称与应用标识高亮首个匹配位置。内存和 CPU 只在显示值变化时更新，CPU 达到 100% 时显示橙色。见 `EPProcessList.m` 的 `EPProcessList.initWithFrame`、`layoutSubviews`、`columns`、`showMatch` 和 `EPProcessCell.show`。

后台按 PID 去重并筛选，只采用最新请求的结果。列表按住、拖动或惯性滚动期间，若搜索与分组条件稳定且读取正常，保留行位置并按进程身份刷新数值。滚动结束后应用最近一次排序。结构稳定时仅更新可见行，预取行显示前重新核对内容。按下和抬起时身份发生变化会取消打开。VoiceOver 可按身份定位并打开屏幕外条目。见 `EPProcessList.render`、`applySections`、`scrollViewDidEndDecelerating`、`accessibilityElements`、`processElements` 和 `EPProcessElement.accessibilityActivate`。

点击进程查看父进程、用户与用户组、启动时间、进程状态、内存、文件描述符、缺页和上下文切换等快照。有线程明细时点击「全部线程」，按累计 CPU 用时展开名称、TID、状态和优先级。服务仅列出可读项，最多读取 512 个线程，详情读取前后核验 PID、启动时间和名称。录制保存前台进程采样。见 `EPProcessList.m` 的 `EPProcessDetails.display` 和 `Collector.mm` 的 `processKey`、`EPProcessMonitor.detail`。

### 07 CPU 核心与频率分布

Scene 的 `fragment_home.xml` 提供 `cpu_core_list`，`layout_cpu_cluster.xml` 提供 `cluster_time_in_state`（`0x7f0a01c7`），`activity_fps_session.xml` 提供 `chart_cpu_frequencies_stat`。见 `ActivityCpuControl.java` 的 `r` 和 `ActivityFpsSession.java` 的 `onCreate`。

iPad 点击 CPU 卡进入「硬件监测」，选择核心 0–3、4–6 或 7 所属频率域，再选择单核负载、频率或周期。各档时长和占比按连续区间起始频率估算，同域核心共用频率读数。窗口最多 60 秒、240 个样本。见 `Collector.mm` 的 `EPCollector.cores` 和 `EPResources.m` 的 `EPResources.updateSample`、`showCPU`、`showDistribution`。

在「录制回看 → 核心分析」进入「逐核回看」，沿用回看筛选范围，定位到最接近游标时间的样本。选择频率域和核心后，负载、频率与区间周期数三图同步定位，可翻页。多核频率域可选「全域」，分别计算域内平均负载与周期总和，每项都要求域内各核对应读数齐全。应用和 PID 筛选限定前台时段，八个核心的读数仍来自整机。见 `main.m` 的 `EPReplay.showCores` 和 `EPCoreReplay.m` 的 `EPCoreReplay.configureCores`、`inspect`、`refresh`。

后台逐页汇总整个筛选范围。同段内序号、时间与采样跨度连续且间隔小于 1 秒才累计时长。负载按有效时间加权，分为五档，每档宽 20 个百分点。频率要求区间两端均有读数，按起始频率累计时长，同域频率冲突时记为缺测。见 `EPCoreReplay.m` 的 `EPCorePage.read`、`corePoint` 和 `EPCoreSummary.add`。

### 08 内存回收与换页

Scene 的 `fragment_home.xml` 显示 `home_ramstat`、`home_swapstat`，`activity_swap.xml` 提供 `swap_io_info`（`0x7f0a05ad`）和 `zram_usage`。见 `a/do0.java` 的 `D` 和 `ActivitySwap.java` 的 `onCreate`。

iPad 点击内存卡查看含缓存的系统占用、压力、前台物理足迹、空闲内存、文件页和压缩器占用。切换压缩、解压、调入、调出、换入、换出，查看每秒速率和开机以来的累计页数。采样中断、页大小变化或计数下降时跳过相应速率。网络和磁盘字节速率见第 23 项。见 `EPResources.m` 的 `addMemory`、`EPResources.showMemory` 和 `Collector.mm` 的 `EPCollector.sample`。

### 09 GPU 与前台应用完成帧

Scene 的 `fragment_home.xml` 包含 `home_gpu`（`0x7f0a0356`）、`home_gpu_freq` 和 `home_gpu_load`。`activity_fps_session.xml` 使用 `chart_gpu_frequency`。见 `a/do0.java` 的 `n0`、`p0` 字段和 `ActivityFpsSession.java` 的 `onCreate`。

iPad 点击 GPU 卡查看全机负载、频率，并切换前台帧的平均执行、平均等待和绘制次数。应用指标要求有效 PID、应用完成来源和对应帧标志。执行与等待按有效帧取平均，绘制次数按区间求和。页面标明有效帧数量及覆盖情况。见 `EPResources.m` 的 `addGPU`、`EPResources.foregroundHistory` 和 `showGPU`。

回看摘要按帧来源显示整机 GPU 有效时长、时间加权均值与峰值。负载达到 96% 和 98% 分两档分别累计时长、次数、最长连续时段和重合的物理慢帧数。分段或缺测时中断，每帧每档最多计一次。重合仅说明时间交集。点击相应档位可跨页定位最长时段的首个样本。见 `EPRecorder.m` 的 `EPGPUThreshold.addSpan`、`EPFrameTotals.addPoint`，`EPReplayStats.m` 的 `EPReplayStats.gpuRow` 和 `main.m` 的 `EPReplay.loadMetric`。

### 10 温度曲线与独立悬浮窗

Scene 的 `dialog_monitor.xml` 提供 `monitor_temperature`（`0x7f0a0441`），`fw_temperature.xml` 使用 `fw_info`，`activity_fps_session.xml` 提供 `cpu_temperature_avg` 和 `cpu_temperature_max`。见 `a/u90.java` 的 `a`、`a/gk0.java` 的 `c` 和 `ActivityFpsSession.java` 的 `onCreate`。

iPad 进入「硬件监测 → 温度」，查看 TSENS 0、TSENS 1 和电池温度的曲线、均值、最高值、样本数及时间。电池按 `battery_update_s` 去重。概览芯片温度取两路最高值。长按悬浮窗按钮选择「温度监测」，三路当前温度独立显示，读数无效时显示「缺测」。独立 GPU 和 DDR 温度仍需传感器映射。见 `Collector.mm` 的 `EPCollector.sample`，`EPResources.m` 的 `EPResources.showTemperatures` 和 `EPHUDSettings.h` 的 `EPHUDThermalLayout`、`EPHUDTemperature`、`EPHUDRender`。

### 11 屏幕测试与显示诊断

Scene 的 `fragment_nav.xml` 提供 `nav_screen_test`，`activity_screen_test.xml` 使用 `display_go`（`0x7f0a028c`）、`display_info` 和 `display_test`。见 `ActivityScreenTest.java` 的 `onCreate` 和 `com/omarea/ui/ScreenTest.java` 的 `onDraw`、`onTouchEvent`。

iPad 点击设备卡或「监测设置 → 显示与触控测试」，查看屏幕、窗口、安全区域、EDR 余量、Metal 纹理和音频状态。「屏幕测试」显示移动圆环、近一秒回调间隔及近 120 秒回调次数。轻点切换纯色和灰阶渐变，右滑返回上一项，长按退出。频率来自 `CADisplayLink`，纹理尺寸来自诊断图层。游戏内部渲染分辨率仍需应用提供。见 `EPDiagnostics.m` 的 `EPDiagnostics.measure`、`update`、`EPScreenTest.frame` 和 `showPattern`。

## 记录管理与回看

### 12 录制摘要、搜索、排序、备注与本地移除

Scene 的 `activity_fps_sessions.xml` 包含 `chart_apps_list`（`0x7f0a0161`）、`chart_sessions`、`fps_device_info`、`chart_delete`（`0x7f0a0175`）和 `chart_delete_confirm`（`0x7f0a0176`）。`list_item_fps.xml` 提供 `ItemDuration`、`ItemSummary`（`0x7f0a001d`）和 `delete`（`0x7f0a0240`），`activity_fps_session.xml` 提供 `fps_remark_hint`。见 `ActivityFpsSessions.java` 的 `onCreate` 和 `a/da.java` 的 `e`。

iPad 打开「录制记录」，下拉刷新或点击「从文件导入」。本地记录可按应用筛选，搜索备注、应用标识、进程名或录制日期。可按录制时间、时长、文件大小双向排序，缺少相应时间数据的排在末尾。卡片显示录制时间、时长和可用的设备与系统字段，中断录制标明已记录时长。见 `main.m` 的 `EPLibrary.applyFilter`、`updateSortMenu`，`EPLibraryIndex.m` 的 `EPLibrarySummary.initWithRecording`、`EPLibraryFile.matchesQuery` 和 `compareFile`。

本地条目优先显示筛选或搜索匹配的应用名称与图标，多应用录制标明数量。摘要覆盖整份录制，分别列出有读数的应用完成、屏幕呈现、合成完成 FPS 和带符号的整机平均净功率。重复电池更新只计一次。相邻有效读数间隔最多 25 秒，取两端平均功率按间隔时长加权，采样中断时重新起算，缺少有效覆盖时省略功率。见 `main.m` 的 `EPLibrary.tableView`、`EPLibraryIndex.m` 的 `EPLibrarySummary.initWithRecording` 和 `EPRecorder.m` 的 `addBatteryReading`、`EPRecording.scan`。

本机服务中尚未取回的记录显示更新时间、大小和编号，按更新时间搜索，可按更新时间或大小排序。选择时长排序时，服务条目按更新时间从新到旧排列。应用筛选和多选期间隐藏服务条目。点击取回并校验。自动读取本地摘要每批最多 32 份、128 MiB，可点击「继续读取摘要」或单独读取超限文件。应用检索和时长排序依赖已读摘要。见 `EPLibrary.updateCatalog`、`batchEndAllowingLargeFile`、`indexToLimit` 和 `EPClient.m` 的 `EPClient.retrieve`。

列表与回看页均可编辑本机备注，留空清除。完整录制按 SHA-256 关联，中断录制按会话编号与开始时间关联。多选分享原始文件，备注保留在本机。恰好选中两份时可点「对比」，先选当前录制，再选对照录制。见 `main.m` 的 `editRecordingNote`、`EPLibrary.editNote`、`EPReplay.editNote`、`shareSelected`、`compareSelected` 和 `EPLibraryIndex.m` 的 `EPLibrarySummary.noteKeyForRecording`。新建和停止入口见第 04 项。

单条移除时，在普通列表左滑本地条目，点击「移除」。整行滑动只展开操作。批量移除时，点击「多选」，选中至少一份本地记录，再点击废纸篓「移除本地记录」。两种操作都会弹出确认框，列出份数、总大小和重新取回条件，可选「取消」或「移除」。仅移除本地副本，重新取回依赖仍可用的导入原件或本机服务记录。

确认后在后台逐份协调文件访问，核对路径和文件版本。遇到变化或移除失败时停止，刷新列表并告知已移除份数。见 `main.m` 的 `EPLibrary` 中 `trailingSwipeActionsConfigurationForRowAtIndexPath`、`removeSelected`、`confirmRemoval` 和 `removeLocalFiles`。

### 13 回看线程统计

Scene 的 `activity_fps_session.xml` 使用 `session_threads`（`0x7f0a0537`）打开 `activity_threads_stat.xml`，其中有 `threads_show_all`、`threads_rotate` 和 `export_screenshot`。见 `ActivityFpsSession.java` 的 `onCreate` 和 `ActivityThreadsStat.java` 的 `onCreate`、`q`。

iPad 在回看页点击「线程与对比」，默认展示当前录制的线程统计。跨页汇总筛选范围内的样本，按应用标识、进程名和 PID 分组，再按 TID 累计用时与周期。相同身份跨分段合并。可按 CPU 用时、周期、有效样本数降序或按 PID、TID 升序排列。点击筛选范围、统计合计、进程或线程行展开详情。用时或周期至少一项有效即计入有效样本。进程合计仅覆盖已采集线程。

默认按当前排序显示每个进程的前 15 个线程，可切换「全部线程」。合计覆盖全部已采集线程。线程行按单核 100% 显示有效样本的平均负载与峰值。展开后显示相对录制起点的负载曲线，按采样顺序分组取峰值，最多 160 点，前台分段或样本中断时断开。见 `EPComparison.m` 的 `EPComparison.changeThreadScope`、`EPUsage.addLoad`、`curve` 和 `EPComparisonCell.showCurve`。

「导出统计」可保存当前可见区域 PNG 或全部汇总数据 JSON。PNG 最长边上限为 2048 像素。JSON 包含筛选条件、排序、进程与线程汇总，线程负载导出有效样本数、均值与峰值。已加载对照时还含对照汇总与差值。中断录制可统计完整样本。见 `EPComparison.m` 的 `EPComparisonReport.consume`、`exportReportSortedBy`、`EPUsage.exportValues`、`EPComparison.visibleImage` 和 `exportImage`。

### 14 回看筛选、事件定位与两份录制对比

Scene 的 `activity_fps_session.xml` 包含 `module_filter`、`module_compare`（`0x7f0a0423`）、`chart_fps_cv` 和 `chart_low_fps`。`dialog_pk_target.xml` 使用 `local_record`，`menu_fps_clip.xml` 使用 `fps_clip_transition`。见 `ActivityFpsSession.java` 的 `p`、`onCreate` 和 `a/a9.java` 的 `onClick`。

iPad 默认选择「全部前台」和「录制主来源」，可按应用、PID 和帧来源筛选。拖动游标后依次点击「设为起点」「设为终点」，点击「全部时段」恢复。选区包含两端样本，帧间隔需完整落在有效范围内。报告跨页按来源汇总。见 `main.m` 的 `EPReplay.refreshMenus`、`beginRange` 和 `endRange`。

「设置目标帧率」可选 30、60、90、120 FPS 或自定义 1 至 1000 的整数，保留物理刷新统计。事件列表可切换物理慢帧、指定目标后的目标慢帧、恢复间隔和前台变化。每页最多 32 条事件，可跳转页码。点击间隔分组筛选并定位最长间隔，再次点击取消。见 `main.m` 的 `EPReplay.customRate`、`eventModeChanged`、`jumpToEvents` 和 `EPRecorder.m` 的 `EPPoint`。

曲线每页最多 1200 个样本。摘要默认统计「整段录制」或「整个选区」，可切换「当前页」。多个帧来源可单独选择，优先沿用已有选择，否则优先选取有效 FPS 样本最多的来源。点击摘要的最高帧率、最低帧率或最长帧间隔可跨页定位样本。见 `EPReplayStats.m` 的 `EPReplayStats.updateRecording`、`render`、`openMetric`、`EPReplayDistribution` 和 `main.m` 的 `EPReplay.loadMetric`。

平均帧率按有效间隔数除以间隔总时长计算。最低 5% 均值按同来源有效帧率样本从低到高取数，数量向上取整。至少两个有效样本才计算标准差，样本算术均值为正时同时计算变异系数。摘要的芯片温度与放电功率按有读数的样本取算术平均，电池统计页的均值按有效时间加权。见 `EPRecorder.m` 的 `EPRecording.scan`、`EPFrameTotals.statistics` 和 `EPReplayPageStatistics`。

从记录列表多选两份直接对比，默认比较整段、全部前台和录制主来源。从「线程与对比 → 选择对照录制」进入时，按各自起点应用相同时间选区、应用、PID、帧来源和目标 FPS。跨次启动的 PID 可能变化，可在回看页选择该应用的「全部进程」。两份录制需通过完整校验、会话编号和摘要各不相同，且均有匹配样本。见 `EPComparison.m` 的 `EPComparison.initWithCurrentFile`、`pick`、`loadFile` 和 `analyze`。

加载成功后可切换「当前线程」「录制对比」「对照线程」。对比页可展开线程总量和各帧来源的跨页统计，包括平均帧率、最低 5% 均值、帧率极值、标准差、变异系数、最长帧间隔、有效样本数和来源分段数。差值为对照减当前，占比差值用百分点表示。单侧缺测时保留已有读数。自动剔除转场仍缺少可靠判据。见 `EPComparison.m` 的 `comparisonGroups` 和 `EPComparison.changeMode`。

### 15 分享与导出

Scene 的 `activity_fps_session.xml` 提供 `module_share`、`module_export`（`0x7f0a042c`），`menu_fps_export.xml` 提供 `action_export_csv` 和 `action_export_img`。见 `ActivityFpsSession.java` 的 `onCreate`、`a/af1.java` 和 `a/p20.java` 的 `i`。

iPad 可分享或保存原始 `.elishperf`，导出分析报告 JSON，或在「导出数据」选择样本 CSV、当前图表长图。JSON 的 `summary.stability` 包含按来源汇总的帧率波动与 GPU 高负载统计。CSV 按固定列跨页输出全部选中样本，包含可用的 I/O、指令数、进程资源周期和 IPC，缺测字段留空。主副图选择只影响图表显示。PNG 包含当前报告和图表区域，图高上限 4096 像素。线程和负载历史分别从第 13、20 项导出。见 `main.m` 的 `EPReplay.exportSamples`、`exportCharts`、`exportReport`、`share` 和 `EPRecorder.m` 的 `EPRecording.exportCSV`。

## 悬浮窗与工具

### 16 五种悬浮模式与进程排行

Scene 的 `activity_main.xml` 使用 `action_graph`（`0x7f0a0080`）打开 `dialog_monitor.xml`，可见 `monitor_perf2`、`monitor_game`、`monitor_proc`（`0x7f0a0440`）、`monitor_threads`、`monitor_watch` 和 `monitor_temperature`。见 `ActivityMain.java` 的 `onCreate` 和 `a/u90.java` 的 `a`。

iPad 通过底部按钮或「悬浮窗设置」中的开关控制显示。「精简帧率」显示帧率和来源，「完整仪表」可加入负载、温度、电池与 I/O 读数。「前台线程」按 CPU 占用列出最多三个有正负载的线程，显示名称或 TID、占用和区间周期。「温度监测」固定显示两路 TSENS 与电池温度。「进程排行」显示全机 CPU 占用前三名。线程、温度与排行模式隐藏帧率。录制时显示计时，锁屏时隐藏悬浮层。见 `EPHUDSettings.m` 的 `EPHUDSettings.toggleOverlay`，`EPHUDSettings.h` 的 `EPHUDLayout`、`EPHUDThreads`、`EPHUDRender` 和 `Overlay.mm` 的 `EPOverlay.update`。

「进程排行」从可读且有 CPU 读数的进程中按占用降序排列，同值时 PID 较小者优先。每个 PID 最多一行，显示名称、PID、单核 100% 口径的占用和常驻内存 MiB。服务通过串行队列与应用共用 0.9 秒内的进程快照。录制期间或排行悬浮窗可见时请求，间隔至少 0.95 秒。超过 2 秒的结果失效，界面区分等待采样和统计缺测。见 `Daemon.mm` 的 `processSnapshot`、`EPRequestRanking`，`Sessions.mm` 的 `EPSessions.collectRanking` 和 `EPHUDSettings.h` 的 `EPHUDProcesses`。

回看页点击慢帧或者前台变化，详情同时显示样本采集前最近一次全机 CPU 排行、经过时间和每个进程的 CPU 统计时长。当前台变化发生在两次排行之间，列表可能仍然显示切换前的进程。导出样本及慢帧 CSV 时按 `cpu_ranking_json` 中的 `t_us` 识别同一快照。见 `EPUtil.m` 的 `details`、`EPRecorder.m` 的 `validCPURanking`、`exportCSV` 和 `analyze.py` 的 `analyze`。

### 17 悬浮内容与实时预览

Scene 的 `activity_monitor_designer.xml` 使用 `designer_preview_monitor`（`0x7f0a0251`）、`designer_filter`、`designer_scale`、`designer_line_height` 和 `designer_refresh_interval`。见 `ActivityMonitorDesigner.java` 的 `onCreate`、`p`。APK 中该设计页的直接启动路径尚未确认。

iPad「悬浮窗设置」提供实时预览、四角定位、40% 至 100% 不透明度、80% 至 140% 四档缩放、0 至 6 pt 四档附加行距，以及 0.25、0.5、1、2 秒刷新和恢复默认。「进程排行」固定选择 1 秒，开启悬浮窗后才有排行预览数据。实际缩放受可用空间限制。应用和服务共用绘制逻辑，服务保存配置。见 `EPHUDSettings.m` 的 `EPHUDSettings.renderPreview`、`EPHUDSettings.h` 的 `EPHUDFit` 和 `Overlay.mm` 的 `EPOverlay.configure`。

「完整仪表」可分组勾选帧间隔、CPU、GPU、慢帧、放电功率、内存、芯片温度、电量和电池温度。「频率与电压」可选 CPU 最高频率、GPU 频率和电池电压。「网络与磁盘」可选 Wi-Fi 收发及前台进程磁盘读写，按速率切换 B/s、KiB/s、MiB/s、GiB/s，缺测时显示横线。「前台线程」仅开放温度与电池组。「精简帧率」「温度监测」「进程排行」使用固定内容。见 `EPHUDSettings.m` 的 `EPHUDSettings.syncControls`、`metricGroup`、`toggleMetric` 和 `EPHUDSettings.h` 的 `EPHUDExtraReadings`、`EPHUDSpeed`。

### 18 快速面板与模式切换

Scene 的 `fw_quick_panel.xml` 提供 `fw_panel_pager`（`0x7f0a0324`）和 `fw_panel_toggle`。`fw_quick_panel_basic.xml` 提供 `fw_float_monitor`、`fw_float_task`、`fw_float_threads` 和 `fw_float_fps`。见 `a/sj0.java` 的 `e` 和 `a/uj0.java` 的 `b`。

iPad 在「概览」或「趋势」底部轻点悬浮窗按钮切换开关，长按选择五种模式之一或打开「悬浮窗设置」。切换模式只更新服务配置，开关单独控制。快捷菜单位于监测应用内，跨应用悬浮层只显示读数。Android 快速设置磁贴和可操作浮动面板依赖平台入口。见 `main.m` 的 `EPDashboard.updateHUDMenu`、`toggleHUD`，`EPClient.m` 的 `EPClient.configureHUD` 和 `Sessions.mm` 的 `EPSessions.request`。

### 19 桌面快捷操作、前台变化与识别来源

Scene 的 `activity_main.xml` 使用 `action_settings`（`0x7f0a0094`）。`activity_other_settings.xml` 提供 `shortcut_slots`、`settings_debug_layer` 和 `settings_ft_monitor`。见 `ActivityMain.java` 的 `onCreate`、`ActivityOtherSettings.java` 和 `a/vh1.java`。

iPad「监测设置 → 桌面快捷操作」默认选择进程、录制记录、触控测试和悬浮窗设置。可换成电池统计、硬件监测或实时趋势，最多四项。选择保存在本机，长按桌面图标后的实际展示由系统控制。见 `main.m` 的 `EPScene`、`EPDashboard.shortcutMenu`、`publishShortcuts` 和 `openAction`。

界面刷新间隔可选 0.25、0.5、1、2 秒，服务采样周期为 250 毫秒。「采样详情」显示打开时的前台身份、采集开销、逐核读数、负载最高的八个线程，以及按开机时间显示的最近一分钟前台记录。见 `Daemon.mm` 的 `main`、`main.m` 的 `EPDashboard.sampleDetails` 和 `EPUtil.m` 的 `details`。

回看选择「前台变化」，按录制时间查看当前样本页起点、采样中断后的起点、应用名称或标识变化、PID 变化和识别来源变化。点击条目同步定位图表与样本详情。每页首条用于说明起始身份，筛选造成的序号间断也会标记区间起点。见 `EPRecorder.m` 的 `EPForegroundChange`、`EPRecording.scan` 和 `main.m` 的 `EPReplay.modeEvents`、`locateEvent`。

`Foreground.mm` 的 `EPForegroundMonitor.identify`、`applicationPID` 分别记录前台识别来源 `foreground_source` 和进程识别来源 `pid_source`。前台来源包括窗口布局、SpringBoard 查询和主屏幕识别，PID 来源包括 FrontBoard 和可执行文件匹配。帧来源另由 `EPRecorder.m` 的 `EPSource` 区分应用完成、屏幕呈现和合成完成。

### 20 触控负载、历史对比与导出

Scene 的 `fragment_nav.xml` 包含 `nav_perf_bench` 和 `nav_power_bench`（`0x7f0a047f`）。`activity_perf_bench.xml` 提供 `cpu_bench_threads`，`activity_power_bench.xml` 提供 `cpu_temp_limit`、`cpu_bench_chart` 和 `cpu_bench_history`。见 `a/to0.java` 的 `onClick`、`ActivityPerfBench.java` 的 `onCreate` 和 `ActivityPowerBench.java` 的 `onCreate`、`p`。

iPad 进入「显示与触控测试 → 触控测试」，在测试区滑动手指。CPU 和 GPU 可单独或同时启用。CPU 使用 1 至 4 个工作线程，目标占空比为 25%、50%、75% 或 100%。GPU 每批用 Metal 复制 4、8、16 或 32 MiB，目标每秒 60 批，最多两批同时执行或等待。时长可选 15、30、60、120 秒。可手动停止，到时、过热、内存紧张、离开前台或触点样本达到 65536 个时自动停止。见 `EPInputBench.m` 的 `EPBenchLoad.gpuWork`、`EPInputBench.toggleLoad` 和 `heatReason`。

「负载记录」保留本机最近 30 次摘要，列出实际负载和停止原因。比较负载前最多 30 秒和负载期间的派发延时、P95、P99、长空档及整机放电功率。延时从触点时间戳算到 UIKit 回调入口。同一手指连续移动的事件间隔达到 25 毫秒计为长空档，手指停顿也会产生空档。每个窗口需至少两次电池更新及有效放电覆盖才能计算时间加权功率。见 `EPInputBench.finished`、`history` 和 `powerWindow`。

仅有一份记录时自动选为基准。多份时点击一份设为基准，再次点击取消，点击另一份进入「负载对比」。可查看参数差异与缺项、触控统计、GPU 每批耗时、实际工作量和放电覆盖。差值为对照减基准，占比差值用百分点表示。可导出单次或对比 JSON，当前测试的触点与负载明细另存 JSONL。分频率能效曲线仍需频率控制和对应测量。见 `EPInputBench.m` 的 `EPBenchHistory.selectBaseline`、`prepareComparison`、`exportHistory`、`historyGroups` 和 `EPInputBench.exportInput`。

### 21 主页面与布局切换

Scene 的 `activity_main.xml` 使用 `tab_list`（`0x7f0a05ce`）和 `tab_content`，`fragment_home.xml` 使用 `adapter_views`。见 `ActivityMain.java` 的 `onCreate`、`a/do0.java` 的 `U` 和 `a/to0.java` 的 `t`。

iPad 顶部选择「概览」「趋势」「进程」，也可左右滑动。图表横向拖动用于定位样本。概览按可用宽度切换两列、四列或八列核心网格。点击仪表进入硬件页，点击设备卡打开诊断。进程页使用独立列表，隐藏底部录制和悬浮窗按钮。见 `EPGlass.m` 的 `EPSectionPicker`，`EPOverview.m` 的 `EPOverview.layoutSubviews` 和 `main.m` 的 `EPDashboard.pageSwipe`、`showPage`。

进程页顶部切换栏和底部搜索工具栏采用固定玻璃效果。两处使用固定底色和边框，关闭背景模糊，保留渐变反光。开启「降低透明度」或「增强对比度」时隐藏反光。切换到概览或趋势后，顶部恢复随滚动状态调整的玻璃效果。见 `main.m` 的 `EPDashboard.showPage`、`EPProcessList.m` 的 `EPProcessList.initWithFrame` 和 `EPGlass.m` 的 `EPGlass.setFixedBackground`、`adapt`。

## 数据来源与平台边界

### 22 续航与待机

Scene 的 `activity_power_stat.xml` 提供 `screen_on_duration`（`0x7f0a0505`）、`standby_drain`、`predict_time` 和 `battery_size`，`layout_battery_status.xml` 包含 `battery_cycle`。见 `ActivityPowerStat.java` 的 `s`。

iPad 电池页显示有效采样时间、电量变化、净能量和净电荷量。应用进入后台时结束实时连续区间，历史页可读取服务在其他应用处于前台期间录制的样本。亮屏时长、待机耗电、循环次数和续航预测仍需亮灭屏时间线、持续电池读数及容量与循环计数来源。见 `EPPower.m` 的 `EPPowerController.enteredBackground`、`EPPowerHistory.scan` 和 `Collector.mm` 的 `EPBatteryCache.refresh`。

### 23 I/O、进程指令数与可选性能计数器

Scene 的 `activity_fps_session.xml` 提供 `chart_cpu_instructions`（`0x7f0a0169`）和 `chart_ddr_frequency`。`activity_monitor_designer.xml` 包含 `designer_text_perf_mem`、`designer_text_gpu_memory`、`designer_text_soc_power` 等选项。见 `ActivityFpsSession.java` 的 `p` 和 `ActivityMonitorDesigner.java` 的 `onCreate`、`p`。部分控件受 Android 机型和内核能力限制。

iPad 打开「监测设置 → 硬件监测 → I/O」，同时查看 Wi-Fi 接收、发送和前台进程磁盘读取、写入，单位为 B/s。四项均可用于趋势主图、录制回看的主副图及「完整仪表」悬浮窗。Wi-Fi 统计全机物理接口 `en0`，磁盘统计当前前台进程。硬件页在前台切换、采样中断或缺测时断开曲线，标明等待连续采样、身份缺失或计数不可用。见 `EPResources.m` 的 `ioPoint`、`EPResources.showIO`，`main.m` 的 `metrics`、`EPReplay.comparisonOptions` 和 `EPHUDSettings.h` 的 `EPHUDExtraReadings`。

`gfx-scene43` 的 485 个样本中，Wi-Fi 收发各有 411 个样本带读数，磁盘读写各有 481 个。该次硬件页读回时 Wi-Fi 接收缺测，另外三项均为 0 B/s。见 `session-results.json` 的 `monitor.io_samples` 和 `monitor.io_readback`。

`Collector.mm` 的 `appendWifi`、`wifiRate` 核验接口和计数回绕，`EPCollector.process`、`readUsage`、`appendUsage` 核验进程启动时间与可执行文件身份。速率依赖间隔不超过 500 毫秒的连续快照。进程资源计数有效时，使用同一对快照的指令数增量与周期增量计算 IPC。线程 PMU 周期单独统计。采样详情和回看详情可显示 `instructions`、`app_rusage_cycles`、`app_ipc`，也可通过样本 CSV 和 `analyze.py` 的 `analyze` 查看。见 `EPUtil.m` 的 `details` 和 `EPRecorder.m` 的 `EPPoint`、`EPRecording.exportCSV`。

指令数与 IPC 取决于系统是否提供有效递增计数。DDR 频率、停顿计数、GPU 专用内存、独立 GPU 与 DDR 温度及 SoC 功率仍缺专用数据源。

### 24 调度、换页与充电控制

Scene 的 `fragment_nav.xml` 使用 `nav_core_control`（`0x7f0a0471`）、`nav_swap` 和 `nav_charge_control`。`activity_cpu_control.xml` 包含 `gpu_governor`、`cpuset_top_app`，`activity_swap.xml` 包含 `btn_zram_resize`。见 `a/to0.java` 的 `onClick`、`ActivityCpuControl.java` 的 `u` 和 `ActivitySwap.java` 的 `onCreate`。

iPad「硬件监测」和「电池统计」提供频率、换页和供电读数。Scene 的 CPU 核心分配、调速器、ZRAM 调整、厂商温控和充电控制依赖 Android 内核或厂商写入接口。当前 iPad 应用只提供监测入口。见 `Collector.mm` 的 `EPCollector.sample`、`EPBatteryCache.refresh` 和 `EPResources.m` 的 `EPResources.buildPage`。

### 25 性能跟踪、云同步与自定义渲染

Scene 的 `activity_fps_sessions.xml` 提供 `trace_settings`（`0x7f0a0613`）和 `upload_settings`。`dialog_trace_config.xml` 包含 `task_custom_actions_enter`、`task_custom_actions_exit`、`custom_fps_renderer`，`dialog_data_share.xml` 包含 `auto_upload`。见 `ActivityFpsSessions.java` 的 `a`、`onCreate` 和 `ActivityFpsSessionCR.java` 的 `onCreate`。

iPad 通过「录制记录」取回或导入本地文件，使用原生回看和系统分享。录制开始和结束由本机服务管理。电脑可用 `analyze.py` 的 `analyze` 离线分析。用户脚本触发、自动上传、云端同步和自定义报告渲染尚无入口。见 `main.m` 的 `EPLibrary.open`、`EPReplay.share` 和 `Sessions.mm` 的 `EPSessions.request`。

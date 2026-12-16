# 帧率监测

## 日常使用与单文件导出

1. 打开“帧率监测”，确认本机服务已连接。需要跨应用查看指标时，点击“开启悬浮窗”。
2. 点击“开始录制”，确认样本数增长，再切换到游戏或其他应用。长按录制按钮或进入监测设置可选择手动停止或 1、5、10、15、30 分钟。服务按设备运行时间自动结束会话，每 250 毫秒采集一次，独立于 USB、网络和前台界面。主界面的请求间隔只影响实时预览。
3. 回到“帧率监测”，点击“停止录制”。进入“录制记录”，在“本机服务”中点选记录。应用分块取回文件、校验内容并打开回放。已取回的文件可以直接从列表打开。
4. 回放页默认显示“全部前台”和“录制主来源”。点击“全部前台”，选择应用下的“全部进程”或具体 PID。查看游戏自身帧时间时选“应用完成”，查看同一时段整个屏幕的更新时选“屏幕呈现”。查看桌面滑动时选 `com.apple.springboard` 和“屏幕呈现”。缺少应用标识的时段列在“前台未知”。
5. 如果已知应用的目标帧率，点击“设置目标帧率”，选择常用值或自定义整数。列表和曲线可以切换物理刷新率、目标帧率和恢复间隔。选择“仅物理刷新”可清除目标。
6. 在回放页点击“存到文件”或右上角的分享按钮，导出一个 `.elishperf` 文件。该文件包含整次录制的原始样本、各段前台进程、线程和帧时间，可通过“从文件导入”离线查看。点击“导出分析报告”可选择保存当前筛选条件与汇总 JSON 的位置。
7. “录制记录”顶部可以搜索备注、应用或日期，按录制时间、时长或大小排序。点“新建录制”选择时长，点“停止并回看”取回本次录制。已读取摘要的本地记录按来源列出整段平均帧率，有有效电池读数时还会显示整机净功率。列表和回看页都可编辑本机备注。点“多选”后依次选取当前录制和对照录制，点“对比”查看差值。左滑或多选后点移除图标，确认后移除本地文件。
8. “线程与对比”按筛选条件汇总进程和线程的用时、周期、平均和峰值负载。展开线程后拖动曲线，读取相对录制起点的时间和当时的负载。点“选择对照录制”，选择另一条本机录制，展开分组查看两次读数和差值。用“导出统计”保存可见区域的 PNG 或全部汇总数据的 JSON。
9. “导出数据”可将当前筛选的全部样本保存为 CSV，或保存当前图表长图。CSV 的 `elapsed_s` 从本次录制开始计时，`frame_ms` 是样本内最长有效帧间隔，空白字段表示缺测。
10. 回看页点“添加对照曲线”同步查看两个指标。主图和对照图均可选择区间慢帧、最长帧间隔、CPU、GPU、温度、内存、网络、磁盘和电池读数。应用保存曲线选择。点击卡顿分布定位到该组最长间隔。在“前台变化”中查看每次切换的应用、PID 和识别来源。拖动游标，依次点“设为起点”和“设为终点”即可选择时段。选区包含两端的样本，帧时间只统计完全位于范围内的间隔。
11. 回看摘要可切换整段录制或整个选区与当前页，每页最多 1200 个样本。GPU 高负载统计列出有效时长及同期慢帧。点“核心分析”按频率域或单个核心查看负载、频率、周期和时长分布，初始位置取自回看游标。
12. 从回看页进入“电池统计”，可在“回看选区”和“整段录制”间切换。点前台切换标记或展开应用分组并选择时段，定位两张曲线。分组可按净能量或有效时长排列，均值可切换功率和电流。两次电池更新之间切换过应用的区间单列。分组值反映该时段的整机耗电，包含屏幕、后台活动和其他硬件。

## 实时查看

- “概览”显示慢帧、最长帧间隔、前台 CPU 占用、内存压力、GPU、八个核心的负载与频率。点击内存、GPU、CPU 卡片打开硬件监测，查看频率域采样分布、内存回收活动、绘制与等待时间及温度。电池卡进入充放电统计。
- “趋势”可以切换主曲线，查看最近一分钟的读数、CPU 和 GPU 负载，以及触摸上报情况。横向拖动任意图表同时定位三图，点“返回实时”追踪新样本。
- 长按悬浮窗按钮选择“精简帧率”“完整仪表”“前台线程”“温度监测”或“进程排行”。进入“悬浮窗设置”选择位置、缩放、行距、刷新间隔和不透明度。完整仪表可选图表、温度、频率、电池电压、Wi-Fi 收发、前台磁盘读写等项目。进程排行可见时约每秒读取一次全机进程，显示 CPU 占用前三名。点击“恢复默认”重置设置。
- “监测设置”中的“桌面快捷操作”最多选取四项。长按桌面上的应用图标可直接进入选定页面。进入“采样详情”可核实当前前台应用与 PID 的识别来源。
- “电池统计”同时显示两条曲线，拖动其中一条可查看同一时刻的两项读数。按充电或放电筛选时同时查看有效覆盖时间。点“选择录制”可打开已取回或导入的文件。
- “进程”展示系统可读进程的名称、PID、常驻内存 RES、CPU。CPU 按单核 100% 计算，多个核心同时运行时可以超过 100%。列表支持名称、应用标识和 PID 搜索，按 CPU、内存、PID、UID 或默认顺序排列，可过滤应用和其他进程，按用户分组。滑动期间保留各行位置并更新读数，停止滚动后应用最新排序。点击进程查看快照和可展开的线程详情。录制时服务每秒采集一次全机 CPU 占用前三名。在回看曲线上选中卡顿时刻，样本详情显示最近的排行、采集时间差和各进程统计时长。
- 进入“硬件监测”的“I/O”页面查看全机 Wi-Fi 收发和前台进程磁盘读写。切换应用、计数器中断或缺少连续读数时，曲线会分段。
- 监测设置中的“显示与触控测试”提供屏幕测试和触控测试。在触控区域可用单指或多指滑动，按需同时开启 CPU 计算和 Metal 复制负载，再导出触点与负载记录。事件时间戳到 UIKit 回调之间的延迟包含系统派发等待。连续移动的时间空档受手指停顿影响，无法单凭空档认定漏触。
- 系统管理内存按 GiB 和 MiB 显示，已用量含缓存。查看压力等级、压缩量、换页变化和前台进程物理足迹，可以判断空闲空间下降时系统是否正在回收内存。

## 复测滑动延迟

1. 进入“显示与触控测试”中的“触控测试”，先在触控区来回滑动。选择 CPU 工作线程、占空比、GPU 每批复制量和时长。需要同时分析屏幕呈现与 CPU、GPU 数据时，进入测试前先开启录制。
2. 点击“开始负载”，保持相同方向和速度继续滑动。启用 GPU 时，应用在后台创建和初始化 Metal 缓冲区，然后同时开始 CPU 和 GPU 计时。GPU 按每秒 60 批安排复制。查看实际完成批数、调度迟到、队列超时、提交及回调耗时。设备提供有效的 GPU 时间戳时，页面另列执行时间和有效批数。
3. 打开“负载记录”，比较负载前最多 30 秒和负载期间的触点数、派发延迟、P95、P99 及 25 毫秒以上的事件间隔。整机平均放电功率需要区间内至少两次电池更新和有效覆盖时间。最近 30 份摘要保存在本机，触点明细使用触控页的“导出”保存。
4. 在“负载记录”中先点选基准记录，再选择一份对照记录。查看两次 CPU 和 GPU 设置、完成的工作量与触摸延迟，点“导出 JSON”保存摘要和差值。

## 构建和镜像接入

在仓库根目录使用 Mac 的 Command Line Tools、Python 3.10 以上版本、sips 和 ImageMagick 7。默认选择 `.local/elish-display/mac-gpu-addon/sdks/` 下唯一的 iOS SDK，也可以传入 SDK 目录。

```sh
python3 -B scripts/elish-performance-app/build.py --require-bootstrap --verify-host --verify-service
codesign --verify --strict --verbose=2 .local/scene-app/ElishPerformance.app
codesign --verify --strict --verbose=2 .local/scene-app/elish-performanced
tar -tvf .local/scene-app/ElishPerformance.tar
```

构建持有 `scripts/elish_disk.py` 文件上的独占 flock，执行 `--dry-run --peak-mib 70`。预检通过后在 `.local/scene-app/` 编译、临时签名并逐项比对 tar 和应用包。归档根目录为 `ElishPerformance.app/`，可执行文件为 `ElishPerformance`，标识符为 `local.elish.Performance`。目标为 arm64 iPadOS 17.7.11，最低部署版本 17.0。

`--verify-host` 使用同一套 Objective-C 文件读写代码和 Mac 进程的实际 task_info 常驻内存，连续采集 1202 条数据。验证未封口文件、正式封口、分页和每条记录定位，随后交给独立 Python 校验程序。输出文件在 `.local/scene-app/work/`，路径随运行打印。省略这个选项可直接构建应用。

`--verify-service` 在 Mac 上使用相同的采样和会话代码，读取自身真实进程信息和主机 CPU 计数。录制期间 63 秒不发客户端请求，随后按会话停止，列出记录，分块取回，再由 Objective-C 和 Python 分别校验。iPadOS 的 MCM、LaunchServices、XPC 身份认证、前台识别、IOKit 和跨应用图层需要真机复验。

- `ElishPerformance.tar` 解包到 `/private/var/ngpu/apps/`，同一目录还需放置 `ElishPerformance.receipt`。服务使用所有者 Ed25519 公钥核验内置应用的签名清单。源包和安装包的 `.app` 目录及可执行文件均为 root 所有，权限为 `0755`，资源为 `0644`。
- `ElishPerformanceService.tar` 包含 `private/var/ngpu/bin/elish-performanced` 和 `System/Library/LaunchDaemons/local.elish.performanced.plist`，所有者 root:wheel。将 launchd 作业同步加入镜像使用的 LaunchDaemons 缓存。作业在 SpringBoard 完成启动或收到本机 XPC 请求时以 root 身份启动。内存限额由镜像配置。launchd 注册 `local.elish.performanced`，后台服务通过 XPC 监听同名服务。`/private/var/run/elish-performance.state` 只保留最近的运行阶段、进程号和结果代码。
- `build.json` 记录内置应用和服务的 CDHash、文件 SHA-256、注册源码、内核头部摘要、授权方式和公钥标识。将初始应用及服务的 CDHash 加入系统信任配置。应用使用 mobile 身份运行，服务使用 root 身份运行。构建脚本读回两份签名权限并逐项比对。

### 单独更新应用

本次[真机验证](../../sprints/20261216/hotupdate/REPORT.md)使用已配置 `appsync=1` 的调试系统，内核和 AppSync 运行组件均已就绪。系统负责加载新签名的应用，采集服务独立验证所有者授权。仅开启 `amfi_allow_any_signature=1` 的 `perf-k47` 实测在启动 1.1 时失败并自动恢复 1.0。更新工具不修改系统启动参数或信任配置。

镜像中的采集服务和调试服务均需支持 `elish-owner-receipt/1`。构建机用权限为 `0600` 的 `.local/elish-hotupdate/owner-key.pem` 签发内置应用和更新包。私钥只留在构建机。本例使用新的输出目录，`endpoint` 为设备当前的 IP 地址及端口，`collector` 为镜像使用的采集服务构建目录。

```sh
python3 -B scripts/elish-performance-app/build.py --app-only --version 1.1 --build 2 --output .local/monitor-1.1
python3 -B scripts/elish-hotupdate/client.py pack --component elish-performance-app --version 1.1 --build 2 --artifact .local/monitor-1.1/ElishPerformance.app --output-package .local/monitor-release-1.1
python3 -B scripts/elish-hotupdate/transfer.py --tcp "$endpoint" apply .local/monitor-release-1.1 --companion-build "$collector/build.json" --companion-binary "$collector/elish-performanced"
```

调试服务验证签名清单，把凭据写入应用目录的 `local.elish.performance.authorization` 扩展属性。应用与凭据一起备份、交换和恢复。启动安装与热更新共用排他锁。再次注册时保留经过验证的热更新版本。激活后只重新启动应用，客户端在提交前核对两次递增的采样确认。使用 `hotupdate-rollback elish-performance-app` 恢复上一个已验证的版本。应用数据容器保持原样。

### 注册与自检

`--require-bootstrap` 要求构建包含 `Bootstrap.mm`。服务启动时在独立串行队列调用 `ElishRegisterPerformanceApp()`，失败后每隔 10 秒重试。SpringBoard 完成启动时，已注册的服务会再次核对安装并注册。

`MCMAppContainer` 根据 `local.elish.Performance` 分配或复用 `/private/var/containers/Bundle/Application/<UUID>/`。程序校验容器类别、标识、真实路径、UUID 目录名和 MCM 元数据。系统容器允许 root 或 installd（UID 33）所有，目录权限为 `0755`。注册程序仅在此容器内以 `0700` 创建暂存目录，写入并校验资源后以 `0755` 原子发布 `ElishPerformance.app`。应用的独立数据目录继续由 `MCMAppDataContainer` 管理。LaunchServices 的 `BundleContainer` 指向系统分配的包容器，`Container` 指向数据容器。

在真机上以 root 执行 `/private/var/ngpu/bin/elish-performanced --self-check`，或使用已有的 `monitor-check`。自检只读查询当前容器和 LaunchServices，并通过本机 XPC 请求两次样本。

- `registration` 记录服务最近一次注册结果。`0` 表示成功，`-2` 表示初次注册进行中，`-1` 表示未编入注册模块。
- `bundle_path` 给出当前 MCM 容器内的应用路径。`container_error` 是容器查询或校验错误码。`registered` 表示 LaunchServices 对应同一路径。`images` 表示安装包通过所有者签名、代码签名、权限、文件摘要和版本检查。`installation` 汇合上述检查与注册结果。
- `daemon_pid` 与 `epoch` 标识采集进程和会话。`client` 记录过去三秒内确认收到样本的应用 PID、CDHash、版本和构建号。`acknowledged` 来自应用下一次请求携带的 `after`，须等于同一会话上次发出的有效采样序号。
- `capture` 检查采样序号、内核、刷新率、前台进程及连续线程时间。主屏幕可见且没有其他全屏或焦点窗口时，服务读取 SpringBoard 的线程和 CPU 周期，按屏幕呈现时间统计帧率。`health` 中的 `home_visible` 和 `home_covered` 表示主屏幕是否在布局中可见及是否受到遮挡。`installation` 和 `capture` 均通过时 `ok=true`，退出码为 0。请求失败返回 3，检查未通过返回 4。

## 本机协议 2

应用通过系统域 XPC 服务 `local.elish.performanced` 访问采样进程。请求和响应各有一份 UTF-8 JSON 数据，请求最多 2048 字节，响应最多 512 KiB。客户端校验回复消息的 root 身份，服务按每条消息的 audit token、进程路径和 `csops_audittoken` 验证对端。应用必须为 uid 501，满足 `CS_VALID`、`CS_PLATFORM_BINARY`，进程路径须与 MCM 安装位置一致。运行进程的 CDHash 必须与当前应用的所有者签名清单和代码签名一致。服务逐项核对签名权限、标识符、版本、构建号以及五个文件的 SHA-256。PID 或目录、文件的设备号、inode、大小、修改时间或状态变化时间改变时重新验证。命令行自检必须以 root 身份运行，路径和 CDHash 均须与服务一致，仅能调用 sample。

- `{"op":"start","minutes":5}` 开始定时录制，省略 `minutes` 或设为 0 表示手动结束。重复请求返回当前会话。服务生成 UUID，返回 session、started_us、stop_us、recording、samples_written、bytes 和健康信息。
- `{"op":"processes"}` 返回系统可读进程。`process-detail` 使用列表中的 `id` 和 `pid`，读取前后均核对进程身份。两项查询在独立队列执行。
- `configure-hud` 使用 `options` 字典保存悬浮窗样式、位置、透明度、更新间隔和显示项目。设置页提供实时预览和恢复默认值。
- `{"op":"status"}` 读取当前状态。`{"op":"stop","id":"会话 UUID"}` 只结束指定录制。closed 为最近关闭的编号，failure 表示写入或空间异常。
- `{"op":"sample","after":0}` 获取近期数据。后续携带上次 next 作为 after，并带上 epoch。服务更换 epoch、next 倒退、丢样时重新分段。实时预览最多保留 240 条且不超过 4 MiB，单次预览样本主体最多 384 KiB，lost 只表示预览跳过的样本。原始文件独立追加。录制和悬浮窗都关闭时，最后一次采样请求超过 60 秒后停止采样。
- `{"op":"hud","enabled":true}` 开启悬浮窗，传入 `false` 关闭。服务返回 `hud` 状态。开关独立于录制会话。
- `{"op":"list"}` 列出已结束的记录，每页最多 64 条，按 UUID 排序，非空 cursor 用作下页 after。`{"op":"read","id":"会话 UUID","offset":0}` 每次取回至多 128 KiB 原始字节，data 为 Base64。所有读操作由服务将规范 UUID 映射到私有目录，拒绝符号链接、非普通文件、非独占文件和未结束的记录。
- 录制期间允许关闭悬浮窗、切换前台和终止客户端。若 daemon 自身被系统终止，已写入的完整行可恢复，重启后可以从历史取回。重新录制时需要显式开始新会话。文件写入前和录制期间检查可用空间，保留 128 MiB。应用取回后保留服务原件。

## 显示与音频

从监测设置进入“显示与触控测试”，横竖屏分别记录 UIScreen、UIWindowScene、window、safe area、图层像素比例和显示方向。应用声明单场景、四个方向、UILaunchScreen 和允许分屏。诊断页创建与窗口同大的 CAMetalLayer，直接读取该图层的 drawable.texture.width 和 height。游戏内部渲染分辨率需从游戏自己的呈现数据读取。

服务通过 `CADisplay` 获取主屏，在独立的 `CAContext` 上使用 `CATextLayer` 绘制数据。长按悬浮窗按钮或从监测设置进入“悬浮窗设置”，选择精简帧率或完整仪表，调整四角位置、透明度、刷新间隔和指标。悬浮窗随主屏布局方向旋转，触摸穿透到下方应用，锁屏时隐藏。诊断页可读取当前音频类别、混音和其他音频播放状态。

点击“开启悬浮窗”后查看 `monitor-check` 的 `hud` 字段。`enabled` 表示开关状态，`pending` 表示正在等待主屏绑定或图层提交，此时仍可关闭。服务先提交隐藏图层，再随采样检查系统异步回传的显示器编号和 `commit_id` 变化，等待上限为 2 秒。`active=true` 和 `stage=submitted` 表示图层已提交。跨应用可见性以实际屏幕为准。

- `target_display_id`、`main_display_id` 和 `display_id` 分别是创建时的目标、最近读取的主屏编号和上下文回传编号。主屏编号为零时使用 `displayName` 选屏。`context_options`、`bounds`、`point_scale`、`displayable_entitlement` 记录真实创建选项、尺寸、缩放和服务运行时显示授权。`options` 记录当前悬浮窗偏好。
- `initial_display_id`、`post_flush_display_id` 分别记录创建后和首次提交后的读数。对照 `initial_commit_id`、`post_flush_commit_id`、`commit_id` 和 `ready_ms` 可核对提交进度及首次就绪耗时。
- 失败时 `stage` 和 `error` 保留失败步骤与原因。`create` 表示创建返回空值，`context` 表示有效性或编号异常，`layer` 表示图层连接失效，`display_binding` 表示主屏编号未匹配，`commit` 表示提交编号未增长。`lock_register` 和 `lock_read` 记录锁屏通知接口返回码。关闭或重新开启前可反复读取失败现场。

## 开放格式 elishperf v1

服务原件位于 `/private/var/db/elish-performance/`，目录模式 0700，文件模式 0600。取回后保存在应用的 `Documents/Recordings/`。一次录制对应一个扩展名为 `.elishperf` 的普通文件。UTF-8 JSON Lines，无 BOM，每行一个 JSON 对象，含末行在内全部以 LF 结束。每行包含 LF 最长 2 MiB。使用标准 JSON 库逐行读取。对象键顺序没有语义。计数器、时间和序号按整数处理，避免经由低精度浮点数转换。

- 首行 `record=header`。固定 `format=elish.performance.recording`、`format_version=1`。设备信息保存在 `device`，包括机型、系统版本、内核版本和采样周期。开始时刻为 `session.started_utc` 和 `session.started_us`。时基为 `timebase.name=CLOCK_UPTIME_RAW`、`timebase.unit=microseconds`。UTC 使用含毫秒的 ISO 8601。开机时钟只用于同一设备同一次开机期间的时间计算。
- `device.boot_memory_base64` 保存 IORegistry 中可读取的 DRAM 基址、容量、启动分配大小、额外内存范围及保留范围。每项为原始属性的 Base64 编码。用 [真机复算脚本](../../sprints/20261215/managed-memory/verify.py) 核对固件提供的范围和内核实际接收的页数。
- 数据行 `record=sample`。读取 `row["sample"]` 得到完整服务对象，保留扩展字段。仅记录 t_us 不早于录制起点的样本。原始 frames 里可能含跨起点帧。样本相对秒数为 `(t_us - session.started_us) / 1000000`。
- 检查点 `record=checkpoint`。含 `t_us`、累计 `samples` 和该行起始字节偏移 `bytes`。收到新样本且距上次检查点达到 1 秒时追加并 fsync。文件首行、断点和结束行也同步到磁盘。写入或同步失败立即停止并显示错误。
- 断点 `record=break`。含服务观察时间 `t_us`、序号 `next`、明确丢失数 `lost` 和原因 `reason`。sampling_gap 记录定时器中断，实际跨度保存在下一条样本 gap_us。disk_reserve、daemon_shutdown、invalid_sample 表示服务主动结束。只有明确的已知丢失才计入 lost，离线分析还应检查时间和断点。
- 末行 `record=footer`。含 `ended_utc`、`ended_us`、`duration_us`、`samples`、`lost_total`、`bytes` 和 `sha256`。duration_us 等于 ended_us 减 started_us。bytes 是结束行之前的字节总数。SHA-256 对这段原始字节直接计算，含每行 LF，输出小写十六进制。结束行本身不参与计算。校验时不能重新序列化。
- 中断文件可能没有 footer。应用只回看完整且有效的行，忽略文件尾部缺少 LF 的残行，明确标出中断。完整行解析失败、版本不符、尾部校验失败或末行之后还有数据时拒绝读入。校验工具只接受正常封口文件。校验通过说明文件结构和内容一致，采样覆盖范围还需要检查断点、序号和时间。

### 原始样本

`seq` 和 `t_us` 为定位必需的整数。其他字段在不可用时省略。缺省与实测零值需要区分。样本时间、帧完成时间均为 CLOCK_UPTIME_RAW 微秒。时间差字段单位为微秒。

- `span_us` 表示采样区间长度。`bundle`、`process`、`pid` 描述前台身份。`foreground_source` 和 `pid_source` 记录前台标识及 PID 来源。`thread_list_errno`、`thread_errno` 和 `task_errno` 记录对应的读取错误。采样详情和单文件保留所有已采集线程。
- `cpu_ranking.t_us` 是最近一次进程快照完成时间。`rows` 最多三行，按单核 CPU 占用 `pct` 降序排列。每行保存 `name`、`pid`、常驻字节数 `resident` 和相邻进程快照的间隔 `span_us`。进程排行与悬浮窗共用采集任务。首个有效差值形成前和快照过期两秒后省略此字段。应用导出的样本 CSV 和电脑端慢帧 CSV 使用 `cpu_ranking_json` 列。多个样本可以共享一次排行，统计时按 `cpu_ranking.t_us` 去重。进程未进入前三名时，该次占用未知。
- `physical_bytes` 为内核管理总量，`free_bytes` 为空闲页，`wired_bytes` 为固定页。文件页 `file_backed_bytes` 和空闲页可能同时计入预读页 `speculative_bytes`，两者不能相加。`purgeable_bytes` 为可清除页，`compressor_bytes` 为压缩器占用。`memory_pressure` 取自 `kern.memorystatus_vm_pressure_level`，可能为 `normal`、`warning` 或 `critical`。`footprint_bytes` 是前台进程物理足迹。
- `compressions`、`decompressions`、`pageins`、`pageouts`、`swapins`、`swapouts` 为开机以来的累计计数，分析时使用同次开机的差值。`page_bytes` 表示每页字节数。
- `battery_power_mw` 为双芯电池电压与瞬时电流计算的电池端净功率，流入电池为正，流出为负。仅在断开外接电源且电流非正时提供放电功率 `power_mw`。
- `hz` 为当时的物理刷新率。`fps` 的来源由 `fps_source` 区分，app 表示应用实际完成，screen 表示屏幕呈现，compositor 表示合成完成。缺少来源时单独显示。回放和离线报告按来源分别计算有效间隔数除以有效间隔总秒数。
- `jank`、`missed` 为服务区间计数。`frames` 每项为 `[完成时间_us, 间隔_us]`，包括超长间隔。
- `cpu_pct` 为全机 0 到 100%。`app_cpu_pct` 以单个核心 100% 为基准，可超过 100%。`cycles` 来自前台线程 PMU 汇总。`instructions`、`app_rusage_cycles` 和 `app_ipc` 仅在同一对进程资源快照的指令与周期均有效增长时记录。`cores` 每项可含 `id, pct, mhz, cycles`。核心 0–3、4–6、7 分属三个频率域，每个域内共用频率读数。
- `net_rx_bps`、`net_tx_bps` 来自物理 Wi-Fi 接口 `en0` 的收发计数。`app_disk_read_bps`、`app_disk_write_bps` 来自前台进程的磁盘读写计数。四个字段均为字节每秒。旧录制和未取得有效计数的时段留空。
- `gpu_pct` 和 `gpu_mhz` 为全机 GPU 负载和频率。`gpu_us, queue_us, draws` 分别表示应用完成记录的平均执行时间、平均等待时间和绘制次数。相邻 `busy_ticks` 差值除以 19.2 得到忙碌微秒数。超过采样时长的部分同时在 4 µs 和采样时长的 0.01% 以内时，按 100% 记录并标记 `gpu_pct_adjusted=1`。更大的偏差保留原始计数，负载缺省。回放与离线工具也可用连续样本的计数复算缺失负载。
- `temp_c, battery_pct, power_mw, rss_mb` 分别表示芯片温度、电量百分比、功耗和进程常驻内存。
- `threads` 每项可含 `tid, name, pct, cpu_us, cycles, state`。核心频率和线程负载的概览曲线取当前样本中有测量值的最大值，详情保留逐项数据。

- `app_sequence`、`screen_sequence` 和 `app_frames`、`screen_frames` 分别来自应用成功完成记录和屏幕呈现记录。frames 选用当前来源。环形缓冲区被覆盖时使用 app_overrun 或 screen_overrun 标明数量。present 数组保留各次完成的 t_us、flags 和按有效位提供的 queue_us、gpu_us、draws。
- `thermal_c` 保存两组温度，temp_c 取其最高值。busy_ticks 以 19.2 MHz 计数，submit_count、submit_phases_ns 为累计值。内核没有提供的能耗、电量和指令字段保持缺省。
- `pmu_thread_count` 表示连续且掩码有效的线程数量。线程上限 512，每批 64。线程集合不完整或发生变化时省略进程 cycles。`cycles_reason` 记录原因，常见值有 `baseline`（缺少连续样本）、`threads_changed`（线程集合变化）、`pmu_incomplete`（PMU 匹配不完整）。已有录制缺少原因时，回放根据相邻样本、线程编号和 PMU 数量判断，证据不足时显示未知。进程有 CPU 用时或核心满载且计数为零时，详情标记计数未增长，保留实测值。collector_cpu_pct、collector_us、collector_peak_bytes 分别记录采集进程单核占用、采样耗时和峰值内存。

### 回看与报告

按原始样本顺序确定分段。录制起点、前台应用、PID、进程名称、主来源、物理刷新率变化、所选来源重新出现、缓冲区覆盖、序号不连续、采样断点均切段。时间差非正或超过 1 秒与双倍 `span_us` 中较大的值时切段。分段起点取录制起点、上一次采样时间和当前 `t_us - span_us` 的最大值。帧间隔必须为正，起点须在分段内，终点须在当前样本时刻及以前。样本详情同时列出服务原始读数和回放使用的来源、帧率，跨界间隔标记为“分段外”。

物理刷新周期为 `1000000 / hz` 微秒，帧间隔严格超过 1.5 倍周期计慢帧。错过刷新数为四舍五入后的间隔所占周期数减 1。120 Hz 下阈值为 12500 µs。用户指定目标帧率后，按目标周期独立使用相同规则，报告记录 `target_fps_source=user`。例如在 120 Hz 屏幕上指定 30 FPS，物理阈值仍为 12500 µs，目标阈值为 50000 µs。

同一分段内，帧间隔跨过前一个完整且没有该来源更新的采样区间时，标记为恢复间隔。应用首帧已有 `present` 时视为发生过更新。恢复间隔全长计入帧率、最长间隔和慢帧判定。仅凭这一标记无法区分应用主动等待、加载或阻塞。

每页最多 1200 个选中样本，页面之间沿用实际分段。帧列表每页最多 32 条，点击页码可跳转。拖动曲线读取对应原始样本，点击帧记录查看完成时间、完整间隔、错过次数及同区间的核心和线程。筛选和翻页都沿用录制起点计时。

“导出分析报告”另存 `elish.performance.report` 格式的 JSON，包含 header、footer 和 summary。`samples` 是整份文件的样本数，`selected_samples` 是选中样本数，`selection` 记录筛选条件。`frames` 按来源列出平均帧率、物理慢帧、错过刷新次数、恢复次数和总时长，以及用户指定的 `target` 统计。`slow` 和 `measured` 分别是选中范围的物理慢帧合计和有物理慢帧判定依据的采样区间数。`cycles_missing` 按原因计数，`gpu_pct_adjusted` 统计修正或复算的样本数。文件含前台应用及线程名称，分享前请注意接收范围。

## 在电脑上分析录制文件

使用 Python 3 从仓库根目录运行。`--start` 和 `--end` 使用相对录制开始的秒数，范围包含起点、排除终点。`--bundle` 和 `--pid` 可分别或组合使用，PID 0 表示前台 PID 不可用。`--source primary` 对应设备的“录制主来源”，`app`、`screen`、`compositor` 分别选择应用完成、屏幕呈现、合成完成。省略 `--source` 时分别统计每个来源的完整数据，包括同时采集的屏幕帧。

```sh
python3 -B scripts/elish-performance-app/analyze.py 记录.elishperf --source primary
python3 -B scripts/elish-performance-app/analyze.py 记录.elishperf --bundle com.bilibili.star --pid 307 --source app --target-fps 60 --start 90 --end 91 --slow-frames 慢帧.csv
```

程序先校验文件，再按帧来源计算完整间隔、平均帧率、P99、慢帧和错过的刷新次数。平均帧率等于所选帧间隔的数量除以这些间隔的总秒数。只有间隔两端都在选定范围内时才计入。`rated_intervals` 给出具备刷新率读数的间隔数量。应用完成统计写入 drawable 或提交呈现的成功命令缓冲区，同一个缓冲区只计一次。

可选的 CSV 每行对应一个达到物理或目标慢帧阈值的间隔，同时满足两项时只写一次。`missed` 记录错过的物理刷新数，`target_fps`、`target_missed` 记录指定值和错过的目标帧数，`recovery` 标记恢复间隔。`gpu_us`、`queue_us` 和 `draws` 来自该次应用完成。CPU cycles、每个核心的频率、负载和线程状态来自包含这帧的采样区间。多个慢帧可以共享一个采样区间，汇总区间数据时按 `sample_seq` 去重。程序要求使用新的 CSV 文件名。

### 触控与音频离线分析

```sh
python3 -B scripts/elish-performance-app/analyze.py 记录.elishperf --source screen --start 10 --end 25
python3 -B scripts/elish-performance-app/analyze.py 记录.elishperf --bundle com.bilibili.star --start 40 --end 150
```

JSON 仅在所选范围有相应数据时增加 `touch` 或 `audio`。旧录制缺少这些字段时仍可分析帧和处理器。两组数据来自全机，按前台应用或 PID 筛选只能限定观察时段。字段定义见[内核采样结构](../wsl/performance/ElishPerformance.h)与[采集端](Collector.mm)。

两组 `deltas` 都只累计窗口内相邻有效快照的读数之差。检查点保留连续性。录制断点、采样序号跳变、时间中断、缺失数据、计数器回退及筛选排除的样本会中断比较。空对象表示缺少可比较的读数，数值 `0` 表示观测到的增量为零。音频计数还按前台进程和主帧来源分段。

#### 触摸报告与屏幕呈现

原始 `touch.changes` 逐条记录 HID 报告，包括移动。旧录制只记录活动掩码改变或有触点开始的报告。分析结果中的 `touch.samples` 按采样时刻计数，`touch.changes` 按每条报告的 `t_us` 裁切。窗口结束后采集到的报告，只要上报时间在窗口内，也计入统计。

`single_path` 记录报告中仅有一根手指按下或移动时实际使用的 HID 触点编号。手指持续按住时编号稳定，抬起后的新接触可使用另一个编号。该字段与 `active` 中按触控控制器原始编号排列的位掩码独立。

全机触摸使用独立的 `touch.sequence`。前台应用、PID 或主帧来源改变时，只要触摸序列和所选样本仍连续，就继续累计报告和移动间隔。相邻快照重复携带的报告按序号去重。每条触摸报告只计一次，即使同时记录应用完成和屏幕呈现。

`--bundle` 和 `--pid` 按采样时的前台身份筛选。指定 `--source app`、`screen` 或 `compositor` 时只保留有该帧来源的样本，`--source primary` 随录制的主来源切换。重新进入筛选范围时从当前快照重新计算增量，首个快照中落在窗口内的报告仍逐条统计。因此截取部分录制时，`touch.deltas.reports` 与 `touch.changes` 可以不同。

`touch.by_source` 分别列出窗口中出现的触摸来源。命令行的 `--source` 仍然选择帧来源。

- `irq` 表示带有效中断时间的报告。此组的 `irq_to_hid_us` 和汇总的 `touch.irq_to_hid_us` 只统计明确标记为 `irq` 的耗时。
- `controller` 表示来自控制器且缺少有效中断时间的报告。
- `injected` 表示调试注入。`inject_to_hid_us` 记录注入到 HID 上报的耗时。调试触点使用原始编号 12，屏幕控制器使用 1 至 10，触控笔使用 11。并发输入时，完整报告保留两路触点。手指占满十个位置时终止调试手势，调试命令收到 `EBUSY`。
- `release` 表示驱动强制释放。系统累计次数见 `touch.deltas.forced_releases`。
- `unknown` 收纳缺少来源或来源未知的记录。旧录制中同名的 `irq_to_hid_us` 数值仅保存在 `unknown.reported_to_hid_us`，计时起点无法确认。

各组 `reports` 为实际记录的报告数。`active`、`began` 和 `edge` 的每一位对应一个原始触点编号。`max_active` 是最大并发触点数，`began` 是累计开始的触点数。`edge_contacts` 只累计开始时同时出现在 `edge` 和 `began` 中的触点，移动时保留的边缘标记不会重复计数。缺少边缘掩码时省略该项。

`move_reports` 统计同一来源中活动掩码非零、与前一报告相同且没有新触点开始的报告。`move_interval_us` 只计算相邻两条移动报告的正时间差。一次按下、抬起、重新开始或活动触点集合改变都会中断移动间隔计算。旧录制无法还原移动频率。

`lifts` 统计活动掩码中由活动变为清除的触点数。每次 `began` 按同一原始编号的历史归入一项。

- `initial_contacts` 表示当前连续记录内首次观察到该编号开始，包含筛选中断后首次观察到的开始。
- `retouches` 表示该编号清除后再次开始，`retouch_gap_us` 记录从抬起到再次开始的间隔。
- `restarts` 表示该编号仍处于活动状态又收到开始标记。

离线分析按调试触点和屏幕触点分别计算移动间隔与再次按下。使用控制器编号注入的旧录制仍按来源切换断开配对。报告时间未递增、录制断点、触摸序号跳变、固件复位或缓冲区覆盖（`overrun`）都会断开配对。编号可以复用，掩码只反映 HID 上报，无法单独判定手指是否实际离开屏幕、是否发生断触或游戏是否收到事件。

`touch.frames.screen` 用屏幕呈现时间匹配报告。帧关联按进程和帧来源独立分段，切换进程后清除之前等待匹配的报告。上报时间须晚于帧间隔起点且不晚于终点，间隔两端都须在窗口内。`interval_us` 是该间隔的长度，`to_frame_end_us` 是从上报到间隔终点的时间。每条报告最多匹配同一帧来源的一个间隔，`count` 为匹配数。`app` 和 `compositor` 各自独立匹配。各触摸来源的 `frames` 也使用相同规则，例如 `touch.by_source.injected.frames.screen`。时间上的重合无法证明该帧已经显示触摸结果。

`touch.deltas` 记录全机驱动计数增量。仅计算相邻快照共同提供的字段。`overrun` 表示部分报告已被覆盖，仍可通过连续快照中的累计计数读取增量。

- `reports`、`injected_reports`、`coalesced_moves` 分别记录上报、注入上报和合并移动的次数。
- `idle_read_errors` 和 `signal_read_errors` 分别记录空闲和有信号时的首次读取失败。`retries` 是重试次数，`recovered_reads` 是经重试恢复的次数。`read_errors` 记录最终失败的次数，这几项有重叠。
- `bad_reports`、`out_of_range`、`limit_clamps` 分别记录异常报告、坐标越界和坐标恰好达到上限时的修正次数。`reenters` 记录同一编号从移动变为开始的次数，`continuous_reenters` 只计其中中断序号连续且有中断时间的情况。
- `forced_releases`、`irq_gaps`、`firmware_resets`、`overflows` 和 `hid_errors` 记录强制抬起、中断间隙、固件复位、队列溢出和 HID 错误。

#### 音频提交与时间位置

`audio.samples` 按音频自己的 `t_us` 裁切。`timing_samples` 统计有效快照，要求输出运行中（`state` 最低位为 1）、采样率 `rate` 为正、写入时钟 `write_us` 有效且距音频采样时刻为 0 至 100 毫秒。暂停、采样中断和写入过期会中断累计。`audio.deltas` 包括提交 `sent`、DSP 返回 `returned`、错误 `errors`、迟交 `late`、重新同步 `resyncs` 和周期内静音段 `holes`。DSP 返回表示缓冲区的处理回执，无法据此确定扬声器发声时刻。

三个分布均按每个快照的帧位置差乘以 `1000 / rate` 换算成毫秒，保留正负号。`written_minus_timeline_ms` 表示插件写入位置相对主机音频时间线的距离，`taken_minus_timeline_ms` 表示驱动取走位置相对时间线的距离，`written_minus_taken_ms` 表示已写入和已取走位置之差。正值表示前者领先。队列中的帧数只能描述缓冲状态，测量实际声学延时还需要外部同步录音。

## 真机复验

1. 启动及重启后分别核对 `installation`、`bundle_path` 和 LaunchServices 的路径，打开“帧率监测”。断开 USB 和网络，开启悬浮窗并开始录制，切换到游戏至少 90 秒，再切换到静止页面和另一个应用。观察悬浮窗的前台名称、数值、方向、触摸穿透和锁屏隐藏。重新打开应用检查录制仍然进行。
2. 回到应用停止录制。打开“录制记录”，核对每段应用、序号、帧率来源、采样覆盖和真实硬件字段。核对无测量值时的“不可用”显示。对于已观测的慢帧，使用原始 frames 和 hz 复算。
3. 使用“存到文件”保存原始记录。通过“从文件导入”重新打开并比较样本数和校验结果。另一次录制在产生检查点后终止应用，重开后核对 session 一致、样本数持续增长，停止并取回。
4. 在 Mac 上对导出的完整文件执行以下命令，将文件路径替换为实际路径。

```sh
python3 -B scripts/elish-performance-app/verify.py "记录.elishperf"
```

# 帧率监测

在仓库根目录使用 Mac 的 Command Line Tools、Python 3.10 以上版本、sips 和 ImageMagick 7。默认选择 `.local/elish-display/mac-gpu-addon/sdks/` 下唯一的 iOS SDK，也可以传入 SDK 目录。

```sh
python3 -B scripts/elish-performance-app/build.py --verify-host
codesign --verify --strict --verbose=2 .local/scene-app/ElishPerformance.app
tar -tvf .local/scene-app/ElishPerformance.tar
```

构建持有 `scripts/elish_disk.py` 文件上的独占 flock，执行 `--dry-run --peak-mib 70`。预检通过后在 `.local/scene-app/` 编译、临时签名并逐项比对 tar 和应用包。归档根目录为 `ElishPerformance.app/`，可执行文件为 `ElishPerformance`，标识符为 `local.elish.Performance`。目标为 arm64 iPadOS 17.7.11，最低部署版本 17.0。镜像集成方负责应用注册、系统信任和本机 XPC 访问许可。

`--verify-host` 使用同一套 Objective-C 文件读写代码和 Mac 进程的实际 task_info 常驻内存，连续采集 1202 条数据。验证未封口文件、正式封口、分页和每条记录定位，随后交给独立 Python 校验程序。输出文件在 `.local/scene-app/work/`，路径随运行打印。省略这个选项可直接构建应用。

## 服务构建和镜像接入

```sh
python3 -B scripts/elish-performance-app/build.py --verify-host --verify-service
python3 -B scripts/elish-performance-app/build.py --require-bootstrap
```

`--verify-service` 在 Mac 上使用相同的采样和会话代码，读取自身真实进程信息和主机 CPU 计数。录制期间 63 秒不发客户端请求，随后按会话停止，列出记录，分块取回，再由 Objective-C 和 Python 分别校验。仅验证 Mac 本机数据通路，iPadOS 特有的认证、SpringBoardServices、IOKit 和画中画需要真机复验。

启动注册代码放入同目录 `Bootstrap.mm`，提供 `extern "C" int ElishRegisterPerformanceApp(void)`。文件存在时自动编译，使用 C++17 和 ARC。服务在启动后从独立串行队列调用，返回 0 表示成功，非零时每隔 10 秒重试。代码需要能够重复执行。使用 `--require-bootstrap` 要求注册模块存在。自检返回 registration，未编入为 -1，调用中为 -2。安装和 LaunchServices 注册由集成方实现。

`.local/scene-app/` 内包含以下文件。

- `ElishPerformance.tar` 解包到 `/private/var/ngpu/apps/`。注册程序将同一份应用安装到 `/private/var/containers/Bundle/Application/DA9B0422-7531-4F3D-8D44-81A03E709D63/ElishPerformance.app`。两处应用目录和可执行文件均要求 root 所有，模式 0755，不能有组或其他用户写权限。不要重签已构建的应用。
- `ElishPerformanceService.tar` 包含 `private/var/ngpu/bin/elish-performanced` 和 `System/Library/LaunchDaemons/local.elish.performanced.plist`，所有者 root:wheel。将 launchd 作业同步加入镜像使用的 LaunchDaemons 缓存。作业由 root 启动，配置 `RunAtLoad=true`、`KeepAlive=true`、`POSIXSpawnType=Interactive` 和 `EnablePressuredExit=false`。内存限额由镜像配置。launchd 注册 `local.elish.performanced`，后台服务通过 XPC 监听同名服务。`/private/var/run/elish-performance.state` 只保留最近的运行阶段、进程号和结果代码。
- `build.json` 记录应用和服务的 CDHash、文件 SHA-256、注册源码和内核头部摘要。把两个 CDHash 一起加入系统信任配置，确认 CS_VALID 和 CS_PLATFORM_BINARY 均成立，应用使用 mobile 身份运行。两份 `*.entitlements.plist` 为实际签名参数，构建脚本会读回比对。应用签名只申请查找本机性能服务的 Mach 名称。
- root 在真机执行 `/private/var/ngpu/bin/elish-performanced --self-check`。通过相同的本机连接和样本请求检查进程身份、应用镜像、前台识别、刷新率、内核调用以及序号。输出 JSON 只列健康信息和字段名，不能修改录制状态。非 root 或非固定路径的命令行客户端无法通过认证。

## 本机协议 2

应用通过系统域 XPC 服务 `local.elish.performanced` 访问采样进程。请求和响应各有一份 UTF-8 JSON 数据，请求最多 2048 字节，响应最多 512 KiB。客户端校验回复消息的 root 身份，服务按每条消息的 audit token、进程路径和 `csops_audittoken` 验证对端。应用必须为 uid 501 且路径完全匹配，两份可执行文件都必须与构建时写入服务的 SHA-256 相同。按 PID、设备、inode、大小、修改时间、状态变化时间缓存验证结果。命令行自检仅能调用 sample。

- `{"op":"start"}` 开始录制，重复请求返回当前会话。服务生成 UUID，返回 session、started_us、recording、samples_written、bytes 和健康信息。客户端没有文件路径或目标进程参数。
- `{"op":"status"}` 读取当前状态。`{"op":"stop","id":"会话 UUID"}` 只结束指定录制。closed 为最近关闭的编号，failure 表示写入或空间异常。
- `{"op":"sample","after":0}` 获取近期数据。后续携带上次 next 作为 after，并带上 epoch。服务按 250 毫秒采样，应用请求间隔独立可调。服务更换 epoch、next 倒退、丢样时重新分段。实时预览最多保留 240 条且不超过 4 MiB，单次预览样本主体最多 384 KiB，lost 只表示预览跳过的样本。原始文件独立追加。没有录制时，最后一次请求超过 60 秒后停止采样。
- `{"op":"list"}` 列出已结束的记录，每页最多 64 条，按 UUID 排序，非空 cursor 用作下页 after。`{"op":"read","id":"会话 UUID","offset":0}` 每次取回至多 128 KiB 原始字节，data 为 Base64。所有读操作由服务将规范 UUID 映射到私有目录，拒绝符号链接、非普通文件、非独占文件和未结束的记录。
- 录制期间允许关闭画中画、切换前台和终止客户端。若 daemon 自身被系统终止，已写入的完整行可恢复，重启后可以从历史取回。daemon 重启后不会自动重新开始录制。文件写入前和录制期间检查可用空间，保留 128 MiB。应用取回后保留服务原件。

## 显示与音频

在主界面进入“显示诊断”，横竖屏分别记录 UIScreen、UIWindowScene、window、safe area、图层像素比例和显示方向。应用声明单场景、四个方向、UILaunchScreen 和允许分屏。只有诊断页创建与窗口同大的 CAMetalLayer，直接读取 drawable.texture.width 和 height，并标明它的来源。诊断图层不提交显示帧。不能用这些值替代游戏内部渲染分辨率。

悬浮窗独立启用，使用真实指标绘制 AVSampleBufferDisplayLayer。普通录制不激活音频会话。画中画使用 mixWithOthers，不播放音轨，不启用 duckOthers，系统未保留混音设置时取消画中画。系统画中画区域接收自己的触摸，可移动或靠边隐藏。诊断页可读取当前音频类别、混音、是否降低其他音量和其他音频播放状态。

## 开放格式 elishperf v1

服务原件位于 `/private/var/db/elish-performance/`，目录模式 0700，文件模式 0600。取回后保存在应用的 `Documents/Recordings/`。一次录制对应一个扩展名为 `.elishperf` 的普通文件。UTF-8 JSON Lines，无 BOM，每行一个 JSON 对象，含末行在内全部以 LF 结束。每行包含 LF 最长 2 MiB。使用标准 JSON 库逐行读取。对象键顺序没有语义。计数器、时间和序号按整数处理，避免经由低精度浮点数转换。

- 首行 `record=header`。固定 `format=elish.performance.recording`、`format_version=1`。设备信息保存在 `device`，包括机型、系统版本、内核版本和采样周期。开始时刻为 `session.started_utc` 和 `session.started_us`。时基为 `timebase.name=CLOCK_UPTIME_RAW`、`timebase.unit=microseconds`。UTC 使用含毫秒的 ISO 8601。开机时钟只用于同一设备同一次开机期间的时间计算。
- 数据行 `record=sample`。读取 `row["sample"]` 得到完整服务对象，保留扩展字段。仅记录 t_us 不早于录制起点的样本。原始 frames 里可能含跨起点帧。样本相对秒数为 `(t_us - session.started_us) / 1000000`。
- 检查点 `record=checkpoint`。含 `t_us`、累计 `samples` 和该行起始字节偏移 `bytes`。收到新样本且距上次检查点达到 1 秒时追加并 fsync。文件首行、断点和结束行也同步到磁盘。写入或同步失败立即停止并显示错误。
- 断点 `record=break`。含服务观察时间 `t_us`、序号 `next`、明确丢失数 `lost` 和原因 `reason`。sampling_gap 记录定时器中断，实际跨度保存在下一条样本 gap_us。disk_reserve、daemon_shutdown、invalid_sample 表示服务主动结束。只有明确的已知丢失才计入 lost，离线分析还应检查时间和断点。
- 末行 `record=footer`。含 `ended_utc`、`ended_us`、`duration_us`、`samples`、`lost_total`、`bytes` 和 `sha256`。duration_us 等于 ended_us 减 started_us。bytes 是结束行之前的字节总数。SHA-256 对这段原始字节直接计算，含每行 LF，输出小写十六进制。结束行本身不参与计算。校验时不能重新序列化。
- 中断文件可能没有 footer。应用只回看完整且有效的行，忽略文件尾部缺少 LF 的残行，明确标出中断。完整行解析失败、版本不符、尾部校验失败或末行之后还有数据时拒绝读入。校验工具只接受正常封口文件。校验通过说明文件结构和内容一致，采样覆盖范围还需要检查断点、序号和时间。

### 原始样本

`seq` 和 `t_us` 为定位必需的整数。其他字段在不可用时省略。缺省与实测零值需要区分。样本时间、帧完成时间均为 CLOCK_UPTIME_RAW 微秒。时间差字段单位为微秒。

- `span_us` 表示采样区间长度。`bundle`、`process`、`pid` 描述前台身份。
- `hz` 为当时的物理刷新率。`fps` 的来源由 `fps_source` 区分，app 表示应用实际完成，screen 表示屏幕呈现，compositor 表示合成完成。缺少来源时单独显示。报告按来源计算有数据区间的 FPS 算术平均值。
- `jank`、`missed` 为服务区间计数。`frames` 每项为 `[完成时间_us, 间隔_us]`，包括超长间隔。
- `cpu_pct` 为全机 0 到 100%。`app_cpu_pct` 以单个核心 100% 为基准，可超过 100%。`cycles`、`instructions` 为进程区间增量。`cores` 每项可含 `id, pct, mhz, cycles`。
- `gpu_pct, gpu_mhz, gpu_us, queue_us, draws` 分别表示 GPU 负载百分比、频率、平均执行时间、等待时间和绘制次数。
- `temp_c, battery_pct, power_mw, rss_mb` 分别表示芯片温度、电量百分比、功耗和进程常驻内存。
- `threads` 每项可含 `tid, name, pct, cpu_us, cycles, state`。核心频率和线程负载的概览曲线取当前样本中有测量值的最大值，详情保留逐项数据。

- `app_sequence`、`screen_sequence` 和 `app_frames`、`screen_frames` 分别来自应用成功完成记录和屏幕呈现记录。frames 选用当前来源。环形缓冲区被覆盖时使用 app_overrun 或 screen_overrun 标明数量。present 数组保留各次完成的 t_us、flags 和按有效位提供的 queue_us、gpu_us、draws。
- `thermal_c` 保存两组温度，temp_c 取其最高值。busy_ticks 以 19.2 MHz 计数，submit_count、submit_phases_ns 为累计值。内核没有提供的能耗、电量和指令字段保持缺省。
- `pmu_thread_count` 表示连续且掩码有效的线程数量。线程上限 512，每批 64。线程集合不完整或发生变化时省略进程 cycles。collector_cpu_pct、collector_us、collector_peak_bytes 分别记录采集进程单核占用、采样耗时和峰值内存。

### 回看与报告

切换前台、帧率来源或刷新率变化、序号不连续、时间断点、录制开始、服务丢样与重启均分段。时间差非正或超过 1 秒与双倍 span_us 中较大的值时切断曲线。每段只计算起点和终点都在段内的帧。当前刷新周期为 `1000000 / hz` 微秒，帧间隔严格超过 1.5 倍周期计慢帧。错过刷新数为四舍五入后的间隔所占周期数减 1。无刷新证据时不根据时间差制造帧。原始服务计数保留在样本详情。缺少逐帧数据时只能展示有效区间的服务计数。

每页最多 1200 个样本，页面之间沿用实际分段。拖动曲线读取对应原始样本，点击慢帧查看完成时间、间隔、错过刷新次数及同区间的核心和线程。右上角分享和“存到文件”导出原始记录。“分享分析报告”另外生成 `elish.performance.report` 格式的 JSON，包含 header、footer 和 summary。报告的 `measured` 是有慢帧判定依据的区间数。文件含前台应用及线程名称，分享前请注意接收范围。

## 真机复验

1. 在本机服务可用的镜像上打开“帧率监测”。断开 USB 和网络，确认已连接。开始录制，关闭画中画，切换到游戏至少 90 秒，再切换到静止页面和另一个应用。重新打开应用检查录制仍然进行。另行开启画中画检查游戏音频、窗口外触摸和旋转。
2. 回到应用停止录制。打开“录制记录”，核对每段应用、序号、帧率来源、采样覆盖和真实硬件字段。核对无测量值时的“不可用”显示。对于已观测的慢帧，使用原始 frames 和 hz 复算。
3. 使用“存到文件”保存原始记录。通过“从文件导入”重新打开并比较样本数和校验结果。另一次录制在产生检查点后终止应用，重开后核对 session 一致、样本数持续增长，停止并取回。
4. 在 Mac 上对导出的完整文件执行以下命令，将文件路径替换为实际路径。

```sh
python3 -B scripts/elish-performance-app/verify.py "记录.elishperf"
```

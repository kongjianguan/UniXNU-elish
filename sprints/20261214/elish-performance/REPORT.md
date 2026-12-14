# Elish 游戏显示和帧率监测真机验证

2026 年 12 月 14 日在小米平板 5 Pro `551038f4` 上运行 iPadOS 17.7.11 `21H461` 和邦多利 10.1.3 build 32。`perf16` 至 `perf31` 采用 420 秒看门狗，从 `perf32` 开始的临时镜像为连续登录测试预留了 480 秒。`evidence.json` 记录镜像、内核、原始采集、截图及录制的 SHA-256。原始目录为 `.local/gfx-hil/` 下以场景名命名的子目录。各目录中的 `boot.log` 记录了启动前和自动返回后的设备标识，`console.log` 包含逐帧事件，`requests.jsonl` 记录了每次操作对应的文件。

## 字形

`perf20-panel-engine-replay` 的标题页中，游戏为 256 × 256 的 A8 纹理上传初始填充值，抽查结果中只出现 `0xcd`。Metal 桥接层接入带 `options` 的缓冲区与纹理复制方法，`MTLBlitOptionNone` 复用已有复制操作。`perf21a-font-panel-engine-replay` 的标题页在 198 次复制后抽查到 241 个灰度值，登录页在 202 次复制后抽查到 256 个灰度值。`028.png` 和 `035.png` 可读到健康提示、版本号和版权信息。`perf22-panel-engine-replay` 复核相同界面。

![标题页文字](title-text.png)

![账号登录页下方文字](login-text.png)

## 画面比例

用 UnityPy 解码安装包中 `sharedassets0.assets` 的第 25 号纹理 `tex_end_effoff`，尺寸为 2048 × 1602。将设备的 `028.png` 和 `035.png` 逆时针旋转 90 度，在灰度图上提取 SIFT 特征，取最近两个匹配距离之比小于 0.7 的点。用 RANSAC 拟合二维仿射变换，允许的重投影误差为 2 像素。两个坐标轴的缩放率分别取变换矩阵前两列的长度。

`perf25` 至 `perf28` 的 8 张截图中，拟合通过的匹配点为 1481 至 1709 个，横向跨度至少 1267 像素，纵向跨度至少 776 像素。横纵缩放比在 1.000046 至 1.000181 之间。`perf28` 登录截图的横向、纵向缩放率分别约为 0.9154、0.9152，偏移量约为 −297、−241 像素。游戏截取原图中间一部分显示，原图四周超出屏幕边界。

四次登录截图均为 1280 × 800，登录框为 320 × 320，两个圆形图标均为 34 × 34。将 `031.json` 中“下一步”按钮的坐标按截图方向旋转后，左上角为 (500, 364)，宽高为 280 × 48，与像素检测一致。截图验证范围到系统输出缓冲区为止。手机视频中的拍摄角度、反光和屏幕边缘缺失限制了面板物理比例的测量精度。

`perf25` 至 `perf30` 另有 6 组竖屏监测应用的 `017.png` 和 `018.json`。在 400 × 640 的截图中，分别测量 CPU、GPU 圆环外沿的连通区域，12 个圆环均为 65 × 65 像素。“停止录制”按钮为 180 × 23 像素，控件树为 360 × 46 点。`perf12-native/088.png` 的横屏诊断显示窗口为 1280 × 800 点，显示比例为 2，图层纹理为 2560 × 1600 像素。

## 帧率与显示

### 连续 300 秒账号登录

`perf32-duration-engine` 的 `012.json` 和 `018.json` 均记录了游戏进程 305 的 34 个控件，包括手机号提示和“下一步”。`014.png` 和 `017.png` 分别记录了开始和结束时的画面。两张截图相对原图的横纵缩放比分别为 1.000148 和 1.000124。`requests.jsonl` 中第 15、16 条请求分别是测量开始与结束，两条请求之间由设备独立采集。测试时 USB 线仍连接，串口持续接收设备日志。

`console.log` 中的 `c3-window` 覆盖 236921883 至 537532858 微秒，持续 300.610975 秒。应用完成帧的 23681 个有效间隔给出 **78.779 FPS**，平均 12.694 毫秒，P99 为 20.156 毫秒，最长 66.093 毫秒。以 120 Hz 的 1.5 个刷新周期为慢帧阈值，超过 12.5 毫秒的有 9672 个，按每个间隔错过的刷新周期累加得到 9829 次。录制中的屏幕呈现率为 78.784 FPS。串口独立记录 23683 次显示请求完成，间隔超过 50 毫秒的有一次。

设备完整录制持续 357.559 秒，1431 个样本和 314 个校验点，中断与丢失均为零。登录区间的 1203 个样本全部属于同一游戏进程，均有八个核心的周期和 GPU 负载。最多同时读到 79 个线程，采集耗时 P99 为 13.454 毫秒。登录区间内 CPU 用时至少 100 毫秒且读到计数的 1920 条线程记录中，零周期和折算频率超过 3.3 GHz 的记录均为零。含启动阶段的全部游戏样本中有一条周期偏高。应用打开前 `004.txt` 的 `monitor-check` 返回 `exit=4`，当时 `foreground=false`。

GPU 忙碌率为 95.748%。游戏提交的 GPU 阶段平均用时 7.801 毫秒。`gestures.trace` 的合成阶段中，旋转读入平均 1.005 毫秒，全屏绘制 2.235 毫秒，旋转写回 1.058 毫秒。硬件记录 `hdr 5 0 1` 表示游戏的 HDR 目标使用 `ShaderRead | RenderTarget`、共享存储和单重采样。完整启动直接显示 26884 次，显示复制、GPU 故障、GPU 重启和 SMMU 故障均为零。设备于 12:00:42 自动返回，Mac 重新确认 `551038f4`、`elish` 和 `18d1:d00d`。

```sh
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf32-duration-engine/6B18807A-7580-4AAD-8D75-9E16DA97F24A.elishperf --bundle com.bilibili.star --pid 305 --source app --target-fps 120 --start 50.630006 --end 351.240981
python3 -B scripts/elish-run-metrics.py .local/gfx-hil/perf32-duration-engine/console.log --budget gpu_faults=0
```

在录制的第 51.882749 秒，应用完成间隔达到 66.093 毫秒，错过 7 次刷新。该帧 GPU 阶段耗时 8.134 毫秒，排队 0.264 毫秒，绘制 20 次。覆盖此帧的样本 253 持续 255.178 毫秒，应用累计 580375155 个 CPU 周期，三个核心组的频率为 1171、1766、2265 MHz，GPU 为 670 MHz、忙碌率 75.44%，记录了 79 个线程。`login-spike.csv` 中该秒的 39 条慢帧已逐条核对原始帧时间、CPU 周期、核心、线程、GPU 时间、排队及绘制次数。

```sh
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf32-duration-engine/6B18807A-7580-4AAD-8D75-9E16DA97F24A.elishperf --bundle com.bilibili.star --pid 305 --source app --target-fps 120 --start 51.4 --end 52.4 --slow-frames .local/gfx-work/slow-51.csv
```

`perf33-duration-engine` 在相同登录控件下连续测量 300.604 秒。应用 79.739 FPS，平均间隔 12.541 毫秒，P99 为 19.565 毫秒，慢帧 8866 个，GPU 忙碌率 97.269%。1203 个登录样本均有八个核心的周期和 GPU 负载。采集耗时 P99 为 10.954 毫秒。整轮直接显示 27111 次，GPU 和 SMMU 故障均为零。

`perf34-duration-engine` 连续测量 300.598 秒。应用 79.225 FPS，平均间隔 12.622 毫秒，P99 为 20.039 毫秒，慢帧 9767 个，GPU 忙碌率 95.088%。游戏的共享 HDR 目标通过命令队列处理 CPU 复制，`gm` 记录的主绘制标记为 `00d00100`，含 UBWC 位。游戏 GPU 阶段平均用时 7.606 毫秒，旋转读入、全屏绘制和旋转写回平均分别为 1.019、2.261、1.063 毫秒。GPU 与 SMMU 故障均为零，串口末次 `c3-display` 记录在第 33457 行截断，整轮计数一致性检查失败。

```sh
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf33-duration-engine/F290A10B-A022-489E-BA2C-D22753635485.elishperf --bundle com.bilibili.star --pid 305 --source app --target-fps 120 --start 50.897733 --end 351.501754
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf34-duration-engine/9C5113F5-77C7-468D-B7B4-46894232989A.elishperf --bundle com.bilibili.star --pid 300 --source app --target-fps 120 --start 50.815796 --end 351.413640
```

### 天气与桌面组件集成后的账号登录

`perf44-duration-confirm-engine` 复用 `gfx-perf44`，启动前复核 220 个输入。镜像 SHA-256 为 `cf95ccdfb0b7ad81e751fe364d370bd97c2e0f032717ad64b1d71d8c76935923`。`004.txt` 的首次健康检查返回 `exit=4`，`006.json` 确认开始录制。`011.json` 仍有 Loading。`012.json` 与 `018.json` 均为游戏进程 310，包含 34 个控件，手机号提示和“下一步”按钮可见。两个窗口标记之间没有调试命令。登录开始和结束的截图 `014.png`、`017.png` 横纵缩放率之比分别为 1.000196 和 1.000081。[登录数据与逐分钟统计](login-300s.json)

串口区间为 658834529 到 959456775 微秒，共 300.622246 秒。录制中有 23230 个完整应用帧间隔，平均 12.940 毫秒，P99 为 20.522 毫秒，最长 28.675 毫秒。应用帧率为 **77.278 FPS**，屏幕呈现为 **77.275 FPS**。以 120 Hz 为目标，离线复核读到 9901 个慢帧，错过 10097 次刷新。五个完整分钟的应用帧率依次为 76.407、72.837、77.888、79.508 和 79.710 FPS。`REL-BANGDREAM-120` 要求应用达到 116 FPS、均值不超过 8.6 毫秒、P99 不超过 12 毫秒，本次三项均未达到。

GPU 在登录区间的 1203 个样本中均为 670 MHz，忙碌率 93.263%。游戏 GPU 阶段平均 7.670 毫秒。旋转读入、全屏绘制和旋转写回的 GPU 均值分别为 1.027、2.260 和 1.056 毫秒。两个片内温度测点中的较高值为 73.6 至 82.2°C。CPU 频率随温控调整。登录区间的 1203 个样本都读到八个核心的周期，最多 80 个线程。单次 CPU 用时达到 100 毫秒且有周期计数的 1402 条线程记录都大于零，折算频率均低于 3.3 GHz。整个游戏进程采集期间另有 22 条核心记录负载至少 99% 且周期为零，保留原始读数。

设备录制 357.782 秒，1432 个样本和 312 个校验点，中断与丢失均为零。完整启动直接显示 26531 次，GPU 和 SMMU 故障均为零。`console.log` 记录了 480 秒看门狗到期，`boot.log` 核实 526.6 秒自动返回 fastboot，USB 标识为 `551038f4`、`elish`、`18d1:d00d`。

```bash
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf44-duration-confirm-engine/92E30A71-C29F-4C2A-9BD7-6BC5D31F0AA5.elishperf --bundle com.bilibili.star --pid 310 --source app --target-fps 120 --start 52.742528 --end 353.364774
```

### 横屏合成模式复核

`perf45-panel-engine-replay`、`perf46-panel-engine-replay` 和 `perf47-panel-engine-replay` 使用同一内核，分别核对了加载时的驱动选项、Turnip 的选择条件和 Metal 的编码线程。每次测量都在账号登录界面停留，开始和结束时同一游戏进程均显示 34 个控件和可见的“下一步”按钮。应用间隔取自 `.elishperf` 的 `app_frames`，屏幕间隔取自 `screen_frames`。设备先后录制 1097、790 和 792 个样本，中断和丢失均为零。[三轮原始文件索引、哈希和统计](composition.json)

| 场景 | 登录秒数 | 应用 FPS | 屏幕 FPS | 应用 P99 毫秒 | GPU 忙碌率 | 片内存合成次数 | 合成均值毫秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| perf45 | 35.191 | 80.791 | 80.804 | 19.264 | 96.758% | 2843 | 2.216 |
| perf46 | 68.069 | 79.739 | 79.753 | 19.926 | 96.373% | 5428 | 2.245 |
| perf47 | 68.074 | 77.121 | 77.148 | 21.365 | 94.955% | 5250 | 2.211 |

`gestures.trace` 的第 7 类记录中，`b` 低八位由 Turnip 实际选定的模式写入。三轮共 13521 次登录页绘制均为 GMEM，全部标记 UBWC 和单图元顺序要求。有效 GPU 起止时间分别有 2842、5425 和 5249 对。`perf47` 中没有第 34 类编码范围记录。设备读回的 Metal 程序、Turnip 库、`gpu-build.json` 和打包清单逐字节摘要一致。三轮均无法给出系统内存模式的实测成本。正式绘制沿用 `perf44` 的选择逻辑，`frame-window.py` 按实测模式统计各自的耗时。

`perf46` 与 `perf47` 各执行六组 520 毫秒的双向横屏滑动。检查 `pages.png`，每次都到达预期页面。只取完整处于手势内的桌面屏幕间隔，按总间隔数除以总时长计算帧率。从第二页返回首页分别为 80.607 和 80.481 FPS，最长间隔中位数分别为 25.030 和 16.889 毫秒，最差分别为 25.053 和 25.022 毫秒。从首页滑到第二页分别为 61.675 和 62.974 FPS，最差分别为 41.625 和 41.632 毫秒。

三轮启动录制前的首次健康检查均返回 `exit=4`。`perf45` 的第 31 条 USB 请求超时，随后经 EDB2 重新读取前台和控件树，再开始登录测量。该轮未采集桌面手势。`perf46` 的第 103 条查询确认磁盘上没有额外的 Turnip 选项文件。三轮中 CPU 用时至少 100 毫秒且读到周期的游戏线程记录，分别有 2、2、0 条零周期和 2、3、0 条折算频率高于 3.3 GHz。三次启动均达到 480 秒看门狗时限，GPU 和 SMMU 故障为零，自动回到 `551038f4`、`elish`、`18d1:d00d`。

复核时在仓库根目录执行以下命令。将 `scene` 设为相应的场景名。输出中的 `render_modes` 统计与指定尺寸相符的合成，应用帧率由录制文件独立计算。

```bash
scene=perf47-panel-engine-replay
capture=".local/gfx-hil/$scene"
.local/elish-display/.pixvenv/bin/python -B drivers/AdrenoMetal/bridge/frame-window.py "$capture/gestures.trace" "$capture/composition.windows.json" -o "$capture/composition.frames.json"
python3 -B scripts/elish-performance-app/verify.py "$capture"/*.elishperf
python3 -B scripts/elish-run-metrics.py "$capture/console.log" --budget gpu_faults=0 --json "$capture/metrics.json"
```

### 版本测量

测试通过控件树识别手机号输入框和下一步按钮。登录测试停留在输入手机号之前。下表使用相邻应用完成时间计算帧率，屏幕列取面板提交完成事件。每个区间的两个端点均在对应场景内。

| 场景 | 标题应用 FPS | 登录时长（秒） | 登录应用 FPS | 登录屏幕 FPS | 登录应用 P99（毫秒） |
| --- | ---: | ---: | ---: | ---: | ---: |
| `perf17-replay` | 29.125 | 30.062 | 30.002 | 31.764 | 41.766 |
| `perf18-engine-replay` | 54.766 | 130.080 | 56.657 | 56.658 | 36.882 |
| `perf19-panel-engine-replay` | 55.159 | 68.083 | 56.974 | 56.957 | 39.361 |
| `perf20-panel-engine-replay` | 61.687 | 68.072 | 66.756 | 66.746 | 24.687 |
| `perf21a-font-panel-engine-replay` | 59.469 | 68.072 | 66.796 | 66.801 | 24.517 |
| `perf22-panel-engine-replay` | 62.523 | 68.062 | 65.693 | 65.694 | 22.790 |
| `perf23-panel-engine-replay` | 61.103 | 68.082 | 64.898 | 64.892 | 26.532 |
| `perf24-filter-panel-engine-replay` | 61.782 | 68.063 | 60.784 | 60.778 | 27.662 |
| `perf25-panel-engine-replay` | 64.712 | 68.078 | 71.817 | 71.811 | 27.134 |
| `perf26-filter-panel-engine-replay` | 68.898 | 68.053 | 72.345 | 72.346 | 23.287 |
| `perf27-panel-engine-replay` | 74.954 | 68.079 | 80.000 | 80.004 | 19.288 |
| `perf28-panel-engine-replay` | 70.390 | 68.067 | 71.858 | 71.849 | 21.221 |
| `perf29-panel-engine-replay` | 73.833 | 68.058 | 79.688 | 79.685 | 19.160 |
| `perf30-panel-engine-replay` | 72.072 | 68.066 | 79.350 | 79.342 | 19.885 |
| `perf35-panel-engine-replay` | 75.260 | 68.087 | 80.577 | 80.568 | 19.397 |

`perf17` 打开悬浮窗并使用游戏原有的 30 Hz 请求。其后各次关闭悬浮窗，Unity 显示链接请求 120 Hz。`perf20` 通过设备支持查询和页表读回后，让 GPU 按命令顺序更新页表。`perf22` 的两轮缓存一致性自检均匹配 4 个值，4 次映射和 4 次提交走过一致性路径。合成提交调用平均耗时从 `perf19` 的 9.213 毫秒降至 `perf20` 的 4.207 毫秒，再降至 `perf22` 的 0.865 毫秒。`perf22` 登录期间 GPU 忙碌率达到 99.83%。

`perf21a` 在登录采集后发生一次 USB 状态查询超时，局域网取回的录制有 817 个样本、176 个校验点，校验通过。整轮结束时接受 12769 帧、完成 12768 帧，计数一致性检查失败。`perf22` 的整轮检查通过，直接显示 11893 次，GPU 故障、重启、SMMU 故障及显示复制均为零。`perf32` 达到 300 秒时长要求，帧率、平均间隔和 P99 仍未达到至少 116 FPS、至多 8.6 毫秒和至多 12 毫秒的验收条件。有效画面去重及真实谱面仍需单独验收。

`perf27` 最末一条 `c3-display` 串口记录在第 18640 行截断，整轮计数一致性检查失败。登录时间段内有 5445 个应用间隔和 5445 个屏幕间隔。`perf28` 整轮检查通过，直接显示 11865 次，GPU 故障、重启和 SMMU 故障均为零。两轮均由看门狗自动返回 fastboot。

`perf29` 整轮校验通过，直接显示 12773 次，GPU 忙碌率为 97.18%。`perf30` 的末条 `c3-display` 记录在第 18440 行截断，整轮计数一致性校验失败。`perf31-duration-engine` 在 `015.json` 中仍显示 `Loading`，该轮没有登录统计区间。录制含 184 个样本，丢失计数为零。

`perf35` 的账号登录区间为 609983075 至 678070092 微秒。5485 个应用完成间隔平均为 12.410 毫秒，最长 25.181 毫秒。GPU 忙碌率为 97.231%，游戏 GPU 阶段平均 7.703 毫秒。旋转读入、合成绘制和旋转写回平均分别为 1.007、2.243、1.059 毫秒。标题和登录截图的横纵缩放比分别为 1.000075 和 1.000165。

`perf35` 的 `007.txt` 在应用启动前返回 `exit=4`，当时 `foreground=false`。本机录制共 789 个样本，中断与丢失均为零。595 个游戏样本均有八个核心的周期，591 个含 GPU 负载。采集耗时 P99 为 20.087 毫秒。`099.json` 记录了打开显示诊断的按键操作，`100.png` 显示屏幕上限 120 Hz、窗口 1280 × 800 点、实际绘制纹理 2560 × 1600 像素，`101.json` 含 47 个控件，`103.txt` 返回 `exit=0`。

`perf35` 在关闭 USB 前等待最后一次日志传输。第 480 秒的 `c3-gui`、`c3-display`、`c3-boot` 和看门狗到期记录均完整。接收和完成各 12764 帧，其中直接显示 12762 帧，空白 2 帧，显示复制、拒绝、GPU 故障、GPU 重启和 SMMU 故障均为零。12:49:21 自动返回 fastboot，设备为 `551038f4`、`elish`、`18d1:d00d`。

`perf36` 的 `030.png` 显示 12 月 14 日 13:00 至 15:00 例行维护。`031.json` 中只有 8 个控件。`perf36` 和 `perf37` 的标题区间分别为 74.321 和 71.871 FPS。两次测试均无账号登录计时区间。

![真机显示的维护时间](maintenance.png)

## 桌面

每个方向滑动 6 次，每次 520 毫秒。`swipes.json` 使用设备实际的 `start_us` 和 `end_us` 截取手势区间，`pages.png` 保存每次滑动后所在页面。下表按照串口 `c3-swap-us` 的 `done` 时间统计显示请求完成次数。驱动允许提前完成请求，录制文件的 `screen_frames` 另取显示控制器确认切换缓冲区的时间。

| 场景 | 首页到第二页 FPS | 第二页回首页 FPS | 返回时最长间隔（毫秒） |
| --- | ---: | ---: | ---: |
| `perf19-panel-engine-replay` | 47.556 | 51.495 | 59.110 |
| `perf20-panel-engine-replay` | 49.551 | 51.811 | 55.091 |
| `perf22-panel-engine-replay` | 50.464 | 53.976 | 59.123 |
| `perf23-panel-engine-replay` | 56.262 | 60.743 | 47.170 |
| `perf24-filter-panel-engine-replay` | 57.854 | 61.389 | 49.925 |
| `perf25-panel-engine-replay` | 65.511 | 69.378 | 51.599 |
| `perf26-filter-panel-engine-replay` | 66.763 | 70.356 | 42.403 |
| `perf27-panel-engine-replay` | 57.231 | 58.811 | 61.075 |
| `perf28-panel-engine-replay` | 67.301 | 69.301 | 44.875 |
| `perf29-panel-engine-replay` | 65.546 | 69.003 | 51.970 |
| `perf30-panel-engine-replay` | 64.898 | 67.738 | 58.439 |
| `perf35-panel-engine-replay` | 65.190 | 69.690 | 58.094 |
| `perf36-waits-panel-engine-replay` | 66.776 | 73.179 | 47.697 |
| `perf37-home-waits-panel-engine-replay` | 63.606 | 69.952 | 64.440 |

`perf20` 六次返回的最长间隔均发生在手势开始后 192.6 至 210.6 毫秒。最后一次返回时，相邻合成命令创建时间相差 49.743 毫秒，随后全屏绘制次数由一次增至两次。

`perf25` 至 `perf30` 共 36 次返回。各次显示请求完成的最长间隔中位数为 41.663 毫秒，26 次出现在手势开始后 180 至 220 毫秒。34 次最长间隔与合成完成最长间隔的起点相差至多 1 毫秒。对应合成命令的创建间隔中位数为 41.683 毫秒，帧就绪到显示请求完成的时差中位数为 0.057 毫秒。反向的 36 次滑动中，最长间隔中位数为 33.783 毫秒，发生时刻中位数为手势开始后 49.981 毫秒。

按 `gestures.trace` 中类型 23 的创建时间 `t0` 关联类型 27 的来源 `t1`。取 `a=1` 的来源记录，查找 256 × 256、544 × 256、544 × 544、544 × 800 图层。36 次返回中，首次匹配均位于最长合成间隔结束后的第 3 至 19 帧。`evidence.json` 的 `page_peak` 保存了合成间隔、帧序号和这些图层的采样次数。尺寸只能用于筛选候选图层，组件准备内容时占用的 CPU 时间尚未单独测量。

### 小组件与返回首页时的停顿

`perf36` 和 `perf37` 每次各执行 24 次横屏滑动。两个方向各有 3 次 320 毫秒、6 次 520 毫秒、3 次 820 毫秒的手势。`probe-pages.png` 保存每次滑动结束的桌面。合成命令提交后 15 毫秒未看到新的横屏提交时，读取提交线程的运行状态。连续等待时约每 3 毫秒采集一次，最长跟踪至提交后 75 毫秒。类型 32 保存采样时刻、对应的提交时刻、线程号、运行状态和调用位置编号。类型 33 保存模块名、相对偏移和可用的符号名。

`perf36` 的 12 次返回中，每次取相邻合成完成时间差最大的一对帧。从前一帧提交到下一帧创建有 85 个线程样本，77 个处于等待状态，全部位于 `CFRunLoopRunSpecific` 经 `mach_msg` 等待消息的位置。`perf37` 同一位置有 75 个等待样本。两轮这些区间内，合成线程记录的 `waitUntilCompleted` 和 `waitUntilScheduled` 调用数均为零。

`perf37` 通过系统布局的主屏幕标识和唯一可执行路径确认 SpringBoard 进程 27。`034.txt` 的 41 个线程均有时间增量和周期计数，`035.txt` 确认进程路径，滑动后的 `132.txt` 有 29 个线程。录制持续 207.021 秒，830 个样本，179 个校验点。桌面有 268 个样本，255 个含进程周期，另外 13 个分别为 1 个起始样本、10 次线程变化、2 次周期读取不全。导出后逐条核对 1326 条屏幕慢帧的完成时间、间隔、进程周期、核心及线程数据，其中包括手势之间的静止时间。

把 `city/service-logs.jsonl` 的 `machTimestamp` 按本次启动的时间基准 `625/12` 换算为纳秒。SpringBoard 的 UIKit 触控分发事件来自线程 344。12 次返回各有一次 News 和一次日历进入可见范围后出现的 ImageIO 行宽记录，分别对应 520 × 520 和 520 × 240 的图片，块行宽为 2112 字节，临时行宽为 2080 字节。12 次返回有 11 次最长屏幕呈现间隔覆盖了这类记录，反向 12 次为零。另有 9 次天气图片记录。

以 `back3` 为例，News 在手势开始后 189.939 毫秒进入可见状态，208.060 毫秒时出现图片行宽记录。最长屏幕呈现间隔从 197.001 毫秒开始，持续 41.645 毫秒。结束时刻为录制第 85.896216 秒。覆盖该帧的样本 388 长 255.450 毫秒，进程累计 560273800 个 CPU 周期，主线程使用 195.092 毫秒和 424297445 个周期。三个频率域为 1708、2342、2841 MHz，GPU 670 MHz，忙碌率 52.54%。

```sh
python3 -B drivers/AdrenoMetal/bridge/frame-window.py .local/gfx-hil/perf37-home-waits-panel-engine-replay/gestures.trace .local/gfx-hil/perf37-home-waits-panel-engine-replay/probe-windows.json -o .local/gfx-work/home-waits.json
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf37-home-waits-panel-engine-replay/7720A012-7BF5-46E2-81B8-F4229EB435ED.elishperf --bundle com.apple.springboard --pid 27 --source screen --target-fps 120 --slow-frames .local/gfx-work/home-frames.csv
```

### 相邻页复用与屏幕呈现

以下数据来自设备保存在 `.elishperf` 中的屏幕缓冲区切换时刻。每轮做 24 次手势，每个方向的 520 毫秒手势有 6 次。仅计入两个端点均在手势内、且桌面在前台的完整帧间隔。帧率为间隔个数除以累计时长。每次手势取最长间隔，再求 6 次的中位数和最大值。`c3-swap-us` 的 `done` 允许提前完成，该记录用于核对显示请求。

| 520 毫秒手势 | 第二页返回首页 FPS | 最长间隔中位数（毫秒） | 最长间隔最大值（毫秒） | 首页进入第二页 FPS |
| --- | ---: | ---: | ---: | ---: |
| `perf37` 原有桌面 | 74.776 | 41.683 | 58.462 | 67.714 |
| `perf38a` 保留相邻图标页 | 58.626 | 75.053 | 150.019 | 64.086 |
| `perf39` 缓存预览图，串口校验失败 | 68.566 | 45.847 | 58.371 | 63.768 |
| `perf40` 相邻图标页复用小组件视图 | 88.661 | 16.769 | 25.010 | 70.380 |

`perf39` 的 USB 请求超时后，经 EDB2 完成滑动和录制。预览图读取 7 次，命中 46 次，手势期间主线程的 ImageIO 行宽记录降至 2 条，仍有 60 次创建小组件视图控制器的记录。本机文件有 1004 个样本，记录中断与丢失均为零。串口显示窗口校验失败，原始错误见该场景的 `metrics.json` 和 `evidence.json`。

`perf40` 在普通桌面图标页中保留一页相邻内容，同时扩展小组件视图控制器的生命周期。桌面在 24 次滑动期间创建小组件视图控制器的记录从 60 次降到 0 次，ImageIO 行宽记录从 33 次降到 0 次。320 毫秒和 820 毫秒返回手势的最长间隔中位数分别为 16.764 和 16.763 毫秒。首页进入第二页的 520 毫秒手势仍有 41.677 毫秒的中位数。该场景仍有超过 120 Hz 单帧预算的间隔。

![两轮各 12 次回划与第四次 520 毫秒回划的逐帧数据](desktop-frames.png)

`perf40-widget-home-waits-panel-engine-replay` 的 `probe-pages.png` 记录了每次滑动的终点。12 张首页截图中，时钟区域相邻两张均有像素变化。`007.txt` 在主屏幕被遮挡时返回 `exit=4`，`034.txt` 和 `132.txt` 识别出桌面进程 27。录制 206.796 秒，828 个样本、179 个校验点，无中断和丢失。按进程筛选后，`desktop-slow.csv` 中 1490 条慢帧与原始录制逐条一致。游戏的高负载线程样本中有 1 次零周期、2 次折算频率偏高。480 秒看门狗到期，直接显示 7573 次，GPU 与 SMMU 故障均为零。`boot.log` 记录了 `551038f4`、`elish` 和 `18d1:d00d` 的返回检查。

![第十二次返回首页](home-widgets.png)

### 天气

`perf40` 的 `133.txt` 记录点击天气组件，`134.txt` 的前台是 `com.apple.weather`。`city/001.log` 中库比提诺和纽约均标为未载入。通过控件树输入深圳、选择唯一的深圳市按钮后，`city/009.log` 有 195 个控件。`136.png` 仍显示空温度。`WeatherDataService` 的本地请求签名错误在应用中出现 5 次、组件中出现 2 次。`public-errors.jsonl` 中读取硬件信息返回 `-42184` 的次数分别为 78 和 2。`perf37` 和 `perf38a` 的同类记录见 `evidence.json` 中的 `weather`。服务启动诊断见同日 [天气与桌面报告](../elish-weather-display/REPORT.md)。

![从天气组件进入后手动搜索深圳市](weather-preview.png)

`perf22` 的 `106.png`、`107.json` 和 `109.png` 可核对首页时钟、日历和备忘录。News 显示 `No Stories`。`perf21a` 的 `046.json` 识别出天气应用中的深圳市，`048.png` 中温度仍为空。

![深圳市预报界面](weather-city.png)

## 录制和离线分析

应用与服务的 USTAR 归档采用统一的时间戳。运行两次 `python3 -B scripts/elish-performance-app/build.py --require-bootstrap`，应用、服务和启动文件的 SHA-256 均与真机 `gfx-perf44` 相同。两次构建都核对了 9 个归档条目的权限、内容和所有者。两份 `build.json` 的 SHA-256 均为 `2cc268e9a9fedbeb340d2b8fd721f93602ab1b4152dffd978e168507b7db48a2`。逐文件记录保存在 `.local/gfx-work/verified-archives.json`。

`perf17-replay` 的原始录制为 `F4517B9C-4655-42FC-B63D-6CFACE0FABE7.elishperf`。时长 115.529 秒，共 463 个样本和 101 个校验点。`023.png` 和 `036.png` 记录了横屏悬浮窗。游戏的 398 个样本中，372 个使用应用完成帧，342 个带有进程 CPU 周期，线程峰值为 85。`111.json` 和 `114.json` 记录回看列表翻页，`116.png` 至 `128.json` 记录导出、重新导入及校验。

`perf19` 重启后再次打开该文件，`107.json` 显示第 234 个样本的核心与线程数据。`perf20` 重新打开同一份录制，点击“导出分析报告”并保存。`112.json` 同时列出 3.6 MB 的原始录制和 2 KB 的 JSON 报告。跨进程回放总数包含监测应用和前台未知区间。长时间占用同一个核心的线程曾出现连续零周期后集中计入的问题。以上录制中的周期数据须结合采样时刻阅读。

![游戏中悬浮记录](overlay.png)

![帧时间回看](replay.png)

![样本的频率与线程](sample.png)

![文件中保存的录制与汇总](files.png)

## 按应用和帧来源回看

`perf24-filter-panel-engine-replay` 在真机上重新打开 `perf20` 的 779 个样本，选择游戏进程 307、应用完成帧和用户指定的 60 FPS 目标。`123.json` 及 `124.png` 显示 560 个选中样本、8434 个有效间隔、60.365 FPS、4 次恢复间隔。按物理 120 Hz 计算有 5938 个慢帧，按指定目标有 386 个。原始数据中无刷新后的长间隔保留在时间轴中。

![游戏进程筛选和两种慢帧统计](filtered.png)

```sh
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf20-panel-engine-replay/*.elishperf --bundle com.bilibili.star --pid 307 --source app --target-fps 60
```

`perf24` 新录制有 781 个样本。游戏的 586 个样本均读到八个核心的周期计数和全机 GPU 负载。CPU 用时达到 100 毫秒且带有计数的 197 条线程记录中，周期为零或折算频率超过 3.3 GHz 的记录均为零。采集耗时 P99 为 74.373 毫秒。`perf24` 的完整启动中直接显示 10607 次，GPU 和 SMMU 故障均为零。

`perf25` 有 779 个样本和一次 `sampling_gap`，丢失计数为零。`perf26` 至 `perf28` 的样本数分别为 782、786、789，均无中断或丢失。`perf26` 中 CPU 用时达到 100 毫秒的线程记录有两条零周期和两条周期偏高。`perf27` 的采集耗时 P99 为 102.402 毫秒。`perf28` 借助调频线程的周期性唤醒，在持续运行的核心上触发采样，采集耗时 P99 为 14.476 毫秒。589 个游戏样本全部包含八个核心的周期，其中 588 个有 GPU 负载。653 条 CPU 用时达到 100 毫秒且有周期计数的线程记录中，零周期和折算频率超过 3.3 GHz 的记录均为零。

`perf29` 的采集耗时 P99 为 11.695 毫秒。进程启动时线程 5244 有两次零周期和两次周期偏高，发生在登录区间之前。`perf30` 的采集耗时 P99 为 14.249 毫秒，有一条高负载记录周期偏高。两轮共 1569 个样本，无中断或丢失。周期计数仍存在跨采样区间集中计入的现象。

## 旋转耗时

`perf23` 和 `perf24` 的 `gestures.trace` 由 Adreno 的硬件时间戳标记旋转读入、全屏绘制和旋转写回，记录类型分别为 31、7、31。`perf23` 登录区间内，读入平均耗时 1.440 毫秒，合成绘制平均耗时 3.277 毫秒，写回平均耗时 2.301 毫秒。对应的 GPU 忙碌率为 98.41%。`perf24` 的三项耗时分别为 1.401、3.209 和 2.279 毫秒。旋转记录的格式标记仍为线性布局。

`perf25` 通过逐格式创建的旋转纹理视图使用分块布局，写回平均耗时 1.244 毫秒。`perf26` 读入、合成和写回分别为 1.283、3.045、1.281 毫秒。`perf27` 和 `perf28` 的旋转记录带有 UBWC 压缩标记，`perf28` 三项耗时分别为 0.982、2.212、1.041 毫秒。`perf28` 的游戏应用完成事件中，GPU 阶段平均耗时 8.278 毫秒。120 Hz 的单帧预算为 8.333 毫秒。

使用 `perf18` 录制复核账号登录区间和其中一秒的慢帧。第二条命令的 CSV 目标需要使用新文件名。

```sh
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf18-engine-replay/*.elishperf --bundle com.bilibili.star --start 83.128470 --end 213.208841
python3 -B scripts/elish-performance-app/analyze.py .local/gfx-hil/perf18-engine-replay/*.elishperf --bundle com.bilibili.star --start 90 --end 91 --slow-frames .local/gfx-work/login-frame-review.csv
```

逐条核对该秒内的 101 个慢帧，采样序号、间隔、核心、线程、CPU 周期、GPU 时间、排队时间及绘制次数均与原始录制相符。CPU、频率和线程取自覆盖该帧的 250 毫秒采样区间。原始文件保留在本机。

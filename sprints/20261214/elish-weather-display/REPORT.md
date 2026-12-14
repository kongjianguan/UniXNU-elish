# Elish 天气、桌面与游戏真机验证

2026 年 12 月 14 日，Xiaomi Pad 5 Pro `551038f4`，iPadOS 17.7.11 `21H461`。`perf09` 至 `perf16` 的 11 次临时启动均通过机器准入、自检 36/36 和镜像校验。420 秒看门狗到期后，Mac 再次读到 `551038f4`、`elish` 和 `18d1:d00d`。[逐轮哈希和测量记录](evidence.json)

## 城市预报

打开天气，点击右下角的 Open-Meteo，输入城市名并搜索。在结果中选择对应的省份和城市。天气应用会显示当地时间、气温、体感温度、相对湿度、风速和七天预报。点击“系统天气”返回系统页面。点击“停用 Open-Meteo 并清除城市”移除本地选择和已保存的预报。

查询地名时提交手动输入的文字。获取预报时使用选中城市的中心坐标，保留两位小数。预报时间取服务返回的 Unix 时间和城市时区，气温显示为取整后的摄氏度。设备仅在天气和主屏幕进程载入 `ElishForecast.dylib`。天气应用把选择和预报原子写入已有天气共享目录，数据文件使用 `NSFileProtectionComplete`。应用每次打开会读取已保存的预报，超过 15 分钟会请求新数据。服务响应字段缺失、时间超出有效范围或连接失败时，应用显示错误信息。超过一小时的数据标记为“上次预报”。[预报数据来源](https://open-meteo.com/en/docs) · [城市检索与 GeoNames 地名](https://open-meteo.com/en/docs/geocoding-api) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

`perf41-forecast` 从天气 4.0 `614.2` 的系统页面进入 Open-Meteo。`025.json` 的无障碍输入已读回“深圳”，`029.png` 和 `030.json` 记录三个同名结果。`031.txt` 选择“深圳，广东，中国”。`032.png` 和 `033.json` 显示晴、22°C、湿度 59%、风速 10.3 km/h 及七天预报。设备日志中城市检索、预报、手动刷新的 HTTP 状态均为 200，网络错误码均为 0。该轮 `042.txt` 的桌面全树读取超时。整轮缺少成对显示窗口，`metrics.json` 的错误保留在证据中。

`perf42-forecast-resume` 重启后，`011.png` 和 `012.json` 读回 14:45 的深圳预报。`040.txt` 点击天气组件，`042.txt` 确认天气处于前台。`043.json` 点击刷新，`044.json` 读回 15:00 的预报，体感温度为 21°C，风速为 10.2 km/h。应用两次请求均返回 HTTP 200。主屏幕记录了共享数据读取成功。`047.png` 和 `069.png` 仍为占位内容。

![重启后天气应用中的七天预报](forecast-city.png)

`perf43-forecast-resume-wide` 将预报视图的尺寸跟随系统实际设置的组件边界。`060.png`、`077.png` 和 `081.png` 显示，停留在横屏桌面时，预报时间从 15:00 更新到 15:15。`SpringBoard` 中预报模块的网络请求返回 HTTP 200。该轮竖屏点击后 `043.txt` 仍为桌面，`044.txt` 的天气控件树查询因前台不匹配而被拒绝。

![横屏组件刷新前后](forecast-refresh.png)

`perf44-forecast-resume-wide-tap` 在系统的天气图标上处理轻点。`weather-info.trace` 取自上一轮设备安装包中的 `Info.plist`，标明 `weather` 为天气应用注册的 URL scheme。仅在解锁、组件可见且页面停稳时，预报区域接受轻点。桌面编辑、图标拖动和屏幕使用时间限制生效时禁用该入口。

该轮横竖屏各 3 次往返，`021.png`、`037.png`、`060.png` 和 `077.png` 以及 6 张滑动终点截图都显示了深圳 22°C 和后续四天预报。两次点击的设备坐标分别为 `(490, 1110)` 和 `(620, 480)`。`043.txt`、`082.txt` 都确认前台为天气进程 287。`044.json`、`083.json` 的控件树均有 172 个节点，日期、城市、温度和七天数据与 `015.json` 相符。该轮 86 条请求全部成功，`metrics.json` 的四个窗口均完整，直接显示 8521 次，GPU 和 SMMU 故障均为零。自动返回后读回 `551038f4`、`elish`、`18d1:d00d`。系统自带预报服务仍受本地签名失败影响。

![竖屏首页的天气组件](forecast-portrait.png)

![横屏首页的天气组件](forecast-landscape.png)

同一轮在维护结束后打开邦多利 10.1.3。`059.json` 和 `065.json` 分别确认账号登录窗口开始前和结束后的手机号提示及“下一步”按钮。窗口为 40.038893 秒，3197 次显示请求完成，3196 个间隔，平均 12.524 毫秒，最长 29.367 毫秒。该轮显示请求用于复验画面。300 秒应用帧成绩见[游戏与性能监测报告](../elish-performance/REPORT.md)。

![维护结束后的账号登录](forecast-login.png)

原始文件位于 `.local/gfx-hil/<场景名>/`。预报请求通过镜像内签名库的 UUID 匹配统一日志的 `senderImageUUID`，再按进程、线程及 `machTimestamp` 匹配 `public-args.jsonl` 中的公开参数。`perf42` 第二次日志采集在 `city/` 目录。看门狗为 480 秒。各场景的镜像哈希、模块签名、日志、控件树与截图的哈希见[预报实测记录](forecast.json)。

### 重启后的自动更新

`perf46-panel-engine-replay` 横屏滑动六次返回首页，六张截图均显示深圳 21°C。天气应用 `107.json` 显示 16:30 的深圳预报，晴，体感 20°C，湿度 63%，风速 11.8 km/h。`109.json` 确认轻点刷新，`110.png` 与 `111.json` 显示同一时段的预报和七天数据。

重启至 `perf47-panel-engine-replay` 后，`091.png` 显示深圳 21°C。启动天气约四秒时，`104.png` 仍为系统占位页。随后读回的 `105.json` 有 167 个控件，深圳的预报时间已更新为 16:45，风速为 12.1 km/h。两次启动使用同一已保存城市。系统天气侧栏中的其他城市仍然依赖 Apple 请求签名。[原始文件及哈希](../elish-performance/composition.json)

![左侧为天气应用，右侧为重启后横屏首页的天气组件](forecast-restart.png)

## 登录画面比例与字形

`perf09-persist` 和 `perf44-forecast-resume-wide-tap` 安装的游戏均为 10.1.3 build 32。串口 `r1=game` 记录的绘制尺寸由 2048 × 1536 变为 2560 × 1600。旧尺寸铺满面板的横向与纵向缩放率之比为 `(2560 / 2048) / (1600 / 1536) = 1.2`。新版启用原生显示模式，登录按钮在旋转后的控件坐标中由 350 × 50 点变为 280 × 48 点。对照图上半部取旧版 `093.png`，下半部取新版 `055.png`，各自转正并按相同比例缩放到 640 × 400。新版顶部提示、版本号及底部版权文字可读。

![两种绘制尺寸的登录页](game-aspect.png)

将安装包原始背景纹理与截图匹配，横纵缩放率之比从 1.200036 变为 1.000162。用户提供的 `VID20261214014623.mp4` 共 58 帧，其中 44 帧能同时识别屏幕上沿和两张截图中跨度足够的图像特征。按录像中黑色边框与亮色画面的交界独立定位上沿，用 OpenCV 分别拟合两张截图到视频帧的透视变换。旧版预测的上沿与实拍上沿之间的距离中位数为 2.205 像素，新版为 128.959 像素。44 帧均更接近旧版。该视频记录的是旧比例，当前版本的测量依据为真机绘制记录、控件尺寸和设备截图。[逐帧数据](aspect.json) · [复验脚本](display-aspect.py)

```sh
env PYTHONPATH=.local/gfx-work/cv-deps python3.14 -B sprints/20261214/elish-weather-display/display-aspect.py .codex-attachments/*/*/VID20261214014623.mp4 .local/gfx-work/tex-sharedassets0.assets-25.png -o .local/gfx-work/verified-aspect.json
```

## 天气与桌面

`gfx-perf16` 的同步 Mach 服务在进程完成注册后才接收查询。真机天气可以打开、搜索和选择城市。`perf16-city` 中，控件树 `024.json` 有 273 个控件，操作 `025.json` 使用唯一引用打开深圳市，`027.json` 中的 195 个控件包含可见的深圳市名称。预览温度为 `--`。测试保持系统定位开关关闭，使用手动搜索。

06:59:19 选择深圳市时，`WeatherDataService` 报告本地请求签名失败。`AMSFairPlayGetHardwareInfo` 和 `AMSFairPlayGetDeviceType` 报告 `-42184`。该轮天气应用有 4 个签名错误，天气组件有 2 个。城市搜索和预报获取需要分别验收，预报数据仍缺失。原始文件为 `.local/gfx-hil/perf16-city/{weather-events.jsonl,public-errors.jsonl,requests.jsonl,console.log}`。

![手动搜索城市后的预览](weather.png)

`perf15-weather-diagnose` 等场景为检查等待中的线程而主动触发诊断。天气主线程停在 CoreLocation 请求，天气组件中的 `ACAccountStoreReply` 和 `AMSMescalSession` 等待设备信息。`evidence.json` 中的 `requested_thread_reports` 仅用于分析这些等待。

`perf11-widgetscold` 取回的 `prior-023430.trace` 与 `prior-023432.trace` 记录了小组件渲染进程在图形内存分配失败后的异常。修复图形管线的错误处理并限制空闲内存后，时钟、日历和备忘录可显示。`perf16-city/045.png` 与 `047.png` 中两处 News 卡片可见，显示 `No Stories`。应用在 `034.png` 和 `035.json` 明确提示当前地区不支持 Apple News。天气组件仍显示占位内容。

![真机桌面上的小组件](home.png)

## 游戏与性能监测

`perf09-game` 安装 `com.bilibili.star` 10.1.3，`perf09-persist` 和 `perf12-native` 复核安装状态。`perf12-native/002.txt` 读到原生显示声明，串口记录游戏渲染目标为 2560 × 1600。账号登录页 `036.json` 有 34 个控件。下图按横屏方向旋转，游戏标题周围的部分文字仍显示为灰块。

![账号登录页](login.png)

按 `perf12-native/console.log` 的 `c3-window` 时间范围筛选 `c3-swap-us` 中的 `done`，计算相邻完成时间差。`display.trace` 与 `metrics.json` 位于同一目录。

| 场景 | 时长 | 屏幕完成次数 | 平均间隔 | P99 间隔 | 屏幕完成率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 标题 | 10.064496 秒 | 305 | 32.997 毫秒 | 40.624 毫秒 | 30.305 FPS |
| 账号登录 | 94.032251 秒 | 2821 | 33.333 毫秒 | 41.181 毫秒 | 30.000 FPS |

该轮面板为 120 Hz，直接显示 7125 次，图形内存峰值 814 MiB，拒绝分配、GPU 故障和 SMMU 故障均为 0。应用帧序号为 0，以上数据只能表示屏幕完成率。登录界面仍需满足 300 秒有效帧验收要求。

`perf12-native` 的本机录制持续 199.793724 秒，有 800 个样本、172 个检查点，记录断点和丢失均为 0。游戏占 640 个样本，其中 575 个含 CPU cycles，640 个含 GPU 数据，单次最多 88 个线程。录制期间有约 94 秒未发送调试请求，物理拔线场景待验证。

`perf15-weather-service/016.png` 和 `040.png` 记录悬浮窗跨应用显示，`017.txt` 显示 `active=true`、`valid=true`、`stage=submitted`。下图裁自天气界面。

![性能悬浮窗](overlay.png)

## 复核

原始证据目录为 `.local/gfx-hil/<场景名>/`。`evidence.json` 中每个场景的 `files` 记录原始文件 SHA-256，`requests.jsonl` 逐条记录命令、返回状态和响应文件 SHA-256。`boot.log` 包含启动前和返回后的 USB 身份。镜像目录 `.local/images/<镜像标签>/` 含构建清单、`report.json` 和 `<场景名>/pregate.json`。

```sh
python3 -B scripts/elish-performance-app/verify.py .local/gfx-hil/perf12-native/1F135A30-3C3A-459D-B3FC-3CF8992DF229.elishperf
python3 -B scripts/elish-run-metrics.py .local/gfx-hil/perf12-native/console.log --budget gpu_faults=0
python3 -B scripts/validate-dag.py
```

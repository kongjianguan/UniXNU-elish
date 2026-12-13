# Elish 天气、桌面与游戏真机验证

2026 年 12 月 14 日，Xiaomi Pad 5 Pro `551038f4`，iPadOS 17.7.11 `21H461`。以下 11 次临时启动均通过机器准入、自检 36/36 和镜像校验。420 秒看门狗到期后，Mac 再次读到 `551038f4`、`elish` 和 `18d1:d00d`。[逐轮哈希和测量记录](evidence.json)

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

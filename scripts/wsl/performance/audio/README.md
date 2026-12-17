# 模块 06 音频延迟、音画同步与运行时诊断

本目录交付可直接接入现有 `perf-k46` 源码链的音频候选补丁、离线编译核验、真机请求和串口复算工具。当前离线核验已通过，内核统一构建和真机验证由主会话调度。真机数据尚未产生，`AUDIO-SPEAKER-MIC` 保持未完成。

## 交付文件

- `patches/xnu-audio.patch` 修改 `package/T970AudioAbi.h`、`package/T970Audio.cpp` 和 `package/T970AudioService.cpp`。
- `patches/hal-audio.patch` 修改 `hal/T970AudioPlugIn.c`。
- `instrument.py` 从固定摘要的本地还原基线生成两份补丁。
- `verify.py` 在磁盘独占预留后重新应用补丁，编译 ABI 检查与完整 iOS HAL bundle，签名并核对读回，生成 `verified.json`。
- `measure.py` 解析新旧串口音频记录，逐项检查计数倒退、截断与队列范围。
- `e2e-request.json` 描述统一队列需要的启动参数、产物、约束和适配位置。
- `STATUS.json` 记录当前交付和未完成项。
- `scripts/elish-hil/audio.py` 提供 `exercise(request, directory)`，只使用现有设备请求。
- `sprints/20261215/audio-latency/` 保存真实基线复算、时间源说明和报告。

## 代码改动

起播时间线校准修正了现有证据中约 148 至 162 毫秒的启动窗口。HAL 在 `StartIO` 中先记录本次输出 epoch 并请求服务，等待 `T970AudioOutputRunning` 或 `T970AudioOutputFailed` 后才设置 CoreAudio 零时间基准和 seed，避免 CoreAudio 在功放通路打开期间向旧时间线写入而被服务跳过。内核记录启动请求、通路就绪、首个写入、首个非零周期、取走周期和 DSP 回执的时间，并按 epoch 重置队列统计。`first_write_epoch` 使用 release 发布，内核使用 acquire 读取，关闭后再次起播也会进入独立 epoch。

HAL 写入改用 release 发布 `out_written` 和 `out_written_host`。新增诊断包含启动结果和等待、首个写入和首个非零样本、首音周期回收、写入落在已取走区间内的帧数、时间线已落后仍提交的写入、IO 间隔六桶、gap、overlap、skew、ahead、线程优先级、线程策略、time constraint、写入耗时和主机时钟结果。串口缓冲区扩大到 512 字节，避免长记录被截断。

动态参数通过音频服务 owner-only 的 `T970AudioTune` selector 控制，标量输入为 `action, id, value`，标量输出为 `status, current, previous, minimum, maximum, step`。查询无副作用，修改先校验范围和步长，恢复默认会同时恢复全部参数并发布新的调度 generation。

| id | 参数 | 范围 | 步长 | 默认 | 含义 |
|---|---:|---:|---:|---:|---|
| 0 | `T970AudioTuneLead` | 480 至 4800 帧 | 480 | 960 | 输出缓冲提前量，对应 10 至 100 毫秒 |
| 1 | `T970AudioTuneSchedBudget` | 50 至 150 | 5 | 100 | HAL IO 线程已有 time-constraint 策略中 computation 预算的百分比 |

`T970AudioTuneSchedBudget` 只在原有 time-constraint 策略上缩放 computation，保持 period 和 constraint 不变，并把实际生效值写回 `T970AudioDiag`。默认 100 恢复捕获到的原始 computation。没有 time-constraint 策略的线程会得到 `EOPNOTSUPP`，不会切换调度类别。

ABI 版本从 4 升为 5，因为 `T970AudioControl` 和 `T970AudioDiag` 扩展后 trace 偏移从 2560 移到 2816。控制页布局为 control 192 字节、diag 640 字节位于 2048、trace 1028 字节位于 2816，总占用 3844 字节。内核与 HAL 必须成对重建，旧 HAL 会因版本不符拒绝连接，避免错位写入。共享的 `ElishAudioStats` 和 4048 字节性能快照保持原布局。

## 控制文件接口

HAL 在加载后每 500 毫秒检查一次可见路径 `/System/Library/Extensions/audio/.elish-audio-tune`，失败时尝试挂载源路径 `/private/var/ngpu/addons/audio/.elish-audio-tune`。文件最多 159 字节，内容变化后执行一次。支持以下单行命令。

```text
query lead
query sched
lead 480
sched 120
reset
```

`scripts/elish-hil/audio.py` 通过 `put-chunk` 写入挂载源文件，再读取可见路径核对内容。命令执行结果、IOKit 返回码和实际生效策略由内核每秒记录到 `[c3-audio-tune]`、`[c3-audio-tune-readback]` 和 `[c3-audio-control]`。该路径在 `mediaserverd` 沙箱内的可读性尚未真机验证，若首次运行读到非零 `errno`，状态文件会记录 `control.available=false` 和 `tune_file_errno`，内核导出的 `t970_audio_tune_control` 可供主会话接入其他受控入口。

## 离线核验

在仓库根目录执行。

```bash
python3 -B scripts/wsl/performance/audio/instrument.py
python3 -B scripts/wsl/performance/audio/verify.py --write
python3 -B sprints/20261215/audio-latency/recompute.py
```

2026-12-15 21:27 北京时间的结果如下。

- 补丁 `xnu-audio.patch` SHA-256 为 `d04e7afa3a603847d4b360bf3c0a93327cce2d7b84928b230b840f932354608b`。
- 补丁 `hal-audio.patch` SHA-256 为 `864b054765067909653e76f2e8322b2f471bb9ae0aaad20967a9797b4a8f6ff8`。
- ABI 版本 5，`sizeof(T970AudioControl)=192`，`sizeof(T970AudioDiag)=640`，`sizeof(T970AudioTrace)=1028`，diag 结束 2688，trace 结束 3844，静态断言与 C、C++ 编译均通过。
- HAL 针对 `arm64-apple-ios17.0` 完整编译、链接、`codesign --verify --strict`、`lipo` 和 `vtool` 检查通过，CDHash 为 `c51e5873b7c537649419ab59323c422fde7ccc70`，可执行文件 SHA-256 为 `a4ef95f7497c25ce7ea68059f0e19988c7e08afff1fa64a92209cce0f000436b`。
- `verified.json` SHA-256 为 `952fe3e097a3a6212512aad3f4555a51eb8ed76a5f47017e747afbe4ec9f92e4`，其中明确记录 `kernel_compiled=false` 和 `device_tested=false`。
- 真机 HAL 的实际编译由主构建机使用现有 `build-t970-audio-hal.py` 和发布签名链完成。当前离线环境没有完整 XNU 头文件和构建机源码，未声称内核对象编译通过。

## 真实基线和时间源

`sprints/20261215/audio-latency/recompute.py` 直接读取 `.local/gfx-hil/audio19-title` 和 `.local/gfx-hil/audio24-title` 的原始录制、串口和启动日志，拒绝摘要变化，核对录制中断和丢失为零，并确认看门狗和返回 fastboot。重算 `baseline.json` 的 SHA-256 为 `741b5ca6521b611fd15ae385a920705a34ad05a0c2de12615aa43886d1e528ab`。

- `audio19-title` 的首次提交帧为 4,848,960，起播前写入到选择起点间隔 148.864 至 158.866 毫秒，标题窗口积压中位 32.667 毫秒、P95 36.000 毫秒。
- `audio24-title` 的首次提交帧为 4,900,320，起播前写入到选择起点间隔 151.800 至 161.801 毫秒，已写末端与首次提交相差 5,572 帧即 116.083 毫秒，标题窗口积压中位 27.917 毫秒、P95 31.283 毫秒。
- 两轮标题窗口内 `errors`、`late`、`holes` 增量均为零，八颗 CS35L41 均配置为 `configured=1`，串口音频失败行为零。`audio24-title` 中游戏会话累计发送与回执各 15,525 次，`busy=0`、`reordered=0`。
- 已核实的时间源包括性能录制的 `t_us`、驱动报告的 `write_us`、显示窗口串口 `us`，以及候选驱动和 HAL 统一使用的 `absolutetime_to_nanoseconds(mach_absolute_time()) / 1000`。旧录制没有外部麦克风波形和真实触发时间，因此声学触发到出声延迟与真实音画偏差均保持未验证，`baseline.json` 中对应字段为 `null`。

## 主会话接入

1. 在 `scripts/wsl/verify-elish-source.sh` 应用 `elish-audio-hal.patch` 后执行 `patch -p1 -F0 < hal-audio.patch`，应用 `elish-performance.patch` 后执行 `patch -p1 -F0 < xnu-audio.patch`。
2. 将 `hal/T970AudioPlugIn.c`、`package/T970AudioAbi.h`、`package/T970AudioService.cpp` 加入 `replaced` 列表，确保 `--install` 会更新构建树中的对应文件。`package/T970Audio.cpp` 已在列表中。
3. 更新 `scripts/wsl/pack-venus-hil.py` 和发布配方中的输入摘要，重新构建 HAL 并正常追加签名 CDHash 到 trust，随后构建与 ABI 5 配对的内核和镜像。
4. 在 `scripts/elish-hil/scenarios.py` 注册音频任务并调用 `scripts/elish-hil/audio.py` 的 `exercise(request, folder)`。`e2e-request.json` 列出建议的 260 秒看门狗、输出文件和检查项。
5. 真机返回 fastboot 后执行 `measure.py <run>/console.log` 和 `recompute.py --console <run>/console.log`，核对 `[c3-audio-control]`、`[c3-audio-start]`、`[c3-audio-tune-readback]` 与 `[c3-audio-hal]`。

本模块不写设备分区，不重启设备，不修改账号、服务器限制、温控、功放寄存器或时钟。所有动态参数均有范围检查、读回和默认恢复。

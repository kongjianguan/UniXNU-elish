# 音频延迟与运行时诊断交付报告

2026 年 12 月 15 日 21:32 北京时间。模块 06 的候选代码、离线核验和真机请求入口已经形成可集成版本。共享构建脚本、内核、HAL bundle、镜像和真机状态均未由本模块修改。真机 E2E 仍待主会话调度。

## 现有真实证据

本目录的 `recompute.py` 直接读取 `.local/gfx-hil/audio19-title` 与 `.local/gfx-hil/audio24-title` 的原始 `.elishperf`、`console.log` 和 `boot.log`，固定 SHA-256 并核对录制中断为零、丢失为零、看门狗完成和返回 fastboot。复算结果写入 `baseline.json`，SHA-256 为 `741b5ca6521b611fd15ae385a920705a34ad05a0c2de12615aa43886d1e528ab`。

- `audio19-title` 首次提交从帧 4,848,960 开始。起播前写入入口到内核选择起点的区间为 148.864 至 158.866 毫秒。标题窗口积压中位 32.667 毫秒，P95 36.000 毫秒。
- `audio24-title` 首次提交从帧 4,900,320 开始。起播前写入入口到内核选择起点的区间为 151.800 至 161.801 毫秒。已写末端与首次提交相差 5,572 帧即 116.083 毫秒。标题窗口积压中位 27.917 毫秒，P95 31.283 毫秒。
- 两轮标题窗口的 `errors`、`late`、`holes` 增量均为零。两轮均配置八颗 CS35L41，串口音频失败行为零。`audio24-title` 游戏会话发送与回执各 15,525 次，`busy=0`，`reordered=0`。

现有原因指向 `startOutput()` 在 HAL 开始写入之后才打开 AFE、ADM、ASM 和八颗功放。HAL 用旧时间线提前写入，通路打开后内核按当前时间选择首个周期，已经写入的开头被跳过。现有采集没有外部麦克风波形和真实触发时间，声学触发到出声延迟和真实音画偏差无法由这些文件证明。

## 当前候选

`scripts/wsl/performance/audio/patches/` 提供两份独立补丁。

- `xnu-audio.patch` 修改 `package/T970AudioAbi.h`、`package/T970Audio.cpp` 和 `package/T970AudioService.cpp`。ABI 升为版本 5。控制页布局为 control 192 字节、diag 640 字节从 2048 开始、trace 1028 字节从 2816 开始，总占用 3844 字节，三个边界由静态断言检查。新增 owner-only `T970AudioTune` selector，支持 `lead_frames` 480 至 4800 帧、`sched_budget_pct` 50 至 150 的查询、设置、读回和恢复默认。新增启动、队列、首音、欠供、DSP 回收、HAL 聚合与调参记录。
- `hal-audio.patch` 修改 `hal/T970AudioPlugIn.c`。`StartIO` 等待真实输出通路就绪后再建立 CoreAudio 零时间基准和 seed。写入改用 release 发布，记录首个写入和首个非零样本、落在已取走区间内的帧、落后写入、IO 间隔六桶、gap、overlap、skew、ahead、线程策略、time constraint、IO 耗时与主机时钟结果。HAL 每 500 毫秒检查一次控制文件并通过用户客户端调用调参接口，实际生效的线程策略写入诊断区。调度调整只缩放已有 time-constraint 的 computation，period 和 constraint 保持不变。

ABI 版本 5 要求内核与 HAL 成对重建。旧 HAL 会拒绝连接，避免基于版本 4 的偏移写入新诊断区。既有 `ElishAudioStats` 与 4048 字节性能快照没有修改。

## 离线核验

`scripts/wsl/performance/audio/verify.py --write` 在 `scripts/elish_disk.py` 的独占文件锁下执行 24 MiB 峰值预检，并完成以下实际检查。

- 固定摘要的四个还原基线文件应用两份补丁后逐字节等于候选文件。
- ABI 版本、布局和 C、C++ 编译通过。`sizeof(T970AudioControl)=192`，`sizeof(T970AudioDiag)=640`，`sizeof(T970AudioTrace)=1028`。
- HAL 针对 `arm64-apple-ios17.0` 完整编译、链接、签名和读回。`codesign --verify --strict`、`lipo`、`vtool` 与导出符号检查通过。CDHash 为 `c51e5873b7c537649419ab59323c422fde7ccc70`，可执行文件 SHA-256 为 `a4ef95f7497c25ce7ea68059f0e19988c7e08afff1fa64a92209cce0f000436b`。
- `xnu-audio.patch` SHA-256 为 `d04e7afa3a603847d4b360bf3c0a93327cce2d7b84928b230b840f932354608b`，`hal-audio.patch` SHA-256 为 `864b054765067909653e76f2e8322b2f471bb9ae0aaad20967a9797b4a8f6ff8`。
- `verified.json` SHA-256 为 `952fe3e097a3a6212512aad3f4555a51eb8ed76a5f47017e747afbe4ec9f92e4`，明确记录 `kernel_compiled=false` 和 `device_tested=false`。
- 本机没有完整 XNU 头文件和构建机源码，同时本模块禁止 SSH。内核对象的统一编译只能由主会话在构建机完成，离线回执没有把它标为通过。

## 时间源

- 性能录制 `t_us` 是 `elish-performanced` 采样时间戳。
- 性能录制 `write_us` 是驱动将 `mach_absolute_time` 换算后的微秒值。
- 显示窗口串口 `us` 和 `start_us` 是同一主机时间线的显示事件。
- 新驱动和 HAL 的 `host_us`、`*_us` 均来自 `absolutetime_to_nanoseconds(mach_absolute_time()) / 1000`。
- `write_to_take_us` 和 `take_to_done_us` 是软件提交、取走和 DSP 回执间隔，声学输出延迟仍未验证。

## 接入和真机待办

主会话需要在 `scripts/wsl/verify-elish-source.sh` 中按规定顺序应用两份补丁，把三个已存在但被修改的文件加入 `replaced` 列表，并更新 `pack-venus-hil.py` 与发布配方的输入摘要。随后重建 ABI 5 内核、HAL 和镜像，并把 `scripts/elish-hil/audio.py` 的 `exercise(request, folder)` 注册为音频任务。

`exercise` 会启动 `com.bilibili.star` 保存加载和标题画面，在标题播放期间依次执行 `query lead`、`lead 480`、`lead 1440`、`sched 120`、`query sched`、`reset`，切换到设置往返滑动，返回游戏并保存截图、进程表和 AX 状态。它不重启设备、不写分区、不修改账号或服务器限制。

首次真机运行需要核实以下项目。

1. `mediaserverd` 能否读取 `/System/Library/Extensions/audio/.elish-audio-tune` 或 `/private/var/ngpu/addons/audio/.elish-audio-tune`。若不可读，记录中的 `[c3-audio-control]` 会给出 errno，内核导出的 `t970_audio_tune_control` 可供其他受控入口接入。
2. 新起播时间线校准后的 `result`、`wait_us`、`path_us`、`margin_frames` 和 `skipped_frames` 是否消除开头跳过。
3. 不同 `lead` 和调度预算下的 `queue`、`starved`、`late`、`miss`、`gap`、`overlap`、`copy`、实际 time-constraint 读回与听感。
4. 外部麦克风测得的触发到出声 P95、音画偏差，以及 `AUDIO-SPEAKER-MIC` 的八扬声器、四声道旋转、串音、180 秒麦克风和 50 次混音打断指标。

## 复算命令

```bash
python3 -B scripts/wsl/performance/audio/verify.py --write
python3 -B sprints/20261215/audio-latency/recompute.py
python3 -B scripts/wsl/performance/audio/measure.py <run>/console.log
python3 -B sprints/20261215/audio-latency/recompute.py --console <run>/console.log
```

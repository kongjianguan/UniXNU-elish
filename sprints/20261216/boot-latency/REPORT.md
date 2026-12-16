# elish 调试镜像启动与交互计时

2026-12-16，iPadOS 17.7.11，设备 elish。样本是 `measure.py` 列出的 45 次独立 `fastboot boot`，包含不同的看门狗调试镜像。每轮都有主机计时、串口记录、首个 USB 请求和原始回复。按 `boot_start_ns` 去重。各分位数按单轮计算，P95 取升序第 `ceil(0.95 × N)` 项。原始目录为仓库根目录下的 `.local/gfx-hil/<场次>/`。逐轮结果见 [measurements.json](measurements.json)。

## 从发出启动命令到桌面解锁

`ipa33` 同时保留了锁屏、桌面截图和辅助功能接口（AX）的交互回执。耗时按相邻观测点相减，占比以确认 SpringBoard 解锁的 107.3764 秒为分母。USB 和显示并行启动，按这轮实际顺序排列。

| 阶段和截止事件 | 本段秒数 | 累计秒数 | 占比 | 同轮证据 |
| --- | ---: | ---: | ---: | --- |
| fastboot 传输镜像，bootloader 确认 Booting，命令返回 | 4.6436 | 4.6436 | 4.32% | `boot.log` 第 4 至 6 行，发送 4.479 秒，Booting 0.122 秒 |
| 固件交接、XNU 早期启动至 GUI 探针开始 | 18.2007 | 22.8443 | 16.95% | `console.log` 第 97 行，显示驱动已于 22.8373 秒启动 |
| 内核初始化至已确认发布 SystemOS 和 OS 两个 APFS 卷 | 3.0891 | 25.9334 | 2.88% | 第 79、80、95 行，取其后的 `t=3` 主机采样 |
| 内核后续初始化、launchd 启动用户态服务至已观察到 Wi-Fi 服务连接 | 26.9703 | 52.9037 | 25.12% | 第 473、484、497 行，`unixnu-wpa_suppl` 连接控制接口 |
| 用户态服务启动至首个显示客户端打开设备 | 6.3816 | 59.2853 | 5.94% | 第 512 行调试设备打开，第 551 行 `IOMFB_FDR_Loader` |
| 首个显示客户端至 USB 调试命令成功返回 | 8.3531 | 67.6384 | 7.78% | `001.txt` 的 `pong pid=58` 和 `timing.json` 的 `usb_ready_ns` |
| USB 应答至显示驱动完成第一帧 | 0.3939 | 68.0323 | 0.37% | 第 623、653 行，`swap=356331ms frame=356332ms` |
| 首帧至第三帧完成 | 1.7559 | 69.7882 | 1.64% | 第 625、643 行，第三帧完成于设备时钟 358087906 微秒 |
| 第三帧至第四帧之间的显示空档 | 22.6338 | 92.4220 | 21.08% | 第 1203、1204 行，下一帧完成于 380721705 微秒 |
| 恢复出帧至首次取得 SpringBoard 锁屏截图 | 8.7867 | 101.2087 | 8.18% | `012.json` 显示 `locked=true`，`013.png` 可见时钟和锁屏 |
| 上滑、查询前台并确认 SpringBoard 已解锁 | 6.1677 | 107.3764 | 5.74% | `014.txt`、`015.json`、`016.json`，同一 PID 27，`locked=false`，可见元素 34 个 |

SpringBoard 的准确首帧时间缺少图层归属记录。驱动在 68.0323 秒完成首帧，`console.log` 第 1102 行的进程快照列出 PID 1 的 launchd 与 PID 27 的 SpringBoard。锁屏最晚在 101.2087 秒可见。101.3164 秒开始上滑，106.9159 秒取得可用的 SpringBoard AX 节点，109.6890 秒的 `018.png` 显示桌面图标。`020.json` 查到可见图标，`021.json` 在 112.2944 秒确认对同一控件分发了按压。对照 `queue23-product-identity` 的 `009.json`、`010.png` 和 `013.json`，锁屏截图在 98.1927 秒，确认解锁在 105.5852 秒。

### 时间基准和误差

- 主机以 `timing.json` 中启动进程前的 `boot_start_ns` 为零点。`boot_ok_ns` 覆盖命令执行和传输。日志在显示探针启动后才有可关联的设备时间，bootloader 跳转、固件解压或校验、XNU 入口缺少各自的时间戳，表中合计 18.2007 秒。
- `[c3-boot]` 使用设备绝对时钟。以同次 USB 请求的发送、完成时间中点减去原始 `pong` 的 `uptime_ms`，换算设备时间。`ipa33` 首次往返 56.9 毫秒，中点误差约为半个往返加毫秒取整。单轮设备时间差直接相减。主机实际收到首帧报告在 70.9412 秒，45 轮的通知延迟中位数为 1.7134 秒。
- 没有逐行时间戳的串口事件，按其前后 `[c3-gui]` 在 `events.jsonl` 中的主机接收时间给出区间。`ipa33` 用户态 Wi-Fi 服务已在 49.8930 至 52.9037 秒间留下记录，调试进程成功打开设备的记录位于 52.9037 至 55.8933 秒间。表中取用户态记录的区间上端。采样误差约 3 秒，另有串口缓冲延迟。launchd 执行第一条指令的时刻未知。
- 第一帧取显示驱动完成交换的 `frame`。`door03/010.png` 在该轮首帧后仍显示开机标志。桌面以同一 SpringBoard 进程的 AX 状态和截图核实。图像指向主机采集时的画面，缺少面板光学计时。

## 三个优化点

1. **按实际任务时长设置短测窗口。** `reload02` 的热更新窗口在 87.8055 秒开始，123.2952 秒结束，看门狗在 324.0394 秒到期，351.4154 秒确认返回 fastboot。窗口结束后还有 200.7442 秒到期等待和 27.3760 秒恢复。对于单项短测，按启动、操作、收尾总预算选择现有 `--watchdog-seconds`，核实清单、预检时限和自动返回。若全程能装入 180 秒探针窗口，同等条件下从 300 秒调整到 180 秒预计每轮缩短约 120 秒。`scripts/elish-live-test.py` 中 `window_problem` 规定 180 秒下限，正式连续采样和指定 300 秒的验收仍须满足各自时长。收益发生在两次启动之间。
2. **调试进程打开设备时立即发出 USB 探测，已实现。** 45 轮里，成功打开 `/dev/elish_dbg` 的记录至首个编号请求的间隔，下界中位数 11.5830 秒，上界中位数 14.5974 秒。这段间隔包含序号 0 的握手。`Console.connected` 在读到完整的 `[elish-debug] open pid=<正整数> rc=0` 后结束被动读取，沿用序号 0 的 `ping`。串口先收到首帧或到达 44 秒时也会开始探测。`ready` 由有效的 `OK pong` 设置，`Device.start` 再执行一次有记录的请求。图形任务独立等待首帧。离线回放实测首次探测提前 8.361 秒，实际应答收益取决于进程开始读写的时间。
3. **缩短 SpringBoard 可用性检查的串行等待。** 45 轮中有 42 轮在驱动首帧后 5 秒内进入至少 10 秒的帧间空档，空档中位数 20.1367 秒。`ipa33` 和 `queue23-product-identity` 在锁屏截图前各有 5 次失败的 `ax find`，请求耗时合计 21.1988 和 17.3074 秒，与系统启动重叠。让 `wait_for_home` 优先读取 `ax status`，在确认 SpringBoard 前台、锁定状态和有效截图后执行一次上滑，解锁后再查询控件并复核 PID。图形长空档结束至锁屏截图分别经过 8.79 和 4.03 秒，这两轮可减少的检测等待上限分别为 8.79 和 4.03 秒。系统实际可交互时点决定收益。

`ipa33` 在 `t=3` 已发布两个 APFS 卷，`[c3-gpu-addon]` 记录 135 个文件全部命中、写入 0 个。蓝牙的 12 秒延迟与其他驱动初始化并行。要将 26.9703 秒这段继续归因，需要在同一时钟记录根卷挂载完成、执行 launchd、SpringBoard 和 backboardd 各自启动及首次提交画面的时间。

## 离线验证

`afabc2f` 收录了 `queue23-product-identity/result.json` 登记的设备客户端，SHA-256 为 `1feb87864c4f6e85132d3a56f0a854784539251061c47316f168693baba35616`。`94e4e33` 修改 [device.py](../../../scripts/elish-hil/device.py) 的被动读取条件和事件记录。[replay.py](replay.py) 在两个独立的本机 PTY 上运行基线和改动后的串口客户端，以 `cdc01early/first-open.json` 的打开时间为零点，按 `events.jsonl` 的采样时刻发送 `console.log` 原始字节。第 545 行打开设备的记录在第 540 至 569 行之间，按较晚的 `t=36` 样本发送，对应 35.537 秒。

两组首条命令均为序号 0 的 `ping`。基线在 44.014 秒发送，改动后在 35.653 秒发送。两组截至发送时收到的 48,184 和 44,379 字节均与原始前缀一致。改动后只记录一次成功打开事件，回放仅输入串口日志，`ready` 和 `visible` 均为 `false`。原始结果见 [replay.json](replay.json)。本次验证范围是主机发出探测的时间。真机首次应答和桌面耗时变化待 `hc:t28` 结束并取得板锁后测量。

历史样本的 USB 可用时间中位数为 68.6233 秒，P95 为 68.8068 秒。驱动首帧中位数为 69.6484 秒，P95 为 74.7249 秒。38 轮 USB 先于驱动首帧。33 轮含采集窗口开始标记，首次窗口开始中位数为 85.5189 秒，各场次任务不同。各项收益涉及重叠时段，分别计量。

仓库 `tier_0` 离线门禁对 `379a309..94e4e33` 返回 `PASS`，`check_docs`、`validate_dag`、`test_gates` 均退出 0。`elish-run-metrics.py` 在 `queue23-product-identity` 和 `reload02` 分别复算两个和一个成对窗口，显示驱动启动到首帧耗时 45,153 和 47,159 毫秒，`first_frame_ms=60000` 与 `gpu_faults=0` 均通过。启动节点的连续真机验收独立计量。

### 复算命令

在包含 `.local/gfx-hil` 和 pySerial 3.5 的仓库根目录执行。历史原始证据保存在各场次的 `boot.log`、`console.log`、`timing.json`、`events.jsonl`、`requests.jsonl` 与其中引用的回复文件。回放需要 Git 中的基线提交，主机调度会影响毫秒级结果。

```sh
python3 -B sprints/20261216/boot-latency/measure.py .local/gfx-hil
python3 -B sprints/20261216/boot-latency/replay.py .local/gfx-hil/cdc01early
python3 -B scripts/elish-run-metrics.py .local/gfx-hil/queue23-product-identity/console.log --budget first_frame_ms=60000 --budget gpu_faults=0 --json .local/queue23-boot-metrics.json
python3 -B scripts/elish-run-metrics.py .local/gfx-hil/reload02/console.log --budget first_frame_ms=60000 --budget gpu_faults=0 --json .local/reload02-boot-metrics.json
DEVELOPER_DIR=/Library/Developer/CommandLineTools python3 -B scripts/elish-pregate.py --tier tier_0 --out .local/pregate-boot-latency.json
```

# 看门狗与启动可靠性续查

## 证据范围

- 只读核对 `.local/gfx-hil/queue11-system-install`、`queue12-system-install`、`queue13-system-install`、`queue15-textures`、`queue16-reports`、`queue17-textures` 的 `result.json`、`timing.json`、`boot.log`、`console.log`、`events.jsonl`、`requests.jsonl`、`metrics.json`、`failure.log`、`install.log`、`retries.jsonl` 和 `stages.json`。
- 识别器为 `sprints/20261215/boot-stability/classify_runs.py`，离线复算结果写入 `sprints/20261215/boot-stability/evidence/queue11-17-classification.json`。
- 看门狗时长取镜像 manifest 中的 `elish-gui-probe-seconds`，并与 `result.json` 的 `job.watchdog` 交叉校验。`job.seconds` 只保留作记录。queue15 至 queue17 的 `job.seconds` 为 480，镜像看门狗时长为 300。
- 每次运行都由 `boot.log` 中 1 次 `Sending 'boot.img'`、2 次 `fastboot ... product: elish`、1 次 `returned` 和镜像 SHA-256 确认属于同一个启动周期。

## 六轮分类

| 队列 | 看门狗秒数 | 返回耗时 | 最后 GUI t | 整机恢复 | 调试服务 | 宿主任务失败 |
| --- | ---: | ---: | ---: | --- | --- | --- |
| queue11-system-install | 480 | 238.073 | 195 | 提前返回 | PID 58，单进程 | install 上传等待超时 |
| queue12-system-install | 480 | 228.203 | 186 | 提前返回 | PID 58，单进程 | install 上传等待超时 |
| queue13-system-install | 480 | 531.393 | 480 | 看门狗正常返回 | PID 58，单进程 | install 签名校验失败 `0xe8008019` |
| queue15-textures | 300 | 218.871 | 189 | 提前返回 | 重启 `58->158` | textures 的 CDC 响应超时 |
| queue16-reports | 300 | 351.424 | 300 | 看门狗正常返回 | PID 58，单进程 | gpu-reports 读取脚本路径 `None` |
| queue17-textures | 300 | 351.259 | 300 | 看门狗正常返回 | 重启 `58->336` | textures 的 TCP 连接提前关闭 |

## 分类依据

### 整机提前返回

- queue11、queue12、queue15 的 `recovery` 为 `returned`，`console.log` 和 `events.jsonl` 均没有 `[c3-gui] watchdog deadline reached`，请求记录里没有主机 `reboot` 或 `shutdown`。
- queue11 返回耗时 238.073 秒，最后 GUI `t=195`，距 480 秒看门狗短 285 秒；最后事件之后静默 18.921 秒。
- queue12 返回耗时 228.203 秒，最后 GUI `t=186`，距 480 秒看门狗短 294 秒；最后事件之后静默 18.085 秒。
- queue15 返回耗时 218.871 秒，最后 GUI `t=189`，距 300 秒看门狗短 111 秒；最后事件之后静默 5.725 秒。
- queue13、queue16、queue17 都包含 `[c3-gui] watchdog deadline reached`，`recovery` 为 `watchdog`，最后 GUI `t` 分别达到 480、300、300。这三轮在看门狗截止后约 27 秒完成返回和身份核验。

### 调试服务重启

- 内核在 `/dev/elish_dbg` 被打开且 `rc=0` 时输出 `[elish-debug] open pid=<pid>`。同一个启动周期出现多个 PID，并且后出现的 PID 在 `[c3-procs]` 中对应 `adrenoprobed`，即可确认调试服务进程重启。
- queue15 的打开记录为 `pid=58`、`pid=158`；`[c3-procs]` 在 `t=60` 和 `t=150` 都列出 `158:adrenoprobed`。
- queue17 的打开记录为 `pid=58`、`pid=336`；`[c3-procs]` 在 `t=60` 列出 `58:adrenoprobed`，在 `t=150` 列出 `336:adrenoprobed`。
- queue11、queue12、queue13、queue16 只有 `pid=58`，`[c3-procs]` 始终为 `58:adrenoprobed`。
- queue15 同时存在整机提前返回和调试服务重启。queue17 存在调试服务重启，整机仍运行到看门狗截止并正常返回。两个维度分别记录。

### 宿主任务失败

- queue11、queue12 的 `install.log` 以 `TimeoutError` 结束，发生在安装上传阶段。
- queue13 的 `install.log` 为签名校验失败 `0xe8008019`，设备继续运行到 480 秒看门狗截止。
- queue15 的 `failure.log` 和 `retries.jsonl` 记录 `texture-residency` 的 `CDC response timed out`。
- queue16 的 `failure.log` 为 `FileNotFoundError: .../None`，`gpu-reports` 在宿主侧立即失败；设备继续运行到 300 秒看门狗截止。该轮恢复状态正常，不能由 `job.state=failed` 推断整机提前退出。
- queue17 的 `failure.log` 和 `retries.jsonl` 记录 `texture-residency` 的 `TCP connection closed prematurely`；设备继续运行到 300 秒看门狗截止。

### 崩溃报告归因

- queue17 目录内有一份 `adrenoprobed-2026-12-14-011720.ips`，记录 PID 58 的 `EXC_BAD_ACCESS`，`captureTime` 为 `2026-12-14 01:17:19 +0800`。
- 该文件在 queue17 的请求序号 13 `stat` 和 14 `cat` 中已被读取；`[elish-debug] open pid=336` 出现在随后 `textures` 窗口，对应请求序号 21 的 `window-start textures`。
- 这份 `.ips` 在本次重启证据出现之前已经存在于设备目录，不能作为本次 `58->336` 重启的崩溃原因。重启结论只使用同一启动周期内的 PID 变化、`[c3-procs]` 进程表和启动次数凭据。

## 识别器修正

`classify_runs.py` 固定采用以下规则并输出机器可查 JSON：

- 看门狗时长取镜像 manifest 和 `job.watchdog`，避免把 `job.seconds=480` 当作 300 秒镜像的看门狗时长。
- 整机恢复、调试服务重启、宿主任务失败分别计算，保留三项同时成立的组合。
- 提前返回要求 `recovery=returned`、缺少看门狗截止行、没有主机重启请求，并且返回耗时早于看门狗或最后 GUI 采样落后看门狗超过 3 秒。
- 调试服务重启要求同一启动周期内出现至少两个成功的打开 PID，并且后一个 PID 在 `[c3-procs]` 中对应 `adrenoprobed`。
- 复制的 `.ips` 只有在读取序号晚于重启窗口时才归入当前启动周期；queue17 的旧报告被标记为重启前已存在。
- 每轮同时校验镜像摘要、启动次数、看门狗时长、恢复标记与截止行一致性，以及 `metrics.json` 中存在实际渲染帧。

## 正式节点前置条件

`STATUS.json` 的正式结论保持 `NOT_RUN`，正式连续 20 轮尚未执行。六轮历史队列只用于离线分类，不能替代正式节点验收。

- 新镜像合入看门狗日志补丁，串口或已校验 klog 中存在唯一且顺序正确的 `[c3-gui] APSS handoff ... armed=1`、`[c3-gui] watchdog start duration=<镜像配置>`、`[c3-gui] watchdog deadline reached`。
- 每轮生成同一主机单调时钟的 `timing.json`，包含 `boot_start_ns`、`boot_ok_ns`、`returned_ns` 和逐请求起止时间。
- 每轮取得同一解锁桌面的 `monitor-check`（含 `cpu_valid=255`）、SpringBoard AX、1600x2560 非空截图和前后 `ping`。
- 由正式 `release-gate` 会话绑定同一候选镜像，连续完成 20 次临时启动、桌面确认和自动返回，桌面耗时 P95 不超过 90 秒，自动返回 20 次，8 类硬件读取齐全，能力误报为 0。

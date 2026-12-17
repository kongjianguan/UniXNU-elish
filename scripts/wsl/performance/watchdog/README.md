# 看门狗原始证据补充

## 目的

现有驱动只把 `[c3-gui]` 状态写入 RAMOOPS 与 USB 环形缓冲区，`klog` 读取的是内核 msgbuf，无法回读这两行。`elish-watchdog-klog.patch` 在 `drivers/ElishUfs/ElishUfs.cpp` 增加 `watchdogKernelEvidenceLine`，对 `elishGuiProbeWorker` 产生的真实 APSS 交接和启动状态同时执行 `IOLog` 与 `ramoopsWriteLine`。

`IOLog` 会经 `os_log_with_args` 进入内核 msgbuf，`ramoopsWriteLine` 保持原 RAMOOPS 和 USB 输出。只记录实际读到的状态，交付前也要由真机 `klog` 或串口原始行证明，任何来源缺失都保持未通过。

## 接入位置与顺序

补丁的基线是应用 `scripts/wsl/patches/elish-performance.patch` 后的 `drivers/ElishUfs/ElishUfs.cpp`，与 `.local/gfx-work/input-k20/drivers/ElishUfs/ElishUfs.cpp` 一致。

主代理在 WSL 源码树中按下面顺序处理。

1. 先执行现有 `scripts/wsl/verify-elish-source.sh --install`，确认 `elish-performance.patch` 已应用并且原有输入检查通过。
2. 在最终源码树执行 `bash scripts/wsl/performance/watchdog/apply.sh /home/misaka/workspace/unixnu-elish-build/wifi-ajfix/wt`。
3. 确认输出 `applied`，且 `drivers/ElishUfs/ElishUfs.cpp` 中 `watchdogKernelEvidenceLine` 恰好出现 5 次。
4. 再执行 `scripts/build-debug-hil.sh <tag>` 构建新候选镜像。

若主代理把补丁并入 `scripts/wsl/verify-elish-source.sh` 的暂存流程，应在 `git apply "$inputs/elish-performance.patch"` 之后、生成 `performance-inputs.sha256` 和安装到 `$dev` 之前应用本补丁。这样暂存树、安装树和输入摘要会一致。直接在 `$dev` 执行 `apply.sh` 后，不要再用旧 `performance-inputs.sha256` 重跑 `verify-elish-source.sh --install`，否则摘要检查会失败。

## 本地已做检查

- 对 `input-k20/drivers/ElishUfs/ElishUfs.cpp` 执行 `patch -p1 --dry-run`，补丁上下文命中。
- 在 `.local/gfx-work/boot-audit/watchdog-verify-20261215/` 的独立副本实际执行 `apply.sh`，首次输出 `applied`，再次输出 `already applied`，`watchdogKernelEvidenceLine` 出现 5 次。
- 应用后的副本 SHA-256 为 `b90b5d1b737a0681505a1b1a31745edca5dde9d0de49eba0e3f62b63f894e6fc`，记录见 `.local/gfx-work/boot-audit/watchdog-apply.log`。
- 未执行内核构建、链接或真机操作，仍需主代理重建并验证。

## 真机回执要求

每个正式轮次必须保留 `console.log`、`requests.jsonl` 以及对应编号的 `klog` 原始响应文件。`requests.jsonl` 中 `klog 65536` 行的 `sha256` 必须与响应文件一致，文件中必须出现真实行

`[c3-gui] APSS handoff en=0x1 bark=0xcfef2 bite=0xcfef2 armed=1`

和

`[c3-gui] watchdog start duration=<该镜像配置的秒数>`

可为内核日志时间戳前缀，例如 `[  123.456789]: `。`capture.py` 会保存每次 `klog` 的请求序号、文件摘要和来源行号，按规范行去重。`audit.py` 只在串口或已校验 `klog` 原始文件中找到唯一且顺序正确的三行时通过，缺失或不匹配保持未通过。

通用 `scripts/elish-live-test.py` 的 `check_telemetry` 仍要求串口包含两行，本补丁不修改该共享校验源。若某次启动的串口在 USB 缓冲区建立前丢行，由 `klog` 原始证据补足；两处都没有原始行时维持失败。

`sprints/20261215/boot-stability/capture.py` 在启动早期、监测就绪、等待截止和桌面确认后读取 `klog 65536`。每次请求序号、文件摘要和尝试记录写入 `capture.json`，按规范行去重后的全部来源写入 `watchdog-evidence.json`。`monitor-check` 单次超时后继续轮询，最长等待 180 秒，源码入口仍为 `exercise(request, directory)`。主队列每轮应回传 `capture.json`、`watchdog-evidence.json`、`requests.jsonl`、对应 `klog` 回执、`console.log`、`boot.log` 与 `timing.json`，由独立 `audit.py` 复算。

# 运行启动与帧间隔度量

本指南从一轮真机运行得到一份 `run-metrics.json`，并说明每个字段的来源和预算检查方式。需要一台带 `-debug-hil.img` 的 `elish` 平板和一台上报串口日志的主机。

## 1. 生成日志

镜像的内核显示路径在每次 GUI 探针循环输出一行 `[c3-boot]`。启动调试镜像并完整保留串口日志：

```sh
./scripts/elish-ssh.sh win-ps '& D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1 \
  -Serial 551038f4 \
  -ImagePath C:\hil-staging\<run>\candidate.img \
  -OutDir C:\hil-runs\<run> \
  -MaxSeconds 300 \
  -LockPath C:\hil-runs\hil.lock'
```

运行器回到 Fastboot 后，从 `C:\hil-runs\<run>\usb-live.log` 取日志，并删除 `C:\hil-staging\<run>\candidate.img`。

## 2. 汇总为 JSON

```sh
python3 scripts/elish-run-metrics.py usb-live.log --json run-metrics.json \
  --budget first_frame_ms=60000 \
  --budget gpu_faults=0
```

退出码为 `0` 表示全部预算满足，`1` 表示有超限项，超限内容打印到标准错误。省略 `--json` 时写到标准输出。

## 3. 字段

| 字段 | 含义 |
| --- | --- |
| `boot_ms.*` | 四个启动时间点，单位毫秒，取自同一个启动时钟 |
| `derived_ms.display_start_to_first_frame` | 显示驱动启动到第一帧完成 |
| `derived_ms.first_client_to_first_frame` | 第一个显示客户端到第一帧完成 |
| `derived_ms.first_swap_to_first_frame` | 第一次接受的交换到第一帧完成 |
| `pacing.on_time` | 间隔小于 1.5 个刷新周期 |
| `pacing.one_miss` | 间隔在 1.5 到 3 个刷新周期之间 |
| `pacing.multi_miss` | 间隔在 3 到 6 个刷新周期之间 |
| `pacing.stall` | 间隔在 6 个刷新周期以上 |
| `pacing.long_gaps` | 间隔达到 250 毫秒，通常是待机或睡眠，不计入丢失刷新 |
| `pacing.missed_refreshes` | 按 `vsync` 折算的丢失刷新总数，只统计 250 毫秒以下的间隔 |
| `pacing.mean_us` | 250 毫秒以下间隔的平均值 |
| `swaps.*` | 校验、接受、拒绝、拷贝与完成的交换数量 |
| `scanout.*` | 直接扫描输出、GPU 交接和 CPU 拷贝的帧数 |
| `gpu.faults` | `[c3-gpu-fault]` 报告的最大故障计数 |
| `metal.*` | `[c3-gpu-metal]` 的最后一次打开、授权与调用计数 |

`vsync` 取自镜像启动参数；本仓库当前镜像是 60 Hz。丢失刷新按这个值计算，改动刷新率后预算需要同步调整。

## 4. 采样范围

待机桌面只在内容变化时提交帧，因此 `pacing` 描述的是呈现间隔，不能单独用来判断动画是否达到面板刷新率。判断动画帧节奏时，在同一运行窗口内执行固定滚动或动画，再取同一份 JSON；命令和字段不变。

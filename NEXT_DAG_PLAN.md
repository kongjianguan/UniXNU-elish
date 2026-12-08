# UniXNU Elish 工程计划

计划数据维护在 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json)。编辑后运行 `python3 scripts/validate-dag.py --write-markdown` 更新本页。

## 关键路径

`R44-OS-STABILITY-PERF` → `R44-LIVE-HIL` → `DAILY-FLASH-NODOG` → `P2-DISPLAY-120HZ-VSYNC` → `P2-ZEROCOPY-SCANOUT`

调度时等待先决节点达到所列验收交付，并按资源锁互斥运行。设备启动和刷写授权遵循 [工作区规则](AGENTS.md)。发布前按 `tier_0`/`tier_1`/`tier_2` 运行 `scripts/elish-pregate.py`；通过后再按需唤醒持久化审查代理 `bot:elish-reviewer`。`offline_certified` 表示该节点的离线交付已通过。`ready` 表示依赖已满足。`blocked` 表示有已知阻断。

## 节点

### R44-OS-STABILITY-PERF · 系统稳定性与横屏优化的离线认证

- 状态 `offline_certified`，依赖 `R43D-DAILY`、`R26-GFX-WIFI`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `build:wsl`。
- 输入为Run 26 基线、Run 43d 回归、固定配方和供体。
- 输出为Run 44 调试镜像与无看门狗镜像、构建凭据和 Stage 1 至 Stage 3 证据。
- 完成条件为两份镜像的哈希和配方与零阻断裁决相符，受保护工作树指纹保持一致。
- 文件与证据见 [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md) · [hil-run44-os-stability-perf/stage2-verdict.md](sprints/20261130/hil-run44-os-stability-perf/stage2-verdict.md) · [evidence/stage3-verdict.txt](sprints/20261130/hil-run44-os-stability-perf/evidence/stage3-verdict.txt)。

### R44-LIVE-HIL · Run 44 系统稳定性真机验收

- 状态 `pending`，依赖 `R44-OS-STABILITY-PERF`、`R45-METRICS-WINDOW-FIX`、`R30-LAUNCHSERVICES`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为已认证的 Run 44 调试镜像、最新 Stage 3 与状态报告、已完成的窗口度量工具、固定滚动动作及事先记录的分方向预算。
- 输出为原始串口与界面录像、每段起止的同一次启动单调时钟毫秒值、两份独立的 elish-run-metrics.py JSON 与预算退出码、Jetsam、4822 连通及 Fastboot 回收记录。
- 完成条件为完成前置门禁放行后临时 fastboot boot 启动 Run 44 调试镜像（启用看门狗，无需所有者批准），分别持续执行 60 秒竖屏与 60 秒横屏固定滚动，用 --start-ms 和 --end-ms 对两段不重叠的活动窗口单独计量，启动、长空档和最长帧间隔等预算退出码均为 0。2×2 小组件稳定，Settings、Maps、Weather、App Store 可交互，GPU 零故障，无持续 Jetsam 或低预算后台服务异常 GPU 初始化，4822 可诊断且设备回到 Fastboot。若 Run 44 缺少度量字段，对带度量的衍生镜像执行严格三阶段检查并记录其单独的镜像身份。
- 文件与证据见 [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md) · [hil-run45-metrics/REPORT.md](sprints/20261208/hil-run45-metrics/REPORT.md) · [scripts/elish-run-metrics.py](scripts/elish-run-metrics.py) · [specs/widget-and-safari-rendering-spec.md](specs/widget-and-safari-rendering-spec.md)。

### DAILY-FLASH-NODOG · 无看门狗日用镜像刷写

- 状态 `pending`，依赖 `R44-LIVE-HIL`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 44 真机验收凭据、目标 nodog 镜像的三阶段检查和目标镜像真机验证凭据、所有者对具体镜像与分区的明确刷写批准。
- 输出为镜像哈希、批准和刷写结果、重启及 4822 验证记录。
- 完成条件为所有者批准后执行指定分区刷写，验证日用镜像冷启动、基本交互及 4822，归档批准和回执。
- 文件与证据见 [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md) · [/AGENTS.md](AGENTS.md)。

### P2-DISPLAY-120HZ-VSYNC · 120 Hz 面板与刷新信号

- 状态 `pending`，依赖 `DAILY-FLASH-NODOG`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为稳定日用镜像、面板时序与 60 Hz 采样基线。
- 输出为120 Hz 面板模式、VSync 计数及横竖屏帧间隔。
- 完成条件为硬件计数和用户态时间线均证实 120 Hz，固定动画的 p50、p95、p99 与丢帧均可复核，睡醒和旋转继续工作。
- 文件与证据见 [subsystems/display.md](docs/subsystems/display.md) · [cookbook/run_metrics.md](docs/cookbook/run_metrics.md)。

### P2-ZEROCOPY-SCANOUT · 组合负载下的直接扫描输出

- 状态 `pending`，依赖 `P2-DISPLAY-120HZ-VSYNC`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为120 Hz 实测、DPU 和 Metal 表面同步契约、Run 45 扫描输出计数。
- 输出为直接扫描输出路径和同步证据、横竖屏负载的帧节奏、拷贝量与故障计数。
- 完成条件为连续横竖屏动画与睡醒通过，直接扫描输出无 CPU 拷贝且无花屏、陈旧帧或 GPU/SMMU 故障。
- 文件与证据见 [hil-run45-metrics/REPORT.md](sprints/20261208/hil-run45-metrics/REPORT.md) · [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md)。

### R45-METRICS-BASELINE · 启动与待机桌面帧间隔基线

- 状态 `blocked`，依赖 无。
- 检查级别 `tier_1`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 45 调试镜像和 300 秒串口日志。
- 输出为启动与帧间隔 JSON、启动行及 Fastboot 回收记录。
- 完成条件为历史待机日志保留作归档证据（不阻断 REL），实际可复核窗口基线已转由 R45-METRICS-WINDOW-FIX 与 R44-LIVE-HIL 承接。
- 阻断原因为Stage 2 BLOCK。elish-run-metrics.py 汇总整个日志且缺少采样窗口，--budget 未接入 long_gaps 和 longest_us，超过 250 毫秒的间隔没有计入 missed_refreshes。Run 45 的 300 秒日志只覆盖待机桌面，主动呈现阶段的平均帧间距约为 1.87 秒，无法作为固定滚动的验收基线；本历史基线已移出本期发布门槛，由已接入 REL 依赖闭环的 R45-METRICS-WINDOW-FIX 替代，不阻断 REL。
- 文件与证据见 [hil-run45-metrics/REPORT.md](sprints/20261208/hil-run45-metrics/REPORT.md) · [evidence/run-metrics.json](sprints/20261208/hil-run45-metrics/evidence/run-metrics.json)。

### R45-METRICS-WINDOW-FIX · 为启动与帧间隔度量加入采样窗口

- 状态 `ready`，依赖 无。
- 检查级别 `tier_1`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 45 阻断裁决、原始串口样本、帧计数语义和 elish-run-metrics.py。
- 输出为--start-ms、--end-ms 窗口过滤和 long_gaps、longest_us 预算支持、同一次启动内 600 秒持续固定滚动的串口、起止标记、录像和 JSON。
- 完成条件为以同一次启动的单调时钟定义起止毫秒，缺少边界样本、时间倒退或无法区分窗口时返回非零。仅统计窗口内的活动区间，明确区分超过 250 毫秒的间隔与 missed_refreshes。注入预算超限的真实日志片段时两个长间隔预算均能使命令返回非零。完成 600 秒真机固定滚动并归档可复算数据。
- 文件与证据见 [scripts/elish-run-metrics.py](scripts/elish-run-metrics.py) · [hil-run45-metrics/REPORT.md](sprints/20261208/hil-run45-metrics/REPORT.md)。

### R18B-UNIFIED-RC · 统一候选基线

- 状态 `done`，依赖 无。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 18 系列的配方、挂载与候选镜像。
- 输出为Run 18b 统一候选及审查凭据。
- 完成条件为Run 18b 通过双重检查并完成历史临时启动。
- 文件与证据见 [hil-run18b-unified-rc/stage2-verdict.md](sprints/20261130/hil-run18b-unified-rc/stage2-verdict.md)。

### VENUS-HFI-DECODE · Venus HFI 启动及 AVC、HEVC 位精确解码

- 状态 `done`，依赖 无。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为VideoCC、PAS 9、SMMU 和 HFI 固件、AVC、HEVC 的软件参考帧。
- 输出为SYS_INIT、逐帧比对与退出回执。
- 完成条件为Run 15e 三轮 AVC 和 HEVC 的 144 帧位精确匹配，退出后 PAS、GIC、SMMU 与电源恢复。
- 文件与证据见 [hil-run22-venus-venc/ENCODER_ABI_REPORT.md](sprints/20261130/hil-run22-venus-venc/ENCODER_ABI_REPORT.md) · [venus-v2-hevc/REPORT.md](sprints/20261130/venus-v2-hevc/REPORT.md)。

### R19B-D5500-RESIDENT · 常驻 AppleD5500

- 状态 `done`，依赖 `VENUS-HFI-DECODE`。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Venus 解码基线与 AppleD5500 用户客户端 ABI。
- 输出为常驻发布镜像和独立裁决。
- 完成条件为Run 19b 的双重检查和常驻服务启动验证完成，实际应用的持续解码由 V3 验收。
- 文件与证据见 [hil-run19b-d5500-resident/stage2-verdict.md](sprints/20261130/hil-run19b-d5500-resident/stage2-verdict.md) · [venus-d5500-service/REPORT.md](sprints/20261130/venus-d5500-service/REPORT.md)。

### R20-HAPTICS-STYLUS · 触感与手写笔基线

- 状态 `done`，依赖 `R18B-UNIFIED-RC`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为统一候选与原厂手写笔、触感契约。
- 输出为Run 20 调试镜像和审查记录。
- 完成条件为Run 20 完成 PM8150B 触感与 P9418（SE8 I2C 0x3b）驱动源码集成、主机单测与离线镜像双重检查；未覆盖具体手写笔协议、NT36523 笔包解码或 P9418 真机充电，小新二代触控笔协议适配与真机矩阵均由 PEN 验收。
- 文件与证据见 [hil-run20-haptics-stylus/stage2-verdict.md](sprints/20261130/hil-run20-haptics-stylus/stage2-verdict.md)。

### R23-ACTIVE-HAPTICS · PM8150B 主动触感

- 状态 `done`，依赖 `R20-HAPTICS-STYLUS`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 20 基线及 PM8150B 驱动改动。
- 输出为elish-haptics=2 镜像和裁决。
- 完成条件为Run 23 完成 PM8150B 主动触感驱动离线独立审查与历史基线归档，已接入 PMERGE 随外设合入镜像进入真机回归。
- 文件与证据见 [hil-run23-haptics-active/stage2-verdict.md](sprints/20261130/hil-run23-haptics-active/stage2-verdict.md)。

### R25A-ALS-BACKLIGHT · 环境光和 KTZ8866 背光

- 状态 `done`，依赖 `R18B-UNIFIED-RC`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为SSC 光感报告、CoreBrightness 匹配和 KTZ8866 读回。
- 输出为Run 25a 镜像与审查记录。
- 完成条件为Run 25a 环境光与背光通过历史真机检查，完整睡醒和多传感器并发留给 ALS。
- 文件与证据见 [hil-run25-als-backlight/stage2-verdict.md](sprints/20261130/hil-run25-als-backlight/stage2-verdict.md) · [als-autobrightness/REPORT.md](sprints/20261130/als-autobrightness/REPORT.md)。

### R37-R38-USB-CDC · USB 高速诊断传输

- 状态 `done`，依赖 无。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 37 高速 CDC 与 Run 38 Bulk IN 流水线。
- 输出为截图、日志、诊断帧和吞吐量记录。
- 完成条件为真机确认 High-Speed 512 字节 Bulk 包与诊断传输完整，16 MiB 档记录 17.05 MiB/s。
- 文件与证据见 [hil-run37-usb-cdc-fast/REPORT.md](sprints/20261130/hil-run37-usb-cdc-fast/REPORT.md) · [hil-run38-usb-ceiling/REPORT.md](sprints/20261130/hil-run38-usb-ceiling/REPORT.md)。

### R26-GFX-WIFI · 图形与 Wi-Fi 构建基线

- 状态 `offline_certified`，依赖 无。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `build:wsl`。
- 输入为Run 26 Metal、Wi-Fi 与 COM12 诊断补丁。
- 输出为Run 44 使用的基准镜像、构建报告和独立裁决。
- 完成条件为固定 Run 26 镜像哈希与构建凭据，作为候选镜像的离线比对输入。
- 文件与证据见 [hil-run26-gfx-wifi/BUILD_REPORT.md](sprints/20261130/hil-run26-gfx-wifi/BUILD_REPORT.md) · [hil-run26-gfx-wifi/stage2-verdict.md](sprints/20261130/hil-run26-gfx-wifi/stage2-verdict.md) · [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md)。

### R30-LAUNCHSERVICES · LaunchServices 旧存储迁移

- 状态 `done`，依赖 无。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 30 LaunchServices 迁移与系统小组件扩展。
- 输出为LaunchServices 清理计数、迁移标记和重启后的跳过状态。
- 完成条件为Run 30 首次启动完成旧存储清理，再次启动识别迁移标记；暂存应用注册和小组件渲染保留各自的验收条件。
- 文件与证据见 [hil-run30-widgets/REPORT.md](sprints/20261130/hil-run30-widgets/REPORT.md)。

### R39-SAFARI-SYNC · Safari 缓存一致性与滚动复测

- 状态 `done`，依赖 无。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为pmap 缓存属性转换、两份 Safari 滚动素材。
- 输出为像素对比、触控和内核日志。
- 完成条件为真机滚动素材的 18 个裁切均无目标黑段，记录触控计数和清理结果。
- 文件与证据见 [hil-run39-safari-pmap-wcomb-fix/report.md](sprints/20261130/hil-run39-safari-pmap-wcomb-fix/report.md)。

### R40-DAILY-HIL · 日用镜像的 Wi-Fi、触控和 Safari 临时启动回归

- 状态 `done`，依赖 `R39-SAFARI-SYNC`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 40 调试镜像与 Safari 滚动素材。
- 输出为自动加入、触控和滚动裁切证据及 Fastboot 回收记录。
- 完成条件为临时启动记录自动加入现场网络、触控与滚动测试，并确认设备回到 Fastboot。
- 文件与证据见 [hil-run40-daily-nodog/REPORT.md](sprints/20261130/hil-run40-daily-nodog/REPORT.md) · [hil-run31-safari-tile-sync/REPORT.md](sprints/20261130/hil-run31-safari-tile-sync/REPORT.md)。

### R42-DATA-CLEAR-MIGRATION · 已授权的 Data 迁移验收

- 状态 `done`，依赖 无。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 42 候选、迁移凭据与批准。
- 输出为两次临时启动及历史 boot_a 刷写回执。
- 完成条件为Run 42 双重检查、迁移后重启及历史刷写均有回执。
- 文件与证据见 [hil-run42-clear-migration/REPORT.md](sprints/20261130/hil-run42-clear-migration/REPORT.md)。

### R43D-DAILY · 背光、应用、USB 与 GPU 日用基线

- 状态 `done`，依赖 `R37-R38-USB-CDC`、`R40-DAILY-HIL`、`R42-DATA-CLEAR-MIGRATION`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为Run 43d 候选与已批准的日用镜像。
- 输出为KTZ8866 状态读回、应用与 USB/GPU 日志、历史刷写回执。
- 完成条件为记录已验证的熄屏唤醒、Safari、USB 连续通信与历史刷写；横屏流畅度与组合负载稳定性由 Run 44 验收。
- 文件与证据见 [hil-run43-daily-fixes/REPORT.md](sprints/20261130/hil-run43-daily-fixes/REPORT.md)。

### PHID · Run 21 Pogo 键盘与 HID

- 状态 `blocked`，依赖 `PNUB`。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为USB1 提供者、Pogo GPIO 83 和电源状态机、Run 21 原始审查与修订裁决。
- 输出为设备枚举、按键报告、多键、拔插和睡醒记录。
- 完成条件为每个物理按键只发布一次，拔插与唤醒后无卡键，笔、Pogo 与 USB0 同时可用。
- 阻断原因为Run 21 出现 Stage 2 阻断和真机端口断开，后续 r5 离线裁决通过，端口恢复仍缺真机证据。
- 文件与证据见 [hil-run21-pogo-iohid/SYMBOL_ABI_REPORT.md](sprints/20261130/hil-run21-pogo-iohid/SYMBOL_ABI_REPORT.md) · [hil-run21-stage2-review-input/stage2-review.md](sprints/20261130/hil-run21-stage2-review-input/stage2-review.md) · [hil-run21-stage2-r5/stage2-review.md](sprints/20261130/hil-run21-stage2-r5/stage2-review.md)。

### VENC · Run 22 Venus 与 AppleAVE2 硬件编码

- 状态 `blocked`，依赖 `VENUS-HFI-DECODE`。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为Run 22 编码 ABI、NV12 素材和 HFI 报文。
- 输出为可回放码流、编码回调与退出路径记录。
- 完成条件为后续阶段目标（不阻断 REL）：修复 HFI 初始化，通过两种分辨率的真实编码、码流回放与多轮释放验证。
- 阻断原因为历史真机交接记录 HFI 0x21001 返回 0x100e，仓库中的 ABI 报告覆盖离线验证；本节点已移出第二阶段本期目标（本期媒体由 V3 硬件解码覆盖），归属后续阶段，不阻断 REL。
- 文件与证据见 [hil-run22-venus-venc/ENCODER_ABI_REPORT.md](sprints/20261130/hil-run22-venus-venc/ENCODER_ABI_REPORT.md)。

### CAM-C0 · Run 24 摄像头 CCI 初始接通

- 状态 `blocked`，依赖 `R20-HAPTICS-STYLUS`。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为Run 24 CCI0、CCI1 诊断、原厂时钟和供电顺序。
- 输出为版本寄存器读回、复位确认和清理证据。
- 完成条件为后续阶段目标（不阻断 REL）：真机完成 CCI 初始探测与复位响应，每条失败路径都恢复时钟和供电。
- 阻断原因为历史真机交接记录 stage=-1、err=0xb02c，独立审查只覆盖离线范围；本节点已移出第二阶段本期目标，归属后续阶段，不阻断 REL。
- 文件与证据见 [hil-run24-subsys-bringup/stage2-verdict.md](sprints/20261130/hil-run24-subsys-bringup/stage2-verdict.md)。

### WIFI-PCIE0 · Run 25b Wi-Fi PCIe0

- 状态 `blocked`，依赖 无。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为PCIe0 回退路径与 QCA6390 蓝牙共享资源。
- 输出为BAR0 清理顺序、RPMh 投票证明与连接回归。
- 完成条件为后续阶段目标（不阻断 REL）：两项审查问题均关闭，Wi-Fi、蓝牙并发和休眠恢复保持工作。
- 阻断原因为Stage 2 阻断两项，BAR0 清理顺序以及蓝牙共享 RPMh 投票可能被误清；本节点已移出第二阶段本期目标（本期无线由 R40-DAILY-HIL 与 WIFI-AUTOJOIN 覆盖），归属后续阶段，不阻断 REL。
- 文件与证据见 [hil-run25-wifi-pcie0/stage2-verdict.md](sprints/20261130/hil-run25-wifi-pcie0/stage2-verdict.md)。

### THERMAL-90-95-84 · CPU 温控阈值合并

- 状态 `pending`，依赖 `R44-LIVE-HIL`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为CpuFreqProbe 的 90/95/84 °C 补丁、当前配方和热负载证据。
- 输出为合并凭据、温度和频率曲线。
- 完成条件为核对配方已有补丁与待合入来源并去除重复，独立审查通过，验证降频、恢复阈值和长时负载。
- 文件与证据见 [perf-audio-power/cpu-thermal-90-95-84.patch](sprints/20261130/perf-audio-power/cpu-thermal-90-95-84.patch) · [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md)。

### PMERGE · 外设补丁合并与整镜链接

- 状态 `pending`，依赖 `DAILY-FLASH-NODOG`、`R23-ACTIVE-HAPTICS`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `build:wsl`。
- 输入为Pogo、笔、P9418、USB1 与 PM8150B 主动触感合并补丁。
- 输出为完整镜像、接口符号和 ADT 证据。
- 完成条件为整镜链接无未定义符号，复核 ADT、启动参数和信任清单，产物可供 PNUB 与 PEN 使用。
- 文件与证据见 [periph-rc-rebase/REPORT.md](sprints/20261130/periph-rc-rebase/REPORT.md) · [dag-next-venus-periph/peripherals-merge.patch](sprints/20261130/dag-next-venus-periph/peripherals-merge.patch)。

### PNUB · USB1 主机提供者与 xHCI

- 状态 `pending`，依赖 `PMERGE`。
- 检查级别 `tier_2`，模型 `gemini-4-hydrogen`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为USB1 资源、AppleEmbeddedUSBNub ABI 与板级 IRQ、SID。
- 输出为Apple 驱动接管、DMA 与停止顺序记录。
- 完成条件为AppleUSBXHCI 匹配提供者、IRQ 和 DMA 正常，停止控制器后有序释放 SMMU、PHY 和电源。
- 文件与证据见 [usb1-xhci-pnub/REPORT.md](sprints/20261130/usb1-xhci-pnub/REPORT.md)。

### PEN · 手写笔与磁吸充电回归

- 状态 `pending`，依赖 `PMERGE`、`R20-HAPTICS-STYLUS`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为合并镜像、NT36523 触控（QUPv3 SE4 SPI）与 P9418 无线充（SE8 I2C 0x3b）诊断、目标手写笔：联想小新触控笔第二代（国行 ZG38C03712 / 海外 Lenovo Precision Pen 3 / 型号 Lenovo BTP-131，FCC ID 2ABWEBTP131）、厂商已核实规格：主动笔协议 MPP 2.0 与 LPP/LPP 2.0（18-210 kHz，4096 级压感、倾斜、单侧键）、BLE 配对与按键/电量（2400-2483.5 MHz）、内置 30 mAh 锂电无 USB-C 口、依赖兼容联想平板 13.56 MHz NFC 磁吸无线充电与自动配对、待验证项：笔身实机型号丝印确认为 BTP-131/ZG38C03712；BTP-131 与 elish NT36523 触控固件（公开资料为 WGP）的协议兼容性及 SPI 笔包格式；无联想平板 NFC 触发时的独立 BLE 广播配对与 GATT UUID；elish 侧边磁极/Hall 与 P9418 对 13.56 MHz NFC 笔充的兼容性。
- 输出为笔身型号丝印核对、NT36523 与 BTP-131 协议兼容性实测结论、BLE 配对与按键日志、触笔（若兼容）、手掌、十指、P9418 磁吸充电兼容性实测、安全关断与睡醒记录。
- 完成条件为先实机核对笔身丝印确认为小新二代触控笔（Lenovo BTP-131 / ZG38C03712）并验证三项待验证契约：（1）BTP-131（官方 MPP 2.0 / LPP 2.0）能否被 elish NT36523 触控固件识别并产出悬停、压感、倾斜与同时触控；（2）脱离联想平板 NFC 时独立 BLE 配对、电量与单侧键上报路径；（3）elish 侧边磁吸/Hall 与 P9418 能否兼容该笔 13.56 MHz NFC 无线充。兼容项须通过悬停、压感、倾斜、防误触、十指并发与分离后按板级顺序关断并保留 USB 充电回归；若实测证实触控协议或无线充物理不兼容，则记录可复现实机证据、保证 P9418/NT36523 安全关断不异常，并触发换笔或范围重评估后再关闭。
- 文件与证据见 [hil-run20-haptics-stylus/stage2-verdict.md](sprints/20261130/hil-run20-haptics-stylus/stage2-verdict.md) · [periph-rc-prep/REPORT.md](sprints/20261130/periph-rc-prep/REPORT.md)。

### EXT · Pogo、USB-C 与蓝牙 HID 矩阵

- 状态 `pending`，依赖 `PHID`、`SLEEP`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为三类外设、USB-C 数据角色与 QCA6390 连接。
- 输出为鼠标、键盘、角色切换、拔插及充电证据。
- 完成条件为三类外设均可重连与唤醒，USB-C 主机和连接电脑的角色切换后仍可通信与充电。
- 文件与证据见 [periph-rc-prep/REPORT.md](sprints/20261130/periph-rc-prep/REPORT.md)。

### V3 · VideoToolbox 实际应用硬件解码

- 状态 `pending`，依赖 `R19B-D5500-RESIDENT`、`DAILY-FLASH-NODOG`。
- 检查级别 `tier_2`，模型 `gemini-4-neon`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为D5500 ABI、AVC 与 HEVC 样本、签名 VideoToolbox 客户端。
- 输出为IOSurface 回调、逐帧校验与软硬件 A/B 性能记录。
- 完成条件为VideoToolbox 报告硬件解码，实际应用显示首帧、播放、变分辨率与退出，记录帧率、CPU 和异常。
- 文件与证据见 [venus-v3-bridge/REPORT.md](sprints/20261130/venus-v3-bridge/REPORT.md) · [venus-hevc-v3-rebase/REPORT.md](sprints/20261130/venus-hevc-v3-rebase/REPORT.md)。

### WIFI-AUTOJOIN · Wi-Fi 冷启动自动加入

- 状态 `pending`，依赖 `DAILY-FLASH-NODOG`、`R40-DAILY-HIL`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为21H461 自动加入契约、Run 29 RSSI 修复、已保存的 WPA2 网络。
- 输出为扫描、自动加入决策、关联、DHCP、DNS 与 HTTPS 时间线。
- 完成条件为冷启动解锁后不打开设置，在 30 秒内完成已保存的 2.4 GHz 和 5 GHz 网络关联与 DHCP，并通过手动切换、唤醒重连、DNS、HTTPS 及蓝牙共存测试。
- 文件与证据见 [specs/wifi-autojoin-spec.md](specs/wifi-autojoin-spec.md) · [hil-run29-wifi-autojoin/REPORT.md](sprints/20261130/hil-run29-wifi-autojoin/REPORT.md) · [hil-run44-os-stability-perf/REPORT.md](sprints/20261130/hil-run44-os-stability-perf/REPORT.md)。

### LOCATIOND · 真实 Wi-Fi 定位

- 状态 `pending`，依赖 `WIFI-AUTOJOIN`。
- 检查级别 `tier_2`，模型 `gemini-4-hydrogen`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为locationd 启动策略和权限、扫描代次与两处实测地点。
- 输出为Maps、Weather 与测试客户端的请求、时间和精度记录。
- 完成条件为两个真实地点获得相应位置，关闭无线的对照结果明确，后台 CPU 与扫描频率满足预算。
- 文件与证据见 [designs/LOCATIOND_WIFI_DESIGN.md](notes/designs/LOCATIOND_WIFI_DESIGN.md) · [locationd-wifi-loc/REPORT.md](sprints/20261130/locationd-wifi-loc/REPORT.md)。

### SLEEP · 休眠、合盖与无线恢复

- 状态 `pending`，依赖 `WIFI-AUTOJOIN`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为背光与 DPU 暂停、蓝牙会话、Hall 中断及温度和电流测量。
- 输出为休眠恢复矩阵、唤醒原因与待机电流。
- 完成条件为电源键及快速开合盖均可恢复，Wi-Fi、蓝牙、触控、充电和数据保持正常。
- 文件与证据见 [sleep-bt-power/REPORT.md](sprints/20261130/sleep-bt-power/REPORT.md) · [designs/SLEEP_POWER_LID_AUDIT.md](notes/designs/SLEEP_POWER_LID_AUDIT.md)。

### ALS · 自动亮度和共用 DSP 中断回归

- 状态 `pending`，依赖 `R25A-ALS-BACKLIGHT`、`SLEEP`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为前后照度 SSC、ADSP/SLPI IPCC 分发、原厂标定与睡醒样本。
- 输出为照度、亮度请求、KTZ8866 读回、运动和音频并发记录。
- 完成条件为自动与手动亮度分工正确，遮光和唤醒后重新采样，保持旋转与 ADSP 音频工作。
- 文件与证据见 [als-autobrightness/REPORT.md](sprints/20261130/als-autobrightness/REPORT.md) · [sensors-ipcc-fix/REPORT.md](sprints/20261130/sensors-ipcc-fix/REPORT.md)。

### ABAS · 八路扬声器和声学延迟基线

- 状态 `pending`，依赖 `DAILY-FLASH-NODOG`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为APR、HAL 时间戳与外部声学采样。
- 输出为八路输出校验和声学基线报告。
- 完成条件为核对八个功放输出、相位与保护，录得 WriteMix 到扬声器的延迟分布。
- 文件与证据见 [audio-power-impl/REPORT.md](sprints/20261130/audio-power-impl/REPORT.md) · [audio-lowlatency/REPORT.md](sprints/20261130/audio-lowlatency/REPORT.md)。

### ALOW · 低延迟音频和缓冲周期

- 状态 `pending`，依赖 `ABAS`。
- 检查级别 `tier_2`，模型 `gemini-4-hydrogen`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为声学基线、5 ms 周期和 DSP 回执。
- 输出为周期协商、队列水位、欠载和声学分位数。
- 完成条件为稳定播放中位数不超过 50 ms、p95 不超过 60 ms，混合负载零欠载和陈旧 DMA 回执。
- 文件与证据见 [audio-lowlatency/REPORT.md](sprints/20261130/audio-lowlatency/REPORT.md)。

### MIC · 麦克风、录音权限与全双工

- 状态 `pending`，依赖 `ABAS`。
- 检查级别 `tier_2`，模型 `gemini-4-hydrogen`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为WCD938x 路径、CAF 录音与双工时钟。
- 输出为60 秒实际录音及权限、双工、退出验证。
- 完成条件为系统应用录制有效声音，允许与拒绝权限均符合预期，退出后释放采集。
- 文件与证据见 [mic-capture-impl/REPORT.md](sprints/20261130/mic-capture-impl/REPORT.md) · [mic-wcd938x-fix/REPORT.md](sprints/20261130/mic-wcd938x-fix/REPORT.md)。

### TOUCH · 十指、触控中断与延迟

- 状态 `pending`，依赖 `DAILY-FLASH-NODOG`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为触控 IRQ 及十指生命周期补丁、实际物理触控样本。
- 输出为至少 1000 个触点及 IRQ 至 HID 计数。
- 完成条件为IRQ 至 HID 的 p95 不超过 1 ms、p99 不超过 2 ms，十指、复用 ID 与笔 ID 检查通过。
- 文件与证据见 [touch-irq-10finger/REPORT.md](sprints/20261130/touch-irq-10finger/REPORT.md)。

### USB0 · USB 配对与安装代理

- 状态 `pending`，依赖 `DAILY-FLASH-NODOG`、`R37-R38-USB-CDC`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为62078 协议记录、lockdownd 与 Finder 信任交互。
- 输出为QueryType、Pair、StartSession 与安装代理记录。
- 完成条件为Mac 读到 21H461 身份并完成授权配对，物理拔插可恢复连接。
- 文件与证据见 [subsystems/usb.md](docs/subsystems/usb.md) · [data-app-readiness/REPORT.md](sprints/20261130/data-app-readiness/REPORT.md)。

### APP · 自有签名应用安装与持久化

- 状态 `pending`，依赖 `USB0`、`R42-DATA-CLEAR-MIGRATION`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为签名 IPA 与对应 provisioning profile、已批准的数据验证窗口。
- 输出为安装回执、启动、重启后的标记读取与 Data 核对。
- 完成条件为安装代理返回 Complete，应用可启动并在重启后读回测试标记，数据变化限于授权范围。
- 文件与证据见 [data-app-readiness/REPORT.md](sprints/20261130/data-app-readiness/REPORT.md)。

### GAME · 音游输入、呈现与声音端到端验收

- 状态 `pending`，依赖 `APP`、`TOUCH`、`ALOW`、`WIFI-AUTOJOIN`、`P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_2`，模型 `auto/gpt-6-luna`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为已授权的应用、固定设置和图形、触控、声学计时。
- 输出为三款音游运行记录、帧统计和 30 分钟组合负载。
- 完成条件为Phigros、Arcaea、Muse Dash 各运行 300 秒，组合负载验证 GPU、Wi-Fi、十指与音频。
- 文件与证据见 [rhythm-game-harness/REPORT.md](sprints/20261130/rhythm-game-harness/REPORT.md)。

### REL · 第二阶段整机发布与回归

- 状态 `pending`，依赖 `PEN`、`EXT`、`ALS`、`LOCATIOND`、`MIC`、`GAME`、`V3`、`THERMAL-90-95-84`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.2-sol`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为全部依赖的真机证据、固定源码与配方、授权目标。
- 输出为三阶段裁决、成对镜像和整机临时启动回执。
- 完成条件为最终合并镜像通过三阶段与整机组合回归，记录温控、充电、待机、音频、图形、网络、USB 与数据完整性；本期发布仅以当前依赖闭环为门槛，后续阶段节点 CAM-C0、VENC、WIFI-PCIE0 及已由 R45-METRICS-WINDOW-FIX 替代的历史基线 R45-METRICS-BASELINE 均移出本期目标，其阻塞不阻断 REL。
- 文件与证据见 [elish-release-preflight/SKILL.md](.agents/skills/elish-release-preflight/SKILL.md)。

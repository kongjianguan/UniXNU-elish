# UniXNU Elish 工程计划

计划数据维护在 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json)。编辑后运行 `python3 scripts/validate-dag.py --write-markdown` 更新本页。

## 关键路径

`P0-REPO-UNIFY` → `P0-WATCHDOG-AMFI` → `P1-FENCE-DISPLAY` → `P1-TOUCH-120HZ` → `P2-DISPLAY-120HZ` → `P2-ZEROCOPY-SCANOUT` → `REL-BANGDREAM-120`

调度时等待先决节点达到所列验收交付，并按资源锁互斥运行。设备启动和刷写授权遵循 [工作区规则](AGENTS.md)。发布前按 `tier_0`/`tier_1`/`tier_2` 运行 `scripts/elish-pregate.py`；通过后再按需唤醒持久化审查代理 `bot:elish-reviewer`。`offline_certified` 表示该节点的离线交付已通过。`ready` 表示依赖已满足。`blocked` 表示有已知阻断。

## 节点

### P0-REPO-UNIFY · 收拢源码真值与合入待合并提交至 main

- 状态 `done`，依赖 无。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 输入为分支 253be03 / 3dccc9e / 9dd1256 与 WSL 构建树。
- 输出为干净的 main 分支、统一构建脚本与离线通过的 -debug-hil.img。
- 完成条件为253be03、3dccc9e、9dd1256 全部合入 main，WSL 清理冗余构建目录使占用低于 10GiB，单命令可构建出带看门狗的 -debug-hil.img。
- 文件与证据见 [p0-repo-unify/REPORT.md](sprints/20261212/p0-repo-unify/REPORT.md) · [p0-repo-unify/verification.txt](sprints/20261212/p0-repo-unify/verification.txt) · [p0-repo-unify/disk.txt](sprints/20261212/p0-repo-unify/disk.txt) · [p0-repo-unify/manifest.json](sprints/20261212/p0-repo-unify/manifest.json) · [p0-repo-unify/manifest-replay.json](sprints/20261212/p0-repo-unify/manifest-replay.json) · [p0-repo-unify/build-log.txt](sprints/20261212/p0-repo-unify/build-log.txt)。

### P0-WATCHDOG-AMFI · 排查 amfi 启动参数并验证看门狗独立于 XNU 死锁触发

- 状态 `done`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为P0-REPO-UNIFY 产出的基线镜像与 amfi 参数 A/B 配置。
- 输出为ab-probe.log S1 vs S2 定位 cs_enforcement_disable=1 导致 bootloader 后卡死，已从 build-debug-hil.sh 与 debug-hil-build.sh 剥离、early-watchdog.patch 将看门狗提前至 EARLY_BOOT，early-wdt-test.log 实测 +73.8s 自动复位回到 fastboot (18d1:d00d)。
- 完成条件为明确导致 bootloader 后卡死的 amfi 参数并剔除；模拟早期死锁时看门狗在超时后自动将设备拉回 fastboot (18d1:d00d)，无需人工干预。
- 文件与证据见 [p0-watchdog-amfi/ab-probe.log](sprints/20261212/p0-watchdog-amfi/ab-probe.log) · [p0-watchdog-amfi/early-watchdog.patch](sprints/20261212/p0-watchdog-amfi/early-watchdog.patch) · [p0-watchdog-amfi/early-wdt-test.log](sprints/20261212/p0-watchdog-amfi/early-wdt-test.log) · [scripts/build-debug-hil.sh](scripts/build-debug-hil.sh) · [wsl/debug-hil-build.sh](scripts/wsl/debug-hil-build.sh) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-FENCE-DISPLAY · 上机验证三态 Fence 与消除冷启动黑屏

- 状态 `done`，依赖 `P0-WATCHDOG-AMFI`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为合入 253be03 的调试镜像。
- 输出为p1-all-debug-hil.img (SHA-256 1a7f60bc6fbbd0751aba2be3796167d0cc7306df4e17f297fc129426232b9c83)、desktop.png (800x1280, 1,379,789 B, 1280/1280 = 100.00% valid non-black pixel rows)、[c3-gui]/[c3-display] (clients=10 client_pid=253 validation=39 accepted=39 rejected=0 retired=39 direct=39 failures=0); [c3-fence] (reads/s=0 s0=2 s1=0 bad=0 sub=7/7 pub=6 refused=0)。
- 完成条件为串口 [c3-fence] reads/s < 100 且 bad=0、refused=0；冷启动 30s 内进入桌面，截图有效像素行数 > 80%。
- 文件与证据见 [fence-tri-state/analysis.md](sprints/20261211/fence-tri-state/analysis.md) · [p1-fence-display/desktop.png](sprints/20261212/p1-fence-display/desktop.png) · [p1-all/console.log](sprints/20261212/p1-all/console.log) · [p1-all/console_live.log](sprints/20261212/p1-all/console_live.log) · [p1-all/klog_1.txt](sprints/20261212/p1-all/klog_1.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-WIFI-AUTOJOIN · 验证 Wi-Fi 冷启动自动加入与 HTTPS 连通性

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为合入 9dd1256 的调试镜像与已保存 WPA2 网络。
- 输出为p1-all-debug-hil.img (1199 MSIs, vectors 0060407f, DMA failures 0) & p1-combo-debug-hil.img (7ce96765..., 4906 MSIs, vectors 006040ff)、wlan0 associated (5220 MHz, rssi -34), DHCP en0 192.168.1.92, ping OK, in dns 11 tcp 273 syn-ack 17、background daemons (rapportd, geod) established multiple 443 HTTPS connections。
- 完成条件为冷启动解锁后 30s 内不打开设置自动连上 2.4G/5G Wi-Fi 并获取 IP，curl HTTPS 返回 200，唤醒后自动重连。
- 文件与证据见 [specs/wifi-autojoin-spec.md](specs/wifi-autojoin-spec.md) · [p1-wifi-autojoin/console.log](sprints/20261212/p1-wifi-autojoin/console.log) · [p1-wifi-autojoin/ifconfig.txt](sprints/20261212/p1-wifi-autojoin/ifconfig.txt) · [p1-all/console_live.log](sprints/20261212/p1-all/console_live.log) · [p1-all/ifconfig.txt](sprints/20261212/p1-all/ifconfig.txt) · [p1-all/klog_1.txt](sprints/20261212/p1-all/klog_1.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-TOUCH-120HZ · 打通十指触控从驱动到用户态 App 的完整响应链路

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为NT36523 触控驱动与用户态输入注入/物理实测脚本。
- 输出为p1-all-v5-debug-hil.img (SHA-256: 6fd10a1fcd346398e8c4fcc816cfa84adb98070fe4b8cbf54605a9844f1f2c7c)、n=1082, max_us=1371, bins=769/285/16/9/3/0/0/0 (p50<=125us, p95<=250us, p99<=500us), gaps=0, overflow=0, hid_err=0, tap ok, swipe ok。
- 完成条件为实测 ≥1000 触点 IOHID 采样率 ≥118Hz，IRQ 至 HID p95 ≤ 1ms、p99 ≤ 2ms，系统设置与游戏界面点击/拖动 100% 生效。
- 文件与证据见 [subsystems/touch.md](docs/subsystems/touch.md) · [p1-v5-probe/console.log](sprints/20261212/p1-v5-probe/console.log) · [p1-v5-probe/swipes.log](sprints/20261212/p1-v5-probe/swipes.log) · [p1-v5-probe/tap.txt](sprints/20261212/p1-v5-probe/tap.txt) · [p1-v4-touch-stress/settings_tap.png](sprints/20261212/p1-v4-touch-stress/settings_tap.png) · [p1-v4-touch-stress/console.log](sprints/20261212/p1-v4-touch-stress/console.log) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-AUDIO-V3 · 核验 T970Audio ABI 4 音频插件、八扬声器与麦克风

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为scripts/wsl/patches/elish-audio-hal.patch、sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch、.local/t970-hal-out/stage/T970Audio.driver。
- 输出为p1-all-v7-debug-hil.img (SHA-256: bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133)、[c3-audio-mic] verified capture periods; input ready、[c3-audio-stream] stream[3]=810 stream[4]=806 out_late=0 peak=4244/4244、[c3-adsp] PAS 1 ... glink channel=apr_audio_svc up=1, APR ready=1、8x CS35L41 DEVID=0x35a40 configured=1, CoreAudio host clock rc=0x0, TERT_TDM bclk=12288000、wifi-ajfix-p1-all-v7.patch (SHA-256: 96f61231e51e7fa48821501b52530d8eea3133ccdb9730d710f41c9d2f69ebfa)。
- 完成条件为串口打印 CoreAudio host clock rc=0x0 value=0x124f800；播放音乐时 stream[3]/[4] 同步增长、out_late=0、peak>0；麦克风 60s 录音有效。
- 文件与证据见 [/AGENTS.md](AGENTS.md) · [p1-v4-probe/klog_audio.txt](sprints/20261212/p1-v4-probe/klog_audio.txt) · [p1-v5-probe/klog_audio.txt](sprints/20261212/p1-v5-probe/klog_audio.txt) · [p1-v6-probe/console.log](sprints/20261212/p1-v6-probe/console.log) · [p1-v6-probe/klog_audio.txt](sprints/20261212/p1-v6-probe/klog_audio.txt) · [p1-v7-probe/console.log](sprints/20261212/p1-v7-probe/console.log) · [p1-v7-probe/klog_audio.txt](sprints/20261212/p1-v7-probe/klog_audio.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-APP-INSTALL · 验收 USB0 配对与自有签名 IPA 通用安装卸载

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为lockdownd 服务与签名测试 IPA。
- 输出为.local/dag-bangdream/elish_install_tcp.py (SHA-256: f23e593325d58385b1bca99a115447eb1d2e135a70e68c2fba2575954b69aab5)、bangdream-bundle.tar.gz (125,962,860 B, 580 files / 28 dirs / 507,840,259 B), open-app com.bilibili.star PID 255、survived reboot into p1-v3-probe, clean rm-rf + ls-rebuild-apps uninstall (has_bilibili=False)。
- 完成条件为无需修改系统镜像即可通过 USB0 安装自有签名 IPA，启动正常、重启后读回测试标记并可完整卸载。
- 文件与证据见 [subsystems/usb.md](docs/subsystems/usb.md) · [p1-app-install/console.log](sprints/20261212/p1-app-install/console.log) · [p1-app-install/install_tcp_fallback.log](sprints/20261212/p1-app-install/install_tcp_fallback.log) · [p1-app-install/after_install.png](sprints/20261212/p1-app-install/after_install.png) · [p1-v3-probe/ps_bangdream.txt](sprints/20261212/p1-v3-probe/ps_bangdream.txt) · [p1-v3-probe/bangdream_launch.png](sprints/20261212/p1-v3-probe/bangdream_launch.png) · [p1-v3-probe/ls_apps_after_uninstall.txt](sprints/20261212/p1-v3-probe/ls_apps_after_uninstall.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-SLEEP-ALS · 验收休眠唤醒与自动亮度传感器闭环

- 状态 `done`，依赖 `P1-WIFI-AUTOJOIN`、`P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为休眠/合盖唤醒测试序列与 KTZ8866 背光读回脚本。
- 输出为p1-all-v5-debug-hil.img (6fd10a1f...), 5x key power 100 sleep/wake cycles recovered pong pid=58 & en0 192.168.1.92 (uptime_ms=152865->174606)、ElishAmbientLight (registry_id=0x10000019c), [c3-backlight] KTZ8866 id=0x21 ... brightness=1010/1110 verified。
- 完成条件为电源键与开合盖 5 次唤醒后 Wi-Fi/触控/音频/USB 全部恢复；遮挡光感后 KTZ8866 亮度寄存器自动调节。
- 文件与证据见 [designs/SLEEP_POWER_LID_AUDIT.md](notes/designs/SLEEP_POWER_LID_AUDIT.md) · [p1-v5-probe/sleep_5x.txt](sprints/20261212/p1-v5-probe/sleep_5x.txt) · [p1-v5-probe/als.txt](sprints/20261212/p1-v5-probe/als.txt) · [p1-v5-probe/console.log](sprints/20261212/p1-v5-probe/console.log) · [p1-v5-probe/klog_after_sleep.txt](sprints/20261212/p1-v5-probe/klog_after_sleep.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P2-DISPLAY-120HZ · 全局切换 vsync=120 并实测 120Hz 面板帧节奏

- 状态 `pending`，依赖 `P1-TOUCH-120HZ`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为全仓 5 份 board.toml 配置与 120Hz 面板时序。
- 输出为全新采集的 [c3-window] 120Hz 帧间隔统计 JSON。
- 完成条件为全仓 board.toml 均设为 vsync=120；真机实测滑动与动画 mean_us ≤ 8500 (≥117.6FPS)、on_time ≥ 95%、missed ≤ 0.15%。
- 文件与证据见 [subsystems/display.md](docs/subsystems/display.md) · [p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)。

### P2-ZEROCOPY-SCANOUT · 打通 Metal/Turnip 到 DPU 的直接扫描输出零拷贝

- 状态 `pending`，依赖 `P2-DISPLAY-120HZ`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为DPU VIG0/VIG1 直接扫描路径与旋转处理。
- 输出为direct scanout 计数、copied=0 证据与横竖屏旋转录像。
- 完成条件为横竖屏连续动画下 direct 计数持续增长、copied=0、GPU/SMMU 零故障、无花屏或撕裂。
- 文件与证据见 [subsystems/display.md](docs/subsystems/display.md) · [p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)。

### P2-VIDEO-HWDEC · 打通 VideoToolbox 硬件视频解码 (AVC/HEVC)

- 状态 `pending`，依赖 `P1-APP-INSTALL`、`P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为常驻 AppleD5500 服务与 VideoToolbox 测试客户端。
- 输出为AVC/HEVC 硬解首帧、变分辨率与软硬解 CPU 对比。
- 完成条件为VideoToolbox 报告硬件解码激活，1080p/4K AVC 与 HEVC 正常渲染播放且 CPU 占用较软解降低 ≥ 50%。
- 文件与证据见 [designs/VENUS_HWDEC_BLUEPRINT.md](notes/designs/VENUS_HWDEC_BLUEPRINT.md) · [p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)。

### REL-BANGDREAM-120 · 最终整机合流与邦多利 120FPS 满血验收

- 状态 `blocked`，依赖 `P1-SLEEP-ALS`、`P2-ZEROCOPY-SCANOUT`、`P2-VIDEO-HWDEC`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为合入全部子系统修复的候选镜像与音游测试套件。
- 输出为邦多利 120FPS 录像与帧统计、30 分钟组合压测报告。
- 完成条件为邦多利连续运行 300s 帧率 ≥116FPS (mean_us ≤ 8600, p99 ≤ 12000) 且进入账号登录界面；三款音游十指触控+BGM 零断音；30 分钟混合负载零崩溃。
- 阻断原因为bd23 和关闭读回的 bd24 均已显示角色动画和标题画面。9.4.3 客户端点击开始后显示更新维护公告，记录到 HTTP 426，中国区 App Store 版本为 10.1.3。部分文字显示为色块，未进入账号登录界面。300 秒全局显示完成速率分别为 15.2921 和 14.4509 FPS，未取得游玩帧率。bd24 串口末尾截断。Stage 1 仍有 49 项阻断，前置节点、三款音游和连续 30 分钟混合负载尚未完成。
- 文件与证据见 [/AGENTS.md](AGENTS.md) · [rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md) · [bd11-01/results.json](sprints/20261212/rel-bangdream-120/bd11-01/results.json) · [bd11-02/results.json](sprints/20261212/rel-bangdream-120/bd11-02/results.json) · [bd11-02/launch.mp4](sprints/20261212/rel-bangdream-120/bd11-02/launch.mp4) · [bd11-02/timing.json](sprints/20261212/rel-bangdream-120/bd11-02/timing.json) · [bd12-control/telemetry.log](sprints/20261212/rel-bangdream-120/bd12-control/telemetry.log) · [bd12-direct/results.json](sprints/20261212/rel-bangdream-120/bd12-direct/results.json) · [bd13-direct/results.json](sprints/20261212/rel-bangdream-120/bd13-direct/results.json) · [bd13-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd13-direct/launch.mp4) · [unity/pid-262.log](sprints/20261212/rel-bangdream-120/unity/pid-262.log) · [prior/status.log](sprints/20261212/rel-bangdream-120/prior/status.log) · [prior/tier2-bd13.json](sprints/20261212/rel-bangdream-120/prior/tier2-bd13.json) · [prior/tier2-main.json](sprints/20261212/rel-bangdream-120/prior/tier2-main.json) · [prior/p2-v11-invariants.json](sprints/20261212/rel-bangdream-120/prior/p2-v11-invariants.json) · [bd14/status.log](sprints/20261212/rel-bangdream-120/bd14/status.log) · [bd14/stage1-summary.json](sprints/20261212/rel-bangdream-120/bd14/stage1-summary.json) · [bd14/bd14-invariants.json](sprints/20261212/rel-bangdream-120/bd14/bd14-invariants.json) · [bd14/tier2-clean.json](sprints/20261212/rel-bangdream-120/bd14/tier2-clean.json) · [recovery/status.log](sprints/20261212/rel-bangdream-120/bd14/recovery/status.log) · [recovery/gates.log](sprints/20261212/rel-bangdream-120/bd14/recovery/gates.log) · [recovery/sources.sha256](sprints/20261212/rel-bangdream-120/bd14/recovery/sources.sha256) · [recovery/bd14.xnu.json](sprints/20261212/rel-bangdream-120/bd14/recovery/bd14.xnu.json) · [bd16/inputs.json](sprints/20261212/rel-bangdream-120/bd16/inputs.json) · [bd16/bd15-inputs.json](sprints/20261212/rel-bangdream-120/bd16/bd15-inputs.json) · [bd16/bd16-invariants.json](sprints/20261212/rel-bangdream-120/bd16/bd16-invariants.json) · [bd16/bd16.source.sha256](sprints/20261212/rel-bangdream-120/bd16/bd16.source.sha256) · [bd16/bd16.xnu.json](sprints/20261212/rel-bangdream-120/bd16/bd16.xnu.json) · [bd16/network.json](sprints/20261212/rel-bangdream-120/bd16/network.json) · [unity/timeline.json](sprints/20261212/rel-bangdream-120/unity/timeline.json) · [bd16/status.log](sprints/20261212/rel-bangdream-120/bd16/status.log) · [bd17/inputs.json](sprints/20261212/rel-bangdream-120/bd17/inputs.json) · [bd17/bd17-invariants.json](sprints/20261212/rel-bangdream-120/bd17/bd17-invariants.json) · [bd17/timeline-audio.json](sprints/20261212/rel-bangdream-120/bd17/timeline-audio.json) · [bd17/hal-mapping.log](sprints/20261212/rel-bangdream-120/bd17/hal-mapping.log) · [bd17/comparison.json](sprints/20261212/rel-bangdream-120/bd17/comparison.json) · [bd17-direct/telemetry.log](sprints/20261212/rel-bangdream-120/bd17-direct/telemetry.log) · [bd17-repeat/telemetry.log](sprints/20261212/rel-bangdream-120/bd17-repeat/telemetry.log) · [bd18-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd18-direct/inputs.json) · [bd18-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd18-direct/timeline.json) · [bd18-direct/results.json](sprints/20261212/rel-bangdream-120/bd18-direct/results.json) · [bd18-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd18-direct/launch.mp4) · [bd19-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd19-direct/inputs.json) · [bd19-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd19-direct/timeline.json) · [bd19-direct/results.json](sprints/20261212/rel-bangdream-120/bd19-direct/results.json) · [bd19-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd19-direct/launch.mp4) · [bd20-direct/game.log](sprints/20261212/rel-bangdream-120/bd20-direct/game.log) · [bd21-direct/telemetry.log](sprints/20261212/rel-bangdream-120/bd21-direct/telemetry.log) · [bd21-repeat/telemetry.log](sprints/20261212/rel-bangdream-120/bd21-repeat/telemetry.log) · [bd22-direct/passes.json](sprints/20261212/rel-bangdream-120/bd22-direct/passes.json) · [bd22-direct/gpu.json](sprints/20261212/rel-bangdream-120/bd22-direct/gpu.json) · [bd23-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd23-direct/inputs.json) · [bd23-direct/results.json](sprints/20261212/rel-bangdream-120/bd23-direct/results.json) · [bd23-direct/passes.json](sprints/20261212/rel-bangdream-120/bd23-direct/passes.json) · [bd23-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd23-direct/timeline.json) · [bd23-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd23-direct/launch.mp4) · [bd23-direct/title-land.png](sprints/20261212/rel-bangdream-120/bd23-direct/title-land.png) · [bd23-direct/maintenance-land.png](sprints/20261212/rel-bangdream-120/bd23-direct/maintenance-land.png) · [bd24-direct/boot.log](sprints/20261212/rel-bangdream-120/bd24-direct/boot.log) · [bd24-repeat/inputs.json](sprints/20261212/rel-bangdream-120/bd24-repeat/inputs.json) · [bd24-repeat/title-land.png](sprints/20261212/rel-bangdream-120/bd24-repeat/title-land.png) · [bd24-repeat/maintenance-land.png](sprints/20261212/rel-bangdream-120/bd24-repeat/maintenance-land.png) · [bd24-repeat/timeline.json](sprints/20261212/rel-bangdream-120/bd24-repeat/timeline.json) · [bd24-repeat/launch.mp4](sprints/20261212/rel-bangdream-120/bd24-repeat/launch.mp4) · [bd24-repeat/results.json](sprints/20261212/rel-bangdream-120/bd24-repeat/results.json) · [bd24-repeat/timing.json](sprints/20261212/rel-bangdream-120/bd24-repeat/timing.json) · [bd24-repeat/gpu.json](sprints/20261212/rel-bangdream-120/bd24-repeat/gpu.json)。

# UniXNU Elish 工程计划

计划数据维护在 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json)。编辑后运行 `python3 scripts/validate-dag.py --write-markdown` 更新本页。

Xiaomi Pad 5 Pro elish（551038f4，SM8250）运行 iPadOS 17.7.11（21H461），可脱离主机作为主力平板连续使用。

- 关键路径按必需节点数量计算，未估计工期。仅必需节点参与日用验收；邦多利是其中的游戏里程碑。可选和 SKU 限制项目独立记录，缺少硬件或服务时保持阻断，不能宣称通过。
- 已完成记录只覆盖原验收范围。未完成节点下的文件是调查依据。邦多利 10.1.3 build 32 已通过三次客户端准入验证，运行时主数据、字形覆盖、账号登录和实际游玩帧率各按对应节点验收。
- 输入还包括全部直接依赖的输出。报告路径中的日期按实际运行日替换。报告附提交、构建摘要、设备及环境、命令、原始串口日志或截图路径、逐样本数据、阈值与机器判定；离线任务附构建日志和摘要清单。证据登记实际文件，禁止使用计划路径冒充证据。
- 只有 ready 或 pending 且依赖完成、资源锁空闲的节点可派发。blocked 须核实解除条件并更新状态。必需外部阻断仍阻止日用验收。持久操作及跨天验收仅由人工按授权执行，保持 blocked 直到核验完成。
- 遵守 AGENTS.md 磁盘预留、保护树及设备规则。临时启动仅用带看门狗的 debug-hil 镜像并记录自动返回 fastboot；连续窗口必须完整覆盖，长时测试须另行确认获批环境。任何持久刷写须单独明确批准。

## 关键路径

`P0-REPO-UNIFY` → `CACHE` → `PACK` → `BOOT` → `INVENTORY` → `RAM` → `GPU` → `FENCE` → `SURFACE` → `REAR` → `CAPTURE` → `PHOTO` → `PERM` → `REDACT` → `AUDIT` → `INSTALL` → `UPGRADE` → `REVERT` → `FAILUPDATE` → `FIELD` → `DAILY`

调度时等待先决节点达到所列验收交付，并按资源锁互斥运行。设备启动和刷写授权遵循 [工作区规则](AGENTS.md)。发布前按 `tier_0`/`tier_1`/`tier_2` 运行 `scripts/elish-pregate.py`；`offline_certified` 表示该节点的离线交付已通过。`ready` 表示依赖已满足。`blocked` 表示有已知阻断。

## 节点

### P0-REPO-UNIFY · 收拢源码真值与合入待合并提交至 main

- 状态 `done`，依赖 无。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 输入为分支 253be03 / 3dccc9e / 9dd1256 与 WSL 构建树。
- 输出为干净的 main 分支、统一构建脚本与离线通过的 -debug-hil.img。
- 完成条件为253be03、3dccc9e、9dd1256 全部合入 main，WSL 清理冗余构建目录使占用低于 10GiB，单命令可构建出带看门狗的 -debug-hil.img。
- 范围：必需。验收报告：`sprints/20261212/p0-repo-unify/REPORT.md`。
- 文件与证据见 [p0-repo-unify/REPORT.md](sprints/20261212/p0-repo-unify/REPORT.md) · [p0-repo-unify/verification.txt](sprints/20261212/p0-repo-unify/verification.txt) · [p0-repo-unify/disk.txt](sprints/20261212/p0-repo-unify/disk.txt) · [p0-repo-unify/manifest.json](sprints/20261212/p0-repo-unify/manifest.json) · [p0-repo-unify/manifest-replay.json](sprints/20261212/p0-repo-unify/manifest-replay.json) · [p0-repo-unify/build-log.txt](sprints/20261212/p0-repo-unify/build-log.txt)。

### P0-WATCHDOG-AMFI · 排查 amfi 启动参数并验证看门狗独立于 XNU 死锁触发

- 状态 `done`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为P0-REPO-UNIFY 产出的基线镜像与 amfi 参数 A/B 配置。
- 输出为ab-probe.log S1 vs S2 定位 cs_enforcement_disable=1 导致 bootloader 后卡死，已从 build-debug-hil.sh 与 debug-hil-build.sh 剥离、early-watchdog.patch 将看门狗提前至 EARLY_BOOT，early-wdt-test.log 实测 +73.8s 自动复位回到 fastboot (18d1:d00d)。
- 完成条件为明确导致 bootloader 后卡死的 amfi 参数并剔除；模拟早期死锁时看门狗在超时后自动将设备拉回 fastboot (18d1:d00d)，无需人工干预。
- 范围：必需。验收报告：`sprints/PROGRESS_LOG.md`。
- 文件与证据见 [p0-watchdog-amfi/ab-probe.log](sprints/20261212/p0-watchdog-amfi/ab-probe.log) · [p0-watchdog-amfi/early-watchdog.patch](sprints/20261212/p0-watchdog-amfi/early-watchdog.patch) · [p0-watchdog-amfi/early-wdt-test.log](sprints/20261212/p0-watchdog-amfi/early-wdt-test.log) · [scripts/build-debug-hil.sh](scripts/build-debug-hil.sh) · [wsl/debug-hil-build.sh](scripts/wsl/debug-hil-build.sh) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-FENCE-DISPLAY · 上机验证三态 Fence 与消除冷启动黑屏

- 状态 `done`，依赖 `P0-WATCHDOG-AMFI`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为合入 253be03 的调试镜像。
- 输出为p1-all-debug-hil.img (SHA-256 1a7f60bc6fbbd0751aba2be3796167d0cc7306df4e17f297fc129426232b9c83)、desktop.png (800x1280, 1,379,789 B, 1280/1280 = 100.00% valid non-black pixel rows)、[c3-gui]/[c3-display] (clients=10 client_pid=253 validation=39 accepted=39 rejected=0 retired=39 direct=39 failures=0); [c3-fence] (reads/s=0 s0=2 s1=0 bad=0 sub=7/7 pub=6 refused=0)。
- 完成条件为串口 [c3-fence] reads/s < 100 且 bad=0、refused=0；冷启动 30s 内进入桌面，截图有效像素行数 > 80%。
- 范围：必需。验收报告：`sprints/20261211/fence-tri-state/analysis.md`。
- 文件与证据见 [fence-tri-state/analysis.md](sprints/20261211/fence-tri-state/analysis.md) · [p1-fence-display/desktop.png](sprints/20261212/p1-fence-display/desktop.png) · [p1-all/console.log](sprints/20261212/p1-all/console.log) · [p1-all/console_live.log](sprints/20261212/p1-all/console_live.log) · [p1-all/klog_1.txt](sprints/20261212/p1-all/klog_1.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-WIFI-AUTOJOIN · 验证 Wi-Fi 冷启动自动加入与 HTTPS 连通性

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为合入 9dd1256 的调试镜像与已保存 WPA2 网络。
- 输出为p1-all-debug-hil.img (1199 MSIs, vectors 0060407f, DMA failures 0) & p1-combo-debug-hil.img (7ce96765..., 4906 MSIs, vectors 006040ff)、wlan0 associated (5220 MHz, rssi -34), DHCP en0 192.168.1.92, ping OK, in dns 11 tcp 273 syn-ack 17、background daemons (rapportd, geod) established multiple 443 HTTPS connections。
- 完成条件为冷启动解锁后 30s 内不打开设置自动连上 2.4G/5G Wi-Fi 并获取 IP，curl HTTPS 返回 200，唤醒后自动重连。
- 范围：必需。验收报告：`sprints/PROGRESS_LOG.md`。
- 文件与证据见 [specs/wifi-autojoin-spec.md](specs/wifi-autojoin-spec.md) · [p1-wifi-autojoin/console.log](sprints/20261212/p1-wifi-autojoin/console.log) · [p1-wifi-autojoin/ifconfig.txt](sprints/20261212/p1-wifi-autojoin/ifconfig.txt) · [p1-all/console_live.log](sprints/20261212/p1-all/console_live.log) · [p1-all/ifconfig.txt](sprints/20261212/p1-all/ifconfig.txt) · [p1-all/klog_1.txt](sprints/20261212/p1-all/klog_1.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-TOUCH-120HZ · 打通十指触控从驱动到用户态 App 的完整响应链路

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为NT36523 触控驱动与用户态输入注入/物理实测脚本。
- 输出为p1-all-v5-debug-hil.img (SHA-256: 6fd10a1fcd346398e8c4fcc816cfa84adb98070fe4b8cbf54605a9844f1f2c7c)、n=1082, max_us=1371, bins=769/285/16/9/3/0/0/0 (p50<=125us, p95<=250us, p99<=500us), gaps=0, overflow=0, hid_err=0, tap ok, swipe ok。
- 完成条件为实测 ≥1000 触点 IOHID 采样率 ≥118Hz，IRQ 至 HID p95 ≤ 1ms、p99 ≤ 2ms，系统设置与游戏界面点击/拖动 100% 生效。
- 范围：必需。验收报告：`sprints/PROGRESS_LOG.md`。
- 文件与证据见 [subsystems/touch.md](docs/subsystems/touch.md) · [p1-v5-probe/console.log](sprints/20261212/p1-v5-probe/console.log) · [p1-v5-probe/swipes.log](sprints/20261212/p1-v5-probe/swipes.log) · [p1-v5-probe/tap.txt](sprints/20261212/p1-v5-probe/tap.txt) · [p1-v4-touch-stress/settings_tap.png](sprints/20261212/p1-v4-touch-stress/settings_tap.png) · [p1-v4-touch-stress/console.log](sprints/20261212/p1-v4-touch-stress/console.log) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-AUDIO-V3 · 核验 T970Audio ABI 4 音频插件、八扬声器与麦克风

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为scripts/wsl/patches/elish-audio-hal.patch、sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch、.local/t970-hal-out/stage/T970Audio.driver。
- 输出为p1-all-v7-debug-hil.img (SHA-256: bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133)、[c3-audio-mic] verified capture periods; input ready、[c3-audio-stream] stream[3]=810 stream[4]=806 out_late=0 peak=4244/4244、[c3-adsp] PAS 1 ... glink channel=apr_audio_svc up=1, APR ready=1、8x CS35L41 DEVID=0x35a40 configured=1, CoreAudio host clock rc=0x0, TERT_TDM bclk=12288000、wifi-ajfix-p1-all-v7.patch (SHA-256: 96f61231e51e7fa48821501b52530d8eea3133ccdb9730d710f41c9d2f69ebfa)。
- 完成条件为串口打印 CoreAudio host clock rc=0x0 value=0x124f800；播放音乐时 stream[3]/[4] 同步增长、out_late=0、peak>0；麦克风 60s 录音有效。
- 范围：必需。验收报告：`sprints/PROGRESS_LOG.md`。
- 文件与证据见 [/AGENTS.md](AGENTS.md) · [p1-v4-probe/klog_audio.txt](sprints/20261212/p1-v4-probe/klog_audio.txt) · [p1-v5-probe/klog_audio.txt](sprints/20261212/p1-v5-probe/klog_audio.txt) · [p1-v6-probe/console.log](sprints/20261212/p1-v6-probe/console.log) · [p1-v6-probe/klog_audio.txt](sprints/20261212/p1-v6-probe/klog_audio.txt) · [p1-v7-probe/console.log](sprints/20261212/p1-v7-probe/console.log) · [p1-v7-probe/klog_audio.txt](sprints/20261212/p1-v7-probe/klog_audio.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-APP-INSTALL · 验收 USB0 配对与自有签名 IPA 通用安装卸载

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为lockdownd 服务与签名测试 IPA。
- 输出为.local/dag-bangdream/elish_install_tcp.py (SHA-256: f23e593325d58385b1bca99a115447eb1d2e135a70e68c2fba2575954b69aab5)、bangdream-bundle.tar.gz (125,962,860 B, 580 files / 28 dirs / 507,840,259 B), open-app com.bilibili.star PID 255、survived reboot into p1-v3-probe, clean rm-rf + ls-rebuild-apps uninstall (has_bilibili=False)。
- 完成条件为无需修改系统镜像即可通过 USB0 安装自有签名 IPA，启动正常、重启后读回测试标记并可完整卸载。
- 范围：必需。验收报告：`sprints/PROGRESS_LOG.md`。
- 文件与证据见 [subsystems/usb.md](docs/subsystems/usb.md) · [p1-app-install/console.log](sprints/20261212/p1-app-install/console.log) · [p1-app-install/install_tcp_fallback.log](sprints/20261212/p1-app-install/install_tcp_fallback.log) · [p1-app-install/after_install.png](sprints/20261212/p1-app-install/after_install.png) · [p1-v3-probe/ps_bangdream.txt](sprints/20261212/p1-v3-probe/ps_bangdream.txt) · [p1-v3-probe/bangdream_launch.png](sprints/20261212/p1-v3-probe/bangdream_launch.png) · [p1-v3-probe/ls_apps_after_uninstall.txt](sprints/20261212/p1-v3-probe/ls_apps_after_uninstall.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P1-SLEEP-ALS · 验收休眠唤醒与自动亮度传感器闭环

- 状态 `done`，依赖 `P1-WIFI-AUTOJOIN`、`P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 输入为休眠/合盖唤醒测试序列与 KTZ8866 背光读回脚本。
- 输出为p1-all-v5-debug-hil.img (6fd10a1f...), 5x key power 100 sleep/wake cycles recovered pong pid=58 & en0 192.168.1.92 (uptime_ms=152865->174606)、ElishAmbientLight (registry_id=0x10000019c), [c3-backlight] KTZ8866 id=0x21 ... brightness=1010/1110 verified。
- 完成条件为电源键与开合盖 5 次唤醒后 Wi-Fi/触控/音频/USB 全部恢复；遮挡光感后 KTZ8866 亮度寄存器自动调节。
- 范围：必需。验收报告：`sprints/PROGRESS_LOG.md`。
- 文件与证据见 [designs/SLEEP_POWER_LID_AUDIT.md](notes/designs/SLEEP_POWER_LID_AUDIT.md) · [p1-v5-probe/sleep_5x.txt](sprints/20261212/p1-v5-probe/sleep_5x.txt) · [p1-v5-probe/als.txt](sprints/20261212/p1-v5-probe/als.txt) · [p1-v5-probe/console.log](sprints/20261212/p1-v5-probe/console.log) · [p1-v5-probe/klog_after_sleep.txt](sprints/20261212/p1-v5-probe/klog_after_sleep.txt) · [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)。

### P2-DISPLAY-120HZ · 全局切换 vsync=120 并实测 120Hz 面板帧节奏

- 状态 `pending`，依赖 `P1-TOUCH-120HZ`、`PACK`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为全仓 5 份 board.toml 配置与 120Hz 面板时序。
- 输出为全新采集的 [c3-window] 120Hz 帧间隔统计 JSON。
- 完成条件为全仓 board.toml 均设为 vsync=120；真机实测滑动与动画 mean_us ≤ 8500 (≥117.6FPS)、on_time ≥ 95%、missed ≤ 0.15%。
- 范围：必需。验收报告：`sprints/<日期>/p2-display-120hz/REPORT.md`。
- 文件与证据见 [subsystems/display.md](docs/subsystems/display.md) · [p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md) · [elish-performance/REPORT.md](sprints/20261214/elish-performance/REPORT.md)。

### P2-ZEROCOPY-SCANOUT · 打通 Metal/Turnip 到 DPU 的直接扫描输出零拷贝

- 状态 `pending`，依赖 `P2-DISPLAY-120HZ`、`SURFACE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为DPU VIG0/VIG1 直接扫描路径与旋转处理。
- 输出为direct scanout 计数、copied=0 证据与横竖屏旋转录像。
- 完成条件为横竖屏连续动画下 direct 计数持续增长、copied=0、GPU/SMMU 零故障、无花屏或撕裂，两个方向各采集300秒。
- 范围：必需。验收报告：`sprints/<日期>/p2-zerocopy-scanout/REPORT.md`。
- 文件与证据见 [subsystems/display.md](docs/subsystems/display.md) · [p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md) · [elish-performance/REPORT.md](sprints/20261214/elish-performance/REPORT.md)。

### P2-VIDEO-HWDEC · 打通 VideoToolbox 硬件视频解码 (AVC/HEVC)

- 状态 `pending`，依赖 `P1-APP-INSTALL`、`P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为常驻 AppleD5500 服务与 VideoToolbox 测试客户端。
- 输出为AVC/HEVC 硬解首帧、变分辨率与软硬解 CPU 对比。
- 完成条件为VideoToolbox 报告硬件解码激活，1080p/4K AVC 与 HEVC 正常渲染播放且 CPU 占用较软解降低 ≥ 50%。
- 范围：必需。验收报告：`sprints/<日期>/p2-video-hwdec/REPORT.md`。
- 文件与证据见 [designs/VENUS_HWDEC_BLUEPRINT.md](notes/designs/VENUS_HWDEC_BLUEPRINT.md) · [p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)。

### REL-BANGDREAM-120 · 游戏里程碑：邦多利实机游玩120 FPS

- 状态 `blocked`，依赖 `P1-SLEEP-ALS`、`P2-ZEROCOPY-SCANOUT`、`P2-VIDEO-HWDEC`、`RHYTHM`、`AUDIT`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为合入全部子系统修复的候选镜像与音游测试套件。
- 输出为邦多利 120FPS 录像与帧统计、30 分钟组合压测报告。
- 完成条件为邦多利连续运行 300s 帧率 ≥116FPS (mean_us ≤ 8600, p99 ≤ 12000) 且进入账号登录界面；三款音游十指触控+BGM 零断音；30 分钟混合负载零崩溃；登录后实际谱面按VALID-FRAME统计，标题、维护页面和全局刷新计数不得代替游玩帧。
- 范围：必需。验收报告：`sprints/<日期>/rel-bangdream-120/REPORT.md`。
- 阻断原因为【性能及前置验收】10.1.3 build 32 已进入账号登录界面，标题文字可读。四次连续 300 秒的应用帧率为 78.779、79.739、79.225、77.278 FPS，平均间隔 12.541 至 12.940 毫秒，P99 为 19.565 至 20.522 毫秒。仍需达到帧率与帧间隔指标，完成前置节点、实际谱面有效帧、三款音游及连续 30 分钟混合负载验收。
- 文件与证据见 [/AGENTS.md](AGENTS.md) · [elish-performance/REPORT.md](sprints/20261214/elish-performance/REPORT.md) · [elish-performance/evidence.json](sprints/20261214/elish-performance/evidence.json) · [elish-performance/login-300s.json](sprints/20261214/elish-performance/login-300s.json) · [elish-performance/composition.json](sprints/20261214/elish-performance/composition.json) · [rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md) · [bd11-01/results.json](sprints/20261212/rel-bangdream-120/bd11-01/results.json) · [bd11-02/results.json](sprints/20261212/rel-bangdream-120/bd11-02/results.json) · [bd11-02/launch.mp4](sprints/20261212/rel-bangdream-120/bd11-02/launch.mp4) · [bd11-02/timing.json](sprints/20261212/rel-bangdream-120/bd11-02/timing.json) · [bd12-control/telemetry.log](sprints/20261212/rel-bangdream-120/bd12-control/telemetry.log) · [bd12-direct/results.json](sprints/20261212/rel-bangdream-120/bd12-direct/results.json) · [bd13-direct/results.json](sprints/20261212/rel-bangdream-120/bd13-direct/results.json) · [bd13-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd13-direct/launch.mp4) · [unity/pid-262.log](sprints/20261212/rel-bangdream-120/unity/pid-262.log) · [prior/status.log](sprints/20261212/rel-bangdream-120/prior/status.log) · [prior/tier2-bd13.json](sprints/20261212/rel-bangdream-120/prior/tier2-bd13.json) · [prior/tier2-main.json](sprints/20261212/rel-bangdream-120/prior/tier2-main.json) · [prior/p2-v11-invariants.json](sprints/20261212/rel-bangdream-120/prior/p2-v11-invariants.json) · [bd14/status.log](sprints/20261212/rel-bangdream-120/bd14/status.log) · [bd14/stage1-summary.json](sprints/20261212/rel-bangdream-120/bd14/stage1-summary.json) · [bd14/bd14-invariants.json](sprints/20261212/rel-bangdream-120/bd14/bd14-invariants.json) · [bd14/tier2-clean.json](sprints/20261212/rel-bangdream-120/bd14/tier2-clean.json) · [recovery/status.log](sprints/20261212/rel-bangdream-120/bd14/recovery/status.log) · [recovery/gates.log](sprints/20261212/rel-bangdream-120/bd14/recovery/gates.log) · [recovery/sources.sha256](sprints/20261212/rel-bangdream-120/bd14/recovery/sources.sha256) · [recovery/bd14.xnu.json](sprints/20261212/rel-bangdream-120/bd14/recovery/bd14.xnu.json) · [bd16/inputs.json](sprints/20261212/rel-bangdream-120/bd16/inputs.json) · [bd16/bd15-inputs.json](sprints/20261212/rel-bangdream-120/bd16/bd15-inputs.json) · [bd16/bd16-invariants.json](sprints/20261212/rel-bangdream-120/bd16/bd16-invariants.json) · [bd16/bd16.source.sha256](sprints/20261212/rel-bangdream-120/bd16/bd16.source.sha256) · [bd16/bd16.xnu.json](sprints/20261212/rel-bangdream-120/bd16/bd16.xnu.json) · [bd16/network.json](sprints/20261212/rel-bangdream-120/bd16/network.json) · [unity/timeline.json](sprints/20261212/rel-bangdream-120/unity/timeline.json) · [bd16/status.log](sprints/20261212/rel-bangdream-120/bd16/status.log) · [bd17/inputs.json](sprints/20261212/rel-bangdream-120/bd17/inputs.json) · [bd17/bd17-invariants.json](sprints/20261212/rel-bangdream-120/bd17/bd17-invariants.json) · [bd17/timeline-audio.json](sprints/20261212/rel-bangdream-120/bd17/timeline-audio.json) · [bd17/hal-mapping.log](sprints/20261212/rel-bangdream-120/bd17/hal-mapping.log) · [bd17/comparison.json](sprints/20261212/rel-bangdream-120/bd17/comparison.json) · [bd17-direct/telemetry.log](sprints/20261212/rel-bangdream-120/bd17-direct/telemetry.log) · [bd17-repeat/telemetry.log](sprints/20261212/rel-bangdream-120/bd17-repeat/telemetry.log) · [bd18-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd18-direct/inputs.json) · [bd18-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd18-direct/timeline.json) · [bd18-direct/results.json](sprints/20261212/rel-bangdream-120/bd18-direct/results.json) · [bd18-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd18-direct/launch.mp4) · [bd19-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd19-direct/inputs.json) · [bd19-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd19-direct/timeline.json) · [bd19-direct/results.json](sprints/20261212/rel-bangdream-120/bd19-direct/results.json) · [bd19-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd19-direct/launch.mp4) · [bd20-direct/game.log](sprints/20261212/rel-bangdream-120/bd20-direct/game.log) · [bd21-direct/telemetry.log](sprints/20261212/rel-bangdream-120/bd21-direct/telemetry.log) · [bd21-repeat/telemetry.log](sprints/20261212/rel-bangdream-120/bd21-repeat/telemetry.log) · [bd22-direct/passes.json](sprints/20261212/rel-bangdream-120/bd22-direct/passes.json) · [bd22-direct/gpu.json](sprints/20261212/rel-bangdream-120/bd22-direct/gpu.json) · [bd23-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd23-direct/inputs.json) · [bd23-direct/results.json](sprints/20261212/rel-bangdream-120/bd23-direct/results.json) · [bd23-direct/passes.json](sprints/20261212/rel-bangdream-120/bd23-direct/passes.json) · [bd23-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd23-direct/timeline.json) · [bd23-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd23-direct/launch.mp4) · [bd23-direct/title-land.png](sprints/20261212/rel-bangdream-120/bd23-direct/title-land.png) · [bd23-direct/maintenance-land.png](sprints/20261212/rel-bangdream-120/bd23-direct/maintenance-land.png) · [bd24-direct/boot.log](sprints/20261212/rel-bangdream-120/bd24-direct/boot.log) · [bd24-repeat/inputs.json](sprints/20261212/rel-bangdream-120/bd24-repeat/inputs.json) · [bd24-repeat/title-land.png](sprints/20261212/rel-bangdream-120/bd24-repeat/title-land.png) · [bd24-repeat/maintenance-land.png](sprints/20261212/rel-bangdream-120/bd24-repeat/maintenance-land.png) · [bd24-repeat/timeline.json](sprints/20261212/rel-bangdream-120/bd24-repeat/timeline.json) · [bd24-repeat/launch.mp4](sprints/20261212/rel-bangdream-120/bd24-repeat/launch.mp4) · [bd24-repeat/results.json](sprints/20261212/rel-bangdream-120/bd24-repeat/results.json) · [bd24-repeat/timing.json](sprints/20261212/rel-bangdream-120/bd24-repeat/timing.json) · [bd24-repeat/gpu.json](sprints/20261212/rel-bangdream-120/bd24-repeat/gpu.json)。

### CACHE · 增量构建缓存失效与复用

- 状态 `pending`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 输入为源码头文件、配置、固件及工具链指纹。
- 输出为增量构建缓存实测记录与指标判定。
- 完成条件为4类变更逐项验证失效，未变输入连续2次命中，产物段摘要与隔离重建差异0，保护目录删除0，缓存归属不明或依赖异常时停止构建，磁盘预留检查通过率100%。
- 范围：必需。验收报告：`sprints/<日期>/cache/REPORT.md`。

### PACK · 镜像配方复现

- 状态 `pending`，依赖 `CACHE`。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 输入为21H461清单与打包日志。
- 输出为镜像配方复现实测记录与指标判定。
- 完成条件为同一提交构建2次，解包文件权限及内容差异0，过期依赖0。
- 范围：必需。验收报告：`sprints/<日期>/pack/REPORT.md`。

### BOOT · 临时启动可靠性

- 状态 `pending`，依赖 `PACK`、`P0-WATCHDOG-AMFI`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为debug-hil镜像。
- 输出为临时启动可靠性实测记录与指标判定。
- 完成条件为20次启动全部进入桌面且自动返回fastboot，桌面耗时P95≤90秒。
- 范围：必需。验收报告：`sprints/<日期>/boot/REPORT.md`。

### INVENTORY · 硬件清单

- 状态 `pending`，依赖 `BOOT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为板号及系统枚举。
- 输出为硬件清单实测记录与指标判定。
- 完成条件为处理器、内存、UFS、面板、电池、无线、相机、传感器8类逐项核实，未知型号标明来源，能力误报0。
- 范围：必需。验收报告：`sprints/<日期>/inventory/REPORT.md`。

### RECOVERY · 救援入口

- 状态 `pending`，依赖 `BOOT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为受控启动失败记录。
- 输出为救援入口实测记录与指标判定。
- 完成条件为早期启动、用户空间各3次失败均在看门狗期限内恢复fastboot。
- 范围：必需。验收报告：`sprints/<日期>/recovery/REPORT.md`。

### UFS · 存储完整性

- 状态 `pending`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为临时数据卷。
- 输出为存储完整性实测记录与指标判定。
- 完成条件为4KiB随机及1MiB顺序各写读2GiB，摘要错误0。
- 范围：必需。验收报告：`sprints/<日期>/ufs/REPORT.md`。

### SYNC · 同步写入耐久性

- 状态 `pending`，依赖 `UFS`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为测试数据库。
- 输出为同步写入耐久性实测记录与指标判定。
- 完成条件为1000笔事务分10批重启，已确认记录丢失0。
- 范围：必需。验收报告：`sprints/<日期>/sync/REPORT.md`。

### SPACE · 空间不足处理

- 状态 `pending`，依赖 `UFS`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为限额测试卷。
- 输出为空间不足处理实测记录与指标判定。
- 完成条件为连续3次达到配额并释放，原文件损坏0，恢复写入≤5秒。
- 范围：必需。验收报告：`sprints/<日期>/space/REPORT.md`。

### FS · 文件系统恢复

- 状态 `pending`，依赖 `SYNC`、`SPACE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为非正常终止的测试卷。
- 输出为文件系统恢复实测记录与指标判定。
- 完成条件为10次重新挂载检查错误0，恢复≤60秒。
- 范围：必需。验收报告：`sprints/<日期>/fs/REPORT.md`。

### RAM · 内存映射

- 状态 `pending`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为物理保留区清单。
- 输出为内存映射实测记录与指标判定。
- 完成条件为8轮匿名内存及共享页校验，别名错误和保留区重叠0。
- 范围：必需。验收报告：`sprints/<日期>/ram/REPORT.md`。

### PRESSURE · Jetsam优先级

- 状态 `pending`，依赖 `RAM`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为前后台内存负载。
- 输出为Jetsam优先级实测记录与指标判定。
- 完成条件为20轮压力下前台编辑器退出0，后台释放后可用内存恢复至基线90%以上。
- 范围：必需。验收报告：`sprints/<日期>/pressure/REPORT.md`。

### LEAK · 内存回收

- 状态 `pending`，依赖 `PRESSURE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为应用启动退出序列。
- 输出为内存回收实测记录与指标判定。
- 完成条件为预热10次后循环200次，不可回收增量≤64MiB。
- 范围：必需。验收报告：`sprints/<日期>/leak/REPORT.md`。

### CPU · 多核调度

- 状态 `blocked`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为核心拓扑和线程轨迹。
- 输出为多核调度实测记录与指标判定。
- 完成条件为8核均执行负载，30分钟交互线程就绪延迟P99≤5ms。
- 范围：必需。验收报告：`sprints/<日期>/cpu/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### CLOCK · 单调时钟

- 状态 `blocked`，依赖 `CPU`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为外部计时器。
- 输出为单调时钟实测记录与指标判定。
- 完成条件为2小时漂移≤200ms，时间倒退0。
- 范围：必需。验收报告：`sprints/<日期>/clock/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### IRQ · 中断响应

- 状态 `blocked`，依赖 `CPU`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为并发触控及存储负载。
- 输出为中断响应实测记录与指标判定。
- 完成条件为30分钟中断丢失0，服务延迟P99≤2ms。
- 范围：必需。验收报告：`sprints/<日期>/irq/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### GAUGE · 电量计

- 状态 `pending`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为校准电流表。
- 输出为电量计实测记录与指标判定。
- 完成条件为20至90%区间每10个百分点采样，电量误差≤5个百分点。
- 范围：必需。验收报告：`sprints/<日期>/gauge/REPORT.md`。

### TEMP · 温度传感器

- 状态 `blocked`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为表面探头和板级阈值。
- 输出为温度传感器实测记录与指标判定。
- 完成条件为3档负载各15分钟，表面测点偏差≤3摄氏度，传感器缺读0。
- 范围：必需。验收报告：`sprints/<日期>/temp/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### THERMAL · 热控降频

- 状态 `blocked`，依赖 `TEMP`、`CPU`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为板级安全限值。
- 输出为热控降频实测记录与指标判定。
- 完成条件为3轮升温降温均按阈值调频，超限0，冷却后性能恢复≥90%。
- 范围：必需。验收报告：`sprints/<日期>/thermal/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### CHARGE · 充电协商

- 状态 `pending`，依赖 `GAUGE`、`THERMAL`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为合规电源与功率计。
- 输出为充电协商实测记录与指标判定。
- 完成条件为10次插拔均正确识别，20%至80%充电≤120分钟，越限0。
- 范围：必需。验收报告：`sprints/<日期>/charge/REPORT.md`。

### LOW · 低电量保护

- 状态 `pending`，依赖 `GAUGE`、`SYNC`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为测试文档与电量日志。
- 输出为低电量保护实测记录与指标判定。
- 完成条件为2次低电告警均先于受控关机，充电恢复后文档丢失0。
- 范围：必需。验收报告：`sprints/<日期>/low/REPORT.md`。

### WAKE · 睡眠恢复

- 状态 `pending`，依赖 `P1-SLEEP-ALS`、`CLOCK`、`IRQ`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为电源键和唤醒轨迹。
- 输出为睡眠恢复实测记录与指标判定。
- 完成条件为100次循环全部成功，亮屏延迟P95≤1秒。
- 范围：必需。验收报告：`sprints/<日期>/wake/REPORT.md`。

### IDLE · 待机功耗

- 状态 `blocked`，依赖 `WAKE`、`GAUGE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为联网锁屏样机。
- 输出为待机功耗实测记录与指标判定。
- 完成条件为8小时耗电≤5个百分点，异常唤醒≤2次。
- 范围：必需。验收报告：`sprints/<日期>/idle/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### LIGHT · 自动亮度曲线

- 状态 `pending`，依赖 `P1-SLEEP-ALS`、`TEMP`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为照度计及灰阶图。
- 输出为自动亮度曲线实测记录与指标判定。
- 完成条件为5档照度往返3轮亮度单调，稳定时间≤3秒。
- 范围：必需。验收报告：`sprints/<日期>/light/REPORT.md`。

### COLOR · 面板色彩

- 状态 `pending`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为sRGB色卡和校色仪。
- 输出为面板色彩实测记录与指标判定。
- 完成条件为24色平均DeltaE2000≤3，灰阶倒置0。
- 范围：必需。验收报告：`sprints/<日期>/color/REPORT.md`。

### MODE · 刷新率切换

- 状态 `pending`，依赖 `P2-DISPLAY-120HZ`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为60和120Hz动画。
- 输出为刷新率切换实测记录与指标判定。
- 完成条件为50次切换实测偏差≤1Hz，空白持续≤2帧。
- 范围：必需。验收报告：`sprints/<日期>/mode/REPORT.md`。

### TOUCH · 触控延迟

- 状态 `pending`，依赖 `P1-TOUCH-120HZ`、`IRQ`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为高速摄影与触点记录。
- 输出为触控延迟实测记录与指标判定。
- 完成条件为200次点击到亮屏变化P95≤50ms，遗漏0。
- 范围：必需。验收报告：`sprints/<日期>/touch/REPORT.md`。

### BUTTON · 实体按键

- 状态 `pending`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为电源和音量键。
- 输出为实体按键实测记录与指标判定。
- 完成条件为各100次短按及10次长按，重复与遗漏0。
- 范围：必需。验收报告：`sprints/<日期>/button/REPORT.md`。

### IMU · 加速度计

- 状态 `pending`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为六面静止样本。
- 输出为加速度计实测记录与指标判定。
- 完成条件为各60秒重力误差≤0.05g。
- 范围：必需。验收报告：`sprints/<日期>/imu/REPORT.md`。

### GYRO · 陀螺仪

- 状态 `pending`，依赖 `IMU`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为标准旋转台。
- 输出为陀螺仪实测记录与指标判定。
- 完成条件为3轴各旋转90度10次，积分误差≤3度。
- 范围：必需。验收报告：`sprints/<日期>/gyro/REPORT.md`。

### ROTATE · 四向旋转

- 状态 `pending`，依赖 `IMU`、`MODE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为方向锁定及解锁场景。
- 输出为四向旋转实测记录与指标判定。
- 完成条件为四方向各20次坐标错位0，稳定≤500ms。
- 范围：必需。验收报告：`sprints/<日期>/rotate/REPORT.md`。

### HALL · 磁吸保护盖

- 状态 `blocked`，依赖 `WAKE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为开合事件。
- 输出为磁吸保护盖实测记录与指标判定。
- 完成条件为50轮开合误唤醒0，闭合熄屏≤1秒。
- 范围：可选。验收报告：`sprints/<日期>/hall/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记开合事件与明确启用决定后方可排期。

### POGO · 触点键盘

- 状态 `blocked`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为配套键盘。
- 输出为触点键盘实测记录与指标判定。
- 完成条件为30次热插拔均识别，1000键丢失0。
- 范围：可选。验收报告：`sprints/<日期>/pogo/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记配套键盘与明确启用决定后方可排期。

### PEN · 配套触笔

- 状态 `blocked`，依赖 `TOUCH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为原厂笔与绘图板。
- 输出为配套触笔实测记录与指标判定。
- 完成条件为100笔轨迹中断0，实测压力等级≥64。
- 范围：可选。验收报告：`sprints/<日期>/pen/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记原厂笔与绘图板与明确启用决定后方可排期。

### PALM · 手掌防误触

- 状态 `blocked`，依赖 `PEN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为书写录像。
- 输出为手掌防误触实测记录与指标判定。
- 完成条件为30分钟同时落掌误触≤1次，漏笔0。
- 范围：可选。验收报告：`sprints/<日期>/palm/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记书写录像与明确启用决定后方可排期。

### GPU · GPU地址空间

- 状态 `pending`，依赖 `RAM`、`P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为两个独立渲染进程。
- 输出为GPU地址空间实测记录与指标判定。
- 完成条件为10000次映射释放，跨进程污染及SMMU故障0。
- 范围：必需。验收报告：`sprints/<日期>/gpu/REPORT.md`。

### FENCE · 多队列同步

- 状态 `pending`，依赖 `GPU`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为Metal并发提交轨迹。
- 输出为多队列同步实测记录与指标判定。
- 完成条件为10000次依赖提交，乱序和超时0。
- 范围：必需。验收报告：`sprints/<日期>/fence/REPORT.md`。

### SHADER · 着色器计算

- 状态 `pending`，依赖 `GPU`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为参考数值向量。
- 输出为着色器计算实测记录与指标判定。
- 完成条件为100组整数精确一致，浮点绝对误差≤0.001。
- 范围：必需。验收报告：`sprints/<日期>/shader/REPORT.md`。

### TEX · 纹理采样

- 状态 `pending`，依赖 `SHADER`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为ASTC及RGBA参考图。
- 输出为纹理采样实测记录与指标判定。
- 完成条件为4种缩放各20张，SSIM≥0.99。
- 范围：必需。验收报告：`sprints/<日期>/tex/REPORT.md`。

### BLEND · 透明混合

- 状态 `pending`，依赖 `SHADER`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为预乘透明度参考图。
- 输出为透明混合实测记录与指标判定。
- 完成条件为16档透明度各通道最大误差≤2个灰阶。
- 范围：必需。验收报告：`sprints/<日期>/blend/REPORT.md`。

### DEPTH · 深度模板

- 状态 `pending`，依赖 `SHADER`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为遮挡参考场景。
- 输出为深度模板实测记录与指标判定。
- 完成条件为32组深度和模板组合错误像素≤0.1%。
- 范围：必需。验收报告：`sprints/<日期>/depth/REPORT.md`。

### MSAA · 多重采样解析

- 状态 `pending`，依赖 `DEPTH`、`FENCE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为4倍采样边缘图。
- 输出为多重采样解析实测记录与指标判定。
- 完成条件为50帧解析结果SSIM≥0.99，未解析区域0。
- 范围：必需。验收报告：`sprints/<日期>/msaa/REPORT.md`。

### SURFACE · IOSurface共享

- 状态 `pending`，依赖 `FENCE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为CPU与GPU交替写入图样。
- 输出为IOSurface共享实测记录与指标判定。
- 完成条件为1000次双向传递摘要错误0。
- 范围：必需。验收报告：`sprints/<日期>/surface/REPORT.md`。

### COMPOSE · CoreAnimation合成

- 状态 `pending`，依赖 `SURFACE`、`BLEND`、`TEX`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为遮罩、模糊、裁剪参考图。
- 输出为CoreAnimation合成实测记录与指标判定。
- 完成条件为3类各50帧SSIM≥0.98，残留图层0。
- 范围：必需。验收报告：`sprints/<日期>/compose/REPORT.md`。

### GLYPH · 字体图集

- 状态 `pending`，依赖 `COMPOSE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为中日英及数字样本。
- 输出为字体图集实测记录与指标判定。
- 完成条件为500个字形缺字和色块0，轮廓匹配率≥99%。
- 范围：必需。验收报告：`sprints/<日期>/glyph/REPORT.md`。

### PACING · 合成帧节奏

- 状态 `pending`，依赖 `COMPOSE`、`P2-ZEROCOPY-SCANOUT`、`ROTATE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为横竖屏滚动录像。
- 输出为合成帧节奏实测记录与指标判定。
- 完成条件为各300秒有效显示间隔P99≤12ms，重复帧≤1%。
- 范围：必需。验收报告：`sprints/<日期>/pacing/REPORT.md`。

### GPU-RESET · GPU进程恢复

- 状态 `pending`，依赖 `FENCE`、`RECOVERY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为渲染客户端异常退出记录。
- 输出为GPU进程恢复实测记录与指标判定。
- 完成条件为20次退出后桌面响应≤2秒，整机重启0。
- 范围：必需。验收报告：`sprints/<日期>/gpu-reset/REPORT.md`。

### UNITY-DATA · Unity主数据核验

- 状态 `pending`，依赖 `P1-APP-INSTALL`、`UFS`、`P1-WIFI-AUTOJOIN`、`CLIENT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为原IPA、设备Data目录和下载清单。
- 输出为Unity主数据核验实测记录与指标判定。
- 完成条件为9.4.3的71份文件逐项比对，目标版本全量核验，3次启动主数据加载错误0。
- 范围：必需。验收报告：`sprints/<日期>/unity-data/REPORT.md`。
- 文件与证据见 [prior/data.json](sprints/20261212/rel-bangdream-120/prior/data.json) · [unity/pid-406.log](sprints/20261212/rel-bangdream-120/unity/pid-406.log) · [rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)。

### UNITY-BLACK · Unity黑屏定位

- 状态 `pending`，依赖 `COMPOSE`、`MSAA`、`GLYPH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为启动分镜与drawable提交时间线。
- 输出为Unity黑屏定位实测记录与指标判定。
- 完成条件为开关诊断读回各5次，逐帧关联提交和扫描输出，非设计黑屏超过2帧次数0。
- 范围：必需。验收报告：`sprints/<日期>/unity-black/REPORT.md`。
- 文件与证据见 [rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)。

### VALID-FRAME · 有效帧计量

- 状态 `pending`，依赖 `UNITY-BLACK`、`PACING`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为高速录像与展示完成序列。
- 输出为有效帧计量实测记录与指标判定。
- 完成条件为连续300秒按前台内容变化去除重复、纯黑和遮挡，计数与录像偏差≤1%，窗口截断0。
- 范围：必需。验收报告：`sprints/<日期>/valid-frame/REPORT.md`。
- 文件与证据见 [bd24-repeat/results.json](sprints/20261212/rel-bangdream-120/bd24-repeat/results.json)。

### CLIENT · 邦多利客户端准入

- 状态 `done`，依赖 `P1-APP-INSTALL`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为合法安装包和服务公告。
- 输出为邦多利客户端准入实测记录与指标判定。
- 完成条件为3次启动均通过版本检查，HTTP426及维护拦截0。
- 范围：必需。验收报告：`sprints/20261214/client/REPORT.md`。
- 文件与证据见 [client/REPORT.md](sprints/20261214/client/REPORT.md) · [client/launches.json](sprints/20261214/client/launches.json) · [client/launches.png](sprints/20261214/client/launches.png) · [client/verify.py](sprints/20261214/client/verify.py) · [rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)。

### LOGIN · 邦多利登录

- 状态 `blocked`，依赖 `CLIENT`、`UNITY-DATA`、`GLYPH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为可用测试账号。
- 输出为邦多利登录实测记录与指标判定。
- 完成条件为3次登录均进入选曲页面，文案缺失0。
- 范围：必需。验收报告：`sprints/<日期>/login/REPORT.md`。
- 阻断原因为【外部服务或授权】需要授权游戏账号与可用登录服务。

### SPEAKER · 八扬声器路由

- 状态 `pending`，依赖 `P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为分通道扫频。
- 输出为八扬声器路由实测记录与指标判定。
- 完成条件为8个单元各3轮响应正确，左右串音低于负30dB。
- 范围：必需。验收报告：`sprints/<日期>/speaker/REPORT.md`。

### MIC · 麦克风采集

- 状态 `blocked`，依赖 `P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为标准语音源。
- 输出为麦克风采集实测记录与指标判定。
- 完成条件为48kHz录制30分钟缺样0，信噪比≥40dB。
- 范围：必需。验收报告：`sprints/<日期>/mic/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### MIX · 音频会话切换

- 状态 `pending`，依赖 `SPEAKER`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为音乐与提示音。
- 输出为音频会话切换实测记录与指标判定。
- 完成条件为50次打断后1秒内恢复，爆音0。
- 范围：必需。验收报告：`sprints/<日期>/mix/REPORT.md`。

### LATENCY · 音游反馈延迟

- 状态 `pending`，依赖 `MIX`、`TOUCH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为触点和音频同步采集。
- 输出为音游反馈延迟实测记录与指标判定。
- 完成条件为200次触发到出声P95≤45ms。
- 范围：必需。验收报告：`sprints/<日期>/latency/REPORT.md`。

### VIDEO · 音画同步

- 状态 `blocked`，依赖 `P2-VIDEO-HWDEC`、`MIX`、`CLOCK`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为带时间码的4K影片。
- 输出为音画同步实测记录与指标判定。
- 完成条件为60分钟音画差P95≤50ms，丢帧率≤0.5%。
- 范围：必需。验收报告：`sprints/<日期>/video/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### SEEK · 播放定位

- 状态 `pending`，依赖 `VIDEO`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为变分辨率片源。
- 输出为播放定位实测记录与指标判定。
- 完成条件为50次随机跳转首帧P95≤1秒，解码失败0。
- 范围：必需。验收报告：`sprints/<日期>/seek/REPORT.md`。

### ENCODE · 视频编码

- 状态 `pending`，依赖 `SURFACE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为动态色条。
- 输出为视频编码实测记录与指标判定。
- 完成条件为1080p30连续10分钟回解成功率100%，PSNR≥35dB。
- 范围：必需。验收报告：`sprints/<日期>/encode/REPORT.md`。

### FRONT · 前置相机

- 状态 `pending`，依赖 `INVENTORY`、`SURFACE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为人脸色卡。
- 输出为前置相机实测记录与指标判定。
- 完成条件为720p预览10分钟平均≥29FPS，倒置0。
- 范围：必需。验收报告：`sprints/<日期>/front/REPORT.md`。

### REAR · 后置相机

- 状态 `pending`，依赖 `INVENTORY`、`SURFACE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为近远焦标板。
- 输出为后置相机实测记录与指标判定。
- 完成条件为30次对焦成功≥29次，照片方向错误0。
- 范围：必需。验收报告：`sprints/<日期>/rear/REPORT.md`。

### CAPTURE · 相机录制

- 状态 `blocked`，依赖 `REAR`、`FRONT`、`ENCODE`、`MIC`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为前后摄切换脚本。
- 输出为相机录制实测记录与指标判定。
- 完成条件为10次切换均可保存，连续录像15分钟音画差≤80ms。
- 范围：必需。验收报告：`sprints/<日期>/capture/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### PHOTO · 照片图库

- 状态 `pending`，依赖 `CAPTURE`、`FS`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为带方向信息的媒体。
- 输出为照片图库实测记录与指标判定。
- 完成条件为500张导入检索及导出原件摘要错误0。
- 范围：必需。验收报告：`sprints/<日期>/photo/REPORT.md`。

### WLAN · 无线吞吐

- 状态 `blocked`，依赖 `P1-WIFI-AUTOJOIN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为双频接入点。
- 输出为无线吞吐实测记录与指标判定。
- 完成条件为2.4及5GHz各30分钟下行均值分别≥30及150Mbps，断连0。
- 范围：必需。验收报告：`sprints/<日期>/wlan/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### ROAM · 无线漫游

- 状态 `pending`，依赖 `WLAN`、`WAKE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为同名双接入点。
- 输出为无线漫游实测记录与指标判定。
- 完成条件为20次切换及20次唤醒重连P95≤5秒。
- 范围：必需。验收报告：`sprints/<日期>/roam/REPORT.md`。

### IP · 双协议网络

- 状态 `pending`，依赖 `WLAN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为IPv4及IPv6网络。
- 输出为双协议网络实测记录与指标判定。
- 完成条件为各100次DNS与HTTPS请求成功率≥99%。
- 范围：必需。验收报告：`sprints/<日期>/ip/REPORT.md`。

### VPN · 隧道连接

- 状态 `blocked`，依赖 `IP`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为授权VPN配置。
- 输出为隧道连接实测记录与指标判定。
- 完成条件为10次重连路由正确率100%，域名泄漏0。
- 范围：可选。验收报告：`sprints/<日期>/vpn/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记授权VPN配置与明确启用决定后方可排期。

### PORTAL · 访客网络

- 状态 `blocked`，依赖 `IP`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为认证热点。
- 输出为访客网络实测记录与指标判定。
- 完成条件为5次认证均可打开门户并恢复HTTPS。
- 范围：可选。验收报告：`sprints/<日期>/portal/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记认证热点与明确启用决定后方可排期。

### BT · 蓝牙配对

- 状态 `pending`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为耳机和键鼠。
- 输出为蓝牙配对实测记录与指标判定。
- 完成条件为3类各10次配对、解除及重连成功率100%。
- 范围：必需。验收报告：`sprints/<日期>/bt/REPORT.md`。

### A2DP · 蓝牙音乐

- 状态 `blocked`，依赖 `BT`、`MIX`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为立体声耳机。
- 输出为蓝牙音乐实测记录与指标判定。
- 完成条件为连续60分钟中断0，左右声道正确率100%。
- 范围：必需。验收报告：`sprints/<日期>/a2dp/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### HFP · 蓝牙通话

- 状态 `pending`，依赖 `BT`、`MIC`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为耳麦。
- 输出为蓝牙通话实测记录与指标判定。
- 完成条件为20次通话路由切换双向恢复≤2秒。
- 范围：必需。验收报告：`sprints/<日期>/hfp/REPORT.md`。

### COEX · 无线共存

- 状态 `blocked`，依赖 `A2DP`、`WLAN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为5GHz下载和蓝牙播放。
- 输出为无线共存实测记录与指标判定。
- 完成条件为并发30分钟断音0，吞吐保持≥单独运行的75%。
- 范围：必需。验收报告：`sprints/<日期>/coex/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### CALL · 网络视频通话

- 状态 `blocked`，依赖 `HFP`、`FRONT`、`ENCODE`、`IP`、`MIX`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为双端通话录像。
- 输出为网络视频通话实测记录与指标判定。
- 完成条件为30分钟双向音视频单程延迟P95≤350ms，异常结束0。
- 范围：必需。验收报告：`sprints/<日期>/call/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### USB · USB角色切换

- 状态 `pending`，依赖 `P1-APP-INSTALL`、`CHARGE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为Type-C主机及扩展坞。
- 输出为USB角色切换实测记录与指标判定。
- 完成条件为30次主从切换识别≤3秒，供电冲突0。
- 范围：必需。验收报告：`sprints/<日期>/usb/REPORT.md`。

### DISK · 移动存储

- 状态 `pending`，依赖 `USB`、`FS`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为exFAT移动盘。
- 输出为移动存储实测记录与指标判定。
- 完成条件为4GiB文件往返5次摘要一致，安全弹出失败0。
- 范围：必需。验收报告：`sprints/<日期>/disk/REPORT.md`。

### UAC · USB声卡

- 状态 `blocked`，依赖 `USB`、`MIX`、`MIC`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为双向声卡。
- 输出为USB声卡实测记录与指标判定。
- 完成条件为48kHz录放30分钟欠载及溢出0。
- 范围：可选。验收报告：`sprints/<日期>/uac/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记双向声卡与明确启用决定后方可排期。

### HID · 外接键鼠

- 状态 `pending`，依赖 `BT`、`USB`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为有线和蓝牙键鼠。
- 输出为外接键鼠实测记录与指标判定。
- 完成条件为各1000次按键及点击漏报0，滚轮方向正确率100%。
- 范围：必需。验收报告：`sprints/<日期>/hid/REPORT.md`。

### PAD · 游戏手柄

- 状态 `blocked`，依赖 `BT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为标准控制器。
- 输出为游戏手柄实测记录与指标判定。
- 完成条件为200次按钮与摇杆事件遗漏0，回中偏差≤5%。
- 范围：可选。验收报告：`sprints/<日期>/pad/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记标准控制器与明确启用决定后方可排期。

### CAST · 无线投屏

- 状态 `blocked`，依赖 `IP`、`ENCODE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为授权接收端。
- 输出为无线投屏实测记录与指标判定。
- 完成条件为1080p投屏30分钟断开0，延迟P95≤250ms。
- 范围：可选。验收报告：`sprints/<日期>/cast/REPORT.md`。
- 阻断原因为【选配条件】选配项目，登记授权接收端与明确启用决定后方可排期。

### CELL · 蜂窝数据

- 状态 `blocked`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为蜂窝SKU与有效SIM。
- 输出为蜂窝数据实测记录与指标判定。
- 完成条件为3次注册并连续传输30分钟断线0。
- 范围：SKU限制。验收报告：`sprints/<日期>/cell/REPORT.md`。
- 阻断原因为【SKU限制】elish目标未提供蜂窝基带验收条件，仅适用于具有基带的其他SKU。

### BIO · 指纹认证

- 状态 `blocked`，依赖 `INVENTORY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为受支持的安全硬件。
- 输出为指纹认证实测记录与指标判定。
- 完成条件为30次本人解锁成功≥29次，100次非本人尝试接受0。
- 范围：SKU限制。验收报告：`sprints/<日期>/bio/REPORT.md`。
- 阻断原因为【SKU限制】需确认本机安全硬件和受支持的认证接口，未证实前不得声明可用。

### TIME · 系统授时

- 状态 `pending`，依赖 `IP`、`CLOCK`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为可信时间源。
- 输出为系统授时实测记录与指标判定。
- 完成条件为10次冷启动校时后偏差≤2秒，跨时区日历偏移0。
- 范围：必需。验收报告：`sprints/<日期>/time/REPORT.md`。

### SERVICE · 系统服务管理

- 状态 `blocked`，依赖 `BOOT`、`PRESSURE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为launchd服务清单。
- 输出为系统服务管理实测记录与指标判定。
- 完成条件为10次重启必需服务全部存活，30分钟异常重启0。
- 范围：必需。验收报告：`sprints/<日期>/service/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### LOCK · 锁屏保护

- 状态 `pending`，依赖 `SERVICE`、`WAKE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为测试密码和通知。
- 输出为锁屏保护实测记录与指标判定。
- 完成条件为30次锁定后未认证访问受保护页面成功0。
- 范围：必需。验收报告：`sprints/<日期>/lock/REPORT.md`。

### KEY · 钥匙串隔离

- 状态 `pending`，依赖 `LOCK`、`FS`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为两个签名应用。
- 输出为钥匙串隔离实测记录与指标判定。
- 完成条件为20组凭据跨应用读取成功0，重启解锁后原应用恢复100%。
- 范围：必需。验收报告：`sprints/<日期>/key/REPORT.md`。

### CRYPT · 文件数据保护

- 状态 `pending`，依赖 `KEY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为受保护文件集。
- 输出为文件数据保护实测记录与指标判定。
- 完成条件为100份文件锁定不可读，解锁后摘要一致率100%，明文副本0。
- 范围：必需。验收报告：`sprints/<日期>/crypt/REPORT.md`。

### PERM · 隐私授权

- 状态 `pending`，依赖 `SERVICE`、`FRONT`、`MIC`、`PHOTO`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为相机、录音和照片请求。
- 输出为隐私授权实测记录与指标判定。
- 完成条件为3类允许拒绝撤销各10轮，越权访问0。
- 范围：必需。验收报告：`sprints/<日期>/perm/REPORT.md`。

### SANDBOX · 应用容器隔离

- 状态 `pending`，依赖 `P1-APP-INSTALL`、`FS`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为两个独立容器。
- 输出为应用容器隔离实测记录与指标判定。
- 完成条件为100次跨容器访问均拒绝，卸载后私有残留0。
- 范围：必需。验收报告：`sprints/<日期>/sandbox/REPORT.md`。

### TRUST · 生产签名策略

- 状态 `pending`，依赖 `TIME`、`SANDBOX`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为有效、失效及篡改签名。
- 输出为生产签名策略实测记录与指标判定。
- 完成条件为每类10份按策略处理正确率100%，调试例外0。
- 范围：必需。验收报告：`sprints/<日期>/trust/REPORT.md`。

### REDACT · 日志脱敏

- 状态 `pending`，依赖 `KEY`、`PERM`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为含可识别测试标记的诊断记录。
- 输出为日志脱敏实测记录与指标判定。
- 完成条件为3次导出凭据及私人内容明文命中0。
- 范围：必需。验收报告：`sprints/<日期>/redact/REPORT.md`。

### ACCOUNT · 系统账号

- 状态 `blocked`，依赖 `KEY`、`TIME`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为授权Apple账号与可用认证服务。
- 输出为系统账号实测记录与指标判定。
- 完成条件为登录、重启保持和退出3轮，退出后旧会话可用数0。
- 范围：可选。验收报告：`sprints/<日期>/account/REPORT.md`。
- 阻断原因为【外部服务或授权】需要Apple授权与设备认证支持。

### STORE · 商店安装

- 状态 `blocked`，依赖 `ACCOUNT`、`TRUST`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为合法商店授权。
- 输出为商店安装实测记录与指标判定。
- 完成条件为5款应用下载、更新和卸载全部成功。
- 范围：可选。验收报告：`sprints/<日期>/store/REPORT.md`。
- 阻断原因为【外部服务或授权】需要可用商店授权与下载权益。

### PUSH · APNs远程通知

- 状态 `blocked`，依赖 `ACCOUNT`、`ROAM`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为有效推送授权。
- 输出为APNs远程通知实测记录与指标判定。
- 完成条件为100条锁屏推送60秒内到达≥99条，重复0。
- 范围：可选。验收报告：`sprints/<日期>/push/REPORT.md`。
- 阻断原因为【外部服务或授权】需要有效APNs注册凭据与服务端授权。

### CLOUD · 云端同步

- 状态 `blocked`，依赖 `ACCOUNT`、`CRYPT`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为双端测试文档。
- 输出为云端同步实测记录与指标判定。
- 完成条件为100项双向同步，10次冲突原件丢失0。
- 范围：可选。验收报告：`sprints/<日期>/cloud/REPORT.md`。
- 阻断原因为【外部服务或授权】需要可用iCloud权益和第二台授权设备。

### NOTICE · 本地通知

- 状态 `pending`，依赖 `TIME`、`LOCK`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为日历与提醒事项。
- 输出为本地通知实测记录与指标判定。
- 完成条件为50次锁屏定时通知误差≤5秒，隐藏内容泄漏0。
- 范围：必需。验收报告：`sprints/<日期>/notice/REPORT.md`。

### BACKUP · 加密本地备份

- 状态 `pending`，依赖 `CRYPT`、`DISK`、`PHOTO`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为1000项混合数据。
- 输出为加密本地备份实测记录与指标判定。
- 完成条件为全量和增量各2轮，解密校验错误0，错误密码读取0。
- 范围：必需。验收报告：`sprints/<日期>/backup/REPORT.md`。

### RESTORE · 备份恢复

- 状态 `pending`，依赖 `BACKUP`、`RECOVERY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为隔离恢复卷。
- 输出为备份恢复实测记录与指标判定。
- 完成条件为2次恢复文件摘要、权限及应用记录匹配100%，损坏备份拒绝率100%。
- 范围：必需。验收报告：`sprints/<日期>/restore/REPORT.md`。

### AUDIT · 发布检查

- 状态 `pending`，依赖 `PACK`、`TRUST`、`REDACT`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 输入为Stage1配方与候选镜像。
- 输出为发布检查实测记录与指标判定。
- 完成条件为已记录49项逐项复核，所有适用阶段阻断0，未审查变更0，发布候选中调试接口默认开放数0。
- 范围：必需。验收报告：`sprints/<日期>/audit/REPORT.md`。
- 文件与证据见 [rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)。

### INSTALL · 持久启动

- 状态 `blocked`，依赖 `AUDIT`、`RESTORE`、`RECOVERY`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为授权范围与发布镜像。
- 输出为持久启动实测记录与指标判定。
- 完成条件为10次无主机冷启动成功，救援入口验证3次成功，用户数据差异0。
- 范围：必需。验收报告：`sprints/<日期>/install/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### UPGRADE · 系统升级

- 状态 `blocked`，依赖 `INSTALL`、`RESTORE`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为两个已批准的21H461移植构建。
- 输出为系统升级实测记录与指标判定。
- 完成条件为3次升级后版本正确，1000项数据丢失0。
- 范围：必需。验收报告：`sprints/<日期>/upgrade/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### REVERT · 版本回滚

- 状态 `blocked`，依赖 `UPGRADE`、`RECOVERY`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为已批准的前一构建。
- 输出为版本回滚实测记录与指标判定。
- 完成条件为3次恢复旧版均能启动，恢复耗时≤30分钟，数据摘要错误0。
- 范围：必需。验收报告：`sprints/<日期>/revert/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### FAILUPDATE · 更新中断恢复

- 状态 `blocked`，依赖 `REVERT`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为隔离更新卷与已批准的恢复镜像。
- 输出为更新中断恢复实测记录与指标判定。
- 完成条件为预检、暂存、切换3阶段异常均可恢复，已确认写入丢失0。
- 范围：必需。验收报告：`sprints/<日期>/failupdate/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### WEB · Safari兼容

- 状态 `pending`，依赖 `IP`、`COMPOSE`、`TRUST`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为固定网页集合。
- 输出为Safari兼容实测记录与指标判定。
- 完成条件为50页加载及交互成功≥49页，崩溃0。
- 范围：必需。验收报告：`sprints/<日期>/web/REPORT.md`。

### WK · 内嵌网页

- 状态 `pending`，依赖 `WEB`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为WKWebView表单与文件。
- 输出为内嵌网页实测记录与指标判定。
- 完成条件为20轮上传下载和返回状态正确率100%。
- 范围：必需。验收报告：`sprints/<日期>/wk/REPORT.md`。

### FILES · 文件管理

- 状态 `pending`，依赖 `FS`、`DISK`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为目录树与压缩包。
- 输出为文件管理实测记录与指标判定。
- 完成条件为1000项复制、改名、解压及检索差异0。
- 范围：必需。验收报告：`sprints/<日期>/files/REPORT.md`。

### IME · 中文输入

- 状态 `pending`，依赖 `GLYPH`、`TOUCH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为拼音词组和中英混排文本。
- 输出为中文输入实测记录与指标判定。
- 完成条件为200次选词提交丢字0，候选响应P95≤100ms。
- 范围：必需。验收报告：`sprints/<日期>/ime/REPORT.md`。

### SHORTCUT · 快捷键编辑

- 状态 `pending`，依赖 `HID`、`IME`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为文档编辑器。
- 输出为快捷键编辑实测记录与指标判定。
- 完成条件为30种组合键各5次操作正确率100%。
- 范围：必需。验收报告：`sprints/<日期>/shortcut/REPORT.md`。

### CLIP · 跨应用剪贴板

- 状态 `pending`，依赖 `PERM`、`IME`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为文字、图片、链接。
- 输出为跨应用剪贴板实测记录与指标判定。
- 完成条件为各20次授权复制内容一致，拒绝后读取0。
- 范围：必需。验收报告：`sprints/<日期>/clip/REPORT.md`。

### MULTI · 分屏多任务

- 状态 `pending`，依赖 `PRESSURE`、`COMPOSE`、`ROTATE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为两个交互应用。
- 输出为分屏多任务实测记录与指标判定。
- 完成条件为50次分屏缩放和旋转内容错位0，输入焦点错误0。
- 范围：必需。验收报告：`sprints/<日期>/multi/REPORT.md`。

### DRAG · 跨窗口拖放

- 状态 `pending`，依赖 `MULTI`、`FILES`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为文件与图片。
- 输出为跨窗口拖放实测记录与指标判定。
- 完成条件为100次拖放目标摘要一致，取消后残留0。
- 范围：必需。验收报告：`sprints/<日期>/drag/REPORT.md`。

### RESUME · 后台恢复

- 状态 `pending`，依赖 `MULTI`、`WAKE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为6款应用状态记录。
- 输出为后台恢复实测记录与指标判定。
- 完成条件为100轮切换及解锁未保存编辑丢失0，恢复P95≤2秒。
- 范围：必需。验收报告：`sprints/<日期>/resume/REPORT.md`。

### PIP · 画中画

- 状态 `pending`，依赖 `MULTI`、`VIDEO`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为流媒体与文档。
- 输出为画中画实测记录与指标判定。
- 完成条件为30次进入退出播放中断0，窗口越界0。
- 范围：必需。验收报告：`sprints/<日期>/pip/REPORT.md`。

### VOICE · 旁白导航

- 状态 `pending`，依赖 `MIX`、`GLYPH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为设置和文件页面。
- 输出为旁白导航实测记录与指标判定。
- 完成条件为50个控件可朗读且可激活率100%。
- 范围：必需。验收报告：`sprints/<日期>/voice/REPORT.md`。

### ZOOM · 辅助显示

- 状态 `pending`，依赖 `COMPOSE`、`IME`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为大字体和缩放场景。
- 输出为辅助显示实测记录与指标判定。
- 完成条件为3档字号各20页关键按钮遮挡0。
- 范围：必需。验收报告：`sprints/<日期>/zoom/REPORT.md`。

### ACCESS · 全键盘访问

- 状态 `pending`，依赖 `HID`、`VOICE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为登录及编辑流程。
- 输出为全键盘访问实测记录与指标判定。
- 完成条件为10个任务仅使用键盘完成率100%，焦点卡死0。
- 范围：必需。验收报告：`sprints/<日期>/access/REPORT.md`。

### PDF · 教材批注

- 状态 `pending`，依赖 `FILES`、`GLYPH`、`TOUCH`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为500页教材及手写批注。
- 输出为教材批注实测记录与指标判定。
- 完成条件为保存重开100处批注位置误差≤2像素，翻页P95≤300ms。
- 范围：必需。验收报告：`sprints/<日期>/pdf/REPORT.md`。

### LESSON · 在线学习

- 状态 `blocked`，依赖 `PIP`、`PDF`、`NOTICE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为课程视频及笔记。
- 输出为在线学习实测记录与指标判定。
- 完成条件为连续90分钟记录30条笔记，丢失0，播放卡顿≤2次。
- 范围：必需。验收报告：`sprints/<日期>/lesson/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### DOC · 文字办公

- 状态 `pending`，依赖 `SHORTCUT`、`CLIP`、`DRAG`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为20份混排文档。
- 输出为文字办公实测记录与指标判定。
- 完成条件为编辑导出重开缺页与缺字0，图片丢失0。
- 范围：必需。验收报告：`sprints/<日期>/doc/REPORT.md`。

### SHEET · 电子表格

- 状态 `pending`，依赖 `SHORTCUT`、`FILES`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为万行数据与参考计算。
- 输出为电子表格实测记录与指标判定。
- 完成条件为100组公式结果相对误差≤0.000001，重算≤3秒。
- 范围：必需。验收报告：`sprints/<日期>/sheet/REPORT.md`。

### SLIDES · 演示文稿

- 状态 `pending`，依赖 `COMPOSE`、`FILES`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为100页含动画幻灯片。
- 输出为演示文稿实测记录与指标判定。
- 完成条件为完整播放2轮空白页0，切页P95≤500ms。
- 范围：必需。验收报告：`sprints/<日期>/slides/REPORT.md`。

### MAIL · 邮件收发

- 状态 `blocked`，依赖 `KEY`、`IP`、`FILES`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为授权邮箱和附件。
- 输出为邮件收发实测记录与指标判定。
- 完成条件为20封收发成功率100%，附件摘要差异0。
- 范围：可选。验收报告：`sprints/<日期>/mail/REPORT.md`。
- 阻断原因为【外部服务或授权】需要授权测试邮箱。

### OFFICE · 会议协作

- 状态 `blocked`，依赖 `CALL`、`DOC`、`SHEET`、`SLIDES`、`RESUME`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为通话、表格和演示文稿。
- 输出为会议协作实测记录与指标判定。
- 完成条件为60分钟内切换30次，通话掉线及编辑丢失0。
- 范围：必需。验收报告：`sprints/<日期>/office/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### APPS · 应用兼容矩阵

- 状态 `pending`，依赖 `WK`、`RESUME`、`PERM`、`TRUST`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为已授权应用版本清单。
- 输出为应用兼容矩阵实测记录与指标判定。
- 完成条件为学习、办公、社交、影音、游戏各4款各执行3次核心流程，成功率≥98%，启动崩溃0。
- 范围：必需。验收报告：`sprints/<日期>/apps/REPORT.md`。

### RHYTHM · 多音游输入

- 状态 `pending`，依赖 `LATENCY`、`VALID-FRAME`、`LOGIN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为三款合法客户端与固定谱面。
- 输出为多音游输入实测记录与指标判定。
- 完成条件为每款10分钟十指触控丢点及背景音乐断音0。
- 范围：必需。验收报告：`sprints/<日期>/rhythm/REPORT.md`。

### GAME · 长时游戏

- 状态 `blocked`，依赖 `REL-BANGDREAM-120`、`THERMAL`、`COEX`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为联网游戏回放与温度日志。
- 输出为长时游戏实测记录与指标判定。
- 完成条件为60分钟末段有效帧率≥首段90%，热关机及输入失效0。
- 范围：必需。验收报告：`sprints/<日期>/game/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### BATTERY · 混合续航

- 状态 `blocked`，依赖 `INSTALL`、`LESSON`、`OFFICE`、`IDLE`、`CHARGE`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为200尼特联网循环。
- 输出为混合续航实测记录与指标判定。
- 完成条件为影音学习办公按2比1比1循环，满电至10%≥8小时，异常关机0。
- 范围：必需。验收报告：`sprints/<日期>/battery/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### NIGHT · 夜间唤醒

- 状态 `blocked`，依赖 `INSTALL`、`IDLE`、`NOTICE`、`ROAM`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为真实日程和闹钟。
- 输出为夜间唤醒实测记录与指标判定。
- 完成条件为连续3夜每夜8小时耗电≤5个百分点，闹钟遗漏0。
- 范围：必需。验收报告：`sprints/<日期>/night/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### CRASH · 应用故障恢复

- 状态 `pending`，依赖 `GPU-RESET`、`SERVICE`、`RESTORE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为编辑器异常退出与自动保存记录。
- 输出为应用故障恢复实测记录与指标判定。
- 完成条件为20次恢复最近保存点成功率100%，桌面不可用≤2秒。
- 范围：必需。验收报告：`sprints/<日期>/crash/REPORT.md`。

### OFFLINE · 离线工作

- 状态 `blocked`，依赖 `ROAM`、`FILES`、`RESUME`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为本地编辑及待传队列。
- 输出为离线工作实测记录与指标判定。
- 完成条件为断网2小时编辑50项，恢复连接后重复提交及丢失0。
- 范围：必需。验收报告：`sprints/<日期>/offline/REPORT.md`。
- 阻断原因为【连续采集环境】需确认覆盖连续测量窗口的获批运行环境；常规临时采集最长900秒，禁止拼接或停用看门狗。

### FIELD · 跨天主力使用

- 状态 `blocked`，依赖 `BATTERY`、`NIGHT`、`GAME`、`APPS`、`FAILUPDATE`、`CRASH`、`OFFLINE`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为同一发布构建及匿名日记。
- 输出为跨天主力使用实测记录与指标判定。
- 完成条件为连续7天每天亮屏≥4小时，每日学习办公通话影音游戏各≥20分钟，内核崩溃、异常重启、数据丢失及主机救援均为0。
- 范围：必需。验收报告：`sprints/<日期>/field/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

### DAILY · 主力日用验收

- 状态 `blocked`，依赖 `FIELD`、`LEAK`、`LOW`、`LIGHT`、`COLOR`、`BUTTON`、`GYRO`、`SEEK`、`ZOOM`、`ACCESS`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`、`board:551038f4`、`windows:hil`。
- 输入为elish发布清单和全部必需报告。
- 输出为主力日用验收实测记录与指标判定。
- 完成条件为同一候选构建必需场景复验通过100%，未解决严重故障0，连续7天使用记录完整，限制披露率100%，必需节点中未完成数0，附可选及SKU限制逐项状态清单。
- 范围：必需。验收报告：`sprints/<日期>/daily/REPORT.md`。
- 阻断原因为【人工发布授权】仅限人工发布流程，须逐项确认持久操作授权、恢复条件与构建范围，禁止自动派发。

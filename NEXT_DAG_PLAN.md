# UniXNU Elish 工程计划

编辑 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json) 后运行 `python3 -B scripts/validate-dag.py --write-markdown` 更新本页。

让小米平板 5 Pro elish（551038f4，SM8250）运行 iPadOS 17.7.11（21H461），能使用全部机身硬件，以 120 FPS 游玩邦多利，并脱离电脑作为主力平板使用。

共 50 个节点。必需项已通过 **11/46**，另有 4 个选配或机型限制项。当前有 12 项满足前置条件，现场操作见[实测与交接手册](docs/cookbook/dag-execution-handoffs.md)。

## 并行泳道与四个执行波次

| 工作线 | 职责 | 已完成 / 总数 | 可自动执行 | 待真人操作 |
|---|---|---:|---|---|
| `M0-BASE` | 基础功能与已验收的设备能力 | 9 / 9 | 无 | 无 |
| `L1-GFX-GAME` | 120 Hz 显示、视频硬解与邦多利 | 0 / 9 | `P0-UPSTREAM-GFX`、`P2-DISPLAY-120HZ`、`UNITY-DATA` | 无 |
| `L2-WIRELESS-AUDIO` | 无线网络、蓝牙、八扬声器与麦克风 | 0 / 4 | `WIFI-PERF-ROAM` | `BT-STACK-HID` |
| `L3-CORE-POWER` | 存储、内存、多核调度、多协议快充与温控 | 0 / 5 | `P0-UPSTREAM-CORE`、`STORAGE-FS-MEM`、`CPU-IRQ-CLOCK` | 无 |
| `L4-SENSORS-USB` | 传感器、GPS 卫星定位、实体按键与 USB-C 外设 | 0 / 3 | 无 | `SENSORS-KEYS-ROTATE`、`LOCATION-GNSS`、`USB-OTG-PERIPH` |
| `L5-CAMERA-ENC` | 硬件视频编码与前后置相机 | 0 / 4 | 无 | 无 |
| `L6-APPS-GATE` | 日常应用、隐私安全与发布检查 | 2 / 6 | `BOOT-STABILITY` | 无 |
| `M3-RELEASE` | 综合检查、恢复、安装、升级与七天脱机验收 | 0 / 6 | 无 | 无 |
| `OPT-LIMITS` | 选配外设、专项应用、云服务与硬件限制 | 0 / 4 | 无 | 无 |

| 波次 | 执行条件与工作安排 |
|---|---|
| Wave 1 | 从已验收的基础能力出发，独立开发显示、主数据、无线、存储、处理器、传感器和外设，同时检查构建缓存。 |
| Wave 2 | 直接扫描输出通过后，按各自依赖并行验证硬解、Unity、视频编码、前后置相机与应用。 |
| Wave 3 | 将通过离线检查的改动合入同一候选镜像，按实际剩余时间串行采集。连续窗口需要完整覆盖。 |
| Wave 4 | 六条工作线在 `AUDIT` 汇合，由所有者主持恢复、安装、升级、七天日用与最终签收。 |

## 大功能实测包

运行 `python3 -B scripts/elish-live-test.py list` 查看准备条件。表中列出每个包的全部节点，是否需要真人由本次实际选择的节点决定。

| 测试包 | 内容 | 节点 | 含真人步骤 | 单次自动采集上限 |
|---|---|---|---|---:|
| `display-120` | 120 Hz 显示、色彩与横竖屏直接输出 | `P2-DISPLAY-120HZ`、`P2-ZEROCOPY-SCANOUT` | 是 | 900 秒 |
| `bangdream-120` | 邦多利主数据、登录与 120 FPS 游玩 | `UNITY-DATA`、`UNITY-BLACK`、`LOGIN`、`RHYTHM`、`REL-BANGDREAM-120` | 是 | 900 秒 |
| `media-audio` | 视频硬解、八扬声器与麦克风 | `P2-VIDEO-HWDEC`、`AUDIO-SPEAKER-MIC` | 是 | 900 秒 |
| `wireless-audio` | Wi-Fi 漫游、蓝牙外设与音频共存 | `WIFI-PERF-ROAM`、`BT-STACK-HID`、`BT-AUDIO-COEX` | 是 | 900 秒 |
| `core-daily` | 存储、处理器、电源与快充、旋转、GPS、外设与多任务 | `STORAGE-FS-MEM`、`CPU-IRQ-CLOCK`、`POWER-CHARGE-THERMAL`、`POWER-FAST-CHARGE`、`SENSORS-KEYS-ROTATE`、`LOCATION-GNSS`、`USB-OTG-PERIPH`、`APPS-MULTITASK` | 是 | 900 秒 |
| `camera-enc` | 硬件编码、前后置相机与图库 | `VIDEO-HWENC`、`CAM-REAR`、`CAM-FRONT`、`CAM-CAPTURE-PHOTO` | 是 | 900 秒 |
| `release-gate` | 可复现构建、启动可靠性、安全与发布预检 | `CACHE-PACK`、`BOOT-STABILITY`、`SECURITY-PRIVACY`、`AUDIT` | 否 | 900 秒 |
| `upstream` | 高优先级上游同步与并行真机验证 | `P0-UPSTREAM-GFX`、`P0-UPSTREAM-CORE`、`P0-HIL-PIPELINE` | 否 | 900 秒 |

## 执行与验收规则

- 关键路径按必需节点数量计算。邦多利是游戏里程碑，最终签收还需要六条工作线全部通过综合检查、恢复、安装、升级和七天日用验收。
- 已通过的结论限于原验收范围。待验收节点下的历史证据供排查使用。邦多利 10.1.3 build 32 已通过客户端准入，主数据、字形、账号登录和实际游玩分别验收。
- 直接依赖的输出也是本项输入。报告按实测日期建档，记录提交、构建摘要、设备、环境、命令、原始日志和截图路径、逐样本数据、阈值与判定。离线项目附构建日志和摘要清单。
- 依赖已通过、状态为 ready 或 pending 且资源空闲时才可执行。独立开发可以并行，同一设备只运行一项测试。自动调度仅处理 offline 和 hil_auto，真人操作使用实测工具，发布操作按所有者的明确授权执行。
- 构建与设备操作遵守 AGENTS.md。无人值守使用带看门狗的调试镜像，按实际剩余时间安排采集，确认自动返回 fastboot。所有者明确在场配合的单次长测可以免看门狗，主动恢复后核实 551038f4、elish 和 18d1:d00d。
- 测试包时限按一次自动采集计算。重复次数可分批记录，连续时段必须保留同一运行的完整时间线。长时负载和跨天指标在 FIELD 复验。选配与机型限制逐项披露。

## 关键路径

以下最长依赖链包含 15 个节点和 14 条依赖边。

`P0-REPO-UNIFY` → `P0-WATCHDOG-AMFI` → `P1-FENCE-DISPLAY` → `P1-TOUCH-120HZ` → `P2-DISPLAY-120HZ` → `P2-ZEROCOPY-SCANOUT` → `UNITY-BLACK` → `RHYTHM` → `REL-BANGDREAM-120` → `AUDIT` → `RECOVERY-BACKUP` → `INSTALL` → `UPGRADE-REVERT` → `FIELD` → `DAILY`

设备操作遵循[工作区规则](AGENTS.md)，检查级别由 `scripts/elish-pregate.py` 核验。`offline_certified` 表示离线交付已通过。`ready` 表示依赖已满足。`blocked` 表示有已知阻断。

## M0-BASE · 基础功能与已验收的设备能力

### P0-REPO-UNIFY · 收拢源码真值与合入待合并提交至 main

- 状态 `done`，依赖 无。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 必需项目，执行方式 `offline`。报告路径为 `sprints/20261212/p0-repo-unify/REPORT.md`。
- 输入为分支 253be03 / 3dccc9e / 9dd1256 与 WSL 构建树。
- 输出为干净的 main 分支、统一构建脚本与离线通过的 -debug-hil.img。
- 完成条件为253be03、3dccc9e、9dd1256 全部合入 main，WSL 清理冗余构建目录使占用低于 10GiB，单命令可构建出带看门狗的 -debug-hil.img。

<details>
<summary>查看 6 份证据与参考文件</summary>

- [sprints/20261212/p0-repo-unify/REPORT.md](sprints/20261212/p0-repo-unify/REPORT.md)
- [sprints/20261212/p0-repo-unify/verification.txt](sprints/20261212/p0-repo-unify/verification.txt)
- [sprints/20261212/p0-repo-unify/disk.txt](sprints/20261212/p0-repo-unify/disk.txt)
- [sprints/20261212/p0-repo-unify/manifest.json](sprints/20261212/p0-repo-unify/manifest.json)
- [sprints/20261212/p0-repo-unify/manifest-replay.json](sprints/20261212/p0-repo-unify/manifest-replay.json)
- [sprints/20261212/p0-repo-unify/build-log.txt](sprints/20261212/p0-repo-unify/build-log.txt)

</details>

### P0-WATCHDOG-AMFI · 排查 amfi 启动参数并验证看门狗独立于 XNU 死锁触发

- 状态 `done`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`。报告路径为 `sprints/PROGRESS_LOG.md`。
- 输入为P0-REPO-UNIFY 产出的基线镜像与 amfi 参数 A/B 配置。
- 输出为ab-probe.log S1 vs S2 定位 cs_enforcement_disable=1 导致 bootloader 后卡死，已从 build-debug-hil.sh 与 debug-hil-build.sh 剥离、early-watchdog.patch 将看门狗提前至 EARLY_BOOT，early-wdt-test.log 实测 +73.8s 自动复位回到 fastboot (18d1:d00d)。
- 完成条件为明确导致 bootloader 后卡死的 amfi 参数并剔除。模拟早期死锁时看门狗在超时后自动将设备拉回 fastboot (18d1:d00d)，无需人工干预。

<details>
<summary>查看 6 份证据与参考文件</summary>

- [sprints/20261212/p0-watchdog-amfi/ab-probe.log](sprints/20261212/p0-watchdog-amfi/ab-probe.log)
- [sprints/20261212/p0-watchdog-amfi/early-watchdog.patch](sprints/20261212/p0-watchdog-amfi/early-watchdog.patch)
- [sprints/20261212/p0-watchdog-amfi/early-wdt-test.log](sprints/20261212/p0-watchdog-amfi/early-wdt-test.log)
- [scripts/build-debug-hil.sh](scripts/build-debug-hil.sh)
- [scripts/wsl/debug-hil-build.sh](scripts/wsl/debug-hil-build.sh)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### P1-FENCE-DISPLAY · 上机验证三态 Fence 与消除冷启动黑屏

- 状态 `done`，依赖 `P0-WATCHDOG-AMFI`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`。报告路径为 `sprints/20261211/fence-tri-state/analysis.md`。
- 输入为合入 253be03 的调试镜像。
- 输出为p1-all-debug-hil.img (SHA-256 1a7f60bc6fbbd0751aba2be3796167d0cc7306df4e17f297fc129426232b9c83)、desktop.png (800x1280, 1,379,789 B, 1280/1280 = 100.00% valid non-black pixel rows)、[c3-gui]/[c3-display] (clients=10 client_pid=253 validation=39 accepted=39 rejected=0 retired=39 direct=39 failures=0); [c3-fence] (reads/s=0 s0=2 s1=0 bad=0 sub=7/7 pub=6 refused=0)。
- 完成条件为串口 [c3-fence] reads/s < 100 且 bad=0、refused=0。冷启动 30s 内进入桌面，截图有效像素行数 > 80%。

<details>
<summary>查看 6 份证据与参考文件</summary>

- [sprints/20261211/fence-tri-state/analysis.md](sprints/20261211/fence-tri-state/analysis.md)
- [sprints/20261212/p1-fence-display/desktop.png](sprints/20261212/p1-fence-display/desktop.png)
- [sprints/20261212/p1-all/console.log](sprints/20261212/p1-all/console.log)
- [sprints/20261212/p1-all/console_live.log](sprints/20261212/p1-all/console_live.log)
- [sprints/20261212/p1-all/klog_1.txt](sprints/20261212/p1-all/klog_1.txt)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### P1-WIFI-AUTOJOIN · 验证 Wi-Fi 冷启动自动加入与 HTTPS 连通性

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`。报告路径为 `sprints/PROGRESS_LOG.md`。
- 输入为合入 9dd1256 的调试镜像与已保存 WPA2 网络。
- 输出为p1-all-debug-hil.img (1199 MSIs, vectors 0060407f, DMA failures 0) & p1-combo-debug-hil.img (7ce96765..., 4906 MSIs, vectors 006040ff)、wlan0 associated (5220 MHz, rssi -34), DHCP en0 192.168.1.92, ping OK, in dns 11 tcp 273 syn-ack 17、background daemons (rapportd, geod) established multiple 443 HTTPS connections。
- 完成条件为冷启动解锁后 30s 内不打开设置自动连上 2.4G/5G Wi-Fi 并获取 IP，curl HTTPS 返回 200，唤醒后自动重连。

<details>
<summary>查看 7 份证据与参考文件</summary>

- [specs/wifi-autojoin-spec.md](specs/wifi-autojoin-spec.md)
- [sprints/20261212/p1-wifi-autojoin/console.log](sprints/20261212/p1-wifi-autojoin/console.log)
- [sprints/20261212/p1-wifi-autojoin/ifconfig.txt](sprints/20261212/p1-wifi-autojoin/ifconfig.txt)
- [sprints/20261212/p1-all/console_live.log](sprints/20261212/p1-all/console_live.log)
- [sprints/20261212/p1-all/ifconfig.txt](sprints/20261212/p1-all/ifconfig.txt)
- [sprints/20261212/p1-all/klog_1.txt](sprints/20261212/p1-all/klog_1.txt)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### P1-TOUCH-120HZ · 打通十指触控从驱动到用户态 App 的完整响应链路

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`。报告路径为 `sprints/PROGRESS_LOG.md`。
- 输入为NT36523 触控驱动与用户态输入注入/物理实测脚本。
- 输出为p1-all-v5-debug-hil.img (SHA-256: 6fd10a1fcd346398e8c4fcc816cfa84adb98070fe4b8cbf54605a9844f1f2c7c)、n=1082, max_us=1371, bins=769/285/16/9/3/0/0/0 (p50<=125us, p95<=250us, p99<=500us), gaps=0, overflow=0, hid_err=0, tap ok, swipe ok。
- 完成条件为实测 ≥1000 触点 IOHID 采样率 ≥118Hz，IRQ 至 HID p95 ≤ 1ms、p99 ≤ 2ms，系统设置与游戏界面点击/拖动 100% 生效。

<details>
<summary>查看 7 份证据与参考文件</summary>

- [docs/subsystems/touch.md](docs/subsystems/touch.md)
- [sprints/20261212/p1-v5-probe/console.log](sprints/20261212/p1-v5-probe/console.log)
- [sprints/20261212/p1-v5-probe/swipes.log](sprints/20261212/p1-v5-probe/swipes.log)
- [sprints/20261212/p1-v5-probe/tap.txt](sprints/20261212/p1-v5-probe/tap.txt)
- [sprints/20261212/p1-v4-touch-stress/settings_tap.png](sprints/20261212/p1-v4-touch-stress/settings_tap.png)
- [sprints/20261212/p1-v4-touch-stress/console.log](sprints/20261212/p1-v4-touch-stress/console.log)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### P1-AUDIO-V3 · 核验 T970Audio ABI 4 音频插件、八扬声器与麦克风

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`。报告路径为 `sprints/PROGRESS_LOG.md`。
- 输入为scripts/wsl/patches/elish-audio-hal.patch、sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch、.local/t970-hal-out/stage/T970Audio.driver。
- 输出为p1-all-v7-debug-hil.img (SHA-256: bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133)、[c3-audio-mic] verified capture periods; input ready、[c3-audio-stream] stream[3]=810 stream[4]=806 out_late=0 peak=4244/4244、[c3-adsp] PAS 1 ... glink channel=apr_audio_svc up=1, APR ready=1、8x CS35L41 DEVID=0x35a40 configured=1, CoreAudio host clock rc=0x0, TERT_TDM bclk=12288000、wifi-ajfix-p1-all-v7.patch (SHA-256: 96f61231e51e7fa48821501b52530d8eea3133ccdb9730d710f41c9d2f69ebfa)。
- 完成条件为串口打印 CoreAudio host clock rc=0x0 value=0x124f800。播放音乐时 stream[3]/[4] 同步增长、out_late=0、peak>0。麦克风 60s 录音有效。

<details>
<summary>查看 8 份证据与参考文件</summary>

- [AGENTS.md](AGENTS.md)
- [sprints/20261212/p1-v4-probe/klog_audio.txt](sprints/20261212/p1-v4-probe/klog_audio.txt)
- [sprints/20261212/p1-v5-probe/klog_audio.txt](sprints/20261212/p1-v5-probe/klog_audio.txt)
- [sprints/20261212/p1-v6-probe/console.log](sprints/20261212/p1-v6-probe/console.log)
- [sprints/20261212/p1-v6-probe/klog_audio.txt](sprints/20261212/p1-v6-probe/klog_audio.txt)
- [sprints/20261212/p1-v7-probe/console.log](sprints/20261212/p1-v7-probe/console.log)
- [sprints/20261212/p1-v7-probe/klog_audio.txt](sprints/20261212/p1-v7-probe/klog_audio.txt)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### P1-APP-INSTALL · 验收 USB0 配对与自有签名 IPA 通用安装卸载

- 状态 `done`，依赖 `P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`。报告路径为 `sprints/PROGRESS_LOG.md`。
- 输入为lockdownd 服务与签名测试 IPA。
- 输出为.local/dag-bangdream/elish_install_tcp.py (SHA-256: f23e593325d58385b1bca99a115447eb1d2e135a70e68c2fba2575954b69aab5)、bangdream-bundle.tar.gz (125,962,860 B, 580 files / 28 dirs / 507,840,259 B), open-app com.bilibili.star PID 255、survived reboot into p1-v3-probe, clean rm-rf + ls-rebuild-apps uninstall (has_bilibili=False)。
- 完成条件为无需修改系统镜像即可通过 USB0 安装自有签名 IPA，启动正常、重启后读回测试标记并可完整卸载。

<details>
<summary>查看 8 份证据与参考文件</summary>

- [docs/subsystems/usb.md](docs/subsystems/usb.md)
- [sprints/20261212/p1-app-install/console.log](sprints/20261212/p1-app-install/console.log)
- [sprints/20261212/p1-app-install/install_tcp_fallback.log](sprints/20261212/p1-app-install/install_tcp_fallback.log)
- [sprints/20261212/p1-app-install/after_install.png](sprints/20261212/p1-app-install/after_install.png)
- [sprints/20261212/p1-v3-probe/ps_bangdream.txt](sprints/20261212/p1-v3-probe/ps_bangdream.txt)
- [sprints/20261212/p1-v3-probe/bangdream_launch.png](sprints/20261212/p1-v3-probe/bangdream_launch.png)
- [sprints/20261212/p1-v3-probe/ls_apps_after_uninstall.txt](sprints/20261212/p1-v3-probe/ls_apps_after_uninstall.txt)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### P1-SLEEP-ALS · 验收休眠唤醒与自动亮度传感器闭环

- 状态 `done`，依赖 `P1-WIFI-AUTOJOIN`、`P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`。报告路径为 `sprints/PROGRESS_LOG.md`。
- 输入为休眠/合盖唤醒测试序列与 KTZ8866 背光读回脚本。
- 输出为p1-all-v5-debug-hil.img (6fd10a1f...), 5x key power 100 sleep/wake cycles recovered pong pid=58 & en0 192.168.1.92 (uptime_ms=152865->174606)、ElishAmbientLight (registry_id=0x10000019c), [c3-backlight] KTZ8866 id=0x21 ... brightness=1010/1110 verified。
- 完成条件为电源键与开合盖 5 次唤醒后 Wi-Fi/触控/音频/USB 全部恢复。遮挡光感后 KTZ8866 亮度寄存器自动调节。

<details>
<summary>查看 6 份证据与参考文件</summary>

- [notes/designs/SLEEP_POWER_LID_AUDIT.md](notes/designs/SLEEP_POWER_LID_AUDIT.md)
- [sprints/20261212/p1-v5-probe/sleep_5x.txt](sprints/20261212/p1-v5-probe/sleep_5x.txt)
- [sprints/20261212/p1-v5-probe/als.txt](sprints/20261212/p1-v5-probe/als.txt)
- [sprints/20261212/p1-v5-probe/console.log](sprints/20261212/p1-v5-probe/console.log)
- [sprints/20261212/p1-v5-probe/klog_after_sleep.txt](sprints/20261212/p1-v5-probe/klog_after_sleep.txt)
- [sprints/PROGRESS_LOG.md](sprints/PROGRESS_LOG.md)

</details>

### CLIENT · 邦多利客户端准入

- 状态 `done`，依赖 `P1-APP-INSTALL`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`。报告路径为 `sprints/20261214/client/REPORT.md`。
- 输入为合法安装包和服务公告。
- 输出为邦多利客户端准入实测记录与指标判定。
- 完成条件为3次启动均通过版本检查，HTTP426及维护拦截0。

<details>
<summary>查看 5 份证据与参考文件</summary>

- [sprints/20261214/client/REPORT.md](sprints/20261214/client/REPORT.md)
- [sprints/20261214/client/launches.json](sprints/20261214/client/launches.json)
- [sprints/20261214/client/launches.png](sprints/20261214/client/launches.png)
- [sprints/20261214/client/verify.py](sprints/20261214/client/verify.py)
- [sprints/20261212/rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)

</details>

## L1-GFX-GAME · 120 Hz 显示、视频硬解与邦多利

### P0-UPSTREAM-GFX · 同步 Metal、转译器、Mesa 与合成驱动

- 状态 `ready`，依赖 `P1-FENCE-DISPLAY`、`CACHE-PACK`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `upstream`。报告路径为 `sprints/<日期>/upstream-gfx/REPORT.md`。
- 已复核 AdrenoMetal 4 项 PR、转译器升级补丁与 Mesa 51 项候选。Windows 独立重封装并回放原神 26 步，offset 完整实测 25.575 FPS，nohoist 退化。同批 offset 与 indexfast 的档 5 为 26.382 与 26.007 FPS，两场遥测均未通过，仅作诊断。Windows 已原生重编 offset、slotmask 与 A650 原生半精度 offset/fp16 整库。FP16 两份静态库 523 个 ARM64 对象、202 个导出与 Yuanshen 进程门控已核验，真机签包、游戏真实着色器收益、60 FPS、冷暖启动与完整回归仍待验证。
- 输入为实际使用的 AdrenoMetal、metal2vulkan、Turnip、Freedreno、IR3、NIR、Adreno 650 与显示驱动。
- 输出为带看门狗的可复建镜像、上游修复逐项结论、同场景性能与画面对照。
- 完成条件为核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收。

<details>
<summary>查看 18 份证据与参考文件</summary>

- [sprints/20261218/upstream-gfx/REPORT.md](sprints/20261218/upstream-gfx/REPORT.md)
- [sprints/20261218/upstream-gfx/review.py](sprints/20261218/upstream-gfx/review.py)
- [sprints/20261218/upstream-gfx/test-review.py](sprints/20261218/upstream-gfx/test-review.py)
- [sprints/20261218/upstream-sync/REPORT.md](sprints/20261218/upstream-sync/REPORT.md)
- [sprints/20261218/door-image/REPORT.md](sprints/20261218/door-image/REPORT.md)
- [sprints/20261218/door-image/compare.py](sprints/20261218/door-image/compare.py)
- [sprints/20261218/door-trace/REPORT.md](sprints/20261218/door-trace/REPORT.md)
- [sprints/20261218/live-upstream-win73trace01/REPORT.md](sprints/20261218/live-upstream-win73trace01/REPORT.md)
- [sprints/20261218/door-index-hil/REPORT.md](sprints/20261218/door-index-hil/REPORT.md)
- [sprints/20261218/door-index-hil/compare.py](sprints/20261218/door-index-hil/compare.py)
- [sprints/20261218/door-index-hil/profile-cost.py](sprints/20261218/door-index-hil/profile-cost.py)
- [sprints/20261218/door-index-hil/slotmask.py](sprints/20261218/door-index-hil/slotmask.py)
- [sprints/20261218/door-slotmask/REPORT.md](sprints/20261218/door-slotmask/REPORT.md)
- [sprints/20261218/door-slotmask/arm64.py](sprints/20261218/door-slotmask/arm64.py)
- [sprints/20261219/door-fp16/REPORT.md](sprints/20261219/door-fp16/REPORT.md)
- [sprints/20261219/door-fp16/native.py](sprints/20261219/door-fp16/native.py)
- [sprints/20261219/door-fp16/reserve.py](sprints/20261219/door-fp16/reserve.py)
- [sprints/20261219/door-fp16/offline.py](sprints/20261219/door-fp16/offline.py)

</details>

### P2-DISPLAY-120HZ · 面板刷新率、色彩与桌面滑动帧节奏

- 状态 `ready`，依赖 `P1-TOUCH-120HZ`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `display-120`。报告路径为 `sprints/<日期>/p2-display-120hz/REPORT.md`。
- 可与 UNITY-DATA、无线、处理器、传感器和 CACHE-PACK 并行开发。
- 输入为面板时序、标准色卡、两页桌面与手势时间线。
- 输出为逐方向与逐页面的帧间隔、触控、色差和切换记录。
- 完成条件为全仓 board.toml 使用 vsync=120。60/120 Hz 切换 50 次，实测偏差 ≤1 Hz，空白 ≤2 帧。24 色平均 DeltaE2000 ≤3，灰阶倒置 0。横竖屏滑动与动画各 300 秒，桌面双向翻页分别统计，mean_us ≤8500、on_time ≥95%、missed ≤0.15%、P99 ≤12 ms、重复帧 ≤1%。200 次点击到画面变化 P95 ≤50 ms，遗漏 0。

<details>
<summary>查看 4 份证据与参考文件</summary>

- [docs/subsystems/display.md](docs/subsystems/display.md)
- [sprints/20261212/p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)
- [sprints/20261214/elish-performance/REPORT.md](sprints/20261214/elish-performance/REPORT.md)
- [sprints/20261214/elish-performance/composition.json](sprints/20261214/elish-performance/composition.json)

</details>

### P2-ZEROCOPY-SCANOUT · Metal 与 Turnip 到 DPU 的横竖屏直接扫描输出

- 状态 `pending`，依赖 `P2-DISPLAY-120HZ`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `display-120`。报告路径为 `sprints/<日期>/p2-zerocopy-scanout/REPORT.md`。
- 通过后可并行开展硬解、Unity 帧分析、硬编和双摄测试，应用测试另需网络、存储与旋转。
- 输入为DPU 平面、IOSurface、同步信号与旋转测试图。
- 输出为直接输出计数、同步时间线、截图比例及录像。
- 完成条件为横竖屏连续动画各 300 秒，direct 持续增长、copied=0，GPU 和 SMMU 故障、花屏、撕裂、卡死、比例失真均为 0。各 10000 次映射释放与依赖提交无污染、乱序或超时。1000 次双向表面传递摘要错误 0。3 类合成各 50 帧 SSIM ≥0.98，无残留图层。渲染客户端异常退出 20 次后桌面响应 ≤2 秒，整机重启 0。

<details>
<summary>查看 4 份证据与参考文件</summary>

- [docs/subsystems/display.md](docs/subsystems/display.md)
- [sprints/20261212/p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)
- [sprints/20261214/elish-performance/REPORT.md](sprints/20261214/elish-performance/REPORT.md)
- [sprints/20261214/elish-weather-display/REPORT.md](sprints/20261214/elish-weather-display/REPORT.md)

</details>

### P2-VIDEO-HWDEC · VideoToolbox 硬件解码与播放跳转

- 状态 `pending`，依赖 `P1-APP-INSTALL`、`P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `media-audio`。报告路径为 `sprints/<日期>/p2-video-hwdec/REPORT.md`。
- 可与 UNITY-BLACK、硬编和双摄并行。
- 输入为硬解服务、软解对照与四组视频。
- 输出为硬解状态、CPU 时间、首帧与跳转记录。
- 完成条件为VideoToolbox 确认硬解激活，1080p 和 4K 的 AVC、HEVC 均正常播放，CPU 占用较同片软解降低 ≥50%。随机跳转 50 次，首帧 P95 ≤1 秒，花屏及解码失败 0。

<details>
<summary>查看 2 份证据与参考文件</summary>

- [notes/designs/VENUS_HWDEC_BLUEPRINT.md](notes/designs/VENUS_HWDEC_BLUEPRINT.md)
- [sprints/20261212/p2-elish/REPORT.md](sprints/20261212/p2-elish/REPORT.md)

</details>

### UNITY-DATA · Unity 主数据、字体图集与字形覆盖

- 状态 `ready`，依赖 `CLIENT`、`P1-WIFI-AUTOJOIN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `bangdream-120`。报告路径为 `sprints/<日期>/unity-data/REPORT.md`。
- 可与面板调试并行，完成后可单独验证登录。
- 输入为已安装客户端、资源清单、字体样本与启动日志。
- 输出为版本清单差异、三次启动记录与字形比对。
- 完成条件为比对 9.4.3 历史清单的 71 份文件，按目标版本独立核验全部主数据，无缺失。连续 3 次启动加载错误 0。中日英、数字和系统字体共 500 个字形，缺字及灰色色块 0，轮廓匹配率 ≥99%。

<details>
<summary>查看 4 份证据与参考文件</summary>

- [sprints/20261212/rel-bangdream-120/prior/data.json](sprints/20261212/rel-bangdream-120/prior/data.json)
- [sprints/20261212/rel-bangdream-120/unity/pid-406.log](sprints/20261212/rel-bangdream-120/unity/pid-406.log)
- [sprints/20261212/rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)
- [sprints/20261214/elish-weather-display/REPORT.md](sprints/20261214/elish-weather-display/REPORT.md)

</details>

### UNITY-BLACK · Unity 黑屏、渲染正确性与有效帧计量

- 状态 `pending`，依赖 `P2-ZEROCOPY-SCANOUT`、`UNITY-DATA`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `bangdream-120`。报告路径为 `sprints/<日期>/unity-black/REPORT.md`。
- 可与硬解、相机及登录准备并行。
- 输入为着色器参考结果、游戏分镜、提交记录与高速录像。
- 输出为像素比对、逐帧展示关联及去重后的有效帧清单。
- 完成条件为诊断读回开关各 5 次，逐帧关联提交与扫描输出，非设计黑屏超过 2 帧次数 0。连续 300 秒按前台内容变化去除重复、纯黑和遮挡，计数与录像偏差 ≤1%，窗口截断 0。100 组整数精确一致，浮点绝对误差 ≤0.001。纹理 4 种缩放各 20 张及 50 帧多重采样解析 SSIM ≥0.99，未解析区域 0。16 档混合通道误差 ≤2 灰阶，32 组深度模板错误像素 ≤0.1%。

<details>
<summary>查看 3 份证据与参考文件</summary>

- [sprints/20261212/rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/results.json](sprints/20261212/rel-bangdream-120/bd24-repeat/results.json)
- [sprints/20261214/elish-performance/composition.json](sprints/20261214/elish-performance/composition.json)

</details>

### LOGIN · 真人登录邦多利并进入选曲页面

- 状态 `pending`，依赖 `UNITY-DATA`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `bangdream-120`。报告路径为 `sprints/<日期>/login/REPORT.md`。
- 可在渲染调试期间单独进行。
- 输入为可用测试账号和网络。
- 输出为脱敏的冷启动记录和选曲页面凭据。
- 完成条件为本人完成账号登录，3 次登录均进入选曲页，其中连续 2 次冷启动直达选曲页，文案缺失 0。

### RHYTHM · 真实谱面、十指触控与背景音乐

- 状态 `pending`，依赖 `UNITY-BLACK`、`LOGIN`、`P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `bangdream-120`。报告路径为 `sprints/<日期>/rhythm/REPORT.md`。
- 可与扬声器和音画同步测试共用镜像。
- 输入为三款获准使用的音游、固定谱面、触摸及音频采集。
- 输出为按谱面关联的有效帧率、输入事件与音频时间线。
- 完成条件为邦多利真人连续游玩 ≥300 秒，实际谱面有效帧率 ≥116 FPS。三款音游各连续 10 分钟，十指触控丢点及背景音乐断音 0。

### REL-BANGDREAM-120 · 邦多利登录与实际游玩 120 FPS 里程碑

- 状态 `pending`，依赖 `P1-SLEEP-ALS`、`P2-ZEROCOPY-SCANOUT`、`P2-VIDEO-HWDEC`、`RHYTHM`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `bangdream-120`。报告路径为 `sprints/<日期>/rel-bangdream-120/REPORT.md`。
- 与无线、存储、外设、相机独立验收，结果交由 AUDIT 复核。
- 输入为同一候选构建、登录及真实谱面录像、三款音游记录。
- 输出为分场景帧时间、三款音游输入和音频、持续负载报告。
- 完成条件为账号登录界面与实际谱面分别连续 300 秒，每段有效帧率 ≥116 FPS、mean_us ≤8600、p99 ≤12000 微秒，触控丢点、断音、崩溃均为 0。按 UNITY-BLACK 的规则核验实机录像，排除标题、维护页和仅有屏幕刷新的帧。三款音游完成十指与背景音乐联测。30 分钟连续混合负载零崩溃，保留同一次运行的完整时间线。

<details>
<summary>查看 71 份证据与参考文件</summary>

- [AGENTS.md](AGENTS.md)
- [sprints/20261214/elish-performance/REPORT.md](sprints/20261214/elish-performance/REPORT.md)
- [sprints/20261214/elish-performance/evidence.json](sprints/20261214/elish-performance/evidence.json)
- [sprints/20261214/elish-performance/login-300s.json](sprints/20261214/elish-performance/login-300s.json)
- [sprints/20261214/elish-performance/composition.json](sprints/20261214/elish-performance/composition.json)
- [sprints/20261212/rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)
- [sprints/20261212/rel-bangdream-120/bd11-01/results.json](sprints/20261212/rel-bangdream-120/bd11-01/results.json)
- [sprints/20261212/rel-bangdream-120/bd11-02/results.json](sprints/20261212/rel-bangdream-120/bd11-02/results.json)
- [sprints/20261212/rel-bangdream-120/bd11-02/launch.mp4](sprints/20261212/rel-bangdream-120/bd11-02/launch.mp4)
- [sprints/20261212/rel-bangdream-120/bd11-02/timing.json](sprints/20261212/rel-bangdream-120/bd11-02/timing.json)
- [sprints/20261212/rel-bangdream-120/bd12-control/telemetry.log](sprints/20261212/rel-bangdream-120/bd12-control/telemetry.log)
- [sprints/20261212/rel-bangdream-120/bd12-direct/results.json](sprints/20261212/rel-bangdream-120/bd12-direct/results.json)
- [sprints/20261212/rel-bangdream-120/bd13-direct/results.json](sprints/20261212/rel-bangdream-120/bd13-direct/results.json)
- [sprints/20261212/rel-bangdream-120/bd13-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd13-direct/launch.mp4)
- [sprints/20261212/rel-bangdream-120/unity/pid-262.log](sprints/20261212/rel-bangdream-120/unity/pid-262.log)
- [sprints/20261212/rel-bangdream-120/prior/status.log](sprints/20261212/rel-bangdream-120/prior/status.log)
- [sprints/20261212/rel-bangdream-120/prior/tier2-bd13.json](sprints/20261212/rel-bangdream-120/prior/tier2-bd13.json)
- [sprints/20261212/rel-bangdream-120/prior/tier2-main.json](sprints/20261212/rel-bangdream-120/prior/tier2-main.json)
- [sprints/20261212/rel-bangdream-120/prior/p2-v11-invariants.json](sprints/20261212/rel-bangdream-120/prior/p2-v11-invariants.json)
- [sprints/20261212/rel-bangdream-120/bd14/status.log](sprints/20261212/rel-bangdream-120/bd14/status.log)
- [sprints/20261212/rel-bangdream-120/bd14/stage1-summary.json](sprints/20261212/rel-bangdream-120/bd14/stage1-summary.json)
- [sprints/20261212/rel-bangdream-120/bd14/bd14-invariants.json](sprints/20261212/rel-bangdream-120/bd14/bd14-invariants.json)
- [sprints/20261212/rel-bangdream-120/bd14/tier2-clean.json](sprints/20261212/rel-bangdream-120/bd14/tier2-clean.json)
- [sprints/20261212/rel-bangdream-120/bd14/recovery/status.log](sprints/20261212/rel-bangdream-120/bd14/recovery/status.log)
- [sprints/20261212/rel-bangdream-120/bd14/recovery/gates.log](sprints/20261212/rel-bangdream-120/bd14/recovery/gates.log)
- [sprints/20261212/rel-bangdream-120/bd14/recovery/sources.sha256](sprints/20261212/rel-bangdream-120/bd14/recovery/sources.sha256)
- [sprints/20261212/rel-bangdream-120/bd14/recovery/bd14.xnu.json](sprints/20261212/rel-bangdream-120/bd14/recovery/bd14.xnu.json)
- [sprints/20261212/rel-bangdream-120/bd16/inputs.json](sprints/20261212/rel-bangdream-120/bd16/inputs.json)
- [sprints/20261212/rel-bangdream-120/bd16/bd15-inputs.json](sprints/20261212/rel-bangdream-120/bd16/bd15-inputs.json)
- [sprints/20261212/rel-bangdream-120/bd16/bd16-invariants.json](sprints/20261212/rel-bangdream-120/bd16/bd16-invariants.json)
- [sprints/20261212/rel-bangdream-120/bd16/bd16.source.sha256](sprints/20261212/rel-bangdream-120/bd16/bd16.source.sha256)
- [sprints/20261212/rel-bangdream-120/bd16/bd16.xnu.json](sprints/20261212/rel-bangdream-120/bd16/bd16.xnu.json)
- [sprints/20261212/rel-bangdream-120/bd16/network.json](sprints/20261212/rel-bangdream-120/bd16/network.json)
- [sprints/20261212/rel-bangdream-120/unity/timeline.json](sprints/20261212/rel-bangdream-120/unity/timeline.json)
- [sprints/20261212/rel-bangdream-120/bd16/status.log](sprints/20261212/rel-bangdream-120/bd16/status.log)
- [sprints/20261212/rel-bangdream-120/bd17/inputs.json](sprints/20261212/rel-bangdream-120/bd17/inputs.json)
- [sprints/20261212/rel-bangdream-120/bd17/bd17-invariants.json](sprints/20261212/rel-bangdream-120/bd17/bd17-invariants.json)
- [sprints/20261212/rel-bangdream-120/bd17/timeline-audio.json](sprints/20261212/rel-bangdream-120/bd17/timeline-audio.json)
- [sprints/20261212/rel-bangdream-120/bd17/hal-mapping.log](sprints/20261212/rel-bangdream-120/bd17/hal-mapping.log)
- [sprints/20261212/rel-bangdream-120/bd17/comparison.json](sprints/20261212/rel-bangdream-120/bd17/comparison.json)
- [sprints/20261212/rel-bangdream-120/bd17-direct/telemetry.log](sprints/20261212/rel-bangdream-120/bd17-direct/telemetry.log)
- [sprints/20261212/rel-bangdream-120/bd17-repeat/telemetry.log](sprints/20261212/rel-bangdream-120/bd17-repeat/telemetry.log)
- [sprints/20261212/rel-bangdream-120/bd18-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd18-direct/inputs.json)
- [sprints/20261212/rel-bangdream-120/bd18-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd18-direct/timeline.json)
- [sprints/20261212/rel-bangdream-120/bd18-direct/results.json](sprints/20261212/rel-bangdream-120/bd18-direct/results.json)
- [sprints/20261212/rel-bangdream-120/bd18-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd18-direct/launch.mp4)
- [sprints/20261212/rel-bangdream-120/bd19-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd19-direct/inputs.json)
- [sprints/20261212/rel-bangdream-120/bd19-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd19-direct/timeline.json)
- [sprints/20261212/rel-bangdream-120/bd19-direct/results.json](sprints/20261212/rel-bangdream-120/bd19-direct/results.json)
- [sprints/20261212/rel-bangdream-120/bd19-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd19-direct/launch.mp4)
- [sprints/20261212/rel-bangdream-120/bd20-direct/game.log](sprints/20261212/rel-bangdream-120/bd20-direct/game.log)
- [sprints/20261212/rel-bangdream-120/bd21-direct/telemetry.log](sprints/20261212/rel-bangdream-120/bd21-direct/telemetry.log)
- [sprints/20261212/rel-bangdream-120/bd21-repeat/telemetry.log](sprints/20261212/rel-bangdream-120/bd21-repeat/telemetry.log)
- [sprints/20261212/rel-bangdream-120/bd22-direct/passes.json](sprints/20261212/rel-bangdream-120/bd22-direct/passes.json)
- [sprints/20261212/rel-bangdream-120/bd22-direct/gpu.json](sprints/20261212/rel-bangdream-120/bd22-direct/gpu.json)
- [sprints/20261212/rel-bangdream-120/bd23-direct/inputs.json](sprints/20261212/rel-bangdream-120/bd23-direct/inputs.json)
- [sprints/20261212/rel-bangdream-120/bd23-direct/results.json](sprints/20261212/rel-bangdream-120/bd23-direct/results.json)
- [sprints/20261212/rel-bangdream-120/bd23-direct/passes.json](sprints/20261212/rel-bangdream-120/bd23-direct/passes.json)
- [sprints/20261212/rel-bangdream-120/bd23-direct/timeline.json](sprints/20261212/rel-bangdream-120/bd23-direct/timeline.json)
- [sprints/20261212/rel-bangdream-120/bd23-direct/launch.mp4](sprints/20261212/rel-bangdream-120/bd23-direct/launch.mp4)
- [sprints/20261212/rel-bangdream-120/bd23-direct/title-land.png](sprints/20261212/rel-bangdream-120/bd23-direct/title-land.png)
- [sprints/20261212/rel-bangdream-120/bd23-direct/maintenance-land.png](sprints/20261212/rel-bangdream-120/bd23-direct/maintenance-land.png)
- [sprints/20261212/rel-bangdream-120/bd24-direct/boot.log](sprints/20261212/rel-bangdream-120/bd24-direct/boot.log)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/inputs.json](sprints/20261212/rel-bangdream-120/bd24-repeat/inputs.json)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/title-land.png](sprints/20261212/rel-bangdream-120/bd24-repeat/title-land.png)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/maintenance-land.png](sprints/20261212/rel-bangdream-120/bd24-repeat/maintenance-land.png)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/timeline.json](sprints/20261212/rel-bangdream-120/bd24-repeat/timeline.json)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/launch.mp4](sprints/20261212/rel-bangdream-120/bd24-repeat/launch.mp4)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/results.json](sprints/20261212/rel-bangdream-120/bd24-repeat/results.json)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/timing.json](sprints/20261212/rel-bangdream-120/bd24-repeat/timing.json)
- [sprints/20261212/rel-bangdream-120/bd24-repeat/gpu.json](sprints/20261212/rel-bangdream-120/bd24-repeat/gpu.json)

</details>

## L2-WIRELESS-AUDIO · 无线网络、蓝牙、八扬声器与麦克风

### WIFI-PERF-ROAM · Wi-Fi 吞吐、双接入点漫游、唤醒重连与网络校时

- 状态 `ready`，依赖 `P1-WIFI-AUTOJOIN`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `wireless-audio`。报告路径为 `sprints/<日期>/wifi-perf-roam/REPORT.md`。
- 可与蓝牙驱动、图形和内核并行。
- 输入为双频网络、两个可漫游接入点、吞吐和时间参考端。
- 输出为频段、连接状态、吞吐、切换时延与校时记录。
- 完成条件为5 GHz 连续 300 秒吞吐稳定，断线 0。漫游和唤醒重连各 20 次，恢复 ≤3 秒。IPv4 与 IPv6 均可用，DNS、HTTPS 各 100 次成功率 ≥99%。10 次冷启动校时后偏差 ≤2 秒，跨时区日历偏移 0。

### BT-STACK-HID · 蓝牙开关、扫描与键鼠、手柄配对

- 状态 `ready`，依赖 `P0-REPO-UNIFY`、`P1-FENCE-DISPLAY`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `wireless-audio`。报告路径为 `sprints/<日期>/bt-stack-hid/REPORT.md`。
- 可与无线网络和其他驱动并行。
- 输入为蓝牙控制器、键鼠、耳机和标准手柄。
- 输出为扫描、连接状态及 HID 事件比对记录。
- 完成条件为正常开关与扫描。耳机、键盘和鼠标各 10 次配对、解除及重连成功率 100%。键盘按键、鼠标点击各 1000 次漏报 0，滚轮方向正确率 100%。手柄按钮与摇杆 200 次事件遗漏 0，回中偏差 ≤5%，配对后可重连。

### BT-AUDIO-COEX · 蓝牙音乐、通话与 Wi-Fi 共存

- 状态 `pending`，依赖 `BT-STACK-HID`、`WIFI-PERF-ROAM`、`P1-AUDIO-V3`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `wireless-audio`。报告路径为 `sprints/<日期>/bt-audio-coex/REPORT.md`。
- 可与图形、内核、外设及相机并行。
- 输入为双协议蓝牙耳机、通话端、下载服务与测试音轨。
- 输出为路由切换、双向录音和并发吞吐报告。
- 完成条件为A2DP 连续播放 300 秒无卡顿、爆音，左右声道正确率 100%。HFP 通话路由切换 20 次，双向恢复 ≤2 秒。同时下载与播放视频 300 秒，断音和断流 0，吞吐保持 ≥单独运行的 75%。

### AUDIO-SPEAKER-MIC · 八扬声器、麦克风与音画同步

- 状态 `pending`，依赖 `P1-AUDIO-V3`、`P2-VIDEO-HWDEC`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `media-audio`。报告路径为 `sprints/<日期>/audio-speaker-mic/REPORT.md`。
- 可与硬解共用视频，与音游共用触摸和声音记录。
- 输入为八单元测试音、参考麦克风、视频和时间基准。
- 输出为逐声道电平、同步误差、录音摘要与延迟。
- 完成条件为八个单元各 3 轮响应正确，四声道随旋转切换，左右串音低于负 30 dB。麦克风以 48 kHz 录制 180 秒，缺样、爆音 0，信噪比 ≥40 dB。混音打断 50 次均在 1 秒内恢复，200 次触发到出声 P95 ≤45 ms，视频音画偏差 ≤80 ms。

## L3-CORE-POWER · 存储、内存、多核调度、多协议快充与温控

### P0-UPSTREAM-CORE · 同步核心框架与设备驱动

- 状态 `ready`，依赖 `P0-WATCHDOG-AMFI`、`CACHE-PACK`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `upstream`。报告路径为 `sprints/<日期>/upstream-core/REPORT.md`。
- 输入为UniXNU、DarwinBoot、ArmCpu、GopFramebuffer、ShengUfs、组织驱动及同平台社区移植。
- 输出为组件版本与本机差异、依赖、量化回归和硬件证据。
- 完成条件为核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0。

### STORAGE-FS-MEM · UFS、低空间、内存映射与 Jetsam 恢复

- 状态 `ready`，依赖 `P1-APP-INSTALL`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `core-daily`。报告路径为 `sprints/<日期>/storage-fs-mem/REPORT.md`。
- 可与处理器、图形和传感器开发并行。
- 输入为限额测试卷、摘要清单、物理保留区和进程负载。
- 输出为逐次事务恢复、文件校验、内存与回收曲线。
- 完成条件为隔离测试卷 4 KiB 随机和 1 MiB 顺序各写读 2 GiB，摘要错误 0。1000 笔事务分 10 批重启，已确认记录丢失 0。达到配额并释放 3 次，文件损坏 0，恢复写入 ≤5 秒。重新挂载 10 次检查错误 0，恢复 ≤60 秒。匿名内存与共享页校验 8 轮，别名错误和保留区重叠 0。压力 20 轮前台编辑器退出 0，后台回收后可用内存恢复 ≥90%。预热 10 次后循环 200 次，不可回收增量 ≤64 MiB。

### CPU-IRQ-CLOCK · 八核调度、单调时钟、中断与服务恢复

- 状态 `ready`，依赖 `P0-WATCHDOG-AMFI`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `core-daily`。报告路径为 `sprints/<日期>/cpu-irq-clock/REPORT.md`。
- 可与存储、图形和无线并行，长时漂移与中断在 FIELD 复验。
- 输入为核心拓扑、参考时钟、中断和服务时间线。
- 输出为各核心调度与频率、时钟差、中断延迟和服务恢复报告。
- 完成条件为连续 300 至 600 秒内八核均执行负载并能唤醒，交互线程就绪延迟 P99 ≤5 ms，中断丢失 0、服务延迟 P99 ≤2 ms，时钟倒退 0。10 次重启必需服务全部存活，核对 launchd 管理的图形服务异常退出后重新启动。

### POWER-CHARGE-THERMAL · 电量、PD 充电、温度、降频与低电保护

- 状态 `pending`，依赖 `P1-SLEEP-ALS`、`CPU-IRQ-CLOCK`、`STORAGE-FS-MEM`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `core-daily`。报告路径为 `sprints/<日期>/power-charge-thermal/REPORT.md`。
- 可与应用、传感器及多媒体并行，完整充电和夜间待机在 FIELD 验收。
- 输入为充电器、功率表、表面温度探头、板级限值和电量基准。
- 输出为电量、充电协商、温度、频率与恢复时间线。
- 完成条件为核对电压和充放电方向，20% 至 90% 每 10 个百分点采样，电量误差 ≤5 个百分点。PD 插拔 10 次均正确识别。300 至 600 秒负载下传感器缺读和异常掉电 0，3 轮升温降温均按阈值调频，超限 0，冷却后性能恢复 ≥90%。低电告警 2 次均先于受控关机，恢复后文档丢失 0。唤醒 100 次均成功，亮屏 P95 ≤1 秒。

### POWER-FAST-CHARGE · USB PD、QC、小米 67 W 秒充与 PPS 能力核验

- 状态 `pending`，依赖 `POWER-CHARGE-THERMAL`、`USB-OTG-PERIPH`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `core-daily`。报告路径为 `sprints/<日期>/power-fast-charge/REPORT.md`。
- 可并行核对原厂协议与硬件。每种电源单独测量，使用本机记录与外部协议分析仪同步取证。
- 输入为本机原厂充电曲线、板级限值、充电控制器与双电芯配置、原装 67 W 套装、PD 固定档和 PPS 电源、QC 电源、普通 5 V 电源、适配线缆及协议分析仪。
- 输出为充电协议与档位支持表、原厂同条件对照、握手报文和输入功率曲线、系统识别、充电泵、双电芯、温度保护、供电角色切换与异常恢复记录。
- 完成条件为USB PD 固定档、QC 及小米原装 67 W 秒充各完成真实快充协商。核验 PPS 的 APDO 与实际请求，原厂支持的 PPS 和其他快充档位全部适配。每种支持的快充协议插拔 ≥10 次，协商和系统识别正确率 100%。同电量、温度、负载及线缆下每种连续测量 ≥300 秒，输入平均功率 ≥原厂对应值的 90%。普通 5 V、能力不匹配、断电重连、锁屏唤醒、温控降档、USB 供电角色切换各 ≥3 次，恢复成功率 100%，误升压、反向供电异常、越限和异常重启均为 0。

## L4-SENSORS-USB · 传感器、GPS 卫星定位、实体按键与 USB-C 外设

### SENSORS-KEYS-ROTATE · 按键、加速度、陀螺仪、四向旋转与亮度

- 状态 `ready`，依赖 `P1-TOUCH-120HZ`、`P1-SLEEP-ALS`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `core-daily`。报告路径为 `sprints/<日期>/sensors-keys-rotate/REPORT.md`。
- 可与显示和 USB 开发并行，四向旋转与显示测试共用录像。
- 输入为方向参考、照度计、按键序列与触摸测试图。
- 输出为传感器轨迹、亮度曲线、旋转录像和坐标比对。
- 完成条件为音量、电源与组合截屏各 100 次短按及 10 次长按，重复与遗漏 0。加速度计六面各 60 秒重力误差 ≤0.05 g，陀螺仪三轴各旋转 90 度 10 次，积分误差 ≤3 度。四方向各 20 次画面和触点错位、拉伸、卡死 0，稳定 ≤500 ms。5 档照度往返 3 轮亮度单调，稳定 ≤3 秒。

<details>
<summary>查看 1 份证据与参考文件</summary>

- [sprints/20261214/elish-weather-display/REPORT.md](sprints/20261214/elish-weather-display/REPORT.md)

</details>

### LOCATION-GNSS · GPS 卫星定位、辅助定位与 Core Location

- 状态 `ready`，依赖 `P1-WIFI-AUTOJOIN`、`P1-APP-INSTALL`、`P1-SLEEP-ALS`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `core-daily`。报告路径为 `sprints/<日期>/location-gnss/REPORT.md`。
- 接收通路和系统定位服务可与传感器、无线网络并行开发。现场分别测量独立卫星定位和联网辅助定位。
- 输入为elish Wi-Fi 机型 GNSS 接收通路、固件和原厂实测清单，核对 GPS L1、北斗 B1I、GLONASS G1、Galileo E1 与 QZSS L1、开阔天空下的已知坐标点、同一坐标系的参考轨迹、可控网络及 Core Location 测试应用。
- 输出为GPS 及本机支持星座的接收、参与解算、时间戳与精度记录，独立定位和 A-GNSS 首次定位耗时、locationd、Core Location、地图定位、遮挡恢复、睡眠唤醒与权限变更的脱敏验收报告。
- 完成条件为核对本机 GNSS 硬件与固件。关闭网络并排除缓存位置、模拟位置和外接接收器，室外 GPS 冷启动和热启动各 ≥5 次，均有 GPS 卫星参与解算且 Core Location 返回本次启动后的坐标，首次定位最慢分别 ≤120 秒和 ≤30 秒。联网 A-GNSS 辅助定位 ≥5 次全部成功。连续步行 ≥300 秒，逐秒核对新位置，有效定位秒数占比 ≥95%，水平误差 P95 ≤15 米，地图定位成功 ≥3 次。遮挡后恢复、睡眠唤醒各 ≥5 次，重新定位最慢 ≤30 秒。授权、拒绝和撤销各 ≥10 次，越权回调、服务崩溃和公开记录中的精确位置均为 0。

### USB-OTG-PERIPH · USB-C 主从切换、存储、键鼠与声卡

- 状态 `ready`，依赖 `P1-APP-INSTALL`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `core-daily`。报告路径为 `sprints/<日期>/usb-otg-periph/REPORT.md`。
- 拔线前启动本机记录，恢复连接后导出，独立于传感器开发。
- 输入为USB-C 转接器、U 盘、键鼠、声卡和本机日志。
- 输出为主从状态、文件摘要、外设事件和音频计数。
- 完成条件为主从模式切换 30 次识别 ≤3 秒，供电冲突 0。文件应用挂载 U 盘，4 GiB 文件往返 5 次摘要一致，安全弹出失败 0。有线键鼠及声卡热插拔识别正常，按键和点击各 1000 次漏报 0，滚轮方向正确率 100%，声卡以 48 kHz 录放 300 秒欠载及溢出 0。

## L5-CAMERA-ENC · 硬件视频编码与前后置相机

### VIDEO-HWENC · Venus 硬件编码、录屏与推流

- 状态 `pending`，依赖 `P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `camera-enc`。报告路径为 `sprints/<日期>/video-hwenc/REPORT.md`。
- 与前后置镜头并行，连续十分钟由完整在场窗口或足时的自动窗口采集。
- 输入为标准帧、录屏和推流输入、参考解码器。
- 输出为硬编凭据、回解逐帧质量与资源记录。
- 完成条件为VideoToolbox 确认 Venus 硬编激活，H.264 与 HEVC 的 1080p30、1080p60 均可录制和回放。1080p30 连续 10 分钟回解成功率 100%，PSNR ≥35 dB，内存泄漏及驱动崩溃 0。

### CAM-REAR · 后置相机预览、对焦与拍照

- 状态 `pending`，依赖 `P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `camera-enc`。报告路径为 `sprints/<日期>/cam-rear/REPORT.md`。
- 与前置相机、视频编码并行。
- 输入为后置传感器、图卡和多距离目标。
- 输出为预览、对焦状态与照片方向记录。
- 完成条件为后置预览无绿屏或倒置，30 次对焦成功 ≥29 次，连续 20 次拍照成功率 ≥95%，照片方向错误 0，色彩正常。

### CAM-FRONT · 前置相机自拍与通话采集

- 状态 `pending`，依赖 `P2-ZEROCOPY-SCANOUT`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `camera-enc`。报告路径为 `sprints/<日期>/cam-front/REPORT.md`。
- 与后置相机、视频编码并行。
- 输入为前置传感器、光照参考与通话采集端。
- 输出为预览帧率、镜像和曝光、自拍与采集记录。
- 完成条件为720p 预览 10 分钟平均 ≥29 FPS，倒置 0，镜像与曝光正确。连续自拍 10 次均成功，视频通话采集卡死 0。

### CAM-CAPTURE-PHOTO · 镜头切换、录像、音画同步与图库

- 状态 `pending`，依赖 `CAM-REAR`、`CAM-FRONT`、`VIDEO-HWENC`、`AUDIO-SPEAKER-MIC`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `camera-enc`。报告路径为 `sprints/<日期>/cam-capture-photo/REPORT.md`。
- 等双摄、编码和音频通过后联测。
- 输入为前后镜头、同步声画源与照片集。
- 输出为切换录像、音画时标和图库原件比对。
- 完成条件为前后镜头切换 10 次均可保存，连续录像 300 秒音画偏差 ≤80 ms。相片和视频缩略图、回放与删除正常，500 张照片导入、检索、导出原件摘要错误 0。

## L6-APPS-GATE · 日常应用、隐私安全与发布检查

### P0-UPSTREAM-SYNC · 上游版本、依赖、补丁与每日检查

- 状态 `blocked`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 必需项目，执行方式 `offline`。报告路径为 `sprints/<日期>/upstream-sync/REPORT.md`。
- 已只读核验 20 个图形签名包和 10 组单变量对照，分别记录历史锁与当前补丁的差异。
- 输入为上游调查记录、构建目录、编译命令、补丁顺序和最终镜像。
- 输出为可复建的来源清单、依赖图、每日变更与冲突记录。
- 完成条件为逐项验证实际构建输入的来源、固定提交、共同祖先、双向提交数量、独立补丁与散列，未知构建来源 0。从干净目录重新获取并复建，核对签名、产物和缓存失效。每日自动跟踪组织、社区、分支、提交、PR、Fork 与依赖变动，记录重复、失效、冲突、适用性、风险与实测状态，缺失的检查可续查。
- 当前限制为本机 WSL 构建预留不足，整机冷复建和 Windows 每日全量巡检仍待验证。恢复预留并具备完整上游访问条件后重新检查。

<details>
<summary>查看 6 份证据与参考文件</summary>

- [sprints/20261218/upstream-sync/REPORT.md](sprints/20261218/upstream-sync/REPORT.md)
- [sprints/20261218/upstream-sync/replay.py](sprints/20261218/upstream-sync/replay.py)
- [sprints/20261218/upstream-sync/check-metal.py](sprints/20261218/upstream-sync/check-metal.py)
- [scripts/upstream/verify-profile.py](scripts/upstream/verify-profile.py)
- [scripts/upstream/watch.py](scripts/upstream/watch.py)
- [scripts/upstream/test-profile.py](scripts/upstream/test-profile.py)

</details>

### P0-HIL-PIPELINE · 真机任务队列、组件热更新与性能分析

- 状态 `done`，依赖 `CACHE-PACK`、`P0-WATCHDOG-AMFI`。
- 检查级别 `tier_2`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `upstream`。报告路径为 `sprints/20261216/live-upstream-cdc10/REPORT.md`。
- 输入为各模块实测任务、签名组件、设备时标和故障日志。
- 输出为可恢复的排队、并行构建和分析、更新凭据与逐次耗时。
- 完成条件为核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收。

<details>
<summary>查看 123 份证据与参考文件</summary>

- [sprints/20261216/live-upstream-cdc10/session.json](sprints/20261216/live-upstream-cdc10/session.json)
- [sprints/20261216/live-upstream-cdc10/REPORT.md](sprints/20261216/live-upstream-cdc10/REPORT.md)
- [sprints/20261216/live-upstream-cdc10/results.json](sprints/20261216/live-upstream-cdc10/results.json)
- [sprints/20261216/live-upstream-cdc10/pregate.json](sprints/20261216/live-upstream-cdc10/pregate.json)
- [sprints/20261216/live-upstream-cdc10/queue.jsonl](sprints/20261216/live-upstream-cdc10/queue.jsonl)
- [sprints/20261216/live-upstream-cdc10/status.json](sprints/20261216/live-upstream-cdc10/status.json)
- [sprints/20261216/live-upstream-cdc10/early/boot.log](sprints/20261216/live-upstream-cdc10/early/boot.log)
- [sprints/20261216/live-upstream-cdc10/early/first-open.json](sprints/20261216/live-upstream-cdc10/early/first-open.json)
- [sprints/20261216/live-upstream-cdc10/early/timing.json](sprints/20261216/live-upstream-cdc10/early/timing.json)
- [sprints/20261216/live-upstream-cdc10/early/requests.jsonl](sprints/20261216/live-upstream-cdc10/early/requests.jsonl)
- [sprints/20261216/live-upstream-cdc10/early/events.jsonl](sprints/20261216/live-upstream-cdc10/early/events.jsonl)
- [sprints/20261216/live-upstream-cdc10/early/before-boot.json](sprints/20261216/live-upstream-cdc10/early/before-boot.json)
- [sprints/20261216/live-upstream-cdc10/early/controlled.log](sprints/20261216/live-upstream-cdc10/early/controlled.log)
- [sprints/20261216/live-upstream-cdc10/early/online.json](sprints/20261216/live-upstream-cdc10/early/online.json)
- [sprints/20261216/live-upstream-cdc10/early/inventory-before.json](sprints/20261216/live-upstream-cdc10/early/inventory-before.json)
- [sprints/20261216/live-upstream-cdc10/early/replies/002.txt](sprints/20261216/live-upstream-cdc10/early/replies/002.txt)
- [sprints/20261216/live-upstream-cdc10/early/replies/003.txt](sprints/20261216/live-upstream-cdc10/early/replies/003.txt)
- [sprints/20261216/live-upstream-cdc10/early/early.png](sprints/20261216/live-upstream-cdc10/early/early.png)
- [sprints/20261216/live-upstream-cdc10/early/replies/022.txt](sprints/20261216/live-upstream-cdc10/early/replies/022.txt)
- [sprints/20261216/live-upstream-cdc10/early/replies/024.txt](sprints/20261216/live-upstream-cdc10/early/replies/024.txt)
- [sprints/20261216/live-upstream-cdc10/early/replies/025.txt](sprints/20261216/live-upstream-cdc10/early/replies/025.txt)
- [sprints/20261216/live-upstream-cdc10/boot.log](sprints/20261216/live-upstream-cdc10/boot.log)
- [sprints/20261216/live-upstream-cdc10/first-open.json](sprints/20261216/live-upstream-cdc10/first-open.json)
- [sprints/20261216/live-upstream-cdc10/timing.json](sprints/20261216/live-upstream-cdc10/timing.json)
- [sprints/20261216/live-upstream-cdc10/requests.jsonl](sprints/20261216/live-upstream-cdc10/requests.jsonl)
- [sprints/20261216/live-upstream-cdc10/events.jsonl](sprints/20261216/live-upstream-cdc10/events.jsonl)
- [sprints/20261216/live-upstream-cdc10/before-boot.json](sprints/20261216/live-upstream-cdc10/before-boot.json)
- [sprints/20261216/live-upstream-cdc10/telemetry.log](sprints/20261216/live-upstream-cdc10/telemetry.log)
- [sprints/20261216/live-upstream-cdc10/online.json](sprints/20261216/live-upstream-cdc10/online.json)
- [sprints/20261216/live-upstream-cdc10/replies/002.txt](sprints/20261216/live-upstream-cdc10/replies/002.txt)
- [sprints/20261216/live-upstream-cdc10/replies/003.txt](sprints/20261216/live-upstream-cdc10/replies/003.txt)
- [sprints/20261216/live-upstream-cdc10/startup.png](sprints/20261216/live-upstream-cdc10/startup.png)
- [sprints/20261216/live-upstream-cdc10/replies/030.txt](sprints/20261216/live-upstream-cdc10/replies/030.txt)
- [sprints/20261216/live-upstream-cdc10/replies/038.txt](sprints/20261216/live-upstream-cdc10/replies/038.txt)
- [sprints/20261216/live-upstream-cdc10/replies/040.txt](sprints/20261216/live-upstream-cdc10/replies/040.txt)
- [sprints/20261216/live-upstream-cdc10/replies/042.txt](sprints/20261216/live-upstream-cdc10/replies/042.txt)
- [sprints/20261216/live-upstream-cdc10/replies/044.txt](sprints/20261216/live-upstream-cdc10/replies/044.txt)
- [sprints/20261216/live-upstream-cdc10/replies/045.txt](sprints/20261216/live-upstream-cdc10/replies/045.txt)
- [sprints/20261216/live-upstream-cdc10/replies/047.txt](sprints/20261216/live-upstream-cdc10/replies/047.txt)
- [sprints/20261216/live-upstream-cdc10/replies/048.txt](sprints/20261216/live-upstream-cdc10/replies/048.txt)
- [sprints/20261216/live-upstream-cdc10/replies/049.txt](sprints/20261216/live-upstream-cdc10/replies/049.txt)
- [sprints/20261216/live-upstream-cdc10/replies/050.txt](sprints/20261216/live-upstream-cdc10/replies/050.txt)
- [sprints/20261216/live-upstream-cdc10/cold.png](sprints/20261216/live-upstream-cdc10/cold.png)
- [sprints/20261216/live-upstream-cdc10/replies/052.txt](sprints/20261216/live-upstream-cdc10/replies/052.txt)
- [sprints/20261216/live-upstream-cdc10/replies/055.txt](sprints/20261216/live-upstream-cdc10/replies/055.txt)
- [sprints/20261216/live-upstream-cdc10/replies/056.txt](sprints/20261216/live-upstream-cdc10/replies/056.txt)
- [sprints/20261216/live-upstream-cdc10/replies/057.txt](sprints/20261216/live-upstream-cdc10/replies/057.txt)
- [sprints/20261216/live-upstream-cdc10/replies/058.txt](sprints/20261216/live-upstream-cdc10/replies/058.txt)
- [sprints/20261216/live-upstream-cdc10/warm.png](sprints/20261216/live-upstream-cdc10/warm.png)
- [sprints/20261216/live-upstream-cdc10/replies/060.txt](sprints/20261216/live-upstream-cdc10/replies/060.txt)
- [sprints/20261216/live-upstream-cdc10/replies/061.txt](sprints/20261216/live-upstream-cdc10/replies/061.txt)
- [sprints/20261216/live-upstream-cdc10/restored.png](sprints/20261216/live-upstream-cdc10/restored.png)
- [sprints/20261216/live-upstream-cdc10/replies/064.txt](sprints/20261216/live-upstream-cdc10/replies/064.txt)
- [sprints/20261216/live-upstream-cdc10/replies/065.json](sprints/20261216/live-upstream-cdc10/replies/065.json)
- [sprints/20261216/live-upstream-cdc10/replies/066.json](sprints/20261216/live-upstream-cdc10/replies/066.json)
- [sprints/20261216/live-upstream-cdc10/replies/067.txt](sprints/20261216/live-upstream-cdc10/replies/067.txt)
- [sprints/20261216/live-upstream-cdc10/replies/068.txt](sprints/20261216/live-upstream-cdc10/replies/068.txt)
- [sprints/20261216/live-upstream-cdc10/replies/069.json](sprints/20261216/live-upstream-cdc10/replies/069.json)
- [sprints/20261216/live-upstream-cdc10/replies/070.txt](sprints/20261216/live-upstream-cdc10/replies/070.txt)
- [sprints/20261216/live-upstream-cdc10/settings.png](sprints/20261216/live-upstream-cdc10/settings.png)
- [sprints/20261216/live-upstream-cdc10/replies/072.txt](sprints/20261216/live-upstream-cdc10/replies/072.txt)
- [sprints/20261216/live-upstream-cdc10/replies/073.json](sprints/20261216/live-upstream-cdc10/replies/073.json)
- [sprints/20261216/live-upstream-cdc10/replies/074.txt](sprints/20261216/live-upstream-cdc10/replies/074.txt)
- [sprints/20261216/live-upstream-cdc10/replies/075.txt](sprints/20261216/live-upstream-cdc10/replies/075.txt)
- [sprints/20261216/live-upstream-cdc10/changed.png](sprints/20261216/live-upstream-cdc10/changed.png)
- [sprints/20261216/live-upstream-cdc10/replies/077.json](sprints/20261216/live-upstream-cdc10/replies/077.json)
- [sprints/20261216/live-upstream-cdc10/replies/078.txt](sprints/20261216/live-upstream-cdc10/replies/078.txt)
- [sprints/20261216/live-upstream-cdc10/replies/079.txt](sprints/20261216/live-upstream-cdc10/replies/079.txt)
- [sprints/20261216/live-upstream-cdc10/reset.png](sprints/20261216/live-upstream-cdc10/reset.png)
- [sprints/20261216/live-upstream-cdc10/replies/081.txt](sprints/20261216/live-upstream-cdc10/replies/081.txt)
- [sprints/20261216/live-upstream-cdc10/replies/082.json](sprints/20261216/live-upstream-cdc10/replies/082.json)
- [sprints/20261216/live-upstream-cdc10/replies/083.txt](sprints/20261216/live-upstream-cdc10/replies/083.txt)
- [sprints/20261216/live-upstream-cdc10/replies/084.txt](sprints/20261216/live-upstream-cdc10/replies/084.txt)
- [sprints/20261216/live-upstream-cdc10/replies/085.json](sprints/20261216/live-upstream-cdc10/replies/085.json)
- [sprints/20261216/live-upstream-cdc10/replies/086.json](sprints/20261216/live-upstream-cdc10/replies/086.json)
- [sprints/20261216/live-upstream-cdc10/replies/088.txt](sprints/20261216/live-upstream-cdc10/replies/088.txt)
- [sprints/20261216/live-upstream-cdc10/replies/090.txt](sprints/20261216/live-upstream-cdc10/replies/090.txt)
- [sprints/20261216/live-upstream-cdc10/replies/092.txt](sprints/20261216/live-upstream-cdc10/replies/092.txt)
- [sprints/20261216/live-upstream-cdc10/replies/094.txt](sprints/20261216/live-upstream-cdc10/replies/094.txt)
- [sprints/20261216/live-upstream-cdc10/transaction/apply.json](sprints/20261216/live-upstream-cdc10/transaction/apply.json)
- [sprints/20261216/live-upstream-cdc10/transaction/before-status.json](sprints/20261216/live-upstream-cdc10/transaction/before-status.json)
- [sprints/20261216/live-upstream-cdc10/transaction/before.json](sprints/20261216/live-upstream-cdc10/transaction/before.json)
- [sprints/20261216/live-upstream-cdc10/transaction/before.png](sprints/20261216/live-upstream-cdc10/transaction/before.png)
- [sprints/20261216/live-upstream-cdc10/transaction/clean.json](sprints/20261216/live-upstream-cdc10/transaction/clean.json)
- [sprints/20261216/live-upstream-cdc10/transaction/committed-status.json](sprints/20261216/live-upstream-cdc10/transaction/committed-status.json)
- [sprints/20261216/live-upstream-cdc10/transaction/committed.json](sprints/20261216/live-upstream-cdc10/transaction/committed.json)
- [sprints/20261216/live-upstream-cdc10/transaction/committed.png](sprints/20261216/live-upstream-cdc10/transaction/committed.png)
- [sprints/20261216/live-upstream-cdc10/transaction/companion.json](sprints/20261216/live-upstream-cdc10/transaction/companion.json)
- [sprints/20261216/live-upstream-cdc10/transaction/manifest.json](sprints/20261216/live-upstream-cdc10/transaction/manifest.json)
- [sprints/20261216/live-upstream-cdc10/transaction/manifest.sig](sprints/20261216/live-upstream-cdc10/transaction/manifest.sig)
- [sprints/20261216/live-upstream-cdc10/transaction/package.json](sprints/20261216/live-upstream-cdc10/transaction/package.json)
- [sprints/20261216/live-upstream-cdc10/transaction/restored-status.json](sprints/20261216/live-upstream-cdc10/transaction/restored-status.json)
- [sprints/20261216/live-upstream-cdc10/transaction/restored.json](sprints/20261216/live-upstream-cdc10/transaction/restored.json)
- [sprints/20261216/live-upstream-cdc10/transaction/restored.png](sprints/20261216/live-upstream-cdc10/transaction/restored.png)
- [sprints/20261216/live-upstream-cdc10/transaction/rollback.json](sprints/20261216/live-upstream-cdc10/transaction/rollback.json)
- [sprints/20261216/live-upstream-cdc10/transaction/verified.json](sprints/20261216/live-upstream-cdc10/transaction/verified.json)
- [sprints/20261216/live-upstream-cdc10/samples/active.json](sprints/20261216/live-upstream-cdc10/samples/active.json)
- [sprints/20261216/live-upstream-cdc10/samples/changed.json](sprints/20261216/live-upstream-cdc10/samples/changed.json)
- [sprints/20261216/live-upstream-cdc10/samples/cold.json](sprints/20261216/live-upstream-cdc10/samples/cold.json)
- [sprints/20261216/live-upstream-cdc10/samples/initial.json](sprints/20261216/live-upstream-cdc10/samples/initial.json)
- [sprints/20261216/live-upstream-cdc10/samples/inventory-after.json](sprints/20261216/live-upstream-cdc10/samples/inventory-after.json)
- [sprints/20261216/live-upstream-cdc10/samples/inventory-before.json](sprints/20261216/live-upstream-cdc10/samples/inventory-before.json)
- [sprints/20261216/live-upstream-cdc10/samples/off.json](sprints/20261216/live-upstream-cdc10/samples/off.json)
- [sprints/20261216/live-upstream-cdc10/samples/processes.json](sprints/20261216/live-upstream-cdc10/samples/processes.json)
- [sprints/20261216/live-upstream-cdc10/samples/registration.json](sprints/20261216/live-upstream-cdc10/samples/registration.json)
- [sprints/20261216/live-upstream-cdc10/samples/reset.json](sprints/20261216/live-upstream-cdc10/samples/reset.json)
- [sprints/20261216/live-upstream-cdc10/samples/springboard.json](sprints/20261216/live-upstream-cdc10/samples/springboard.json)
- [sprints/20261216/live-upstream-cdc10/samples/steady-87.json](sprints/20261216/live-upstream-cdc10/samples/steady-87.json)
- [sprints/20261216/live-upstream-cdc10/samples/steady-89.json](sprints/20261216/live-upstream-cdc10/samples/steady-89.json)
- [sprints/20261216/live-upstream-cdc10/samples/steady-91.json](sprints/20261216/live-upstream-cdc10/samples/steady-91.json)
- [sprints/20261216/live-upstream-cdc10/samples/steady-93.json](sprints/20261216/live-upstream-cdc10/samples/steady-93.json)
- [sprints/20261216/live-upstream-cdc10/samples/warm.json](sprints/20261216/live-upstream-cdc10/samples/warm.json)
- [sprints/20261216/live-upstream-cdc10/originals.json](sprints/20261216/live-upstream-cdc10/originals.json)
- [sprints/20261216/live-upstream-cdc10/build.log](sprints/20261216/live-upstream-cdc10/build.log)
- [sprints/20261216/live-upstream-cdc10/dag.log](sprints/20261216/live-upstream-cdc10/dag.log)
- [sprints/20261216/live-upstream-cdc10/recovery.json](sprints/20261216/live-upstream-cdc10/recovery.json)
- [sprints/20261216/live-upstream-cdc10/verified.json](sprints/20261216/live-upstream-cdc10/verified.json)
- [sprints/20261216/live-upstream-cdc10/packed.json](sprints/20261216/live-upstream-cdc10/packed.json)
- [sprints/20261216/live-upstream-cdc10/policy.json](sprints/20261216/live-upstream-cdc10/policy.json)
- [sprints/20261216/live-upstream-cdc10/signing.json](sprints/20261216/live-upstream-cdc10/signing.json)
- [sprints/20261216/live-upstream-cdc10/parallel.json](sprints/20261216/live-upstream-cdc10/parallel.json)
- [sprints/20261216/live-upstream-cdc10/analyze-history.json](sprints/20261216/live-upstream-cdc10/analyze-history.json)
- [sprints/20261216/live-upstream-cdc10/measurement.json](sprints/20261216/live-upstream-cdc10/measurement.json)

</details>

### APPS-MULTITASK · 日常应用、多任务、辅助功能、小组件和投屏

- 状态 `pending`，依赖 `P2-ZEROCOPY-SCANOUT`、`WIFI-PERF-ROAM`、`STORAGE-FS-MEM`、`SENSORS-KEYS-ROTATE`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_human`，测试包 `core-daily`。报告路径为 `sprints/<日期>/apps-multitask/REPORT.md`。
- 可与相机和蓝牙音频并行。
- 输入为应用清单、测试文档、输入法、辅助功能和投屏接收端。
- 输出为按场景记录应用状态、恢复时间、截图与文件摘要。
- 完成条件为Safari 50 页交互成功 ≥49 页，WebKit 20 轮上传下载与返回状态正确率 100%。1000 个文件操作差异 0，中英文输入 200 次选词无丢字，候选 P95 ≤100 ms。30 种快捷键各 5 次正确率 100%，授权复制各 20 次内容一致，拒绝后读取 0。50 次分屏缩放旋转无错位和焦点错误，100 次拖放摘要一致且取消无残留。100 次切换及解锁无编辑丢失，恢复 P95 ≤2 秒。画中画 30 次无中断或越界。50 个控件可朗读并激活，3 档字号各 20 页无关键按钮遮挡，10 个任务仅用键盘全部完成。桌面小组件无黑屏，天气显示并能刷新数据，局域网投屏连续 300 秒零崩溃。学习、办公、社交、影音、游戏各 4 款各执行 3 次核心流程，成功率 ≥98%，启动崩溃 0。异常恢复 20 次均到最近保存点，桌面不可用 ≤2 秒。

<details>
<summary>查看 2 份证据与参考文件</summary>

- [sprints/20261214/elish-weather-display/REPORT.md](sprints/20261214/elish-weather-display/REPORT.md)
- [sprints/20261213/ipados-use-ax/REPORT.md](sprints/20261213/ipados-use-ax/REPORT.md)

</details>

### SECURITY-PRIVACY · 锁屏、加密、应用隔离、权限与日志脱敏

- 状态 `pending`，依赖 `APPS-MULTITASK`、`LOCATION-GNSS`、`CACHE-PACK`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `release-gate`。报告路径为 `sprints/<日期>/security-privacy/REPORT.md`。
- 可与启动可靠性验证并行准备。
- 输入为隔离的测试应用、无个人信息的测试凭据与发布构型。
- 输出为访问结果、通知时差、权限决策及脱敏复核。
- 完成条件为30 次锁屏后未认证访问受保护页面成功 0。20 组凭据跨应用读取成功 0，重启解锁后原应用恢复率 100%。100 个文件锁定不可读、解锁后摘要一致率 100%，明文副本 0。相机、麦克风、定位授权、拒绝和撤销各 10 轮，越权访问 0。100 次跨容器访问均拒绝，卸载后私有残留 0。有效、失效及篡改签名各 10 份处理正确率 100%，调试例外 0。50 次锁屏通知误差 ≤5 秒，隐藏内容泄漏 0。发布构型默认关闭 EDB2 及调试端口，3 次日志导出无凭据或私人内容。

### CACHE-PACK · 增量缓存与镜像配方可复现

- 状态 `done`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- 必需项目，执行方式 `offline`，测试包 `release-gate`。报告路径为 `sprints/20261215/live-release-gate-cache03/REPORT.md`。
- 仅占用 build:wsl，可与单项真机采集并行。
- 输入为受控源码、依赖清单、构建配方与独占预留。
- 输出为两次重建的解包比对、缓存与配额记录。
- 完成条件为4 类变更逐项触发缓存失效，输入相同时连续 2 次命中。相同提交构建 2 次，解包权限、内容和隔离重建的段摘要差异 0，过期依赖及保护目录删除 0。缓存归属不明或依赖异常时停止构建，磁盘预留检查通过率 100%。

<details>
<summary>查看 5 份证据与参考文件</summary>

- [sprints/20261215/live-release-gate-cache03/session.json](sprints/20261215/live-release-gate-cache03/session.json)
- [sprints/20261215/live-release-gate-cache03/REPORT.md](sprints/20261215/live-release-gate-cache03/REPORT.md)
- [sprints/20261215/live-release-gate-cache03/results.json](sprints/20261215/live-release-gate-cache03/results.json)
- [sprints/20261215/live-release-gate-cache03/cache03.log](sprints/20261215/live-release-gate-cache03/cache03.log)
- [sprints/20261215/live-release-gate-cache03/cache03.json](sprints/20261215/live-release-gate-cache03/cache03.json)

</details>

### BOOT-STABILITY · 连续临时启动可靠性与硬件清单

- 状态 `pending`，依赖 `CACHE-PACK`、`P0-WATCHDOG-AMFI`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `hil_auto`，测试包 `release-gate`。报告路径为 `sprints/<日期>/boot-stability/REPORT.md`。
- 按单次启动分别取证，与其他驱动研发并行。
- 输入为同一带看门狗镜像、硬件清单和逐轮启动时标。
- 输出为20 轮启动与自动恢复凭据及硬件比对。
- 完成条件为同一候选镜像连续 20 次临时启动均进入桌面并自动回到 fastboot，桌面耗时 P95 ≤90 秒。处理器、内存、UFS、面板、电池、无线、相机、传感器 8 类逐项核实，未知型号注明来源，能力误报 0。

## M3-RELEASE · 综合检查、恢复、安装、升级与七天脱机验收

### AUDIT · 六条工作线与发布候选综合检查

- 状态 `pending`，依赖 `REL-BANGDREAM-120`、`BT-AUDIO-COEX`、`AUDIO-SPEAKER-MIC`、`POWER-CHARGE-THERMAL`、`POWER-FAST-CHARGE`、`USB-OTG-PERIPH`、`CAM-CAPTURE-PHOTO`、`BOOT-STABILITY`、`SECURITY-PRIVACY`、`P0-UPSTREAM-SYNC`、`P0-UPSTREAM-GFX`、`P0-UPSTREAM-CORE`、`P0-HIL-PIPELINE`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `build:wsl`。
- 必需项目，执行方式 `offline`，测试包 `release-gate`。报告路径为 `sprints/<日期>/audit/REPORT.md`。
- 汇总全部必需分支后进入人工发布。
- 输入为六条工作线的验收报告、构建配方与发布候选。
- 输出为逐项复核记录、构建摘要与发布检查凭据。
- 完成条件为对已记录的 49 项逐一复核，Stage 1、2、3 适用检查全部通过，阻断 0，未审查变更 0，发布候选默认开放调试接口 0。

<details>
<summary>查看 1 份证据与参考文件</summary>

- [sprints/20261212/rel-bangdream-120/REPORT.md](sprints/20261212/rel-bangdream-120/REPORT.md)

</details>

### RECOVERY-BACKUP · 救援入口、用户数据备份与恢复

- 状态 `blocked`，依赖 `AUDIT`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `manual_release`。报告路径为 `sprints/<日期>/recovery-backup/REPORT.md`。
- 输入为获准的数据范围、救援入口与恢复介质。
- 输出为加密备份校验和恢复演练记录。
- 完成条件为早期启动、用户空间各 3 次失败均在看门狗期限内恢复 fastboot。全量和增量备份各 2 轮，解密校验错误 0，错误密码读取 0。2 次恢复文件摘要、权限及应用记录匹配率 100%，损坏备份拒绝率 100%。
- 当前限制为由所有者确认持久数据备份范围和恢复操作。

### INSTALL · 持久安装与脱机冷启动

- 状态 `blocked`，依赖 `RECOVERY-BACKUP`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `manual_release`。报告路径为 `sprints/<日期>/install/REPORT.md`。
- 输入为明确批准的目标分区、发布镜像、救援镜像和恢复凭据。
- 输出为安装记录、10 次冷启动和用户数据比对。
- 完成条件为10次无主机冷启动成功，救援入口验证3次成功，用户数据差异0。
- 当前限制为持久刷写前逐项确认所有者授权、目标分区、回退镜像及救援入口。

### UPGRADE-REVERT · 升级、恢复旧版与更新中断恢复

- 状态 `blocked`，依赖 `INSTALL`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `manual_release`。报告路径为 `sprints/<日期>/upgrade-revert/REPORT.md`。
- 输入为获准的版本组合、测试数据和救援介质。
- 输出为版本转换记录、故障恢复时间与数据摘要。
- 完成条件为升级 3 次后版本正确，1000 项数据丢失 0。3 次恢复旧版均能启动，每次 ≤30 分钟，数据摘要错误 0。预检、暂存、切换三个阶段发生中断后均能恢复，已确认写入丢失 0。
- 当前限制为由所有者主持持久升级、旧版恢复与更新中断验证。

### FIELD · 连续七天脱机主力使用

- 状态 `blocked`，依赖 `UPGRADE-REVERT`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `manual_release`。报告路径为 `sprints/<日期>/field/REPORT.md`。
- 输入为同一发布候选、设备端记录工具与日用场景清单。
- 输出为每日使用记录、长时负载与夜间待机、续航和故障清单。
- 完成条件为连续 7 天每天亮屏 ≥4 小时，每日学习、办公、通话、影音和游戏各 ≥20 分钟，内核崩溃、异常重启、数据丢失和主机救援均为 0。八核连续 30 分钟交互线程就绪延迟 P99 ≤5 ms，中断服务 P99 ≤2 ms，丢失 0，服务异常重启 0。时钟 2 小时漂移 ≤200 ms，无倒退。3 档负载各 15 分钟表面温差 ≤3 摄氏度，传感器缺读 0。充电 20% 至 80% ≤120 分钟，越限 0。影音、学习、办公按 2 比 1 比 1 循环，满电至 10% ≥8 小时，异常关机 0。连续 3 夜每夜 8 小时耗电 ≤5 个百分点，异常唤醒 ≤2 次，闹钟遗漏 0。麦克风 48 kHz 录制 30 分钟缺样 0，信噪比 ≥40 dB。视频播放 60 分钟音画差 P95 ≤50 ms，丢帧率 ≤0.5%。录像 15 分钟音画差 ≤80 ms。USB 声卡 48 kHz 录放 30 分钟欠载与溢出 0。2.4 GHz 和 5 GHz 各 30 分钟平均下行分别 ≥30、150 Mbps，断连 0。蓝牙音乐 60 分钟中断 0，左右声道正确率 100%。并发下载 30 分钟断音 0，吞吐保持 ≥75%。双向音视频 30 分钟单程延迟 P95 ≤350 ms，异常结束 0。1080p 投屏 30 分钟断开 0，延迟 P95 ≤250 ms。60 分钟办公切换 30 次，通话掉线和编辑丢失 0。断网 2 小时编辑 50 项，恢复连接后重复提交及丢失 0。游戏 60 分钟末段有效帧率 ≥首段 90%，热关机和输入失效 0。
- 当前限制为由所有者亲自完成七天脱机使用并提供设备端时间线。

### DAILY · 机身全功能与主力日用签收

- 状态 `blocked`，依赖 `FIELD`。
- 检查级别 `tier_2`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 必需项目，执行方式 `manual_release`。报告路径为 `sprints/<日期>/daily/REPORT.md`。
- 输入为同一候选全部必需项报告和限制清单。
- 输出为所有者签收、版本摘要与机型及服务限制说明。
- 完成条件为同一候选构建必需场景复验通过100%，未解决严重故障0，连续7天使用记录完整，限制披露率100%，必需节点中未完成数0，附可选及SKU限制逐项状态清单。
- 当前限制为等待同一候选的全部前置验收和所有者签收。

## OPT-LIMITS · 选配外设、专项应用、云服务与硬件限制

### OPT-ACCESSORIES · Pogo 键盘、灵感触控笔、防误触与磁吸保护盖

- 状态 `blocked`，依赖 `P1-SLEEP-ALS`、`SENSORS-KEYS-ROTATE`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 可选项目，执行方式 `hil_human`。报告路径为 `sprints/<日期>/opt-accessories/REPORT.md`。
- 输入为匹配的键盘、触控笔与保护盖。
- 输出为逐项配件识别与输入记录。
- 完成条件为键盘 30 次热插拔均识别，1000 键丢失 0。100 笔轨迹中断 0，压力等级 ≥64。30 分钟落掌误触 ≤1 次，漏笔 0。保护盖开合 50 轮误唤醒 0，闭合熄屏 ≤1 秒。
- 当前限制为需备妥对应的选配硬件。

### OPT-PRO-APPS · Office、PDF、网课、邮箱与专用网络

- 状态 `blocked`，依赖 `APPS-MULTITASK`。
- 检查级别 `tier_1`，模型 `auto/deepseek-v4.1-flash`，资源锁 `board:551038f4`、`windows:hil`。
- 可选项目，执行方式 `hil_human`。报告路径为 `sprints/<日期>/opt-pro-apps/REPORT.md`。
- 输入为获准的专项应用、账号、文档和网络。
- 输出为文件往返、应用交互与网络连接记录。
- 完成条件为PDF 重开 100 处批注误差 ≤2 像素，翻页 P95 ≤300 ms。网课 90 分钟记录 30 条笔记丢失 0，卡顿 ≤2 次。文档导出重开缺页、缺字和图片丢失 0。表格 100 组公式相对误差 ≤0.000001，重算 ≤3 秒。幻灯片播放 2 轮空白页 0，切页 P95 ≤500 ms。20 封邮件收发成功率 100%，附件摘要差异 0。VPN 重连 10 次路由正确率 100%，域名泄漏 0。门户认证 5 次均恢复 HTTPS。
- 当前限制为专项账号、通信与企业网络环境需另行提供和授权。

### OPT-APPLE-CLOUD · Apple ID、App Store、APNs 与 iCloud

- 状态 `blocked`，依赖 `SECURITY-PRIVACY`。
- 检查级别 `tier_1`，模型 `auto/gpt-6.3-astra`，资源锁 `board:551038f4`、`windows:hil`。
- 可选项目，执行方式 `hil_human`。报告路径为 `sprints/<日期>/opt-apple-cloud/REPORT.md`。
- 输入为官方认可的设备资格、测试账号及服务授权。
- 输出为服务资格、各功能实测状态与限制说明。
- 完成条件为使用获准的官方服务完成 3 轮登录、重启保持和退出，退出后旧会话可用数 0。5 款应用下载、更新与卸载全部成功。100 条锁屏推送 60 秒内到达 ≥99 条，重复 0。100 项双向同步，10 次冲突原件丢失 0。
- 当前限制为受官方设备认证和云端授权条件限制，发布时逐项披露。

### SKU-UNSUPPORTED · 蜂窝基带与 Apple 安全硬件支持的生物认证

- 状态 `blocked`，依赖 `P0-REPO-UNIFY`。
- 检查级别 `tier_0`，模型 `auto/deepseek-v4.1-flash`，资源锁 `build:wsl`。
- SKU限制项目，执行方式 `offline`。报告路径为 `sprints/<日期>/sku-unsupported/REPORT.md`。
- 输入为elish Wi-Fi 机型与硬件清单。
- 输出为蜂窝与安全硬件限制说明。
- 完成条件为核对机型和安全硬件清单，逐项披露缺少的能力，保持硬件限制状态。蜂窝基带与受支持生物认证仅能在具备相应硬件的机型验收。
- 当前限制为本机型缺少蜂窝基带及受支持的 Apple 生物认证硬件。

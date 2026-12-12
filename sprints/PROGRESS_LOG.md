# UniXNU-elish Progress Log

## [2026-12-12T04:18:00+09:00] P0-REPO-UNIFY — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS (12 nodes, Markdown synchronized)`)
- **Main Commits**: `253be03` (fence tri-state), `3dccc9e` (`open-app`), `9dd1256` (Wi-Fi autojoin) all verified in `main`; unified build recipe and evidence landed in `d39bb68`.
- **WSL2 Build Root (`/home/misaka/workspace/unixnu-elish-build`)**: Cleaned from `93.29 GiB` down to `7.62 GiB` (`du -sh`: `7.9G`, `< 10 GiB`).
- **Image Artifact**: `.local/images/unify-fence/unify-fence-debug-hil.img`
  - **Size**: `324,460,544` bytes
  - **SHA-256**: `60c9cdc88127099d40673174199512cf40c892558fd0f53826e74da1dd3bd077`
  - **Verification**: Android boot magic `ANDROID!`, Mach-O `cffaedfe` at `0x1000` (kernel SHA-256 `2d3f499371a9e3c635e75e5129cd88bfb0f913f79b8cc32373b536d7e3eb921d`), `[c3-fence]` at `0x191c5b` (2 lines), `publishFenceProgress` (2 lines), `-debug-hil` watchdog suffix verified.
- **Evidence**: `sprints/20261212/p0-repo-unify/REPORT.md`, `verification.txt`, `disk.txt`, `manifest.json`, `build-log.txt`.

## [2026-12-12T05:06:00+09:00] P0-WATCHDOG-AMFI — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **AMFI Boot-Args A/B Root Cause**: `sprints/20261212/p0-watchdog-amfi/ab-probe.log` (`run_ab_probe.py`)
  - **S1** (`edb25-amfi-debug-hil.img`): `+15.0s` 枚举 `1209:0001 (CDC)` 并稳定响应 `EDB2 ping`（`buf_len=19519`）。
  - **S2** (`edb25-hot-args-debug-hil.img`, 含 `cs_enforcement_disable=1`): `+15.1s` 离开 `18d1:d00d` 后至 `150.7s` 超时无 CDC 枚举，确认 `cs_enforcement_disable=1` 导致卡死并已从 `scripts/build-debug-hil.sh` 与 `scripts/wsl/debug-hil-build.sh` 剥离。
- **Early Watchdog Verification**: `sprints/20261212/p0-watchdog-amfi/early-watchdog.patch` & `early-wdt-test.log` (`run_wdt_and_fence.py`)
  - 将看门狗提前至 `EARLY_BOOT` 初始化后，`watchdog-hang-test-debug-hil.img` 在 `+15.4s` 脱离 fastboot 并于 **`+73.8s`** 自动复位回到 `fastboot 18d1:d00d`（`551038f4`，`WDT_RETURNED_TO_FASTBOOT`）。
- **Evidence SHA-256**:
  - `sprints/20261212/p0-watchdog-amfi/ab-probe.log`: `321185a4dba3f52a5d1a5e05d89b324c734138b5c5ec0fba00f2d09ac1a8a69e`
  - `sprints/20261212/p0-watchdog-amfi/early-watchdog.patch`: `9b06262d4e1852483bd35bc168311769b6d072ff1c2dd08e6a4002355d283ebc`
  - `sprints/20261212/p0-watchdog-amfi/early-wdt-test.log`: `0d408ff7f0af0e29dc5e23f437e10e45043cc3c401f03ba183d4c40417570638`
  - `sprints/20261212/p0-watchdog-amfi/run_ab_probe.py`: `8f9242d0719f5fb679e06d0b1472a634cb53827b08f679439166c8e4c2b041f1`
  - `sprints/20261212/p0-watchdog-amfi/run_wdt_and_fence.py`: `727e62f75b5aa9f5f626103737923ff04e48a557fec9e05d52f0b8eb8300547c`

## [2026-12-12T05:38:00+09:00] P1-FENCE-DISPLAY — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Image Artifact**: `p1-all-debug-hil.img` (SHA-256 `1a7f60bc6fbbd0751aba2be3796167d0cc7306df4e17f297fc129426232b9c83`)
- **Display & Screenshot**: `sprints/20261212/p1-fence-display/desktop.png` (`800x1280`, `1,379,789` bytes, `1280/1280 = 100.00%` valid non-black pixel rows)
- **Telemetry**:
  - `[c3-gui]` / `[c3-display]`: `clients=10 client_pid=253 validation=39 accepted=39 rejected=0 retired=39 direct=39 failures=0`
  - `[c3-fence]`: `reads/s=0 s0=2 s1=0 bad=0 sub=7/7 pub=6 refused=0`
- **Evidence SHA-256**:
  - `sprints/20261212/p1-fence-display/desktop.png`: `01d9f5c825fbb8c35ed309cbca7f6ff7a9d7d991fd84aed9dc313e661ce48d6d`
  - `sprints/20261212/p1-all/console.log`: `87de2d3e6c5561039f84431f35f76a6a07db4d700e3e229eba8bc42e181c09b0`
  - `sprints/20261212/p1-all/console_live.log`: `0dbdec4c461d327693e2129f1230d8bd8519ec43344a0a11606478db22a987a8`
  - `sprints/20261212/p1-all/klog_1.txt`: `dafd94b8bc4ecb02837dec12c5e5db8fffef1dd1917edd2805febd358933a411`

## [2026-12-12T05:38:00+09:00] P1-WIFI-AUTOJOIN — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Images & PCIe/MSI**:
  - `p1-all-debug-hil.img`: `1199` MSIs, vectors `0060407f`, DMA failures `0`
  - `p1-combo-debug-hil.img` (`7ce96765...`): `4906` MSIs, vectors `006040ff`
- **Association, DHCP & HTTPS**:
  - `wlan0` associated (`5220 MHz`, `rssi -34`), DHCP `en0 192.168.1.92`, `ping` OK
  - `in dns 11 tcp 273 syn-ack 17`; background daemons (`rapportd`, `geod`) established multiple `443` HTTPS connections
- **Evidence SHA-256**:
  - `sprints/20261212/p1-wifi-autojoin/console.log`: `924145e9a31b1a9968ae3a7980eee1c55306bbc3819b7b84806197899d0b4c31`
  - `sprints/20261212/p1-wifi-autojoin/ifconfig.txt`: `2d03b9eaf17a9690fbd31b02173b2691c4919f930cbe417f010207fba13d71a1`
  - `sprints/20261212/p1-all/ifconfig.txt`: `ca3606551ad15b3411f4d11621040c03ec5dadb3652b357c109b88200be1c9c8`
  - `scripts/wsl/debug-hil-build.sh`: `d67ab23ed49f2112892059fa2fb749f0adf66158bff5dcdfa0c3f113bd60cd62`

## [2026-12-12T06:20:00+09:00] P1-TOUCH-120HZ, P1-APP-INSTALL, P1-SLEEP-ALS — Done (p1-all-v4 & p1-all-v5)
- **Status**: `P1-TOUCH-120HZ`, `P1-APP-INSTALL`, `P1-SLEEP-ALS` -> `done`; `P1-AUDIO-V3` -> `pending` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Build Artifacts**:
  - `p1-all-v4` (`a1c2ae69...`): `p1-v4-probe` & `p1-v4-touch-stress` (`sprints/20261212/p1-v4-touch-stress/settings_tap.png` Settings tap verified)
  - `p1-all-v5` (`p1-all-v5-debug-hil.img`, SHA-256 `6fd10a1fcd346398e8c4fcc816cfa84adb98070fe4b8cbf54605a9844f1f2c7c`): `p1-v5-probe`
- **Node Completions**:
  - **P1-TOUCH-120HZ (`done`)**: `n=1082`, `max_us=1371`, `bins=769/285/16/9/3/0/0/0` (`p50<=125us`, `p95<=250us`, `p99<=500us`), `gaps=0`, `overflow=0`, `hid_err=0`, `tap ok`, `swipe ok` (`sprints/20261212/p1-v5-probe/console.log`, `sprints/20261212/p1-v4-touch-stress/settings_tap.png`).
  - **P1-APP-INSTALL (`done`)**: `.local/dag-bangdream/elish_install_tcp.py` (`f23e593325d58385b1bca99a115447eb1d2e135a70e68c2fba2575954b69aab5`), `bangdream-bundle.tar.gz` (`125,962,860 B`, `580 files / 28 dirs / 507,840,259 B`), `open-app com.bilibili.star` PID `255`, survived reboot into `p1-v3-probe`, clean `rm-rf` + `ls-rebuild-apps` uninstall (`has_bilibili=False`, `sprints/20261212/p1-app-install/`, `sprints/20261212/p1-v3-probe/`).
  - **P1-SLEEP-ALS (`done`)**: 5x `key power 100` sleep/wake cycles recovered `pong pid=58` & `en0 192.168.1.92` (`uptime_ms=152865->174606`), `ElishAmbientLight` (`registry_id=0x10000019c`), `[c3-backlight] KTZ8866 id=0x21 ... brightness=1010/1110 verified` (`sprints/20261212/p1-v5-probe/`).
  - **P1-AUDIO-V3 (`pending`)**: `T970Adsp` + `T970Sensors` coexistence fixed (`APR ready=1`, `8x CS35L41 configured=1`, `CoreAudio host clock rc=0x0`, `TERT_TDM bclk=12288000`); remaining: `WCD938x ADC1 board setup failed step=7 detail=0x70` + active playback `stream[3]/[4]`.
## [2026-12-12T07:35:00+09:00] P1-AUDIO-V3 — Speaker Stream Pass, Mic Blocker Remains (p1-all-v6)
- **Status**: `pending` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Image Artifact**: `p1-all-v6-debug-hil.img` (SHA-256 `f48cd68af7c494c788342fac78ca7b0d31b0cbb6dd37d4cc94c1a423fd4a09ee`)
- **Speaker Stream Pass**:
  - `[c3-audio-stream] stream[3]=791 stream[4]=791 out_late=0 peak=4334/4334`
  - `CoreAudio host clock rc=0x0`, `TERT_TDM bclk=12288000`, `8x CS35L41 DEVID=0x35a40 configured=1`
- **Remaining Mic Blocker**:
  - `[c3-audio-mic] swr bank=1 status=0x606 fifo=0x0`
  - `WCD938x ADC1 board setup failed step=7 detail=0x120`
- **Evidence SHA-256**:
  - `sprints/20261212/p1-v6-probe/console.log`: `7f12a78a6ac4685473899e9369ef5c49b8c7fb626825de11107703e86e6fc86f`
  - `sprints/20261212/p1-v6-probe/klog_audio.txt`: `38844bc5b4cb06ce807b5b59453a734a595b4c54fd9fb18d54f214c4ab0c4c13`
## [2026-12-12T08:00:00+09:00] P1-AUDIO-V3 — Done (p1-all-v7)
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Image & Patch Artifacts**:
  - `p1-all-v7-debug-hil.img` (SHA-256 `bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133`)
  - `wifi-ajfix-p1-all-v7.patch` (SHA-256 `96f61231e51e7fa48821501b52530d8eea3133ccdb9730d710f41c9d2f69ebfa`)
- **Audio Output & Mic Capture Verification**:
  - `[c3-audio-mic] verified capture periods; input ready`
  - `[c3-audio-stream] stream[3]=810 stream[4]=806 out_late=0 peak=4244/4244`
  - `[c3-adsp] PAS 1 ... glink channel=apr_audio_svc up=1`, `APR ready=1`
  - `8x CS35L41 DEVID=0x35a40 configured=1`, `CoreAudio host clock rc=0x0`, `TERT_TDM bclk=12288000`
- **Evidence SHA-256**:
  - `sprints/20261212/p1-v7-probe/console.log`: `e50b10d89570928afb289d8074a7cc5f5998664207f6c652fcd4cf167403bce7`
  - `sprints/20261212/p1-v7-probe/klog_audio.txt`: `43347fecc50766c8332e3c5a263cedc0d66dbebe9138f74a2b53ee249c415ceb`

## [2026-12-12T13:32:00+09:00] P2-DISPLAY-120HZ / P2-ZEROCOPY-SCANOUT / P2-VIDEO-HWDEC Prep (p2-v3-fling & Venus FW)
- **Status**: `P2-DISPLAY-120HZ` `pending` (display pacing blocker); `P2-ZEROCOPY-SCANOUT` HIL checks passed (blocked in DAG only by `P2-DISPLAY-120HZ` dependency); `P2-VIDEO-HWDEC` `pending` (13 `venus.*` firmware files extracted on WSL2)
- **Image & Patch Artifacts**:
  - `.local/images/p2-v3/p2-v3-debug-hil.img` (199,307,264 B, SHA-256 `87e1d4f7b34c5af747363723289608ae4d8407eea28904f5ce0c5220d40905f6`)
  - `wifi-ajfix-p2-v1.patch` on WSL2 (477,052 B, SHA-256 `ba2551109ff12c4eb0cb08fe16cf72273b8b46c915a36b6f7a7b247b421f1fbf`)
- **`p2-v3-probe` & `p2-v3-fling` HIL Readings**:
  - Hardware 120 Hz confirmed via `[c3-dpu-timing]`: `hsync=0x3b20014 vper=0x27cfac tot=0xac503b1` (`vtot=2758`, `vsync hz=120`)
  - Zero-copy scanout (`p2-v3-fling`): `direct` `3 -> 139`, `copied=0`, `failures=0`, 0 GPU/SMMU faults (`[c3-gpu-fault] f=0`), `prefs_scroll.png` `58.84%` non-black
  - Pacing (`p2-v3-fling`, 25 rapid swipes `dur_ms=100`): `[c3-display-pace] frames=135 mean_us=41131 on_time=1/18 (5.56%) missed=17 (94.44%)`, no `[c3-display-pace-burst]` emitted; `latch_max=8890 latch_sum=655708` (~4.86 ms avg)
- **Venus Firmware (`LAPTOP-MISAKA` WSL2)**:
  - Extracted 13 `venus.*` files (942,764 B) from `OS1.0.2.0.TKYCNXM` into `/home/misaka/workspace/unixnu-elish-build/.cache/venus-fw/extracted/` (`venus.mdt` 8,220 B, SHA-256 `2071cea28950b6b5621154fd43756b989b57ba38cffb3951f7dbd2c02413b130`)
- **Evidence SHA-256**:
  - `sprints/20261212/p2-v3-fling/c3_metrics.txt`: `af93dac16e4ddfb3a25da055e50b689fb697823f191ce079fac73bd2105556a5`
  - `sprints/20261212/p2-v3-fling/prefs_scroll.png`: `a49079b9c1574ad6bb7aad3df2ed1011b1d8dbefb9051eb93da8a2a4d24a847a`
  - `sprints/20261212/p2-v3-probe/c3_metrics.txt`: `fb0c2f4b5831c7a8999e09859b676cfb9e0458dc6ffe5e23dd23ee9e5ad9952d`

## 2026-12-12 18:10:33 UTC+08:00 · REL-BANGDREAM-120 · BLOCKED

- PASS。带看门狗的 `p2-v11-debug-hil.img` 两次临时启动，分别在 18:02:41 和 18:10:33 确认 `551038f4` 返回 fastboot。游戏包读回一致，重启后保留注册。第二次测试 PID 262 的 150 次采样一致。
- FAIL。300.500449 秒内显示完成 4,355 帧，14.4925 FPS，平均间隔 68,991 微秒，p99 为 266,103 微秒。两张解锁过渡画面之后的 148 张截图全黑，未出现登录界面。
- BLOCKED。三款音游十指触控和 BGM 联合测试缺少应用，30 分钟混合负载缺少连续实测。两个直接前置节点仍未完成。发布清单验证 89/91，`tier_2` 缺少 Stage 1 报告及构建来源证明，仓库门禁测试 40/41 通过。
- [验收报告](20261212/rel-bangdream-120/REPORT.md)、[真机串口](20261212/rel-bangdream-120/bd11-02/telemetry.log)、[进程与帧统计](20261212/rel-bangdream-120/bd11-02/results.json)、[采样录像](20261212/rel-bangdream-120/bd11-02/launch.mp4)。

## 2026-12-12 19:26:44 UTC+08:00 · REL-BANGDREAM-120 黑屏复测 · BLOCKED

- PASS。两次复测均记录到同一游戏进程连续运行 300 秒。三次新增临时启动均恢复 fastboot，最后核对产品 `elish`、序列号 `551038f4`、USB `18d1:d00d`。
- FAIL。原始 14.4925 FPS 统计全局显示交换。[原始窗口](20261212/rel-bangdream-120/bd11-02/timing.json)平均等待 GPU 完成 56.87 毫秒。[bd12](20261212/rel-bangdream-120/bd12-direct/results.json) 和 [bd13](20261212/rel-bangdream-120/bd13-direct/results.json) 分别为 15.4243 和 15.3591 FPS。各有 166/170 张截图全黑，独立扫描各有 539/541 组 RGB 全零，未出现登录画面。bd13 逐帧编号异常，保留原始顺序，校验失败。
- BLOCKED。[对照日志](20261212/rel-bangdream-120/unity/pid-495.log)中 Unity 报告 Null Device，[原测试](20261212/rel-bangdream-120/unity/pid-262.log)已打开 Adreno 650。运行时主数据错误和黑屏的因果关系未确定。工作区限额、发布预检和联合负载要求见[验收报告](20261212/rel-bangdream-120/REPORT.md)。

## 2026-12-12 23:54 UTC+08:00 · 邦多利音频与启动检查

- [原始事件复核](20261212/rel-bangdream-120/bd17/timeline-audio.json)匹配 1,000 条日志。四次游戏启动均出现 CoreAudio 启动错误。唯一的 HTTP 502 晚于对应的主数据加载错误。
- [bd17](20261212/rel-bangdream-120/REPORT.md)使用与 P1 播放镜像一致的音频插件，已核对 328 个构建输入、79 个 XNU 补丁和 10 个内核函数。Stage 1 仍有 50 项阻断，未启动新镜像。
- [P2 测量记录](20261212/p2-elish/REPORT.md)保留两轮竖屏连续动画的 120 Hz 数据及横屏、滑动与解码的未达标结果。

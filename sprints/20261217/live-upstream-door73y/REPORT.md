# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73y`，日期 `20261217`。
- 提交 `46b7460465fb22f1cf7e9a5db6a384c6df2e8f4b`。
- 会话 SHA-256 `aac1f5605d3b65c8f33f1593c6a778aa0c9d862033b72c8eb82d1c8c17506704`。
- 镜像 `.local/images/door-73fetch/door-73fetch-debug-hil.img`。
- 镜像 SHA-256 `d740ea10d2004568bb5deee15259521abf5a5c0cd791158ab12933b8abb891c5`。
- 单次窗口至多 900 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 原神开门动画使用 R45 的 900 秒看门狗，确认画面出现后连续观测 300 秒，分别记录游戏渲染帧、合成帧和面板刷新次数。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

原生画布极高预设，独立诊断连续 300.574 秒内完成 6896 帧，平均 22.943 FPS。

原神 7.3.0（1277），162 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.898 秒后核实自动返回 fastboot。

进程 547 在串口窗口内完成 6896 帧。最后一帧到窗口结束间隔 0.030 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 4831479086 至 4863479086 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。23.22 FPS，GPU 均值 32.864 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 6.678 毫秒。

锁屏在固定行出现黑块，400 × 640 的画面包含 1170 个灰度为零的像素，door73x 对应截图为 0 个。桌面同样出现破损，退出游戏后在两种截图尺寸下仍可见。

前台为桌面时发现原神进程 358，该进程没有游戏完成事件。初次采集退出。核实桌面与应用信息后结束后台进程，重新打开原神，独立计时。剩余看门狗窗口不足，未进行热启动复测。

合成每秒 22.943 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 131.906 毫秒。

1% Low 和 0.1% Low 分别为 13.518 和 10.399 FPS。帧时间 P50、P95、P99 分别为 44.170、54.139、65.199 毫秒。GPU 平均时间 32.903 毫秒，调度等待均值 15.231 毫秒。

进程 547 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 32.419、20.370 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73fetch/door73y/pregate.json` 的 SHA-256 为 `d0ae4da6c2514cc159e10b123057ae971f6c8e772a8174449d84a0df5f27b994`。
- `.local/gfx-hil/door73y/console.log` 的 SHA-256 为 `a2b26c8aa8cf84e6a4d51fad4e3450afea1e4b24acd796c8fb09fe5af494f074`。
- `.local/gfx-hil/door73y/boot.log` 的 SHA-256 为 `d415b59c462a983dd86c59364ed2c28539bf0542bae5370daed820fbc0505d63`。
- `.local/gfx-hil/door73y/timing.json` 的 SHA-256 为 `c66930c5cfec563157d89c99880f26e75ba7ddae862a2555afd63664a5b67055`。
- `.local/gfx-hil/door73y/result.json` 的 SHA-256 为 `fe5356786870c3288d7fb1f91165011d528ad6bf0c354408cce648faf631b416`。
- `.local/gfx-hil/door73y/metrics.json` 的 SHA-256 为 `29621d79fb677c8d34842925369036504a091ca18be0318939db9ec9618d049b`。
- `.local/gfx-hil/door73y/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73y/requests.jsonl` 的 SHA-256 为 `599c8a06e0f51b9ff3961314be4f8e46c3472ee5bf81af2af21f97ecfcfab7cc`。
- `.local/gfx-hil/door73y/door-samples.jsonl` 的 SHA-256 为 `51c62dcad13caa203d742dd4f737c310ec98630a7c8b7d43ff12979e024b0af1`。
- `.local/gfx-hil/door73y/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73y/door-window.json` 的 SHA-256 为 `4db308f45e8717f92b6af312c6dd271a6085aeddf09b817c5bbefe2a49f39a0b`。
- `.local/gfx-hil/door73y/door-state/profile.json` 的 SHA-256 为 `020d54409b3f2a1649496940606212cdff7b20dcd5de9ada8d966bdff70a54f7`。
- `.local/gfx-hil/door73y/370.png` 的 SHA-256 为 `3f554f4ffe8dfaa6d606b00a606cf129a0a8cda70af468ff1853c791f2423ebc`。
- `.local/gfx-hil/door73y/372.png` 的 SHA-256 为 `d62b126fa96087ae187ea8268c6f1b4ae862e19e2d9848bf7ab84f059f1bb551`。
- `.local/gfx-hil/door73y/056.png` 的 SHA-256 为 `8a8ba45f101f3704e70c7932738615899e6f52c832ec9a8b3a4c2add43a3d8e4`。
- `.local/gfx-hil/door73y/074.png` 的 SHA-256 为 `025bd30ffc24b96e1a6e392f3bf1e906060313177e7827fb213e0458e5bb0634`。
- `.local/gfx-hil/door73y/observe-error.txt` 的 SHA-256 为 `d872ec9a8efa2395277f0497e715372e38b6ba5c82323428d71de61ab043778a`。
- `.local/gfx-hil/door73y/diagnostic.jsonl` 的 SHA-256 为 `52791cfd00758df3bf875abbc68e9e0e173624ee539940ee6e3425193a3ea625`。
- `.local/gfx-hil/door73y/ui-match.jsonl` 的 SHA-256 为 `af755c8fac223f2a7911e9abc6f106089ed0b144434027102af2d0176175016b`。
- `.local/gfx-hil/door73y/prewarm.json` 的 SHA-256 为 `b317de256fe32df73e8f26f7c7e5a07658e85ba8562b6a45750d608ac8af25b5`。
- `.local/gfx-hil/door73y/324.png` 的 SHA-256 为 `5e0792fc6c868e856d08f1013db7b82ecb2d61cc93f7767838e261401f675f36`。
- `.local/gfx-hil/door73y/retry-timing.json` 的 SHA-256 为 `720e21b39ca804add33023462edea7e9341fea055ce1acbfdb26c808165fc2c9`。
- `.local/gfx-hil/door73y/823.png` 的 SHA-256 为 `916cce2b380a878022f5ad3113d401fa42ae89e33214026a9dadb7d81287b8f7`。
- `.local/gfx-hil/door73y/after-door.png` 的 SHA-256 为 `34a463e4c7aa1e354483b25c2282274bdae68cf780b8a07b6b43d72e02acf7ab`。
- `.local/gfx-hil/door73y/home.png` 的 SHA-256 为 `64ad06724fa291053fc4f76fd34f1371d8ddaa3da6152c1e0aa5bdf66fccc37b`。
- `.local/gfx-hil/door73y/362.png` 的 SHA-256 为 `25efdf8f442b59cdeaad678167f17a4f8479b9ad9f3342a5c662852bbfb6b96e`。
- `.local/gfx-hil/door73y/382.png` 的 SHA-256 为 `27dca6f6f4e940ed9596ddc6b9a3a7aa9f1f75a7ca59b52aab91bb5f154b5200`。
- `.local/gfx-hil/door73y/402.png` 的 SHA-256 为 `737a940096d272069f3df2d07021a5612b04669b836821a2dc4fde7b12ee79ac`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/370.png`
- `.local/372.png`
- `.local/056.png`
- `.local/074.png`
- `.local/324.png`
- `.local/823.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/362.png`
- `.local/382.png`
- `.local/402.png`

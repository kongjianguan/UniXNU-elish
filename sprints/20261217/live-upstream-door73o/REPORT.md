# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73o`，日期 `20261217`。
- 提交 `75e5b140dc4acef996c88597a380afed296a27f7`。
- 会话 SHA-256 `2ba73a82d23a96c3a786875e2d005ac13c840786a7a058d7daa155d22f042a58`。
- 镜像 `.local/images/door-73aspect/door-73aspect-debug-hil.img`。
- 镜像 SHA-256 `71ec2b9dea8efbd3bb5d49871e7234ac5d161c4229b75820b495e36a8b0ade17`。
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

直接复制深度和模板平面缩短了 GPU 空档，开门动画在第 183 秒后停止出帧。

原神 7.3.0（1277），147 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.845 秒后核实自动返回 fastboot。

进程 352 在串口窗口内完成 3256 帧。最后一帧到窗口结束间隔 117.221 秒。图形内存拒绝计数从 12 变到 12。

诊断片段 1948355556 至 1980355556 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.878 FPS，GPU 均值 47.196 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.093 毫秒。

停帧后 28 次主线程采样均处于 semaphore_wait_trap，提交 3952，完成 3950，失败 2。尚未定位等待信号的来源。

进程 499 在串口窗口内完成 2208 帧。最后一帧到窗口结束间隔 0.036 秒。图形内存拒绝计数从 12 变到 12。

诊断片段 2413396321 至 2445396321 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.961 FPS，GPU 均值 47.516 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.304 毫秒。

原生画布正式窗口 300.356003 秒，应用 10.84 FPS，合成每秒 10.844 次，面板 120 Hz。21 张截图中 14 张不同。最长无完成帧时间 117.221 秒。

图形内存拒绝累计 12 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73aspect/door73o/pregate.json` 的 SHA-256 为 `f63e8eefcfed8eaadc1bb215d03e936e86e06a6bfb4b13d32e64d2d5daca2d76`。
- `.local/gfx-hil/door73o/console.log` 的 SHA-256 为 `d41215e95434373df549ff97c9a406da8ded0b45b8a9422dc6cdff5bf5efa790`。
- `.local/gfx-hil/door73o/boot.log` 的 SHA-256 为 `1f3485af01262ac653495c5272267057a79501ea5b2a292c0b003c3370a3b1bd`。
- `.local/gfx-hil/door73o/timing.json` 的 SHA-256 为 `433d6b34685372fb7441c5f05eee3c656e23226468228a4448c7320ff2eb2c9b`。
- `.local/gfx-hil/door73o/result.json` 的 SHA-256 为 `1c654eb27f8e5ad06abe07932ac9768b37372b6f1bec4cd16628a671dd0287de`。
- `.local/gfx-hil/door73o/metrics.json` 的 SHA-256 为 `1fa06775b2db6a00fd49665dab7ad55b499ccba79a953f5ffdfd10e4bd65f0ad`。
- `.local/gfx-hil/door73o/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73o/requests.jsonl` 的 SHA-256 为 `f55cfefcf3aa636a176ec72271af0ffff0e51053bb1d5b9560cbd9c8fb1bf9f7`。
- `.local/gfx-hil/door73o/door-samples.jsonl` 的 SHA-256 为 `6daf8a11872dd0aea2f3afec1ef7f515387e65b0db631b35aa19c5efc2691c9b`。
- `.local/gfx-hil/door73o/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73o/repeat4-window.json` 的 SHA-256 为 `f46eb72407341a50e4d577c57784c3f3094d272badb6b7fe2e066bb7b9ba80ff`。
- `.local/gfx-hil/door73o/door-window.json` 的 SHA-256 为 `f15a478df26788cb1f72f68f070e914168322d41aab143640aacb51cf2144ee3`。
- `.local/gfx-hil/door73o/door-state/profile.json` 的 SHA-256 为 `ce21d6cfbdd8205870334ab38ac859c3c12ed4530752d64a56416ef5621fd2e3`。
- `.local/gfx-hil/door73o/100.png` 的 SHA-256 为 `80df288b5d7676eedd80fd9f0a69e0349211951e2ad7de8cc106ef5c3984bf36`。
- `.local/gfx-hil/door73o/102.png` 的 SHA-256 为 `5382527cde97c9fee268403842c07032d7fd3739b2e2610951bb5a91fdcd0230`。
- `.local/gfx-hil/door73o/104.png` 的 SHA-256 为 `454b0ee2ddd437db16a203a11e2f278d9b7db4114f468fdd4c3a603aa424620f`。
- `.local/gfx-hil/door73o/repeat4/profile.json` 的 SHA-256 为 `0634a7b6228ff1eb28af732f6c4afb65e4d82bf48aa039afae3f25f796faf3e1`。
- `.local/gfx-hil/door73o/746.png` 的 SHA-256 为 `ba365116277346e1c79d2c9332f72d5f73b8b7a791eb870b69252c4edc12aa63`。
- `.local/gfx-hil/door73o/748.png` 的 SHA-256 为 `5204d6c0c9476543a58215aac40844cd1c3ba4c7264f2990c2fab5331fe6f03e`。
- `.local/gfx-hil/door73o/750.png` 的 SHA-256 为 `ad4cc45a1a141891f8947b9011c363cabb627fa218de201fcb602eda113e0dda`。
- `.local/gfx-hil/door73o/752.png` 的 SHA-256 为 `1e89543eeba0b58e949bbf0bcafd52faca61f9d82c799a5c33d52c785b6e737e`。
- `.local/gfx-hil/door73o/754.png` 的 SHA-256 为 `a9b1d6b1332666d3ab527d28f927d4309a5d6559019170cfae9a95f967b196e2`。
- `.local/gfx-hil/door73o/756.png` 的 SHA-256 为 `d80c5f87b0281fa60e8e1139777035a07949160920806cce83810f71c9ed610f`。
- `.local/gfx-hil/door73o/118.png` 的 SHA-256 为 `e19b1dac22c76cf9a1134dac8d28cd491ed9c5c88a7767480f58b85bbd006ceb`。
- `.local/gfx-hil/door73o/120.png` 的 SHA-256 为 `5c745c0824be557006e6db85bc464e543425efc7638d7ed0197455579aa2b3a2`。
- `.local/gfx-hil/door73o/122.png` 的 SHA-256 为 `5c745c0824be557006e6db85bc464e543425efc7638d7ed0197455579aa2b3a2`。
- `.local/gfx-hil/door73o/134.png` 的 SHA-256 为 `5c745c0824be557006e6db85bc464e543425efc7638d7ed0197455579aa2b3a2`。
- `.local/gfx-hil/door73o/after-door.png` 的 SHA-256 为 `5c745c0824be557006e6db85bc464e543425efc7638d7ed0197455579aa2b3a2`。
- `.local/gfx-hil/door73o/home.png` 的 SHA-256 为 `e59b5548cc9b0072c623614ba44dff57617c16cc40e966ca586faef14e503858`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/100.png`
- `.local/102.png`
- `.local/104.png`
- `.local/746.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/118.png`
- `.local/120.png`
- `.local/122.png`
- `.local/134.png`
- `.local/after-door.png`
- `.local/home.png`

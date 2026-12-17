# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73aq`，日期 `20261217`。
- 提交 `07e3a08102b8ee981c354b3e7a0689f9f18343b1`。
- 会话 SHA-256 `365d73fe54f9abc005fb4ba5bd7edb1827adbd5930c915c837c8b03a5c3d9963`。
- 镜像 `.local/images/door-73hostmem/door-73hostmem-debug-hil.img`。
- 镜像 SHA-256 `52690f2cb595e237021ebe215c2e0a736c0c0c4960624b4c2a2d4aedf61922a3`。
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

原生画布极高预设，连续 300.511 秒内完成 7486 帧，平均 24.911 FPS。

原神 7.3.0（1277），195 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.626 秒后核实自动返回 fastboot。

进程 367 在串口窗口内完成 7486 帧。最后一帧到窗口结束间隔 0.005 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1270580183 至 1302580183 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。24.765 FPS，GPU 均值 29.500 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.304 毫秒。

进程 647 在串口窗口内完成 3015 帧。最后一帧到窗口结束间隔 0.016 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1658846897 至 1690846897 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。25.642 FPS，GPU 均值 30.555 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.562 毫秒。

合成每秒 24.911 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 122.020 毫秒。

1% Low 和 0.1% Low 分别为 13.619 和 9.020 FPS。帧时间 P50、P95、P99 分别为 40.773、50.010、60.293 毫秒。GPU 平均时间 29.550 毫秒，调度等待均值 14.256 毫秒。

进程 367 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 28.559、14.862 毫秒。

进程 647 的 48 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 27.260、14.749 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73hostmem/door73aq/pregate.json` 的 SHA-256 为 `31b67fef12ac535ebed36e43c0e4af9ec575b301e18b170d3d9c0290399a5d79`。
- `.local/gfx-hil/door73aq/console.log` 的 SHA-256 为 `67b05e5730ff21c783ee8a887f9ddfac20d6771fe4f18e5da551748e311d268e`。
- `.local/gfx-hil/door73aq/boot.log` 的 SHA-256 为 `bb79b39436e1a946bacefe360569780a2c3c842823a09a7bfbd5e482d035ec1a`。
- `.local/gfx-hil/door73aq/timing.json` 的 SHA-256 为 `227ad8d72889528ed9859c43eca0a0532010b26f30869cf6b445f6f9c5bbeaeb`。
- `.local/gfx-hil/door73aq/result.json` 的 SHA-256 为 `70a5f9cfa6581a658e97406cf55cc206cbb3201f36fe4951a4aae4ba017573d9`。
- `.local/gfx-hil/door73aq/metrics.json` 的 SHA-256 为 `19d9b357bbfdabc60c68ad6f2eacf2902f8401937c9a08229dce641a08c69315`。
- `.local/gfx-hil/door73aq/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73aq/requests.jsonl` 的 SHA-256 为 `5d0548f70d6cc54ac94b44178d862a488391f8b5a004926a2805c74a68073ae0`。
- `.local/gfx-hil/door73aq/door-samples.jsonl` 的 SHA-256 为 `a932c8ce58020e5419c3b306189fdfa5150658a1f6b88a8366b1593c0435ae11`。
- `.local/gfx-hil/door73aq/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73aq/repeat4-window.json` 的 SHA-256 为 `a205cd8ce8fcec08fbccc20f210d69c77e77f990ca68214da3528266072a2b3f`。
- `.local/gfx-hil/door73aq/door-window.json` 的 SHA-256 为 `aa8d8d5cc213cde9a44b23203cfcf69eef896d9aa7f397626b94933b5c24ec51`。
- `.local/gfx-hil/door73aq/door-state/profile.json` 的 SHA-256 为 `3f50a6877d32330dd61ac4184019d36cf6237576eaeaa03046abd1b07231dcce`。
- `.local/gfx-hil/door73aq/100.png` 的 SHA-256 为 `f0ea95a3a8998da944b689f596c27244b37059419741036b419516a1a65779fd`。
- `.local/gfx-hil/door73aq/102.png` 的 SHA-256 为 `67cee4821cc9b7e3f03457bb5b13aab3987921a90b2bd90e6d1c234466bab9b9`。
- `.local/gfx-hil/door73aq/104.png` 的 SHA-256 为 `c1a2c21745dfba22205f8f7f07521bfad6c70f55cdf90865f0fd43f6db36ee0b`。
- `.local/gfx-hil/door73aq/repeat4/profile.json` 的 SHA-256 为 `a991cebf5a9d3a03fcb9c4643b9e8fb541788a5bebf87fde16e2353886742435`。
- `.local/gfx-hil/door73aq/748.png` 的 SHA-256 为 `0d81fc6a58db1d3dd7eb8fc89e5c5b2f13a5e5af7417d61bbaa3c59c56f69f63`。
- `.local/gfx-hil/door73aq/750.png` 的 SHA-256 为 `81724c63af65a0b087b8b1c8a0be8fa6d7a12aea77a2178c80053b23827b3b0c`。
- `.local/gfx-hil/door73aq/752.png` 的 SHA-256 为 `3b0e9c38d6c9d86502c17d95bdc0e3fac32245c037f0af7acbefd6a981359193`。
- `.local/gfx-hil/door73aq/754.png` 的 SHA-256 为 `c0626c0d9576ecaffa5f9bf7d3f6c44439832e0837a384afafa42ddcebe7ced0`。
- `.local/gfx-hil/door73aq/756.png` 的 SHA-256 为 `628131126990c5f4385593594f4e3df759109e4db132a82b54f72fcdf572cda6`。
- `.local/gfx-hil/door73aq/after-door.png` 的 SHA-256 为 `01622cded3438c90702b909f9dd817b63c2a197359e5b5ebe0f38ee3cd99d5ec`。
- `.local/gfx-hil/door73aq/home.png` 的 SHA-256 为 `8dfe7b34a479f208ed4d0a2e43329dfeba49a79b6de4ae45c34ea78adc03cdac`。
- `.local/gfx-hil/door73aq/094.png` 的 SHA-256 为 `9ffaa652bb5c8a2b369287a69c40c17b2749919bb4e58854ca2abfc9790b65d6`。
- `.local/gfx-hil/door73aq/114.png` 的 SHA-256 为 `228b96243acd3fa77c2616b5e32bca042424870c4486792fe62dc2aa859c0963`。
- `.local/gfx-hil/door73aq/134.png` 的 SHA-256 为 `ebc3617da38a3b796392894f3cafc44c9e5a6b7197f0d65e233da48ed5a39091`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/100.png`
- `.local/102.png`
- `.local/104.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/094.png`
- `.local/114.png`
- `.local/134.png`

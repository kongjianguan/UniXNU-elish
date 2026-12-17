# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ae`，日期 `20261217`。
- 提交 `07f8a3cb2c5916787771abd2c4bf6b2740feb3b0`。
- 会话 SHA-256 `2f1226ceba8a3593c2f97ec3b47dda143f0d902214b9019b426e9d0c5185a8ef`。
- 镜像 `.local/images/door-73progress/door-73progress-debug-hil.img`。
- 镜像 SHA-256 `72a20668db0e30f1a2214bc726c9af1c11f6b7d7cff6426f8fc07787ebbe2455`。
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

原生画布极高预设，连续 300.432 秒内完成 6795 帧，平均 22.617 FPS。

原神 7.3.0（1277），177 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 947.023 秒后核实自动返回 fastboot。

进程 377 在串口窗口内完成 6795 帧。最后一帧到窗口结束间隔 0.005 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1725005044 至 1757005044 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。22.927 FPS，GPU 均值 33.639 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 8.070 毫秒。

合成每秒 22.617 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 262.996 毫秒。

1% Low 和 0.1% Low 分别为 10.863 和 5.688 FPS。帧时间 P50、P95、P99 分别为 45.011、55.083、69.278 毫秒。GPU 平均时间 33.658 毫秒，调度等待均值 14.511 毫秒。

进程 377 的 75 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 31.530、20.137 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73progress/door73ae/pregate.json` 的 SHA-256 为 `4c66682afe8f51e0e5ba3d4071be803961a3dff599998e6731405c424af92b30`。
- `.local/gfx-hil/door73ae/console.log` 的 SHA-256 为 `49a1275bf843b7fe7110d3d05e073d4c9b78a1c2b35529adf1270ecacf20a52e`。
- `.local/gfx-hil/door73ae/boot.log` 的 SHA-256 为 `d153a69f14718b834dfffde41e32e06c66f2a802546621a95a00125888a37115`。
- `.local/gfx-hil/door73ae/timing.json` 的 SHA-256 为 `85539c2c1e6b84872dfe5efc859a76044be796ebe9f44633d8c87939560d20b5`。
- `.local/gfx-hil/door73ae/result.json` 的 SHA-256 为 `e4f7d00fb3936aa445a47d859f5b1fd0c6397c99d0cb79823c2b1cc1f7ea372e`。
- `.local/gfx-hil/door73ae/metrics.json` 的 SHA-256 为 `c70c24c1daba0412e174c52018d3bebeb81fccbd679c495a2468acf67d55d3c6`。
- `.local/gfx-hil/door73ae/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ae/requests.jsonl` 的 SHA-256 为 `dcc0f139ebde60e1c156208de9fd2e9bce6849107dcba249b95d82d6f44f86d2`。
- `.local/gfx-hil/door73ae/door-samples.jsonl` 的 SHA-256 为 `6a5c807caeaeb6b9962665959110bc5b3681d98f82d0b93507b345424a7cad88`。
- `.local/gfx-hil/door73ae/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ae/door-window.json` 的 SHA-256 为 `c5260a6c01970ffe88cb3bce282596fbb266eb87a1297b55e5f9abf76fa6a0a7`。
- `.local/gfx-hil/door73ae/door-state/profile.json` 的 SHA-256 为 `c3da0b18b7999b79e7c3b49e9d505ae19cd5b9708a66c83b9d98d5c99a5200b1`。
- `.local/gfx-hil/door73ae/132.png` 的 SHA-256 为 `651c47fce388bd8b733dbdb0af332438781927150aadca848a24beb1802d138d`。
- `.local/gfx-hil/door73ae/134.png` 的 SHA-256 为 `8adb1cc40f2a1b6cb155212eab414f1160536837b5e92ab9c0216f300d405ce4`。
- `.local/gfx-hil/door73ae/after-door.png` 的 SHA-256 为 `976385cc7199934dedec7ebdb913bff29312679fc2d1dd458c9ce9c8649f0c82`。
- `.local/gfx-hil/door73ae/home.png` 的 SHA-256 为 `a52ef05f1b846e00a86c492b81348241dfb4833952e9d29401acb9f386b6f6ff`。
- `.local/gfx-hil/door73ae/126.png` 的 SHA-256 为 `6e2c2d40c2c3a16550c242a0d2df64d7d6359c3c6fa50b73ce7fa1222212cbf5`。
- `.local/gfx-hil/door73ae/146.png` 的 SHA-256 为 `4e655b1b1ddf27d148fe3036f6ce940c8bdad2527a082207a15c83fb40293cdf`。
- `.local/gfx-hil/door73ae/166.png` 的 SHA-256 为 `94be348ef2fe52913c97033afdbed769cf259f258b25cc5ad4c8f9f22fd63b39`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/132.png`
- `.local/134.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/126.png`
- `.local/146.png`
- `.local/166.png`

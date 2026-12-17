# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ag`，日期 `20261217`。
- 提交 `06591f12de9577f3921eb4c07894a60dc332615f`。
- 会话 SHA-256 `6ebe9ce790db2577b7de663e99c0e0f50372af5aaef79043c849467c0e35fe45`。
- 镜像 `.local/images/door-73fragment/door-73fragment-debug-hil.img`。
- 镜像 SHA-256 `9d1083a67a601fa406f6a8883f4ba82b3d800488a01bb7fa68eadf460d7ac17f`。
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

原生画布极高预设，连续 300.426 秒内完成 6564 帧，平均 21.849 FPS。

原神 7.3.0（1277），179 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.793 秒后核实自动返回 fastboot。

进程 350 在串口窗口内完成 6564 帧。最后一帧到窗口结束间隔 0.031 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 497000744 至 529000744 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。21.819 FPS，GPU 均值 33.850 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 8.250 毫秒。

合成每秒 21.849 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 104.118 毫秒。

1% Low 和 0.1% Low 分别为 14.596 和 11.567 FPS。帧时间 P50、P95、P99 分别为 46.646、54.463、62.119 毫秒。GPU 平均时间 33.772 毫秒，调度等待均值 15.258 毫秒。

进程 350 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 35.020、23.028 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73fragment/door73ag/pregate.json` 的 SHA-256 为 `fbbe791fc07bc6a7553843b65e0b95d5e85e2e6431823ebb86c7e443a3c6f262`。
- `.local/gfx-hil/door73ag/console.log` 的 SHA-256 为 `76aff7cfc6dae45be05f5e7bd6b812b5950efd72f8ed3e8152b78ccf469d864c`。
- `.local/gfx-hil/door73ag/boot.log` 的 SHA-256 为 `1db05a6f3062016b82c642dc1117dbff50aaffcb440ef5059a4a33999a3229ec`。
- `.local/gfx-hil/door73ag/timing.json` 的 SHA-256 为 `0bd82c39074a275cd1863ffe5a042c114c45c1eecd7ec1ae99091a08d0da1963`。
- `.local/gfx-hil/door73ag/result.json` 的 SHA-256 为 `a46a9ae6ed0dae0f6f406a7610597d83306b17deedf3c2679d7650d0954081a7`。
- `.local/gfx-hil/door73ag/metrics.json` 的 SHA-256 为 `a8bc70f7190155e5837e7048567bfd81fba39439abbf2a7405763195daffd0f9`。
- `.local/gfx-hil/door73ag/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ag/requests.jsonl` 的 SHA-256 为 `34b8f9eeffc8cee31d2286fe34314fc4cf1ba166dffedb4fd3092c63cf90d3bc`。
- `.local/gfx-hil/door73ag/door-samples.jsonl` 的 SHA-256 为 `705c9f8c21a26e06aed83a199f247461be2e7ca96d82e6b4f6fa0c5cdbb15087`。
- `.local/gfx-hil/door73ag/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ag/door-window.json` 的 SHA-256 为 `4dd110fc4333504a5f08d114e4992095acc040e612b8decb8e1132238330b747`。
- `.local/gfx-hil/door73ag/door-state/profile.json` 的 SHA-256 为 `720ae8dacf0a134e18e08202dd16f26cff39d39554c1e61c3acdc0e9c8019ce5`。
- `.local/gfx-hil/door73ag/105.png` 的 SHA-256 为 `a0cac197eb14b190222d3c325db0314df88110dc78705c07252814ff463e131f`。
- `.local/gfx-hil/door73ag/107.png` 的 SHA-256 为 `b0b13c5425b7640cece7abdb40d3662bc4248cf6eaba21477b76f23221fd8325`。
- `.local/gfx-hil/door73ag/after-door.png` 的 SHA-256 为 `2e97d19e442de19e749b1538eace8bef29d59e2532e8d92bd36b4dbf0aec4f43`。
- `.local/gfx-hil/door73ag/home.png` 的 SHA-256 为 `523d6ee073fc94f2a3f6021a6d230d86e3cd6e1b043d4a753a725d95bdcc24c3`。
- `.local/gfx-hil/door73ag/101.png` 的 SHA-256 为 `2174caa1e84dbbd488778b3f1950079e074a51dd18366d2462b301cdae5fc1f9`。
- `.local/gfx-hil/door73ag/121.png` 的 SHA-256 为 `e7e14efe961ad1d175350e10d0327b1fe7cdcb10d78fc5e480ca413e296cb796`。
- `.local/gfx-hil/door73ag/141.png` 的 SHA-256 为 `87cf39ba889f21410bce711e0944a6d599256174d2218fedc71cef16c53a382c`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/105.png`
- `.local/107.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/101.png`
- `.local/121.png`
- `.local/141.png`

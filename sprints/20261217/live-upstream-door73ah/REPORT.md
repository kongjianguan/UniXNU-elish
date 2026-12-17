# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ah`，日期 `20261217`。
- 提交 `0808582a7ff1de471a2b98f164a527010f6cdf71`。
- 会话 SHA-256 `b0ee2a4094ac7b8b5413f239f0da74e9649441b9413664edd58f15c363be9686`。
- 镜像 `.local/images/door-73pages/door-73pages-debug-hil.img`。
- 镜像 SHA-256 `3319bdb0e981f851d22c0d6c9b3394656d1d7cf836a50484ed71008bea49ffc5`。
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

原生画布极高预设，连续 300.454 秒内完成 6730 帧，平均 22.399 FPS。

原神 7.3.0（1277），180 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 947.075 秒后核实自动返回 fastboot。

进程 354 在串口窗口内完成 6730 帧。最后一帧到窗口结束间隔 0.029 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 463480086 至 495480086 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。22.369 FPS，GPU 均值 32.021 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 8.092 毫秒。

合成每秒 22.406 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 122.715 毫秒。

1% Low 和 0.1% Low 分别为 14.030 和 10.743 FPS。帧时间 P50、P95、P99 分别为 44.804、54.889、63.465 毫秒。GPU 平均时间 32.237 毫秒，调度等待均值 15.129 毫秒。

进程 354 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 34.536、22.624 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73pages/door73ah/pregate.json` 的 SHA-256 为 `236947ae1e259f142ca5c085f593b601647bcb303a856382f5b7d75186500b6d`。
- `.local/gfx-hil/door73ah/console.log` 的 SHA-256 为 `9e7882a590ece7334708ac0bd9db06a3e509d92000e2d9062ebff9396f1559a5`。
- `.local/gfx-hil/door73ah/boot.log` 的 SHA-256 为 `083dfc89bd133c439c7d29adb553dc115ba463fb9cdf70492cf7e817bfa5f265`。
- `.local/gfx-hil/door73ah/timing.json` 的 SHA-256 为 `541153a234f3431445bd09ac34063c0b3a06316080094c1a369b5e4b25307f87`。
- `.local/gfx-hil/door73ah/result.json` 的 SHA-256 为 `af6506dcff67dc2959b786dc85b580a275ec67fa999c8cb7925bd4279afbf955`。
- `.local/gfx-hil/door73ah/metrics.json` 的 SHA-256 为 `61ddfbcccc11f6a6c97288edf3f40b10403615501794680a6f8003da8dd6f0cc`。
- `.local/gfx-hil/door73ah/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ah/requests.jsonl` 的 SHA-256 为 `cdeaa34fa329ced648a2bec944128ab52a2a8a16c4b24a79e7ec46d7947d15a1`。
- `.local/gfx-hil/door73ah/door-samples.jsonl` 的 SHA-256 为 `e8f413d5287546bf3453bf76c066808e0e70637181c96a23a2c668f411d909b5`。
- `.local/gfx-hil/door73ah/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ah/door-window.json` 的 SHA-256 为 `dcbacf6e8652e9c197f8a992f1dd43a245540c176d889da0d5a270d7c64a0daa`。
- `.local/gfx-hil/door73ah/door-state/profile.json` 的 SHA-256 为 `fd43aa89ab5ef6c45d9792ead525e9e380e7715ebd081cfd45be67c8f6294803`。
- `.local/gfx-hil/door73ah/110.png` 的 SHA-256 为 `0d30e17dbe32082b7f9f0ad5945c46462cbf52f786e16cf64b8b2ee2d99d7044`。
- `.local/gfx-hil/door73ah/112.png` 的 SHA-256 为 `f57df7764c2b2398f5d988ca20fc5c1e617d8498c678c8d0ffc16afced0755da`。
- `.local/gfx-hil/door73ah/after-door.png` 的 SHA-256 为 `280bf36738bf5b48432d8824b28e67b35939c7592a05901a80c697de4cf8987a`。
- `.local/gfx-hil/door73ah/home.png` 的 SHA-256 为 `07a6a516d0af16ed9af18cd1dfc535913908c4fcb11e5e79e297d0dcc5e74616`。
- `.local/gfx-hil/door73ah/106.png` 的 SHA-256 为 `d46eaf4917d9122f41942307f234d80316fd4715ea0c296413b4a1e1f67cf9df`。
- `.local/gfx-hil/door73ah/126.png` 的 SHA-256 为 `ea6bda56d5a32494492a9a650b62a610441ee8cbe03a935d411a36ac352d5547`。
- `.local/gfx-hil/door73ah/146.png` 的 SHA-256 为 `fb7863cb0b7628c0ed3227d0e67661a4c31de52315acd2c9abdef3186c9cdeff`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/110.png`
- `.local/112.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/106.png`
- `.local/126.png`
- `.local/146.png`

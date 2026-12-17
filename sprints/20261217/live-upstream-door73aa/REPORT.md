# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73aa`，日期 `20261217`。
- 提交 `97e053306fc94f26b6cdd3dc01ab8bfa98d9a946`。
- 会话 SHA-256 `b67fc33967b99d349278d03bf5782b0bade68711a4b9b313a636fd965973c367`。
- 镜像 `.local/images/door-73bindfix/door-73bindfix-debug-hil.img`。
- 镜像 SHA-256 `67ee34d1f84d637fdd1c1b9fd46ebe93a92f5f4e63899047b2f72956b831ece5`。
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

原生画布极高预设，连续 300.340 秒内完成 6940 帧，平均 23.107 FPS。

原神 7.3.0（1277），164 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.787 秒后核实自动返回 fastboot。

进程 356 在串口窗口内完成 6940 帧。最后一帧到窗口结束间隔 0.004 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 669342831 至 701342831 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。21.911 FPS，GPU 均值 32.120 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 6.473 毫秒。

进程 699 在串口窗口内完成 2620 帧。最后一帧到窗口结束间隔 0.027 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1101020668 至 1133020668 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。21.796 FPS，GPU 均值 33.402 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 6.736 毫秒。

合成每秒 23.107 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 107.410 毫秒。

1% Low 和 0.1% Low 分别为 13.230 和 10.453 FPS。帧时间 P50、P95、P99 分别为 43.838、54.959、66.966 毫秒。GPU 平均时间 32.308 毫秒，调度等待均值 15.588 毫秒。

进程 356 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 33.456、20.962 毫秒。

进程 699 的 48 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 36.852、22.808 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73bindfix/door73aa/pregate.json` 的 SHA-256 为 `ac4ef8439be4dbd6e5bb812ab1288115ebdcd6d6fd0fe050d18fecaed1c43549`。
- `.local/gfx-hil/door73aa/console.log` 的 SHA-256 为 `f563fbc56c4a695f53da22a70a6ea717fca61809c85e52e496d69319b39f164a`。
- `.local/gfx-hil/door73aa/boot.log` 的 SHA-256 为 `cb10448992c22006edb520d54e10993d81091360060b1a027101618fa34566d2`。
- `.local/gfx-hil/door73aa/timing.json` 的 SHA-256 为 `88904a7b09f1b6c5a1bdca54043ad4df847ec33e0d9f17d81052d3d6d4cd9bf5`。
- `.local/gfx-hil/door73aa/result.json` 的 SHA-256 为 `6199f6499d4b3626834a6ccd710ac817ea5249efc78a44c78d4457b63833b9a9`。
- `.local/gfx-hil/door73aa/metrics.json` 的 SHA-256 为 `82e527697d55edb7163415a0e71a7b2eb5d66b8c9d9fa81ded5144ece053e45a`。
- `.local/gfx-hil/door73aa/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73aa/requests.jsonl` 的 SHA-256 为 `e8d31c2b33a2784529269f9d7d0a942eea1ab8e8651dcb13e44696567ce90eee`。
- `.local/gfx-hil/door73aa/door-samples.jsonl` 的 SHA-256 为 `47f0406d2ff0846d118de3712f4aef34f581a80f03e417ebef39cb10af00a676`。
- `.local/gfx-hil/door73aa/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73aa/repeat4-window.json` 的 SHA-256 为 `aca880b99777a85c494c32d44e8e9480485765b1328c6d8bb3d51e6650b14d25`。
- `.local/gfx-hil/door73aa/door-window.json` 的 SHA-256 为 `2f590427606406007c2a198c732207a876b291ffc610497192fed4265d8727e1`。
- `.local/gfx-hil/door73aa/door-state/profile.json` 的 SHA-256 为 `008e7d22cfd979a1ee6addc1ca6af9e0e192f926bd1dbb34b6d2f848fd0f3e45`。
- `.local/gfx-hil/door73aa/101.png` 的 SHA-256 为 `a196a8f7ca843daf4d642686dc2dbed82c5d91bb8df3c7b2e2d3f74ba6e47db6`。
- `.local/gfx-hil/door73aa/103.png` 的 SHA-256 为 `45dae68d14f15d6db8934534071ec6df28e6efc72689d3ddb07775e17e3a4700`。
- `.local/gfx-hil/door73aa/105.png` 的 SHA-256 为 `8dd15e2b75ffa661c65f7470505ef32e3bdab6f70625722fc03401f148137ce6`。
- `.local/gfx-hil/door73aa/repeat4/profile.json` 的 SHA-256 为 `0f9ae101a80541c06eb9844f0dc63475d742d5d3ca532689ba09d013386e1bef`。
- `.local/gfx-hil/door73aa/746.png` 的 SHA-256 为 `cd9acb553071a9e6c44817183d83722b6c81ab970fe0016ed7dfe1072d28bf8d`。
- `.local/gfx-hil/door73aa/748.png` 的 SHA-256 为 `e1bdff46dbab577fe0242463ab8d7ed703c185ad6fb2f75bea859e00c0c27134`。
- `.local/gfx-hil/door73aa/750.png` 的 SHA-256 为 `6f992259bc26e28dbb1e1e68127756d495e5439b4c2e441bbaf09b271b3f731d`。
- `.local/gfx-hil/door73aa/752.png` 的 SHA-256 为 `707ff46a263b5d85c62aedfbb3f5bedab7021426f7292edfd1d9c7c27aa83b9b`。
- `.local/gfx-hil/door73aa/754.png` 的 SHA-256 为 `9d11537a4983563fd8467e221532c67305ae7b581355a1d9179b89bb7fe0cd03`。
- `.local/gfx-hil/door73aa/756.png` 的 SHA-256 为 `0bb8217c2e8d9e7db044c424cdbe8051c3a87b88ad72aa90a56e3a68a2623b1b`。
- `.local/gfx-hil/door73aa/after-door.png` 的 SHA-256 为 `309b644d7161480a3806ab4d90a8ee6a066b0e0924ac01398cb515a36668b55c`。
- `.local/gfx-hil/door73aa/home.png` 的 SHA-256 为 `173140fb653d15920caa9c8e0aab0997c12e05bb94f943a8d4b9aabcc80b4a5b`。
- `.local/gfx-hil/door73aa/095.png` 的 SHA-256 为 `9a257a3126ab913579987f4d3df87f1a82fa25d7f906ecf72d3e18dab4e3e717`。
- `.local/gfx-hil/door73aa/115.png` 的 SHA-256 为 `fd3cb4fd3165b72bfd09b2744deb3d5e6dde13fc32951cc447182da8f819f974`。
- `.local/gfx-hil/door73aa/135.png` 的 SHA-256 为 `6cc09359dc957ec97ec2648324148d6139c71edb3c5083238fed6bbbcd25fdd4`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/101.png`
- `.local/103.png`
- `.local/105.png`
- `.local/746.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/095.png`
- `.local/115.png`
- `.local/135.png`

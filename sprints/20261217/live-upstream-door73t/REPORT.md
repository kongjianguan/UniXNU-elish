# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73t`，日期 `20261217`。
- 提交 `cc1a0cda0cbbd2a99a6fc717c6962d6a045b24ce`。
- 会话 SHA-256 `762750ed4c82af11d04ea84633806f3b8a3d10da80c9239e1c709a508149c3e7`。
- 镜像 `.local/images/door-73atcall/door-73atcall-debug-hil.img`。
- 镜像 SHA-256 `e97d2f56363dfee47d07a1be495ca553a9fd31f5004d50e877ec595889ea83ad`。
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

原生画布极高预设，连续 300.359 秒内完成 5513 帧，平均 18.355 FPS。

原神 7.3.0（1277），156 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 945.988 秒后核实自动返回 fastboot。

进程 362 在串口窗口内完成 5513 帧。最后一帧到窗口结束间隔 0.003 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 481128460 至 513128460 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。18.075 FPS，GPU 均值 46.956 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.446 毫秒。

合成每秒 18.355 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 135.104 毫秒。

1% Low 和 0.1% Low 分别为 12.091 和 8.595 FPS。帧时间 P50、P95、P99 分别为 56.712、64.964、69.674 毫秒。GPU 平均时间 46.628 毫秒，调度等待均值 14.293 毫秒。

进程 362 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 28.907、19.271 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73atcall/door73t/pregate.json` 的 SHA-256 为 `16c94811060aee23e7370b53df229aa4a6052d4a97663d5f129a338b5d99a5f7`。
- `.local/gfx-hil/door73t/console.log` 的 SHA-256 为 `08c83cef6f52dba487f6425f3245f4f25d13e0a90d3192f552cb9bcb873e790d`。
- `.local/gfx-hil/door73t/boot.log` 的 SHA-256 为 `b05effb7b71f754023a5969ad91961feadd83c0542137183d7229ef2e94116ec`。
- `.local/gfx-hil/door73t/timing.json` 的 SHA-256 为 `018164de6556a09966d3dbcb4ec82980d74543c936dc02e94b6f2f3ccd7e43b9`。
- `.local/gfx-hil/door73t/result.json` 的 SHA-256 为 `e42c67eba7cf5971ee3db18e22aa74879d89ca03c11520784b67a63470ed5c5c`。
- `.local/gfx-hil/door73t/metrics.json` 的 SHA-256 为 `69a80292fb10ed50936b15e96e1969eff15c34dadd86091584a97c25ab795dd1`。
- `.local/gfx-hil/door73t/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73t/requests.jsonl` 的 SHA-256 为 `d75ce267ac71958ed46c490d991a1c3720bea5b46e5c2c0a6c0043d523ea8651`。
- `.local/gfx-hil/door73t/door-samples.jsonl` 的 SHA-256 为 `3cc9bf15e18b5eedba80bd488e40e4b12289af59b3663d2a081e47ffd3c97073`。
- `.local/gfx-hil/door73t/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73t/repeat4-window.json` 的 SHA-256 为 `d984483a01ddb7258e59b0987536c42d1063aaea90d7f14839b6efdb2695dba0`。
- `.local/gfx-hil/door73t/door-window.json` 的 SHA-256 为 `6613bac4546b96f9bb7e6f7a37b1989cd27f28246d935ceb3313a4b489e446b3`。
- `.local/gfx-hil/door73t/door-state/profile.json` 的 SHA-256 为 `8a9078bd6266580f7c07ef9532c8b4edbc81dac87d892ded96105004845ff250`。
- `.local/gfx-hil/door73t/103.png` 的 SHA-256 为 `df6e2dc085a2378864a4778e63ffee7d0cd95e7e1bc334fbfb1b4d6283792d69`。
- `.local/gfx-hil/door73t/105.png` 的 SHA-256 为 `10631069d714c20c04f357f4cd4ee3213097855eb0454c0694b56889afa94e39`。
- `.local/gfx-hil/door73t/107.png` 的 SHA-256 为 `8b396a1e3ae90a267540fd21f48dc7581fbb3bea33754c2660c270186ec29650`。
- `.local/gfx-hil/door73t/after-door.png` 的 SHA-256 为 `07cbad45d6e77ee88236435539cebc62f22d103775c39463d488fbcfb74e79c8`。
- `.local/gfx-hil/door73t/home.png` 的 SHA-256 为 `6c4d7f23b71918e1335d107f7c409362f7a08f9036b58df2f618095387931dbf`。
- `.local/gfx-hil/door73t/097.png` 的 SHA-256 为 `cb26c9a32ed8b918dc4e5598e38cd570343efca6e724d3d053682a667f812e19`。
- `.local/gfx-hil/door73t/117.png` 的 SHA-256 为 `0229332312aae26dc0515f2c07a3c72c1336f0b5d05b4bae391564faabcadc79`。
- `.local/gfx-hil/door73t/137.png` 的 SHA-256 为 `0c575b2d611c1cf979981260326cc9f0d21d129841a082579f2826e3f4c410bb`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/103.png`
- `.local/105.png`
- `.local/107.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/097.png`
- `.local/117.png`
- `.local/137.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73s`，日期 `20261217`。
- 提交 `23ca92324f2430eec4bf2c2ce83358cf3ba8b963`。
- 会话 SHA-256 `8b1694e7161cf2c5bff662240f2aa4c2698d1ca4cb3ce01f480e93ab813a57ec`。
- 镜像 `.local/images/door-73counts/door-73counts-debug-hil.img`。
- 镜像 SHA-256 `07adaf313d6c1eba0e520357b5df35293ff3438bc8629f7f070562e10ed7defc`。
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

原生画布极高预设，连续 300.359 秒内完成 4004 帧，平均 13.331 FPS。

原神 7.3.0（1277），155 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.682 秒后核实自动返回 fastboot。

进程 353 在串口窗口内完成 4004 帧。最后一帧到窗口结束间隔 70.824 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 516681828 至 548681828 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.444 FPS，GPU 均值 46.571 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.491 毫秒。

停帧后 13 次主线程采样均处于 semaphore_wait_trap，提交 5187，完成 5183，失败 0。尚未定位等待信号的来源。

进程 696 在串口窗口内完成 2209 帧。最后一帧到窗口结束间隔 0.033 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 935130386 至 967130386 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.71 FPS，GPU 均值 47.753 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.517 毫秒。

合成每秒 13.334 次，面板 120 Hz。21 张截图中 17 张不同。最长无完成帧时间 70823.835 毫秒。

1% Low 和 0.1% Low 分别为 8.390 和 5.278 FPS。帧时间 P50、P95、P99 分别为 58.661、71.380、91.427 毫秒。GPU 平均时间 46.455 毫秒，调度等待均值 20.164 毫秒。

进程 353 的 71 次队列快照中，最多 4 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 30.049、20.189 毫秒。

进程 696 的 48 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 29.620、19.600 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73counts/door73s/pregate.json` 的 SHA-256 为 `8cf726092be37a682272af57b9c8559f8e13473d80b198ec7d0c5bdfd0340992`。
- `.local/gfx-hil/door73s/console.log` 的 SHA-256 为 `7de53541aaf8c94ff59b0b5dfb0f406e425f7c1e4283d7b3d2b25ef6aebb8fe7`。
- `.local/gfx-hil/door73s/boot.log` 的 SHA-256 为 `d8056cef6552bba0f2b319f813e0da0cddd8fc2452510610c6796e778aa85e60`。
- `.local/gfx-hil/door73s/timing.json` 的 SHA-256 为 `262a0c8dd89bbe99ae01738d00e1d112cc40d41e9dac7d98b06dbc8a4df7e317`。
- `.local/gfx-hil/door73s/result.json` 的 SHA-256 为 `dd2ca44dc5fa3c3c085036ac86ba64ca744912299568b313eac7439f83a13568`。
- `.local/gfx-hil/door73s/metrics.json` 的 SHA-256 为 `bf5bd42e0f6453d556fb16348e762ba77e202b40391500bfb5efbde9974afefd`。
- `.local/gfx-hil/door73s/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73s/requests.jsonl` 的 SHA-256 为 `da9c1ac2e2fbfcf662dd4cf9111c6ac9833ea8201a9fa1cd527ef58b8d293cb1`。
- `.local/gfx-hil/door73s/door-samples.jsonl` 的 SHA-256 为 `fdf02f5f818dc5db8b33950252533d112d6cc0c90560e5dfc951f907f1d78d1c`。
- `.local/gfx-hil/door73s/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73s/repeat4-window.json` 的 SHA-256 为 `5c2549f68e05da332a9c0e3cf689700b42e16dcfa1eeaecedc132488e124769c`。
- `.local/gfx-hil/door73s/door-window.json` 的 SHA-256 为 `25de5c9d7df7b9c83f6df39e530e7a7b361d86af82cea64417e8c96f478ca194`。
- `.local/gfx-hil/door73s/door-state/profile.json` 的 SHA-256 为 `f4f8de3fd5fb647dc37149de1d50e0a806790e4d9c58a9b22522e555557a85d1`。
- `.local/gfx-hil/door73s/106.png` 的 SHA-256 为 `9fe476e4b8b8c1b640416eacb2f0ba2c28d7909ca0b6d108eaf76f147ab4d446`。
- `.local/gfx-hil/door73s/108.png` 的 SHA-256 为 `d8a66cbd6efa507b0ac5cbf3ca469f02da050edd87a821a7a445c0d6ac68234e`。
- `.local/gfx-hil/door73s/repeat4/profile.json` 的 SHA-256 为 `696cf68a21b99b83c95e0de22f9b3a8c1d4c8224ae1eaa07e06596c3040a3126`。
- `.local/gfx-hil/door73s/748.png` 的 SHA-256 为 `195a5d0353105631c2c2227302c692e7ed7b1214f0e69c810cf7a3a6daeb2028`。
- `.local/gfx-hil/door73s/750.png` 的 SHA-256 为 `e8ee92cab05f0487ddd18db656e898c33e81075ad2d403183490dab879ef8b57`。
- `.local/gfx-hil/door73s/752.png` 的 SHA-256 为 `b430ad0e169f913791dcc3f80b00b73e150814d808855e88b879294422ec45d3`。
- `.local/gfx-hil/door73s/754.png` 的 SHA-256 为 `d49af1e94fa9045753d5a6a3a1b0865b314d7dab76df00a025b14416e3c8e575`。
- `.local/gfx-hil/door73s/756.png` 的 SHA-256 为 `54f7fe05763a741b1e65837421b8ec070d7b7979ee6c3ec09b795dcec0d656f9`。
- `.local/gfx-hil/door73s/after-door.png` 的 SHA-256 为 `574e5e9a3a7785ad5bb5dbd36cb802d87ee523852e111c8188fe345d41505d89`。
- `.local/gfx-hil/door73s/home.png` 的 SHA-256 为 `3c4798ab9f24c7f53fb52f745ebbb21dacb4ef0ab00bdc7d91243a68ada062ee`。
- `.local/gfx-hil/door73s/102.png` 的 SHA-256 为 `a42c7db8fdf13dbe602619aff6ec722c37353c77bbd253290a5a43ba0f418f4b`。
- `.local/gfx-hil/door73s/122.png` 的 SHA-256 为 `f38307fccdcafe80d6889822d358c4f209b434856f73aeaabad4b95ab60bf317`。
- `.local/gfx-hil/door73s/142.png` 的 SHA-256 为 `574e5e9a3a7785ad5bb5dbd36cb802d87ee523852e111c8188fe345d41505d89`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/106.png`
- `.local/108.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/102.png`
- `.local/122.png`
- `.local/142.png`

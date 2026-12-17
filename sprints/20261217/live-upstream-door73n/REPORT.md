# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73n`，日期 `20261217`。
- 提交 `51ef087b8826eea2181d6f992487fbd7cfc4306b`。
- 会话 SHA-256 `f1fcd7e0be8b142aa7c75e5e61ea13c8d22e05e1287e74f79c172300321c4246`。
- 镜像 `.local/images/door-73samples/door-73samples-debug-hil.img`。
- 镜像 SHA-256 `8a1307b183a93639087d8452906f443844ba7e76355abd5566e1102c3864e68c`。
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

第一次 2 倍采样停止出帧，1 倍采样和重新启动的 2 倍采样均低于 19 FPS。

原神 7.3.0（1277），147 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.900 秒后核实自动返回 fastboot。

进程 372 在串口窗口内完成 1229 帧。最后一帧到窗口结束间隔 55.701 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 522790464 至 554790464 微秒，画布 2560x1600，粒子目标 819x512，2 倍采样。17.392 FPS，GPU 均值 48.475 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 13.204 毫秒。

停帧后 7 次主线程采样均处于 semaphore_wait_trap，提交 1237，完成 1237，失败 0。尚未定位等待信号的来源。

进程 403 在串口窗口内完成 2431 帧。最后一帧到窗口结束间隔 0.018 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 787269481 至 819269481 微秒，画布 2560x1600，粒子目标 819x512，1 倍采样。18.348 FPS，GPU 均值 41.934 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 5.869 毫秒。

进程 434 在串口窗口内完成 2101 帧。最后一帧到窗口结束间隔 0.015 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 968509967 至 1000509967 微秒，画布 2560x1600，粒子目标 819x512，2 倍采样。17.571 FPS，GPU 均值 49.022 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 13.252 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73samples/door73n/pregate.json` 的 SHA-256 为 `d3fe2e532ae81c9c6165cb88f10829a8cf343d1550faddb2b6bba5d1cb5e644f`。
- `.local/gfx-hil/door73n/console.log` 的 SHA-256 为 `3a2d4ee5b1155b494aa81b8aa3752e1fd5789824c7950cb5caa1ff6c3e1716df`。
- `.local/gfx-hil/door73n/boot.log` 的 SHA-256 为 `05e2ff3dccac4c878db23601c8b58f2bfe853010bf3eda1d3855dbd9b82eaca9`。
- `.local/gfx-hil/door73n/timing.json` 的 SHA-256 为 `19b33dc2bf69efc79eb4c18b2b4ed26c9b9d49f8671cb486b3e88e4f16acb778`。
- `.local/gfx-hil/door73n/result.json` 的 SHA-256 为 `36a79170a36eb049b7bd74733cd69999e40d4732be6dcbf8fa0e57f8c7a9ec8c`。
- `.local/gfx-hil/door73n/metrics.json` 的 SHA-256 为 `782ad00baa3fb64bec63cf4d7b2a2182e4323707be8934386fc2890c7987a788`。
- `.local/gfx-hil/door73n/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73n/requests.jsonl` 的 SHA-256 为 `a6eafa0fc1359928ec409502bb1cfd876c58df6c3c9d741253b2c833e60707e4`。
- `.local/gfx-hil/door73n/door-samples.jsonl` 的 SHA-256 为 `2e9af2a9a9c0bbd58e19cfc1a83f05b72c2853d40d4b6230a44c514a838e3d9a`。
- `.local/gfx-hil/door73n/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73n/samples1-window.json` 的 SHA-256 为 `32f89034fbfc14a05cc06e5b51936707e8de95e6a1821a42970f3f2d998a227a`。
- `.local/gfx-hil/door73n/samples2-window.json` 的 SHA-256 为 `2e6671ea2bfee630c5d56ae6a5e54650400eb4db77ff111f8a82ab2cd4b0c32b`。
- `.local/gfx-hil/door73n/repeat2-window.json` 的 SHA-256 为 `9f890e59d6802ca2a01c93bbc60204a6b7a75f8d7cb5ede89f900412a2b5c1c4`。
- `.local/gfx-hil/door73n/samples2/profile.json` 的 SHA-256 为 `1f004d19cc82cf15ac226a840cbb33545bbc10e5d46ebd65f9f97ac27cf43616`。
- `.local/gfx-hil/door73n/105.png` 的 SHA-256 为 `405c7d952ee8d89d36e1b1e7730060df39d8874b6c9a7798b45b83563f98ed32`。
- `.local/gfx-hil/door73n/107.png` 的 SHA-256 为 `9aa7a51f27b77e762e01811e079f09d8796869fb95f556833bae01abb4e5445c`。
- `.local/gfx-hil/door73n/109.png` 的 SHA-256 为 `b676dacdbcd9fbc16b772df6eeca8e5c85a7ff4b9da2ff5892558a4bf15fb1d0`。
- `.local/gfx-hil/door73n/111.png` 的 SHA-256 为 `67e76b96b1cbfd56771361ad43b96a94b48d4bc82f0918da22b95ac6275dffa2`。
- `.local/gfx-hil/door73n/113.png` 的 SHA-256 为 `62d26916767fca03d9e78f5f32ebd49a7c1fd24c468f123f93be763a12b5704e`。
- `.local/gfx-hil/door73n/samples1/profile.json` 的 SHA-256 为 `4c97e8f30b89106e75d7c4c2eeb1c4782952b5367b413d686942038d672ca76b`。
- `.local/gfx-hil/door73n/550.png` 的 SHA-256 为 `db1450fbaed88ba617c00718e10b9666f05f0e8013415a06723adc8099caa01f`。
- `.local/gfx-hil/door73n/552.png` 的 SHA-256 为 `2894493b6ee66f1f92dd372509e24b24c83e7327a1fa094a46d4c4d6947012e0`。
- `.local/gfx-hil/door73n/554.png` 的 SHA-256 为 `17179c0417f74d68887e193375a1f37d80855e8d216be262559cabd7eb62be21`。
- `.local/gfx-hil/door73n/556.png` 的 SHA-256 为 `a636f011ad8ef6d4dda9e1b52cba28277cc79c89f9af572d2f50f90729c8fd55`。
- `.local/gfx-hil/door73n/558.png` 的 SHA-256 为 `12c5d86fb6a31eb9338aae0c766299ce9cac4e0d0f5cd2e61ef1c4ec62ab96f0`。
- `.local/gfx-hil/door73n/560.png` 的 SHA-256 为 `589678c6a6f44e964c7f5577a4526e335ba265106dce896ef3080f51c8e43f79`。
- `.local/gfx-hil/door73n/repeat2/profile.json` 的 SHA-256 为 `292bbaa245c0356147bd6c0d0537f004a4759a8af93f47e49c8f89e4d33146d0`。
- `.local/gfx-hil/door73n/744.png` 的 SHA-256 为 `69862433cc22f83c540ab23c4e0554a3f79cce84fcde8f65385f93d372765d7b`。
- `.local/gfx-hil/door73n/746.png` 的 SHA-256 为 `7ad84ff7f7afeec48aefebbba9f74ed403338aa939657b2dc75f697f5362fbe8`。
- `.local/gfx-hil/door73n/748.png` 的 SHA-256 为 `48c69c797aa9f96575e60cbb78137a10f5be898ff98dde6809dd2a231479fcb1`。
- `.local/gfx-hil/door73n/750.png` 的 SHA-256 为 `cdb73c009471af115dcd81da0245a049012dc04a288cfbd00f784ee9cc76e57d`。
- `.local/gfx-hil/door73n/752.png` 的 SHA-256 为 `90536276b8c1fbcd9437cfede8dea6f2fe0e9f7ccad9c97443034bc9548f2eb8`。
- `.local/gfx-hil/door73n/754.png` 的 SHA-256 为 `e1fe171d5052e0fa234969630a551419ad97d1db310f7112ba59f869ec1c1d90`。
- `.local/gfx-hil/door73n/115.png` 的 SHA-256 为 `926efdc520be49168e59d5d05075f1fc01f3b05b93f2928f9b3136738d0b8eff`。
- `.local/gfx-hil/door73n/117.png` 的 SHA-256 为 `926efdc520be49168e59d5d05075f1fc01f3b05b93f2928f9b3136738d0b8eff`。
- `.local/gfx-hil/door73n/137.png` 的 SHA-256 为 `926efdc520be49168e59d5d05075f1fc01f3b05b93f2928f9b3136738d0b8eff`。
- `.local/gfx-hil/door73n/observe-error.txt` 的 SHA-256 为 `4cd25fc215ec8d49058d647f8904c72e6c2cc85cec8d07affcb30f254239a313`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/105.png`
- `.local/107.png`
- `.local/109.png`
- `.local/111.png`
- `.local/113.png`
- `.local/550.png`
- `.local/552.png`
- `.local/554.png`
- `.local/556.png`
- `.local/558.png`
- `.local/560.png`
- `.local/744.png`
- `.local/746.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/115.png`
- `.local/117.png`
- `.local/137.png`

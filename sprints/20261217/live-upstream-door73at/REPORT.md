# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73at`，日期 `20261217`。
- 提交 `18d853224f20a77c93d963aff44e6eb0a4122b16`。
- 会话 SHA-256 `7a571aaa645db10d170d67c8e1e61cf8220710387737803c8239108a942a3d61`。
- 镜像 `.local/images/door-73reuse/door-73reuse-debug-hil.img`。
- 镜像 SHA-256 `5670d5fd95c5af43027fcf399d36ac12405886218adf24cd7c55697cc9fde9c4`。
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

原生画布极高预设，连续 300.458 秒内完成 7940 帧，平均 26.426 FPS。

原神 7.3.0（1277），198 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.928 秒后核实自动返回 fastboot。

进程 380 在串口窗口内完成 7940 帧。最后一帧到窗口结束间隔 0.044 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 4339181088 至 4371181088 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。26.52 FPS，GPU 均值 29.907 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.319 毫秒。

合成每秒 26.430 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 111.652 毫秒。

1% Low 和 0.1% Low 分别为 18.090 和 12.394 FPS。帧时间 P50、P95、P99 分别为 39.472、46.091、48.895 毫秒。GPU 平均时间 29.976 毫秒，调度等待均值 11.362 毫秒。

进程 380 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 25.245、13.866 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73reuse/door73at/pregate.json` 的 SHA-256 为 `259c750d7c96d20e059b72b08f5cd035376ddd9651045c3f5cb912023e3f0b3b`。
- `.local/gfx-hil/door73at/console.log` 的 SHA-256 为 `24653fddaf6fe2d62a0776305227f70c5539e92cce0d730008998086f150c713`。
- `.local/gfx-hil/door73at/boot.log` 的 SHA-256 为 `df49d325854f15932ee8ee672b3f3870fa41a22e45473da9e5f59d423dcae009`。
- `.local/gfx-hil/door73at/timing.json` 的 SHA-256 为 `052e3ddd2407dbf0a0c74eb5625fd76d96ccf58be919839ea3f77487bba08a25`。
- `.local/gfx-hil/door73at/result.json` 的 SHA-256 为 `413b2262cc02d1c8f99adecd70d9c42bfdb1a2109da49a371993287db9681575`。
- `.local/gfx-hil/door73at/metrics.json` 的 SHA-256 为 `006d14bf27569e26b9648b09187288787ba11fc7d4a3b5463065744b856919d0`。
- `.local/gfx-hil/door73at/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73at/requests.jsonl` 的 SHA-256 为 `bc239f09df248be9087ee7ec32d77eb7ead09b2cbdaef4335c0c491b9ae3867b`。
- `.local/gfx-hil/door73at/door-samples.jsonl` 的 SHA-256 为 `78651192a1e5ea77d8ca2b713a7d0a35ec712cf67915c723394a01944a4ab041`。
- `.local/gfx-hil/door73at/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73at/door-window.json` 的 SHA-256 为 `1d500ebb439a957102e93b5969d7131a6286722a3fec4989fabbe9c3e1e53db7`。
- `.local/gfx-hil/door73at/door-state/profile.json` 的 SHA-256 为 `b4c8a781a10d6a9bbc30bc40f96d866ea37712a3f95c1439794ef70f407ad151`。
- `.local/gfx-hil/door73at/103.png` 的 SHA-256 为 `f23f09038ce38c480699b89dd23addfd18e4e1f9c0274d65c66cca29720a8733`。
- `.local/gfx-hil/door73at/105.png` 的 SHA-256 为 `089db0fc38145654df536863dc170fc0a30b2b40644b57d37955140e6e635e26`。
- `.local/gfx-hil/door73at/after-door.png` 的 SHA-256 为 `0b8eea97e0047b9e74b798af6a980275ea076d50c6a5aa092a57e481a5e004d3`。
- `.local/gfx-hil/door73at/home.png` 的 SHA-256 为 `ba26fe85c217c595cc35a85fb232033b519b993850dd6ce813ec9e512f1963b5`。
- `.local/gfx-hil/door73at/095.png` 的 SHA-256 为 `7a7d5f92b71034715d738708ee18dfca59fe002293cc805fe3a9b98915dd4fa4`。
- `.local/gfx-hil/door73at/115.png` 的 SHA-256 为 `648d4fedf3acadcf48d9713053af01a09a5c7e8dd9093450ff5922792a792b02`。
- `.local/gfx-hil/door73at/135.png` 的 SHA-256 为 `282196259ff4564e1d708d1e4586d4abb3ec7ce532d0c89a839919071d933eb4`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/103.png`
- `.local/105.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/095.png`
- `.local/115.png`
- `.local/135.png`

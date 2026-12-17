# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73p`，日期 `20261217`。
- 提交 `decf37b36f185041b66c319bd97dbd265772805b`。
- 会话 SHA-256 `e7c51f3526eaa520d896411a2c2fb05fff4e4d38765d8604f8755934e3dde6e4`。
- 镜像 `.local/images/door-73flow/door-73flow-debug-hil.img`。
- 镜像 SHA-256 `91b17620597051a8a53046ca1883a486df8b26790bf4702b7484a7dd0417591a`。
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

原生画布极高预设，连续 300.487 秒内完成 5373 帧，平均 17.881 FPS。

原神 7.3.0（1277），148 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 947.055 秒后核实自动返回 fastboot。

进程 362 在串口窗口内完成 5373 帧。最后一帧到窗口结束间隔 0.042 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 27423477130 至 27455477130 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.983 FPS，GPU 均值 46.826 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.227 毫秒。

进程 418 在串口窗口内完成 2098 帧。最后一帧到窗口结束间隔 0.027 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 27828065149 至 27860065149 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。18.125 FPS，GPU 均值 48.074 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.298 毫秒。

合成每秒 17.884 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 130.167 毫秒。

1% Low 和 0.1% Low 分别为 10.816 和 8.295 FPS。帧时间 P50、P95、P99 分别为 58.742、66.525、80.204 毫秒。GPU 平均时间 46.921 毫秒，调度等待均值 22.510 毫秒。

进程 362 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 30.147、10.348 毫秒。

进程 418 的 48 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 32.072、10.168 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73flow/door73p/pregate.json` 的 SHA-256 为 `9a444eb29e0de67995537d7d91a9376fe573196d6823b16109321228e0a55e82`。
- `.local/gfx-hil/door73p/console.log` 的 SHA-256 为 `46aa7a9cc17e2a948f770e85b312d12a8cd34af86ace001f18ec5e4efbdcabb9`。
- `.local/gfx-hil/door73p/boot.log` 的 SHA-256 为 `5019dd43f3bb62af28c220e97ca3892a81db71c9dad29ad8b51810c9b4eb5311`。
- `.local/gfx-hil/door73p/timing.json` 的 SHA-256 为 `328569f42c81e1eafe6744e9bf9379ba4e2298961746bf6fc3f29fd6b8148b65`。
- `.local/gfx-hil/door73p/result.json` 的 SHA-256 为 `0e36245df2a5790590a6bc7fa442a2cda1ab6744ea48c7e34a369d5f9da556d4`。
- `.local/gfx-hil/door73p/metrics.json` 的 SHA-256 为 `bab90d5609464f097c0837a6b2475f929df6588dd6b268b2221f101d310d01d8`。
- `.local/gfx-hil/door73p/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73p/requests.jsonl` 的 SHA-256 为 `d00ed2c1f336c2fbb1193f245336e3e496058d812679a315705e535201c722a2`。
- `.local/gfx-hil/door73p/door-samples.jsonl` 的 SHA-256 为 `464ee0e2318db4fcf23a6ffda7fcf6613d24b78d458b6c5e1f193a967125ce6b`。
- `.local/gfx-hil/door73p/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73p/repeat4-window.json` 的 SHA-256 为 `54e598298d7c73bc0a61f7f33bba46b421e486dd8ae2ae4a7bd871a97523e918`。
- `.local/gfx-hil/door73p/door-window.json` 的 SHA-256 为 `1ecaee7061466e2d5388e63c61177b9267ba87f51813c150393693a3be17d527`。
- `.local/gfx-hil/door73p/door-state/profile.json` 的 SHA-256 为 `bec78ca823448cbde43c6d9e84b76dff9767714aefa63d72e05409074e0a326b`。
- `.local/gfx-hil/door73p/122.png` 的 SHA-256 为 `5c5df1f2507385c0f60118bb0f9e7de23f1fc2e3a7c92cac6f156eceb4699e8b`。
- `.local/gfx-hil/door73p/124.png` 的 SHA-256 为 `441c03685be99ddca305b0e15837df81cdc3c15ed58f24abb252405bcbfe26c5`。
- `.local/gfx-hil/door73p/repeat4/profile.json` 的 SHA-256 为 `d1f99d6d49665207dba1f6b5391167b8be9b607a18847fcff36b41b794e7e7f6`。
- `.local/gfx-hil/door73p/748.png` 的 SHA-256 为 `7744cbc83318e9327101fa1d376b47d21285dfb5e1d6c4e7458b0b5a902f6c14`。
- `.local/gfx-hil/door73p/750.png` 的 SHA-256 为 `c034c8bd0d8cd31555a852e381fdc9cebe13e902b852142556aac410259a6d4e`。
- `.local/gfx-hil/door73p/752.png` 的 SHA-256 为 `36dcb4a3cf41a07c5d7f92e82a51324f5150e0ad874c68f2ae9a19b164671780`。
- `.local/gfx-hil/door73p/754.png` 的 SHA-256 为 `628678772aaf591c3db94e67994ff19004e023f6640b06698f96918c9a650919`。
- `.local/gfx-hil/door73p/756.png` 的 SHA-256 为 `0a1a56b08ea67614a4fc6c0df8e563598df8189774d6f4b74baa0a393c178a83`。
- `.local/gfx-hil/door73p/after-door.png` 的 SHA-256 为 `3e0745e048cd44c389a38b1325608ee5f6510e74fd1e37a6fb62f663d7d8e18d`。
- `.local/gfx-hil/door73p/home.png` 的 SHA-256 为 `8f93f5f7076333e5a4d935570a4f3b9317db7838154dd8ad30543bb333567e32`。
- `.local/gfx-hil/door73p/116.png` 的 SHA-256 为 `9c876244eaaea23a78d16122589507c5525c0990b71fa3864b5fa04cc2593a0f`。
- `.local/gfx-hil/door73p/136.png` 的 SHA-256 为 `e65c0e00f0d59203723b6c03a6f641d06e8717913d47f608328bc4043f34ac0d`。
- `.local/gfx-hil/door73p/156.png` 的 SHA-256 为 `faa671baafbd2ec2b5c3d1f3241b817cd6d00e0213223cd83e32e953725b339b`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/122.png`
- `.local/124.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/116.png`
- `.local/136.png`
- `.local/156.png`

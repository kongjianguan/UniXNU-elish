# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ad`，日期 `20261217`。
- 提交 `e8d1df1e29f380986bdc65d11e501dd488cf699f`。
- 会话 SHA-256 `d26be687f48855dad0dc258c2c0e715ffd598e29fa142d397513513f3322a36e`。
- 镜像 `.local/images/door-73steady/door-73steady-debug-hil.img`。
- 镜像 SHA-256 `f4e68165b3eb3a216e69e684e451709bd3482c7ee2b435f10d3713199f34a96e`。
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

开门画面确认前出现 GPU 重启，未能进入 300 秒正式窗口。进程 356 继续运行，现场采集后已退出原神。

原神 7.3.0（1277），175 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.839 秒后核实自动返回 fastboot。

同步点 15395，串口第 22718 至 22874 行，最大间隔 1.193623 秒，帧序号 6733 至 6734。

重启后诊断区间 [806854580, 879595798] 微秒，23.068 FPS，GPU 均值 32.202 毫秒。238 条渲染计数，转换深度状态 0 次。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73steady/door73ad/pregate.json` 的 SHA-256 为 `62754cae79f1357c40a948a32cd9383ae4d63cb72d89980027386cbc6b7f2806`。
- `.local/gfx-hil/door73ad/console.log` 的 SHA-256 为 `be122f5a3256ab47eb3c9998b6649df3b1051c544c00489c270b392a026f89d7`。
- `.local/gfx-hil/door73ad/boot.log` 的 SHA-256 为 `c66cdb7cff95a6b043a1ee93309bc15f18d9303fb7b5781c7ab7ff09e1d11dc7`。
- `.local/gfx-hil/door73ad/timing.json` 的 SHA-256 为 `cba92fc7ecb414fb6703a7eb3a1626c2d90cc4e017eaed1f943f783851fe3c1f`。
- `.local/gfx-hil/door73ad/result.json` 的 SHA-256 为 `113b1d3fb67d73cbac2d725b9cf95b443104dccaba7c594164a01f7bd27d50b4`。
- `.local/gfx-hil/door73ad/metrics.json` 的 SHA-256 为 `f9656f75db51e2ae6ed9a3dbff7ba2ece202e63f76d9ed6acd7295297291225e`。
- `.local/gfx-hil/door73ad/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ad/requests.jsonl` 的 SHA-256 为 `d3c94c8136bea86c80bad6d76a319221b9509f42556b9498cf730b2ab1e0197e`。
- `.local/gfx-hil/door73ad/door-samples.jsonl` 的 SHA-256 为 `1759d7a96e9982e67fc559d72fd1a1aa6ad0feaa971e23ac8a4e6c22eb67a88a`。
- `.local/gfx-hil/door73ad/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ad/door-state/profile.json` 的 SHA-256 为 `c8a0b08503a814de1e3f4830b55e5c393ca1e8342aa6c8e4c944a4de4a2b1b71`。
- `.local/gfx-hil/door73ad/active/profile.json` 的 SHA-256 为 `59b254b80334ea9f4405bf085943e212c0244e901315e72cb84c238ea3089bab`。
- `.local/gfx-hil/door73ad/observe-error.txt` 的 SHA-256 为 `3e2433cf781ab76df253e9ee0d6afa3bdcb97388b7345ef1656207cd1876d815`。
- `.local/gfx-hil/door73ad/ui-match.jsonl` 的 SHA-256 为 `c5a6b0252889a2fea63ed31901d585a66099e91b56332e6b0d5ef9c5699864f5`。
- `.local/gfx-hil/door73ad/diagnostic.jsonl` 的 SHA-256 为 `817277910879ee69fb052a9cc526fdcc0cf079984f57a765271bb5aa577ce068`。
- `.local/gfx-hil/door73ad/home.png` 的 SHA-256 为 `4c34dc9bd68a1194cdef3d6c39573d3978663f958f7011000ea9d190af33a19e`。
- `.local/gfx-hil/door73ad/185.png` 的 SHA-256 为 `39db486b9fda6edb5b4178bb0b6fc6aa8ac8b67bc11c581f3bcfe9242848068f`。
- `.local/gfx-hil/door73ad/203.png` 的 SHA-256 为 `86b50a0238445cdce7ccf8258df1b60d4e0f587d5bd3129bcc341c312913ec60`。
- `.local/gfx-hil/door73ad/217.png` 的 SHA-256 为 `e8e1809cd549bfa47449622b7117252149c73a66de62444b20a50323e605f746`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/185.png`
- `.local/203.png`
- `.local/217.png`

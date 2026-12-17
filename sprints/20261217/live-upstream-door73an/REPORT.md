# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73an`，日期 `20261217`。
- 提交 `09d79513ac5577aaa1f8147a77e987c74eaab90b`。
- 会话 SHA-256 `b49a4258e94648158d933b02067826f5b56ef8785de9b5578a336cac5ec99be2`。
- 镜像 `.local/images/door-73closed/door-73closed-debug-hil.img`。
- 镜像 SHA-256 `50b7865b438f4572e5b3ba8ecfa97dd5663a7b17ffbafb67679f515a5e457aa2`。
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

开门画面确认前出现 GPU 重启，未能进入 300 秒正式窗口。进程 367 继续运行，现场采集后已退出原神。

原神 7.3.0（1277），189 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.687 秒后核实自动返回 fastboot。

进程 367，同步点 4263，串口第 6808 至 6988 行，最大间隔 1.143982 秒，帧序号 1213 至 1214。

进程 469，同步点 23262，串口第 30960 至 31112 行，最大间隔 1.186258 秒，帧序号 8009 至 8010。

热启动进程 469 在恢复后区间完成 1670 帧，24.398 FPS。进程读取的调试选项为空，粒子颜色附件 UBWC 仍生效，此段没有变更压缩条件。

重启后诊断区间 [450863810, 600033897] 微秒，23.825 FPS，GPU 均值 30.300 毫秒。606 条渲染计数，转换深度状态 66 次。

图形内存拒绝累计 0 次。GPU 重启 2 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73closed/door73an/pregate.json` 的 SHA-256 为 `0efbab1a7a989baca98b6c7573cff624a66b4553c6e337a8c1a1934d5a374d40`。
- `.local/gfx-hil/door73an/console.log` 的 SHA-256 为 `171e3ca5cd430d2a107135a9b5e94f45db0726c101e4fd6dd41141079b606736`。
- `.local/gfx-hil/door73an/boot.log` 的 SHA-256 为 `676009bf8af4321435c1dee8cafb03f42b7159d07e09c0bca08d73f792e38923`。
- `.local/gfx-hil/door73an/timing.json` 的 SHA-256 为 `8ede717bd9f3a6e5f07faf785ce52c78f8290c692fca9503561d1a02b6dd5f98`。
- `.local/gfx-hil/door73an/result.json` 的 SHA-256 为 `c678a425653dd6c1a89583aae3b1b9e719610f76006190af82027a91c5cdceee`。
- `.local/gfx-hil/door73an/metrics.json` 的 SHA-256 为 `341fc9f122b4fe96031d8676f125ccdd274a9fb93675691379c12948cab92ca5`。
- `.local/gfx-hil/door73an/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73an/requests.jsonl` 的 SHA-256 为 `5b3dd0fda6e30ea8d919ca8baf0059ee690cd848052baf00baee03bb528619ca`。
- `.local/gfx-hil/door73an/door-samples.jsonl` 的 SHA-256 为 `2bd3b0e16c8cc6908c20a312ca7cf1e5bccd6dfa5e9b380046607eea40c2cfef`。
- `.local/gfx-hil/door73an/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73an/noubwc.jsonl` 的 SHA-256 为 `5afc861f6f5069354fdaaaa8ad7c99eecad45701b114edda27ca41dbaaab955f`。
- `.local/gfx-hil/door73an/noubwc/profile.json` 的 SHA-256 为 `e0a9daea7b0bebedc6e5450cc7f8409b2d8fb5add1d97b2a4afa9312fc2b0710`。
- `.local/gfx-hil/door73an/704.png` 的 SHA-256 为 `0bda495860baee27a14915c2cb68d1412d3c28e976e77f55a5961c4a1b6668cc`。
- `.local/gfx-hil/door73an/748.png` 的 SHA-256 为 `cc0edb66d525f73302d2a43cc3b4e9831debbd4e0d6739b08111a60c6074c697`。
- `.local/gfx-hil/door73an/750.png` 的 SHA-256 为 `00a70e0d8dda1c35ec6d773b519d816fd63f9c336d7850b2858a23cd7a52edba`。
- `.local/gfx-hil/door73an/752.png` 的 SHA-256 为 `c6ddba9b2f8b0275bb406ef0a0d0b3c0ca7b6287844e36a708aab77f901fedb5`。
- `.local/gfx-hil/door73an/door-state/profile.json` 的 SHA-256 为 `c2a7bc7065c72ad7a0300336a37429341e1613c2618888d9910640842657c5bf`。
- `.local/gfx-hil/door73an/active/profile.json` 的 SHA-256 为 `b498842fd0e80a958560507bd34bd72e855dbce7ffdc0a1d15b8bc398000fa37`。
- `.local/gfx-hil/door73an/observe-error.txt` 的 SHA-256 为 `b0eba948bc59724c5e1dc2b89428c92feab754189efd558139eeb231f37e8ce5`。
- `.local/gfx-hil/door73an/ui-match.jsonl` 的 SHA-256 为 `7a9816c73b767ac84a8bf4f27efca064dbde95fc9f665645ac4328bae787201c`。
- `.local/gfx-hil/door73an/diagnostic.jsonl` 的 SHA-256 为 `af0fdda163c63c33f100370e11d6a822e19854350bb84f3ce12a77d1e7d0a4c3`。
- `.local/gfx-hil/door73an/home.png` 的 SHA-256 为 `94e97022b1fd1aabca56977db8d54ee993a54fb72418326648399bb70f756ee3`。
- `.local/gfx-hil/door73an/108.png` 的 SHA-256 为 `2b6b7c14e201ddcd146d53de0db4fdc2759c2c70aeb9fb1abd2804508c98e41c`。
- `.local/gfx-hil/door73an/126.png` 的 SHA-256 为 `3db9397f3e0c0f63ef6a7bd3c11007f339eb007c662484a3ffb8b6e91fbc7649`。
- `.local/gfx-hil/door73an/142.png` 的 SHA-256 为 `5f93b7c2a982a817073cd2ea9e7f0866d67573a818573ebc0838c7f1297c57d2`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/704.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/home.png`
- `.local/108.png`
- `.local/126.png`
- `.local/142.png`

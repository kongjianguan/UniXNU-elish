# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73aj`，日期 `20261217`。
- 提交 `076ba63b2eda6952180742387e9a0b337449ab0f`。
- 会话 SHA-256 `ff28516d0d2f6fd3363df6259b31d30f7fc5dd3935be646ba0dfb69332a58cfb`。
- 镜像 `.local/images/door-73sections/door-73sections-debug-hil.img`。
- 镜像 SHA-256 `83b9e4ca3691708ecc57618b77bfbe0499278a26baa70724f6d675b927676f2a`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 240.030 秒，未完成 300 秒验收。

原神 7.3.0（1277），184 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.768 秒后核实自动返回 fastboot。

进程 358 在中断前的窗口完成 5277 帧，区间平均 21.985 FPS，仅用于诊断。

观测窗口期间，同步点 14171，串口第 21235 至 21365 行，最大间隔 1.085432 秒，帧序号 6231 至 6232。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73sections/door73aj/pregate.json` 的 SHA-256 为 `9fb532dcc89371e68611108257c65488950fee7fe6fd37eb755b4313ad7a6ce4`。
- `.local/gfx-hil/door73aj/console.log` 的 SHA-256 为 `662248fe31abeae8ee9cd1c7ae9e022e0071c8d6358a8661dd18e3b3c2df6a8f`。
- `.local/gfx-hil/door73aj/boot.log` 的 SHA-256 为 `c4becf73fced02eaeeafe46a9d34078766da40a35b639f437f4abee8f3715165`。
- `.local/gfx-hil/door73aj/timing.json` 的 SHA-256 为 `6f1380eb18b83e37a9fd72620089b76aed9cfc672ac2dc9060069b5189a76d4f`。
- `.local/gfx-hil/door73aj/result.json` 的 SHA-256 为 `bb04394622496a51d2bd5b649a9a5d585d9e1bc6c0ae59b72151dc5440b1d244`。
- `.local/gfx-hil/door73aj/metrics.json` 的 SHA-256 为 `8fff0a7def6ddbb1df42a9a7159b69f8a64dae576337ab084ba09fc1525e297d`。
- `.local/gfx-hil/door73aj/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73aj/requests.jsonl` 的 SHA-256 为 `ddab2921cd5403c87ab030fbc0dfda5dc7f645e8705bd30411fbb6b8c23ef145`。
- `.local/gfx-hil/door73aj/door-samples.jsonl` 的 SHA-256 为 `3df05c4ed67fb552dbd6d13d9cced62a9a3d3b884509993532cc1da217f3a9ec`。
- `.local/gfx-hil/door73aj/door-state/new-reports.json` 的 SHA-256 为 `e0fc8b43d117c9a4b83199dba5f3543fcc74ef6ac6040fce0d98b39cda7fd7ee`。
- `.local/gfx-hil/door73aj/door-state/profile.json` 的 SHA-256 为 `3a09089c74106cbbd1b8dd2118c7230ed0907d098385d158947b8f366454a771`。
- `.local/gfx-hil/door73aj/observe-error.txt` 的 SHA-256 为 `1afcfefbee0dd4c12c2b7695bff2703c11b6980f5f7e08e98273867a318ededa`。
- `.local/gfx-hil/door73aj/ui-match.jsonl` 的 SHA-256 为 `6217a459fa6bf53e8272ad49ee128ab012ac163a84c155030aeb825ca6745ba0`。
- `.local/gfx-hil/door73aj/diagnostic.jsonl` 的 SHA-256 为 `b142fb482b52f16e1d8413ac7e54f6fe8c4f4fbbfa2e3e85a8295491e48d89f7`。
- `.local/gfx-hil/door73aj/door-ready.json` 的 SHA-256 为 `61aa0eb2bf0b1bf87e792b98348abe3edcd2453b90b8d3615355cbe9744c0704`。
- `.local/gfx-hil/door73aj/home.png` 的 SHA-256 为 `e9c32267f55911e64c1304c9074d08367a312fedec49d0de28ba4a483b6b5d38`。
- `.local/gfx-hil/door73aj/092.png` 的 SHA-256 为 `5e2eefb2d80d90a9a4a95301e1fd43faa48ea76acbee071d88a2c09f5b06668b`。
- `.local/gfx-hil/door73aj/130.png` 的 SHA-256 为 `6a9cefc3be2ea3bd642f22ff12fa186d72a13be34bfc823ad7970a9742e76fa0`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/092.png`
- `.local/130.png`

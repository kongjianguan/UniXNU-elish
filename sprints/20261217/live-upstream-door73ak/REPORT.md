# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ak`，日期 `20261217`。
- 提交 `554733c24715ba87260dc7fa05c41a466a0313e0`。
- 会话 SHA-256 `53bb48a5248bb1939c157215d04c9dcac267a0eb338ea35a6a65caf986d9ff66`。
- 镜像 `.local/images/door-73depthsync/door-73depthsync-debug-hil.img`。
- 镜像 SHA-256 `9efd37015748a44d615ca306ecd518659374a3e71de0cb52af3873b2c34efa51`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 180.035 秒，未完成 300 秒验收。

原神 7.3.0（1277），186 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.924 秒后核实自动返回 fastboot。

进程 355 在中断前的窗口完成 4162 帧，区间平均 23.118 FPS，仅用于诊断。

观测窗口期间，同步点 11346，串口第 16970 至 17098 行，最大间隔 1.334679 秒，帧序号 4763 至 4764。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73depthsync/door73ak/pregate.json` 的 SHA-256 为 `c30a5c7ccda9ed558f097787cbacc1a6c049326f77ea75ea866abc3cf11bb492`。
- `.local/gfx-hil/door73ak/console.log` 的 SHA-256 为 `a907bf76d73a8529a4c3b1ba55e17ac72b25ab8fbe664f73c9521d07d26acf71`。
- `.local/gfx-hil/door73ak/boot.log` 的 SHA-256 为 `04de253fc06a7138b62b05d7ef359438a00ddffeeb004e607039c9eb934ad90f`。
- `.local/gfx-hil/door73ak/timing.json` 的 SHA-256 为 `280e052314ad0c3c182b973a45c853233cb1dfa229065d65bd6a634095ef5352`。
- `.local/gfx-hil/door73ak/result.json` 的 SHA-256 为 `f738b2da36f884d51ba87f9dd1edd8cb0e58491673ed268bdc1a41f69d9a0852`。
- `.local/gfx-hil/door73ak/metrics.json` 的 SHA-256 为 `ae9cb1e3b513bc6bcd8529999e228164cf0ddb655be48285a6d8422bcb105d40`。
- `.local/gfx-hil/door73ak/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ak/requests.jsonl` 的 SHA-256 为 `9c6e08490b31dd3976eaa102286e282fd13a5523fe1c2dac4d012f38cc8d330e`。
- `.local/gfx-hil/door73ak/door-samples.jsonl` 的 SHA-256 为 `369bd8fd72f28c8be011d72e07b34855e362b7a9a7c1ff944fb304631f082208`。
- `.local/gfx-hil/door73ak/door-state/new-reports.json` 的 SHA-256 为 `f57ce167aa881404a657d7722166e92f24774e5435f7432a9a8ee01dd5cd800d`。
- `.local/gfx-hil/door73ak/door-state/profile.json` 的 SHA-256 为 `556ed991d8ffa1b1f23edf5e1e3b6c38cb99950fe064903b867942c0ff991a52`。
- `.local/gfx-hil/door73ak/observe-error.txt` 的 SHA-256 为 `06d6ae7f706f6150a0679ad9671fea43d8b9e61b1cc80e632ac94a51f016ef07`。
- `.local/gfx-hil/door73ak/ui-match.jsonl` 的 SHA-256 为 `24db4c0f1159e8af25ba074cb187eddeffaa60a64f28d1cc1b04779b806d169b`。
- `.local/gfx-hil/door73ak/diagnostic.jsonl` 的 SHA-256 为 `9cbef74c1f33b593878c89752d4edf8a61bbac6421eafc27d6198efe340ed1d8`。
- `.local/gfx-hil/door73ak/door-ready.json` 的 SHA-256 为 `1aa031f94590b0e9eda9f230f898cba2693339a86e8462250673f639c66c36f3`。
- `.local/gfx-hil/door73ak/home.png` 的 SHA-256 为 `8ebcdc17c2ef64f7039636e4e2713347a86cbf06323b1368d6e4d5e7762061ea`。
- `.local/gfx-hil/door73ak/091.png` 的 SHA-256 为 `faecb63362191ffb234af0e517e08985d7b826497e688b972b7467c27f5de545`。
- `.local/gfx-hil/door73ak/117.png` 的 SHA-256 为 `560e3ba623a3eb360699c31261fef8c070bd83c9200fc2ea8b7b2b5db9f5b016`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/091.png`
- `.local/117.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73z`，日期 `20261217`。
- 提交 `07b1b6dfe74fdef72bcb1cf2b82045abb84e62f3`。
- 会话 SHA-256 `41e238d47b1087d2eb220e9d48cb71556e9a655011e107455ab08d8bec60d4e6`。
- 镜像 `.local/images/door-73scope/door-73scope-debug-hil.img`。
- 镜像 SHA-256 `14907e7b4ae871588c56e0089ff2e258b35e384945d43c27ed79f855b034584e`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 240.025 秒，未完成 300 秒验收。

原神 7.3.0（1277），162 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.596 秒后核实自动返回 fastboot。

进程 354 在中断前的窗口完成 5222 帧，区间平均 21.756 FPS，仅用于诊断。

观测窗口期间，同步点 14959，串口第 22844 至 22979 行，最大间隔 1.064130 秒，帧序号 6597 至 6598。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73scope/door73z/pregate.json` 的 SHA-256 为 `2c144168284f8b99499510d226129e3af58161a0060d45030a04f7e6a0e0fb6f`。
- `.local/gfx-hil/door73z/console.log` 的 SHA-256 为 `6ea8442208c7cd6622363c9f16b589410d24bfee9b1dc69f05f004779d37948f`。
- `.local/gfx-hil/door73z/boot.log` 的 SHA-256 为 `6f92974c8bcec29b3582d8190f3812fc591d05f5a1c12ad8426996cb70c8c10c`。
- `.local/gfx-hil/door73z/timing.json` 的 SHA-256 为 `56c3b8b22c0426c2775ef51c1885a0f45792ec96c9a889726c9fa14662bd1fbe`。
- `.local/gfx-hil/door73z/result.json` 的 SHA-256 为 `8f48f5a5f7807b6c982eec7ec0df87ee8705e2173571b08c942392fb6f32a04d`。
- `.local/gfx-hil/door73z/metrics.json` 的 SHA-256 为 `cf2f4c282aa0227c363c086d2e0ce2a338d58cc9711a763c37971b9d4c05c22b`。
- `.local/gfx-hil/door73z/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73z/requests.jsonl` 的 SHA-256 为 `04b37694f9f0ee553405973249aa466999617763737c964eebc54efa780aea6f`。
- `.local/gfx-hil/door73z/door-samples.jsonl` 的 SHA-256 为 `e37d4473871ffe8a0a87d6e56be6bb0df945a549bee651dbc353ec50c91deb81`。
- `.local/gfx-hil/door73z/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73z/door-state/profile.json` 的 SHA-256 为 `41302fbafc26aecb8ce584e38d484384f94687e2ec877eafc06c18b339f1eb79`。
- `.local/gfx-hil/door73z/observe-error.txt` 的 SHA-256 为 `365b8ac24528c615936a2c154481edc63ffa8d3a3249014451b6581922120b4e`。
- `.local/gfx-hil/door73z/ui-match.jsonl` 的 SHA-256 为 `15c41ec6d691043685d1cf2b792f133e9e9e4b6aece97ec3f4b667992acc7e6f`。
- `.local/gfx-hil/door73z/diagnostic.jsonl` 的 SHA-256 为 `ac464e12a9b0b7ffa96ad186271c09578a1c8c8c97c1e917776dcac9861c7edf`。
- `.local/gfx-hil/door73z/door-ready.json` 的 SHA-256 为 `fd9d6cd61af2b18b322845f7f9bfbd8a4ae4e52ade07e7f6bea09a2e8a0c82a1`。
- `.local/gfx-hil/door73z/home.png` 的 SHA-256 为 `327f52da2af88e5270b304c360186b49ae6df1a497ef536de319fa2c7f81b081`。
- `.local/gfx-hil/door73z/101.png` 的 SHA-256 为 `d6fdacceaaa63de69f975084baf6792150ba631cc0a3ea7d3aed3dee982c5a43`。
- `.local/gfx-hil/door73z/135.png` 的 SHA-256 为 `c466163f5215a22a99dd869314001dd229864a518385d82899f7d377e1c4411c`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/101.png`
- `.local/135.png`

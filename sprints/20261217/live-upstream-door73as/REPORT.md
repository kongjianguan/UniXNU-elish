# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73as`，日期 `20261217`。
- 提交 `c2637ac9810dc1aaa4afb790ddedd964b61aa8f4`。
- 会话 SHA-256 `f8a4fbb88df4c6904d0a1bbafcb25778fcb26bf207de12a9b0157d17204010c6`。
- 镜像 `.local/images/door-73waves/door-73waves-debug-hil.img`。
- 镜像 SHA-256 `be310a2e0b72ba18b7cece2d6ac9713af3ff061a5d2b6e321b2de1d6f9b3475c`。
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

原神 7.3.0（1277），198 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.635 秒后核实自动返回 fastboot。

进程 356，同步点 6533，串口第 9869 至 9990 行，最大间隔 1.473324 秒，帧序号 2304 至 2305。

重启后诊断区间 [1039081026, 1196343242] 微秒，24.729 FPS，GPU 均值 30.002 毫秒。569 条渲染计数，转换深度状态 66 次。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73waves/door73as/pregate.json` 的 SHA-256 为 `d4ed738e826f6d7f11e988e9ddbfb8e778e910dd89228057058a9177c99413f4`。
- `.local/gfx-hil/door73as/console.log` 的 SHA-256 为 `0f55d04900ffad4159182b212e3fd4fc29c428e5e839137c3e0b299f6774f39a`。
- `.local/gfx-hil/door73as/boot.log` 的 SHA-256 为 `fc7c052a7f6ed268859fd80450833cec3bb705a87bc8bf6ccb950432c75e164a`。
- `.local/gfx-hil/door73as/timing.json` 的 SHA-256 为 `481af7b82bb17173791c3135fda6309ec901d67e3fe1afd2bd7bc56e91988356`。
- `.local/gfx-hil/door73as/result.json` 的 SHA-256 为 `f1f1410bcbf4e6fc2c497b43f9b35c86f343fe4c684d696548ce068367912629`。
- `.local/gfx-hil/door73as/metrics.json` 的 SHA-256 为 `daf284d965f0e4b6f6a2f1434e8a5597c770d0278e5f07c35ecae2b04c2fc54c`。
- `.local/gfx-hil/door73as/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73as/requests.jsonl` 的 SHA-256 为 `36ad44badb3e205cd01fe9c1e45f223469d88915d148a03c14af11eab3bc2610`。
- `.local/gfx-hil/door73as/door-samples.jsonl` 的 SHA-256 为 `8d2ac36c37477f118cd4fb164955c3619a6bbe9e5cf80858e2a49de38e133e82`。
- `.local/gfx-hil/door73as/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73as/door-state/profile.json` 的 SHA-256 为 `06574f54faf129d977f85db8911bec8d11b613deba3b70e5c31abd8eb9b93113`。
- `.local/gfx-hil/door73as/active/profile.json` 的 SHA-256 为 `bf8efac9a797d03d90bc402e4f8fa27b959992c2a7c62c10eacd7c8b773b0c4c`。
- `.local/gfx-hil/door73as/observe-error.txt` 的 SHA-256 为 `2669b4ab33abd06105f107621bcbea3065a5b94035bc6c0e7e753ed87949656e`。
- `.local/gfx-hil/door73as/ui-match.jsonl` 的 SHA-256 为 `ee75f18b98214616027de2671ebf4126efb25bf4c0dda7691118b727082c6622`。
- `.local/gfx-hil/door73as/diagnostic.jsonl` 的 SHA-256 为 `396efc8009449f6bf33185700195f1e2ba2e295454b3e503cb3e9e7b6d08253d`。
- `.local/gfx-hil/door73as/home.png` 的 SHA-256 为 `703829b2bea11fbd53c023b741ce5826d54a86c8ac4f62f63152d2a607f98f13`。
- `.local/gfx-hil/door73as/120.png` 的 SHA-256 为 `a82267fd0ff3023d12beb69cc934841c44f8c8904dcc6dae7880a9fd0bf67261`。
- `.local/gfx-hil/door73as/146.png` 的 SHA-256 为 `26b3fb6df47fdf5b003496c7edf428ea0a83684fb10ad9e46f264ff37cf5c521`。
- `.local/gfx-hil/door73as/170.png` 的 SHA-256 为 `7a04bc41f8cb20dd66bbd5c180172ec2bfa176feca2e74a88a3a7fd80e57bdac`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/120.png`
- `.local/146.png`
- `.local/170.png`

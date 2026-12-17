# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73f`，日期 `20261216`。
- 提交 `9f86243265ea0406528373cb35784628d12371fe`。
- 会话 SHA-256 `908e5ffb729a368af724cc23bc5472b6ec931b9e816eb1df78b7625b7a07e326`。
- 镜像 `.local/images/door-73light/door-73light-debug-hil.img`。
- 镜像 SHA-256 `2d556ee76207b85786b6b6098317bf0460fea1aaf074e8c31ff34936c9e952c6`。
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

使用系统内存渲染时，三维背景保持黑色，GPU 重启两次。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.673 秒后验证设备自动返回 fastboot。

游戏设置显示自定义 60 帧。最终画布为 2560 × 1600。第 4 个渲染步骤的三张材质纹理和深度纹理均有非零数值。第 13 个步骤读取了这四张纹理，绘制延迟光照、天空、雾和粒子。该步骤输出的 HDR 纹理均匀抽样 8 行，共 13104 个像素，RGB 峰值均为零。第 15 个步骤的时间抗锯齿读取了这张纹理。

使用 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73f --between 091.png 103.png` 复核。截图间覆盖 27 秒完整计数，176 条游戏完成记录，系统合成增加 176 次。平均每秒完成 6.519 次，平均 GPU 时间 145.740 毫秒。7 张截图完全相同，未启动正式开门观测。GPU 第一次重启之前已经黑屏。

内核统计显示 GPU 重启 2 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73light/door73f/pregate.json` 的 SHA-256 为 `c81486335c66a283ece9cb25c20f4315d664575adb133c7ac3d4f5e632dc876d`。
- `.local/gfx-hil/door73f/console.log` 的 SHA-256 为 `9ba00ee40f8b25fc2657a9a7f83b30c889e00cb5ab34ad8704027723dc47e358`。
- `.local/gfx-hil/door73f/boot.log` 的 SHA-256 为 `0458d6438dbd6193351bd3a92327480134b8e13b8f6e2bb19f9c6ceb63dd2225`。
- `.local/gfx-hil/door73f/result.json` 的 SHA-256 为 `b9be49d28ef8bedff74f1bdd34d475725eba4e9d75592e7c4a40af8fe168b8d7`。
- `.local/gfx-hil/door73f/metrics.json` 的 SHA-256 为 `385bfe567a0df974a76aefcf551e365dcbfa91c420e64f01fdae3455e0c2b128`。
- `.local/gfx-hil/door73f/timing.json` 的 SHA-256 为 `8079d69246d45e8e10e22cf481518b0132ad3cc9b298939d5d86333b5ba008c1`。
- `.local/gfx-hil/door73f/requests.jsonl` 的 SHA-256 为 `23b727bf13ad8b82f605cd6d2efcadeec54cf728811edeefea9735d3696369e5`。
- `.local/gfx-hil/door73f/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73f/door-samples.jsonl` 的 SHA-256 为 `082d6656151d6c7215ed0a48b01ce708b3d775033b3bbef3a0f0d7610c19c709`。
- `.local/gfx-hil/door73f/door-state/profile.json` 的 SHA-256 为 `3043a8d25eb55fd6d75634fef00efa2b84e66f492d2f40a98f3d2b88eca7133a`。
- `.local/gfx-hil/door73f/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73f/lock-ready.json` 的 SHA-256 为 `75615dda95f33eb785eb58c2324747c2fb14706879a6db1638c5dd4a634fc9aa`。
- `.local/gfx-hil/door73f/desktop-ready.json` 的 SHA-256 为 `1f0c80b7a4a48bfc13f80600e4586cade332bba2adb0eca8d77dc72453a8a79d`。
- `.local/gfx-hil/door73f/054.png` 的 SHA-256 为 `dd1105ecced8c524128efc17045a8e17405f0b6a95fdd8086b6f4ea5c4456c9a`。
- `.local/gfx-hil/door73f/060.png` 的 SHA-256 为 `dfc4c252df19bb706d4a7f750ff0c99c5710d2fa6aeb509419035fc7ec491485`。
- `.local/gfx-hil/door73f/091.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73f/103.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73f/129.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。
- `.local/gfx-hil/door73f/home.png` 的 SHA-256 为 `77627022003586571d16a3a075f624cef7eea487c211444e61d2f04bfcf93a16`。
- `.local/gfx-hil/door73f/diagnostic.jsonl` 的 SHA-256 为 `c582a30649f2b22483fa3914a821dbca8a19c55544bf24ef280e577f3ed8f474`。
- `.local/gfx-hil/door73f/light/profile.json` 的 SHA-256 为 `6d3ff4385a14f74ae55cae5b55d9f78740a239c1e4754c3ad2ac13e3c62adbbd`。
- `.local/gfx-hil/door73f/light/shader-draws.json` 的 SHA-256 为 `722319c0ca9a3a53fe8c773cc94f0450b63e5876746324f5e6f618980ffa4cc5`。
- `.local/gfx-hil/door73f/settings/captures.jsonl` 的 SHA-256 为 `d2e4cafc1259beb0c6ab320786c6a5f6f8a5b5f86184f1ae8e4baee445022f6a`。
- `.local/gfx-hil/door73f/settings/520517513645375.png` 的 SHA-256 为 `df78360caad732ec45ddf5aab24692cc601e998c25ec7b1e0fdeda91d5d48111`。
- `.local/gfx-hil/door73f/settings/520528233662583.png` 的 SHA-256 为 `dcd439bd23ec8233308418cd7c16d30e09bed4b1374fbaff16aee194ec7c897b`。
- `.local/gfx-hil/door73f/settings/520537903061041.png` 的 SHA-256 为 `70af7b4dd47f3c6494a1d130d9e07a0887142b042a35e39c356fbed5aa0680f8`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/054.png`
- `.local/060.png`
- `.local/091.png`
- `.local/103.png`
- `.local/129.png`
- `.local/home.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door10`，日期 `20261216`。
- 提交 `49170b55a382f60185b5c214608509e7f8d04c5d`。
- 会话 SHA-256 `cb0b69e9dedafd7d7f630c189fa71c7b2df303123f4ff67150b6c68098265833`。
- 镜像 `.local/images/door-pacing06/door-pacing06-debug-hil.img`。
- 镜像 SHA-256 `1680d8d2c0dd30e6863de5f46b496f79af00e920bb27b5046cbb965945af545a`。
- 单次窗口至多 600 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

提高系统回调频率后，开门场景仍低于 60 FPS。

原神 7.2.0（1257）进程编号为 269，从启动确认后的 2.602 秒采集至 481.739 秒，共核对 35 张截图。

回调间隔从 33333 微秒缩短到 8333 微秒。以首个 Metal 完成样本为零点，原生画布在第 50 至 90 秒的四个十秒窗口中，每秒完成约 18.7 至 19.1 帧，GPU 耗时约 35 毫秒。
切换至 1280 × 800 后，GPU 耗时约 26 毫秒，仍超过每帧 16.67 毫秒的预算。此设置只用于定位耗时。采样按帧序号去重，两次截取间的空白区间未计入性能统计。
第 161.343 秒后改为独立抽查进程和画面，未将系统合成次数计入应用帧率。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 1 次，虚拟内存操作失败 0 次。
图形内存峰值为 580 MiB，累计拒绝分配 0 次。

构建预检核验了 143 个补丁。看门狗到期，启动后 646.526 秒确认设备自动返回 fastboot。本场未通过图形验收。

## 原始证据

- `.local/images/door-pacing06/door10/pregate.json` 的 SHA-256 为 `c8903e5fd1e778300a3331b8c1517e4f6def89b19c123d8e2405d5643cfc274a`。
- `.local/gfx-hil/door10/result.json` 的 SHA-256 为 `d6edc3747720af64b1e29d92300d920dd063f53ce060dd33998aa0eb217c12d2`。
- `.local/gfx-hil/door10/console.log` 的 SHA-256 为 `22030aef98716f9f80373240fb4d436afdead3a583b4c163fb2655fb5fc626bf`。
- `.local/gfx-hil/door10/boot.log` 的 SHA-256 为 `f2961af2243d536d0add8972194e7738a3966ec7081a6df958ae2c8f5fe778f3`。
- `.local/gfx-hil/door10/timing.json` 的 SHA-256 为 `19c87bff9e1f78e35a4bee8be4f9f06b76b5b140d1a4823e2221a041ac154669`。
- `.local/gfx-hil/door10/metrics.json` 的 SHA-256 为 `4c41cc122608edc319c0626e3defb7fc38fd545c47fb9242c17c6c6b49e789a8`。
- `.local/gfx-hil/door10/samples.jsonl` 的 SHA-256 为 `ff8a2f65b5e817925ff68386b728e442082c88a0d09a3a0184b6808eb5e4a947`。
- `.local/gfx-hil/door10/panel-504864020910458.png` 的 SHA-256 为 `c87472419183bb0deb8fe0fa90dff41dd4c007345829ab4e5f6a38f897d7d844`。
- `.local/gfx-hil/door10/during/profile.json` 的 SHA-256 为 `6e5ecb8e8078992bc77fe2b21c026d89e73eab99250637b5bfd13adcb35ce302`。
- `.local/gfx-hil/door10/after/profile.json` 的 SHA-256 为 `0f47f39e7b1002558db9a78d67bf21f3d31539cfe0cd3887c079ced7b65561c2`。
- `.local/gfx-hil/door10/follow-canvas.jsonl` 的 SHA-256 为 `e6ad27b4e8e007983ebc799ecadaa7be48b8ddeffe4378bc20264943f6735848`。
- `.local/gfx-hil/door10/panel-504864020910458.png` 的 SHA-256 为 `c87472419183bb0deb8fe0fa90dff41dd4c007345829ab4e5f6a38f897d7d844`。

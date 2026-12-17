# 高优先级上游同步与并行真机验证实测报告

- 会话 `door07`，日期 `20261216`。
- 提交 `6ed852acac24ef23ee5faef3b2ab49228bedb275`。
- 会话 SHA-256 `f794eaf4aa32647bf819f3e3ebed5cb4ba98d38721f7db2078953c9837a46c98`。
- 镜像 `.local/images/door-metal03/door-metal03-debug-hil.img`。
- 镜像 SHA-256 `7b56cb49ef1a35a88b8f38152eedbbf05254008dccfcf4fffcbd0549716e48b8`。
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

原神没有闪退，加载指示器仍显示在黑色背景上，横向变形。

原神 7.2.0（1257）进程编号为 259，从启动确认后的 1.349 秒采集至 485.455 秒，共核对 45 张截图。

使用 gfx-budget03 的图形组件，将显存池分配单位由 64 MiB 调整为 16 MiB。图形内存分配拒绝次数降至零。
串口报告的显示完成数与接收数不一致，本场帧时间统计不可用于性能验收。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 0 次，虚拟内存操作失败 0 次。
图形内存峰值为 493 MiB，累计拒绝分配 0 次。

构建预检核验了 141 个补丁。看门狗到期，启动后 646.620 秒确认设备自动返回 fastboot。未对游戏帧率作出结论。

## 原始证据

- `.local/images/door-metal03/door07/pregate.json` 的 SHA-256 为 `f34ea2fcd5a9500bea1ef316396f15a0e086c1a60ccfe963d25442e88bf1a75d`。
- `.local/gfx-hil/door07/result.json` 的 SHA-256 为 `d9f8ecd3c427c4e470a3a5329a4454c9060ec9a32740950905966377b5ab9241`。
- `.local/gfx-hil/door07/console.log` 的 SHA-256 为 `ebc3e9c2a95f7cf13b28ef3cbccc9a515074e092daa891737a5e06b5cd8be992`。
- `.local/gfx-hil/door07/boot.log` 的 SHA-256 为 `c6c003e09c1bbb5f9a180e4545167bffdd9100d36d7738e238fe5e9d27e1065a`。
- `.local/gfx-hil/door07/timing.json` 的 SHA-256 为 `77f60623c748c8fcaf4341b5a1b262f7417d1ebe03f5b4a2de2ba7d2011008bf`。
- `.local/gfx-hil/door07/metrics.json` 的 SHA-256 为 `96ff7c23f52e1470cef43217f9a7c34807f743039b01160f538ac662975a670c`。
- `.local/gfx-hil/door07/samples.jsonl` 的 SHA-256 为 `88fa213b199d28c629156320bf5eec186b29dc6df48dc2da83e2fb35db7904a4`。
- `.local/gfx-hil/door07/141.png` 的 SHA-256 为 `96971cc0038df51d2e6b8290fba9c74721e998c275005d2a21d9691864b42c78`。
- `.local/gfx-hil/door07/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door07/during/graphics.json` 的 SHA-256 为 `fafff54c5a93d91b0456d1ee7ec4cc0c146e98208c82e1a8c5c33e46587b7dc3`。

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73m`，日期 `20261217`。
- 提交 `f0bbdd8307b647458630dd7030a756ea97dbee94`。
- 会话 SHA-256 `621a1f0d9db92da7536eef776b17fcc025ffd7c0be5524496dedcd6144f597dc`。
- 镜像 `.local/images/door-73sweep/door-73sweep-debug-hil.img`。
- 镜像 SHA-256 `ec1b5111e902dcb12662d4b0768e97f14ed9edd8b99e74d0a70d4b8d8afc50e0`。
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

画布缩至 640 × 400 后，实际帧率仍低于 25 FPS。

原神 7.3.0（1277），145 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 947.120 秒后核实自动返回 fastboot。

进程 416 在串口窗口内完成 5615 帧。最后一帧到窗口结束间隔 0.005 秒。图形内存拒绝计数从 0 变到 23。

诊断片段 3248687806 至 3280687806 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。16.885 FPS，GPU 均值 52.764 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 16.869 毫秒。

诊断片段 3297119844 至 3329119844 微秒，画布 1280x800，粒子目标 640x400，4 倍采样。21.087 FPS，GPU 均值 38.539 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 15.655 毫秒。

诊断片段 3349536649 至 3381536649 微秒，画布 640x400，粒子目标 320x200，4 倍采样。24.601 FPS，GPU 均值 16.489 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 7.642 毫秒。

诊断片段 3397830056 至 3429830056 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。16.548 FPS，GPU 均值 52.890 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.089 毫秒。

画布阶梯只供诊断，视图比例切换期间出现图形内存归属拒绝与设备内存不足记录。

图形内存拒绝累计 30 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73sweep/door73m/pregate.json` 的 SHA-256 为 `5b20b990177a5b30ac7f6c7cfd118767218aaac9d62bd5b26c486d1f08b28965`。
- `.local/gfx-hil/door73m/console.log` 的 SHA-256 为 `8fb91bb29471fee66fdda918a7ebca975ae0b0c5f977a90c949b3b736d217340`。
- `.local/gfx-hil/door73m/boot.log` 的 SHA-256 为 `465b1f654e3ca8d265967b5c9e53f1e9d916465d5bc7cab833f7f6e633b8cce2`。
- `.local/gfx-hil/door73m/timing.json` 的 SHA-256 为 `a746c3ce2c38d228f27acfd4aa0c274b7afa3bc56358873bfc44c84194336b1e`。
- `.local/gfx-hil/door73m/result.json` 的 SHA-256 为 `108e932c200f8c171bba9fbda8a71f4d20f8aef5046f25dde5e962c9b68e81c2`。
- `.local/gfx-hil/door73m/metrics.json` 的 SHA-256 为 `c4d44f87fa4e5afcee7427223115afb39848b2930ebe4895908f01f5c3d4d845`。
- `.local/gfx-hil/door73m/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73m/requests.jsonl` 的 SHA-256 为 `4b1080b28c1011d892a007187bfe61d6a7f5cde35a555a216674a1b8e13f0611`。
- `.local/gfx-hil/door73m/door-samples.jsonl` 的 SHA-256 为 `ccfc65d47a9d6e7d4fbf1689344d0921a30e2added21068521da29eb0464a458`。
- `.local/gfx-hil/door73m/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73m/sweep-window.json` 的 SHA-256 为 `a2f14cc4664ea4347b185c1705c7024388bedc0803c5aa94ac4a19594394209b`。
- `.local/gfx-hil/door73m/door-state/profile.json` 的 SHA-256 为 `fdeea6c49ced4eaee809744c6b7a98343d96876909c9ca8bf0794c54538bdf47`。
- `.local/gfx-hil/door73m/101.png` 的 SHA-256 为 `0263868dcd23dc09520012fdb946eee74f48291d1539f38ec92f0eb4de7091a9`。
- `.local/gfx-hil/door73m/103.png` 的 SHA-256 为 `629197eddb7b725876342cd2520aaaaa27d7720cdf8d5ee86ebbc6c4f6929a27`。
- `.local/gfx-hil/door73m/107.png` 的 SHA-256 为 `4a57fd375ece4049524e9b489f2516dc54bfa670f99bf7be8f3914347a04db59`。
- `.local/gfx-hil/door73m/109.png` 的 SHA-256 为 `9a67916a1dc18d5d221b0e60014ea4357548732bb923260dae7fd9a0ca95157e`。
- `.local/gfx-hil/door73m/115.png` 的 SHA-256 为 `6807a8c15015ceb95801221346978c8370a7151d8465afd9978a6f29f50e2a20`。
- `.local/gfx-hil/door73m/117.png` 的 SHA-256 为 `57ac20975776ef8b5d30e27b3de07d7f4a53cffbd2d253f5acfcbe9d3c63cf9c`。
- `.local/gfx-hil/door73m/121.png` 的 SHA-256 为 `2438c4148192a1f189fe475209adf82725fda05b8da7a79ddfb22630e38df9e5`。
- `.local/gfx-hil/door73m/123.png` 的 SHA-256 为 `d307369f27f0145b78a1f8d3dcabed3eef313b6d4bbfcd38cc761a0a349c4a42`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/101.png`
- `.local/103.png`
- `.local/107.png`
- `.local/109.png`
- `.local/115.png`
- `.local/117.png`
- `.local/121.png`
- `.local/123.png`

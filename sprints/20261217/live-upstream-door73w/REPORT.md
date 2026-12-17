# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73w`，日期 `20261217`。
- 提交 `68de74c2b0f11d594e1e2361574a57cdc980849d`。
- 会话 SHA-256 `aa21d66c98db64d4bf5c415e50fc9f387e35b27afbd332c1d2f6516beff7fabf`。
- 镜像 `.local/images/door-73reads/door-73reads-debug-hil.img`。
- 镜像 SHA-256 `9791b3a87a8927a2057703bdd076104617bcbc387cf02396455d19949763bde0`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 285.045 秒，未完成 300 秒验收。

原神 7.3.0（1277），158 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.796 秒后核实自动返回 fastboot。

进程 353 在中断前的窗口完成 6303 帧，区间平均 22.112 FPS，仅用于诊断。

观测窗口期间，同步点 17219，串口第 25477 至 25611 行，最大间隔 1.268035 秒，帧序号 7736 至 7737。

故障采集期间，同步点 19125，串口第 28295 至 28408 行，最大间隔 1.397290 秒，帧序号 8688 至 8689。

故障采集期间，同步点 23671，串口第 34943 至 35068 行，最大间隔 1.358546 秒，帧序号 10961 至 10962。

图形内存拒绝累计 0 次。GPU 重启 3 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73reads/door73w/pregate.json` 的 SHA-256 为 `1771306707a45b052152facbb12e415179dd4cb64dae851e0456d8ccb4629fd6`。
- `.local/gfx-hil/door73w/console.log` 的 SHA-256 为 `638911a566876d6b030c627b5866afcef6fb242db376c446c8666a4927492354`。
- `.local/gfx-hil/door73w/boot.log` 的 SHA-256 为 `cce0dff7555e82cd0163a30fe2bf836fb38e0ffaa1d7ce42a30d20657437e7f4`。
- `.local/gfx-hil/door73w/timing.json` 的 SHA-256 为 `5bdf855e3a686ff4266db7cf1c5bbeb2019683112b491624f06cb35d430fa265`。
- `.local/gfx-hil/door73w/result.json` 的 SHA-256 为 `fc5fe7ea44303605842732762a8cac0066c38d2a90deae0a0e283c8b97fb4208`。
- `.local/gfx-hil/door73w/metrics.json` 的 SHA-256 为 `a9e553c7cce2b139f8ef35dae8f8c0a1712ab70c2ceb4ff160b0eff91591f055`。
- `.local/gfx-hil/door73w/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73w/requests.jsonl` 的 SHA-256 为 `9b5134306e24d4879177b95d30bf6b1cc61d3b1a4272d02755adbae0ca9d0149`。
- `.local/gfx-hil/door73w/door-samples.jsonl` 的 SHA-256 为 `02d875d8900d9256ae39c088a779d591d1e1e142b83b1cc01a72ebd123a65e22`。
- `.local/gfx-hil/door73w/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73w/door-state/profile.json` 的 SHA-256 为 `58439d3caf2aa3134066cebd0c45798ba7ad4108c471fc0329c0789dea8e45ca`。
- `.local/gfx-hil/door73w/observe-error.txt` 的 SHA-256 为 `3931bfdbaf5a3f1bc3d0c8cbaeb16c848738ad7fea95f5dbb7b4533d8e5ad572`。
- `.local/gfx-hil/door73w/ui-match.jsonl` 的 SHA-256 为 `b3b6a93a7f8c19a29a3593067191e75b13cc95d5b6c997251e78181a747eac8e`。
- `.local/gfx-hil/door73w/diagnostic.jsonl` 的 SHA-256 为 `d7bae30fa23bcd8b73ec4b206ce2d7435d1be6cb7c43cb7be4a1c7d424159501`。
- `.local/gfx-hil/door73w/door-ready.json` 的 SHA-256 为 `10628e6ceca96e62f0ff911131d76846e4df11f0a86b462c881360e1cc632e12`。
- `.local/gfx-hil/door73w/home.png` 的 SHA-256 为 `20c9581db53e4d63d7680656348c3cd14f4193f71d3d6bc50d9705e5830262a8`。
- `.local/gfx-hil/door73w/103.png` 的 SHA-256 为 `2135ed1bded5b2743a0630cb2d1f1b817b6bf8501ebe3e37a50ad0372e914e61`。
- `.local/gfx-hil/door73w/143.png` 的 SHA-256 为 `a728ce0b392962d0408b2d67ee381a30da50ebd78435358e124875ed0ba5ab07`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/103.png`
- `.local/143.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73v`，日期 `20261217`。
- 提交 `68de74c2b0f11d594e1e2361574a57cdc980849d`。
- 会话 SHA-256 `34178268ef17cf4764f30363cf75bbbb42708c60e628df57c83835f58c1164f5`。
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

原生画布极高预设，连续 300.469 秒内完成 6453 帧，平均 21.476 FPS。热启动发生 GPU 重启。

原神 7.3.0（1277），158 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.937 秒后核实自动返回 fastboot。

进程 363 在串口窗口内完成 6453 帧。最后一帧到窗口结束间隔 0.005 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 626770706 至 658770706 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。21.294 FPS，GPU 均值 32.232 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 6.621 毫秒。

独立热启动进程 427 出现 GPU 重启。串口第 37662 至 37772 行之间，最大帧间隔为 1.390377 秒，对应序号 [10772, 10773]。整个复测最长间隔为 13.265231 秒，序号 [8921, 8922]。

采集器报告 ['[c3-boot] retires disagree with [c3-gui] retired or accepted']。热启动数据仅用于故障定位。

合成每秒 21.476 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 134.986 毫秒。

1% Low 和 0.1% Low 分别为 13.351 和 10.158 FPS。帧时间 P50、P95、P99 分别为 46.309、57.996、67.561 毫秒。GPU 平均时间 32.279 毫秒，调度等待均值 17.024 毫秒。

进程 363 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 36.224、22.763 毫秒。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73reads/door73v/pregate.json` 的 SHA-256 为 `3e1cce617929eb1df6fc809fb733337a3a5ba65379144b21297c479b2d75c732`。
- `.local/gfx-hil/door73v/console.log` 的 SHA-256 为 `fd3d9979b016fdecfb04431fdc55d51f15c07b65ff8339d7acb0cd9813d471c7`。
- `.local/gfx-hil/door73v/boot.log` 的 SHA-256 为 `d7b1a12a6734d8a59c295d0ad9429dbd5d86485b316140e49d68cebb9ba62e64`。
- `.local/gfx-hil/door73v/timing.json` 的 SHA-256 为 `893eb0d04b5410b086cfa02e593a0a02c66eebdbf8aa8f8082ea711f37609fa0`。
- `.local/gfx-hil/door73v/result.json` 的 SHA-256 为 `57ecafc824e5898df03448d919e9324667fdcb877d556464601788148a0fa7b1`。
- `.local/gfx-hil/door73v/metrics.json` 的 SHA-256 为 `2bd01fc4b8734570f76b647b86a2e7f061c77329c46391550527819531747a9a`。
- `.local/gfx-hil/door73v/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73v/requests.jsonl` 的 SHA-256 为 `30b81ae4e09a0b439f107c30afe485b872ef2f7073e3f321497f4fc7bec0313a`。
- `.local/gfx-hil/door73v/door-samples.jsonl` 的 SHA-256 为 `2eb2d4e19091d9233d08e1152f63ee0bd199c0ad01367792bbad0acf9a344d47`。
- `.local/gfx-hil/door73v/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73v/repeat4-window.json` 的 SHA-256 为 `a0782a73ea7d39a42f507bc4af6c9dc56a7a4d9439b76c31254af87d71b164cd`。
- `.local/gfx-hil/door73v/door-window.json` 的 SHA-256 为 `28331225d33935cea1922bc76f2fb1fc64b0aae9ad40d02d324efc24f247fad1`。
- `.local/gfx-hil/door73v/door-state/profile.json` 的 SHA-256 为 `8d457726b74a0c75bc1e942136f691ebf418e3b6bc98fc06ebe5fa7293a506dc`。
- `.local/gfx-hil/door73v/117.png` 的 SHA-256 为 `7b29ac6f8f074a143cc3158bfb458e846236b327e67099a0eaab1d5383971454`。
- `.local/gfx-hil/door73v/119.png` 的 SHA-256 为 `9a38d189c876889c2473a9826dc7b5d52d8c2a115eb9fe770f4fd3558b84f630`。
- `.local/gfx-hil/door73v/repeat4.jsonl` 的 SHA-256 为 `6735fe27606b57188aebc275421200f1136309da347c3690e58535b977d1a28d`。
- `.local/gfx-hil/door73v/repeat4/profile.json` 的 SHA-256 为 `39ce4cd1bd9f8e2f7a1cbfe1618485dc4b3ef85591ae82c04060ec3ad157a025`。
- `.local/gfx-hil/door73v/after-door.png` 的 SHA-256 为 `65187f308254c737c6148681873268e015ceea2f6cdf4dda55bd3450dbea2b93`。
- `.local/gfx-hil/door73v/home.png` 的 SHA-256 为 `1f6a1fa64c20ad322fceb2d32b4b1f5fbd6a05d30f660ec86634f12450b1ac17`。
- `.local/gfx-hil/door73v/115.png` 的 SHA-256 为 `53e7da5360a129740b9d311c828d8a03128d41f89054a7a06dfa9f824adfc5ca`。
- `.local/gfx-hil/door73v/135.png` 的 SHA-256 为 `10674027877a07a47b243e98e11b6953d9bc2a97f953402589f20e3ebfb8ef69`。
- `.local/gfx-hil/door73v/155.png` 的 SHA-256 为 `d13eb36c7ba249d6496ab6e010e3551b098880335082d7aa9d75620828a60866`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/117.png`
- `.local/119.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/115.png`
- `.local/135.png`
- `.local/155.png`

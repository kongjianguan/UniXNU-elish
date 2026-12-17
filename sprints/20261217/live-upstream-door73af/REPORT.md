# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73af`，日期 `20261217`。
- 提交 `9d02cdc5e0fb3feacba56868dd2eb64d9576f469`。
- 会话 SHA-256 `3d66b00680646c86fe377b9092929155d9a23ecaf78d32425b04c01512a94e17`。
- 镜像 `.local/images/door-73heap/door-73heap-debug-hil.img`。
- 镜像 SHA-256 `3339fdb827a8a7e2baeb4e2a9ddbb9cd8c9159654a6005625c9dca1dae078fb7`。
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

原生画布极高预设，连续 300.683 秒内完成 6840 帧，平均 22.748 FPS。记录到 GPU 重启，全场只用于诊断。

原神 7.3.0（1277），178 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.758 秒后核实自动返回 fastboot。

进程 352 在串口窗口内完成 6840 帧。最后一帧到窗口结束间隔 0.016 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 574449096 至 606449096 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。23.023 FPS，GPU 均值 33.516 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 8.137 毫秒。

首次画面确认已过期。相同进程重新检查两张画面后开始独立计时，原有采集器在此期间另取 24 张诊断图。

同步点 6473 对应串口第 10075 至 10189 行，第 2391 至 2392 帧间隔 1.466537 秒。

轮询 2，渲染序号 54893，附件 819x512，绘制 64 次，采样 4 倍，摘要 4383c975，起始、分箱完成、结束计数依次为 5735258313、5735263541、0。分块编号 未采集。

轮询 5，渲染序号 54893，附件 819x512，绘制 64 次，采样 4 倍，摘要 4383c975，起始、分箱完成、结束计数依次为 5735258313、5735263541、0。分块编号 未采集。

轮询 8，渲染序号 54893，附件 819x512，绘制 64 次，采样 4 倍，摘要 4383c975，起始、分箱完成、结束计数依次为 5735258313、5735263541、0。分块编号 未采集。

同步点 13995 对应串口第 20999 至 21132 行，第 6151 至 6152 帧间隔 1.241185 秒。

轮询 2，渲染序号 152679，附件 819x512，绘制 64 次，采样 4 倍，摘要 4383c975，起始、分箱完成、结束计数依次为 8913278723、8913283983、0。分块编号 未采集。

轮询 5，渲染序号 152679，附件 819x512，绘制 64 次，采样 4 倍，摘要 4383c975，起始、分箱完成、结束计数依次为 8913278723、8913283983、0。分块编号 未采集。

轮询 8，渲染序号 152679，附件 819x512，绘制 64 次，采样 4 倍，摘要 4383c975，起始、分箱完成、结束计数依次为 8913278723、8913283983、0。分块编号 未采集。

合成每秒 22.748 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 1241.185 毫秒。

1% Low 和 0.1% Low 分别为 11.066 和 3.837 FPS。帧时间 P50、P95、P99 分别为 44.845、53.459、64.152 毫秒。GPU 平均时间 33.570 毫秒，调度等待均值 15.958 毫秒。

进程 352 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 31.978、16.249 毫秒。

图形内存拒绝累计 0 次。GPU 重启 2 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73heap/door73af/pregate.json` 的 SHA-256 为 `1444aad256c3c97dcd56e972e7c41d0be04a0ae71ec2543e0a28dc92be5f08be`。
- `.local/gfx-hil/door73af/console.log` 的 SHA-256 为 `1b8321ffaccbae55b99d0c2f297439ef765c6888ae0e14588cfc1e5d4a8ed62e`。
- `.local/gfx-hil/door73af/boot.log` 的 SHA-256 为 `1d9e92a4aba8c3f4709427147914262a17bd36c17547c2f545de30c97e5ed994`。
- `.local/gfx-hil/door73af/timing.json` 的 SHA-256 为 `5279739deae57efc7ee397d2ad21ffae767d72bbf9dbdcf540874e6ff1f09f20`。
- `.local/gfx-hil/door73af/result.json` 的 SHA-256 为 `ca95450ed7ba51e5539b1341261b29f8704a81f0201de6123d56b3dd6ada3cf2`。
- `.local/gfx-hil/door73af/metrics.json` 的 SHA-256 为 `8124ee2b573e5a70c1cd71e3c274c93334b5d638ef859dadb5a248cf18035bc3`。
- `.local/gfx-hil/door73af/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73af/requests.jsonl` 的 SHA-256 为 `52a00dff18ea2ade29ef0ed9db996956b6ede4d752dfcb237d0b7094d95838c0`。
- `.local/gfx-hil/door73af/door-samples.jsonl` 的 SHA-256 为 `18c7e9b8e49bc3f3a4a17eff5bfbf97891b4d2611e00443fd9aaaf08e9168b46`。
- `.local/gfx-hil/door73af/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73af/door-window.json` 的 SHA-256 为 `78895df0a8c97fe81a49762a2e9737bf613eaa0d15a92add8986bb8c7f9bf3fa`。
- `.local/gfx-hil/door73af/door-state/profile.json` 的 SHA-256 为 `fda181f48657ee20dbcbaca672519801dfe2b7d5ff021ec6cfee5883863c0652`。
- `.local/gfx-hil/door73af/333.png` 的 SHA-256 为 `f1f8ff7c44cda8495070c1aa6dbd0731f2052b61847e5c8e8cc838a688eac054`。
- `.local/gfx-hil/door73af/335.png` 的 SHA-256 为 `5102c9d95cbd69aae823b03e1b7ccb7aff399416d7e9c53b580a6de5f3b6327a`。
- `.local/gfx-hil/door73af/observe-error.txt` 的 SHA-256 为 `dbfd36027701c3d60ff48c4234c8e4c1a57abdeaddca53d0cfd1c7d099e323aa`。
- `.local/gfx-hil/door73af/fresh-door.json` 的 SHA-256 为 `f60fb6247cbbe34026c22d9bd8c422073010ade499d994b953bd07810e63e47d`。
- `.local/gfx-hil/door73af/diagnostic.jsonl` 的 SHA-256 为 `4058a92ffa6da6129f22b5ab73fecc6d796c1eaf8781442779f1b9ba126f950c`。
- `.local/gfx-hil/door73af/retry-timing.json` 的 SHA-256 为 `8948702e979ec00b3c1ec478850d242d7008b4867a1d4190d2f1fcf3abfb868f`。
- `.local/gfx-hil/door73af/active/profile.json` 的 SHA-256 为 `feb8c672d3e391e47974de2e56a9363ff4885bb68593fb904e694bdd28fe0121`。
- `.local/gfx-hil/door73af/095.png` 的 SHA-256 为 `becc83cec801286ce9826c800ff72d10c74dd07a1ab07616372d6ebacb0280ee`。
- `.local/gfx-hil/door73af/327.png` 的 SHA-256 为 `076c9db292ebf832d6c82358d5ea52054f8c4279496c5d4ea71a0d16915db15e`。
- `.local/gfx-hil/door73af/after-door.png` 的 SHA-256 为 `72c01a2755ef8454c039285bdb32041d656070f74517358d2d420f2b43d3c8a2`。
- `.local/gfx-hil/door73af/home.png` 的 SHA-256 为 `02ce3bdf235796bdd3ba918edee6a72c942e436b6a029b39150524a8f0df1228`。
- `.local/gfx-hil/door73af/331.png` 的 SHA-256 为 `ed91b090b9c2b897c13a8bf5e8141ab48b0d69cd6ca621427de1b9c6878b2081`。
- `.local/gfx-hil/door73af/351.png` 的 SHA-256 为 `0a404914a80f881dca7516730b5423511df203d4482acb250fc2c32ae6df99f5`。
- `.local/gfx-hil/door73af/371.png` 的 SHA-256 为 `b8977009032fa1f2b9c7f9d988361f7bd22347860adf7f361047a87f8559302e`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/333.png`
- `.local/335.png`
- `.local/095.png`
- `.local/327.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/331.png`
- `.local/351.png`
- `.local/371.png`

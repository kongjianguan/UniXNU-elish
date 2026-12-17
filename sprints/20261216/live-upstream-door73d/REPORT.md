# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73d`，日期 `20261216`。
- 提交 `367048d85a5c9ff7420e1b9ed4910d85a3a45703`。
- 会话 SHA-256 `223afb2814e6bcba640a9f3556752e410428712fe4f00226f1151500bfa12f96`。
- 镜像 `.local/images/door-73passes/door-73passes-debug-hil.img`。
- 镜像 SHA-256 `cc35143150537c4041a6410e7901f50c8b76b0095204b5f49ce3eab2c4012e3f`。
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

实测共享图像访问策略后，原神仍然显示黑色的三维背景，菜单正常绘制。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.992 秒后验证设备自动返回 fastboot。

沿用极高预设后仅调整帧率的设置。应用界面确认自定义 60 帧。游戏内部分三维目标尺寸为 1638 × 1024，最终画布和共享表面均为 2560 × 1600。GPU 完成了主场景渲染和后处理。未确认中间纹理的颜色。

在仓库根目录运行 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73d --black` 可复核黑屏诊断。独立窗口 door-black 覆盖 300.349588 秒，原神进程 354 的第 3156 至 8394 条完成记录连续，合成完成计数也增加了 5239，面板标称刷新率 120 Hz。21 张截图的 SHA-256 完全相同。

每秒完成 17.443 次，完成间隔 P50、P95、P99、最大值依次为 58.981、70.924、83.548、144.432 毫秒。按最慢 1% 与 0.1% 间隔的均值取倒数，结果为 10.849 和 8.037 次每秒。5238 个间隔中 5234 个超过 33.333 毫秒，6 个超过 100 毫秒。调度与 GPU 平均耗时分别为 6.981 和 48.244 毫秒。记录时出现 CPU 热降频，关闭游戏后解除。

命令完成速率不能代表有效动画帧率。本场没有启动正式的 yuanshen-door 窗口。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73passes/door73d/pregate.json` 的 SHA-256 为 `7757e77daf50e548492a2a979794dd0dc3baf3a847d4cd4f31c3f7344f742e9a`。
- `.local/gfx-hil/door73d/console.log` 的 SHA-256 为 `9aa24afdcc722faaf2dd72330669d79a659e1afd6ce65325afc9b7d2ded93681`。
- `.local/gfx-hil/door73d/boot.log` 的 SHA-256 为 `6f93b63176701382d55af14e759a860f0b20805ab3f71442cbadf795b66ebca5`。
- `.local/gfx-hil/door73d/result.json` 的 SHA-256 为 `0c0e9de71d5ac0ddc92ec9a52ad2a59ae030c31d112ef4a433ada295cd0de196`。
- `.local/gfx-hil/door73d/metrics.json` 的 SHA-256 为 `40acadcaf76e86250d72bdee2a2826aa9ac3186aee2c6fa42620b106060b180c`。
- `.local/gfx-hil/door73d/timing.json` 的 SHA-256 为 `f1b9d978f402ad9416dc4482d5e5bb78c8bce12af5e09f14054d718c8309644f`。
- `.local/gfx-hil/door73d/requests.jsonl` 的 SHA-256 为 `62b844b0a0cedcb7d2f329db745d869f8c2e44158e78afdd1cd12c50c7fe1394`。
- `.local/gfx-hil/door73d/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73d/door-samples.jsonl` 的 SHA-256 为 `605d203697f8a0cbf06a8f41b5252ef599dd4ce782dbe2497cacb718c5750184`。
- `.local/gfx-hil/door73d/door-state/profile.json` 的 SHA-256 为 `717db6a653c8136fd217a3fab54419b1c59c7d72876bb3b383fc305bcd1007c2`。
- `.local/gfx-hil/door73d/door-state/new-reports.json` 的 SHA-256 为 `3721facfe53641283119321de7ce9acab87b92b3923e4e614443e2e229d25b60`。
- `.local/gfx-hil/door73d/lock-ready.json` 的 SHA-256 为 `2ac22e557e1595ff31dd55c21b1801ed44258dc497be0c963e6756cc4add1154`。
- `.local/gfx-hil/door73d/desktop-ready.json` 的 SHA-256 为 `a3acf58f66d211f7d76e6abb93977053b8468e88254627bf1ceb90868e724403`。
- `.local/gfx-hil/door73d/050.png` 的 SHA-256 为 `d0386d5b5b5a4567d5d5c9be0ca5d917f7c31844c3384794a763f0dec6687812`。
- `.local/gfx-hil/door73d/058.png` 的 SHA-256 为 `158275e5cbc27a9e639943760f5b4331e5b90876978ca6a1f488e829a818ba8e`。
- `.local/gfx-hil/door73d/091.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73d/diagnostic-window/000.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。
- `.local/gfx-hil/door73d/diagnostic-window/020.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。
- `.local/gfx-hil/door73d/diagnostic-window/home.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。
- `.local/gfx-hil/door73d/diagnostic-window/samples.jsonl` 的 SHA-256 为 `459c4ef0e3c785db9f69398a4b27d26d653cf9edf8549d866bae0113c0ec8cde`。
- `.local/gfx-hil/door73d/diagnostic-window/timing.json` 的 SHA-256 为 `49abc25fd81e9485fe943d9c61c71a2dd7e1244445d9a3e0309b4c54d6822877`。
- `.local/gfx-hil/door73d/layer/profile.json` 的 SHA-256 为 `d17b7a7e4dec8a4c8c5aa56e41e05a9c0455516eba209f7c4b3b33ec37bb9df6`。
- `.local/gfx-hil/door73d/settings/captures.jsonl` 的 SHA-256 为 `3503da75b06803034bd6ad4693918b5988c232641619e6fe03c56750ee50ffe1`。
- `.local/gfx-hil/door73d/settings/517968805150833.png` 的 SHA-256 为 `1d4eac64f0f9fe4436d7c37037c5d0e124e1979c847b13f6e4853f340575661f`。
- `.local/gfx-hil/door73d/settings/517982408917625.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/050.png`
- `.local/058.png`
- `.local/091.png`

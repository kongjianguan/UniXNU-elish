# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ao`，日期 `20261217`。
- 提交 `041bb1b216907baea8aec835dc8c30b3cf340a82`。
- 会话 SHA-256 `1c7083a2be2e3598b0d1d567d50ef1cdc7e8d1ce404db1fa1560eb26da5c2600`。
- 镜像 `.local/images/door-73preamble/door-73preamble-debug-hil.img`。
- 镜像 SHA-256 `b7c78ad28f8499a006939bed2b8a9a143116d5676d922afc1e447fb9915bffa1`。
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

原生画布极高预设，连续 300.428 秒内完成 7285 帧，平均 24.249 FPS。

原神 7.3.0（1277），190 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 947.118 秒后核实自动返回 fastboot。

进程 389 在串口窗口内完成 7285 帧。最后一帧到窗口结束间隔 0.002 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 698404027 至 730404027 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。24.387 FPS，GPU 均值 30.316 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.442 毫秒。

热启动画面未通过匹配，未计入性能成绩。

合成每秒 24.249 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 107.565 毫秒。

1% Low 和 0.1% Low 分别为 15.816 和 12.173 FPS。帧时间 P50、P95、P99 分别为 42.003、49.925、57.985 毫秒。GPU 平均时间 30.309 毫秒，调度等待均值 13.676 毫秒。

进程 389 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 31.794、21.644 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73preamble/door73ao/pregate.json` 的 SHA-256 为 `ee2e7b4015f9dd407ec0dc6ef13197f76c1b8a28a7fb3e8dafc8c085caefe05e`。
- `.local/gfx-hil/door73ao/console.log` 的 SHA-256 为 `139ba43893edfd335dab0d16e9d54bf5f1543a6cc821c08da51ce5a5ca2db0ca`。
- `.local/gfx-hil/door73ao/boot.log` 的 SHA-256 为 `03fd1bd9b99a8f4840139be5d77182cf45de734b8b11a369012578709137bd1b`。
- `.local/gfx-hil/door73ao/timing.json` 的 SHA-256 为 `72c671977a290ce2308e9641742cdcde989f93b759c6a9c236e31ccd2caa46ba`。
- `.local/gfx-hil/door73ao/result.json` 的 SHA-256 为 `2532a93ff9dcb62c63412d680c45413fede2f01dbc58fa094f345209acc50c6c`。
- `.local/gfx-hil/door73ao/metrics.json` 的 SHA-256 为 `438e61a6ee923d86761f9d59c1d38ade4f632ee8a53bae9c5c75596259e468dd`。
- `.local/gfx-hil/door73ao/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ao/requests.jsonl` 的 SHA-256 为 `ebb3a9cdeb08fa14f97ec4ed2b60654f29bcabbcd5ff79f33796be6ebc5376b9`。
- `.local/gfx-hil/door73ao/door-samples.jsonl` 的 SHA-256 为 `c7c9c4d52deb0f437bfbd81398c76523df0840551773a967eb3436046c14e3b5`。
- `.local/gfx-hil/door73ao/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ao/repeat4-window.json` 的 SHA-256 为 `a7588ff6c82e2b079c2c34c06409d5bc1627daa4465cd7d23b2b458cb2bd5fbf`。
- `.local/gfx-hil/door73ao/door-window.json` 的 SHA-256 为 `6f6bbe5d17b2131628dcef4274bd515f69bf68e29a641d5b2402ebff684c4c62`。
- `.local/gfx-hil/door73ao/door-state/profile.json` 的 SHA-256 为 `695bc3faea889008dc25cf3c9098279d889620e86094236c22bb00b7c25c704b`。
- `.local/gfx-hil/door73ao/111.png` 的 SHA-256 为 `ec815c5d2ab3db677608cf5350551babc77b4f66b824197d2d14663b2b11415e`。
- `.local/gfx-hil/door73ao/113.png` 的 SHA-256 为 `1786774105dbaf765381ce0794559c3d0ed638c1750093137f3152faa8098ce9`。
- `.local/gfx-hil/door73ao/repeat4.jsonl` 的 SHA-256 为 `940e666209ab115055f956cce0a7812753d77164cbca7446e1efcbf289a9dabb`。
- `.local/gfx-hil/door73ao/repeat4/profile.json` 的 SHA-256 为 `feb926f57d1cd5ee9d9771ececb2b8d764688b169322bbfa9a56cd50d7301b4f`。
- `.local/gfx-hil/door73ao/after-door.png` 的 SHA-256 为 `8eed06a94fffbe6702d78aa0d637d8ddf77affe43a41ce493b6a2db1e0b2c1e1`。
- `.local/gfx-hil/door73ao/home.png` 的 SHA-256 为 `11512424485b56ad4ba05865eb65d1dd4b9030d545e5bcc82651a254651f1323`。
- `.local/gfx-hil/door73ao/105.png` 的 SHA-256 为 `f8fecc38bd5a11e5660531a61d5c54984c999b65bf958586caf27324bf780687`。
- `.local/gfx-hil/door73ao/125.png` 的 SHA-256 为 `ed55f09ea4e8f404c240e2568fc14c9898a805436edcf5c4a95022e8a19cfe0e`。
- `.local/gfx-hil/door73ao/145.png` 的 SHA-256 为 `9ded4979616af4a2b6999f34287a45a40302b1b8ed92138989064d6bdd1dcda0`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/111.png`
- `.local/113.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/105.png`
- `.local/125.png`
- `.local/145.png`

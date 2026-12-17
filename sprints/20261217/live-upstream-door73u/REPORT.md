# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73u`，日期 `20261217`。
- 提交 `169c801f6b29a208b376fa5f078fd6a9550f8b03`。
- 会话 SHA-256 `8ea40a0607dd5847c1f132ec1213355e95c143bf1fbcf444e174f71d47f7468a`。
- 镜像 `.local/images/door-73inputs/door-73inputs-debug-hil.img`。
- 镜像 SHA-256 `5874650f4a7a23e6b0d52ec0dd2bf00c01634c033846b896b042695fe3140451`。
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

原生画布极高预设，连续 300.396 秒内完成 5428 帧，平均 18.069 FPS。

原神 7.3.0（1277），158 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 947.022 秒后核实自动返回 fastboot。

进程 364 在串口窗口内完成 5428 帧。最后一帧到窗口结束间隔 0.004 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 2208979027 至 2240979027 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。18.305 FPS，GPU 均值 46.796 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.212 毫秒。

合成每秒 18.066 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 429.199 毫秒。

1% Low 和 0.1% Low 分别为 8.630 和 4.158 FPS。帧时间 P50、P95、P99 分别为 57.716、66.369、81.572 毫秒。GPU 平均时间 46.648 毫秒，调度等待均值 15.849 毫秒。

进程 364 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 31.854、18.038 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73inputs/door73u/pregate.json` 的 SHA-256 为 `a867ff077b941fabe909640159b056a626a692351647efff64358bca12cc0848`。
- `.local/gfx-hil/door73u/console.log` 的 SHA-256 为 `ae53878456eab09a8e10d9beb71555271ad7470188f469f39ccbb0dd362cb05b`。
- `.local/gfx-hil/door73u/boot.log` 的 SHA-256 为 `025942a8dfebc8251bb52bb9bb3fad92594f0f5dfa2e8f4a0b4c18574ba30ec6`。
- `.local/gfx-hil/door73u/timing.json` 的 SHA-256 为 `dc56dae19285d5c1f3a626a709da1bb31c222060a2a070c4d7768e504e3c2104`。
- `.local/gfx-hil/door73u/result.json` 的 SHA-256 为 `cf25420a86d9073ffc77b4e153ba67ffc4e1189b2a9a071ec5de26396f08d8fc`。
- `.local/gfx-hil/door73u/metrics.json` 的 SHA-256 为 `09b2ae08b8fdddd0241157c6b8fc57e79b38e91e821ef6586f2597b8a7292978`。
- `.local/gfx-hil/door73u/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73u/requests.jsonl` 的 SHA-256 为 `a6f620d6959896e42bcaa08df94f40b4b5ea45f8dd61086f3340ae7993fea1a6`。
- `.local/gfx-hil/door73u/door-samples.jsonl` 的 SHA-256 为 `616b2fd5104d079ec5f9464e993ce46d34d71afcd8524413ea4537e2038624a8`。
- `.local/gfx-hil/door73u/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73u/repeat4-window.json` 的 SHA-256 为 `031516c0b42f5fa80e15f4c8dea3ac82facaa206374afdd6d51f16009d20c3a0`。
- `.local/gfx-hil/door73u/door-window.json` 的 SHA-256 为 `07798daf9466f068320fbaa447b07d5e8431172f9833ada6e003a665a2b9b103`。
- `.local/gfx-hil/door73u/door-state/profile.json` 的 SHA-256 为 `aef7a1d8771581cbfbe6771a0d7bd9eb097015ab16584b1e67fe2fc2cc939bf8`。
- `.local/gfx-hil/door73u/102.png` 的 SHA-256 为 `3d31e675b34f86b304ff950223e02ab11b3195c93d36c1ad0610ee1537fad840`。
- `.local/gfx-hil/door73u/104.png` 的 SHA-256 为 `58d43e18a146f1f2f4c842487f6b082447d16493cc70d72e058716beb7413ae1`。
- `.local/gfx-hil/door73u/after-door.png` 的 SHA-256 为 `1bca9291a5d6d8fdce33219ead7ec84ce41a20f6d2f6426f88208034d44b6b14`。
- `.local/gfx-hil/door73u/home.png` 的 SHA-256 为 `6bbdf6e93fe3460bb8c9ee40609dc2dbba2d437cbae6a3d002aef4d1e24dc584`。
- `.local/gfx-hil/door73u/096.png` 的 SHA-256 为 `622ae8032393e217200d51d40a4f59ed471603b324e2aa235e323ae8c60b8884`。
- `.local/gfx-hil/door73u/116.png` 的 SHA-256 为 `9f3559296cf7284b6fdb99de80360490f810b3b3e3db067f1beda16e031b950d`。
- `.local/gfx-hil/door73u/136.png` 的 SHA-256 为 `81f54898e6866a8fcbcbf873bae639cdce2e793915208e1ec315597b74801c5a`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/102.png`
- `.local/104.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/096.png`
- `.local/116.png`
- `.local/136.png`

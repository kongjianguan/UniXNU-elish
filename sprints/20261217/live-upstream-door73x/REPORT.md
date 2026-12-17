# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73x`，日期 `20261217`。
- 提交 `d05135cf088fb49061ab1cf9c91e1fd6529135ec`。
- 会话 SHA-256 `705901176a21338823df341b6a5f0ea1a7fcb89aaf887b4eb3a718c8bdea3eaf`。
- 镜像 `.local/images/door-73depth/door-73depth-debug-hil.img`。
- 镜像 SHA-256 `237a84b69a92a6c191e9cc5997e4ca7bf5c33673f2dbfb239ea62219f9538482`。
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

开门画面确认前出现 GPU 重启，未能进入 300 秒正式窗口。进程 355 继续运行，现场采集后已退出原神。

原神 7.3.0（1277），160 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.658 秒后核实自动返回 fastboot。

同步点 3749，串口第 6088 至 6232 行，最大间隔 1.488400 秒，帧序号 963 至 964。

同步点 16088，串口第 23991 至 24101 行，最大间隔 1.518034 秒，帧序号 7132 至 7133。

同步点 17225，串口第 25645 至 25760 行，最大间隔 1.380549 秒，帧序号 7700 至 7701。

重启后诊断区间 [2086772535, 2232037426] 微秒，22.125 FPS，GPU 均值 32.240 毫秒。606 条渲染计数，转换深度状态 0 次。

图形内存拒绝累计 0 次。GPU 重启 3 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73depth/door73x/pregate.json` 的 SHA-256 为 `392b4269d4bed0798a28fa4655b2384e717d00b7b1de0456c7827ee5a52803bf`。
- `.local/gfx-hil/door73x/console.log` 的 SHA-256 为 `ed27274d4c7be028e80a886e7e883244f71e1d4fb40f2a3ec792d29ebb521c3c`。
- `.local/gfx-hil/door73x/boot.log` 的 SHA-256 为 `406979fb73045e17d80e6c0801b8e1fbb9e5983fb5885388930a5a5b933026eb`。
- `.local/gfx-hil/door73x/timing.json` 的 SHA-256 为 `4e611655cdb5547680abec7c1f6b1ccd1539c726161d084c0d38674e65be6d9a`。
- `.local/gfx-hil/door73x/result.json` 的 SHA-256 为 `d91e623fdb2a7acea05a78c229158be1fc499abe901a994e57894c2c3933ed9d`。
- `.local/gfx-hil/door73x/metrics.json` 的 SHA-256 为 `40a1221c5c150ac0d9f523a994ae999114d04cde32ea67d8e262f55a9f87a625`。
- `.local/gfx-hil/door73x/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73x/requests.jsonl` 的 SHA-256 为 `a0bba7270f4292684042984073ebfe1963c884f36610ac65fc7ed7b63081493d`。
- `.local/gfx-hil/door73x/door-samples.jsonl` 的 SHA-256 为 `e7dd47816f1ed0a317229a60726e7d16afe1ddbec5e20d242773baea85f360c2`。
- `.local/gfx-hil/door73x/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73x/door-state/profile.json` 的 SHA-256 为 `92cdc5162d2560142efb5fc17e4a39b36daa7e34a7159518c34e851e0b51dbb7`。
- `.local/gfx-hil/door73x/active/profile.json` 的 SHA-256 为 `4ed2e6fc3765408f7cebe92ff743dcfdf010df092bc575bd8b11118f48764dfb`。
- `.local/gfx-hil/door73x/observe-error.txt` 的 SHA-256 为 `9435bea812e0f768757cc6c886b29cc76573e1e0a91fb09501e0cdf016d570c3`。
- `.local/gfx-hil/door73x/ui-match.jsonl` 的 SHA-256 为 `44e1dd3b51ef593aa1219888a5c0ee0d2c006482b3e0131436680b0bea793a1b`。
- `.local/gfx-hil/door73x/diagnostic.jsonl` 的 SHA-256 为 `b87869731f2ec2f876564dffc9082032b98725c53915f8c8c3f263c13b021438`。
- `.local/gfx-hil/door73x/home.png` 的 SHA-256 为 `d15397ac056f44509cd8f3c2793d0e1306e617a1c8bc7b8b5d3b573f1a8e12e6`。
- `.local/gfx-hil/door73x/120.png` 的 SHA-256 为 `c8d9d44ba0e6e75b69f5d01f11bbb2667cafd168ca34f81dc7743607897bc172`。
- `.local/gfx-hil/door73x/138.png` 的 SHA-256 为 `73565b61a107bce1dba8fecc1c72f06a8fa8237ad9013d7ed683f12149235af6`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/120.png`
- `.local/138.png`

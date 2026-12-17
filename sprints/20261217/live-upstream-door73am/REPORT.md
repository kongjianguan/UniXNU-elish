# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73am`，日期 `20261217`。
- 提交 `4b926722cd7d819bbd6e268ecc0c96da5cde582b`。
- 会话 SHA-256 `9c791a00353452c98f2ecd98a92bae17cf57f3890c6e187875317680ca2d1f5f`。
- 镜像 `.local/images/door-73guarded/door-73guarded-debug-hil.img`。
- 镜像 SHA-256 `021652f96aeb06849312e349b2712195536d00f1f1512d59e6f5bd67bb462592`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 135.037 秒，未完成 300 秒验收。

原神 7.3.0（1277），188 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.952 秒后核实自动返回 fastboot。

进程 346 在中断前的窗口完成 3107 帧，区间平均 23.009 FPS，仅用于诊断。

观测窗口期间，同步点 11453，串口第 17019 至 17189 行，最大间隔 1.476590 秒，帧序号 4937 至 4938。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73guarded/door73am/pregate.json` 的 SHA-256 为 `b60e4e9e4165deaa290ed3a8796dfd4d24fd7edea130a8c7842e087e461816a3`。
- `.local/gfx-hil/door73am/console.log` 的 SHA-256 为 `70fb5d31c43b64c981839dffb316ca3ab39e2eacc07e20e077442aa259b86409`。
- `.local/gfx-hil/door73am/boot.log` 的 SHA-256 为 `6a10fcd35c51aa644957cb6aebdb26659b7cf3c9baacfd840dbf5a404f881f35`。
- `.local/gfx-hil/door73am/timing.json` 的 SHA-256 为 `573de1ffa8c471795f4d70242b3c48a99cdc1a134e01cb97be537f2ffded9c55`。
- `.local/gfx-hil/door73am/result.json` 的 SHA-256 为 `44abf5f14d615e25ab0804719d24939b11b490bbc3ad448ef1da9b3e9e58e290`。
- `.local/gfx-hil/door73am/metrics.json` 的 SHA-256 为 `fa54b32d94ed5a35c47d3ca18b2b54674630a9c0a0b6e5d0c7a77d30bbf5bf46`。
- `.local/gfx-hil/door73am/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73am/requests.jsonl` 的 SHA-256 为 `8e4d787fe735097c1cfaf0123ec74156f8c10e414c36bcd5dceb31dfcbb426c6`。
- `.local/gfx-hil/door73am/door-samples.jsonl` 的 SHA-256 为 `65d2753bb4134fe0f8210671402de951655ace4d6ffc2d37d87840037a046dbc`。
- `.local/gfx-hil/door73am/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73am/door-state/profile.json` 的 SHA-256 为 `78efb72104c20a681a137e78e0c4b1e1f2f77ccd3c61af6dfa9c73247ef7ea3e`。
- `.local/gfx-hil/door73am/observe-error.txt` 的 SHA-256 为 `d64d0c3f07498d8e3d551c2da2b8c73c7ba89e9c83e5722eec823cb7b8d930d5`。
- `.local/gfx-hil/door73am/ui-match.jsonl` 的 SHA-256 为 `c2923ce20f8454fe9448ed706670eef858d5b1baf28c33d3f1abadbfa8d99398`。
- `.local/gfx-hil/door73am/diagnostic.jsonl` 的 SHA-256 为 `dd5dbfa7f8b9064b73c5b59dc3c374dbd9447ae7794914c6e6313b20670e9753`。
- `.local/gfx-hil/door73am/door-ready.json` 的 SHA-256 为 `9520a1994e33861728cb03b23200eea624751d3e7c4f00e7f4e07a88967f0594`。
- `.local/gfx-hil/door73am/home.png` 的 SHA-256 为 `a31e66d01c6f53042fea4957800c9c77c7ad4fd22fc526efea146cec4b1a4adb`。
- `.local/gfx-hil/door73am/108.png` 的 SHA-256 为 `7a047614e624edd32ba493d45a7ec56bfd4950709f462903a0ae05f5fabe8fbb`。
- `.local/gfx-hil/door73am/128.png` 的 SHA-256 为 `f319ea8b093895c51267f2fd0deac57d3a058fd67c3611dc675323e73ee80000`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/108.png`
- `.local/128.png`

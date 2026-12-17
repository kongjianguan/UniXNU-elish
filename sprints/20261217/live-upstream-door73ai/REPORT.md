# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ai`，日期 `20261217`。
- 提交 `afe15797b0c0784d840ebb3aeb30ed536330704e`。
- 会话 SHA-256 `ed81d17d3db73879d717af1a729c6452729810c553b839f84ba115003070983b`。
- 镜像 `.local/images/door-73slices/door-73slices-debug-hil.img`。
- 镜像 SHA-256 `01410402697ed052f3422987ea58ca7bd511e7c029a2ab9c1a9b8defe3ec4615`。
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

原生画布极高预设，连续 300.476 秒内完成 6852 帧，平均 22.804 FPS。

原神 7.3.0（1277），182 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.974 秒后核实自动返回 fastboot。

进程 388 在串口窗口内完成 6852 帧。最后一帧到窗口结束间隔 0.004 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 450564411 至 482564411 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。22.248 FPS，GPU 均值 33.138 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 8.399 毫秒。

合成每秒 22.804 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 99.569 毫秒。

1% Low 和 0.1% Low 分别为 14.238 和 11.185 FPS。帧时间 P50、P95、P99 分别为 44.498、53.611、63.106 毫秒。GPU 平均时间 33.111 毫秒，调度等待均值 13.722 毫秒。

进程 388 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 33.284、22.253 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73slices/door73ai/pregate.json` 的 SHA-256 为 `d37f3c430f2c390786ffebf281f38e9601f20ab3bf4a8775b39fe987a970530d`。
- `.local/gfx-hil/door73ai/console.log` 的 SHA-256 为 `c97e7ce7b1b2cf190eac58897d3a2983094d7eca0659f48d8fb398f7e26fb36e`。
- `.local/gfx-hil/door73ai/boot.log` 的 SHA-256 为 `4b159080f7da97c1556a95d8247c124dd19456641b58e970b83a0e2789b29c22`。
- `.local/gfx-hil/door73ai/timing.json` 的 SHA-256 为 `ac4085dc54366b13694254a0cd0cbb5c9d669dea790551b5ea4e47117471a8e6`。
- `.local/gfx-hil/door73ai/result.json` 的 SHA-256 为 `ac3d1543ee097ef2c269e8b3ce3e126758ac6c49016072ebc743a0dd6ae1c98c`。
- `.local/gfx-hil/door73ai/metrics.json` 的 SHA-256 为 `dcb3d8b7be658a16f9decae4330f4240869f2b959e0e08b48e5a074cc2da1f06`。
- `.local/gfx-hil/door73ai/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ai/requests.jsonl` 的 SHA-256 为 `9597880cee4d1c541ab51e718fbfa714e47d6eb3fc533fff445f981bcc3f15ca`。
- `.local/gfx-hil/door73ai/door-samples.jsonl` 的 SHA-256 为 `08e4331d7b961e7ccb93dfcfcfb4aa0b7816821b7f15b5d09faeb8757cb2d0e1`。
- `.local/gfx-hil/door73ai/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ai/door-window.json` 的 SHA-256 为 `d5e47c7745345f0e0c73e64af193d42926f07d52ac14362260b6c9090d290522`。
- `.local/gfx-hil/door73ai/door-state/profile.json` 的 SHA-256 为 `a659b3790e634b71315a8ae139d1db1dd2a51d2a4234910e4f148f28defc0a2d`。
- `.local/gfx-hil/door73ai/107.png` 的 SHA-256 为 `e995dd44d68d43d0ea7e0daf7f49ce96903fc478759a87c28a16b2cc06dc0ae6`。
- `.local/gfx-hil/door73ai/109.png` 的 SHA-256 为 `7f551ac30f0588c246ae7b7d5a4de6099e50b6a9611086bdf649ab2eef8bfb4f`。
- `.local/gfx-hil/door73ai/after-door.png` 的 SHA-256 为 `11088146773687e3df33fa2b26909bd085c69605cf99cc88d4d65d5d5334856b`。
- `.local/gfx-hil/door73ai/home.png` 的 SHA-256 为 `2d4e3414fc69ddcc69237685532e1569cab85aa859728df7991326d8d21b4590`。
- `.local/gfx-hil/door73ai/103.png` 的 SHA-256 为 `98b2171cbdf5feff3aab8379d02f34ef265eca5b5bc3d6c5f75d4c57b520ebc7`。
- `.local/gfx-hil/door73ai/123.png` 的 SHA-256 为 `5101b2fdf4a70bc418812607e6012114738fe0b84dd4721817d14fbf5a0661a7`。
- `.local/gfx-hil/door73ai/143.png` 的 SHA-256 为 `25dbf5c7962271d090171eaafd558a515cf9da464f857e49029f35f9bd5b398e`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/107.png`
- `.local/109.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/103.png`
- `.local/123.png`
- `.local/143.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door09`，日期 `20261216`。
- 提交 `49170b55a382f60185b5c214608509e7f8d04c5d`。
- 会话 SHA-256 `2bbd05332464b228f665d40641511a9ee362879f137becc2be95aac2c87d1e8b`。
- 镜像 `.local/images/door-canvas05/door-canvas05-debug-hil.img`。
- 镜像 SHA-256 `cfffed04c17cb55eeec71156f30fd0b9040bdf78e79fbfc8ba0b05d58083b2b9`。
- 单次窗口至多 600 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

开门场景恢复画面。原神在横屏使用 2560 × 1600 画布，GPU 出现三次重启。

原神 7.2.0（1257）进程编号为 265，从启动确认后的 1.414 秒采集至 475.886 秒，共核对 21 张截图。

旧版解析器无法加载原包着色器中 2078 个 Metal 2.2 库。应用上游函数表修复后，2078 个库均通过解析和 AIR 解码。复核记录位于 `.local/gfx-work/yuanshen/offline.log`。
检查 049、051 和 054 号截图，天空、石柱与道路已可见，画面持续变化。画布和共享表面均为面板原生尺寸。未测量实际画面内每个对象的几何比例。
第 65.342 秒后常规采样停止。独立采样记录见 follow-canvas.jsonl，两段之间不推断画面是否连续。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 3 次，虚拟内存操作失败 0 次。
图形内存峰值为 599 MiB，累计拒绝分配 0 次。

构建预检核验了 143 个补丁。看门狗到期，启动后 647.163 秒确认设备自动返回 fastboot。本场未通过图形验收。

## 原始证据

- `.local/images/door-canvas05/door09/pregate.json` 的 SHA-256 为 `69d72b4c37a0edf306f8564513a7020a588a564e8f16a1a9bb3dddf5082c3047`。
- `.local/gfx-hil/door09/result.json` 的 SHA-256 为 `25ed3977e31e3681f3c170efafbfd16e6019ffc0ece69bd0739d03d226e4ccc5`。
- `.local/gfx-hil/door09/console.log` 的 SHA-256 为 `90bfad96c2dedfb03b2ce6479eaba6e180e1c2d52c7b7d18ff7cd7455632a762`。
- `.local/gfx-hil/door09/boot.log` 的 SHA-256 为 `5f1fbe6272185feb858c948277e9566cf65e6d7f0c12d8d0b20ad1e40026633c`。
- `.local/gfx-hil/door09/timing.json` 的 SHA-256 为 `523e9a8f1806e3cdc67e16007137bf32b9b5eaa9f1dda01ae5248fc2163b268e`。
- `.local/gfx-hil/door09/metrics.json` 的 SHA-256 为 `7715f3bf23604273e6d7dd7b5200a26f3046f433c6a4abf7446ae2370b2c3acf`。
- `.local/gfx-hil/door09/samples.jsonl` 的 SHA-256 为 `a2d9cad85fb2a2c6995628978fc3baa647f88fd34444916f819ae641a924ae5c`。
- `.local/gfx-hil/door09/panel-503548611599958.png` 的 SHA-256 为 `bb033441b787c0d46676afe1215037343389336c6dd1859d8056f85bf205986b`。
- `.local/gfx-hil/door09/049.png` 的 SHA-256 为 `9dfb1110bcc17db8ad20a5d68c77d861e68498ad4ce892b86d884cb62572c47e`。
- `.local/gfx-hil/door09/051.png` 的 SHA-256 为 `0afffc32c0e95b2132914dbfa069e6717d65f3abb10ea6a96ed08f74a036aa6e`。
- `.local/gfx-hil/door09/during/profile.json` 的 SHA-256 为 `b68ba5860bb87fd7fe175ce8c11ea0e8186f57c8b9d664ba1f40e875ad37d94e`。
- `.local/gfx-hil/door09/after/profile.json` 的 SHA-256 为 `af35410afe0a810438ad30e25feea8eecf837fc7d45d13d96f41331010ff9071`。
- `.local/gfx-hil/door09/follow-canvas.jsonl` 的 SHA-256 为 `5eabee07f72c156c647c99a76cf042a4a0eccfc1b03b0f2d9ba900d78e13b443`。
- `.local/gfx-hil/door09/panel-503548611599958.png` 的 SHA-256 为 `bb033441b787c0d46676afe1215037343389336c6dd1859d8056f85bf205986b`。

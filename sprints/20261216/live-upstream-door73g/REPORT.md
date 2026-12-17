# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73g`，日期 `20261216`。
- 提交 `e4348f6040063cb4ffe352e2771cffaed53002ca`。
- 会话 SHA-256 `427cc55b77429bca88e28af707541efde7870d8f9b3d8b50f77c6454fdb1923f`。
- 镜像 `.local/images/door-73probe/door-73probe-debug-hil.img`。
- 镜像 SHA-256 `bbbc36812ddc6ef91b7e12cb42de4363a09707a917b0c3e348e451d9512cabc1`。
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

恢复默认渲染路径后，原神继续提交命令，但三维背景保持黑色。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.970 秒后验证设备自动返回 fastboot。

第 13 个步骤有 14 次绘制，包括延迟光照、天空、大气、云层、雾和粒子。第 13 和第 14 次绘制使用源颜色系数 One、目标颜色系数 SourceAlpha 和加法混合。只得到完整步骤的颜色统计，尚不能归因到其中的某次绘制。第 4 个步骤的深度峰值约为 0.067，材质输出包含颜色，第 13 个步骤的主颜色输出抽样为零。

使用 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73g --between 109.png 183.png` 复核。完整合成周期覆盖 192 秒，应用完成 3428 次，每秒 17.854 次。系统合成增加 3429 次，平均 GPU 时间 48.033 毫秒。38 张截图相同。没有启动正式开门观测。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73probe/door73g/pregate.json` 的 SHA-256 为 `9d1c2820614bf8cea6ca254526f9fb27b8e147584ffd44e25eb25f1fdcb513b7`。
- `.local/gfx-hil/door73g/console.log` 的 SHA-256 为 `643efb8785ff24867a572c78533dcb56034dd31bc365b540da69c15e1fc22d08`。
- `.local/gfx-hil/door73g/boot.log` 的 SHA-256 为 `315efcee0cc3b33090c2b78cff93110c634d1626c8ff2040828c09f35ddede12`。
- `.local/gfx-hil/door73g/result.json` 的 SHA-256 为 `4a2bcecab945accde39447a61762770c90e0601953c5b009e7ac649b92a5218c`。
- `.local/gfx-hil/door73g/metrics.json` 的 SHA-256 为 `4768d670297f3f5996934ca8828e87173953438d9650d54d75459ad654b71b55`。
- `.local/gfx-hil/door73g/timing.json` 的 SHA-256 为 `512722c6163d263b0aa370abf51d844bc02a439b469973ec62e04fd9a1c1b684`。
- `.local/gfx-hil/door73g/requests.jsonl` 的 SHA-256 为 `56605338814ffc20d180a14dc1f16c062642d3524f9af3e1587a3fd3f16016ae`。
- `.local/gfx-hil/door73g/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73g/door-samples.jsonl` 的 SHA-256 为 `4526d334466e618c3e73b9edba5d5d7003c173a7008d20e3ae823141c044da27`。
- `.local/gfx-hil/door73g/door-state/profile.json` 的 SHA-256 为 `f0092eb58a8bc230059570c1c51995e5f650a1cea677c67bdc87daf0f2f8c463`。
- `.local/gfx-hil/door73g/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73g/lock-ready.json` 的 SHA-256 为 `84aff396c283fdb5b8fd3db8af74fe4cc4b06cdee092ecdc6b911427bd61d839`。
- `.local/gfx-hil/door73g/desktop-ready.json` 的 SHA-256 为 `e9ef4325ef5a97c3f5d313d486cb74975affa81b232c83a4fc218b94d24a4ff1`。
- `.local/gfx-hil/door73g/054.png` 的 SHA-256 为 `d3bb6614f5ee46e17a0e8cc4e8d0d61875fecf5f4184cd7575e2136ac7ac3d19`。
- `.local/gfx-hil/door73g/060.png` 的 SHA-256 为 `db5208f065789669fd8d42c9c4994e138f345641c8911e0741f62c06faa61191`。
- `.local/gfx-hil/door73g/109.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73g/183.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73g/home.png` 的 SHA-256 为 `faf7c3181d5c07f622e9a9e8f3dd866e38947cb5bc2506b0590ca37bc5d6431c`。
- `.local/gfx-hil/door73g/diagnostic.jsonl` 的 SHA-256 为 `9ab5a511c9e9ba691c5d6f7656fe298e8ae0d0e285f05613fa5158757eee316d`。
- `.local/gfx-hil/door73g/probe/profile.json` 的 SHA-256 为 `add11774712cb9d6fbdff78255f7c3a8e60a16e3ce699a007aa143d3449c470d`。
- `.local/gfx-hil/door73g/probe/shader-draws.json` 的 SHA-256 为 `14adf8a3b347dc7c5c6000f1357adfac749c49894a5866bd67204f19602a821b`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/054.png`
- `.local/060.png`
- `.local/109.png`
- `.local/183.png`
- `.local/home.png`

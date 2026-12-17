# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73h`，日期 `20261216`。
- 提交 `9a8fb7495a710a39236ddb2862566b57b6957782`。
- 会话 SHA-256 `c69d0362b3a925caf103d5be49e96d7340e2f4f47b16b0da265a85c684467e87`。
- 镜像 `.local/images/door-73stage/door-73stage-debug-hil.img`。
- 镜像 SHA-256 `87e96157f9e2df05ef8c979295769a786730ac6f4b65d8240cf7661bfb60570d`。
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

真机分步绘制确认第 13 个渲染步骤的最后一次绘制使主颜色纹理变黑。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.617 秒后验证设备自动返回 fastboot。

第 13 个渲染步骤包含 14 次绘制。以同一命令缓冲的资源在两张独立的 1638 × 1024 颜色纹理中依次重放到第 3、6、12、13、14 次绘制。主颜色对应编号 103、106、112、113、114，辅助颜色对应 203、206、212、213、214。独立绘制不写入游戏的可见性查询结果。每张纹理均匀抽取 8 行，共 13104 个像素。

第 13 次高度雾绘制后两张纹理的 RGB 均值均为 0.0400、0.1408、0.3793。第 14 次 Unlit/Util_HalfResParticleStencil 绘制后，主颜色峰值全部为零，与原始绘制结果相同，辅助颜色统计不变。输入纹理编号 17 来自第 9 个渲染步骤，具有非零 RGB，Alpha 均值 0.8239，范围为 0 至 1。该绘制的 RGB 混合系数为 One 和 SourceAlpha。尚未区分纹理采样、着色器转译和硬件混合的具体责任。

使用 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73h --between 109.png 181.png` 复核采样后的诊断区间。覆盖 186 秒，共 3256 次应用完成，每秒 17.505 次，平均 GPU 时间 47.419 毫秒。37 张截图相同，未启动正式验收。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73stage/door73h/pregate.json` 的 SHA-256 为 `f87141ec4eb20aeb004e8a10ef9613070eab132a9fdfb4eba59be5f62edac856`。
- `.local/gfx-hil/door73h/console.log` 的 SHA-256 为 `8d4226bcb14636fba10e5e12a7bb3e3ac8dba9dd9ba01cfa6622148e6c973fa0`。
- `.local/gfx-hil/door73h/boot.log` 的 SHA-256 为 `f999d612889a4094d1a6a97ac575231bff670982a4463974dfd4e25f28c48342`。
- `.local/gfx-hil/door73h/result.json` 的 SHA-256 为 `22f069af03a2f63753c75eb014e90b3b15f47b0868079418edc02f6956768902`。
- `.local/gfx-hil/door73h/metrics.json` 的 SHA-256 为 `162bd8e4da5282d4ab9d6ae680715c8cc5a020a6a63ffa641cec4bbd07e2ec55`。
- `.local/gfx-hil/door73h/timing.json` 的 SHA-256 为 `5e1b5369b77341e9481bf2eb2e7fac717bf2dceb319101518fa0dde852436f07`。
- `.local/gfx-hil/door73h/requests.jsonl` 的 SHA-256 为 `8dd37fd5828f20fca309d8be9ff2d68095cc94cff9eebb2321b838f696e80773`。
- `.local/gfx-hil/door73h/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73h/door-samples.jsonl` 的 SHA-256 为 `8548aa0458e36ac6ac6f53ca47950922e987d6d7810a6b9f9d826f3fe75cfe87`。
- `.local/gfx-hil/door73h/door-state/profile.json` 的 SHA-256 为 `b5b6d30493a0a8cd711351c7265bd4f4bc97f102a9cb81e05d44f077bae889ed`。
- `.local/gfx-hil/door73h/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73h/lock-ready.json` 的 SHA-256 为 `3e2002f37bbd49aeb4b5a5365bdde54d67cfae4e656842b2ba3f202a93d678e7`。
- `.local/gfx-hil/door73h/desktop-ready.json` 的 SHA-256 为 `be9caa3b9641c195bcf2ffbb857bda20efe33567308949a9c60ab0a86be6a7e0`。
- `.local/gfx-hil/door73h/052.png` 的 SHA-256 为 `7f1a863d377328ae8916e7a91758d4ae7e1ab446a0d9518927bf7310a32b4ba9`。
- `.local/gfx-hil/door73h/058.png` 的 SHA-256 为 `12e2dac3faed734563041bbb6834d119a887e73ebce0e31168f09866b5f40dac`。
- `.local/gfx-hil/door73h/089.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73h/109.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73h/181.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73h/193.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73h/home.png` 的 SHA-256 为 `6091d9bfb3f8a3593ae5729c14c3306d55d2de9ab6b2d3e84da14fe0f2e5edc7`。
- `.local/gfx-hil/door73h/diagnostic.jsonl` 的 SHA-256 为 `6e0249d82a499da540ea3d20a10f85b9978dbf5df025ea34a820d5172ba51330`。
- `.local/gfx-hil/door73h/stage/profile.json` 的 SHA-256 为 `a7b2333df357410dbc545e44718f96416bbb32ac0db547063881694597eec6bf`。
- `.local/gfx-hil/door73h/stage/shader-draws.json` 的 SHA-256 为 `7429a1f531101764194a0d786eb0f03c44c59bd48e088cc49cccdd8d9e2ab943`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/052.png`
- `.local/058.png`
- `.local/089.png`
- `.local/109.png`
- `.local/181.png`
- `.local/193.png`
- `.local/home.png`

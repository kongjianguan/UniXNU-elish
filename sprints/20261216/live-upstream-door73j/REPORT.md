# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73j`，日期 `20261216`。
- 提交 `cd8554450f6c77e8df10dd48aa1a7c50222fa5d6`。
- 会话 SHA-256 `100f7b857711c84f3f8ee7123fb11076e479f633954ad5c9a2aa2f4137f1e8b5`。
- 镜像 `.local/images/door-73msaa/door-73msaa-debug-hil.img`。
- 镜像 SHA-256 `ce1e78519b17358bf747d4c3e459a33706f48db033212de7a33324800d32cc59`。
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

首次启动在应用更新进度 100% 时停止提交，重新打开游戏后显示动态大门。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.635 秒后验证设备自动返回 fastboot。

进程 338 在应用更新 100% 处停止提交。启动后约 346 秒主线程仍在 semaphore_wait_trap，346 项提交已完成，失败 0 项。没有同一时刻的工作线程调用记录，无法据此确定等待的原因。

采集状态后关闭进程 338，同一系统中重新启动原神。进程 579 正常绘制登录大门。使用 `frames.py door73j --samples native/samples.jsonl --between 011.png 018.png` 复核，33 秒内有 485 次完成，每秒 14.697 次，平均 GPU 用时 58.973 毫秒。此段仅作诊断。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73msaa/door73j/pregate.json` 的 SHA-256 为 `3720209216866b706497b30e417b05ca1d4b883a8910d21022c1541727ec487d`。
- `.local/gfx-hil/door73j/console.log` 的 SHA-256 为 `f9896d9638150c91e445a8d680d5a46b02e3a3d3f4bcd0af497ae7ef0bf55d39`。
- `.local/gfx-hil/door73j/boot.log` 的 SHA-256 为 `18017726c236c1abc33f0c5af6ecf8a624198120ec7f548086eafd7c62c4d12c`。
- `.local/gfx-hil/door73j/result.json` 的 SHA-256 为 `65030ef5d5418571dd8df792f1727d562c48e9fceffe81927973e8bdccb95cda`。
- `.local/gfx-hil/door73j/metrics.json` 的 SHA-256 为 `b0f45b8563333d60f9d8012090c29d4af73cc201212ae0092c597d78f2371bf1`。
- `.local/gfx-hil/door73j/timing.json` 的 SHA-256 为 `d1e76cbb2427ae0a86e04262eb049e521ff110ccc68667448c5a6d36da76ba11`。
- `.local/gfx-hil/door73j/requests.jsonl` 的 SHA-256 为 `328fcd52f4209b00afa43a922c22ae9596d303a3c19469686cab1715abcd7195`。
- `.local/gfx-hil/door73j/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73j/door-samples.jsonl` 的 SHA-256 为 `6f5fb6a61b020a3bb817584ed7cf64f02f0905801767ef252a9cca25deffb964`。
- `.local/gfx-hil/door73j/door-state/profile.json` 的 SHA-256 为 `b03d0462d7513907dee2063d5505e2e157b3ad3f27db130116cf299650e0ccae`。
- `.local/gfx-hil/door73j/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73j/lock-ready.json` 的 SHA-256 为 `c4c72c22e96216d4496915dcccc6302e5a15006ba96fd4e2e426da090a7d0943`。
- `.local/gfx-hil/door73j/desktop-ready.json` 的 SHA-256 为 `69c8229e8094ce46cbaa4f5e632ed9af29949c80a36c8369b4e45791c799cda9`。
- `.local/gfx-hil/door73j/101.png` 的 SHA-256 为 `1a8c159f8d0c6ebec63128d758e1610afa058f43f8403949a3c39c8aafdd757d`。
- `.local/gfx-hil/door73j/103.png` 的 SHA-256 为 `1a8c159f8d0c6ebec63128d758e1610afa058f43f8403949a3c39c8aafdd757d`。
- `.local/gfx-hil/door73j/179.png` 的 SHA-256 为 `1a8c159f8d0c6ebec63128d758e1610afa058f43f8403949a3c39c8aafdd757d`。
- `.local/gfx-hil/door73j/193.png` 的 SHA-256 为 `1a8c159f8d0c6ebec63128d758e1610afa058f43f8403949a3c39c8aafdd757d`。
- `.local/gfx-hil/door73j/diagnostic.jsonl` 的 SHA-256 为 `6f9fb85630e1c3c2abf23c7fd25f3a2ec7b21875a3d3613ca271706e078d9d3a`。
- `.local/gfx-hil/door73j/loading/profile.json` 的 SHA-256 为 `9b7afb89ed67dc2cfd42f57e54500485264d5346a5c40b05e477db1442653e92`。
- `.local/gfx-hil/door73j/native/before.png` 的 SHA-256 为 `1a8c159f8d0c6ebec63128d758e1610afa058f43f8403949a3c39c8aafdd757d`。
- `.local/gfx-hil/door73j/native/process.json` 的 SHA-256 为 `290e4acc236981040b7f3855f598afe96e34821e72511cddc313722791b26b30`。
- `.local/gfx-hil/door73j/native/009.png` 的 SHA-256 为 `ca050c62cbe8fe07b297f55d4944f12c4bdb1b897a431f8c111ce5e823e517f3`。
- `.local/gfx-hil/door73j/native/011.png` 的 SHA-256 为 `31c188082948a701e8efa3b2c2fb447bebe8066f0d8923e853583271a3242aa7`。
- `.local/gfx-hil/door73j/native/018.png` 的 SHA-256 为 `a99391a6a2c575983a89e2d789b16161017e9ce583f65e45270afbbcf300320d`。
- `.local/gfx-hil/door73j/native/samples.jsonl` 的 SHA-256 为 `285b2cfc8bfae75058aaee4dcc93f8bfc1bd8774d2ee63e55f70dc7026a5fa2a`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/101.png`
- `.local/103.png`
- `.local/179.png`
- `.local/193.png`

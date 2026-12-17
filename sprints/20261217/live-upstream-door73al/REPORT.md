# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73al`，日期 `20261217`。
- 提交 `e491099f4d34925e5ca50560f580c0e9d6ae8669`。
- 会话 SHA-256 `9cf98c4f6d155f292eca05f7886e40b4ef733ddc73efd117a0037bc15c083a90`。
- 镜像 `.local/images/door-73preload/door-73preload-debug-hil.img`。
- 镜像 SHA-256 `e7cb26cd6f17abd402a32316a4fcbcba6c506eb947cc37af5fe4879449aeabff`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 225.029 秒，未完成 300 秒验收。

原神 7.3.0（1277），185 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.694 秒后核实自动返回 fastboot。

进程 361 在中断前的窗口完成 5164 帧，区间平均 22.948 FPS，仅用于诊断。

观测窗口期间，同步点 14332，串口第 20924 至 21040 行，最大间隔 1.449459 秒，帧序号 6296 至 6297。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73preload/door73al/pregate.json` 的 SHA-256 为 `86a994d3b255c35a25f1d19db6f9da165f42a67fbec908bbba1d7c5e414698de`。
- `.local/gfx-hil/door73al/console.log` 的 SHA-256 为 `d689291ec2807f25ee45100a1b2af4730eb6c01ac28b7d4ec49effb55e7210f1`。
- `.local/gfx-hil/door73al/boot.log` 的 SHA-256 为 `0488d0d25d2f0203805bd730ff1691a871ba216d6d2e6b94810b46044b1d6c2e`。
- `.local/gfx-hil/door73al/timing.json` 的 SHA-256 为 `04c8a2fb0591e0e8854d423fdc0125211931b636abe0788b0dbf12fd51aea159`。
- `.local/gfx-hil/door73al/result.json` 的 SHA-256 为 `cabb05b8901665efb3232dc284d896fda227e03b789e543df503cdd03f84cedb`。
- `.local/gfx-hil/door73al/metrics.json` 的 SHA-256 为 `d8823bec5ba5d5d8e369c80f4ead0df329419640cd903344548d4ad29f8724aa`。
- `.local/gfx-hil/door73al/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73al/requests.jsonl` 的 SHA-256 为 `0ba09c9d42a439dde1eda5c5eb786bb321d2772bedb4988a327aeffbb1ce7529`。
- `.local/gfx-hil/door73al/door-samples.jsonl` 的 SHA-256 为 `d2c98cfdfbd93317a669bf8618e5dbf781bb5346b98284ccb4ed80985181d380`。
- `.local/gfx-hil/door73al/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73al/door-state/profile.json` 的 SHA-256 为 `b27105bebd81264c3e017b675dd43ac6ea9b7cde61e35af57d70dc741dadfa66`。
- `.local/gfx-hil/door73al/observe-error.txt` 的 SHA-256 为 `161480f01ce3468f52ed874382fae3fc4e1398a41668fc99aea12539a8fad540`。
- `.local/gfx-hil/door73al/ui-match.jsonl` 的 SHA-256 为 `f94c86680746c3448adf77c064d1e65cb6cd1893fe133a2b5e73c371790ac57a`。
- `.local/gfx-hil/door73al/diagnostic.jsonl` 的 SHA-256 为 `b5848f071711469ecde7451c3c4ac4bb22bdc5ba2d32b15f830dae94c2f5e44d`。
- `.local/gfx-hil/door73al/door-ready.json` 的 SHA-256 为 `cbc43f2c1eade099d58b0c4a28908c7452b6af0a835d622a40a3f308320bb7ce`。
- `.local/gfx-hil/door73al/home.png` 的 SHA-256 为 `dbd2e87b545cd18a35625c9a8a1512edd99bbec5f56dc97cddb43fd75e027056`。
- `.local/gfx-hil/door73al/102.png` 的 SHA-256 为 `946d11e025d1cd425f1da1add083385b932f10a5cb057f4da441c822fecd2d73`。
- `.local/gfx-hil/door73al/134.png` 的 SHA-256 为 `8510ef5f3a12d49de85a5bec21f346693a57fda11a4635d893c5e504fd83f0fc`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/102.png`
- `.local/134.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ac`，日期 `20261217`。
- 提交 `6738891a57d3c54cdb3ab0e83f92d03edef53e7c`。
- 会话 SHA-256 `ecf23369cc3ee1bfccfa984c88ab754d4f08a4c4bbc9492a3908c550c69178cc`。
- 镜像 `.local/images/door-73lanes/door-73lanes-debug-hil.img`。
- 镜像 SHA-256 `02cae99205663b925f34b9418aca5c4d9140cc6ab02464be90ee2c1c3b40a66c`。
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

原生画布极高预设在 GPU 重启后中断观测。仅记录 285.045 秒，未完成 300 秒验收。

原神 7.3.0（1277），171 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.723 秒后核实自动返回 fastboot。

进程 354 在中断前的窗口完成 6186 帧，区间平均 21.702 FPS，仅用于诊断。

观测窗口期间，同步点 17654，串口第 26078 至 26229 行，最大间隔 1.371790 秒，帧序号 7869 至 7870。

图形内存拒绝累计 0 次。GPU 重启 1 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73lanes/door73ac/pregate.json` 的 SHA-256 为 `d2568bff4c1a1d89c66e4a46c385d7bfa2095ed3b23bc8eebfb872783cc20469`。
- `.local/gfx-hil/door73ac/console.log` 的 SHA-256 为 `edaaaac5da2c40ce3aa3c0438c398097d01ff03b26be9b9576ec3811936422fa`。
- `.local/gfx-hil/door73ac/boot.log` 的 SHA-256 为 `f96c72a44c92df79929fa1d60b7d0163d93d92cb095b1964a2adfbb6c3df8df3`。
- `.local/gfx-hil/door73ac/timing.json` 的 SHA-256 为 `44b43edf7767ac9b4680b9d269d344d0594c6279b3e526b7a159842e7175ac4c`。
- `.local/gfx-hil/door73ac/result.json` 的 SHA-256 为 `00f1d2af884c3621f2cc0d3e5cc48542c03ec403f16b5e53b802510fc555b2a1`。
- `.local/gfx-hil/door73ac/metrics.json` 的 SHA-256 为 `e8692dde09250bc9cb0d33172ec76591dcbe00add117a5ead25cc890b4bdde52`。
- `.local/gfx-hil/door73ac/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ac/requests.jsonl` 的 SHA-256 为 `76cbbfe10d368269ea066a542cdd752549ca1d2b1fd9f16833a23c9db70c8caa`。
- `.local/gfx-hil/door73ac/door-samples.jsonl` 的 SHA-256 为 `b590b75256f48024308ccb0d924c0987f9cb1d199e41b507c3f867cfaf067764`。
- `.local/gfx-hil/door73ac/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ac/door-state/profile.json` 的 SHA-256 为 `f8785260f1585a60a5bd06221df52295972cca7a8c0897a87ad55ab1e9c022db`。
- `.local/gfx-hil/door73ac/observe-error.txt` 的 SHA-256 为 `9b8c4d55fc634cec7de9c3c6f32df719f57a4b013c5c9a1b57f36c12b226f2ef`。
- `.local/gfx-hil/door73ac/ui-match.jsonl` 的 SHA-256 为 `8ab77f30d0fe27f5487092c716090d65ed39b60b0fa01cb67c433a120c5344a1`。
- `.local/gfx-hil/door73ac/diagnostic.jsonl` 的 SHA-256 为 `61ffebce114374cb55ec614981dc0fecce8405d223119bb54967c14851fe0c7a`。
- `.local/gfx-hil/door73ac/door-ready.json` 的 SHA-256 为 `37911caa5a69b751a221fd0889d4b4c55965ebf5242451800f1a3177485c3009`。
- `.local/gfx-hil/door73ac/home.png` 的 SHA-256 为 `524fcf3792457473950186b7b329d60489a4713804b0a77a2a614d61cf44197d`。
- `.local/gfx-hil/door73ac/110.png` 的 SHA-256 为 `117f679c28b7266382a8c065d62bba91a8e7601129eaeb9dc12b3da4c167430f`。
- `.local/gfx-hil/door73ac/150.png` 的 SHA-256 为 `b081908adea42371d8ac0ba44034728750c41f881650c5f88d7d6bbe13457932`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/110.png`
- `.local/150.png`

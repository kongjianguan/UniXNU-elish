# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73b`，日期 `20261216`。
- 提交 `f6c0d700533d48d21804cb01604a7f0b1066dce4`。
- 会话 SHA-256 `8412b727d26014a2e261bfee746c87f9ab21f9ef023a6f588f58785dc69a3f0a`。
- 镜像 `.local/images/door-73own/door-73own-debug-hil.img`。
- 镜像 SHA-256 `d0a7a9e248d0510f332c13c4be161d0c40333e738a421b16603151d873e0d115`。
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

开机画面尚未消失时请求打开游戏，游戏停在带黑边的白屏。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.828 秒后验证设备自动返回 fastboot。

本场使用提前登记图形内存归属的内核。应用清单刷新后 SpringBoard 进程 300 已持续存活，040.png 仍为启动标志。游戏进程 345 使用 2048 × 1536 画布，主线程等待信号量，完成记录停止在第 92 条。系统合成完成计数从第 141 秒至第 900 秒保持 62。

经核对进程后结束无响应的游戏，系统重新启动游戏的请求返回 rc=11。桌面进程更换为 689 后，画面仍与 108.png 相同。本场没有进入开门动画，也没有跨越 512 MiB 限额，无法判定扩展内存的效果。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73own/door73b/pregate.json` 的 SHA-256 为 `20ac7b51964a4472da8d816166c60b3b1f8f848c04cc8e75703ec5812531f0dd`。
- `.local/gfx-hil/door73b/console.log` 的 SHA-256 为 `92aeb44396c9ae35a46b27690597343073a9adb9a1bf915f09631672a86a05fc`。
- `.local/gfx-hil/door73b/boot.log` 的 SHA-256 为 `b374ecb6dec4a9cec784bea7f2c058c9ac29fed34f5630a65ac19868067fe538`。
- `.local/gfx-hil/door73b/result.json` 的 SHA-256 为 `275bae806f6a8d895c18debee6edeabf68ad5a7ab026955e53743e438431e60c`。
- `.local/gfx-hil/door73b/metrics.json` 的 SHA-256 为 `fee433ab74192854de90a28b340f56e490555d2b37e575b93c20678200b3350d`。
- `.local/gfx-hil/door73b/timing.json` 的 SHA-256 为 `ca296745ae3018eb1b32af5bfb691f7caea80cdda85765e6736cc166d134ab74`。
- `.local/gfx-hil/door73b/requests.jsonl` 的 SHA-256 为 `bd74c61b174c226693e8e840ab26414d805155cd881eae4db59c597c9c19e8f7`。
- `.local/gfx-hil/door73b/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73b/door-samples.jsonl` 的 SHA-256 为 `038d8a38524bb082d59674a1292578730d98649c8393b8128f13acb0541904e4`。
- `.local/gfx-hil/door73b/door-state/profile.json` 的 SHA-256 为 `95624dc47cf19b80fa766932af2f8efe3cb732f82814cbd5f9a72f41e28d3573`。
- `.local/gfx-hil/door73b/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73b/springboard.jsonl` 的 SHA-256 为 `c5f58faa97e63b896cf06ea4b281f4b75b4a6bddbbbf62616fe6be4959ee6949`。
- `.local/gfx-hil/door73b/040.png` 的 SHA-256 为 `1b31e21e587f38ba216c829d4d1f3be8b9daa4cf15bfda521291926e4245a02e`。
- `.local/gfx-hil/door73b/108.png` 的 SHA-256 为 `9d6b544c691435674debb2b514e11c60f6200da0e2a2099b7f50b7d757d65105`。
- `.local/gfx-hil/door73b/113.png` 的 SHA-256 为 `9d6b544c691435674debb2b514e11c60f6200da0e2a2099b7f50b7d757d65105`。
- `.local/gfx-hil/door73b/127.txt` 的 SHA-256 为 `fb2d1f9a862fb257b2f4f91c013a4ac3e9ff2680447a98b698f905113462829f`。
- `.local/gfx-hil/door73b/135.png` 的 SHA-256 为 `9d6b544c691435674debb2b514e11c60f6200da0e2a2099b7f50b7d757d65105`。
- `.local/gfx-hil/door73b/138.png` 的 SHA-256 为 `9d6b544c691435674debb2b514e11c60f6200da0e2a2099b7f50b7d757d65105`。
- `.local/gfx-hil/door73b/observe-error.txt` 的 SHA-256 为 `59f9a1ffde92d94193627421c4f57a4c5d5115e072fcaa42ab47769253656f5d`。
- `.local/gfx-hil/door73b/failure.log` 的 SHA-256 为 `cfcfd0234bb97b44a37383c4e8fbbda48dfc8d43c1718e7ae7000558221d287a`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/040.png`
- `.local/108.png`
- `.local/113.png`
- `.local/135.png`
- `.local/138.png`

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ap`，日期 `20261217`。
- 提交 `809fe536df327cb83a9b7e3b654589d172abeee2`。
- 会话 SHA-256 `31cab4edf73a140d485585af091e68dbc0d84aeb6df9b3b55f653f54a68191b2`。
- 镜像 `.local/images/door-73push/door-73push-debug-hil.img`。
- 镜像 SHA-256 `47039957c41feda5228c4ee26d6b1586ebaacaf094082a79e51de27eee8881e3`。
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

原生画布极高预设，连续 300.377 秒内完成 6894 帧，平均 22.951 FPS。

原神 7.3.0（1277），192 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.855 秒后核实自动返回 fastboot。

进程 348 在串口窗口内完成 6894 帧。最后一帧到窗口结束间隔 0.025 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1402909646 至 1434909646 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。23.308 FPS，GPU 均值 29.610 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.440 毫秒。

进程 403 在串口窗口内完成 2680 帧。最后一帧到窗口结束间隔 0.003 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1850030256 至 1882030256 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。22.826 FPS，GPU 均值 30.605 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.482 毫秒。

合成每秒 22.951 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 85.867 毫秒。

1% Low 和 0.1% Low 分别为 14.662 和 12.948 FPS。帧时间 P50、P95、P99 分别为 42.991、54.935、63.987 毫秒。GPU 平均时间 29.747 毫秒，调度等待均值 14.540 毫秒。

进程 348 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 34.770、24.006 毫秒。

进程 403 的 48 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 35.485、22.073 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73push/door73ap/pregate.json` 的 SHA-256 为 `0fb0b3abbf1055bfaca0deb30ed0403e3caafc2eaad843d831b2788c4a4fee3c`。
- `.local/gfx-hil/door73ap/console.log` 的 SHA-256 为 `f00e7268338d1ffd9e826551244703096d91b860727a9703d77a53cfee7b074c`。
- `.local/gfx-hil/door73ap/boot.log` 的 SHA-256 为 `89a976b45ac166273079fc46be12e6c04ccae2b22720c37452c303300169f73c`。
- `.local/gfx-hil/door73ap/timing.json` 的 SHA-256 为 `1a6537a6e69046e628e4f33bdda2932f7e537bb4bb21d7a568b8aee78f2d8f8d`。
- `.local/gfx-hil/door73ap/result.json` 的 SHA-256 为 `efadcb8d9eac347a25a307a63cbb2f3f6d5467016d6cde90ae5e4c90244e8882`。
- `.local/gfx-hil/door73ap/metrics.json` 的 SHA-256 为 `9ae27d9d921fe071ebe9e9e60e915a9df01eca98a4074773ac71cd5510d3bf65`。
- `.local/gfx-hil/door73ap/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ap/requests.jsonl` 的 SHA-256 为 `d87702f8b143c0c5686d7397cd7309d6cf86dcf06c78f833ecdb62b468538c6d`。
- `.local/gfx-hil/door73ap/door-samples.jsonl` 的 SHA-256 为 `e1eccd47493f8465c2a430740cd2a1a27492bbbd4010098a22d92fc4a4ea0793`。
- `.local/gfx-hil/door73ap/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73ap/repeat4-window.json` 的 SHA-256 为 `6cfdd49118794017a31931cbdf9c75c53585b1f968a9e5ccfa86da6a3ec9028e`。
- `.local/gfx-hil/door73ap/door-window.json` 的 SHA-256 为 `3396b12f9db89b5caeee1a71af12d11cd443a136b3d2cb5f8683017bc3156c62`。
- `.local/gfx-hil/door73ap/door-state/profile.json` 的 SHA-256 为 `4faba60c4d9c16f2c5ed3a4ab0e654cc05a1ea7b8e4733be278496b86d38c147`。
- `.local/gfx-hil/door73ap/103.png` 的 SHA-256 为 `bfabd50627d784305f09928d0df4f129e484d8f0662d2b5588a19b841fc0a584`。
- `.local/gfx-hil/door73ap/105.png` 的 SHA-256 为 `60586b70d3d8d025b3dbd51aad75de53a4cfe3aed747e8d2be3dbd6333d46ac7`。
- `.local/gfx-hil/door73ap/repeat4/profile.json` 的 SHA-256 为 `8ab5394e0c8dba79ea76af5bf1339c430d16874e7cb6253c5e03034d97924340`。
- `.local/gfx-hil/door73ap/746.png` 的 SHA-256 为 `d49b4042d6b872256ab85215e90d05b0eb5fd96b629a571a122210b692c53840`。
- `.local/gfx-hil/door73ap/748.png` 的 SHA-256 为 `fc10b14cc04f082ee10c46443296775664d000ac2e94daccf86908d5e64865e4`。
- `.local/gfx-hil/door73ap/750.png` 的 SHA-256 为 `d8352b159501636a34a66c39842542329fdac65b164304f7d18053fe291e8d8a`。
- `.local/gfx-hil/door73ap/752.png` 的 SHA-256 为 `312ab9ec5413998be0412ef25299be7599aaf59b2d930e85e580e06621118ec9`。
- `.local/gfx-hil/door73ap/754.png` 的 SHA-256 为 `5fd434dda0732de8b0563873e62d466de6741061667556f65a9612a21db926f0`。
- `.local/gfx-hil/door73ap/756.png` 的 SHA-256 为 `6dc920a98178e695d1503e63fd9ca02c0131e5f7cd0c2b3b521bb79b62dc8ebd`。
- `.local/gfx-hil/door73ap/after-door.png` 的 SHA-256 为 `ddb63173bfa7cbd723c8922ab3bcbcfa52ad20de478ef6da3a9761a0c884a1e9`。
- `.local/gfx-hil/door73ap/home.png` 的 SHA-256 为 `215705e54b634068f8530ff1069515110d03b9edf406d1eed49188ea8a205ed9`。
- `.local/gfx-hil/door73ap/097.png` 的 SHA-256 为 `c0825823bbb3d6a2b19892fa36852c643be986f07434d7801f06ab1cdc89ed88`。
- `.local/gfx-hil/door73ap/117.png` 的 SHA-256 为 `8cda468f6ed894f878a81f847a6e4ec8865a6b4187dcc61f13cf0ca2a85491e7`。
- `.local/gfx-hil/door73ap/137.png` 的 SHA-256 为 `452710553a95b890cbc013a9a715f3460c5b4440b0bfcd18faf707021eeacc06`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/103.png`
- `.local/105.png`
- `.local/746.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/097.png`
- `.local/117.png`
- `.local/137.png`

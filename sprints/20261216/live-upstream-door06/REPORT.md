# 高优先级上游同步与并行真机验证实测报告

- 会话 `door06`，日期 `20261216`。
- 提交 `6ed852acac24ef23ee5faef3b2ab49228bedb275`。
- 会话 SHA-256 `33d1a5285be4e15a9c9b4787d91c8375ba8a9feed5bf38b65a58fcc07c5cad57`。
- 镜像 `.local/images/door-ram02/door-ram02-debug-hil.img`。
- 镜像 SHA-256 `3917a849cdd6ef484e016aa884c5bdbb9188f690a39c2f43b9133ff230d19a4d`。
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

恢复完整内存配置后，原神保持运行，开门画面仍为黑色。

原神 7.2.0（1257）进程编号为 264，从启动确认后的 1.434 秒采集至 485.170 秒，共核对 45 张截图。

使用 p2-v11 的引导程序和设备树。系统管理的内存为 5,641,994,240 字节，附加的 459,936 页均通过检查。应用仍有图形内存分配遭拒。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 0 次，虚拟内存操作失败 0 次。
图形内存峰值为 1214 MiB，累计拒绝分配 159 次。

构建预检核验了 96 个补丁。看门狗到期，启动后 646.658 秒确认设备自动返回 fastboot。未对游戏帧率作出结论。

## 原始证据

- `.local/images/door-ram02/door06/pregate.json` 的 SHA-256 为 `42a726b539ad7e2d6fe78a0140c33ab1f440cae103ea2db9e2ed3fbee66e83bd`。
- `.local/gfx-hil/door06/result.json` 的 SHA-256 为 `16739506b46a100f91b18f6c7a3711c2d9f631a90310dc648db88215cc4f90cc`。
- `.local/gfx-hil/door06/console.log` 的 SHA-256 为 `ee398379666bca544739624e09b8119588c9700ab7737c44fbbe3a1a37fc6ae1`。
- `.local/gfx-hil/door06/boot.log` 的 SHA-256 为 `983f2ae29d21ca1eb82ab5219f81f98db0cbe375a51d3e8620ce4a2174338c45`。
- `.local/gfx-hil/door06/timing.json` 的 SHA-256 为 `fef1e7cc01df3077b784966ed82bf107b6a14334fd07b1e12754f5a5928b200e`。
- `.local/gfx-hil/door06/metrics.json` 的 SHA-256 为 `04dedf5575a3ff9405e83efbec965b3530f5c6ad1292ae7b402a7c1d721cff3e`。
- `.local/gfx-hil/door06/samples.jsonl` 的 SHA-256 为 `e8f336ff18df54b7696e5ca8aa25fbff3d41fe6bd9fc3b71c28125fafa15cfcf`。
- `.local/gfx-hil/door06/158.png` 的 SHA-256 为 `94e97022b1fd1aabca56977db8d54ee993a54fb72418326648399bb70f756ee3`。
- `.local/gfx-hil/door06/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door06/during/graphics.json` 的 SHA-256 为 `353bb0a8703dd018799883e44e3b25e1f2ff0a88335c86d633c62b8bfbbdf04d`。

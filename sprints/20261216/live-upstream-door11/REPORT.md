# 高优先级上游同步与并行真机验证实测报告

- 会话 `door11`，日期 `20261216`。
- 提交 `49170b55a382f60185b5c214608509e7f8d04c5d`。
- 会话 SHA-256 `b28d33bc6d2b8da6d60f26c0f3d3d438a634c16e808d37de567ea2f61ecede02`。
- 镜像 `.local/images/door-sysmem07/door-sysmem07-debug-hil.img`。
- 镜像 SHA-256 `ebfde8576ff938b35165870a5efd6ff1ea7ada5659a0de95712c4a5c26ef544f`。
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

强制使用系统内存渲染时，原生尺寸的开门场景帧率进一步降低。

原神 7.2.0（1257）进程编号为 257，从启动确认后的 1.602 秒采集至 341.340 秒，共核对 33 张截图。

在第 50 至 90 秒的四个十秒窗口内，每秒完成约 7.5 至 8.0 帧，GPU 耗时约 119 至 126 毫秒。强制使用系统内存仅用于此次诊断。
第 341.340 秒之后采集连接超时，此时正在上传 7.3.0。没有用后续窗口计算帧率。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 0 次，虚拟内存操作失败 0 次。
图形内存峰值为 592 MiB，累计拒绝分配 0 次。

构建预检核验了 143 个补丁。看门狗到期，启动后 646.525 秒确认设备自动返回 fastboot。本场未通过图形验收。

## 原始证据

- `.local/images/door-sysmem07/door11/pregate.json` 的 SHA-256 为 `7983f56c531e583323117c76699fa673aa2e3f8e000ea60067c918b38f07decc`。
- `.local/gfx-hil/door11/result.json` 的 SHA-256 为 `22c62e459bacdfd1f24b6717ac26bac2264e798c7af34a412e9393b3dc560502`。
- `.local/gfx-hil/door11/console.log` 的 SHA-256 为 `f08d47c25073fb4bba48c6708fee7b13b4333b4b77bc12a8f93e6377d1b2a87a`。
- `.local/gfx-hil/door11/boot.log` 的 SHA-256 为 `04b3e1b4f335f3996dc19a5d4676dfc5a1d7bb1faeceec45adefe43b96a238ac`。
- `.local/gfx-hil/door11/timing.json` 的 SHA-256 为 `2bc930c9aeffc61113031d21aabfa98687549a2e809cc1a2c0621dfeb0eca4df`。
- `.local/gfx-hil/door11/metrics.json` 的 SHA-256 为 `e597e636491f96c38c59704ae4723ab4a071f31991712dc525599669ca356a75`。
- `.local/gfx-hil/door11/samples.jsonl` 的 SHA-256 为 `59452f4df69531c62ee0ed44bc5a9d8d731eb76fad73c494f18ec7cff2a69bd7`。
- `.local/gfx-hil/door11/112.png` 的 SHA-256 为 `f154c96d3b3530bf0e10874a704ca65ef948234cf9650cccd913b6fb812829b3`。
- `.local/gfx-hil/door11/during/profile.json` 的 SHA-256 为 `6d634b58f7cc3aafaa29633b8eb0c5c5bfcc4c3b9eaf8b66185f5b91713df633`。
- `.local/gfx-hil/door11/failure.log` 的 SHA-256 为 `9b48f121bef05f4d526283b76c60d1e6e3ff7ac22c0662df473a60fce5b5b69a`。
- `.local/gfx-hil/door11/pre73.json` 的 SHA-256 为 `d3debf28f117c172c1e0ee1ba09e384b102a3a509ea3a4c56636cde2b2af1039`。

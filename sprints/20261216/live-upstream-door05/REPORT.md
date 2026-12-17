# 高优先级上游同步与并行真机验证实测报告

- 会话 `door05`，日期 `20261216`。
- 提交 `6ed852acac24ef23ee5faef3b2ab49228bedb275`。
- 会话 SHA-256 `b094b88e88a7a2a99dab2385b953d32e188d24b4f2b0934aaf9d9b621f2eed81`。
- 镜像 `.local/images/door-gpu01/door-gpu01-debug-hil.img`。
- 镜像 SHA-256 `b853a73aeb1aa858bdc67a90ad933fc408858b1456f8a26f9d9f0eb214bc122a`。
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

原神可以初始化 Adreno 650，之后因物理内存页不足被系统终止。

原神 7.2.0（1257）进程编号为 264，从启动确认后的 1.303 秒采集至 161.185 秒，共核对 18 张截图。

系统日志中进程 264 的退出原因是 `domain:jetsam(1) code:memory-vmpage-shortage(4)`。原始记录的时钟计数为 26578598402 和 26579819957。
无障碍查询时 USB 通信超时，未取得完整的帧时间窗口。通过局域网补采退出记录。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 0 次，虚拟内存操作失败 0 次。
图形内存峰值为 1256 MiB，累计拒绝分配 39 次。

构建预检核验了 96 个补丁。看门狗到期，启动后 645.589 秒确认设备自动返回 fastboot。未对游戏帧率作出结论。

## 原始证据

- `.local/images/door-gpu01/door05/pregate.json` 的 SHA-256 为 `10362a584917b11f32ac74fba51ebfa5ef18ce68554cbba3db9eb07899eac517`。
- `.local/gfx-hil/door05/result.json` 的 SHA-256 为 `ab73ac21d10766e05f908fcd25370e7bffdd597d221727f837b2651834c65053`。
- `.local/gfx-hil/door05/console.log` 的 SHA-256 为 `eeb27a3e9528f1d98e1ac220c71156dcd23b755c9e4591c8d0bddb9e3759a722`。
- `.local/gfx-hil/door05/boot.log` 的 SHA-256 为 `9e9344310bdbdd99366b391f537bf1d1a0dfdc555591cddd23fbc9360b2f262d`。
- `.local/gfx-hil/door05/timing.json` 的 SHA-256 为 `39a94bc2c5973d3e82bc9a8b47a710b09a5f0ff6e405423b4e14a638b24d7b21`。
- `.local/gfx-hil/door05/metrics.json` 的 SHA-256 为 `6f6e365a9b3878bc88a897d346680f24bb1488983b4dba51ff6569fe49513b3d`。
- `.local/gfx-hil/door05/samples.jsonl` 的 SHA-256 为 `d88fc266111b41f5e816bc69072b923609a2a040196e31f62849aa5f9ef3c441`。
- `.local/gfx-hil/door05/086.png` 的 SHA-256 为 `94e97022b1fd1aabca56977db8d54ee993a54fb72418326648399bb70f756ee3`。
- `.local/gfx-hil/door05/failure.log` 的 SHA-256 为 `f26ec06dbe09accb5109fe6746a2e908a29cfdf6483bf65f3aafaa722bd2ffc2`。
- `.local/gfx-hil/door05/during/graphics.json` 的 SHA-256 为 `672221cd5cac48c4b6483082f2bd6d10346ca8665076f5a977e4dee27e0ffed3`。
- `.local/gfx-hil/door05/follow/samples.jsonl` 的 SHA-256 为 `b081d8592a9cda707b70bd11c011024e3f317f7af7274129441db77786f6d2de`。
- `.local/gfx-hil/door05/after/graphics.json` 的 SHA-256 为 `376c0a69f99d671794bff1c2c1764adcd4832deef62d09e85839a4df1ecc402f`。

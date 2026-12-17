# 高优先级上游同步与并行真机验证实测报告

- 会话 `door08`，日期 `20261216`。
- 提交 `6ed852acac24ef23ee5faef3b2ab49228bedb275`。
- 会话 SHA-256 `31cac6ba57f2755ace084688867ef98103cdcfb514585c82555b3647b6bc9a92`。
- 镜像 `.local/images/door-profile04/door-profile04-debug-hil.img`。
- 镜像 SHA-256 `f5cba63ed6cd496aae604a944c69d2d68b6e75c6be4357df6c809942f75e3eee`。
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

原神仍然黑屏，确认存在旧版 Metal 文件读取失败及画面比例错误。

原神 7.2.0（1257）进程编号为 265，从启动确认后的 1.211 秒采集至 485.157 秒，共核对 45 张截图。

原神使用 2048 × 1536 的画布，显示面板为 2560 × 1600。铺满面板会使横向与纵向的缩放倍率之比达到 1.2。
诊断日志记录了 34 次偏移 227 处的 BadTag，涉及 Hidden/Internal-GUITexture 和 UI/Default。281.981 秒时，579 次提交均已完成，等待超时为零。图形接口报错累计 581 次。
第 185 和 425 秒的无障碍查询超时。截图和进程采样持续到测试结束。

串口记录 GPU 故障 0 次，SMMU 故障 0 次，GPU 重启 0 次，虚拟内存操作失败 0 次。
图形内存峰值为 481 MiB，累计拒绝分配 0 次。

构建预检核验了 142 个补丁。看门狗到期，启动后 646.612 秒确认设备自动返回 fastboot。未对游戏帧率作出结论。

## 原始证据

- `.local/images/door-profile04/door08/pregate.json` 的 SHA-256 为 `e82e4a753a78704a9e43458740c89e5f4248268755bed2774043e946da7bed49`。
- `.local/gfx-hil/door08/result.json` 的 SHA-256 为 `c4b1f8c1f02902c18ecc75ffe6cba66b165d2aaae899d885e7a93814378127ef`。
- `.local/gfx-hil/door08/console.log` 的 SHA-256 为 `459712cb30204bc9ff60051c8c3401ea576e92cb8f4735b8bbbb8877207ee2da`。
- `.local/gfx-hil/door08/boot.log` 的 SHA-256 为 `e74283fe780fbf8cbd136007cb31aa46e25b7ef39fbb58c4afd6534ad068e4f0`。
- `.local/gfx-hil/door08/timing.json` 的 SHA-256 为 `8be1dc10abacb420d4209f5268196eda78b2bf7e38349f255359136f3f334a71`。
- `.local/gfx-hil/door08/metrics.json` 的 SHA-256 为 `dd1d7e5e188d6461b0c2a528b25da089fac793bebd7fea102eb8582e902b964e`。
- `.local/gfx-hil/door08/samples.jsonl` 的 SHA-256 为 `803fcd0a246e535c24c558e8380ead61dd441c6f135c51f6249a269a16cd5dd9`。
- `.local/gfx-hil/door08/139.png` 的 SHA-256 为 `94e97022b1fd1aabca56977db8d54ee993a54fb72418326648399bb70f756ee3`。
- `.local/gfx-hil/door08/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door08/during/profile.json` 的 SHA-256 为 `f919f345cd7064849dd159beaabaf7590724683454f38abdd02ab9e9540372d6`。
- `.local/gfx-hil/door08/after/profile.json` 的 SHA-256 为 `449f5d4cf264f1eaea26cb7e4743f8e67e8e7a15b6594ec4e666c17ee687706c`。
- `.local/gfx-hil/door08/ax-errors.jsonl` 的 SHA-256 为 `eff63d1537cb523dee2560906a814c9d7749e52fd8e244a5de7cf5058e8a25a0`。

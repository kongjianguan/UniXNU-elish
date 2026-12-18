# 高优先级上游同步与并行真机验证实测报告

- 会话 `win73idx01`，日期 `20261218`。
- 提交 `79ee89fc5ada6e8fa0b548995869565e03bdc23f`。
- 会话 SHA-256 `6525582d068f10ef9dfbdc37e39d27a158b188c17d6bbb7c1717da00ba9cec30`。
- 镜像 `.local/images/gfx-win73-indexfast-02/gfx-win73-indexfast-02-debug-hil.img`。
- 镜像 SHA-256 `43814945feac8b300dd4e2c1d9c150daa657f287b22069b01d465f9305f13c68`。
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

`P0-UPSTREAM-GFX`：FAIL。索引紧凑路径开门 25.685 FPS，最终接收和退休计数相差 1。`P0-UPSTREAM-CORE` 未测。`.local/pregate.json` 核实 `tier_2 pre_review` 201/201 项补丁。使用 `win-hil` 临时启动 R45，未写分区。

原始场次在仓库 `.local/gfx-hil/win73idx01/`，原神 `7.3.0 (1277)` 进程 384，`075.png`、`077.png`、`079.png` 确认运动。`.local/door-window.json` 的 21 张截图均不同，首尾 `.local/083.png`、`.local/123.png`。`.local/door-frames.json` 记录 301.656033 秒，完成序列 1513 至 9260，共 7748 帧，1% Low 13.641、0.1% Low 9.829，合成 7747 次，面板 120 Hz。`.local/source.json` 绑定时钟和四份性能日志，共 23354184 字节；`.local/new-reports.json` 无新增 `.ips`。

`.local/metrics.json` 中 GPU 故障、重启和 SMMU 故障样本均为 0。`t=900` 时 `accepted=18777`，`retired=retires=18776`。队列为 `failed`，窗口仅用于诊断，不豁免计数检查。Windows `COM5` 记录 `C:\hil-runs\win73idx01\7fb35379bab14bd88eb62f5ecba3349c\usb-live.log` 和 `.local/console.log` 均为 5507405 字节，摘要一致，收到完整到期记录。`.local/win-hil.log` 及 Windows 回执确认自动归还，`elapsed_sec=960`、`fastboot_back=True`。复查唯一 `551038f4`、`elish`、`18d1:d00d`，本次暂存清理和锁释放均已核实。

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ab`，日期 `20261217`。
- 提交 `50857d14a3db137ab4bf2f903c3a2aee02d313a6`。
- 会话 SHA-256 `5f9fec9bb42ae30dc502f708517b7843c92062d4670d7acd999a573c1994e924`。
- 镜像 `.local/images/door-73route/door-73route-debug-hil.img`。
- 镜像 SHA-256 `9180fc7b43a25ac2e0845ce6eaff398df69fde8a2f06b24b7839411fbff21420`。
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

开门画面确认前出现 GPU 重启，未能进入 300 秒正式窗口。进程 356 继续运行，现场采集后已退出原神。

原神 7.3.0（1277），167 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.700 秒后核实自动返回 fastboot。

同步点 2600，串口第 4545 至 4635 行，最大间隔 1.387387 秒，帧序号 411 至 412。

同步点 9434，串口第 15193 至 15350 行，最大间隔 1.113767 秒，帧序号 3828 至 3829。

重启后诊断区间 [1373197349, 1562979276] 微秒，20.982 FPS，GPU 均值 33.484 毫秒。776 条渲染计数，转换深度状态 0 次。

两份 SpringBoard 报告均在游戏启动前生成。进程 214 与 264 在加载应用列表时出现 Objective-C 异常。桌面进程 304 稳定启动，应用登记核验通过。

恢复后诊断区间 1373197349 至 1562979276 微秒，包含第二次重启。渲染步骤中位时间在第 14 步为 0.964 毫秒，第 15 步为 3.265 毫秒。

采集 24 组完整编码计数。抽样的 7052 个批次中，索引绘制占经过时间 48.265%，结束编码占 23.758%。分配器调用占 13.782%，与前两项有重叠。

图形内存拒绝累计 0 次。GPU 重启 2 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73route/door73ab/pregate.json` 的 SHA-256 为 `555d478e354891ebc1d30da7026c57cc0b9d78a2100e5c0399b298e982b3aa1a`。
- `.local/gfx-hil/door73ab/console.log` 的 SHA-256 为 `c1bfc55d96e063cfa2b03fbdc1cf0c2d91b789c3e5f85192871a3440929bcd57`。
- `.local/gfx-hil/door73ab/boot.log` 的 SHA-256 为 `b87748dd3018152357bdd3a04de6914652363886e158c4d82ac938ffae7594c2`。
- `.local/gfx-hil/door73ab/timing.json` 的 SHA-256 为 `b020588985c3d244459557b42bff49270560ac92157ca631525175c862b82347`。
- `.local/gfx-hil/door73ab/result.json` 的 SHA-256 为 `3d295cce8da776556ad0ff8d57bdcbfba0287f57a280c6e00dee53bc668d3810`。
- `.local/gfx-hil/door73ab/metrics.json` 的 SHA-256 为 `d88f1502ae36e39972a3b282697b6d55ef80d89152a3f34a9579fdb0c341c956`。
- `.local/gfx-hil/door73ab/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ab/requests.jsonl` 的 SHA-256 为 `5f70b87ef6122cf1ccb62adf07896b555cb162f076a0f4ca75c1918c6e72a3a4`。
- `.local/gfx-hil/door73ab/door-samples.jsonl` 的 SHA-256 为 `bafdca1e915c1ffaed1e3bb477c35d9788bd0d98168d1a37ad433275fc00ebc8`。
- `.local/gfx-hil/door73ab/door-state/new-reports.json` 的 SHA-256 为 `4700f54fdb3fbfa671544da65c5dace069f7873f9711cb0551a40410344a0cff`。
- `.local/gfx-hil/door73ab/door-state/profile.json` 的 SHA-256 为 `1c44dc255fb363f7d2cd44889a520cb7f24a951a1b30ead6938ed7f7c370b7ab`。
- `.local/gfx-hil/door73ab/active/profile.json` 的 SHA-256 为 `7faf93895a7c86b59990db8a278e89fe7b0787a0a31c82a7f1a864b0056ce4b1`。
- `.local/gfx-hil/door73ab/observe-error.txt` 的 SHA-256 为 `60d1b0bbabc48109a0c92bd1becc584f9021538214ad2346426cf3f1d8d8aa97`。
- `.local/gfx-hil/door73ab/ui-match.jsonl` 的 SHA-256 为 `262093a9621ffbd9e0ab87920aa3b2dd6ff1a1b6d63dd86ea6d9497352a2b9aa`。
- `.local/gfx-hil/door73ab/diagnostic.jsonl` 的 SHA-256 为 `816864ea85dd12789de292a1919857b27fce522fca0e64d1e0b67292ced18c94`。
- `.local/gfx-hil/door73ab/home.png` 的 SHA-256 为 `e0bd1fe7cc4980beb74eaa1f135ff8f92d06356fd7992cb8b7a8e6a7865fe932`。
- `.local/gfx-hil/door73ab/086.png` 的 SHA-256 为 `d8a345e735129fb159a2a6fdf39508a9a7f640432015e936ccbc5b81805eca4d`。
- `.local/gfx-hil/door73ab/114.png` 的 SHA-256 为 `43d6c12900736314c6e7adf4d966542e7486ab817ee4e42337faac3f54be5025`。
- `.local/gfx-hil/door73ab/138.png` 的 SHA-256 为 `e8804fc04d5e8a7deeb083542ec8f804cbcdb1f3bb74c1f1a6e8e545f1fecce9`。
- `.local/gfx-hil/door73ab/door-state/SpringBoard-2026-12-17-155806.ips` 的 SHA-256 为 `a162e791b810a6ccff2d25fae2711f6a41077b66fb80d62810a09de4a43cfd68`。
- `.local/gfx-hil/door73ab/door-state/SpringBoard-2026-12-17-155812.ips` 的 SHA-256 为 `8a03fb35f14838a70b6089a16c3002f19c358afe36eebb04b4467fc3442c697a`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/home.png`
- `.local/086.png`
- `.local/114.png`
- `.local/138.png`

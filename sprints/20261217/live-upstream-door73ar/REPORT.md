# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73ar`，日期 `20261217`。
- 提交 `5c8cff792fa19313c530abfcbf033d5d41c32efb`。
- 会话 SHA-256 `f4f2d57c319108bd0b09f9671db7f7cbe0bfb09f7e58f7eaae73f3d25bd02f98`。
- 镜像 `.local/images/door-73covered/door-73covered-debug-hil.img`。
- 镜像 SHA-256 `c99da7186cc9aaa32425d55b0c86cd89fd9c1b478fed1b40e8ca30d0534302aa`。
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

原生画布极高预设，连续 300.477 秒内完成 7668 帧，平均 25.519 FPS。

原神 7.3.0（1277），197 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.913 秒后核实自动返回 fastboot。

进程 391 在串口窗口内完成 7668 帧。最后一帧到窗口结束间隔 0.002 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1680871856 至 1712871856 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。25.71 FPS，GPU 均值 30.135 毫秒。每帧 26 个渲染步骤，24 个 GMEM，2 个 Sysmem。粒子步骤中位数 6.479 毫秒。

发现新增系统报告 SpringBoard-2026-12-17-223423.ips，本场仅用于诊断。

Metal 组件热更新检查结果为 signature validity status=-66996: Authentication error。

合成每秒 25.519 次，面板 120 Hz。21 张截图中 21 张不同。最长无完成帧时间 111.362 毫秒。

1% Low 和 0.1% Low 分别为 16.320 和 10.990 FPS。帧时间 P50、P95、P99 分别为 40.416、47.107、52.435 毫秒。GPU 平均时间 30.111 毫秒，调度等待均值 13.186 毫秒。

进程 391 的 74 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 27.927、14.587 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73covered/door73ar/pregate.json` 的 SHA-256 为 `86502831ac73a0d726a5544027b1ed520246f549b06eafc89b5bb13797c90b01`。
- `.local/gfx-hil/door73ar/console.log` 的 SHA-256 为 `bd3b922e99ff5a842cdee8ae9c47e1e113bdcdafd2cd401379fb4228d9fdf021`。
- `.local/gfx-hil/door73ar/boot.log` 的 SHA-256 为 `4803b5a939cc188cc99e835c12eadd989c45323f4459d653f670f5febe26195a`。
- `.local/gfx-hil/door73ar/timing.json` 的 SHA-256 为 `7583ca3de28841ad86b7f4e5723761e47a92969f0bb6e64db62f993fabe8739d`。
- `.local/gfx-hil/door73ar/result.json` 的 SHA-256 为 `31148f119e2dcf9df5b9ec1fe7f59c41c3cadbb8c7c5a42355e6acf6a2dc51f8`。
- `.local/gfx-hil/door73ar/metrics.json` 的 SHA-256 为 `a2165c844c7a7afb8846ccfde7c046fc2c3102a8aea4895925f193a8816047f0`。
- `.local/gfx-hil/door73ar/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73ar/requests.jsonl` 的 SHA-256 为 `b6f9ff8682c38e663299b5803a044c64d21cdfa987b3c6a2e0a3c8d30544c5cd`。
- `.local/gfx-hil/door73ar/door-samples.jsonl` 的 SHA-256 为 `4ee9fb41a37271b4337652ad69fbb334e9cb7ef8919fcdd6200989b9d6460163`。
- `.local/gfx-hil/door73ar/door-state/new-reports.json` 的 SHA-256 为 `cb4df79d99f7dec278f0b987e0a5a864f8c1be6833e8c3f943d96f73b45e0e4e`。
- `.local/gfx-hil/door73ar/door-window.json` 的 SHA-256 为 `4ac6765b8656b341ee949340c72b7656ff1df2dc7a94a9404c46f96cfb168994`。
- `.local/gfx-hil/door73ar/door-state/profile.json` 的 SHA-256 为 `d0a8a2d9fa5425b377b72805335be3e7498538a3b85bdfc87a5752bc4e01f07d`。
- `.local/gfx-hil/door73ar/109.png` 的 SHA-256 为 `132daa0b76f8af056f996d7a8f4b3cd5a524bf84c67b094a916dc930694c529d`。
- `.local/gfx-hil/door73ar/111.png` 的 SHA-256 为 `0227e15255c94004d8a12ff84e879a34fef5cf22e74a04a70050d57b166addf9`。
- `.local/gfx-hil/door73ar/113.png` 的 SHA-256 为 `6190bdefc8dc5492d9c5433baf7e441d8806fb6518fe17dd008b92252bcd57b5`。
- `.local/gfx-hil/door73ar/door-state/SpringBoard-2026-12-17-223423.ips` 的 SHA-256 为 `41c18aaddf657318942e1ebb66af66f238dd762b7a595a3de06ceaf972173e4e`。
- `.local/gfx-hil/door73ar/hotupdate-status.json` 的 SHA-256 为 `04a8b89a9310e053cd75f84e032b316bec863439e5471385a417013d1b2bcbca`。
- `.local/gfx-hil/door73ar/after-door.png` 的 SHA-256 为 `84a426b4223523b12467e18fdfce70dacc2eb7bddd38ece56eec4be99dfd2b91`。
- `.local/gfx-hil/door73ar/home.png` 的 SHA-256 为 `e883b02a0ab4c6887301d500a095dafaec822dcddf5c95d0bc6ebbab1f95b348`。
- `.local/gfx-hil/door73ar/107.png` 的 SHA-256 为 `c3da53458da0464b22d55c4548597e8b31eadb269814edffb39fd19539911cd3`。
- `.local/gfx-hil/door73ar/127.png` 的 SHA-256 为 `071fdfd208800739a152b0a97f14d9583c908dce00bec7289a5a396604f43a7d`。
- `.local/gfx-hil/door73ar/147.png` 的 SHA-256 为 `15045d7e7a96090f0cd3f1c405050a3bd5960b9dcc07cccd37971db803f76aa5`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/109.png`
- `.local/111.png`
- `.local/113.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/107.png`
- `.local/127.png`
- `.local/147.png`

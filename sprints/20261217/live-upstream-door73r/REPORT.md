# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73r`，日期 `20261217`。
- 提交 `7f1bcc53e19447e2741c2ba12b1f6be45fb6e9fe`。
- 会话 SHA-256 `bd6db6388cb0658c925461ee7d6b8a992a4b7d33dab102ca69ffe49559cac450`。
- 镜像 `.local/images/door-73ledger/door-73ledger-debug-hil.img`。
- 镜像 SHA-256 `0785d8062d9aa5d6daf9a650a0a52da1b2422f0382033d9bf6b983963a1efc8a`。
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

原生画布极高预设，连续 300.345 秒内完成 3773 帧，平均 12.562 FPS。

原神 7.3.0（1277），152 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.755 秒后核实自动返回 fastboot。

进程 355 在串口窗口内完成 3773 帧。最后一帧到窗口结束间隔 89.825 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 579467984 至 611467984 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.994 FPS，GPU 均值 46.856 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.526 毫秒。

停帧后 15 次主线程采样均处于 semaphore_wait_trap，提交 5213，完成 5209，失败 0。尚未定位等待信号的来源。

进程 413 在串口窗口内完成 2019 帧。最后一帧到窗口结束间隔 0.021 秒。图形内存拒绝计数从 0 变到 0。

诊断片段 1029597953 至 1061597953 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.712 FPS，GPU 均值 47.746 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.091 毫秒。

合成每秒 12.562 次，面板 120 Hz。21 张截图中 16 张不同。最长无完成帧时间 89824.883 毫秒。

1% Low 和 0.1% Low 分别为 12.507 和 9.660 FPS。帧时间 P50、P95、P99 分别为 58.407、65.307、70.577 毫秒。GPU 平均时间 46.606 毫秒，调度等待均值 18.983 毫秒。

进程 355 的 68 次队列快照中，最多 4 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 30.322、20.178 毫秒。

进程 413 的 49 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 30.737、20.907 毫秒。

图形内存拒绝累计 0 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73ledger/door73r/pregate.json` 的 SHA-256 为 `aea0f45e1faf249def0d9d76202af5e15f4b56e33ddcc82fc72262a8f3d663c5`。
- `.local/gfx-hil/door73r/console.log` 的 SHA-256 为 `40fd3994751900810e762868cbb6a391e92d809194c88edc0c49347d8b1a7c15`。
- `.local/gfx-hil/door73r/boot.log` 的 SHA-256 为 `e65c297ffdb7f5ef8c7348022aec340953c1fc08e1654b8dd58dcf437ba0425f`。
- `.local/gfx-hil/door73r/timing.json` 的 SHA-256 为 `eed58152cb09a8c7f321daf49ee540f56746256ae27099934739ff976b1bbe52`。
- `.local/gfx-hil/door73r/result.json` 的 SHA-256 为 `8a29d011447623f349727b97e116de537295051e745b5e5e81dbe0f8a3279641`。
- `.local/gfx-hil/door73r/metrics.json` 的 SHA-256 为 `482985a72d1d19f125170a100d184c74a2500e671b62e254d1befc2448653fca`。
- `.local/gfx-hil/door73r/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73r/requests.jsonl` 的 SHA-256 为 `96b4e742f2c7019df06c86e46baf88240c91f1862e4d8cad1fdcda8bc7880efb`。
- `.local/gfx-hil/door73r/door-samples.jsonl` 的 SHA-256 为 `db70a82e8c901e7465a01ab116f692e25ca45b69ddc064d02b7a5051b2f26c99`。
- `.local/gfx-hil/door73r/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73r/repeat4-window.json` 的 SHA-256 为 `c48f8985985dade690a511c432d8493984fe3ce2b42cf8519361eb791294d33a`。
- `.local/gfx-hil/door73r/door-window.json` 的 SHA-256 为 `4195b5fce2428c4c10e38081b41a8fc7cc7541acce8a8def2970304a1cbc439b`。
- `.local/gfx-hil/door73r/door-state/profile.json` 的 SHA-256 为 `01322eaf4e744356a3da88b05f4dd3bb38064a9d8cf80830f304cce87601d626`。
- `.local/gfx-hil/door73r/111.png` 的 SHA-256 为 `7670ca2d946e3233b107fcc4686db1b8a35da5022105f78370f28e94d02f7a6c`。
- `.local/gfx-hil/door73r/113.png` 的 SHA-256 为 `987733ff07924ab9899f9e1e99136cfc99cdbf8ee995a0e7ef28ed030da73b4a`。
- `.local/gfx-hil/door73r/repeat4/profile.json` 的 SHA-256 为 `5df48c2e9555bcbaddb7a9fb758b0e8811d3cdd0692f1ee7067475c148f7be87`。
- `.local/gfx-hil/door73r/748.png` 的 SHA-256 为 `744eeb2705733827a587b4da3d503cbf55fd9b900c421337e140162390a5dc36`。
- `.local/gfx-hil/door73r/750.png` 的 SHA-256 为 `f7d3404bcc211c652f221490653fab767a43e300adf3baec9b91a50b81b8e8d7`。
- `.local/gfx-hil/door73r/752.png` 的 SHA-256 为 `c3a5aebf1c9cf9c7156fcc48d36375ca0f8589db95226707dfb3ca800c52af95`。
- `.local/gfx-hil/door73r/754.png` 的 SHA-256 为 `e925cd967c24c4bf719f2e243c10e8a328b7b2663a24eb59ba1f5f9c66e37bf1`。
- `.local/gfx-hil/door73r/756.png` 的 SHA-256 为 `e8fc2be824ac2c9917ffffb66b6d912daa7f6147a003ae2f2192baa940372fe4`。
- `.local/gfx-hil/door73r/after-door.png` 的 SHA-256 为 `5cf9c05496bd713f515ce8769d5cfad436ee81e40f0185c89c3fdac2539564ae`。
- `.local/gfx-hil/door73r/home.png` 的 SHA-256 为 `aeec9531849b9488b8c6f5cfc43b33d0a06299c293273fad74889d1cbcc9cf91`。
- `.local/gfx-hil/door73r/109.png` 的 SHA-256 为 `e7fb985599a4f2d45cee2eff669f8d5648fe62798fd19cc3f0451a6d2476f9fb`。
- `.local/gfx-hil/door73r/129.png` 的 SHA-256 为 `44212b5300eecfa323b8f794dbee7756d1283e8784d8729cf9b53b925677a183`。
- `.local/gfx-hil/door73r/149.png` 的 SHA-256 为 `5cf9c05496bd713f515ce8769d5cfad436ee81e40f0185c89c3fdac2539564ae`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/111.png`
- `.local/113.png`
- `.local/748.png`
- `.local/750.png`
- `.local/752.png`
- `.local/754.png`
- `.local/756.png`
- `.local/after-door.png`
- `.local/home.png`
- `.local/109.png`
- `.local/129.png`
- `.local/149.png`

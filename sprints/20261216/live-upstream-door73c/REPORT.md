# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73c`，日期 `20261216`。
- 提交 `f6c0d700533d48d21804cb01604a7f0b1066dce4`。
- 会话 SHA-256 `73b4bc9bb769a4943a66ec754375f8444994ffde5d8ce2b64dc49a17b13adfe4`。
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

锁屏和桌面完成绘制后，原神使用原生画布，开门背景仍然全黑。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.639 秒后验证设备自动返回 fastboot。

桌面进程 321 稳定后仍有启动标志。实际出现 052.png 所示锁屏，解锁后确认 062.png 所示桌面。先后启动的三个原神进程都使用了 2560 × 1600 画布。

095.png 中菜单可见，大门与天空缺失。选择极高后，游戏切换到 30 帧并提示部分设置需要重启游戏。随后只修改帧率至 60 帧，预设变成自定义。重新启动游戏后，进程 588 仍显示黑色背景。进程 711 记录的 TU_DEBUG 为空，未应用 noubwc，未作为独立压缩模式测试。

三次启动在同一个看门狗周期内。第一次复现后主动结束游戏以应用设置，正式开门计时始终没有启动。菜单可见期间的命令完成速率只用于诊断。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

诊断脚本为 `sprints/20261216/r45-watchdog-900/frames.py`。125.png 至 163.png 之间包含 96 秒完整合成计数，游戏和合成器均为 1713 次，平均每秒完成 17.844 次，GPU 平均耗时 49.209 毫秒，20 张截图完全相同。游戏重启后，native/010.png 至 native/017.png 之间 33 秒内两者均为 559 次，平均每秒 16.939 次，GPU 平均耗时 49.985 毫秒，8 张截图完全相同。以上记录无法证明实际动画帧率。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73own/door73c/pregate.json` 的 SHA-256 为 `586e4c131138da0b0715676c45bf069761fc4ce026f47ace05cc4ecce59a45ce`。
- `.local/gfx-hil/door73c/console.log` 的 SHA-256 为 `bb272d20b239957ce0532aa56675ba854073806b53478fea59a62c932af1ae14`。
- `.local/gfx-hil/door73c/boot.log` 的 SHA-256 为 `8c3506f2c606e993c058fbb4e4be09c6e00930c021dc472610bf1e2803d93659`。
- `.local/gfx-hil/door73c/result.json` 的 SHA-256 为 `bf7bfa01949c79a51a2ec944293da2d8afbc538901760c6f196b4d68048e31e5`。
- `.local/gfx-hil/door73c/metrics.json` 的 SHA-256 为 `c52ff7aefdacaa43e268c6347481710bbbf906ba6cfa1f23571ba3802ded4aab`。
- `.local/gfx-hil/door73c/timing.json` 的 SHA-256 为 `9ec3ae2b0eecaacb2b46dedee0d9eab8e784428544790974a6f9bae52db76f36`。
- `.local/gfx-hil/door73c/requests.jsonl` 的 SHA-256 为 `bebd774711f1f30462617e359d15ebcb56f6493968b2ad02c6b04f02c1c7a291`。
- `.local/gfx-hil/door73c/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73c/door-samples.jsonl` 的 SHA-256 为 `5c3ab0119a4cee4d29317c41e8d685b6f809861b4a6a1065d484bed326d0bfef`。
- `.local/gfx-hil/door73c/door-state/profile.json` 的 SHA-256 为 `2eb7d9b39db6869d837fa590e9229d261aeac5cf1d556fc2c4cae11dd1362e9e`。
- `.local/gfx-hil/door73c/door-state/new-reports.json` 的 SHA-256 为 `a705d16254ca20991bcb3d9430fa1e15d31b9fef535f56c3ab5a7f1c46004a13`。
- `.local/gfx-hil/door73c/lock-ready.json` 的 SHA-256 为 `7df3d9d794f6124ab466c808e71d0885279adad61aaad6a6eda494712493e062`。
- `.local/gfx-hil/door73c/desktop-ready.json` 的 SHA-256 为 `c07819ba00db757776c9ad885a61dc6c3752dff92eb238656bd2ae3ee4d33943`。
- `.local/gfx-hil/door73c/042.png` 的 SHA-256 为 `1b31e21e587f38ba216c829d4d1f3be8b9daa4cf15bfda521291926e4245a02e`。
- `.local/gfx-hil/door73c/052.png` 的 SHA-256 为 `f56eb193bc536a5fc92238afc25847bf5b96b10fa5797dd3eff289f69dfc87cc`。
- `.local/gfx-hil/door73c/062.png` 的 SHA-256 为 `b52c5ca56d30a0dc0cc64acc52d4df98908a601f48dbd97656ada0b54fb43dae`。
- `.local/gfx-hil/door73c/095.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73c/099.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73c/159.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。
- `.local/gfx-hil/door73c/native/010.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73c/native/016.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73c/native/samples.jsonl` 的 SHA-256 为 `8c9f334f5fe31383512e7e7721921de201b831ada397c004a90571d47175b7dd`。
- `.local/gfx-hil/door73c/noubwc/025.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73c/noubwc/samples.jsonl` 的 SHA-256 为 `d8acd16c0bc2d251ce8d5b3e9f16dd7a6f9ee7656381cd79a19518afa3ad3fc2`。
- `.local/gfx-hil/door73c/finish/native.json` 的 SHA-256 为 `57661646d1fa41135bf25a13e9b281986877357dbc789c99abf51f244d47ba84`。
- `.local/gfx-hil/door73c/finish/noubwc.json` 的 SHA-256 为 `8faa0f90c7c1fd53a38da4fe258132be3266430b0c4bd95ef78a1d3e1197ffb5`。
- `.local/gfx-hil/door73c/settings/captures.jsonl` 的 SHA-256 为 `518a631a0213d0493713211ff883b6e3fc0cfcce44d1124c23b2b1485b79d549`。
- `.local/gfx-hil/door73c/settings/516880008239208.png` 的 SHA-256 为 `a25deb84b490770850383ae577fc229644d54cabd2677b7634c2565e8d162019`。
- `.local/gfx-hil/door73c/settings/516890261514541.png` 的 SHA-256 为 `a887b7d917e32692db297acabd774df815a051e37f625c3de00841dedd8468bb`。
- `.local/gfx-hil/door73c/settings/516902004684083.png` 的 SHA-256 为 `9e6b6580ffa9c5f2fb73eb4a6a5ef843c2537016ba729796cba559a84daa9d00`。
- `.local/gfx-hil/door73c/settings/516909209690250.png` 的 SHA-256 为 `1646c8eed0977ce3c7b699316887f1304c235ea9968f689e1a598ce0c6c32be5`。
- `.local/gfx-hil/door73c/settings/516915182574625.png` 的 SHA-256 为 `3fda98c9950e0bf516e632617c1899996a0b653f8fcf7fee36b380e6f61e367c`。
- `.local/gfx-hil/door73c/settings/516929189003416.png` 的 SHA-256 为 `43aacf9b385da5f9225c387a10f5b61bf23c3824b83a08aaa5ced6d93a12bd0e`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/042.png`
- `.local/052.png`
- `.local/062.png`
- `.local/095.png`
- `.local/099.png`
- `.local/159.png`

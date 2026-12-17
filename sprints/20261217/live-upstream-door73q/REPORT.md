# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73q`，日期 `20261217`。
- 提交 `39f5dddb16ff6dc398f465e46219333373104913`。
- 会话 SHA-256 `50e35da832b9de82ad3b7cbdabaab862b64780fee4c63aeee6207ee02336fe6e`。
- 镜像 `.local/images/door-73tiled/door-73tiled-debug-hil.img`。
- 镜像 SHA-256 `9885c9fb235a54a5a70da1a79a2207aa788c1736a9bcbffe182b4629938754a5`。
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

进程 358 冷启动后出现黑屏和局部画面，未进入正式计时。热启动仅作诊断。

原神 7.3.0（1277），152 项补丁通过启动检查。使用 R45 的 900 秒看门狗，启动完成 946.957 秒后核实自动返回 fastboot。

进程 544 在串口窗口内完成 2102 帧。最后一帧到窗口结束间隔 0.055 秒。图形内存拒绝计数从 215 变到 215。

诊断片段 902020939 至 934020939 微秒，画布 2560x1600，粒子目标 819x512，4 倍采样。17.839 FPS，GPU 均值 48.057 毫秒。每帧 26 个渲染步骤，25 个 GMEM，1 个 Sysmem。粒子步骤中位数 17.404 毫秒。

启动期间 Metal 报告 9 条设备内存不足记录，开门图像没有通过匹配。采集日志后主动终止原神，观察程序据此记录进程退出。

进程 544 的 48 次队列快照中，最多 2 次已提交尚未完成，编码线程与游戏图形线程按区间内实际完成帧数折算的 CPU 时间中位数为 28.959、19.366 毫秒。

图形内存拒绝累计 215 次。GPU 重启 0 次，GPU 故障 0 次，SMMU 故障采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有满足原生画布、极高画质连续 300 秒稳定 60 FPS。

## 原始证据

- `.local/images/door-73tiled/door73q/pregate.json` 的 SHA-256 为 `2d2108e008ff380cfdd6324e34e9f10f8e3ffcc27042fdd0bb1d5cea16711f4a`。
- `.local/gfx-hil/door73q/console.log` 的 SHA-256 为 `4afde6c2025cc4e7760beafed1f6b73aca83a3a3caa6af423873b73eaf556e68`。
- `.local/gfx-hil/door73q/boot.log` 的 SHA-256 为 `1416369d7ea18e8d47e3ec13aaa29301f64e7f52ac85e88548bacff5e79bfdb1`。
- `.local/gfx-hil/door73q/timing.json` 的 SHA-256 为 `79dc12ac2c5c3f07fc7d6d1b4b31ecc86c8909b4bf917633acb7f6cd7310a77b`。
- `.local/gfx-hil/door73q/result.json` 的 SHA-256 为 `bdfe5d94d48fedc44178c47f52e91b7053f263e604047b19c41ce77c82ec5f7c`。
- `.local/gfx-hil/door73q/metrics.json` 的 SHA-256 为 `934c40918f1c119b2b999240b686eded59e675b895b2b0983465cbfaee072bfd`。
- `.local/gfx-hil/door73q/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73q/requests.jsonl` 的 SHA-256 为 `f9c941ec7c29c1ba37aa40ae740fe090cd6bc242a4f5071fb4b7aa5f5562e822`。
- `.local/gfx-hil/door73q/door-samples.jsonl` 的 SHA-256 为 `16c4d603da7fe4273c0169551615a021074525d2084795d76f7c97bcdb87c38b`。
- `.local/gfx-hil/door73q/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73q/repeat4-window.json` 的 SHA-256 为 `dc3b81d036118f4a9e769cd55475d070cdf76e9f6ff41954d3eacb96dee2cabf`。
- `.local/gfx-hil/door73q/repeat4/profile.json` 的 SHA-256 为 `4dd9934c6d6436b2463455bce93fd5e52e6069e9e6fa56562e85327cc98f91df`。
- `.local/gfx-hil/door73q/751.png` 的 SHA-256 为 `1707f7bfe00d0709e8e58cdaa3d720ed28df5650d3ee7b0fad721bc33d029f6f`。
- `.local/gfx-hil/door73q/753.png` 的 SHA-256 为 `d795506ba61330b17f782f83c9f6dbc43ce71c5e25d31ae2f0d0145daa756363`。
- `.local/gfx-hil/door73q/755.png` 的 SHA-256 为 `3e478761765d3b148b955d41716e9364bd205d9162a12df9b951aeade351b98d`。
- `.local/gfx-hil/door73q/757.png` 的 SHA-256 为 `49acc061bcc55944fa3bdfd1b06b9afb305d79ec734b6b328e8df7cbe2a92896`。
- `.local/gfx-hil/door73q/759.png` 的 SHA-256 为 `fbc387b90355a820e0b505d8c58275f3510375fe4419afdf1b3f21bdc6b0f417`。
- `.local/gfx-hil/door73q/761.png` 的 SHA-256 为 `b46b9521f363f69277bd8aca8640079152ec1289070cdc4e7bb67bfe33f5fc3a`。
- `.local/gfx-hil/door73q/door-state/profile.json` 的 SHA-256 为 `911628ff4d39665929088d1000496848505060f10af84d1a33b36423533c59b2`。
- `.local/gfx-hil/door73q/observe-error.txt` 的 SHA-256 为 `e5cc80711f774162fda82602c077263ad78eeea91d2769cd69e1296af27d659a`。
- `.local/gfx-hil/door73q/ui-match.jsonl` 的 SHA-256 为 `1f9f1b915b5063aed3a24e6367823137cfec83023fdcf9782181c014052bf360`。
- `.local/gfx-hil/door73q/707.png` 的 SHA-256 为 `384bcfbc2588b06ab8ae7edc575ecdec3728776149240cc5c54ea01acd6b8049`。
- `.local/gfx-hil/door73q/094.png` 的 SHA-256 为 `03e448e6479a2d5fbb8e6d96c0094aaedf5594460679567e32f555cd4063ac47`。
- `.local/gfx-hil/door73q/100.png` 的 SHA-256 为 `c9fb5a00cde0e7033fcc39a7e967a0b4aaea457f1df7943d5b3828b403fda1d0`。
- `.local/gfx-hil/door73q/106.png` 的 SHA-256 为 `4b9847ef09b212e1513df4d5c1050f24b3d384610414029564babd1de36066b2`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/751.png`
- `.local/753.png`
- `.local/755.png`
- `.local/757.png`
- `.local/759.png`
- `.local/761.png`
- `.local/707.png`
- `.local/094.png`
- `.local/100.png`
- `.local/106.png`

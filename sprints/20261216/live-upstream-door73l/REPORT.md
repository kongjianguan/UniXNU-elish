# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73l`，日期 `20261216`。
- 提交 `f99652df190d41f703367b00b69110b20fe24982`。
- 会话 SHA-256 `054adb38abe93f4eb139ee7c57fdd2f797ab2b075eb4a12aa260a2f93bb395c2`。
- 镜像 `.local/images/door-73hdr/door-73hdr-debug-hil.img`。
- 镜像 SHA-256 `c0253654d94efd79e5abc612fb964a79381e1042a2808788b0e4f023da2004fd`。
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

极高画质开门动画连续 300 秒保持显示，应用完成帧率未达 60 FPS。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.672 秒后验证设备自动返回 fastboot。

锁屏、桌面和开门画面分别确认。进程 364 持续运行，观测时长 300.364 秒。串口窗口 300.450476 秒内完成 5020 帧，应用 16.708 FPS，系统合成每秒 16.708 次，面板 120 Hz。21 张截图均有变化。现场日志确认 819 × 512 粒子纹理使用 4 倍多重采样，最终画布 2560 × 1600。

1% Low 为 11.423 FPS，0.1% Low 为 8.65 FPS。帧间隔 P50、P95、P99 和最大值分别为 63.233、70.361、79.566 和 131.515 毫秒。超过 100 毫秒的间隔有 5 次。平均 GPU 时间 51.908 毫秒，调度时间 6.654 毫秒。

Turnip 最近一次复制统计为 `detail rows toImage=38475/1/1 toBuffer=44265/1/1 longest=1 pitch=4 size=1x1 fmt=37`。两个方向分别按总次数、逐行复制次数、拆分后的总行数记录。复核命令为 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73l`。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73hdr/door73l/pregate.json` 的 SHA-256 为 `6fd5192685ccb3d74af1da6ebd4be7155ec4f87ac2cf7364cdff4cc4f22dba5a`。
- `.local/gfx-hil/door73l/console.log` 的 SHA-256 为 `4ddda5d8703c6c95a26676330eeeac05f78288e96ed09e5a1df6c23248bbaf6c`。
- `.local/gfx-hil/door73l/boot.log` 的 SHA-256 为 `a4701b4faa96c554c41f0949b6968da1a7631aa3efb6e3d404b257b31718ecfc`。
- `.local/gfx-hil/door73l/result.json` 的 SHA-256 为 `19b9be98b737e18fd2373b7f4f1334483884c54b1a697a33fa92576ad49182bf`。
- `.local/gfx-hil/door73l/metrics.json` 的 SHA-256 为 `d19c2d754a9950c62be63697a81dcfbbce630ab040ecda57a946352c58a6ba71`。
- `.local/gfx-hil/door73l/timing.json` 的 SHA-256 为 `d46e6bfbe6c1a9b966c87f896cd22c76bcf3788767c6eb03db301114b8fe0d1f`。
- `.local/gfx-hil/door73l/requests.jsonl` 的 SHA-256 为 `d04700be3eda306ae8702994782584cbdbafc2c76655a3b037663aece6af2510`。
- `.local/gfx-hil/door73l/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73l/door-samples.jsonl` 的 SHA-256 为 `1b29caa825887ea12fea753d5a70c76c0f8ad84ca687659cd7b4ac79aa0a47ca`。
- `.local/gfx-hil/door73l/door-state/profile.json` 的 SHA-256 为 `e8c0708e2924ea13e1bcfdc5e012e364ba5bc9b8dac074e32e392acc29daea31`。
- `.local/gfx-hil/door73l/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73l/lock-ready.json` 的 SHA-256 为 `556a728b720a96c8f15a7ed64df5f59f5f850bc6dc7b0a6d831016cb06e2f570`。
- `.local/gfx-hil/door73l/desktop-ready.json` 的 SHA-256 为 `798d1173c5c4e865c55d2ba5e4dae93dfd6f2a81898a67638c1bdc69ffa3f9ea`。
- `.local/gfx-hil/door73l/door-ready.json` 的 SHA-256 为 `e87ea10c847ad96326fdf618f649e27f805285a827b92c9593bcf3cd76c45bba`。
- `.local/gfx-hil/door73l/ui-match.jsonl` 的 SHA-256 为 `9e5c53ba4b88fd4135a71da46ecae8a3490dc27245b491143a854b1f6ee031ca`。
- `.local/gfx-hil/door73l/door-window.json` 的 SHA-256 为 `c919179e143e52b0f42d4cd85f49ec27aaf9127e890e5f55882f4cd3701b17bd`。
- `.local/gfx-hil/door73l/after-door.png` 的 SHA-256 为 `8d3a35a7121e748ab93feb5153ce42c79112ac62439f2bca36287bbbe103e2f0`。
- `.local/gfx-hil/door73l/home.png` 的 SHA-256 为 `7244b8933dd9c1f9c15d805aaf0871b2be62fe92b5f7f3c5aeea04a66093400e`。
- `.local/gfx-hil/door73l/052.png` 的 SHA-256 为 `863ec74e97067a8efdeb1051dc7322a3db6420bd4cf410004750b8b66c8bcb15`。
- `.local/gfx-hil/door73l/058.png` 的 SHA-256 为 `2fe0b6d0420f74e3ab68aeacffac63ff894fb3721a9478f127b96230bdc34259`。
- `.local/gfx-hil/door73l/093.png` 的 SHA-256 为 `6b6170ea738a2faf9501c26d0d60aa1d03c5ea961bcbbbfbebd7c50de95186c5`。
- `.local/gfx-hil/door73l/097.png` 的 SHA-256 为 `5a6ce4951a467a30f35bebcd8a1853448b4ff66b2985c11b64115d26a3191119`。
- `.local/gfx-hil/door73l/099.png` 的 SHA-256 为 `ede5c7ed4df93e15f0d581084ff50fbe3a75702ec061d7895f2ddf219695fdce`。
- `.local/gfx-hil/door73l/101.png` 的 SHA-256 为 `8a6f51298d19b0e6478b2f1b4a432712654263f3bb350a37786d2a75b92fa245`。
- `.local/gfx-hil/door73l/103.png` 的 SHA-256 为 `2b872974b3fcf63be050488212b91399729fb6ec8690c2b4307c21716e12dd96`。
- `.local/gfx-hil/door73l/105.png` 的 SHA-256 为 `e766edc7800052047b7a5c81ad656e1f27ae89ae1c43133635ae362668e7a535`。
- `.local/gfx-hil/door73l/107.png` 的 SHA-256 为 `90c828f1e5a8ee591a29b4279ea14321d13a98d5b8cb9fbb678a1756ecba1aa7`。
- `.local/gfx-hil/door73l/109.png` 的 SHA-256 为 `74a49e21b1b3249b6ae5951f01d1f62449e25ba6b537948e4fc6db2a723d3c3e`。
- `.local/gfx-hil/door73l/111.png` 的 SHA-256 为 `1af2f9a9c47c1a08d298e6a7f83c0976684f236eaad3550c24edc7b6c2eb2bb0`。
- `.local/gfx-hil/door73l/113.png` 的 SHA-256 为 `1dcc2ea827d1c18e79af7b0eb22dc4f49d04f220100a9de4f7ce16880aab34f9`。
- `.local/gfx-hil/door73l/115.png` 的 SHA-256 为 `6a8eb6cc7b853a792436bcc814080e662e4e12df8024b7a707d9b1d1ff757082`。
- `.local/gfx-hil/door73l/117.png` 的 SHA-256 为 `244c849cc6fad119fe744748d83b668a0883a4394da01cd52778197f9c7e047b`。
- `.local/gfx-hil/door73l/119.png` 的 SHA-256 为 `e4becad9e11790f1d808e1a770aa544d77206af0cc1715413603f39223f69200`。
- `.local/gfx-hil/door73l/121.png` 的 SHA-256 为 `28849c9b973b09ba5f4b5e0ef863dca86329c4be167f50d4eb212aa21c721618`。
- `.local/gfx-hil/door73l/123.png` 的 SHA-256 为 `47ec57fc592f53f56cbaf8561f602c704adef18a6ae760dd1261057035dc2e71`。
- `.local/gfx-hil/door73l/125.png` 的 SHA-256 为 `b360dce1fe1457e812b8dc7b9d65bb285181013a3a4771684e8adc6c632514ed`。
- `.local/gfx-hil/door73l/127.png` 的 SHA-256 为 `f246e0928150c25d3a2088dc6d5d03dea78e9101d0b9ebf5cfd247b5e428966e`。
- `.local/gfx-hil/door73l/129.png` 的 SHA-256 为 `e208d14d499954b39805a20e3b5bfd2fe88c6a18858fa421809dff9e1bb22381`。
- `.local/gfx-hil/door73l/131.png` 的 SHA-256 为 `d687374a71d94d32b1ae41520f519e6c6e95805b941a5377bedd32415f54994b`。
- `.local/gfx-hil/door73l/133.png` 的 SHA-256 为 `bd3241fe9b3fb96856fd0359e0855017bccfe3a2d958128d61d5323b553c745d`。
- `.local/gfx-hil/door73l/135.png` 的 SHA-256 为 `102795b328e7efa3fda90951993e76c391c8a4d2aaec9513dfa99c312d125f3d`。
- `.local/gfx-hil/door73l/137.png` 的 SHA-256 为 `e976fa7da1303295c2988089405991be9403fc0315b7274980aa8d97c389a3d8`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/after-door.png`
- `.local/home.png`
- `.local/052.png`
- `.local/058.png`
- `.local/093.png`
- `.local/097.png`
- `.local/099.png`
- `.local/101.png`
- `.local/103.png`
- `.local/105.png`
- `.local/107.png`
- `.local/109.png`
- `.local/111.png`
- `.local/113.png`
- `.local/115.png`
- `.local/117.png`
- `.local/119.png`
- `.local/121.png`
- `.local/123.png`
- `.local/125.png`
- `.local/127.png`
- `.local/129.png`
- `.local/131.png`
- `.local/133.png`
- `.local/135.png`
- `.local/137.png`

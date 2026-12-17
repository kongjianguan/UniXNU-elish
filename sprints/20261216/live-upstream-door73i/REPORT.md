# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73i`，日期 `20261216`。
- 提交 `cd8554450f6c77e8df10dd48aa1a7c50222fa5d6`。
- 会话 SHA-256 `b7e306f013b7d10585be54a282b1294bd81c4879369ba094951ab91e2952de34`。
- 镜像 `.local/images/door-73msaa/door-73msaa-debug-hil.img`。
- 镜像 SHA-256 `ce1e78519b17358bf747d4c3e459a33706f48db033212de7a33324800d32cc59`。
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

恢复原神请求的 4 倍多重采样后，极高画质的夜空、粒子、道路和大门恢复显示。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 926.105 秒后验证设备自动返回 fastboot。

对照 door73h 的第 13 步第 14 次绘制，原神包内的半分辨率粒子合成使用 texture2d_ms 读取纹理。原先 Metal 前端把纹理和管线的样本数量降到 1。保留游戏请求后，真机第 9 步的 819 × 512 RGBA16Float 颜色、深度与模板均使用 4 个样本。单帧诊断重放与读回已移除。

画面确认超过时限，未开启正式观测。采集完毕后发现热降频等级为 7，在看门狗到期前关闭了原神。

使用 `frames.py door73i --between 091.png 181.png` 复核，覆盖 240 秒，记录 3530 次完成，每秒 14.708 次，平均 GPU 用时 59.234 毫秒，46 张不同的画面。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73msaa/door73i/pregate.json` 的 SHA-256 为 `b7f12c0c9fc5e64b578d3f309951003002c92279e438c3d1324a9b61052351dd`。
- `.local/gfx-hil/door73i/console.log` 的 SHA-256 为 `81b1ea6b07a9dcc580395b222926ec8a87204bdd45e579c72ab16ab118f092fa`。
- `.local/gfx-hil/door73i/boot.log` 的 SHA-256 为 `631365de68f0346e2150362958c557a8ca10bd9007cc3981430e68a98bb54a04`。
- `.local/gfx-hil/door73i/result.json` 的 SHA-256 为 `0eba2676cc41011aa5e8f61b557b4c1555fa0770a94c45fbc44da53b3becbdfd`。
- `.local/gfx-hil/door73i/metrics.json` 的 SHA-256 为 `62407cb333f834110b8d856bae346aa18dff2578eea0f154225a94312c8e4c3b`。
- `.local/gfx-hil/door73i/timing.json` 的 SHA-256 为 `3e998bd82a7018f3a8436d9a507459d2bbe23b5197c25e0afdf3e9fbf15ea6c2`。
- `.local/gfx-hil/door73i/requests.jsonl` 的 SHA-256 为 `a27e33d997d30c5af8af67d0038f6ba8d677c9e6e8bac3fd1a9c54ab216a9d8d`。
- `.local/gfx-hil/door73i/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73i/door-samples.jsonl` 的 SHA-256 为 `66d9c28fe3df8fdea39eef778e070bbca378a30be7576c37b0d92f21c1d41257`。
- `.local/gfx-hil/door73i/door-state/profile.json` 的 SHA-256 为 `440f129590b6a345da91e920ff17a5aac8b40425db69d5dfd6c494139e0e6a28`。
- `.local/gfx-hil/door73i/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73i/lock-ready.json` 的 SHA-256 为 `af05177c7f2006dcc41016bfb6dd8b32333225779772996b8297f2165516b6be`。
- `.local/gfx-hil/door73i/desktop-ready.json` 的 SHA-256 为 `1b708faa43c29c04221c4f90fa461030a770ab23dd38d43de162fb0ae64792e3`。
- `.local/gfx-hil/door73i/052.png` 的 SHA-256 为 `2ead1d72a0fc71baaebac570dd2d486af32020496754300493c278cdd8e92353`。
- `.local/gfx-hil/door73i/058.png` 的 SHA-256 为 `6c4271d18bb60dd288029ec1c4c721f4d1d321cf0bbea5c5af4a5934ffbcd59b`。
- `.local/gfx-hil/door73i/081.png` 的 SHA-256 为 `468eb4f83ba3954255adc9edb872c8753a146f3a3ca3d426d6aa0e508fac57e3`。
- `.local/gfx-hil/door73i/091.png` 的 SHA-256 为 `504b7f27fe6b94fc3a6634a4ce234f0c2a9549b5faa0e3f890991d16fc9127db`。
- `.local/gfx-hil/door73i/093.png` 的 SHA-256 为 `9785bfe8167bddbe1635046ac3aaa7cef65ca9eb7f402ceab2d3056b9676c572`。
- `.local/gfx-hil/door73i/117.png` 的 SHA-256 为 `0a67949ed77b6594dffad634de75fcbd335e362545b1a9110820791a1b88f63a`。
- `.local/gfx-hil/door73i/181.png` 的 SHA-256 为 `80e413fed33c45bf2601ecb2bd3595da2a7da0195aec2051236536d71c577ffd`。
- `.local/gfx-hil/door73i/207.png` 的 SHA-256 为 `a5d52b69f68fe1a81d1c2534ec63854bd136f7a935845df592824bf2c9947e3f`。
- `.local/gfx-hil/door73i/home.png` 的 SHA-256 为 `684534fe04b3a841040225e9474afa4cec2e8091a5e6c18eee4eeaf5eddcad16`。
- `.local/gfx-hil/door73i/diagnostic.jsonl` 的 SHA-256 为 `dc07d34ed3dd5230a8a580dceb903deb34fd3bf29577f09a1ce938cb916009ca`。
- `.local/gfx-hil/door73i/msaa/profile.json` 的 SHA-256 为 `0bc7f7063bc9ebba3d13ec733d755049bcad2924c33a6946e2122f956ceb6080`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/052.png`
- `.local/058.png`
- `.local/081.png`
- `.local/091.png`
- `.local/093.png`
- `.local/117.png`
- `.local/181.png`
- `.local/207.png`
- `.local/home.png`

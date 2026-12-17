# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73a`，日期 `20261216`。
- 提交 `8c9eda83861df2b8309ee0fce9fea6d3b770561a`。
- 会话 SHA-256 `35394ce75425e9f96241037fa0c88a0f54e4dcbf5f25ddded6002dff2f810fd2`。
- 镜像 `.local/images/door-73r45/door-73r45-debug-hil.img`。
- 镜像 SHA-256 `96b96eebd0a7643de9892143e8b154bc309bd4303dc16ef3d8b95ba9e2e43766`。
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

开门动画出现后，三维背景变黑，菜单仍然可见。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.680 秒后验证设备自动返回 fastboot。

SpringBoard 在加载应用列表时退出。刷新当前用户的系统应用索引后，两份清单均为 189 项，内容一致。锁屏和桌面分别见 062.png、065.png。游戏进程 464 使用 2560 × 1600 画布。

119.png 和 122.png 可见大门，125.png 背景变黑。串口在第 402 秒和第 504 秒采样时分别记录了两次 GPU 重启。第二次重启后出现首条图形内存归属拒绝，游戏已占用 499 MiB，请求增加 16 MiB，超过 512 MiB 基础限额。Metal 记录了 OutOfMemory(Device) 和 EncoderAbandoned。重启的起因仍未确认。

134.png 显示极高画质和 30 帧，137.png 显示自定义和 60 帧。背景在改动前已经变黑。被动观察覆盖加载、设置和黑屏，不能用于计算目标场景帧率。

内核统计显示 GPU 重启 2 次，图形内存拒绝 4342 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73r45/door73a/pregate.json` 的 SHA-256 为 `45460b61885175aaeede481d3fb7fb37973d42f460050c5178b0991a47f53149`。
- `.local/gfx-hil/door73a/console.log` 的 SHA-256 为 `328a50c339a65b13d594de0d23c2cc4bed8d7ca9fd53d30cefa08fdbdb06b9a2`。
- `.local/gfx-hil/door73a/boot.log` 的 SHA-256 为 `ad35cc6bc4cb433bda5b1bc9cfc300349cc67dd17aa324c0dca342ef69ee99d5`。
- `.local/gfx-hil/door73a/result.json` 的 SHA-256 为 `72cfa37266b18b7821d16845db0f2baded867037dacd75a570b6881dbdba8fee`。
- `.local/gfx-hil/door73a/metrics.json` 的 SHA-256 为 `daf26b8011ff454a428962a189d0660b8f562c266b1ea8749ce75556302f90b8`。
- `.local/gfx-hil/door73a/timing.json` 的 SHA-256 为 `263396a49b1c294a8e43e1e8c52708deebd70e15664ac4a69c0cf032d6372fad`。
- `.local/gfx-hil/door73a/requests.jsonl` 的 SHA-256 为 `f5c36f5b4c8d59ec53885f0ff1af81ddee64c8647a3d0c68ae9314c6205d21ea`。
- `.local/gfx-hil/door73a/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73a/door-samples.jsonl` 的 SHA-256 为 `ff6828c3861119aecaf4ac9770a603b5070157ae82f1bcd527bda98102b9945d`。
- `.local/gfx-hil/door73a/door-state/profile.json` 的 SHA-256 为 `7b770c7306b61cae32181a9bfa839d51b4b9a3e8ce535d393089f3a46269568a`。
- `.local/gfx-hil/door73a/door-state/new-reports.json` 的 SHA-256 为 `0a7e7b43da035bc8bbab3fb1fc94ea6baa6b3cb9dfbf06889ed75b0390041995`。
- `.local/gfx-hil/door73a/passive-window.json` 的 SHA-256 为 `1cf01575062c130926b0bbeafb3b91361ffc0d759feb944148b698203eeaebf1`。
- `.local/gfx-hil/door73a/door-state/SpringBoard-2026-12-16-175043.ips` 的 SHA-256 为 `669738a5d28b528496653653d2d64ce69faed2fd68dbac8ccdcc8a1d1b5bcf1d`。
- `.local/gfx-hil/door73a/062.png` 的 SHA-256 为 `4932f25c0f753caee6c1396e236f7b99b68eb27175d5a9479d92bef0808135f2`。
- `.local/gfx-hil/door73a/065.png` 的 SHA-256 为 `060646ba357b402c5d272a6d33dfabf855c16ab527b9a3ea5e270426d39aaed5`。
- `.local/gfx-hil/door73a/119.png` 的 SHA-256 为 `e30c362bc86239debcf0479f633cbe21f85d90ce68689f4b8044ad444d55cc68`。
- `.local/gfx-hil/door73a/122.png` 的 SHA-256 为 `0b5a67b45f81e308472bfdc4bbbebf5dfb08ee72f8fe79c9e8cb8e15e2be0465`。
- `.local/gfx-hil/door73a/125.png` 的 SHA-256 为 `df1af865e71a50ba4aa701f5e5a5172029bb83cc1cab2240928177cf781471c0`。
- `.local/gfx-hil/door73a/134.png` 的 SHA-256 为 `c135fe8dfa177087ce138c8c1572d73b3fc9048d73427a258009add25258612f`。
- `.local/gfx-hil/door73a/137.png` 的 SHA-256 为 `7f3250772acd823ccabb27b72f1a8cdb875b080d21cda6aea357e62b01c23cf1`。
- `.local/gfx-hil/door73a/140.png` 的 SHA-256 为 `df1af865e71a50ba4aa701f5e5a5172029bb83cc1cab2240928177cf781471c0`。
- `.local/gfx-hil/door73a/173.png` 的 SHA-256 为 `df1af865e71a50ba4aa701f5e5a5172029bb83cc1cab2240928177cf781471c0`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/062.png`
- `.local/065.png`
- `.local/119.png`
- `.local/122.png`
- `.local/125.png`
- `.local/134.png`
- `.local/137.png`
- `.local/140.png`
- `.local/173.png`

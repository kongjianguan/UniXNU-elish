# 高优先级上游同步与并行真机验证实测报告

- 会话 `door01`，日期 `20261216`。
- 提交 `7d5606703737d991856fc7ed6871aa8b9d58ebd2`。
- 会话 SHA-256 `ef8019a11968e8eaedeebd726008b608bb85df610730d20850027a7758ece51c`。
- 镜像 `.local/images/ipa-service01/ipa-service01-debug-hil.img`。
- 镜像 SHA-256 `7f9fded4fc698709b1cd626257fce0e7307df1b2ec0a539ec9e838d1fc098a4f`。
- 单次窗口至多 420 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

P0-UPSTREAM-GFX 的观察结果为 FAIL。原神 7.2.0（1257）在白屏后退出，启动 8.3237 秒，未出现开门画面。

PID 265 的统一日志先记录 Vulkan 返回 -3，随后记录 Unity 在选择渲染接口前查询渲染接口，主线程以 SIGABRT 终止。三份崩溃报告对应 6.7518、8.2214 和 8.3237 秒，异常所在的游戏指令偏移完全相同。
每次均有三条内核拒绝 GPU 客户端连接的记录。本场原神没有触发 GPU 内存预算拒绝。邦多利 PID 340 打开了图形设备，稍后触发了预算拒绝。两个进程的读数分开统计。
第 4 秒和第 7 秒的白屏图像摘要相同，第 11 秒已经返回桌面。系统合成计数不一致，不能据此计算游戏帧率。开门画面有效停留时间为 0 秒。
在仓库根目录执行 `python3 -B sprints/20261216/live-upstream-door01/verify-startup.py`，核对镜像、采样、原始日志及诊断结果。脱敏记录见 [startup.json](startup.json)。

门禁核验使用的源码提交为 `04ba21f4e25e2bcb10bc3368df3b748c53a14941`，与建档提交不同。通过了 95 项输入校验。本场仅用于诊断，未申请 DAG 验收。
串口记录了看门狗到期，设备在临时启动成功后 465.805 秒返回 fastboot。串口未记录看门狗启动行。

## 本机证据

- `.local/images/ipa-service01/door01/pregate.json` 的 SHA-256 为 `91f1d78283f98fd7e60454d5459842138b4482d3123eb0aa60a0aeca4f715e8b`。
- `.local/gfx-hil/door01/result.json` 的 SHA-256 为 `9d681ca353f2d8eb57170abfe298564ba8849aa99cccadccf64fad85bfba070d`。
- `.local/gfx-hil/door01/boot.log` 的 SHA-256 为 `67042e7b25390cba28493dc20822e9c70de6694bb0ad765990416bb8c648bd51`。
- `.local/gfx-hil/door01/console.log` 的 SHA-256 为 `97b2fc4df81535b5825181098d21e3dceee3dd939a532a113fce468f36cf919c`。
- `.local/gfx-hil/door01/metrics.json` 的 SHA-256 为 `d1b32514656b19085654e8268d56d0411093f166fce26b1d7aa15b9e99b83f0f`。
- `.local/gfx-hil/door01/025.png` 的 SHA-256 为 `4ca4ac88abdc0634a8d12e7144f945882ddcf25c85e6c14ea534018ee463bc70`。
- `.local/gfx-hil/door01/027.png` 的 SHA-256 为 `9d6b544c691435674debb2b514e11c60f6200da0e2a2099b7f50b7d757d65105`。
- `.local/gfx-hil/door01/029.png` 的 SHA-256 为 `9d6b544c691435674debb2b514e11c60f6200da0e2a2099b7f50b7d757d65105`。
- `.local/gfx-hil/door01/031.png` 的 SHA-256 为 `077ed39924a5830b9998887a285e432abdb9cd215800717a3a37a5ae153194d6`。
- `.local/gfx-hil/door01/033.txt` 的 SHA-256 为 `4c5bdaba18685dfd1b21ae03132a1d5c0c408ab2dfda6495115a933cdf7007fc`。
- `.local/gfx-hil/door01/Yuanshen-2026-12-16-121245.ips` 的 SHA-256 为 `18e55308fb7911a7ab30cafce0ee942365076ce68ab55f5bbc2e48caccd9a09d`。
- `.local/gfx-hil/door01/graphics.json` 的 SHA-256 为 `cd70816bec92dc175f5fbd3455ef9a8faf67d5ff6f03622f8a1c9b5e67bbea6a`。
- `.local/gfx-hil/door01/comparison-state.json` 的 SHA-256 为 `5eba7991c0b0611751c51eb4c11a9e3bbe3f569028bcc2e20f6d0718838cdd6b`。
- `.local/gfx-hil/door01/samples.jsonl` 的 SHA-256 为 `e6ef7c366fa1352845fd538c447277de4927c082114c958927da729786514f91`。

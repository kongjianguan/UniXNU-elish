# 高优先级上游同步与并行真机验证实测报告

- 会话 `door04`，日期 `20261216`。
- 提交 `433dab4840bff3aff8dfb830ca1eb7590f3baf4d`。
- 会话 SHA-256 `dc23a5f0c15332c89e301baeae45247fb2273d8633cc115bc3c2c01c8f778e99`。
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

P0-UPSTREAM-GFX 的观察结果为 FAIL。原神已安装主程序的签名分页校验通过。未启动游戏，恢复检查未通过。

设备记录的版本为 7.2.0（1257）。读取前后应用登记相同，设备端与主机端分别计算的 SHA-256 一致，和上次读取结果相同。签名目录所覆盖的 4096 字节分页逐页匹配。游戏文件保持原状。
本场的用途是核实 GPU 客户端身份。未能从现有诊断日志中确认提前返回的原因。

门禁核验使用的源码提交为 `04ba21f4e25e2bcb10bc3368df3b748c53a14941`，与建档提交不同。通过了 95 项输入校验。本场仅用于诊断，未申请 DAG 验收。
采集结束后设备提前返回 fastboot，距离启动成功 225.195 秒。看门狗配置为 420 秒，串口未记录到期，恢复检查失败。没有主动重启命令，原因未查明。

## 本机证据

- `.local/images/ipa-service01/door04/pregate.json` 的 SHA-256 为 `482495abf15f933a5aaf06d693ec6b930f08d5f567aba4a5fafc285f4d3c9913`。
- `.local/gfx-hil/door04/result.json` 的 SHA-256 为 `c843956f003ea6e834042a79af2819a818f7be7c51531fcf07b2315e4e9122f1`。
- `.local/gfx-hil/door04/boot.log` 的 SHA-256 为 `3e987e948f7514628a5771d8a85f545e6ddea5a9cf4eb75de4af494917792f97`。
- `.local/gfx-hil/door04/console.log` 的 SHA-256 为 `ba828a95159326356c5e344d5a8f732b90ced95e25a8e2e977bf7531ab1ca516`。
- `.local/gfx-hil/door04/metrics.json` 的 SHA-256 为 `f8f3762f3879bb3c029545eb2540cfae94bce8464cd9a455da555300ea21cab0`。
- `.local/gfx-hil/door04/010.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。
- `.local/gfx-hil/door04/011.png` 的 SHA-256 为 `1b31e21e587f38ba216c829d4d1f3be8b9daa4cf15bfda521291926e4245a02e`。
- `.local/gfx-hil/door04/012.txt` 的 SHA-256 为 `bc38ad54b0777430b7fa5f3cc917105d96b8db93c26022b1586a9516210dd738`。
- `.local/gfx-hil/door04/016.txt` 的 SHA-256 为 `855a4622049a83cc554f89a39adaf83960cc37609a1f80fd84205e2181330abf`。
- `.local/gfx-hil/door04/018.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。
- `.local/gfx-hil/door04/Yuanshen.json` 的 SHA-256 为 `88cf9bd50ce3252f7da36fa8c52be956ff51fdb6eef176230334652a39aa860b`。
- `.local/gfx-hil/door04/recovery-logs.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。

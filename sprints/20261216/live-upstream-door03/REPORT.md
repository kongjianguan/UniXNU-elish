# 高优先级上游同步与并行真机验证实测报告

- 会话 `door03`，日期 `20261216`。
- 提交 `7d5606703737d991856fc7ed6871aa8b9d58ebd2`。
- 会话 SHA-256 `0a64bcbcf19a43e6d18606b03759a34fc9e36dc3832f6f62933353d5a1bc0e48`。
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

P0-UPSTREAM-GFX 的观察结果为 FAIL。原神没有声明当前驱动认可的两项图形权限。本场只读取应用登记和签名信息，未测量开门画面。

对已安装的原神 7.2.0（1257）和邦多利 10.1.3（32）逐个核验。设备独立计算的主程序 SHA-256 与读回数据一致。第二次读取签名部分的摘要相同，XML 与 DER 权限声明的核对结果一致。应用登记在采集前后相同。
系统图形服务发布的两项权限中，邦多利具有 Metal 权限，原神没有。原始 IPA 也未声明这两项权限。当前设备源码 package/GpuProbe.cpp 的 SHA-256 与构建记录一致。该服务的进程名单没有原神。此差异与 door01 的连接拒绝相符。仍需在能够正常建立图形连接的系统上验证 Unity 后续启动和持续渲染。
没有重新安装应用或修改签名。诊断数据见 [启动诊断](../live-upstream-door01/startup.json)。

门禁核验使用的源码提交为 `04ba21f4e25e2bcb10bc3368df3b748c53a14941`，与建档提交不同。通过了 95 项输入校验。本场仅用于诊断，未申请 DAG 验收。
采集结束后设备提前返回 fastboot，距离启动成功 233.952 秒。看门狗配置为 420 秒，串口未记录到期，恢复检查失败。没有主动重启命令，原因未查明。

## 本机证据

- `.local/images/ipa-service01/door03/pregate.json` 的 SHA-256 为 `04e0a7910d10c806d9fddedb11b45a7b166b493926b019853543a4a88ccc4a38`。
- `.local/gfx-hil/door03/result.json` 的 SHA-256 为 `a7c666de5b9ee325c2eb2b7757f9b73dac8076d4fd147928219663baa8367ba4`。
- `.local/gfx-hil/door03/boot.log` 的 SHA-256 为 `49feddf2c714eed1f14448fc22d8f33729968ac62043c04b58c39f4ef3ffbaba`。
- `.local/gfx-hil/door03/console.log` 的 SHA-256 为 `afa4223e5b5d748be2349771e4c3b17ef4574dd96a85b1d29cadd9409ca505c5`。
- `.local/gfx-hil/door03/metrics.json` 的 SHA-256 为 `f25c75e3706d749f17a2e8683bf4ce8886e965b64375d9e2522b1d28dc8e0885`。
- `.local/gfx-hil/door03/008.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。
- `.local/gfx-hil/door03/009.txt` 的 SHA-256 为 `426be44eb9d3d2677bef6050735614bfd0100f844d99b20826877a6441d5488a`。
- `.local/gfx-hil/door03/010.png` 的 SHA-256 为 `1b31e21e587f38ba216c829d4d1f3be8b9daa4cf15bfda521291926e4245a02e`。
- `.local/gfx-hil/door03/013.txt` 的 SHA-256 为 `688b802fee9913678d3da08795167d1de6cec044107aff684b28723667e0566a`。
- `.local/gfx-hil/door03/014.txt` 的 SHA-256 为 `855a4622049a83cc554f89a39adaf83960cc37609a1f80fd84205e2181330abf`。
- `.local/gfx-hil/door03/015.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。
- `.local/gfx-hil/door03/BanGDream.json` 的 SHA-256 为 `665dd3fd5cc1faf725b1f22ad518425287f79c9acc568502742ad366931ca5a3`。
- `.local/gfx-hil/door03/Yuanshen.json` 的 SHA-256 为 `5a76f4d3aaf1470be2136eba1fc6d68c8f470f11cb251253beea4fe47d5dfcb1`。
- `.local/gfx-hil/door03/graphics-profiles.json` 的 SHA-256 为 `c1a698a59996c05a591b3314b388c2593beffaebe95d013effe6a297e0c206de`。

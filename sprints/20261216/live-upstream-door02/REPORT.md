# 高优先级上游同步与并行真机验证实测报告

- 会话 `door02`，日期 `20261216`。
- 提交 `7d5606703737d991856fc7ed6871aa8b9d58ebd2`。
- 会话 SHA-256 `003a91f95f1f143557aaf72f3c6a5a7ecca031675c220eab20866a78f3191869`。
- 镜像 `.local/images/gfx-budget03/gfx-budget03-debug-hil.img`。
- 镜像 SHA-256 `a7052e2c6db696bfa36e0cb398be02fc72de96c3f9ff1a77f9172fcafe557493`。
- 单次窗口至多 300 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

P0-UPSTREAM-GFX 的观察结果为 FAIL。系统在加载原神时拒绝了应用签名，未进入图形初始化。

系统应用登记、版本、程序和数据目录与 door01 一致。系统启动服务返回 12，内核有四条原神签名加载错误，采样未找到游戏进程，两张截图均为桌面。
两份镜像的系统组件也有差异，无法从本场判断新版图形驱动的效果。系统合成帧不计入游戏。复核记录见 [启动诊断](../live-upstream-door01/startup.json)。

门禁核验使用的源码提交为 `64fa79f9a0ca8444a693c4ba390cc71b69563bde`，与建档提交不同。通过了 61 项输入校验。本场仅用于诊断，未申请 DAG 验收。
串口记录了看门狗到期，设备在临时启动成功后 346.646 秒返回 fastboot。串口未记录看门狗启动行。

## 本机证据

- `.local/images/gfx-budget03/door02/pregate.json` 的 SHA-256 为 `61cbfc4657a1d977cd9fa313089ed4f2c4c8405f516029607375b43254519dac`。
- `.local/gfx-hil/door02/result.json` 的 SHA-256 为 `c6182e8c56a5f206adbcb18bc76390ec1b1d1660af3dce6ce4a180a9a120e2c0`。
- `.local/gfx-hil/door02/boot.log` 的 SHA-256 为 `e16d516916505a1b91f980f35f7d0db3f3928d89e8aba9ac4237d1ac4eabef82`。
- `.local/gfx-hil/door02/console.log` 的 SHA-256 为 `c418eda0bff3d00bbcc2e05f1633b8a0249da2e7159a65d0a41bd771e3586b87`。
- `.local/gfx-hil/door02/metrics.json` 的 SHA-256 为 `724f237ec2ebf6f80d4f0c2296e020b7efb4b2a56edea2de7aaa2d51e1a6e291`。
- `.local/gfx-hil/door02/launch.json` 的 SHA-256 为 `9f5e3224aa180fbd35823476e766dc7ebe18c3dbbe4d3244df8f4b8796530ac7`。
- `.local/gfx-hil/door02/samples.jsonl` 的 SHA-256 为 `ba05abd53b3bf117f8cdef6d8e66b94c79d5746c950ce183657ccf889ab9742b`。
- `.local/gfx-hil/door02/007.png` 的 SHA-256 为 `f109c8bd70d1003868d224e89372820ffb855a5502c9c7867f3ffa24cf9c9847`。
- `.local/gfx-hil/door02/009.png` 的 SHA-256 为 `00b1adc001dfbc2e2811519347a1d838584349021150f86dec4dad0e3660c592`。
- `.local/gfx-hil/door02/011.txt` 的 SHA-256 为 `6e07a4960fb8a90ba2c50953bdbb3fd02ebc7017657209fe137e0d31c43f80b9`。
- `.local/gfx-hil/door02/013.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。

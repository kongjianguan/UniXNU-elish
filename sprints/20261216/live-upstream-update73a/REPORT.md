# 高优先级上游同步与并行真机验证实测报告

- 会话 `update73a`，日期 `20261216`。
- 提交 `49170b55a382f60185b5c214608509e7f8d04c5d`。
- 会话 SHA-256 `9a8cc536499563a421057041ad7bc178cd5bf25891ab3443b45164515711a882`。
- 镜像 `.local/images/door-sysmem07/door-sysmem07-debug-hil.img`。
- 镜像 SHA-256 `ebfde8576ff938b35165870a5efd6ff1ea7ada5659a0de95712c4a5c26ef544f`。
- 单次窗口至多 600 秒，记录看门狗自动返回 fastboot 的结果。

## 验收条件

- `P0-UPSTREAM-GFX` 核实 AdrenoMetal #87 至 #90 及后续变更，评估转译器完整升级与 Mesa 适配，验证全部引入项。实测邦多利透明贴图、字形、特效、弹窗、切换、登录和谱面，桌面横竖屏双向滑动、小组件、天气、输入法与应用启动。冷启动和热启动各自比较应用、合成和面板时间线，保留原始图像与计数，新增异常 0，原显示与游戏量化标准继续分别验收
- `P0-UPSTREAM-CORE` 核对 CPU、内存、显示、触摸、音频、UFS 与 APFS、无线共存、睡眠唤醒、温控、定位、充电与系统服务。社区硬件参数逐项在 elish 核实，全部引入项附同条件实机前后结果，未核实的硬件参数和新增故障均为 0
- `P0-HIL-PIPELINE` 核实构建、机器检查、设备运行与分析并行，按完整排队区间统计真机利用率 ≥85%，保留有效测试和空闲耗时。验证受控提前重启、自动归还、连接恢复、支持更新组件的身份和签名检查、原子替换及失败恢复，列明需重启的组件。实测安全动态调参与冷、热启动性能分析，连续启动标准由 BOOT-STABILITY 验收

## 自动采集

- [ ] 核对提交、补丁与实际产物，逐项检查变更证据。
- [ ] 保存同场景图像、应用帧、合成帧、刷新、输入、音频和资源时间线。
- [ ] 记录真实并发耗时、异常与设备返回身份。

## 实测结果

已将原神 7.3.0 原包传入运行中的 iPadOS 并核验全包摘要。

带看门狗的临时系统在启动 646.716 秒后自动返回 fastboot。复核 28 份文件，整包 SHA-256 为 `4097190a14b29effdb5c72df9997db36611d73d2439d4aad713d07f25dd63bd1`。
临时系统启动后核验了已保存的 1,271,376,000 字节，再将文件续传至 3,375,861,666 字节。系统中仍登记 7.2.0（1257）。

本场用于更新游戏测试版本，未启动游戏，不计入帧率或图形功能验收。

## 原始证据

- `.local/images/door-sysmem07/update73a/pregate.json` 的 SHA-256 为 `a432ace5b8b3ffdee65625e4aa1fc79baefd023c0c9453e0beb7064da063405a`。
- `.local/gfx-hil/update73a/console.log` 的 SHA-256 为 `d942ec612315bf2c90b529dcb14c63bec1217d04df22c642a456f0f87a933f2a`。
- `.local/gfx-hil/update73a/timing.json` 的 SHA-256 为 `e816aaee148e2d2dce854fcb895ac0770fd8a9deab9d1839f51b5d1205bb462b`。
- `.local/gfx-hil/update73a/boot.log` 的 SHA-256 为 `6e44405de9d23b44af8558879a9f84713e6a6ab15bc4d2fc9f2ee9f801433bb2`。
- `.local/gfx-hil/update73a/pre73.json` 的 SHA-256 为 `0ec74bb1fe482d5681ee0970cff062323ae3cf00e2d9dfe6a3ce34b038f0a92c`。
- `.local/gfx-hil/update73a/transfer.log` 的 SHA-256 为 `38322245a1740bd7d160caa3b07360317d9adb9c53d742ea7d3bd7cb0ca63825`。
- `.local/gfx-hil/update73a/staged73.json` 的 SHA-256 为 `df3d97223d355e1c5d72e62018dcb1efcd24dd856705f12c83ff5f01312573a9`。
- `.local/gfx-hil/update73a/requests.jsonl` 的 SHA-256 为 `355065a9589be33d2785070f128cf80ad4f7e536e539576dfb098305dd410fe8`。
- `.local/gfx-hil/update73a/old.json` 的 SHA-256 为 `f450f2566ebcfa5bd6d3bdbbe49684a187f2a0fa83c7e096c1c9f44924d0f32d`。
- `.local/gfx-hil/update73a/metrics.json` 的 SHA-256 为 `01128b0579fe7566ad1daaf9a1cb3c5a3434723a2898ef51c4b6d729fceadc3e`。
- `.local/gfx-hil/update73a/result.json` 的 SHA-256 为 `aaa2b88cec48ec3770de0a689a1a95f45a30f5a9647dd3c3ed6c94a6d3bf2932`。

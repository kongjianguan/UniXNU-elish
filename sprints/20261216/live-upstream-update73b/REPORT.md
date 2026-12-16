# 高优先级上游同步与并行真机验证实测报告

- 会话 `update73b`，日期 `20261216`。
- 提交 `49170b55a382f60185b5c214608509e7f8d04c5d`。
- 会话 SHA-256 `356711c12946a524ce4da83d9a90bd6abaf93e5b7573bc00686a48e9727ab966`。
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

原神已通过系统安装服务从 7.2.0（1257）更新到 7.3.0（1277）。

带看门狗的临时系统在启动 646.810 秒后自动返回 fastboot。复核 44 份文件，整包 SHA-256 为 `4097190a14b29effdb5c72df9997db36611d73d2439d4aad713d07f25dd63bd1`。
系统安装服务返回 installed=1。系统刷新了数据目录的 UUID，两次安装日志中的 appData 容器身份相同。代码、常量与字符串区段和原包逐项匹配，签名分页校验通过。未读取存档。
启动设置时发生 XPC 错误，USB 采集报告失败。重新读取旧版登记后使用局域网提交一次安装请求，系统耗时 189.62 秒。安装日志还记录了数据保护设置失败，错误码 72。

本场用于更新游戏测试版本，未启动游戏，不计入帧率或图形功能验收。

## 原始证据

- `.local/images/door-sysmem07/update73b/pregate.json` 的 SHA-256 为 `0ed1d2362bc81565799bc4768742967f7001eb83f0985e51559fef4ff9f01260`。
- `.local/gfx-hil/update73b/console.log` 的 SHA-256 为 `68ef8dcd9ad0c56985d14f4f99fba8505df2a264dc3a15fb33d7518de9a2d6dd`。
- `.local/gfx-hil/update73b/timing.json` 的 SHA-256 为 `f557f7d46f056ab48c21c7d766c131ffaeff2b59a95cd673f02afe4c8c6dea59`。
- `.local/gfx-hil/update73b/boot.log` 的 SHA-256 为 `3bf0be3f0da5ff78e0bd5db4d0f04ec1c1f526f4ff3fc418f6b6b1f7527f563f`。
- `.local/gfx-hil/update73b/pre73.json` 的 SHA-256 为 `153d4fbb98933bbc2118ea03c4ee22d4b1672a52669a4d5f4d33d45ecf032444`。
- `.local/gfx-hil/update73b/transfer.log` 的 SHA-256 为 `15d7234caaf419cd36795c5eade1370a2ef000f26fb7d568b5e64916eb592ab8`。
- `.local/gfx-hil/update73b/staged73.json` 的 SHA-256 为 `df3d97223d355e1c5d72e62018dcb1efcd24dd856705f12c83ff5f01312573a9`。
- `.local/gfx-hil/update73b/requests.jsonl` 的 SHA-256 为 `20d6065cb6c4e27a8521a79f24b2bb93483a1999466c42e13f1a3c328f83e99d`。
- `.local/gfx-hil/update73b/old.json` 的 SHA-256 为 `f450f2566ebcfa5bd6d3bdbbe49684a187f2a0fa83c7e096c1c9f44924d0f32d`。
- `.local/gfx-hil/update73b/metrics.json` 的 SHA-256 为 `8993590dc48aad791a53b45dcd2d0f0ac9e2e95fe15c323bc0e823da82bf6b6c`。
- `.local/gfx-hil/update73b/result.json` 的 SHA-256 为 `f27cf31831068715b4be6a899c4476e9407051a669bc665987c9b45c978b3421`。
- `.local/gfx-hil/update73b/application73.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/update73b/install73.json` 的 SHA-256 为 `89f61db8e6f8f0a1a754763ddece6eff8c4184321592edac77d302d40db41cf1`。
- `.local/gfx-hil/update73b/code73.json` 的 SHA-256 为 `4b0a094576015357bab28efd86bf51afbf0ed8b01f68d5ba1bd5c6093171a855`。
- `.local/gfx-hil/update73b/Yuanshen.json` 的 SHA-256 为 `c000ed52e0b04a2b536c3838dd49e38db7593b1f3aeb0f6b9c08d5942d81a243`。
- `.local/gfx-hil/update73b/digest73.json` 的 SHA-256 为 `a55a8e730be0f4b21e7f5cb100c6bc3f0950754c01cd60e7e7bf6f9cf131b8d2`。
- `.local/gfx-hil/update73b/data73.json` 的 SHA-256 为 `e20ea7eb9a79bc1771cc9aff1c686c800b5728a4215c5c3a699cd821f1ac6456`。
- `.local/gfx-hil/update73b/failure.log` 的 SHA-256 为 `aafe0efd32d842c4b8a7cd838379c4838dd80196ddcb23d6cabf4830b77ab823`。
- `.local/gfx-hil/update73b/019.txt` 的 SHA-256 为 `4fe23717ca1530a009e2d98e7fac798fe00f2e60939343c056010a913a9b9044`。
- `.local/gfx-hil/update73b/system73.json` 的 SHA-256 为 `e1530a18c530961ab56165f9c914afa2db8f80db066b7959ea7bc628c7d20b13`。
- `.local/gfx-hil/update73b/005.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。
- `.local/gfx-hil/update73b/007.txt` 的 SHA-256 为 `f8ea2f86cc83b75e0ab9092b5868076d8776cb6f74aa00ebc678a0d81be2f035`。
- `.local/gfx-hil/update73b/009.txt` 的 SHA-256 为 `77c16b7d2e78762e33786384d0ae7929867f46d0162f1902a820578221b69f63`。
- `.local/gfx-hil/update73b/010.txt` 的 SHA-256 为 `2163287674d13468074e1d4c23e90bf970b8c1ad9408172e23e95ee8d4118607`。
- `.local/gfx-hil/update73b/011.txt` 的 SHA-256 为 `2163287674d13468074e1d4c23e90bf970b8c1ad9408172e23e95ee8d4118607`。
- `.local/gfx-hil/update73b/012.txt` 的 SHA-256 为 `2163287674d13468074e1d4c23e90bf970b8c1ad9408172e23e95ee8d4118607`。
- `.local/gfx-hil/update73b/017.png` 的 SHA-256 为 `1b31e21e587f38ba216c829d4d1f3be8b9daa4cf15bfda521291926e4245a02e`。
- `.local/gfx-hil/update73b/023.txt` 的 SHA-256 为 `2163287674d13468074e1d4c23e90bf970b8c1ad9408172e23e95ee8d4118607`。

# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73e`，日期 `20261216`。
- 提交 `10cb658e2ff9bf36f915d795c246feda845379e4`。
- 会话 SHA-256 `975fa7fe11f66348b1e7950577eaa9015d79715fe5a570bce44e44eacb886f7b`。
- 镜像 `.local/images/door-73color/door-73color-debug-hil.img`。
- 镜像 SHA-256 `118160d3f786635879ee8103c77c21edb56828d698e756ddac4dec7e88f548e5`。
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

禁用 UBWC 后，开门画面仍然缺少三维背景。渲染停止后游戏进程继续运行。

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 947.015 秒后验证设备自动返回 fastboot。

画质沿用极高预设，仅修改了帧率上限。第 4 次绘制生成的三张材质纹理均有颜色，第 9 次绘制包含非零浮点颜色。第 13 次绘制存储的 1638 × 1024 HDR 目标均匀抽样 8 行，共 13104 个像素，RGB 全部为零。下游第 15、17 至 24 次绘制的 HDR 颜色目标同样为零。第 1 次使用相同格式的 128 × 128 目标有颜色。采样未发现 NaN 或无穷大。未确认具体着色器故障。

使用 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73e --black` 复核。诊断时段长 300.267106 秒，原神进程 365 完成第 1585 至 1652 条记录，合成计数增加 68。最后 295.958840 秒没有新的完成记录。21 张截图一致。统一日志显示主线程持续等待信号，1661 个命令缓冲都已完成。未观察到新增崩溃报告。没有启动正式的开门画面验收。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73color/door73e/pregate.json` 的 SHA-256 为 `d922c3b75310918654249dba1c942a2d5aac2b68d1af8f332a85b76079867cef`。
- `.local/gfx-hil/door73e/console.log` 的 SHA-256 为 `c6b5402a3648159fa81db41705c8844a9c8362b4cd48edfc749884b22bc01125`。
- `.local/gfx-hil/door73e/boot.log` 的 SHA-256 为 `394d1d231d322d1f97ff3d2775d44054ffe70876bca48fc82bac77b633a4aaa1`。
- `.local/gfx-hil/door73e/result.json` 的 SHA-256 为 `b47a7c44813cfc51529421bc175cb330cc6ff19318d565aba8c09ef2acef50d6`。
- `.local/gfx-hil/door73e/metrics.json` 的 SHA-256 为 `b125e26fdc35d9d901982c3110947ecc7439911b89e0d0199d9d262119ed0f3b`。
- `.local/gfx-hil/door73e/timing.json` 的 SHA-256 为 `329db10d8303690243969d3e20fd5edfa3f47987aacc7145972078e758823c57`。
- `.local/gfx-hil/door73e/requests.jsonl` 的 SHA-256 为 `93775210e7d36b1e0de41663955dd61215b9b04794129c0c44f7fb0efbffadb5`。
- `.local/gfx-hil/door73e/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73e/door-samples.jsonl` 的 SHA-256 为 `663c5fe5bbea9c3bf5698a4e926489842815f0286f37f8476b1eacae09244f04`。
- `.local/gfx-hil/door73e/door-state/profile.json` 的 SHA-256 为 `67e5aa30c1936c5832e4f6a4631cd8f5ee5dce19b05fea5ed476a8b51d00e05d`。
- `.local/gfx-hil/door73e/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73e/lock-ready.json` 的 SHA-256 为 `d8fd08e6a1507ed24205bf951deb76e36fb823a3ad5b1250537a580deb25c180`。
- `.local/gfx-hil/door73e/desktop-ready.json` 的 SHA-256 为 `02f4b01fae4e464bb108d5173ca4c31f61bc7ececa64e9b93ca38e83f7e059ee`。
- `.local/gfx-hil/door73e/055.png` 的 SHA-256 为 `b60f20d1810ad9b3e756a023a04b2dd001b9139ec6c1fed6221a2127334c9889`。
- `.local/gfx-hil/door73e/063.png` 的 SHA-256 为 `f8bef040016158d227abebadcb4386a3f7c6cad087d41dfbba6f1be6bbf68eaf`。
- `.local/gfx-hil/door73e/100.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73e/188.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73e/diagnostic-window/000.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73e/diagnostic-window/020.png` 的 SHA-256 为 `dbe17d94772f4fe305203cfd614ed3c54b7a0e7ec7e7237cd676e12d95cb7698`。
- `.local/gfx-hil/door73e/diagnostic-window/home.png` 的 SHA-256 为 `27290342547972f6e2f785ade6141d06a2d52963aa5521c361466bc5676c7fdb`。
- `.local/gfx-hil/door73e/diagnostic-window/samples.jsonl` 的 SHA-256 为 `4d55276be7c70c22443fc492f1339a3ffbc2a392d2128d11c600ccf862931c0b`。
- `.local/gfx-hil/door73e/diagnostic-window/timing.json` 的 SHA-256 为 `398ff26f67f08d5c765e90f8470ce5bcd441b2613ad9c542abac3f3c71061650`。
- `.local/gfx-hil/door73e/color/profile.json` 的 SHA-256 为 `6a5a4e6139d339ef5ee97582892c257deabff69ca6df24e69404b02476f9f253`。
- `.local/gfx-hil/door73e/later/profile.json` 的 SHA-256 为 `8ae52c778ed901b7afd903c522d83bede8d3916e9cdec0fcdb82ef8a507f7f68`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/055.png`
- `.local/063.png`
- `.local/100.png`
- `.local/188.png`

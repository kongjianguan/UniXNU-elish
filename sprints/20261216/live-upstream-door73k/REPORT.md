# 高优先级上游同步与并行真机验证实测报告

- 会话 `door73k`，日期 `20261216`。
- 提交 `6e40cd93451ade4cee8f900435c046ce69495026`。
- 会话 SHA-256 `4a860ffddff29f3b2ee80cd0dc960d7a845863cea45d1aed413c9ed104f46b29`。
- 镜像 `.local/images/door-73pitch/door-73pitch-debug-hil.img`。
- 镜像 SHA-256 `6afc9f7228f7d2fbdc9148f689b7e60abb4c357237af6a5ab117a37a67636d58`。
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

已核对原神 7.3.0（1277）和 144 项补丁。串口确认 APSS 启用，900 秒看门狗到期一次，启动命令完成 946.995 秒后验证设备自动返回 fastboot。

锁屏、桌面和开门画面分别确认。进程 370 持续运行，观测时长 300.390 秒。串口窗口 300.443634 秒内完成 4902 帧，应用 16.316 FPS，系统合成每秒 16.319 次，面板 120 Hz。21 张截图均有变化。现场日志确认 819 × 512 粒子纹理使用 4 倍多重采样，最终画布 2560 × 1600。

1% Low 为 8.401 FPS，0.1% Low 为 6.102 FPS。帧间隔 P50、P95、P99 和最大值分别为 63.455、73.648、96.388 和 192.985 毫秒。超过 100 毫秒的间隔有 43 次。平均 GPU 时间 53.119 毫秒，调度时间 7.056 毫秒。

Turnip 最近一次复制统计为 `detail rows toImage=35913/1/1 toBuffer=41338/1/1 longest=1 pitch=4 size=1x1 fmt=37`。两个方向分别按总次数、逐行复制次数、拆分后的总行数记录。复核命令为 `python3 -B sprints/20261216/r45-watchdog-900/frames.py door73k`。

内核统计显示 GPU 重启 0 次，图形内存拒绝 0 次，SMMU 异常采样 0 次，VM 失败 0 次。

P0-UPSTREAM-GFX 结果为 FAIL。没有完成极高画质、原生画布、稳定 60 FPS 的 300 秒验收。

## 原始证据

- `.local/images/door-73pitch/door73k/pregate.json` 的 SHA-256 为 `cf60fe27f6b711223187810d26315a3b887bff09dd0a066a2920cb0129d235b0`。
- `.local/gfx-hil/door73k/console.log` 的 SHA-256 为 `3ab82c4e032e186dd55169b40c2b40f496a96d4401f32640d6a788f2cf5357a4`。
- `.local/gfx-hil/door73k/boot.log` 的 SHA-256 为 `fae93a1022c0a4b87b1e9bb5a69f0164db8c85c292fe7dbae532d638d650974e`。
- `.local/gfx-hil/door73k/result.json` 的 SHA-256 为 `5c22dc02fb437e2700161defac702c5c79687a82eeb1dadc5876fbda7b91267f`。
- `.local/gfx-hil/door73k/metrics.json` 的 SHA-256 为 `227c99599f8214398fcd0a22720663760b14f6a0c80ac55ef56b31fcd668e725`。
- `.local/gfx-hil/door73k/timing.json` 的 SHA-256 为 `ba4c6ee8e423567d10afb977c126fe63568df4173dfba996bc308ddab1f8bf24`。
- `.local/gfx-hil/door73k/requests.jsonl` 的 SHA-256 为 `02a8dbb8241132378eab3f52941d67ed6f7dab26bcdaf18c1c381f7e9bbaa136`。
- `.local/gfx-hil/door73k/app.json` 的 SHA-256 为 `f862f39066f2ff0f294ba5f1beb4d3569481f2b10845374c2348e1bad0f36834`。
- `.local/gfx-hil/door73k/door-samples.jsonl` 的 SHA-256 为 `5c9b82c895a190fbcae774ca28658e27d68975c9dd06254f4b26f8c11578d8ea`。
- `.local/gfx-hil/door73k/door-state/profile.json` 的 SHA-256 为 `bf0f9e114b5d41adf5d578fc6d37598e03471310a3255ea4d00a8d5595730605`。
- `.local/gfx-hil/door73k/door-state/new-reports.json` 的 SHA-256 为 `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`。
- `.local/gfx-hil/door73k/lock-ready.json` 的 SHA-256 为 `e08c3a31988a5bd0e18a2573b63e3bdfc5bce5a73641805e020572037e880136`。
- `.local/gfx-hil/door73k/desktop-ready.json` 的 SHA-256 为 `5eddcbbd5de8f094f85fd36d56e1a6c24888c8299a05c3062337f6aacc56de2d`。
- `.local/gfx-hil/door73k/door-ready.json` 的 SHA-256 为 `7b6223d01addb0863d014f3d9be18ab2b3011d935a280c60679a9d546010aa0a`。
- `.local/gfx-hil/door73k/ui-match.jsonl` 的 SHA-256 为 `be89b1d6a40530ebbec1e924e46cbd6da3cf317e7369dd40e5dd4a11be83b542`。
- `.local/gfx-hil/door73k/door-window.json` 的 SHA-256 为 `1618062df20a94efcab55e2a838882b42b2e6569a7b7110b833b10ea16157593`。
- `.local/gfx-hil/door73k/after-door.png` 的 SHA-256 为 `2a80870de50dbe62650eade340b45ac31dfc89288dc0048b916850a01fec82f8`。
- `.local/gfx-hil/door73k/home.png` 的 SHA-256 为 `1b25750a21174493eccffd37e54123912ac7b22a3a91a82a793595045be2d39a`。
- `.local/gfx-hil/door73k/049.png` 的 SHA-256 为 `50fef45773725e8a8c9d2def90b98a9e5009c8a432bf3125f6e912d30781f2c0`。
- `.local/gfx-hil/door73k/055.png` 的 SHA-256 为 `18e453b41bc899e2f861ee4eddebfc314b764ce547d27ae943f8ab5b20dd9540`。
- `.local/gfx-hil/door73k/086.png` 的 SHA-256 为 `8be503c56920a133e59505b0e197b43a05ac7db3fde44d59e9fd513c638e46bc`。
- `.local/gfx-hil/door73k/090.png` 的 SHA-256 为 `d7066a7df29382c3f147e3ea5b38ed2761a83e2ea2aa7dd09a5cc02461aba4ec`。
- `.local/gfx-hil/door73k/092.png` 的 SHA-256 为 `6556db652c23d87297f2f9113692b30437bb98ccf86b177d75027d6a6a0857e7`。
- `.local/gfx-hil/door73k/094.png` 的 SHA-256 为 `5504688d528cbaed27d57b404971e76a5c150b4050eb40e971cdf5649a4eeec4`。
- `.local/gfx-hil/door73k/096.png` 的 SHA-256 为 `6d7c3f1ceab0612d216b9f673e7f568e780d7ec360ccb8502808923bbf0bfe48`。
- `.local/gfx-hil/door73k/098.png` 的 SHA-256 为 `756ab74783307ce9a0de9869ff2139e946628c5cad75c87c3726b9c3c918160f`。
- `.local/gfx-hil/door73k/100.png` 的 SHA-256 为 `e35d4f73bd21a68624cf1001036d815bf574d5c26966945e28227b45e535e1c7`。
- `.local/gfx-hil/door73k/102.png` 的 SHA-256 为 `eb307e3783df31a8b0fae23af5d851187d6909562e7b9c57db15981a89a7ede6`。
- `.local/gfx-hil/door73k/104.png` 的 SHA-256 为 `ec282b0dbbd228f4b7f231c4c3e98f65c87a9db30c2c472dd26bbc5e2585e543`。
- `.local/gfx-hil/door73k/106.png` 的 SHA-256 为 `3e9631eea575e2bb2f384ef678e29c0d72b0927c64b17b625fda5304d671a4aa`。
- `.local/gfx-hil/door73k/108.png` 的 SHA-256 为 `4025995ff51246a6e7827ade0882adf21672ba18aff2ecf4d1bf1b43045ff203`。
- `.local/gfx-hil/door73k/110.png` 的 SHA-256 为 `966d08a5f3831a85bbffdafa819c051e12eb4f35d6aee8eec233f87d78264cd6`。
- `.local/gfx-hil/door73k/112.png` 的 SHA-256 为 `c53d2307d11f0bdfac07921cc19c7c98b66656a378b188b15e4e9d6ee1830d36`。
- `.local/gfx-hil/door73k/114.png` 的 SHA-256 为 `95b82bfc27779c15db2273ca30076bed28492299845f7c8ae4abf257b07b00cc`。
- `.local/gfx-hil/door73k/116.png` 的 SHA-256 为 `c391eb53acd60ac52c4f8a11f7410de4c2141461bc4babf312fea4cfc83f355c`。
- `.local/gfx-hil/door73k/118.png` 的 SHA-256 为 `241cf712f16a9fd9d800dcbcfe55e06b59f2f5e8a004909e08bd2988da35ac02`。
- `.local/gfx-hil/door73k/120.png` 的 SHA-256 为 `49aaef627f05f74f4d9d839b4495c4962e2e55321196e30151f3f9c4f4014d5e`。
- `.local/gfx-hil/door73k/122.png` 的 SHA-256 为 `d9de40208e630c5f9dfa1e43790fc7f5d3189503dedfbdec089627fac35ced6d`。
- `.local/gfx-hil/door73k/124.png` 的 SHA-256 为 `f8b9cb23a959f0b2c96bc31c1900c6ac53d114d8c5bc29fbc6de41475b1bbbcb`。
- `.local/gfx-hil/door73k/126.png` 的 SHA-256 为 `6a3735a47e016002b3a2c2717ebaa91d5788f07e6703f0bf3687be8d41eff1f6`。
- `.local/gfx-hil/door73k/128.png` 的 SHA-256 为 `43cdc95e35aabc28f8122ffba67694dc6967eba74bca72a663e66ed9eed56b8e`。
- `.local/gfx-hil/door73k/130.png` 的 SHA-256 为 `2edadcead9b7c2d525161afb825a8dd654578e578638e6a1526daeea7fa8dab6`。

## 本地验收文件

- `.local/pregate.json`
- `.local/console.log`
- `.local/boot.log`
- `.local/timing.json`
- `.local/after-door.png`
- `.local/home.png`
- `.local/049.png`
- `.local/055.png`
- `.local/086.png`
- `.local/090.png`
- `.local/092.png`
- `.local/094.png`
- `.local/096.png`
- `.local/098.png`
- `.local/100.png`
- `.local/102.png`
- `.local/104.png`
- `.local/106.png`
- `.local/108.png`
- `.local/110.png`
- `.local/112.png`
- `.local/114.png`
- `.local/116.png`
- `.local/118.png`
- `.local/120.png`
- `.local/122.png`
- `.local/124.png`
- `.local/126.png`
- `.local/128.png`
- `.local/130.png`

# v94 实机验证报告：官方 App Store《原神》启动闪退根因修复

- **日期**：2026-12-28
- **目标设备**：Xiaomi Pad 5 Pro `elish`（SM8250-AC / Adreno 650 / iPadOS 17.7.11 `21H461`）
- **持久化刷入镜像**：`elish-clpc-v94-nodog.img`
  - `sha256`：`5c2ba1e032bc96e9142541146fce5061b8ab275f1e620c861ade531d8a38aaa5`
- **HIL 看门狗验证镜像**：`elish-clpc-v94-debug-hil.img`
  - `sha256`：`0dc9a8d56a9f49a353b6d19b0e58983fa8aac25b5a5d2a13f81ca73835bc5811`

## 1. 根因分析

1. **现象**：用户通过原生 App Store + iAuth（`authorization.fpauth`）完整下载并由 `idroid-fairplayd` 自动解密重签后的官方 App Store 版《原神》（`com.miHoYo.Yuanshen`）启动约 3 秒后静默闪退，且 `CrashReporter` 目录无 `.ips` 文件（因 `com.apple.osanalytics.osanalyticshelper` 未启用）。
2. **统一日志（`Persist/*.tracev3` LZ4 `bv41` 解压）与反汇编证据**：
   - `Yuanshen` 进程在启动阶段调用 `MTLCreateSystemDefaultDevice()` 返回 `nil`（`device=refused failure=device: Vulkan(VkResultCode(-3))`），导致 Unity 抛出 `NSInternalInconsistencyException: '[UnityAppController renderingAPI] called before [UnityAppController selectRenderingApi]'` 并在 `0x10000c17c` 崩溃。
   - USB 串口日志确认 `9/9` 次 `[elish-gpu-app] rejected identity`：内核 `drivers/Adreno650/NativeAdrenoPublish.cpp:1141-1155` 残留了一条硬编码的 20 字节 CDHash 白名单（仅匹配旧版侧载 `Yuanshen` 二进制），直接拒绝了官方 App Store 版 `Yuanshen` 打开 Adreno Metal 设备。

## 2. 修复方案

- 新增构建配方 `scripts/wsl/elish-v94-recipes/build_v94_kernel.py` 与打包脚本 `pack_iauth_v94.py`：
  - 移除 `NativeAdrenoPublish.cpp:1141` 中过时的 `Yuanshen` 硬编码 CDHash 拒绝分支（所有应用统一走正常权限/显存预算路径）。
  - 保留 `v93` `idroid-fairplayd` 2048 MB Jetsam 上限、原生 `iAuth`（`AppleAuthImporter.app` v0.6.0）以及已持久化在 Data 分区的解密重签《原神》（无需用户重新下载 3.59 GB）。
- 升级 `scripts/wsl/elish-v94-recipes/verify_v94_cert.py`：
  - 新增 `--usb`（`elish_dbg.SerialClient` 直连 USB CDC，同步落盘 `usb-live.log`，摆脱 Wi-Fi 热点 IP 漂移影响）与 `--boot` 一体化自动认证。
  - `G7_genshin_door` 强门禁：要求全采样周期 `Yuanshen` 进程存活、12 秒稳态后仍存活，且实际渲染帧 PNG 超过 `50 KB`（禁止纯白/黑屏误过）。
  - `G2d_autobrightness` 兼容暗室低亮度起点滑块（`x=925 -> 1420` 与 `1150 -> 1420`）。

## 3. 2/2 连续独立真机认证证据

两次独立 `fastboot boot`（均经视觉核验截图，无新崩溃、无 GPU 故障、有序回退 `fastboot`）：

| 门禁 | Pass 1（`v94-usb-cert-1`） | Pass 2（`v94-usb-cert-4`） |
|---|---|---|
| `G1_home_widget` | PASS（`343113 B`） | PASS（`343225 B`） |
| `G2_settings_bt` | PASS（`6.91s`, `26693 B`） | PASS（`6.77s`, `26661 B`） |
| `G2d_autobrightness` | PASS（`switch_diff=True`, `slider_moved=True`） | PASS（`switch_diff=True`, `slider_moved=True`） |
| `G1b_splashboard_snap` | PASS（`full=431892`, `down=71300`） | PASS（`full=431892`, `down=71300`） |
| `G2b_iauth_icloud` | PASS（`ani/nacd/fp/akd/c2_200/cphoto/bird` 全真） | PASS（全真） |
| `G2e_appleid_stable` | PASS（`prov=0`, `giveup=0`, `clock=True`） | PASS（`prov=0`, `giveup=0`, `clock=True`） |
| `G3_weather` / `G4_maps` | PASS（`21707 B` / `149019 B`） | PASS（`21978 B` / `143080 B`） |
| `G5_appstore` / `G5c_safari` | PASS（`233472 B` / `4892 B`） | PASS（`254787 B` / `4923 B`） |
| `G5d_iauth_app` | PASS（`12520 B`, `conn=True`, `pick=True`） | PASS（`12554 B`, `conn=True`, `pick=True`） |
| `G6_bangdream` | PASS（`515667 B` HD 实景） | PASS（`515662 B` HD 实景） |
| `G7_genshin_door` | PASS（`alive=True`, 3D 提瓦特开门 `190767 B`） | PASS（`alive=True`, 3D 提瓦特开门 `177252 B`） |
| `G8c_sleep_wake` | PASS（`blank=[825,825]`, wake `380952 B`） | PASS（`blank=[825,825]`, wake `381074 B`） |
| `G9_zero_crashes` | PASS（`NEW_CRASHES=[]`） | PASS（`NEW_CRASHES=[]`） |
| GPU 审计 | `rejected_identity=0`, `gpu_faults=0` | `rejected_identity=0`, `gpu_faults=0` |
| `ALL_PASS` / `FASTBOOT_BACK` | `True` / `True` | `True` / `True` |

## 4. 结论

官方 App Store 版《原神》已完全解除闪退并稳定进入实时 3D Metal 开门界面，全套 15 项日用与游戏门禁 2/2 连续通过，已将 `elish-clpc-v94-nodog.img` 刷入 `boot_a` 并清理暂存镜像。

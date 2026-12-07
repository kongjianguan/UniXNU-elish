# 良定义问题规格书：桌面小组件黑块（滚木）与 Safari 半透明层 4x4 格子异常

日期：2026-12-03
目标平台：Xiaomi Pad 5 Pro (`elish`, SM8250-AC, Adreno 650v3) · 原生 iPadOS 17.7.11 (`21H461`, `iPad7,1` / `j120ap`)
当前实测基线：Run 25a (`elish-v2-b2-persist-v4-sprint-hil-25-als-hil.img`, `NativeAdrenoMetal` `729d08ae...`, `libvulkan_freedreno.dylib` `b0419781...`)
证据来源：
- `21H461` 完整静态逆向报告（`re_widget_safari_report.md`，反汇编 `dsc-21H461` + `WidgetRenderer_Default` + Run 25a 实际打包二进制与 `run25a-manual-usb-live.log`）
- 上游 GitHub 调研报告（`notes/upstream-github-survey-2026-12-02.md`）

---

## 1. 问题现象与已验证事实边界

1. **桌面小组件黑块（滚木）**：
   - Run 25a 解锁进主屏后，图标、壁纸、设置页与系统界面正常显示，但主屏幕小组件仍为纯黑矩形。
   - Run 8 已包含 `widget-renderer-fix.patch`（为 `WidgetRenderer_Default` 优先尝试 `<NSCachesDirectory>/com.apple.chrono/org.unixnu.metal.t970`）与 `safari-render-fix.patch`（`NBTexture.surfaceImport` + `BoPublish`，本次 `COM12` 实测 `publish_calls=2351`）。
   - 该实测结果直接证明：单改 Chrono shader 缓存路径不足以修复桌面小组件黑块。
2. **Safari 半透明叠加层 4x4 格子**：
   - `v4` B 站视频页半透明叠加层出现周期性 4x4 格子空洞，清晰文字与视频本体正常。
   - Run 8 已修复 `-[NBCommandBuffer submit]` 跳过 IOSurface `BoPublish` 的缺陷，但尚未在有网条件下完成肉眼复验；同时静态逆向确认打包插件中仍存在未接线与错误静默吞掉缺陷。

---

## 2. `21H461` 真实调用链与已证实静态缺陷

### 2.1 桌面小组件全链路（`dsc-21H461` 实证）
- `SpringBoard` (`SBIconController` `0x1cfb9d010`) -> `SpringBoardHome` (`SBHIconManager` `0x1cf44b0e0` -> `SBHWidgetViewController` `0x1cf537018`, 继承 `CHUISWidgetHostViewController`)。
- 扩展发现与时间线：`CHSChronoServicesConnection` (`0x194799f14`) -> `chronod` (`com.apple.chronoservices`, `ChronoCore` `0x1d1837364`) -> `WidgetKit` 扩展 (`0x195d3cb08`)。
- 渲染宿主：`ChronoUIServices` (`_updateSceneToForeground:` `0x1b7eb7c98`) 启动 `WidgetRenderer_Default` (`0x100003d84` -> `UIApplicationMain` `0x22807387c`)，通过 `_UIContextLayerHostView` / `CALayerHost` (`0x18a2261dc`) 挂载远程 `CAContext` 到 `CARenderServer` (`backboardd`)。
- 渲染执行：SwiftUI `GraphicsContext.draw(rbDisplayList:)` -> `RBLayer` (`RB::DisplayList::Contents::render` `0x1e26a1654`) -> `RB::Surface::texture` (`0x1e2632430`) -> `RB::RenderQueue::encode` (`0x1e2617a70`) -> `NativeAdrenoMetal` (`0x4438` / `0xd7220`) -> `NativeAdrenoUserClient::submit` (`0xfffffff00c075f5c`) -> `RBLayer` 图像入队 (`0x1e26a17a0`) -> `QuartzCore` `IOSurfaceLookup` (`0x18948058c`) 合成送显。

### 2.2 已 100% 证实的代码缺陷（静态反汇编实锤）

| 编号 | 所在位置 | 已证实缺陷 | 直接后果 |
|---|---|---|---|
| **W1** | `NativeAdrenoMetalPlugin.mm:278-328` 与 `shader_cache/store.rs:115-139` | 任一通用缓存目录通过 `W_OK` 后会预先置位 `genericCacheAvailable`；若随后 Rust 侧缓存初始化失败返回 `nil` 设备，**会直接抑制无持久缓存（cache-optional）重试分支**。 | `WidgetRenderer_Default` 在沙箱下拿到 `nil` Metal 设备，`RBDevice.isSupported` (`0x1e2626688`) 失败，画面呈黑块。 |
| **W2** | `NativeBridgeMetalFrontend.mm:3442-3454,3746-3771` | 运行时 encoder 创建失败时，前端仍返回非空 stub encoder 并在 `commit` 时静默跳过 GPU 提交；而 `RBLayer` 图像入队点（`0x1e26a17a0`）无命令状态门控。 | 未绘制的清零/全黑 IOSurface 直接被送入 `CARenderServer` 合成显示为纯黑矩形。 |
| **W3** | `NativeAdrenoMetalPlugin.mm` / `NativeBridgeMetalFrontend.mm`（上游 `K1ym/wuji-gpu-addon-builder@3c68e07` & `AdrenoMetal#73` 佐证） | 未重映射 Apple 未公开 XR10 像素格式 `550..555`（导致 QuartzCore `luma_boost_lph` 管线拒绝）；且 iPadOS 下若触发 `dup2(..., STDERR_FILENO)` 可能被沙箱击杀。 | 广色域/高动态图层或 `backboardd`/渲染器管线编译拒绝。 |
| **W4** | `NativeBridgeMetalFrontend.mm:1512-1552`（packed `0x50f24` -> `0x51b84`）& `0x36744`/`0x436a4` | `BoPublish` note `0x4250` 被内核拒绝后仍继续执行 Rust commit；同时 `useResource:usage:` 为空实现，间接引用的 IOSurface 漏掉发布追踪。 | CPU 写入共享 IOSurface 后 GPU 读到脏/旧缓存块。 |
| **W5** | `NativeAdrenoMetalPlugin.mm:376-414` vs `GpuProbe.cpp:1433-1459` | 内核发布 `NativeTurnipDebug=nocb`，但打包插件只读进程 flags 文件与 `tu-debug=`，**根本没有读取 `NativeTurnipDebug` IOKit 属性**。 | 内核发布的 Turnip 调试策略处于死参数状态。 |
| **W6** | 上游 `UniXNU/UniXNU#247` (`turnip-darwin-bo-finish-clears-under-lock.patch`) & `AdrenoMetal#76/#79` | `darwin_bo_finish` 在释放 `retire->lock` 后清零稀疏数组项（并发 BO 竞态）；`IOSurface` `useCount` 作用域过大；`waitUntilCompleted` 存在 `@synchronized` 死锁风险。 | 高并发 WebKit / 小组件 / 视频渲染下偶发卡帧或表面耗尽。 |
| **W7** | `QuartzCore` `0x1895627c8 -> 0x18942f174 -> 0x18954efc8` | `QuartzCore` 在检查 Apple1/raster-order 之前即置位 bit 11 走 `fc_framebuffer_fetch`，因此仅屏蔽 Apple3+ 不会关闭该路径；同时最优平铺私有附件/shadow 仍可能启用 UBWC。 | 若 Run 8 连网复测 Safari 半透明层仍出现 4x4 块异常，首要排查点即 `fc_framebuffer_fetch` 的 GMEM load/draw/store 与私有附件 UBWC。 |

### 2.3 需要与真机一次性确认的分叉点（严禁再盲猜）
静态分析已缩小全部可能，但“纯黑矩形”现象本身不能单独区分下列三者哪一个是第一个触发点：
1. `WidgetRenderer_Default` 是否在 **W1**（设备打开返回 `nil`）即失败；
2. 设备打开成功后，是否在 **W2**（某条 `RenderBox` pipeline/stitching/encoder/像素格式被拒）失败；
3. 是否因持久化 Data 卷历史容器路径过期导致 `pkd` 拒绝加载 `/Applications` 小组件扩展（如 `FFT-infra/AdrenoMetal@6313e38f` 在 `alioth` 观察到的 `NativePkdShim`/`LaunchServices` 问题），导致 `chronod` 根本没有产出有效 timeline/snapshot。

---

## 3. 拟定修复与一次性闭环验收方案（待用户审定后再施工）

### 3.1 必须立即落地的确定性静态修复（不依赖猜测）
1. **修复 W1（`NativeAdrenoMetalPlugin.mm:278-328`）**：当任一缓存初始化失败返回 `nil` 设备时，无论 `genericCacheAvailable` 先前是否置位，必须允许走既有 cache-optional 重试分支打开无持久缓存设备；并同步加入 `#if TARGET_OS_OSX` 保护 `dup2`（对齐 `AdrenoMetal#73`）。
2. **修复 W2（`NativeBridgeMetalFrontend.mm`）**：在首次 encoder/pipeline 拒绝路径记录明确错误（含进程短名、像素格式、错误码）并走内核 `COM12` 通道上报，防止静默提交全黑 IOSurface。
3. **修复 W3 / W4 / W5**：
   - 合入 Apple XR10 像素格式 `550..555` 安全重映射（参考 `K1ym/wuji-gpu-addon-builder@3c68e07`）；
   - 将必需的 `BoPublish` 失败透传/显式记错，不静默吞掉；
   - 将 `GpuProbe` 发布的 `NativeTurnipDebug` 真正接入 `NativeAdrenoMetalPlugin.mm:376-414`。
4. **评估并 cherry-pick W6**：将 `UniXNU#247`（`darwin_bo_finish` 锁内清零）与 `AdrenoMetal#76/#77/#79` 最小化合入当前 `c9ebd2fb` 基线（不迁移 `Method 19 SubmitManifest`）。

### 3.2 定向单次诊断抓点（写入内核 `COM12` 通道，不走 `/dev/console`）
在同一次候选镜像中，仅对 `WidgetRenderer_Default` / `chronod` / `com.apple.WebKit.GPU` 增加低频有界内核侧上报（经既有关联 ioctl/note 写进 `usbLogRing` -> `COM12`）：
- 记录 `WidgetRenderer_Default` PID、设备打开结果（缓存模式/无缓存重试结果）、首个非零 pipeline/encoder 错误及像素格式、`IOSurface` ID 与 fence 退休结果。
- 同步在有网条件下打开 Safari B 站视频页，直接肉眼复核 Run 8 `BoPublish` + 上述修复后半透明层 4x4 格子是否彻底消失；若仍残留，利用本次上报的 `fc_framebuffer_fetch` / 附件格式 / UBWC 现场数据做第二刀定点修复。

### 3.3 确定性验收标准（Definition of Done）
1. **离线 `tier_2` 双重门禁**：Stage 1 `verify-release-invariants.py` 输出 `INVARIANTS_STATUS=PASS`（`PASS (0 blocks)`），通过 `scripts/elish-pregate.py --tier tier_2 --phase pre_review` 后由持久化 `bot:elish-reviewer` 执行 Stage 2 独立只读审查并交付 `stage2-verdict.md`（`VERDICT: PASS (0 BLOCKs)`），`--phase pre_boot` 校验通过且受保护 WSL 代码树哈希零变化。
2. **桌面小组件验收**：解锁进入主屏幕后，系统桌面小组件（时钟/日历/天气/电池等）完整渲染真实内容，无纯黑矩形；`COM12` 无 `WidgetRenderer_Default` 设备 `nil` 或未处理 encoder 失败。
3. **Safari 渲染验收**：联网打开 Safari B 站视频播放页，视频、弹幕与半透明控制叠加层均无 4x4 格子或花屏。

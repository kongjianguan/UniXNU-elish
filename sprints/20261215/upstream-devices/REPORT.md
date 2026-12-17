# SM8250 社区设备上游调查

## 范围与证据基线

- 首轮快照时间：`2026-12-15T13:32:18+00:00`；比较起点：`2026-12-14T15:04:19Z`。来源为 `notes/upstream-github-watch.md` 及 `.local/upstream/watch/2026-12-15T133218-0000.json`、`.local/upstream/watch/2026-12-15T133218-0000.changes.json`。
- 调查对象包括 `elish-XNU/*`、`UniXNU/{GopFramebuffer,AdrenoMetal,ShengUfs,UniXNU-sheng,Ath12kWifi,QcaBluetooth}`、`rui12366B/UniXNU-gts7xlwifi`、`kmu1757/UniXNU-t970`、`wh1stl3/UniXNU-enuma`、`Tlrenhb/UniXNU-enuma`、`DevEslam1/UniXNU-pipa-macos27`、`Lux12138/unixnu-nabu`、`crystalWinter666/UniXNU-elish`、`hpadmx/UniXNU-elish`，重点核对图形、设备服务、存储、音频、WiFi、Bluetooth 与电源相关文件。
- 本地只使用既有 `.local` 只读副本作源码对照。原始基线文件保存在 `.local/upstream/devices/bases/`，未改动共享文件、Git 状态、设备或 Windows，未执行清理。
- 本次只完成 Git 对象、文件内容和补丁应用层面的离线验证，未进行编译、链接或真机运行。

## 已确认的可采用差异

- `elish-XNU/GopFramebuffer` 的 `elish-gpu` 分支提交 `efee2e57a4bd0a694244595c00213e6f92490141`，父提交 `0fcda4f137af70990f01457f53c654dc5725c4ab`，与 `UniXNU/GopFramebuffer` 主分支 `f39d82b40cab5a77c9f54c78585e58a6b46dc28e` 的共同祖先为 `0fcda4f`。该提交为 `NativeGOPPresenter` 增加 `deliveredAt` 与 `expireSwap()`：客户端取走帧后 250 ms 仍未完成时，以 `kIOReturnTimeout` 完成并释放映射，避免后续 offer 永远被拒绝。上游主分支、共同祖先和本地参考的 `NativeGOPPresenter.cpp` 内容一致，SHA-256 均为 `6260912583decf8c4374085c5021cffa2f59898fd5c2873d75871196839dab66`，可独立应用。
- `UniXNU/GopFramebuffer` 开放 PR #16 的头提交 `33e1ccbdc01a468db634ec8f6241743b627ede19`，基线 `f39d82b`，共同祖先为 `f39d82b`。该修改在 `retireSwap()` 因队列头已变化而失败时，清除 `transferred` 并清理已校验请求，避免下一条待处理交换无人唤醒。本地 `run45` 的 `NativeLegacyDisplay.cpp` 同样在 `finishTransfer()` 失败时直接返回并保留 `transferred`，可改写成与本地 `run45` 结构一致的候选补丁。
- `elish-XNU/AdrenoMetal` 的 `elish/local-source` 分支提交 `70e7cb95ad61956b11119271a066e789efab8f6f`，父提交 `85832c3afdbc289f95b1939cd47ef8c33d87d0d5`，相对 `UniXNU/AdrenoMetal` 主分支 `bfb49d4e7230e03898a51dea0d51c2ba79e69645` 有 3 个独有提交，共同祖先为 `85832c3a`。其中 iOS barrier scope 判断已由上游主分支以 `kRenderTargetsScope` 显式放行，fork 则拒绝该位；`supportsExtendedXR10Formats` 在 `bfb49d4` 中仅对名称包含 `Poster` 且不等于 `PosterBoard` 的进程保持原值，`PosterBoard` 已被关闭，候选补丁改为统一关闭。
- `shixiliya1/UniXNU-sheng` 的 `dualboot-unixnu` 分支提交 `f90dcfe413242be06e96e1cecacbead791fda6fe`，父提交 `7b884f22729ac8a2a9cfe11bd564904dde9a9868`，与 `UniXNU/UniXNU-sheng` 主分支 `639d6a008625ea9c47c5f1f59cc43bbc1641c5fb` 的共同祖先为 `1dea4c6533b7d178e31292dac2dd1970ceebf487`。该提交在扫描完成后追加 `APPLE80211_M_SCAN_CACHE_UPDATED`（事件 15），供 `locationd` 及时刷新扫描缓存。本地 `T970WifiNet.cpp` 目前只发送事件 10，可独立补入事件 15 并同步过滤日志。

## 参考项与排除项

- `UniXNU/UniXNU-sheng` 开放 PR #183 的 KTZ8866 `BL_EN`（寄存器 `0x08` 位 6）门控已在本地 `sprints/20261130/hil-run43-daily-fixes/patches/backlight-bl-enable-and-buttons-reliability.patch` 中实现，并覆盖 `ElishBacklight.cpp` 的 `writeEnable` 与休眠切换路径，不重复新增补丁。该 PR 同时包含 `ShengDisplayStandby`、Dual-DSI 低功耗命令、SM8550 PSCI 休眠和 WCN7850 MHI M3，属于 SM8550 设备实现，未作为 elish 补丁。
- `UniXNU/ShengUfs` 开放 PR #18（基线 `c0da442d4ff7fe8c10075dc9b9f802ec8eaf99f9`，头 `18eb14887fbc7a36f5da73207b752e6d444b5b2e`）的 Auto-Hibern8、WB-IS 请求列表一致性和多槽位读取面向 `ShengUfs` 的 SM8550 控制器结构。本地 `ElishUfs.cpp` 使用独立 ABI、持久化存储和 `planUfsSmmuFirmware()`，未直接移植。
- `Tlrenhb/UniXNU-enuma` 的 `ufs-bindings` 分支头 `e6e71f78be51f542188335084a54731521660b86` 相对 `main`（`847daf171498e8810f67069825bf217fc00287f6`）领先 30 个提交；末端提交将 UFS SMMU 计划改为复用 bootloader 已有的 SMR 映射，避免要求新的未门控 context bank。本地 `ElishUfs` 已通过 `planUfsSmmuFirmware()` 复用固件直通映射且不重写 SMMU，该差异对应另一条运行时 context bank 分配路径，列为参考。
- `wh1stl3/UniXNU-enuma` 是独立的社区仓库（GitHub `fork=false`），`main` 头 `eea6bbbcbb522d2ca2506046699a6bb2ca67c10e`，另有两个 `local/bootprogress-*` 分支指向 `36bba759`、`8e506d81`。2026-12-13 的 QCA6390 Wi-Fi（`09d26530dfa5`）、8 颗 CS35L41 与 LPASS 音频（`194c1f380584`）及 SDX55M 基带（`847aa2300711`）在其 README 明确标记为离线主机测试且尚未接入构建，并依赖 enuma 自己的时钟、GPIO、SMMU 与固件拓扑。`27c55bfd1264` 中的 `EnumaGpuStage1.cpp` GMU 地址、SMMU 和缓存修补服务于该单文件首启路径；本地 `Adreno650` 已通过 `NativeAdrenoGmuMemory`、`NativeAdrenoRingCache` 与 `NativeAdrenoMemory` 实现对应保护。`EnumaBattery.cpp` 的 `ExternalChargeCapable` 发布已在本地 `T970Battery.cpp` 存在，KTZ8866 `BL_EN` 也与既有补丁重合，因此不另写补丁。
- `DevEslam1/UniXNU-pipa-macos27` 的 `main` 头 `13ed0feb5ba402dc44a7750718da509a72aecbbe` 合并了 PR #3（WiFi/Bluetooth）并包含 PR #4、#5。其 QCA6390 修改覆盖 `pci_mrrs`、NVM UART/IBS 修补、H4 sleep 字节处理、inbound iATU 32-bit DMA window、S2CR cache 属性和 audio DSP/CoreAudio 插件；本地 `T970WifiStack.cpp` 使用私有 SMMU context bank 和 IOVA 映射，`T970Bluetooth` 已使用带 IBS/H4 处理的 `QcaBluetooth`，这些改动的硬件布局和传输层前提不同，列为参考。
- `rui12366B/UniXNU-gts7xlwifi` 的本地参考头为 `88b34f97100a01aab4ea6b86dc9c748b2114c382`，其 `NativeGOPPresenter.cpp` 已包含 250 ms 的 `expireSwap()` 逻辑，是 `elish-XNU/GopFramebuffer@efee2e57` 的上游来源；本轮未发现需要另写补丁的独立增量。
- `Lux12138/unixnu-nabu` 的 `main` 头 `156163f72d19d61173d4b3c8f59715cb07724d60` 最近提交集中在文档和构建说明，没有发现适用于 elish 的驱动修复。`crystalWinter666/UniXNU-elish`（`main` `fdf81eaa`、`format2-device` `244061c3`）与 `hpadmx/UniXNU-elish`（`master` `3481d725`）均早于本地基线。`FFT-infra/UniXNU-sm8250-common` 的 `gmu-freq` 相对主分支 ahead 0、behind 2，基点为 `52bab45dde057f053c47ab4b73166f34b4e42678`，无独有修复。
- `kmu1757/UniXNU-t970` 的 `main` 头为 `638dbdaa20c7560c82e239909f819b4d9d227cab`，本轮记录了其提交位置，未提取出独立候选补丁。
- `UniXNU/AdrenoMetal` 开放 PR #87、#88、#90 的内容已在本地 `drivers/AdrenoMetal/bridge/metal-adreno-upstream.patch` 覆盖；`elish-XNU/Adreno650` 的 owned-coherence 标志已存在于本地参考 `NativeAdrenoUserClient.cpp` 与 `NativeAdrenoABI.h`，未生成重复补丁。

## 最新复核

- 复核时间 `2026-12-15T17:19:07Z`。目标社区仓库自首轮快照后没有新增提交：`elish-XNU/GopFramebuffer` 的 `elish-gpu` 仍为 `efee2e57`，`elish-XNU/AdrenoMetal` 的 `elish/local-source` 头为 `a8fd84de`（候选 0003 取自其历史提交 `70e7cb95`），`shixiliya1/UniXNU-sheng` 的 `dualboot-unixnu` 头为 `75a62e3b`（候选 0004 取自其历史提交 `f90dcfe4`），`wh1stl3/UniXNU-enuma` 为 `eea6bbbc`，`DevEslam1/UniXNU-pipa-macos27` 为 `13ed0feb`，`Lux12138/unixnu-nabu` 为 `156163f7`，`rui12366B/UniXNU-gts7xlwifi` 为 `88b34f97`。
- `UniXNU/GopFramebuffer` PR #16 仍为 open、未合并、mergeable clean；4 个候选补丁的基线 SHA-256、补丁 SHA-256 与全部 dry-run 重新验证通过，固定上游仍缺少 0001、0003、0004 的对应改动。XR10 条件说明已按源码修正，补丁内容未变化。

## 候选补丁与验证

本轮写入 4 个独立候选补丁，全部以对应来源仓库、提交、父提交、目标文件和基线 SHA-256 标注：

- `patches/0001-gop-presenter-expire-undelivered-frame.patch`：来自 `elish-XNU/GopFramebuffer@efee2e57`，目标为 `NativeGOPPresenter.cpp`，基线 SHA-256 为 `62609125...`。在 `UniXNU/GopFramebuffer@f39d82b` 基线和本地参考副本上执行 `patch --dry-run`，退出码均为 0。
- `patches/0002-gop-display-clear-transferred-after-retire-failure.patch`：由 `UniXNU/GopFramebuffer#16` 的 `33e1ccbd` 适配到本地 `run45` 的 `NativeLegacyDisplay.cpp`，基线 SHA-256 为 `bd66d12d...`。在 `run45` 基线、`periph` 副本及路径模式 `patch -p1 --dry-run` 下验证，退出码均为 0。
- `patches/0003-adrenometal-withhold-xr10-for-posters.patch`：来自 `elish-XNU/AdrenoMetal@70e7cb95`，仅提取对 `bfb49d4` 仍有差异的 XR10 无条件关闭改动，目标文件 SHA-256 为 `faf1a90e...`。文件和路径模式 dry-run 退出码均为 0。
- `patches/0004-t970-wifi-post-scan-cache-updated.patch`：由 `shixiliya1/UniXNU-sheng@f90dcfe4` 适配到本地 `b27` 的 `package/T970WifiNet.cpp`，基线 SHA-256 为 `0f32ed57...`。文件和路径模式 dry-run 退出码均为 0。

`manifest.json` 记录全部基线文件、来源关系、补丁 SHA-256、验证命令与排除项。两处写入目录当前共 26 个文件或符号链接，普通文件逻辑字节合计 2,346,845 字节，`du -sk` 分别为 52 KiB 与 2,292 KiB，合计 2,344 KiB，低于 20 MiB 上限。未执行编译、链接或真机测试，补丁仅完成离线源码比对和 dry-run 验证。

# 储存空间统计残余取证

## 真机归档结论

证据来自 `.local/gfx-hil/capacity-04-inspect/013.txt`、`.local/gfx-hil/capacity-04-inspect/storage-events.jsonl`、`.local/gfx-hil/capacity-03/storage-events.jsonl` 和 `.local/gfx-work/storage-driver/` 中已有的 21H461 反汇编。

- 根卷 `/dev/disk3s1` 总容量 `3,303,014,400` 字节，普通空闲 `116,633,600` 字节，普通已用 `3,186,380,800` 字节。根卷的 `NSURLVolumeAvailableCapacityForImportantUsageKey` 为 `83,219,285,923` 字节，大于根卷总容量，根卷占位模型因此得到负占用。
- Data 卷 `/dev/disk1s1` 总容量 `91,268,055,040` 字节，普通空闲 `80,418,578,432` 字节，普通已用 `10,849,476,608` 字节。重要用途可用量为 `83,219,285,923` 字节，按它计算的已用量为 `8,048,769,117` 字节，两者相差 `2,800,707,491` 字节。
- 服务日志记录 `App Sizer diskUsed:3186380800`，该值等于根卷普通已用，同时记录 Data 卷 `totalPurgeableDataSize:2778990235`。随后把 `diskUsed` 限制到 `1,073,741,824`，并把 purgeable 调整到 `2,112,638,976`，二者之和仍然等于根卷普通已用。该日志直接证实根卷已用与 Data 卷可回收量发生了混算。
- 应用统计为 `totalAppSize=0`、`totalVisibleAppSize=0`、`totalHiddenAppSize=0`、`unreportedSize=0`，可见应用数量为 `0`。归档没有非零应用样本，无法验证真实应用分类和共享容器归属。
- `spaceattributiond` 记录 `/` 的已用空间 `3,172,610,048` 字节。该值与根卷 `ATTR_VOL_SPACEUSED` 一致，比根卷普通总量减普通空闲少 `13,770,752` 字节。
- `/private/preboot` 属于 `bindfs`，设备路径为 `/private/var/ngpu/preboot`，总容量等于 Data 卷的 `91,268,055,040` 字节，普通空闲为 `80,481,591,296` 字节，普通已用为 `10,786,463,744` 字节，重要用途可用量为 `0`。原生 `_STSizeOfSystemVolume` 会累加 `/`、`/private/preboot` 和 `/private/var/.overprovisioning_file`。在当前设备上把 bindfs 当作独立卷累加，会得到 `13,959,073,792` 字节系统占用，超过 Data 卷重要用途口径的已用量。
- `/private/var/.overprovisioning_file` 在两次采集日志中都不存在，读取物理大小失败。
- `capacity-03` 与 `capacity-04` 的 `CloneTreeWalker` 日志都为 `purgeableClonesSize = 0 totalClonesSize = 0`。
- 共享组日志记录 `group.com.apple.stocks`、`group.com.apple.Maps`、`group.com.apple.tips`、`group.com.apple.stocks-news`、`group.com.apple.newsd` 的缓存大小大于现有数据大小。两次采集合计报告缓存大小 `3,809,280` 字节，说明 `groupContainerURLs` 存在实际条目。

## 复原的原生归属规则

- `StorageSettingsUI` 的 `StorageDataAppsWrapper updateApps:` 会创建 `com.apple.fakeapp.System` 与 `com.apple.fakeapp.SystemData`。`SystemData` 使用总已用量减去应用合计与系统占用。
- `StorageUI.StorageGaugeView.init` 在分类合计与可用量之和不等于总容量时，把可用量修正为 `capacity - categories`。系统、系统数据、应用合计和 Data 卷已用量必须采用同一口径。
- `STStorageDataManager` 通过 `STStorageDataManager.applicationRecords` 的 `groupContainerURLs` 收集共享组路径，同时排除 `group.com.apple.FileProvider.LocalStorage`。只有一个用户可见归属应用时，该组计入这个应用。没有用户可见归属应用时，该组计入第一个归属应用。多个用户可见应用共同使用时，原生实现会创建共享数据伪应用，避免把同一个组重复计入多个应用。
- `STSizeVector` 的 `userTotal = fixed + docsAndData`，`dynamic = docsAndData + purgeable`。`fixed:dynamic:purgeable:` 会从 `docsAndData` 中扣除 `purgeable`。当前补丁把容器测量值直接加入 `dataSize`，没有逐应用计算 purgeable。
- 原生 `StorageDataManager` 还会处理 PluginKit 容器、外部媒体数据以及 `fixClonesInPhotosAndMessages:` 的克隆修正。当前补丁没有覆盖这些来源。

## 残余补丁内容

补丁文件为 `StorageUsage-residual.patch`，目标为 `drivers/AdrenoMetal/bridge/StorageUsage.h`。该补丁没有应用到受控源码树，`patch --dry-run -p1` 返回 `0`。

- Data 卷总量与普通空闲继续通过 `getattrlist` 读取，同时通过 `/private/var` 读取 `NSURLVolumeAvailableCapacityForImportantUsageKey`。当重要用途可用量大于总容量时直接返回错误。`diskUsed` 改为 `total - importantAvailable`。
- 新增 `readSystemUsed`，对 `/` 读取 `ATTR_VOL_SPACEUSED`。读取失败时按照原生 `_STVolumeSize` 的第二个分支使用根卷总量减根卷普通空闲。系统占用只统计根卷，跳过 bindfs 别名 preboot 和 Data 卷上的 `.overprovisioning_file`。
- 结果新增 `com.apple.fakeapp.System`。`SystemData = max(0, used - apps - system)`，当应用与系统之和超过 Data 卷已用量时记录错误并把 `SystemData` 置零。
- 应用归属新增 `LSApplicationRecord.groupContainerURLs`。共享组路径经过 `/private/var` realpath、Data 设备号、目录类型和已测量路径集合过滤。扩展应用并入父应用分组后，当共享组只归属一个应用分组时计入该应用；存在多个归属应用分组时保留在 `SystemData`，避免重复计入，也避免在未验证页面名称映射时写入未知伪应用键。

## 离线模型

以 `capacity-04` 的 Data 卷真实数值和应用统计 `0` 为输入：

- 当前头文件模型：已用 `10,849,476,608` 字节，显示 `10.85 GB/92 GB已使用`，容量条可用 `81.15 GB`，系统分类为 `0`，`SystemData = 10,849,476,608`。
- 只补系统分类且保留普通空闲：已用仍为 `10,849,476,608`，系统为 `3,172,610,048`，`SystemData = 7,676,866,560`，容量条仍为 `81.15 GB`。
- 只改重要用途可用量且缺少系统分类：已用 `8,048,769,117`，`SystemData = 8,048,769,117`，系统分类仍为 `0`，容量条为 `83.95 GB`。
- 残余补丁模型：已用 `8,048,769,117`，系统 `3,172,610,048`，应用 `0`，`SystemData = 4,876,159,069`，分类合计等于 Data 卷已用量，显示 `8.05 GB/92 GB已使用`，容量条可用 `83.95 GB`。
- 展示容量按 `ceil(91,268,055,040 / 1,000,000,000)` 得到 `92 GB`，比卷总容量多 `731,944,960` 字节。容量条可用量由 `92,000,000,000 - diskUsed` 计算，包含这部分向上取整余量。

## 剩余验证项

- 受控头文件没有改动，补丁没有编译，也没有生成镜像。
- Preferences 中的真实 `LSApplicationRecord` 数量与非零应用分类尚未采集。
- 唯一归属共享组、多归属共享组保留在 `SystemData` 的页面显示结果尚未验证。
- PluginKit 容器、外部媒体数据和 Photos/Messages 克隆修正尚未纳入补丁。
- 归档中的克隆总量全部为 `0`，跨路径 APFS 克隆去重缺少真机样本。
- `StorageUI.Volume.defaultUserVolumePlaceholder` 仍读取根卷 `/`，页面首次加载占位阶段可能短暂显示旧口径；钩子更新后的页面需要实际确认。
- `systemDataDetails` 尚未生成，System Data 明细行仍然为空。
- 页面标题、容量条、System 行以及写入与释放 256 MiB 后的刷新尚未在真机验证。

## 复验入口

- `python3 -B sprints/20261215/storage-settings/residual.py > sprints/20261215/storage-settings/residual.json`
- `patch --dry-run -p1 < sprints/20261215/storage-settings/StorageUsage-residual.patch`
- `python3 -B sprints/20261215/storage-settings/recompute.py > sprints/20261215/storage-settings/recompute.json`

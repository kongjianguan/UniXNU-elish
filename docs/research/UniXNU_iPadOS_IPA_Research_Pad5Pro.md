# UniXNU 移植版 iPadOS：IPA 安装机制与小米平板 5 Pro 调研汇总

> 调研日期：2026-12-14\
> 移植更新：2026-12-16\
> 目标读者：维护 UniXNU 私有派生仓库的开发者\
> 目标设备：小米平板 5 Pro（需进一步确认 Wi-Fi / 5G 型号）\
> 目标：参考公开实现，评估 IPA 安装支持的架构、依赖、验证点与移植工作量。

---

## 0. 执行摘要

1. **先确认设备代号。** 小米平板 5 Pro Wi-Fi 对应 `elish`；小米平板 5 Pro 5G 对应 `enuma`。普通小米平板 5 是 `nabu`，不是 Pad 5 Pro。三者不可仅凭商品名互换设备树、UEFI、分区或内存参数。
2. **最接近目标设备的公开参考是 `hpadmx/UniXNU-elish` 和 `wh1stl3/UniXNU-enuma`。** 两个仓库都以 Snapdragon 870 / SM8250-AC 为基础，但公开资料显示它们的硬件 bring-up 阶段、验证证据和缺项不同。
3. **UniXNU 公开的 AppSync 参考实现来自 `sheng`（小米平板 6S Pro，SM8550）iPadOS 27.0.1。** 官方安全文档说明其将 AppSync Unified 的安装验证与 FrontBoard 启动处理机制应用于用户应用包，并配套 XNU 侧的运行时信任登记。截至 2026-12-16，本仓库已完成 `elish` 的 `21H461` 用户态组件、内核信任登记与调试镜像打包，宿主机测试、完整内核构建、镜像回读和 WSL 源码/XNU 输入校验均通过；真机启动、安装、应用启动和重启后的行为仍需通过 HIL 门禁验证。
4. **AppSync 与 FairPlay 砸壳是两件事。** AppSync 处理安装/签名策略，不负责解密 FairPlay 加密的 App Store 可执行文件，也不提供 App Store 账户授权。加密 IPA 不能因为安装限制放宽就自动变成可运行的明文程序。
5. **对私有派生仓库，建议把工作拆成独立层：** IPA 容器解析与 MobileInstallation 流程、安装时签名修复策略、FrontBoard 启动策略、XNU/AMFI 运行时信任登记、entitlements 与资源封套保留、Data 卷持久化、兼容性和回归测试。不要把 `sheng` 的设备补丁整包照搬到 SM8250 设备。

## 1. 设备身份：Pad 5 Pro 的型号分流

| 产品 | 代号 | SoC | UniXNU 参考 | 备注 |
|---|---|---|---|---|
| 小米平板 5 Pro Wi-Fi | `elish` | Snapdragon 870 / SM8250-AC | [hpadmx/UniXNU-elish](https://github.com/hpadmx/UniXNU-elish) | 官方设备索引将其列为 Pad 5 Pro Wi-Fi。 |
| 小米平板 5 Pro 5G | `enuma` | Snapdragon 870 / SM8250-AC | [wh1stl3/UniXNU-enuma](https://github.com/wh1stl3/UniXNU-enuma) | 官方设备页为 Pad 5 Pro 5G。 |
| 小米平板 5（非 Pro） | `nabu` | Snapdragon 860 / SM8150 | [Lux12138/unixnu-nabu](https://github.com/Lux12138/unixnu-nabu) | 已有更深入的桌面 bring-up 记录，但硬件不同。 |

**设备代号确认优先级：** Android 原系统的设备属性、fastboot product、原厂 DT/DTBO 与设备铭牌/连接规格。不要仅根据 ROM 的设备名称推断。

### 1.1 `elish` 公开状态

`hpadmx/UniXNU-elish` README 将仓库标记为 pre-dump 完成态（记录日期 2026-10-23）。README 声明：

- 设备目标为 Pad 5 Pro Wi-Fi / `elish` / SM8250-AC。
- `scripts/check-elish.py` 当时报告 0 error / 2 TODO。
- 尚待实机测量的值包括 `[userdata] first_lba/last_lba` 和 `[payload] dram_size`。
- 仓库 README 明确说该状态**还不能直接构建出可烧写产物**，缺少 UEFI 侧 `elishPkg` 与固定的构建树。
- README 还说明 `elish` 是 6/8 GiB 机型，不能照抄 12 GiB 参考设备的 DRAM bank 总量。

参考：
- https://github.com/hpadmx/UniXNU-elish
- https://github.com/UniXNU/UniXNU/blob/main/docs/zh/devices/elish.md
- https://unixnu.com/zh/devices/elish

### 1.2 `enuma` 公开状态

`enuma` 当前官方设备页链接到 `wh1stl3/UniXNU-enuma`。页面的格式 2 移植记录仍把配置、CPU/中断、内存/DMA、存储/根卷、显示、输入、GPU、网络、音频、电源和镜像组装等多个区域标为 `planned`；固件与启动区域标为 `implemented`，但该标签不等于整个 iPadOS 已完成。

该仓库 README 的最新记录（2026-12-13）报告：在真实 UFS 持久根卷上首次进入 iPadOS 17.7.11 锁屏；但 `hid-binding` 仍是 stand-in，因此尚不能触控，且记录明确表示阶段不提升。此前的 CoreServices / `installd` / SpringBoard 日志也显示启动链仍在逐项排障。应把这视为“已到锁屏的阶段性设备证据”，不能描述成可正常交互的完整桌面。

同一设备索引还保留 `Tlrenhb/UniXNU-enuma` 作为较早的 pre-dump/骨架参考；如果研究仓库历史，应将其与当前官方索引指向的 `wh1stl3` 仓库区分开。

参考：
- https://unixnu.com/zh/devices/enuma
- https://github.com/wh1stl3/UniXNU-enuma
- https://github.com/Tlrenhb/UniXNU-enuma （较早的 pre-dump/骨架仓库）

### 1.3 `nabu` 的参考价值与边界

`nabu` 是普通 Pad 5（SM8150 / Snapdragon 860），不是 Pad 5 Pro。公开仓库报告已达到可交互 SpringBoard/Home Screen 桌面里程碑，并记录了 UFS 根卷、触摸、显示/GPU 等实现；但公开 README 也列出持久化 Data、Wi-Fi、音频、电源管理等限制。它适合参考 UniXNU 的格式 2 设备仓库组织、日志采集、构建链、UEFI 与用户态 bring-up 的分层方式，不适合直接复制 SM8250 的板级寄存器、DT、驱动或内存参数。

参考：
- https://github.com/Lux12138/unixnu-nabu
- https://github.com/zzweiqing/UniXNU-nabu

---

## 2. UniXNU 项目与值得对照的仓库

### 2.1 核心仓库

| 仓库/文档 | 用途 | 参考价值 |
|---|---|---|
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | 主框架、构建工具、OS profiles、组件/feeds、补丁和设备索引 | 先理解当前格式 2 工作流和上游接口。 |
| [UniXNU Technical Reference](https://unixnu.com/zh/reference/) | 技术文档索引 | 查找修改位置、操作流程和验证方法。 |
| [设备配置](https://unixnu.com/zh/reference/configuration) | `board.toml`、`local.toml`、`unixnu.local.toml`、profile 合并规则 | 适合确认配置来源、覆盖顺序与 `status --json`。 |
| [完整性与启动策略](https://unixnu.com/zh/concepts/security) | trust cache、AMFI、代码签名、用户应用安装 | AppSync 研究的核心官方文档。 |
| [UniXNU-nabu](https://github.com/Lux12138/unixnu-nabu) | Pad 5 / SM8150 设备仓库 | 参考较完整的设备仓库结构、构建/日志和桌面 bring-up。 |
| [UniXNU-elish](https://github.com/hpadmx/UniXNU-elish) | Pad 5 Pro Wi-Fi / SM8250-AC | 目标型号最直接参考。 |
| [UniXNU-enuma](https://github.com/wh1stl3/UniXNU-enuma) | Pad 5 Pro 5G / SM8250-AC | 同 SoC 的另一目标型号参考。 |

### 2.2 同 SoC / 相近设备参考

- [reAAAq/UniXNU-umi](https://github.com/reAAAq/UniXNU-umi)：小米 10，SM8250 系列参考。应优先阅读其验证记录和不可复用项，不要复制板级分区 LBA、DRAM 容量、PMIC、电源、触摸或显示参数。
- [ht94911/UniXNU-cas](https://github.com/ht94911/UniXNU-cas)：小米 10 Ultra / SM8250 参考，适合研究 UEFI/菜单与同 SoC bring-up 的经验。
- [UniXNU-pipa](https://github.com/UniXNU/UniXNU-pipa)：Pad 6 / 相关 SoC 设备仓库参考；以仓库当前 README 的验证状态为准，不要把未实机运行的配置视为已验证。
- [Project Silicium](https://github.com/Project-Silicium)：UEFI/固件生态参考；固件侧依赖和设备适配仍需按目标板核实。

### 2.3 读仓库时的原则

1. 先读目标设备仓库的 `README`、`board.toml`、`porting.toml`、`configs/`、`patches/`、`drivers/`、`dts/` 与日志记录。
2. 检查上游提交 pin、子模块 gitlink、构建器版本和组件来源；不要用上游 `main` 随意替换仓库锁定版本。
3. 对每个数值记录来源、设备型号、内存容量、验证方式和验证日期。
4. 将证据分为 `source-derived`、`host-built`、`device-booted`、`device-function-tested`；不要把代码存在或 CI 成功当成设备验证。
5. 修改前保存当前可启动镜像、原始分区信息、Data seed 和完整启动日志；不要把试验性镜像直接刷写到关键分区。

---

## 3. IPA 安装相关机制：必须拆开理解

### 3.1 四个不同问题

| 层 | 解决的问题 | 不解决的问题 |
|---|---|---|
| IPA 解包/容器处理 | 读取 IPA ZIP、Payload、Info.plist、签名资源等 | 不解除 FairPlay 加密。 |
| 安装服务（MobileInstallation / installd） | 安装、校验、落盘、更新应用包 | 不自动让加密的 Mach-O 可执行文件变成明文。 |
| 代码签名与 AMFI / trust cache | 决定可执行代码能否被映射、加载和执行 | 不替代 App Store 账户授权，也不解密 FairPlay。 |
| FrontBoard / SpringBoard 启动策略 | 决定已安装应用能否进入启动流程 | 不修复 CPU 架构、私有 API、缺失 entitlement 或 DRM 兼容问题。 |

### 3.2 普通 IPA、未签名 IPA、砸壳 IPA

- **普通开发者 IPA：** 可能是开发/Ad Hoc/企业签名或其他构建形式；能否安装取决于签名、profile、entitlements、系统版本与设备兼容性。
- **未签名/伪签名 IPA：** 可能需要安装时签名修复与系统信任策略配合；“安装成功”不代表可执行代码一定能通过 AMFI 或正常启动。
- **砸壳 IPA：** 通常指 FairPlay 加密的可执行文件已在合法运行环境中被解密并重新封装；它仍可能需要有效代码签名/信任处理。
- **FairPlay 加密 IPA：** 仅放宽安装签名策略并不会解密其中的可执行文件。

### 3.3 UniXNU 官方 AppSync 参考实现

UniXNU 官方《完整性与启动策略》文档明确记录：在 **sheng 的 iPadOS 27.0.1（24A446）运行环境**中，将 AppSync Unified 的安装验证与 FrontBoard 启动处理机制应用于所有用户应用包。文档说明：

- 新增应用和更新版本不需要逐个加入 bundle ID 白名单，也不需要每次重新构建启动镜像。
- 通过 MobileInstallation 安装 IPA，示例安装入口为设备端 `/usr/libexec/unixnu-appinst`。
- 安装 hook 先调用原始验证器；原始验证拒绝时，在 installd 进程内的内置 ldid 组件对安装副本处理签名。
- 文档描述会保留 entitlements、重建资源封套、移除过期 provisioning profile，再次验证；原始 IPA 不被修改。
- FrontBoard 处理用户应用目录树，覆盖安装暂存目录、嵌套 Framework 与应用扩展。
- 配套 `sheng-appsync-user-trust.patch`：在签名结构验证后、原始 AMFI 签名回调前，将用户应用 CodeDirectory 哈希登记到运行时 trust cache；条目在本次启动期间保留，重启后在代码映射时重新登记。
- 通过 `payload.runtime.appsync = true` 选择功能；文档也记载 `--kernel-arg appsync=0` 可禁用。
- 官方明确写明：**该方案不提供 FairPlay 解密或 App Store 账户授权**；应用仍需兼容目标 iOS 环境。

官方文档：
- https://unixnu.com/zh/concepts/security
- https://github.com/akemin-dayo/AppSync （AppSync Unified 上游）

**适用范围：** 本节记录 sheng 的公开参考实现。`elish` 的移植内容、构建方式和当前验证状态见 3.4；`enuma` 尚未在本仓库范围内集成和验证。

### 3.4 elish 21H461 移植实现与验证状态

本仓库参考 sheng 与 UniXNU 公共 `scripts/appsync/`，已经完成以下接入：

- 用户态运行组件位于 `scripts/appsync/`，包括 `UniXNUAppSync.dylib`、`libunixnu-ldid.dylib`、`unixnu-appinst`，以及从 `21H461` 原始文件重新签名并修改依赖的 `installd`、MobileInstallation helper 与 SpringBoard。安装校验与 FrontBoard 信任 hook 覆盖 `/private/var/` 和 `/var/` 下的用户 `.app` 树，排除 `/private/var/staged_system_apps`。签名修复保留 entitlements、重建资源封套、递归处理 `PlugIns`、`Extensions` 与嵌套 Framework，拒绝加密 Mach-O 与越界符号链接。
- 内核补丁 `scripts/wsl/patches/elish-appsync.patch` 在 `ubc_cs_blob_add` 完成签名结构校验后，把用户代码的 CodeDirectory 哈希登记到 engineering trust cache；每次启动最多 65536 个条目，锁内去重，登记失败会拒绝映射。`load_machfile` 会清除用户 `.app` 主可执行文件的 platform 状态。启动参数 `appsync=1` 安装 `/private/var/ngpu/appsync` 并挂载 `/usr/lib`、`/usr/libexec`、MobileInstallation helper 与 CoreServices 四个联合视图；全部组件可见后才设置运行就绪状态。`native_gpu_addon_prepare` 在 `appsync=1` 时会单独安装 NGPUADD2 负载中的 AppSync 文件，不依赖 `gpu-addon=1`；`appsync=0` 或未设置时保持原始行为。
- 构建脚本 `scripts/build-appsync-hil.sh` 与 `scripts/wsl/pack-appsync.py` 把 54 个 AppSync 运行文件合并进既有 NGPUADD2 addon，把最终 6 个签名文件的 CDHash 写成新的 version 2 trust cache 模块，并写入 `appsync=1`。打包器保持原有 81 个 addon 条目和原有 7 个 trust 模块字节不变，随后重新解包核对内核哈希、BootShim+UEFI、启动参数、addon、trust cache 与镜像大小。

2026-12-16 的验证结果：

- 宿主机集成测试 `python3 -B scripts/appsync/tests/run.py --output .local/appsync-test` 通过。测试覆盖 60 次 hook 选项切换、65536 条信任登记上限与并发去重、IPA ZIP 路径和大小限制，以及从真实源码构建的 ldid 对无签名包、嵌套组件、CMS 转 ad-hoc、entitlements、双架构 Mach-O、并发修复、越界符号链接和加密代码的处理。
- 完整内核构建成功，内核 SHA-256 为 `566300f8f1a4d82dcaf0f128cb43881cb60618193090c1f69f2e3bf046ca340c`。最终调试镜像位于 `.local/images/as1/as1-appsync-debug-hil.img`，SHA-256 为 `6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be`，大小 199,307,264 字节，不超过 195 MiB 上限。
- WSL 上 `scripts/wsl/verify-elish-source.sh` 在更新后的源码树上通过，输出 337 行文件摘要；`scripts/wsl/verify-xnu-inputs.py` 对最终镜像清单通过，共记录 81 个 XNU 补丁，`elish-appsync` 位于额外输入列表，镜像 SHA-256 与内核 SHA-256 和清单一致。
- 最终镜像回读确认 135 个 addon 条目，其中 54 个为 AppSync 文件；trust cache 从 7 个模块增加到 8 个模块，新增模块包含 6 个最终签名文件的 CDHash；`unixnu.toml` 的 xnu 启动参数包含且仅包含一个 `appsync=1`，同时保留原有 `gpu-addon=1`。Mac 本地 `scripts/appsync/verify_final.py` 校验镜像 SHA-256、大小、运行报告摘要、CDHash 列表和 addon 条目全部通过。

尚未验证的部分：

- 本任务没有执行真机临时启动。真机验证需要先取得对应镜像的 HIL `pre_boot` 放行，再检查 `[appsync-runtime] ready=1`、`[appsync-trust]` 登记日志、IPA 安装日志、SpringBoard 启动结果以及重启后的再次登记。当前不能声称真机安装与启动已经通过。
- FairPlay 加密应用仍会被拒绝，App Store 账户授权与购买校验不由本功能提供。
- 运行组件输入只固定到 iPadOS 17.7.11 `21H461`；其他 iPadOS 版本需要重新确认系统二进制摘要、符号和 ABI。

### 3.5 AppSync 配置字段的含义

UniXNU 设备配置文档说明，设备通过 `[payload.runtime] appsync = true` 和匹配的内核补丁启用 AppSync 适配层。配置只是选择开关，不是独立功能实现；若没有对应运行时组件、安装 hook、FrontBoard 逻辑和 XNU 补丁，单独添加 TOML 字段不会产生完整能力。

参考：https://unixnu.com/zh/reference/configuration

---

## 4. 对私有派生仓库的实现拆分建议

建议把研究结果整理成若干可独立 review、可单独回滚的模块，避免一次性引入整套设备特定补丁。

### 4.1 安装路径

研究并记录以下链路在目标 iPadOS build 上的真实调用关系：

1. 用户态入口与参数验证。
2. IPA ZIP 结构检查、路径规范化、压缩炸弹/路径穿越防护。
3. MobileInstallation 请求与 installd 生命周期。
4. 原始安装验证调用及错误分类。
5. 应用副本签名/资源封套处理的输入输出边界。
6. 安装暂存目录、最终容器目录与 Data 卷持久化。
7. 安装完成后的 bundle 注册、图标服务和应用数据库更新。

优先研究 UniXNU `scripts/appsync/` 及其 README/测试（若在你检出的版本中存在），并以官方安全文档描述的接口为准。不要只根据命令名猜测服务内部行为。

### 4.2 启动与信任路径

把下列问题分开验证：

- 可执行文件签名结构是否可解析。
- CodeDirectory 页哈希是否匹配实际 Mach-O 页面。
- entitlement blob 是否保留且结构有效。
- 资源封套与嵌套 Framework 是否一致。
- AMFI 对主程序、Framework、dylib、extension 的检查是否走相同路径。
- trust cache 登记时机是否晚于结构验证、早于代码映射/签名回调。
- 登记是否有锁、去重、容量上限和错误回滚。
- 用户应用进程是否仍按第三方应用身份运行，而非错误继承平台二进制身份。
- 重启后是否按预期重新登记，避免留下不一致的持久状态。

**安全边界：** 不应为了“能启动”而跳过签名结构、资源封套、可执行页哈希或 entitlement 格式验证。研究目标应是可审计、最小范围、失败关闭的开发/测试安装机制，避免把系统整体安全策略无差别关闭。

### 4.3 测试矩阵

建议建立独立测试应用（自有源码、自签测试包），覆盖：

| 测试用例 | 验证点 |
|---|---|
| 正常开发签名 IPA | 原生安装路径未被破坏。 |
| 无签名测试 IPA | 安装副本处理与启动信任链是否一致。 |
| 伪签名测试 IPA | 签名结构、entitlements 与资源封套校验。 |
| 过期 profile 测试包 | profile 清理/拒绝逻辑和错误报告。 |
| 带嵌套 Framework 的应用 | 嵌套代码签名与加载路径。 |
| App Extension | 扩展注册、签名和启动。 |
| 同 bundle ID 更新版本 | 更新、回滚、数据保留。 |
| 并发安装 | installd hook、锁、缓存去重和竞态。 |
| 错误/截断/恶意 ZIP | 路径遍历、解压限制、失败清理。 |
| 重启后再次启动 | trust cache 生命周期和持久化一致性。 |
| 禁用 AppSync 配置 | 原生策略恢复、无残留状态。 |

所有测试均建议使用自有测试应用与测试数据。对于 App Store 应用，应遵循授权和平台条款；不要把绕过购买授权、账号授权或 FairPlay DRM 当作 AppSync 的功能。

---

## 5. 对 elish / enuma 的移植风险清单

| 风险点 | 为什么重要 | 需要的证据 |
|---|---|---|
| XNU 版本/补丁基线不同 | AMFI 内部函数、结构体和调用时机可能变化 | 精确 XNU commit、补丁上下文、符号/反汇编确认。 |
| OS build 不同 | MobileInstallation、installd、FrontBoard 实现可能变化 | IPSW build、系统二进制版本与符号信息。 |
| AMFI 策略差异 | 平台代码策略、trust cache 路径可能不同 | 目标设备启动配置、ADT、内核配置与日志。 |
| 4 KiB/16 KiB 页粒度 | CodeDirectory 哈希页与内核页大小可能不同 | 官方 `native-4k-signature-hash-cache` 说明及目标内核实测。 |
| Trust cache 实现差异 | 动态登记接口可能受平台/补丁约束 | 目标 XNU 的接口、锁与容量限制。 |
| Data 容器路径差异 | 安装 hook 和 FrontBoard 需要覆盖正确的用户应用目录 | 实机目录、容器数据库、安装暂存路径。 |
| CPU 架构 | 应用可能只有 arm64e 或包含目标不支持的二进制 | IPA 内 Mach-O slice、最低系统版本。 |
| GPU/Metal/图形能力 | 安装成功不代表游戏/图形应用能运行 | Metal 能力、GPU 驱动、图形 API 兼容性。 |
| 网络/DRM/反作弊 | 联网游戏可能依赖设备身份、TLS、反作弊或服务端策略 | 应用自有测试、网络日志与服务端许可。 |
| 设备树与内存 | 错误的 DRAM/分区参数可能导致启动或数据损坏 | 逐机测量，不复制其他设备 LBA/DRAM 值。 |

### 5.1 不要照搬的东西

- 不要把 sheng（SM8550）板级驱动、PMGR、UEFI、DRAM、分区 LBA、内存映射复制到 SM8250。
- 不要把 nabu（SM8150）的触摸、GPU、UFS、DTS 和电源参数直接复制到 elish/enuma。
- 不要将 12 GiB 设备的 DRAM bank 总量用于 6/8 GiB Pad 5 Pro。
- 不要把 host build 成功、QEMU 测试成功或 UEFI 菜单出现当成 iPadOS 用户态已验证。
- 不要在未备份 Android 数据和恢复路径的情况下写入 userdata 或改动分区表。

---

## 6. 建议的调研/开发顺序

### 阶段 A：锁定硬件和软件基线

- 确认 `elish` 还是 `enuma`。
- 记录 RAM 容量、面板/触摸变体、UFS 型号、DTB/DTBO 版本。
- 固定 UniXNU 主仓、设备仓、UEFI 仓、EDK2/Mu、XNU 与组件的 commit。
- 保存原始启动链、分区表和设备日志。

### 阶段 B：建立最小应用安装基线

- 先证明系统原生 MobileInstallation 能安装并启动一个自有、正常签名的测试 IPA。
- 验证 Data 卷持久化、应用容器创建、SpringBoard 注册、重启后仍可启动。
- 在没有改变 AMFI 策略前记录基线日志与失败码。

### 阶段 C：研究 AppSync 适配层

- 对照官方 sheng AppSync 文档与 `scripts/appsync/README.md`、测试和补丁。
- 为每个 hook 建立调用链图：原始验证器 → 适配层 → 安装副本处理 → 再验证 → 容器注册。
- 单独审查 FrontBoard 与 XNU trust-cache 补丁。
- 将设备无关逻辑与 sheng 专用实现分离；为 SM8250 建立独立适配层。

### 阶段 D：测试和回归

- 先用自有测试 IPA，逐项执行测试矩阵。
- 对安装失败、启动失败、签名错误、entitlement 错误、容器路径错误分别记录。
- 测试并发、升级、卸载、重启和禁用功能。
- 保存每次 kernel/payload/boot image 哈希与对应日志。

### 阶段 E：发布前审查

- 确认功能默认关闭或受明确配置控制。
- 明确标注仅在已验证 OS build/设备型号上的支持状态。
- 检查日志不泄露账户 token、设备唯一标识或应用私有数据。
- 提供安全回滚方案与原始系统恢复路径。

---

## 7. 建议的仓库文档结构

可将研究内容拆成私有仓库中的独立文档：

```text
research/
  unixnu-upstream-map.md
  device-identity-elish-enuma.md
  appsync-architecture.md
  mobileinstallation-callgraph.md
  frontboard-launch-policy.md
  amfi-trust-cache-notes.md
  ipa-test-matrix.md
  compatibility-matrix.md
  evidence-log.md
```

每条实验记录建议至少包含：

```text
日期：
设备代号 / RAM：
OS version / build：
UniXNU commit：
Device repo commit：
UEFI / EDK2 commit：
XNU source commit：
测试 IPA（自有测试包）SHA-256：
操作步骤：
预期结果：
实际结果：
日志路径：
镜像 SHA-256：
验证级别：host / QEMU / device boot / function tested
回滚方式：
```

---

## 8. 参考链接索引

### UniXNU 官方

1. UniXNU 主仓库：https://github.com/UniXNU/UniXNU
2. 技术参考：https://unixnu.com/zh/reference/
3. 完整性与启动策略：https://unixnu.com/zh/concepts/security
4. 设备配置：https://unixnu.com/zh/reference/configuration
5. Pad 5 Pro Wi-Fi / elish：https://unixnu.com/zh/devices/elish
6. Pad 5 Pro 5G / enuma：https://unixnu.com/zh/devices/enuma
7. sheng / Pad 6S Pro：https://unixnu.com/devices/sheng-4545189wj
8. enuma 当前仓库的设备实机记录：https://github.com/wh1stl3/UniXNU-enuma

### 设备仓库

8. elish：https://github.com/hpadmx/UniXNU-elish
9. enuma：https://github.com/wh1stl3/UniXNU-enuma
10. nabu：https://github.com/Lux12138/unixnu-nabu
11. nabu（另一维护仓库）：https://github.com/zzweiqing/UniXNU-nabu
12. umi：https://github.com/reAAAq/UniXNU-umi
13. cas：https://github.com/ht94911/UniXNU-cas
14. pipa：https://github.com/UniXNU/UniXNU-pipa
15. Project Silicium：https://github.com/Project-Silicium

### AppSync / 相关机制

16. AppSync Unified：https://github.com/akemin-dayo/AppSync
17. UniXNU AppSync 源码目录（若当前分支保留此路径）：https://github.com/UniXNU/UniXNU/tree/main/scripts/appsync
18. Apple Platform Security：https://support.apple.com/guide/security/welcome/web
19. Apple Code Signing Services（概念背景）：https://developer.apple.com/documentation/security/code_signing_services

### IPA / 逆向工具（仅作原理与兼容性参考）

20. frida-ios-dump：https://github.com/AloneMonkey/frida-ios-dump
21. dumpdecrypted：https://github.com/stefanesser/dumpdecrypted
22. IPA-Extractor：https://github.com/albinteng/IPA-Extractor
23. Decrypta：https://github.com/pwnapplehat/Decrypta

这些工具多数以真实 iOS 设备/特定 macOS 环境为前提；它们不是 UniXNU Pad 5 Pro 的即插即用砸壳方案。具体支持情况以各仓库当前 README、release 和 issue 为准。

---

## 9. 本次调研中的更正与未确认事项

- 早先对话曾把 `elish` 和 `enuma` 的型号对应关系说得不够严谨。当前 UniXNU 官方设备页将 **elish 列为 Pad 5 Pro Wi-Fi，enuma 列为 Pad 5 Pro 5G**；请以设备实际代号为准。
- `sheng` 仍是公开的 AppSync 参考实现。本仓库已为 `elish` 的 iPadOS 17.7.11 `21H461` 移植 AppSync，并完成宿主机测试、完整内核构建、镜像回读与 WSL 源码/XNU 输入校验；截至 2026-12-16 尚无 `elish` 真机安装与启动证据，`enuma` 仍未集成该适配层。
- 早先提到的部分工具版本、GUI 功能和兼容性没有在本次调研中逐项重新验证；请以项目当前 README/release 为准。
- `elish` 的公开 README 仍标记为 pre-dump 阶段且不能直接构建可烧写产物；`enuma` 截至 2026-12-13 已报告首次到达锁屏，但触控仍未完成，其他系统区域也仍有 `planned` 状态。必须逐项区分 host 与 device 证据。
- 任何 IPA 的安装成功都不能证明其 FairPlay 已解密；任何砸壳结果也不能证明其签名、entitlements、系统 API、GPU 或联网服务兼容。

**结论：** 本仓库已完成 `elish` 的 `21H461` AppSync 移植、运行组件构建、内核补丁集成与调试镜像打包校验。后续工作是通过 HIL 门禁完成真机启动、安装、启动应用与重启后的验证，并对正常签名 IPA 的原有安装路径执行回归测试。

# Elish DATA 与 APP 离线准备

2026 年 11 月 30 日。目标基线为 Run 5b，Xiaomi Pad 5 Pro `elish`，iPadOS `17.7.11 (21H461)`。DATA 离线回归通过，跨重启验收尚缺终态及采集证据。APP 已生成经解包校验的 arm64 ad-hoc IPA，设备安装所需的 Apple 签名资料待提供。本次只读取 WSL 构建依赖和既有归档，所有新文件均位于本目录，平板访问和 Fastboot 调用均为零。

## DATA 存储窗口与防护

Run 5b 使用 `data-persist=2`。`ElishUfs.cpp` 接入 `PersistentStore.h`，后者使用 `StoreBounds.h` 控制物理窗口。DAG 引用的 `PersistOverlay.h` 由核心 `drivers/RamBlock/` 提供，管理覆盖层的头部、位图和数据页。设备树的七个审计输入逐项匹配 Run 5b 源码清单。头文件通过只读 SSH 从 Run 5b 构建树提取，构建树与核心树的 SHA-256 均与本机副本一致。  
[源码清单](../hil-run5b-full/review-input/source.sha256) · [驱动入口](../audio-lowlatency/work/source/drivers/ElishUfs/ElishUfs.cpp#L1835) · [持久化实现](../audio-lowlatency/work/source/drivers/ElishUfs/PersistentStore.h#L177) · [覆盖层源码](evidence/PersistOverlay.h) · [头文件来源](evidence/header-origin.sha256)

| 核查项 | Run 5b 数值 |
| --- | --- |
| LUN 和物理块 | LUN `0`，每块 `4096` 字节 |
| `userdata` 范围 | `[0x290000, 0x1d387fa]`，末块等于 GPT 最后可用 LBA |
| SHNGROOT 镜像长度 | `9,455,951,872` 字节，`2,308,582` 块 |
| 前缘保护区 | `[0x4c39e6, 0x4c3de5]`，`1024` 块 |
| 可写窗口 | `[0x4c3de6, 0x1d383fa]`，两端均包含，`25,642,517` 块，`105,031,749,632` 字节 |
| 窗口容量 | `97.818439` GiB，串口按整数计算显示 `97.81GiB` |
| 后缘保护区 | `[0x1d383fb, 0x1d387fa]`，`1024` 块 |
| 覆盖层 | 头部 `1` 块、位图 `680` 块、`85 GiB` 数据 `22,282,240` 块，共 `22,282,921` 块 |
| 已分配覆盖层末块与余量 | `0x1a0408e`，其后窗口内余 `3,359,596` 块，约 `12.816 GiB` |

- **边界与写入。** `tailWindow()` 使用 `userdata.first + ceil(SHNGROOT.imageBytes / 4096) + 1024` 和 `userdata.last - 1024`，并校验最后可用 LBA、容量和溢出。相对地址、主机提交和实际 UTRD 命令分别验证范围。每次 `WRITE(10)` 限 `1–32` 块，允许普通写入或 FUA。`SYNCHRONIZE CACHE(10)` 需要显式的 `1–65535` 块范围且关闭 IMMED。其他 LUN、跨界请求和未列入许可的修改命令均被拒绝。窗口在该设备的 `userdata` 内，由启动时的布局推导。审批时需要用本机基线和已登记的窗口比对。  
  [窗口及命令许可](../audio-lowlatency/work/source/drivers/ElishUfs/StoreBounds.h) · [写入及同步提交](../audio-lowlatency/work/source/drivers/ElishUfs/RootCommands.h#L300)
- **GPT 保护。** `RootLayout.h` 校验主 GPT 头与条目 CRC、可用范围、条目重叠及唯一 `userdata`。`prepareStoreLayout()` 要求 `READ CAPACITY(10)` 的块长为 `4096`，LUN 末块与备份头 LBA 一致，再读两份 GPT。两份头分别验证 CRC、互指 LBA、可用范围、磁盘 GUID 和条目几何，两份条目数组分别重算 CRC。启用窗口前再次校验，后续检查检测到变化即清空传输层的写入许可。驱动比较的是这次启动的基线，保护 MBR、哨兵及原厂分区抽样仍需用外部采集的原始字节做前后比对。  
  [主 GPT 与 SHNGROOT](../audio-lowlatency/work/source/drivers/ElishUfs/RootLayout.h#L73) · [主备 GPT 校验](../audio-lowlatency/work/source/drivers/ElishUfs/PersistentStore.h#L28)
- **同步与复用。** `SHNGDATA` 头部绑定 85 GiB 展开种子 `c3aa26adf7d9db39d982e423f845658657ed83bca619b56e3b823a3a703166ba`，打包种子的 SHA-256 单独核对。驱动只允许全零头部初始化，有效同源头部复用，错误种子、损坏头部和 `data-reset` 被拒绝。缓存模式先同步数据页，再提交位图，再次同步后才报告刷写完成。  
  [磁盘头和种子门槛](../audio-lowlatency/work/source/drivers/ElishUfs/PersistentStore.h#L177) · [覆盖层缓存顺序](evidence/PersistOverlay.h)

### 离线回归与实录复核

```sh
python3 -B verify_data.py audit
python3 -B verify_data.py reboot ../hil-run4-wifi/run-output ../hil-run5b-full/run-output
```

1. `audit` 复算源码清单、头文件、候选镜像、内核、发布配方、引导配置及打包种子的 SHA-256。复用 `verify-b2-persist.py` 的 `audit_args()` 与 `audit_kernel()` 核对 943 字节引导参数、`data-persist=2`、300 秒看门狗、Mach-O `NOUNDEFS`、零未定义符号、零 DIT 指令及持久化入口符号。完整上游入口另负责打包，对应 Run 5b 已存档的 479 项发布预检。  
   [上游验证器](../audio-lowlatency/work/source/scripts/verify-b2-persist.py) · [Run 5b 发布预检](../hil-run5b-full/stage1.log)
2. 脚本用 Clang 和 UBSan 运行仓库现有的 85 GiB 稀疏文件回归，使用 Run 5b 的 `StoreBounds.h` 和归档 `PersistOverlay.h`。检查首末 LBA 命令许可、零长度和跨界拒绝、错误 LUN、UNMAP 和 FORMAT UNIT 拒绝、受限同步范围。对实际文件写入覆盖层的首末数据页，刷写后关闭、重新打开，读回两页和位图，再核对 LBA `0`、`1`、SHNGROOT 首块、前缘最近一块及后缘全部 `1024` 块的哨兵。两次运行均通过，JSON 逐字节相同。此回归验证地址许可和文件上的关闭重开，实际 UFS 缓存、掉电及整个前缘的设备原始字节属于后续实测。  
   [回归源码](../audio-lowlatency/work/source/drivers/ElishUfs/tests/PersistentStore.cpp) · [离线审计回执](evidence/data-audit.json)
3. Run 5b 的 COM12 实录第 90–91 行记录 `gpt=0`，CRC 为主头 `2cccf200`、条目 `3f34116b`、备份头 `2f1d9e00`。第 103–104 行记录两个根卷发布为只读。第 108 行记录 `seed=match header=reuse-existing-store generation=1`。第 973 行记录 `sync-ok writes=1662 flushes=256`，即本归档最后一次可见的同步计数。三条 `gpt-check` 记录都在最初写入前。日志有 `t=297`，缺少终态 GPT 和 `data=4/0 state=2 … errors=0`。  
   [Run 5b 串口记录](../hil-run5b-full/run-output/usb-live.log#L90) · [最后可见同步](../hil-run5b-full/run-output/usb-live.log#L973) · [看门狗附近记录](../hil-run5b-full/run-output/usb-live.log#L3369)
4. 使用不同镜像的 Run 4 与 Run 5b 实录复跑 `reboot`，两轮都观察到代数 `1` 和原覆盖层复用。两次复跑均返回 `1`，回执逐字节相同。终态串口、同一镜像的两轮采集、完整写入跟踪与文件读回证据仍待补齐；本机已验证现有归档会被严格验收拒绝。  
   [跨重启归档复核](evidence/data-reboot-archive.json)

### 跨重启验收清单

以下清单对应未来已获授权的采集，`reboot` 命令只读本地文件。

1. 在写入前确认设备与镜像 SHA-256。离线核对 4 KiB 块长、磁盘 GUID、主备 GPT 及条目范围。读取保护 MBR、主备头与条目、SHNGROOT 首块及两侧各 `1024` 块的原始字节，记录采样 LUN、起始 LBA、块数与 SHA-256。已有边界哨兵通过只读采样比较。原厂分区抽样以核实的 GPT 清单为准，两个启动周期使用相同的采样清单。
2. 使用同一已核验的 Run 5b 镜像，记录两次独立启动。每轮保存完整 `usb-live.log`，获取所有写入和同步命令地址及完成状态，直至终态 `gpt-check`。要求两份 GPT 校验成功、写入与同步计数匹配、两个根卷只读，以及 `data=4/0 state=2`、`present>0`、`errors=0`。采集写入后的同一批保护区摘要，保留实际来源。
3. 在 `/private/var` 的同一 APFS Data 卷保存本轮唯一的测试标记并完成刷写。保存测试标记、合法配对记录与 InstallProbe 标记的内容摘要。第二次启动重新读取三个标记、核验配对会话并记录应用显示“已读回上次保存的应用数据”。应用会在文件缺失时重新写入同一条固定文本，所以需要保留界面结果来区别这两种情况。
4. 每次启动的目录保存 `usb-live.log`、`ufs-commands.csv` 和 `receipt.json`。CSV 表头为 `op,lun,lba,blocks,fua,status`，其中修改类命令为 `WRITE10` 或 `SYNC10`，`lun` 为十进制 `0`，`lba` 用 `0x` 十六进制或十进制，`blocks` 为十进制，`fua` 为 `0` 或 `1`，完成状态为 `ok`。任何其他修改命令或失败行会让验收退出。现有 Run 5b 串口提供累计计数，完整 CSV 需要另行采集。
5. `receipt.json` 记录 `serial`、`image_sha256`、`serial_sha256`、`trace_sha256`、不同的 `boot_id` UUID，以及 `data_volume` 对象的 `uuid`、`mountpoint`、`fs` 和布尔值 `read_write`。`protected_before` 与 `protected_after` 均为 SHA-256 映射，至少包含 `protective_mbr`、`primary_gpt_header`、`primary_gpt_entries`、`backup_gpt_header`、`backup_gpt_entries`、`shngroot_manifest`、`front_guard`、`rear_guard`。`markers` 包含 `data_marker`、`pair_record`、`installprobe_marker` 三个内容摘要。`installprobe_result` 按实际界面记录为 `wrote-and-read` 或 `read-existing`。配对记录原件留在授权的采集环境。
6. 运行 `python3 -B verify_data.py reboot <第一次启动归档目录> <第二次启动归档目录>`。脚本核对串口与命令跟踪文件的 SHA-256，检查终态日志、命令范围、代数、卷 UUID、四份采样摘要、三个标记以及第二次启动的应用读回状态。两次启动的签收文件源自现场读回和只读采样。当前尚无完整采集组合用于运行成功分支。

## APP 编译、打包和验证

`InstallProbe.m` 是一个 UIKit 应用。首次启动原子写入 `Documents/elish-probe.txt`，内容为 `ElishInstallProbe v1\n`，随后逐字节读回。后续启动读取原文件。使用原始 `Info.plist`，bundle ID 为 `local.elish.InstallProbe`，版本 `1.0 (1)`，设备族 `[2]`，部署目标 `17.0`。  
[应用源码](../../team-20261130/usb-apps/InstallProbe.m) · [应用属性](../../team-20261130/usb-apps/Info.plist)

本机 macOS 为 `27.0.1 (26A434)`，活动开发目录为 `/Library/Developer/CommandLineTools`，Apple Clang 为 `21.0.0 (clang-2100.3.34.2)`。`xcrun --sdk iphoneos --show-sdk-path` 找不到已注册的 iPhoneOS SDK，实际构建显式使用项目归档中的 `iPhoneOS17.5.sdk`。本机钥匙串有 **0 个有效代码签名身份**，未找到 Apple Development 或 Apple Distribution 证书，也未在常用的用户描述文件目录和项目归档中找到 iOS `.mobileprovision`。因此使用 `codesign --sign - --timestamp=none` 生成本地 ad-hoc 签名。签名结果显示 `Signature=adhoc`，包内无 `embedded.mobileprovision`。

```sh
python3 -B build_ipa.py
python3 -B build_ipa.py --verify artifacts/ElishInstallProbe-adhoc.ipa
shasum -a 256 -c SHA256SUMS
```

脚本以 iOS 17.0 为部署目标，使用 ARC 和 UIKit/Foundation 编译，转换 `Info.plist` 后对 `.app` 签名并打包到 `Payload/ElishInstallProbe.app/`。脚本从 IPA 解包，核对 ZIP CRC、文件清单和权限、plist、`arm64` 的 `MH_EXECUTE`、`LC_BUILD_VERSION` 的 `IOS / 17.0 / SDK 17.5`、动态链接及 `codesign --verify --strict`。主程序 CDHash 为 `ecbd82469cd9a0c7aeeec619b0851f34ec72ad2b`。两次独立构建及一次独立解包检查通过。  
[构建脚本](build_ipa.py) · [构建回执](evidence/app-build.json) · [独立解包回执](evidence/app-verify.json)

### 补齐 Apple 签名与 UDID

1. `USB0` 验收后，确认目标仍报告 `iPad7,1 / 17.7.11 / 21H461` 且配对会话可用。通过 Finder 或 Xcode 的设备界面取得系统实际报告的 **UDID**，复查重启后稳定。`551038f4` 是本项目记录的设备序列号。然后在 Apple Developer 的 Devices 登记该 UDID。
2. 用团队注册显式 App ID `local.elish.InstallProbe`。使用 Apple Development 签名身份及其私钥，创建 iOS App Development profile 并选择该设备。使用 Apple Ad Hoc 分发时，选择同团队的 Apple Distribution 签名身份及其私钥，再生成包含该设备的分发 profile。profile 和证书均由 Apple 签发。
3. 下载 profile 后用 `security cms -D -i "$PROFILE"` 检查字段。`Platform` 包含 `iOS`，`ExpirationDate` 在有效期内，`ProvisionedDevices` 包含实际 UDID。`TeamIdentifier` 和 `Entitlements.com.apple.developer.team-identifier` 与签名团队相符，`Entitlements.application-identifier` 对应 `ApplicationIdentifierPrefix` 加 `local.elish.InstallProbe`，`DeveloperCertificates` 包含实际签名证书。由 Xcode 生成签名 entitlement，保持开发或分发的 `get-task-allow` 与 profile 一致。本应用无需额外 capability。
4. 在 Xcode 建立 iPad UIKit 应用目标，复用现有 `InstallProbe.m` 和 `Info.plist`，保留 iPad 设备族、iOS 17.0 和 arm64，选择上述 Team、签名身份和 profile，归档并通过面向登记设备的方式导出 IPA。核对内嵌 profile、Apple 签名、授权与包 ID。设备提示时完成 Developer Mode 的系统确认，再在具备持久化 Data 的目标设备上取得安装 `Complete`、首次写入和重启读回记录。本次留存的是无设备安装授权的离线 IPA。  
   [Apple TN3125](https://developer.apple.com/documentation/Technotes/tn3125-inside-code-signing-provisioning-profiles) · [查找 UDID](https://developer.apple.com/documentation/xcode/locating-device-identifiers) · [注册设备](https://developer.apple.com/help/account/devices/register-a-single-device/) · [开发描述文件](https://developer.apple.com/help/account/provisioning-profiles/create-a-development-provisioning-profile/) · [Ad Hoc 描述文件](https://developer.apple.com/help/account/provisioning-profiles/create-an-ad-hoc-provisioning-profile/)

## SHA-256

| 交付文件 | SHA-256 |
| --- | --- |
| [InstallProbe arm64 Mach-O](artifacts/ElishInstallProbe) | `b5ed72167c0fbae563caa1a2f82bfab00acfd9ef337dabeea1d9ed9e135902fd` |
| [InstallProbe ad-hoc IPA](artifacts/ElishInstallProbe-adhoc.ipa) | `7d0bbf522a8a80346ffabca2e96ad2278d33a561bc80088571cd507376eb6570` |
| [DATA 验证脚本](verify_data.py) | `7f2cfd0b207437c6dab920b77db5060c8c26e4a22c7c6575bd7d51aa3b095ecc` |
| [APP 构建与验证脚本](build_ipa.py) | `a8b1a5178d4444c42d08b4175c2a525245e98c8fe2c97235480428e011531cf1` |
| [DATA 审计回执](evidence/data-audit.json) | `bcb782852906206ae61cf2f4f6047f05966607cb9848a6d61835cc774b0e0470` |
| [DATA 跨重启归档复核](evidence/data-reboot-archive.json) | `cd978a8bdf2347ca22ec36c8ea60543b3649fc93aa03836e7a2da28e9016dcd5` |
| [APP 构建回执](evidence/app-build.json) | `27feb59bb43f07e529ae3acabfb5c5c43770b3644278f3109de55d7e40e4143d` |
| [APP 解包回执](evidence/app-verify.json) | `b87237f690fb9e789b497c80fcb30772119abfb734eb166cfa6e128d99c5a9e6` |
| [Run 5b PersistOverlay.h](evidence/PersistOverlay.h) | `090b8e97cfc056619ab8621d8f4b5e7e20025753d29f958a42a4cdaf0b832b2d` |

| Run 5b 归档输入 | SHA-256 |
| --- | --- |
| 候选镜像 | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| 链接内核 | `938d8ca8eb38c5e3048eb307bfec7c2e1cd53de7b4c2aa389e1ea81dcb72af74` |
| 发布配方 | `793bb7f744b613ba8e93ae94a64a05c8f6e02d58b8a454191c95bdeab4321d21` |
| 打包的 Data 种子 | `5b220d2a15a1b21a945b00fc2513ed4e01f3386e6b58007457548d8d98298bb6` |
| 串口归档 | `b132f35075ccb3e2218c8480703775f62c216ea5968e41556410461685a987f9` |

[完整交付校验清单](SHA256SUMS) · [扩展 DAG](../dag-next-venus-periph/NEXT_DAG_PLAN.md#L131) · [存储与 IPA 方案](../../b27-research/elish_safe_persistent_data_and_ipa_plan.md) · [USB0 与 APP 归档](../../team-20261130/usb-apps/README.md)

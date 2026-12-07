**核验记录**
- `sha256-manifest.txt` 共 101 项，`shasum -a 256 -c` 返回 0，全部为 `OK`。
- `-debug-hil.img` 摘要为 `d8af37f1bb7e5ee54c15ede9828992b8a7d74002012e77252b6aec493cb52888`，`-nodog.img` 为 `fe7e8c5f158a27e5dac2918a0dabf296bdb5ef1576451baf9297c1b75accb138`。两者与 `images/pack-receipt.json`、两份 `build-receipt-*.json` 及两份 `preflight-*/report.md` 完全一致。
- 两个镜像均为 199,307,264 字节，小于 201,326,592 字节上限。Android 头为 `ANDROID!`、页大小 4096、`kernel_size=2,170,247`、`ramdisk_size=197,132,288`。镜像布局计算为 `4,096 + 2,170,880 + 197,132,288 = 199,307,264`。
- ESP 偏移为 2,174,976，长度 197,132,288 字节。直接切取后的 SHA-256 分别为 `de74dd14af5ad2e4e5a66c4bc7d4d90403c25ded5a7550e08bf68df27b6819d0` 与 `05a0b1e147cf538e26cd3e7a9440dac6c41622d29243d2fa67fb2a795b98b2fd`，与 `images/pack-receipt.json` 一致。FAT 引导扇区显示 `ELISHESP`、FAT32、每扇区 512 字节、总扇区 385,024。
- `images/fat-inventory.json` 的文件级内容比较显示，两份 ESP 唯一差异为 `EFI/UniXNU/unixnu.toml`。该文件对比仅有 `args` 一行不同：调试镜像为 `elish-gui-probe-seconds=600`、`elish-debug=1`；普通镜像为 `elish-gui-probe-seconds=0`、`elish-debug=0`。两者均含 `elish-hil-run=b2da7a000000042a`，启动参数字符串长度分别为 971 与 969 字节，均不超过 1000 字节。
- 载荷摘要交叉核验通过：`kernel.macho` 为 `318411d66378b53d0e03c7477da523b962d919366262c89a16204c72117f1708`，`kernel.macho.gpuaddon` 为 `d9a149df049821e88455a8b247e99c214b4dabcef6953977db669947a6e95ca0`，`kernel.macho.trustcache` 为 `af8a6d0cc5ec896bc5873d491f98db64b1dc8b3223192c31b2fa06466c512144`，`release-recipe.toml` 为 `e563a5eba2eef5a4f7293693901873bb96899e11f522da875d0f2562d1c4a938`。脚本、打包收据和两份预检报告中的对应值均一致。
- `signed/adrenoprobed` 的 SHA-256 为 `27ed5bf3d488e3728ffab9c21989cc72673252eada1bc794898a786444fc5dfd`，CDHash 为 `310966096c2df8beeb4e1008efec5dbf94d1672e`；`signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 的 SHA-256 为 `bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f`，CDHash 为 `fbc86af0192f79fc99b39a7aea9dcba09b7da9c1`。两个 CDHash 均在 `images/kernel.macho.trustcache` 的 7 个版本 2 模块中检出。
- `NativeAdrenoMetal.bundle` 的二进制与本地历史副本逐字节一致，SHA-256 与 CDHash 均匹配 Run 40 记录。Run 40 内核构建收据的文件 SHA-256 `05f9566749468bd0467a80d036c438f9246cdfefe6a8305c5c9567a0b3405007` 也与当前 `evidence/kernel-build-receipt.json` 一致。
- `inputs/native-elish-debug-clear-migration.patch` 的 SHA-256 为 `1503736396637e863bb018b8dcf312220ba67d4ea149b0d7ea0ba1eb384cbf11`。`sources/NativeElishDebug.mm` 的 SHA-256 `c47a6dedb94d7c12fadc75fc2ae0935d8c927a4ae03f1b7ad243b36ca811264f` 与 `evidence/adrenoprobed-patch-chain-check.txt` 一致。
- `sources/NativeElishDebug.mm:1170` 的 `clear-migration` 分支仅在 `count == 1` 时进入，写入 `com.apple.migration`、用户 `mobile`、键 `LastSystemVersion=21H461`，随后同步并调用 `_CFPreferencesFlushCachesForIdentifier`。该私有符号在 21H461 CoreFoundation 中为外部导出符号。
- `force-migration` 与 `clear-migration` 都使用 `dispatch_once` 保护动态解析结果。反汇编确认两处调用 `_dispatch_once`，回调分别执行 `dlopen` 与 `dlsym`；`clear-migration` 在调用前检查 `flushFn` 是否为空。静态变量只初始化一次，未发现每次调用新增分配、竞态写入或未释放对象。
- `execute` 仅由 `request` 调用，`request` 仅由 USB 或 TCP 调试服务器调用。调试服务器只在 `nativeElishDebugStart()` 返回真后启动；`enabled()` 要求启动参数中存在精确的 `elish-debug=1`。普通镜像的启动参数为 `elish-debug=0`，因此 `clear-migration` 在普通镜像中不可达，也不存在开机自动调用路径。
- `signed/adrenoprobed` 的代码签名有效，CodeDirectory 页偏移为 12，对应 4096 字节页。授权集合为 `no-container`、`AGXDeviceUserClient` 与三项 logging 权限，授权文件的 SHA-256 `c46c91acb87e76a72cf2426f47a91460a6310d341bf4c09439c993b5161d2b1e` 与本地历史基线副本逐字节一致，未发现新增授权。
- `preflight-debug-hil/report.json` 与 `preflight-nodog/report.json` 均为 `verdict: PASS`、`blocks: 0`，各含 708 项 `PASS`。protected 收据中的工作树 HEAD、干净状态、核心 diff 与 staged diff 均匹配约定值。`mounts-stage1.txt` 等挂载收据显示两个受保护工作树均为 `ro`。Stage 1 后构建目录占用 12,177,072,128 字节，低于 15 GiB 配额。
- 本次审计为只读文件核验，未执行设备启动或释放镜像写入。

**判定**

VERDICT: PASS (0 BLOCKs)
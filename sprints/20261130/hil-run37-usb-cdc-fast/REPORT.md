# Run 37：USB CDC 调试通道提速与 adrenoprobed 截图内存修复

2026 年 12 月 5 日，小米平板 5 Pro（elish，SM8250，iPadOS 17.7.11 21H461），设备 `551038f4`。

## 修改内容

### 1. `drivers/UsbCdcAcm/QcomDwc3.cpp` 与 `QcomDwc3.h`

`kDmaTxBytes` 由单个 512 字节包提升为 16 KiB，`usb_cdc_write()` 一次最多接收 16 KiB 并放进同一块 DMA 缓冲，单个 DWC3 TRB 承载多个 512 字节高速包。零长度包只在整次写入已被完整取走、并且长度正好是 `bulkPacket` 整数倍时补发一次，取代了过去每个 512 字节包都补一次的做法。链路建立时把实际速度与包长写进串口日志（`[c3-usb] link speed=... bulk_packet=...`）。`QcomDwc3.h` 新增 `ELISH_USB_DMA_BYTES = 32 * 1024` 和 `ElishUsbCdcConfig.dma_bytes`，启动时校验该字段必须等于 32 KiB。

### 2. `drivers/ElishUfs/ElishUfs.cpp`

USB DMA 分配由 4096 字节改为 32 KiB，并在分配后用 `getPhysicalSegment` 校验起始地址是 4096 的整数倍、连续长度不少于 32 KiB。新增 `prepareUsbDmaWindow()`：读取 SMMU 的 IDR0/IDR1/IDR2 校验寄存器布局与地址位宽，按 SMR 找到 stream 0x0000 的匹配槽，读取 S2CR 的类型与上下文编号，确认上下文编号在上限内，写入 `SCTLR.M=0` 并回读确认，再确认 `CBA2R` 的 VA64 位（bit 0）为 1，最后打印槽号、S2CR、CBAR、CBA2R、SCTLR、FSR 以及 `dma_bus` 到 `dma_bus+32768` 的完整区间。任何一步不满足都会记录 `[c3-usb] error=...` 并放弃 USB 通道，不再默认 SMMU 已就绪。缓存清理使用完整的 32 KiB。调试接收缓冲由 256 字节改为静态 4 KiB，响应缓冲由 256 字节改为静态 16 KiB；发送内层循环上限由 8 次提高到 64 次；有进展时 `IODelay(50)`，完全空闲时 `IOSleep(2)`。

这条路径使用 SMMU stage 1 旁路：上下文银行的 `SCTLR.M=0`，`CBA2R[0]=1` 提供 64 位旁路，因此总线地址就是控制器使用的地址，32 KiB 窗口由 `dma_bus` 到 `dma_bus+32768` 直接覆盖，没有显式 IOVA 页表。新增的检查正是确认这三点（旁路已关闭翻译、地址位宽覆盖整个窗口、VA64 已置位）成立。

### 3. `NativeElishDebug.mm`（adrenoprobed）

`kResponseChunk` 由 8192 改为 12000：Base64 后约 16000 字节，加帧头后小于 16384 字节的单次 TX 窗口，同时小于 `elish_dbg.py` 的 `MAX_RESPONSE = 20480`，协议保持兼容。USB TX 的 `EAGAIN` 退避由 10000 微秒改为 500 微秒，空闲接收轮询由 10000 微秒改为 2000 微秒。`captureScreen()` 改为 `deflateInit` 加 64 KiB 分块的流式 `deflate`，压缩完成后立即 `raw.clear(); raw.shrink_to_fit();`，去掉过去同时持有 3.07 MiB 原始位图与 3.07 MiB `compressBound` 缓冲的峰值。

## 补丁与产物

| 文件 | 路径 | SHA-256 |
|---|---|---|
| USB CDC 提速补丁 | [usb-cdc-fast.patch](usb-cdc-fast.patch) | `23df40359107c2847a377806c2af5c02b0bb4684e4eb2912cea39cacf1d2f617` |
| adrenoprobed 补丁 | [native-elish-debug-usb-fast.patch](native-elish-debug-usb-fast.patch) | `face5b0ac8447ed38438009cae4955114adc006d3c5a5d1d25b303b60e420c2d` |

补丁后的源文件：`ElishUfs.cpp` `9cfda82ec235cc52f210e8813421962fc0b75dfab24780336ce51604e2fa5add`，`QcomDwc3.cpp` `d37b8978a09c4289ed779e9dc1dcc52b68d3382b11ce8f7aa6e319463c59b9ac`，`QcomDwc3.h` `b57cf00c8b8477e756fa5ea2648ea771473eafa26532cd3cd251f9d6bc99aee0`，`NativeElishDebug.mm` `6a2b105e3876cc48af50c7bc0b683ed2132452870118f36d2234f5ca09b35d4f`。

## 构建与门禁

内核从 Run 27 的 `kernel.run27.unstripped` 重新链接：替换 `libShengUfs.a` 与 `libUsbCdcAcm.a` 为本轮重新编译的归档，`libT970Wifi.a` 保留 Run 29 已验证归档 `13ecbfd4317d7bf0c7d04f1b884b41686f65b14c12361286efde2c37691b358d`，其余输入沿用 Run 26 与 Run 30 的重建归档，未携带 Run 36 的 NativeAdrenoMemory 实验。30522 个函数参与比较，尺寸变化的函数全部落在本轮重新编译的两个 USB 目标文件与 Wi-Fi 目标文件内。

| 项目 | SHA-256 |
|---|---|
| 候选镜像 | `3cf4045e38a7a74336e340bd69282cc1839c46e6ea2256c5da30358049786d88` |
| 候选内核 | `c41689ad08615d4ef0de708e8a5a2d3efd20edc944cedab487f753424d4a8fb9` |
| 未剥离内核 | `bdb88e6593841d1a4f5de4706e91aafcc6621041ccd5c4ccf40b1501ba0229ff` |
| 配方 | `4111a51282a110110032a658c059546413b0a13eff5bf60dc6a2f6ee55465a52` |
| Run 26 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| Run 26 基线内核 | `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09` |
| libShengUfs.a | `77464a3eaf8d3637a71ec73bff5b40eda14916f49ba36070cf968d34d9cc50c3` |
| libUsbCdcAcm.a | `36a91e13c6f4a932b2f5acf3ed83bdcaa17c142ce2957f3ad67e03633a550ebb` |
| adrenoprobed（签名后） | `0a8cf1654f15ee0f4b5925fb8b5b8234569fa1d14968b312148a21ae6a625223` |
| adrenoprobed cdhash | `bb40bc55f22856a89fb603fc6be295dfa80b0a0d` |

Stage 1 由 `verify-release-invariants.py` 返回 `PASS (0 blocks)`，没有阻断项。Stage 3 在两次临时启动之前都复核了镜像、基线、配方、内核、`build-receipt.json`、`preflight/report.json` 与两棵受保护源码树，全部一致。快速迭代层级适用：改动只涉及 USB 调试通道、Wi-Fi 归档复用与调试守护进程，没有持久 Data 分区写入、UFS 存储、PMIC、电源轨或 PCIe 改动。

## 实机结果

两次临时 `fastboot boot`，均使用临时 `fastboot boot`，没有 `fastboot flash`。第一次启动完成全部 USB CDC 测量并抓取 `.tracev3`；第二次启动用于补测局域网 `EDB2` 传输（第一次启动在 USB 测量后立即发送重启，未能在同一启动窗口内并行完成局域网测量）。

USB 链路：`[c3-usb] link speed=high bulk_packet=512`，即 USB 2.0 高速、512 字节包。

| 测量项 | 传输 | 载荷字节 | 秒 | 吞吐 |
|---|---|---|---|---|
| `ping` 往返 | USB CDC | 52 | 中位 0.0665 | 中位 66.5 ms |
| `screenshot --scale 4` | USB CDC | 406979 | 0.847 | 480.5 KB/s |
| `screenshot-crop 0 0 512 512` | USB CDC | 259319 | 0.7211 | 359.6 KB/s |
| `screenshot --scale 2` | USB CDC | 1495217 | 2.1027 | 711.1 KB/s |
| `cat` 5.8 MiB `.tracev3` | USB CDC | 5808824 | 12.841 | 452.4 KB/s |
| `ping` 往返 | 局域网 EDB2 | 52 | 中位 0.0064 | 中位 6.4 ms |
| `screenshot --scale 2` | 局域网 EDB2 | 1494330 | 0.7641 | 1.96 MB/s |

同样的读取代码换成 64 KiB 读缓冲与 10 毫秒超时后，USB 侧 `cat` 为 0.562 MiB/s，`screenshot --scale 2` 为 0.676 MiB/s，与上表同量级，说明瓶颈在设备侧每帧的处理节奏，不在主机读取循环。

`adrenoprobed` 在 USB 侧 `scale 2` 前后进程号都是 58，在局域网侧 `scale 2` 前后也都是 58，两次 `scale 2` 都没有被 Jetsam 终止，截图内存修复在两种传输上均成立。

串口日志抓取的 `.tracev3` 为 `/private/var/db/diagnostics/Persist/000000000000006f.tracev3`（5,808,824 字节，修改时间 1796437044），`timesync/` 目录含 `0000000000000002.timesync`（4096 字节）与 `.migrated`。串口日志中没有 panic，也没有 `[c3-usb] error=...` 或 `[usb-dbg] cmd err` 记录；`[c3-usb] stop tx_bytes=... drops=...` 汇总行因设备直接进入关机流程而没有输出，丢包计数因此没有取到数值。

相对此前 80–150 KB/s 的水平，USB CDC 上 `scale 2` 约 711 KB/s、`cat` 约 452 KB/s，提升约 4 到 7 倍。多 MB/s 的目标在 USB 侧没有达到，局域网侧约 1.96 MB/s。逐帧数据：1.5 MB 载荷分成约 125 个 12 KB 帧，2.1 秒意味着每帧约 17 毫秒，每个 16 KiB TRB 完成后才能提交下一帧；下一步应当改成同时挂多个 TRB 做流水线，而不是继续加大单帧。

## 过程说明

- 第一次启动的重启命令返回成功，但设备进入关机流程后调试守护进程先行退出，片上系统没有立即复位，约 14 分钟后才回到 fastboot。第二次启动同样在重启后自动回到 fastboot。
- `[c3-usb] smmu ...` 这一行在两次启动中都被早期日志环覆盖，没有进入串口日志；能证明该检查通过的是 `[c3-usb] start_rc=0` 与随后可用的 CDC 通道：任一检查失败都会在打印 `[c3-usb] error=...` 后直接返回，不会调用 `elish_usb_cdc_start`。
- 用户态常量 `kResponseChunk` 的 12288 到 12000 修改由脚本替换完成，其余源码改动均通过编辑器补丁完成。

## 清理与配额

结束状态 `fastboot_back=true`，设备 `551038f4 fastboot`，`staged_image_exists=false`，`lock_exists=false`。受保护源码树 `wt-b2-persist` HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 且工作区干净；`UniXNU` 未暂存差异 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空。WSL `build/` 7.6 GiB（上限 15 GiB），WSL `ext4.vhdx` 实际占用 168.64 GiB（上限 220 GiB），Mac 仓库 26 GiB（上限 30 GiB）。

## 证据索引

截图、串口日志、基准数据与 `.tracev3` 位于 `.local/elish-display/mac-night-cache/run37-usb-cdc-fast/`：`scale4.png`、`scale2.png`、`crop.png`、`scale2-lan.png`、`usb-bench.json`、`usb-drain.json`、`lan-bench.json`、`usb-console.log`、`tracev3/000000000000006f.tracev3`、`tracev3/timesync/`。

# Run 38：USB 2.0 高速 Bulk IN 链式流水线与调试帧完整性

2026 年 12 月 5 日，小米平板 5 Pro（elish，SM8250，iPadOS 17.7.11 21H461），设备 `551038f4`。

## 修改内容

### 1. `drivers/UsbCdcAcm/QcomDwc3.cpp` 与 `QcomDwc3.h`

单 TRB 载荷由 16 KiB 提升到 32 KiB，发送环由单槽扩到 16 槽（可用 15 槽，第 16 项是 Link TRB，指回 `txRing[0]`），DMA 页里的发送缓冲 `tx[32768 * 15] = 480 KiB` 刚好放进 512 KiB 的 DMA 页。

发送改为 TRB 链式提交：`prepareTrb(..., last)` 只写 `(type << 4) | kTrbOwned`，中间 TRB 在提交时覆写为 `kTrbChain`，链尾覆写为 `kTrbIoc | kTrbLast`。`submitQueuedTx()` 一次把 `[txSubmitted, txHead)` 里能放下的 TRB 组成一条链（不跨越 Link TRB），一次 `StartTransfer` 指向链首，硬件沿 CHN 位连续取 TRB，只在链尾产生一个完成事件。`epComplete()` 用 `(txSubmitted - 1) % 15` 定位链尾，校验 HWO 已清零与 `status`/`remaining` 无异常，然后 `txTail = txSubmitted` 并提交下一段。同一端点不再允许并发 `StartTransfer`；控制器实测会对第二个并发命令返回 `res=0x4100`。

`usb_cdc_write()` 改为原子接受或拒绝：长度超过 `kDmaTxBytes * kDmaTxSlots` 直接返回 `ELISH_USB_INVALID`；剩余槽位不足整帧需要量时返回 0 让上层重试；`enqueueTx` 失败也返回 0。这样不会出现半帧写入，也不会丢字节。传输超时 `kTransferTimeoutMs = 2000`，链卡住 2 秒即置 `bulkFault` 并重启控制器。

`QcomDwc3.h` 的 `ELISH_USB_DMA_BYTES` 保持 `512 * 1024`，DMA 页布局在编译期由 `static_assert` 校验。

### 2. `drivers/ElishUfs/ElishUfs.cpp`

调试响应缓冲由 64 KiB 提到 `kUsbResponseBytes = 160 * 1024`，保证一个 128 KiB 二进制帧一次写完，不被拆成两次 `usb_cdc_write`。

日志排空线程增加守卫：当调试设备仍有待发字节（`elish_debug_device_peek` 返回真）时直接跳过 `gUsbLogRing` 的排空，控制台文本不会插进尚未写完的调试帧中间。

### 3. `NativeElishDebug.mm`（adrenoprobed）

新增 EDBB 二进制响应协议 `respondBinary()`：帧头为 `0x1e` + `EDBB` + 序列号 + 类型 + 长度 + CRC32，帧尾 `0x1f`，`kMaxBinaryChunk = 128 * 1024`，由 `binmode 1` 打开。`kMaxRequest` 4096 提到 65536，`kResponseChunk` 12000 提到 65536，`kMaxTcpRecord` 20480 提到 262144。

`Connection` 的 `binary` 状态改为跨读循环持久的 `std::atomic<bool>`：`Connection` 实例提到 `usbServer` 的读循环之外，只在 epoch 变化时重建并复位 `binary`。过去每个 512 字节读分片都新建 `Connection`，`binmode 1` 在下一个分片就丢失，导致 `usb-bench` 一律被拒。

`send()` 与新增的 `sendFrame()` 改为流式写：`count > 0` 只累加并继续，`EAGAIN`/`EINTR` 以外才失败，3 秒截止时间保留。

### 4. 观测脚本 `elish_dbg.py` 与 `run38_bench_suite.py`

`usb-bench` 走 EDBB 二进制帧，按 MiB 计数，每帧 128 KiB；探针在 ping、binmode 与 usb-bench 各阶段打印 `WAIT_PING`/`USB_PING`/`BINMODE`/`BENCH`/`THROUGHPUT` 行并把收到的原始字节落盘为 `raw-probe8.bin`，用于离线核对帧头与 CRC。

## 补丁与产物

| 文件 | 路径 | SHA-256 |
|---|---|---|
| DWC3 链式流水线补丁 | [qcom-dwc3-chain-pipeline.patch](qcom-dwc3-chain-pipeline.patch) | `74e16f7bdadf3a5073e6955b90b5dfc02ae45c95e1c974b782e924c6f19991be` |
| 调试帧连续性补丁 | [elish-ufs-debug-frame-continuity.patch](elish-ufs-debug-frame-continuity.patch) | `c266601a19357325fe833abfa79c8148eec8ae3bed853282e35f89e1bc683a86` |
| adrenoprobed 二进制协议补丁 | [native-elish-debug-binmode-persist.patch](native-elish-debug-binmode-persist.patch) | `6949fcb4fdc301917fb9669049b58942ca6dd4efb73cddc53296227920988b85` |

三个补丁分别是相对 Run 37 源码（`QcomDwc3.run37.cpp`、`ElishUfs.run37.cpp`）与 Run 36 守护进程源码（`NativeElishDebug.run36.orig.mm`）的统一差异。补丁后的源文件：`QcomDwc3.cpp` `c4281f150933d46b2269aaa010917e639f22d843810febf8b4e81f7464b96d3e`，`QcomDwc3.h` `8b938c56a3519b8f9861950adba63eb45b7e671251a9e63e68a7abd5298a6216`，`ElishUfs.cpp` `f91f238ff1191344e6ba2eed9a48e5b84513567c565d8f86ec174988749860b1`，`NativeElishDebug.mm` `629926a1b39dfc8b519536e44178835d42221a857aa3fb2ff6fecf99d322c09c`。

## 构建与门禁

内核从 Run 27 的未剥离内核重新链接，替换 `libShengUfs.a` 与 `libUsbCdcAcm.a`，`libT970Wifi.a` 沿用 Run 29 已验证归档。30455 个函数参与比较，尺寸变化的函数全部落在本轮重新编译的 USB 目标文件与调试设备目标文件内（`usb_functions_changed` 13 项、`kern_exec_functions_changed` 7 项）。

| 项目 | SHA-256 |
|---|---|
| 候选镜像 | `f0c04984c1113866027320f46dda09be38c4634ea139bfe62aad18261755fb75` |
| 候选内核 | `3f22daccbee88e8a8a064f741150416a03af1e3aa5cd89a493a06b1c2c035c26` |
| 未剥离内核 | `5e1b7ccf7501529dafb01042a7501c896455f0355001f47c231744902524f190` |
| 配方 | `64c6cc49562384b66213aa4573304b99f4a92bf27736559d13c90af5e23840bc` |
| Run 26 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| Run 26 基线内核 | `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09` |
| libShengUfs.a | `ec12d9b324b8e6f03a6b15915f502b77c05ee676d369167185d565113f05b554` |
| libUsbCdcAcm.a | `c577033d7f25d1b7f7d64d99b6bdd1596b01e1e469af1fdd38715cd22b04d582` |
| adrenoprobed（签名后） | `5c6df77086e4299f215798c06e8169a96739d5c19e5d283c56a3a685027ab65d` |
| adrenoprobed cdhash | `f60d7fc24f5fab553142bee2bee4960b0b98ea06` |

Stage 1 由 `verify-release-invariants.py` 返回 `PASS (0 blocks)`（`preflight/report.json` 的 `verdict` 为 `PASS`，`blocks` 为 0）。Stage 3 在启动前复核镜像、基线、配方、内核、`build-receipt.json`、`preflight/report.json` 与两棵受保护源码树，全部一致，`stage3=PASS utc=2026-12-05T12:40:29Z`。改动只涉及 USB 调试通道与调试守护进程，没有持久 Data 分区写入、UFS 存储、PMIC、电源轨或 PCIe 改动，适用快速迭代层级，Stage 2 独立审计留待发布候选时补做。

## 实机结果

全部为临时 `fastboot boot`，没有 `fastboot flash`。最终镜像 `f0c04984` 三次启动，`usb-bench` 全部返回 `OK`，帧 CRC 校验通过（探针只在整帧 CRC 正确时报告 `OK`）。

| 载荷 | 原始字节 | 秒 | 吞吐 |
|---|---|---|---|
| 1 MiB | 1048843 | 0.131 | 7.61 MiB/s |
| 4 MiB | 4195988 | 0.509 | 7.87 MiB/s |
| 16 MiB | 16783732 | 0.939 | 17.05 MiB/s |

同一条链式管线在更早镜像上的重复测量：`8f3d4e4e` 的 16 MiB 为 0.797 秒、20.08 MiB/s，4 MiB 为 0.322 秒、12.43 MiB/s；`ea51cb37` 的 1 MiB 为 10.71 MiB/s，4 MiB 为 21.65 MiB/s。同一尺寸重复测量波动约 1.7 倍，短传输受固定开销影响更明显。

对照 Run 37 的 USB CDC 数字（`cat` 452 KB/s、`screenshot --scale 2` 711 KB/s），16 MiB 的 17.05 MiB/s 提升约 24 倍，最快一次 20.08 MiB/s 提升约 28 倍。USB 2.0 高速的理论上限约 60 MB/s，实际可用 25 到 40 MB/s；当前结果已进入该区间的下半段，剩余差距来自单次请求的流水线深度（15 槽、480 KiB）与主机侧读循环，加大发送槽位或提高主机读并发还能继续提升。

## 过程说明

四个缺陷依次定位，全部有设备侧证据：

1. `usb-bench` 一律 `0 payload`。`Connection` 每个 512 字节读分片重建，`binary` 复位为 false，`usb-bench` 被 `usb-bench requires binmode 1` 拒绝；`response` 的 `count > 0` 分支在部分写时直接 `return false`，而帧长大于单次接受量，必然部分写。
2. 吞吐停在 700 KB/s 量级。每个 Normal TRB 都带 `kTrbLast`，硬件发完一个 32 KiB 就停，等软件 `UpdateTransfer`，等价于每 32 KiB 一次寄存器往返。
3. 逐 TRB 全部立即 `StartTransfer` 的流水线方案被控制器拒绝，插入的日志行 `[usb-dbg] cmd err ep=5 op=6 res=0x4100` 指出同一端点不允许并发启动命令，数据只发出约 31 KB 就断。
4. 128 KiB 帧中段被控制台文本插入，CRC 断裂（`HDR (42, 0, 131072, 347512356)`）。根因是 worker 的 64 KiB 响应缓冲把一帧拆成两次写入，两次之间守卫 peek 返回 0，日志环被排空。改为 160 KiB 缓冲加原子写入后消失。

走过的两条死路：一是 worker 侧「可续写」方案（`debugLeft`/`debugSent` 分多次写同一帧），四次启动全部彻底静默，`USB_PING FAIL`、无任何 EDBB 帧、TCP 4822 也超时，回退后立刻恢复；二是为消除部分接受而加的阻塞式 `usb_cdc_write`（最长 3 秒），主机一打开 CDC 口就 `SetCommState failed: 31`，因为控制传输被饿死。最终采用非阻塞加原子接受或拒绝。

设备复位经验：重启请求提交后设备要 6 到 7 分钟才真正掉 USB 并回到 fastboot，这段时间任何探针都会误判成卡死。

## 清理与配额

结束状态 `fastboot_back=true`，设备 `551038f4 fastboot`，`staged_image_exists=false`，`lock_exists=false`，暂存镜像已删除，`C:\hil-runs\hil.lock` 已释放。受保护源码树 `wt-b2-persist` HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 且工作区干净；`UniXNU` 未暂存差异 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空，构建的五个阶段（kernel、daemon、fingerprints、pack、stage1）前后各校验一次全部一致。Mac 仓库占用 26.31 GiB（上限 30 GiB），WSL `build/` 8257571875 字节即 7.69 GiB（上限 15 GiB），WSL 根文件系统已用 114345046016 字节（容量 1007 GiB），本轮未触发清理。

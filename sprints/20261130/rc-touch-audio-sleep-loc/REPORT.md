# Run 7 候选集成验证

2026 年 11 月 30 日，在 Laptop-Misaka 的 WSL `/tmp/elish-rc7-xzkCK6jM` 完成。基线为 `wt-b2-persist/build/sprint-hil-05b/candidate/overlay`，308 个跟踪文件全部通过 Run 5b 清单校验，Git 树为 `07ae1052d1fc55e0497af9f1a52ab036b2bb22b1`。[Run 5b 源码清单](evidence/source.sha256)

## 补丁与合并

| 应用顺序 | 补丁 | SHA-256 |
| --- | --- | --- |
| 1 | `touch-irq-10finger.patch` | `a7013392972a725a58c6cfc189d5b746a25cf40b085f10b5699cc08db030c765` |
| 2 | `audio-lowlatency.patch` | `b52e65cb0056cbde1e7744cd61ab9178a49af0f6e3d8512bbfab7555dec0e762` |
| 3 | `sleep-bt-power.patch` | `638289d91daf9637f7159c3239995e2f7223f346d907deed3d0f122aac7451af` |
| 4 | `wifi-scan-cursor-loc.patch` | `37581ee8daba4eb1e7756c948fedc74314a8fd16dfd7513bb51241e538f27dc8` |
| 交付 | `rc7-touch-audio-sleep-loc.patch` | `bf5cc2179263dc10b85a06951079d0e76daa4fcec4f4a84bed96f7cac929096b` |

- `ElishUfs.cpp` 和音频各文件直接应用。`NativeHidInput.cpp` 的触控修改在 Run 5b 的 `OSSymbol.h` 引用之后偏移一行应用，保留独立的 ALS HID 服务。共享 IPCC、ADSP 和传感器代码沿用 Run 5b。
- `T970WifiNet.cpp` 直接应用 LOC 的按进程扫描游标和快照。改动沿用 Run 5b 的扫描结果转换与 `trace_scan_result()`，保留速率、网络标志、RSN 和 WPA 诊断字段。
- `release-recipe.toml` 同时登记休眠依赖补丁和 LOC 的两份 launchd 补丁，并登记触控、低延迟音频和定位的可选引导参数。将 `elish-locationd` 的读取移到 launchd 策略函数开头，使后续蓝牙补丁的上下文避开新增的制表符缩进行。两层补丁均通过严格空白检查及实际应用，保留蓝牙就绪判断与 LaunchDaemons 挂载检查。
- `board.toml` 与 Run 5b 相同。`elish-touch-irq` 默认启用，IRQ 无法挂接或被屏蔽时进入轮询。`t970-audio-lowlat`、`elish-display-sleep`、`elish-locationd` 默认关闭，各自显式设为 `1` 时启用。

合并补丁相对于 Run 5b 修改 23 个文件。在第二份基线副本上通过 `git apply --check --index --whitespace=error` 和 `git diff --cached --check`，应用后 310 个跟踪文件的 SHA-256 与合并树逐项一致，重新导出的补丁也逐字节相同。 [合并补丁](rc7-touch-audio-sleep-loc.patch) · [重放日志](evidence/patch-replay.log) · [候选源码清单](evidence/rc7-source.sha256)

## Clang 24 编译

使用 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`。复用 Run 5b 的 XNU 编译记录、GOP 和 HID 专用命令、Wi-Fi 构建收据。GOP 与 QcaBluetooth 依赖补丁应用到隔离副本，HAL 使用 iPhoneOS 17.5 SDK 和 iOS 17.0 目标。

| 范围 | 重新编译的对象 |
| --- | --- |
| 触控与 HID，5 个 | `ElishUfs.o`、`ElishTouchBridge.o`、`NovatekNT36523.o`、`TouchState.o`、`NativeHidInput.o` |
| 音频，4 个 | `T970Apr.o`、`T970Audio.o`、`T970AudioService.o`、`T970AudioPlugIn.o` |
| 休眠与蓝牙，9 个 | `ElishBacklight.o`、`NativeLegacyDisplay.o`、`ElishBluetoothServices.o`、`T970Bluetooth.o`、`ElishQcaLinux.o`、`qbt_core.o`、`qbt_geni.o`、`qbt_transport.o`、`btqca.o` |
| 定位与 Wi-Fi，2 个 | `T970WifiNet.o`、`kern_exec.o` |

20 个对象均为 ARM64 Mach-O，启用 `-Werror`，编译器标准输出和错误输出均为空，反汇编未发现 DIT 读写。编译命令沿用各补丁验证时已限定的诊断选项，包括 XNU 指定初始化器和 `kern_exec.c` 的既有诊断类别。`kern_exec.o` 的命令移除了副本中不存在的 `EXPORT_HDRS/libsa` 搜索路径。 [编译日志](evidence/compile.log) · [对象、归档和配方的 SHA-256](evidence/build-inventory.json) · [kern_exec 命令](evidence/commands/kern_exec.json)

## 完整内核与 HAL 链接

沿用 Run 5b 的链接参数、归档清单、1,006 项对象清单和 4 个额外对象，更新受影响的归档成员并重链接。内核链接器使用 `-undefined error` 和 `-fatal_warnings`，移除不存在的 `kernel/platform` 搜索路径并关闭宿主隐式搜索目录。随后使用 Run 5b 的 21H461 donor 和相同预链接配置生成 `kernel.macho`。 [链接日志](evidence/link.log) · [链接清单](evidence/link-inventory.json) · [内核链接命令](evidence/commands/kernel-link.json) · [预链接命令](evidence/commands/kernel-prelink.json)

| WSL 产物 | SHA-256 | 符号验证 |
| --- | --- | --- |
| `linked/mach.development.bcm2837.unstripped.noctf` | `61f1fbf74a39797fdb5884272bea5892e1faec039d751bca012b5394d3af8f23` | 26,443 个外部定义符号，0 重复，0 未定义 |
| `linked/kernel.macho` | `b35d8cf369a77ca371639862d08420cbec9cc7aaf4d21f4841260cef40163482` | 26,443 个外部定义符号，0 重复，0 未定义 |
| `build/T970Audio.hal` | `819a9712af68ca1c5104db8d4ce808f530730f8a9870245e11cd39df5902b2ba` | 严格链接通过，导出 `_T970Audio_Create`，44 个动态导入均关联到系统库 |

两份内核的 Mach-O 标头均有 `NOUNDEFS`，并含触控报告、ALS 采样、传感器、ADSP、音频延迟状态、背光和蓝牙传输等符号。 [重链接符号](evidence/kernel-relinked-symbols.txt) · [预链接符号](evidence/kernel-prelinked-symbols.txt) · [HAL 动态导入](evidence/hal-imports.txt)

## 隔离与重放

编译和链接在私有挂载命名空间运行，`wt-b2-persist`、`UniXNU`、Run 5b 源码和候选 overlay 均按只读方式引用。两份工作树的 HEAD、状态、暂存差异和未暂存差异，以及 Run 5b 源码清单，执行前后复核一致。运行期间未进入 Run 6 构建目录，未获取全局重构建锁，未访问平板。验证范围为源码重放、对象编译、内核链接和 HAL 链接。 [执行前状态](evidence/protected-before.txt) · [执行后状态](evidence/protected-after.txt)

在新的 WSL `/tmp/elish-rc7-*` 目录中放置 [准备脚本](prepare-wsl.sh)、[输入清单](input-SHA256SUMS) 及四份原补丁（放在 `inputs/` 下，清单名为 `inputs/SHA256SUMS`）。另放置合并补丁、[重放检查脚本](work/freeze-overlay.sh)、[构建副本脚本](work/copy-build.sh)、[验证入口](verify-wsl.sh)、[编译脚本](verify-wsl.py) 和 [链接脚本](link-wsl.py)。从该目录执行下列命令。

```bash
bash prepare-wsl.sh
git -C overlay apply --index --whitespace=error "$PWD/rc7-touch-audio-sleep-loc.patch"
bash freeze-overlay.sh
ionice -c 3 nice -n 12 bash copy-build.sh
ionice -c 3 nice -n 12 bash verify-wsl.sh
ionice -c 3 nice -n 12 bash verify-wsl.sh link
```

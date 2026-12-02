# PNUB USB1 xHCI ABI 核验

**2026 年 11 月 30 日，真实 `AppleEmbeddedUSBNub` 发布未完成。** 21H461 的原版驱动在启动、DMA 和电源切换时依赖 Apple USB 提供者及其仲裁器。Elish 的现有 USB1 代码没有这些回调，也没有与原版分配器相接的 SID `0x20` DMA 映射。补丁保留位值 `2` 控制的 USB1 寄存器探测，移除了 SID `0x20` bypass，并修正了探测停止与 Pogo 断电的顺序。三份受影响的 ARM64 Mach-O 对象通过 WSL Clang 24 编译，零错误、零警告。 [补丁](usb1-xhci-pnub.patch) · [编译记录](evidence/wsl-clang24.log)

## 21H461 原版提供者

原版输入为 iPadOS 17.7.11、iPad7,1 / j120ap / 21H461。已校验解压内核 SHA-256 `f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7` 和 `DeviceTree.j120ap.im4p` SHA-256 `3f612f64819fbf6a8aacc03fabeda08ba897c4bf5385df995c59815c0c80c8f0`。从内核 `__PRELINK_INFO` 解出原始 personality 并解析 XML 的 `IDREF`。同一输入复跑两次，JSON 与反汇编记录逐字节一致。 [原始字段和虚函数表](evidence/stock-abi.json) · [反汇编](evidence/stock-disassembly.txt) · [提取脚本](verify-stock.py)

| 范围 | 原版二进制和 ADT 证据 |
| --- | --- |
| 匹配 | `com.apple.driver.usb.AppleUSBXHCI` 的 `IOKitPersonalities` 为空。`com.apple.driver.usb.AppleUSBHostT8011` 的 `AppleNubT8011USBXHCI` personality 使用 `IOClass=AppleNubT8011USBXHCI`、`IOProviderClass=AppleEmbeddedUSBNub`、`IONameMatch=usb-xhci,t8011`。`IOProbeScore` 的 XML `IDREF` 解出 `10000`。`probe` 槽 `+0x2a8` 与 `IOService` 共享同一函数 `0xfffffff0077b53a4`。在真正的 `start` 中，`0xfffffff005f1a4b8` 动态转换提供者类型，失败即返回。设置同名 IORegistry 属性无法通过该动态类型检查。 [personality 与虚函数表](evidence/stock-abi.json) · [T8011 启动](evidence/stock-disassembly.txt#L629) |
| 创建 | `com.apple.driver.AppleT8011USB` 由 `AppleT8011USBArbitrator` 匹配 `AppleARMIODevice` 的 `usb-complex,t8011`。`updatePublishedNubs` 在 `0xfffffff005e9c24c` 将子节点 `publish-criteria` 与当前仲裁条件求交，为命中的子节点创建、挂接和启动 Nub。原版工厂 `0xfffffff005e9d6f8` 创建大小 `0xc0` 的 `AppleEmbeddedUSBNub`。`initWithProvider` 在 `0xfffffff005e9d83c` 解析 `reg`，将服务连接到 donor 设备树平面，并在 `0xfffffff005e9d978` 验证并保存仲裁器。Nub 启动时加入电源树并注册服务。 [仲裁器与 Nub](evidence/stock-disassembly.txt#L2) · [服务注册](evidence/stock-disassembly.txt#L338) |
| `IODeviceMemory` | `AppleUSBXHCI::start` 位于 `0xfffffff005ebdc60`。`0xfffffff005ebdc98` 调用提供者的 `getDeviceMemoryWithIndex(0)`，随后持有描述符并映射。原版子 `reg=0x00400000/0x10000`。经 `usb-complex` 的 `ranges` 得到 `0x0c400000`，再经 `/arm-io` 得到 `0x20c400000/0x10000`。Elish 的可用物理基址为 `0x0a800000`，外层 `0x100000` 包含板级寄存器，内层 DWC3 DTS 窗口长 `0xd93c`。可发布的 xHCI 描述符须以实际 xHCI 能力寄存器为依据核定边界。 [原版内存索引](evidence/stock-disassembly.txt#L405) · [Elish DTS](../../b13-work/source/elish-active.dts#L18657) |
| 中断资源 | 原版 `interrupt-parent=29` 指向 `aic,1`。索引 `0..7` 分别是 AIC `262..269`。`0xfffffff005ebee44` 从索引 `0` 顺序调用 `getInterruptType`，遇到第一个失败索引便停止，最多创建八个 `IOFilterInterruptEventSource`，其 `index` 原样传给事件源。`0xfffffff005ebfd50` 另行检查 `HCSPARAMS1.MaxIntrs >= 3`，`0xfffffff005ebfdd4` 创建三个硬件 interrupter 实例；这是与 IOService 中断资源数分开的检查。Elish `interrupts=<0 0x8a 4>` 指定一条高电平触发 DWC3 控制器线，SPI `138` 对应 INTID `170`。资源索引 `0` 有物理依据，额外的逻辑来源需要证明驱动的事件分发、清除和屏蔽语义。GPIO 83 是 Pogo 侧的提示信号。 [原版中断索引和三个实例](evidence/stock-disassembly.txt#L428) · [Elish 控制器中断](../../b13-work/source/elish-active.dts#L18689) |
| 设备树属性 | donor 的 `compatible=usb-xhci,t8011`，`device_type=usb-xhci`，`clock-mask=0x20`，`publish-criteria=0x24`，`bus-number=2`，`port-count=2`。原版 Nub 初始化将 `clock-mask`、`publish-criteria` 作为 `OSData` 取出并读取首个 `u32`，也向提供者读取 `phy-id`。USB Host Family 读取 `bus-number` 或 `USBBusNumber`，并尝试从 IOService 父级递归取得 `port-count`。两个 donor 端口分别为 HS 1、SS 2，各有互指的 `kUSBCompanionIndex`。这些端口属性记录的是 donor 拓扑，Elish 端口应按它自己的 xHCI Supported Protocol 和布线核实。 [donor 属性](evidence/stock-abi.json) · [属性读取](evidence/stock-disassembly.txt#L1093) |
| Apple 专用电源 | T8011 `start` 在父链查找 `clock-mask`，并调用 `0xfffffff005e9a2f0` 获取时钟/仲裁对象，失败即停止启动。时钟引用 `0xfffffff005f1b48c` 与 `0xfffffff005f1b4dc` 在引用计数跨越零时调用 Nub `+0x550`，通过仲裁接口请求或释放资源。`raiseOnePowerStateTo` 的低功耗路径还调用 Nub `+0x558`。Nub 会查询 `function-power_enable` 并配置电源状态。`usb3host_setting` 可缺省，长度至少 24 字节时按 `(偏移, 掩码, 值)` 写寄存器。donor 的两条记录为 `(0x8128, 0x7000, 0x5000)` 和 `(0x8174, 0xff0000, 0x170000)`，属于 Apple 硬件。 [启动和时钟引用](evidence/stock-disassembly.txt#L629) · [电源回调和调校](evidence/stock-disassembly.txt#L807) |
| 释放 | 仲裁器撤回条件时在 `0xfffffff005e9c408` 调用 Nub 的 `terminate` 槽。T8011 的停止路径沿用 `AppleUSBHostController::stop`，其硬件关闭槽指向 `0xfffffff005f1a5c0`。该路径在时钟有效期间委托给共同关闭流程，再平衡时钟引用及 `setActive`。基类清除事件源并释放 xHCI 内存描述符/映射。T8011 `free` 在 `0xfffffff005f1a658` 释放 Nub 和时钟对象，要求时钟引用计数已归零。真实提供者的撤回需要等客户端停止、事件源静默和 DMA 停止完成，再拆除 SID 映射、PHY 和 Pogo 电源。原版调用 `terminate` 本身只证明发出终止请求。 [仲裁器终止](evidence/stock-disassembly.txt#L115) · [关闭与释放](evidence/stock-disassembly.txt#L541) |

## SID `0x20` DMA 判断

Elish 原厂 USB1 DTS 明确绑定 APPS SMMU SID `0x20`、掩码 `0`，DMA 地址池从 `0x90000000` 开始，长度 `0x60000000`，上界 `0xf0000000`。USB0 的 SID 为 `0x00`。合并补丁中的 `routeSmmuBypass()` 选择 `CBAR=0x10000` 且 `SCTLR=0` 的 context bank，并将精确匹配的 SID 路由过去。该设置无法把 DMA 限定在控制器缓冲区中，也没有证明 Apple 返回的分段地址等于 USB1 可直接访问的物理地址。删除这条路线后，补丁只通过 CPU 做 MMIO，既不安装也不接管 SID `0x20` 的 SMMU 路由。 [Elish USB1 DTS](../../b13-work/source/elish-active.dts#L18657) · [USB0 DTS](../../b13-work/source/elish-active.dts#L18531) · [合并补丁](../dag-next-venus-periph/peripherals-merge.patch)

`AppleUSBHostController` 的 `0xfffffff005e204f4` 把真正的提供者传入 `IOMapper::copyMapperForDevice`。Run 3 的 XNU 代码读取该服务的 `iommu-parent`。原版 `AppleUSBXHCI::start` 在 `0xfffffff005ebef20` 把 mapper 交给 DMA 命令，在 `0xfffffff005ebfde8` 和 `0xfffffff005ebfe34` 传入 interrupter 与命令环创建路径。Run 3 `ElishSlpiDma` 的 4 KiB 页表仅映射它自己分配并持有的缓冲区，无法覆盖 USB Host Family 创建的描述符、环和各次传输。单独配置一个 context bank 或映射整块 RAM 都无法提供这里需要的按缓冲区隔离。 [原版 mapper 查询](evidence/stock-disassembly.txt#L961) · [DMA 参数](evidence/stock-disassembly.txt#L484) · [Run 3 mapper 属性](evidence/run3-xnu-iomapper.txt) · [现有 4 KiB 页表用法](../dag-next-venus-periph/work/check-run3/package/ElishSlpiDma.cpp#L92)

安全的发布条件包括独立的 SID `0x20` 4 KiB 翻译上下文、实际接入提供者的 `IOMapper`、以控制器地址宽度约束 IOVA，并根据 XNU 描述符的物理分段和长度映射每次 DMA 所用页。设备获取所有权前需要完成缓存处理和 TLB 同步，撤销映射前需要确认设备停止访问。活动资源还需要可证明的单线中断分发与 Apple 仲裁电源接口。目前均无通过记录，因此补丁没有打开真实控制器发布路径。 [原版 ABI](evidence/stock-abi.json) · [原版 xHCI 启停](evidence/stock-disassembly.txt#L405)

## 补丁行为

- `elish_pogo_start()` 和 `elish_pogo_host_start()` 都检查 `/chosen/elish-peripherals` 的位值 `2`。默认仍为 `0`。Pogo worker 在启用 USB1 之前要求休眠通知注册成功。
- USB1 探测完成 DWC3 host role 配置，确认 xHCI 已停止运行后才报告探测成功。日志记录 `irq-intid=170` 与 `xhci=halted`。这条日志代表控制器能力读取，IRQ 所有权和枚举不在当前补丁的能力范围内。
- 休眠时先停止控制器。控制器超时则保留映射和 Pogo 电源，工作线程重试。成功停止并释放 MMIO 描述符后才调用 GPIO 断电，最后确认休眠通知。该路径复用现有板级共享电源策略。

[源码差异](usb1-xhci-pnub.patch) · [位值字段](../dag-next-venus-periph/work/check-run3/board.toml#L198)

## WSL Clang 24 验证

Run 3 源工作树 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。从 Run 3 overlay 读取 304 个跟踪文件并核对原记录 SHA-256，按顺序应用 `peripherals-merge.patch`、`usb1-xhci-pnub.patch`。两次 `git apply --check --index --whitespace=error` 和叠加后的 `git diff --check` 均通过。编译使用 WSL `/tmp/elish-pnub.zJtWYMiO` 内的只读源码和 XNU 头文件副本，依赖清单也通过受保护工作树路径检查。 [WSL 记录](evidence/wsl-clang24.log) · [Run 3 输入清单](../dag-next-venus-periph/evidence/source.sha256)

| 项目 | SHA-256 |
| --- | --- |
| `peripherals-merge.patch` | `e9a500000f575bb26b37d23d1a19bf7dfaeef76a96bc2270d4a6ffd284656acf` |
| `usb1-xhci-pnub.patch` | `d9a78410262a25254aa8d6d1f4eea282286260ef04643a7fbad33002e31d79e2` |
| `QcomDwc3Host.o` | `884eb6a8a5bbb347b6d7431935b0b628aea9287fe91b240f16f39fb1fdeebece` |
| `ElishPogo.o` | `18c5eafc68adf0b26b8642f6ea224fb7e2986426344a4c060ae84412d398dbaa` |
| `ElishPeripherals.o` | `42d6d4f67d055ddd9ed68bfcda84c59227f03b2ae5685b93a213ada92924298d` |

编译器为 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。使用 Run 3 `IOPlatformExpert.cpo.json` 所派生的目标参数和 `-Werror`。三份编译日志均为 `0` 字节，输出均为 ARM64 Mach-O 对象，强入口符号及 DIT 检查通过。前后记录逐字节相同，覆盖 `wt-b2-persist`、`UniXNU` 与 Run 3 overlay 的 HEAD、Git 状态及两个差异哈希。两份记录的 SHA-256 均为 `8e0ce537dd1afa426b59ca0ffdac0c3734676ea048e2f46981b90baf0ef1bed7`。 [对象和编译配方记录](evidence/clang24/objects.json) · [编译前](evidence/clang24/before.txt) · [编译后](evidence/clang24/after.txt)

本次仅验证对象编译及离线证据。完整内核链接、Nub 发布、IRQ 分发、DMA、USB 枚举和实际卸载仍待验证。任务期间平板未接触，Fastboot 未运行。

## 复跑

在当前工作区，用现有的 `ipsw` 执行相同原版输入的 ABI 核验。

```sh
base=.scratch/elish-display
pnub="$base/sprint-20261130/usb1-xhci-pnub"
stock="$base/venus-hwdec/apple-evidence"
dt="$base/team-20261130/graphics-video/scratch/donor-adt/DeviceTree.j120ap.im4p"
python3 -B "$pnub/verify-stock.py" \
  "$stock/tools/ipsw" "$stock/kernelcache.decompressed" "$dt" "$pnub/work/stock-replay"
cmp "$pnub/evidence/stock-abi.json" "$pnub/work/stock-replay/stock-abi.json"
cmp "$pnub/evidence/stock-disassembly.txt" "$pnub/work/stock-replay/stock-disassembly.txt"
```

在 WSL `/tmp` 目录下保留 `usb1-xhci-pnub` 和 `dag-next-venus-periph` 两个并列目录。前者放 `verify-wsl.sh`、`compile-pnub.py`、`usb1-xhci-pnub.patch`，后者放 `peripherals-merge.patch`、`evidence/source.sha256`。从该目录运行。

```sh
bash usb1-xhci-pnub/verify-wsl.sh /home/misaka/workspace/unixnu-elish-build
```

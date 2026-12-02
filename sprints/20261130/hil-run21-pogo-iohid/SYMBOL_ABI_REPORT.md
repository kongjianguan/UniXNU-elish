# Run 21 Pogo 键盘与触控板离线验收

目标为 Xiaomi Pad 5 Pro Pogo 键盘盖 `3206:3ffc`，系统为 iPadOS 17.7.11 `21H461`。补丁以 Run 17e `QcomDwc3Host.cpp.new` 为基线。

| Run 17e 基线文件 | SHA-256 |
| --- | --- |
| `drivers/QcomDwc3Host/QcomDwc3Host.cpp` | `03751f6e0f3fc7e11bbea17184a78681d1c37d766604a72c026de923cb3ebe40` |
| `drivers/QcomDwc3Host/QcomDwc3Host.h` | `55d0c9c871713d55fe63610854d8fe9c29c52a58a4b625a57a0bbda57e78db0a` |

## 验收记录

WSL `clang-24` 使用 `-Werror -mgeneral-regs-only` 编译三个 ARM64 Mach-O 目标文件，各为 0 警告、0 错误、0 DIT。Run 17e 的完整链接配方使用 `-fatal_warnings -undefined error` 成功生成 `kernel.run21.unstripped`。输出为 `MH_NOUNDEFS`，未定义符号、重复外部符号和 DIT 指令均为 0。内核 SHA-256 为 `c63ea06638c1ba80c9094a7a25e2078763deb40b1f3a9d9f0927d996855eeaa8`。参见 [构建日志](logs/clang24-build.log)。

WSL 主机测试启用 ASan、UBSan 和泄漏检查，完成 1,091 项断言、6,000 个描述符和 6,000 个输入报告模糊用例、100 轮热插拔和 8,000 个并发队列报告。补丁通过本地和 WSL 的正向空白检查与反向应用检查。本地实际应用后的文件与隔离源码逐字节相同。`wt-b2-persist` 和 `UniXNU` 的 HEAD 与工作区状态快照前后逐字节相同，两份快照的 SHA-256 均为 `e1c54f638ff083dd9646d485dfbf365978eb9d54c121942a557727a232a41509`。

## 21H461 ABI

桥接代码使用 Run 08 生成的 `OriginalHidDeviceABI.h`。该头文件将 `sizeof(IOHIDDevice)` 固定为 `0xd0`，其中 `newTransportString`、`newProductString`、`newReportDescriptor`、`handleReport(IOMemoryDescriptor *, unsigned, IOOptionBits)` 的虚函数槽分别为 171、173、180、181。运行时还会通过 `OSMetaClass::getClassSize()` 核对基类尺寸。内置派生类使用 `NativeHidInput` 的 `preModLoad`、静态初始化、`postModLoad` 注册顺序，并挂接 `IOHIDResource`。

ABI 头文件 SHA-256 为 `95c31607c3397bd576fd43158c8a38848fb56d3c10eafd3dbaa624c8ce700bba`。编译时补充以下 `-I` 目录。`NO_KERNEL_HID`、目标架构、告警和寄存器参数沿用 Run 17e 的编译记录。

```text
/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-08/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/build/sheng-hid-input
```

两个基线内核都定义 `__ZN11IOHIDDevice12handleReportEP18IOMemoryDescriptorjj`、`__ZN11IOHIDDevice10gMetaClassE`、`__ZN17IOHIDEventService13dispatchEventEP10IOHIDEventj`。`IOHIDEventService` 的 `dispatchKeyboardEvent`、`dispatchRelativePointerEvent`、`dispatchScrollWheelEvent` 均未找到可链接定义。桥接以 `handleReport(buffer, 0, 0)` 进入原生 HID 报告路径。两个基线中的符号行、新派生类的虚表和元类，以及逐目标文件的引用归属见 [符号核验原始记录](logs/symbol-abi-report.md)。

三个目标文件共引用 280 个不同的未定义符号。两个基线均定义其中 266 个，Run 17e 单独定义 `_elish_peripheral_flags`，新增模块提供另外 13 个。完整链接解析了全部引用，其中四个私有外部符号的原始目标文件也已核实。参见 [逐符号核验表](logs/symbol-resolution.tsv)。

## USB 设置与报告转换

- `elish-pogo-hid` 仅接受字符串 `1`。开启且设备身份匹配时，两个接口各取最多 512 字节的报告描述符。枚举时用定长解析器判定能否协商 Report 协议。描述符缺失、截断、格式损坏，或键盘接口缺少键盘字段时，发送 `SET_PROTOCOL(0)` 选择 USB Boot 协议。EP0 控制请求停顿后先执行 Run 17e 的恢复流程，恢复成功才继续。控制请求超时和 SMMU 故障沿控制器关闭路径处理。
- 解析器逐项读取 HID 短项目，按所声明长度跳过长项目，限制描述符长度、状态和集合深度、字段数、局部用法数及报告大小。每个报告 ID 分别追踪 Input、Output、Feature 的位偏移。解析和解码只使用定长存储。
- 键盘设备的 `PrimaryUsagePage/PrimaryUsage` 为 `01/06`，`DeviceUsagePairs` 加入 `0c/01`。触控板使用 `01/02`。两个设备的 `VendorID/ProductID` 为 `3206/3ffc`，`Transport` 为 `USB`，`Built-In` 为 `false`。`Product` 分别为 `Xiaomi Pad 5 Pro Keyboard` 和 `Xiaomi Pad 5 Pro Touchpad`。
- 键盘状态最多保存 16 键，发布给系统的是标准六键 Boot Keyboard 加独立的 Consumer Control 报告。Consumer Control 位顺序为音量加、音量减、静音、播放或暂停、下一首、上一首、亮度加、亮度减、Home、Power、Globe。Menu 映射至 Home，Lock 映射至 Power。
- 触控板发布五键相对指针报告，含有符号 16 位 X/Y 和有符号 8 位纵向滚轮与 AC Pan。接口 2 的 Consumer Control 解码可由桥接核心接收，当前 Run 17e 的 xHCI 路径负责接口 0 和 1 的 Interrupt IN 输入。
- 接口缺少相对 X/Y 时，Digitizer Touch Pad 集合内的 Generic Desktop X/Y 可将单一接触点转换为相对位移。首次接触只记录坐标，抬起、接触标识变化或发现多点输入时重新建立参照位置。位移使用设备逻辑单位。
- 每个设备在 `start()` 分配所用的报告缓冲区。三种报告分别复用固定的 9、3、8 字节缓冲区，长度包含 Report ID。相同的键盘状态、Consumer Control 状态和静止按钮状态合并，非零相对位移或滚动每次发送。

## 锁与拔插顺序

1. USB 侧持有 `gHostLock` 时，在叶子 `IOSimpleLock` 内复制描述符或最多 64 字节的报告。回调退出叶子锁后提交已分配的线程回调。
2. `THREAD_CALL_OPTIONS_ONCE` 将桥接消费串行化。工作线程在独立工作循环中消费定长 64 项队列。它在叶子锁内取出数据或会话状态，释放锁后才解析、发布和调用 IOHID。工作线程没有反向获取 `gHostLock` 的路径，HID 设备各自持有工作循环。
3. 拔出或控制器错误推进会话代数并丢弃旧报告。工作线程在设备仍可接收报告时发送已发布键盘键位、修饰键、Consumer Control 和指针按钮的释放报告，再同步终止设备并释放自身持有的引用。快速重新插入由下一次会话重新发布。完成码 4/6 暂停桥接，端点恢复且两条输入端点就绪后才恢复发布。
4. 队列满时清除积压，先释放已发布状态，再解码最新样本。这样即使某个释放报告在过载期间丢失，已发布的按键也会释放。

## 集成与复验

1. 在隔离源码树使用上述两个基线文件，执行 `git apply --check --whitespace=error pogo-iohid-bridge-v1.patch` 后应用补丁，再执行 `git apply --reverse --check pogo-iohid-bridge-v1.patch`。
2. 以 `QcomDwc3Host.json` 的实际参数构建 `QcomDwc3Host.cpp`、`ElishHidParser.cpp`、`ElishPogoHidBridge.cpp`。将三个目标文件纳入 Run 17e 的 `libUsbCdcAcm.a` 并按原始链接配方重新连接，不同的归档和输出路径在 [构建日志](logs/clang24-build.log) 与 [目标文件清单](logs/objects.json) 中可核查。
3. 运行 `bash tests/run-pogo-hid-tests.sh`。解析器和队列使用与内核相同的实现，测试接收端记录桥接发送的字节与发布、释放、终止顺序。117 字节和 260 字节测试描述符按简报中的协议特征构造。参见 [ASan/UBSan 日志](logs/host-asan-ubsan.log)。
4. 执行 `shasum -a 256 -c SHA256SUMS`，并比较两份受保护目录快照。内核编译、链接和主机测试均属于离线验收。实际配件描述符、真实 IOHID 匹配、系统收到输入及触控手势需要真机验证，本次未接触真机。

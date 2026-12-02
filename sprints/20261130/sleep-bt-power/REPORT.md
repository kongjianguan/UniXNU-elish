# Elish SLEEP 离线审计与验证

日期为 2026 年 11 月 30 日。补丁为 [sleep-bt-power.patch](sleep-bt-power.patch)，SHA-256 为 `638289d91daf9637f7159c3239995e2f7223f346d907deed3d0f122aac7451af`。

## 蓝牙会话

合盖审计的归档日志第 2223 行已记录 BlueTool 更换 PID，霍尔合盖、开盖出现在第 2261–2264 行，UART 关闭和断电出现在第 2276–2281 行。这个顺序支持 UART 断电竞态会妨碍后续重连。BlueTool 首次退出的原因仍待取得。 [合盖电源审计](../../sleep-power-audit/SLEEP_POWER_LID_AUDIT.md)

Run 3 的 `qbt_transport_active()` 同时判断控制连接、两条 Skywalk 数据环和 `boot == 0`。控制连接刚接入时可能还没有数据环，控制器断电后也无法用这个函数发现新连接。原来的断电结果还会清除蓝牙启动请求的等待状态。补丁把这些状态放进同一个传输锁保护的快照，分别读取控制连接、控制器就绪、收发就绪和待处理的启动请求。每次成功接入控制连接时递增 64 位会话编号，跳过保留值 `0`。

| 源码核查场景 | 补丁行为 |
| --- | --- |
| 原会话断开，连接持续空闲 | 为离开的会话保留 500 ms 宽限期。到期后在传输锁内再次核对会话编号、连接和启动请求，再提交断电。 |
| 新连接在断电提交前接入，数据环仍在创建 | 新编号立即让旧宽限期失效，控制器继续运行。旧编号的收发无法读写新会话的传输 FIFO。 |
| 新连接或 BlueTool 启动请求在断电提交后到达 | UART 工作线程完成当前断电，再处理启动。过渡期间传输状态为等待就绪。自动启动按会话尝试一次，同一启动过程可以答复期间到达的显式请求。 |
| BlueTool 在控制器已经运行时请求启动 | 取消宽限期并报告当前就绪状态。显式启动只由启动结果完成，断电结果不释放对应的等待者。 |
| 控制器或 GENI 返回故障 | 保留现有故障断电。启动失败记录触发来源、会话、错误和阶段。下一条新会话或显式启动请求可再次启动。 |

控制器仍用原有 `bringUp()` 启动流程。日常服务模式在 ROM 查询、固件下载和已打补丁的 HCI 查询成功后发布就绪。冷启动 GPIO 21 时序、GENI、SMMU、时钟、共享电源轨和轮询间隔沿用 Run 3。若旧会话断开时 QCA 核心仍有半个 H4 发送帧，核心继续按既有 `ECANCELED` 故障路径处理。 [下一阶段 DAG](../dag-next-venus-periph/NEXT_DAG_PLAN.md)

## 显示与背光

Run 3 日志第 41 行记录 KTZ8866 位于已知的 `SE11/0x11` 路径，读回 `cfg1=0x33`、`BL_ENABLE=0x5f`、启动亮度 `1009`。Kinetic Technologies 的 KTZ8866 数据手册 04c 第 28 页规定，11 位亮度先写 `0x04`、再写 `0x05` 生效，全零关闭背光升压和 LED 电流输出。补丁只写这两个已有白名单寄存器，并读回完整的 11 位亮度。HWEN、ENP、ENN、`0x08` 和 LCD 偏压寄存器均由原有路径管理。 [Run 3 背光记录](../hil-run3-gfx-sensors/run-output/usb-live.log#L41)

1. `elish-display-sleep=1` 启用显示电源切换。原有 IOService PM 回调接受电源状态后，显示工作循环暂停发起新的翻帧，取消合成垂直同步定时器，等待已有 DPU 锁存或 GPU 拷贝走完原有完成路径，然后尝试写入并读回零亮度。
2. 熄屏期间继续保存系统请求的正亮度，范围仍为 `2–2047`。亮屏时先保留固件已配置的扫描输出和最后提交帧的后备内存，再恢复保存的亮度，重新运行翻帧队列及按需垂直同步。寄存器读写失败会记录，亮屏后的正常亮度请求可重新写入并读回。
3. Run 3 的 `board.toml` 字节完全一致，继续使用原来的逻辑 PM 和默认亮屏路径。新增参数只在显式设置为 `1` 时启用。

合盖审计记录了 GOP 黑帧和逐帧 DPU 锁存，现有归档缺少 Elish 板级 DPU 取帧、DSI、面板和时钟整套停止及恢复的读回。此次补丁的显示节电范围是背光与软件翻帧调度，固件扫描输出持续运行。停启面板和时钟、触控休眠、Wi-Fi 待机扫描及待机电流仍是后续硬件验收项。 [合盖电源审计](../../sleep-power-audit/SLEEP_POWER_LID_AUDIT.md)

## WSL 编译与局部链接

在 Laptop-Misaka WSL `/tmp/elish-sleep.3QMvf0` 重放。Run 3 基线为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 所属构建中实际使用的 `candidate/overlay`，复制的 304 个跟踪文件全部匹配 Run 3 `source.sha256`。QcaBluetooth 源码匹配提交 `a47409377c4f150fa8a92e5c6199a1c9bb376e2b`。GOP 入口源码匹配 Run 3 构建记录的 SHA-256 `6a1d8186ac483d8e7323b28a8e152a5b6ca83b709bc426848bce6561f2ac6277`。外层补丁通过严格空白检查，两个依赖补丁应用到独立副本。挂载命名空间把两份工作树和编译使用的基线、补丁源码副本都设为只读。编译输出、归档、链接对象和日志均落在这个 `/tmp` 目录。 [构建日志](evidence/build.log)

使用 Clang `24.0.0git`，编译器提交 `58c46bae21181fb4240cf964461bea738d96d50e`，目标为 iOS ARM64 Mach-O。复用 Run 3 的 `IOPlatformExpert.cpo.json`、`vfs_vnops.o.json` 和 GOP `compile-command.json`，把输入路径改为冻结副本。保留 `-Werror` 和原来的蓝牙有符号比较抑制。Clang 24 对现有 XNU 指定初始化器触发的诊断按类别抑制，补丁版 GOP 将抑制限定在 XNU 头文件与现有元类宏。原版 transport 两个只写计数器只在对照编译中抑制对应诊断，补丁移除了这两个计数器。

| 验证项 | 结果 |
| --- | --- |
| 蓝牙归档 | 基线和补丁各编译 7 个成员。每个对象均为 ARM64 Mach-O，零错误、零警告，反汇编未发现 DIT 读写。 |
| `ElishBacklight.cpp` 和 `NativeLegacyDisplay.cpp` | 基线和补丁各编译 2 个对象，诊断输出为空。GOP 对象完成原有 late-init 对象处理。 |
| 局部链接 | 两组均使用 Mach-O `ld -r -Z`，输入为重建的 7 成员蓝牙归档、GOP late-init 对象、背光对象及 Run 3 的 `ElishPowerI2c.o`。三条既有入口以及 `_qbt_transport_snapshot`、`_qbt_transport_begin_idle_off`、`_elish_backlight_set_blank` 均在对应链接对象中解析。两组各有 512 个外部内核符号，补丁未新增未解析项。 |
| 发布配方 | 核对两份依赖补丁、三个变更构建脚本的配方哈希，并检查脚本语法。 |
| 工作树 | 两份工作树的 HEAD、状态、暂存与未暂存差异哈希，以及 Run 3 来源清单前后完全一致。前后证据文件 SHA-256 同为 `c3001db798c7c73e472a71b69ab7138c2bc498bc8833d5efe64c916daef21464`。 |

补丁版局部链接对象 SHA-256 为 `b3ef1efc7ba22ba07e66f46004877f787ad2fc8be154b43241dc092df6298291`。逐对象哈希见 [构建日志](evidence/build.log)。`evidence` 目录的逐对象 JSON 保存完整命令及工作目录，例如 [T970Bluetooth 编译命令](evidence/patched-T970Bluetooth.json) 和 [局部链接命令](evidence/patched-link.json)。基线与补丁的外部引用清单逐字节一致。 [已定义符号](evidence/patched-link-defined.txt) · [外部引用](evidence/patched-link-undefined.txt) · [编译前状态](evidence/protected-before.txt) · [编译后状态](evidence/protected-after.txt)

## 重放与验收范围

把补丁、[verify-wsl.sh](verify-wsl.sh) 和 [verify-wsl.py](verify-wsl.py) 放入 WSL 通过 `mktemp -d /tmp/elish-sleep.XXXXXX` 建立的新目录，在其中运行 `bash verify-wsl.sh`。产物保存在该目录的 `evidence`、`baseline-objects` 和 `patched-objects`。

本轮只执行对象编译和局部链接。完整内核预链接、合盖与电源键唤醒、Settings 蓝牙关开、配对、键鼠、Wi-Fi 并发和实际背光电流均待硬件验收。平板与 Fastboot 使用次数均为零。

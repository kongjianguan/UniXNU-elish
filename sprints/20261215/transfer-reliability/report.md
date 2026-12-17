# EDB2 回传与系统控制面可靠性核查

## 证据版本
- queue10 至 queue13 的镜像引用均指向 `e7f8a82b5a5fecd7ff3b35a8de839a1a64a72d36af4887626a155514d21487bf`。queue10 的 `install` 目录是续采会话，`timing.json` 使用 `resumed_ns` 与 `returned_ns`，`install/boot.log` 只有续采请求和 `returned resumed_ns`。它的完整启动日志、控制台和事件记录位于外层 `queue10-side-p2-landscape` 目录。
- 基线内核源码清单 `.local/images/perf-k46/perf-k46.source.sha256` 共 34812 字节，SHA-256 为 `bf34f2c262594d63ad9691a2e45c3f057369c164877114d8353f792b83b8c500`。
- 编译输入 `package/T970WifiNet.cpp` 为 `1efc70569b363047d25474e626d32d2509d2ff3b0cb2ea769f9274023414ad67`，与清单一致。
- 编译输入 `package/T970WifiStack.cpp` 为 `71a679154054779c37fccc44f3189d0affcf2288e0683526c92c9a1284154dec`，与清单一致。
- 编译输入 `package/T970Ath11k.c` 为 `4a1b2783d203d2e1fa91cb6d26b6f9b9065cb7ad75cb7d9fbd5379a13266c840`，与清单一致。
- 编译输入 `package/T970WifiProbe.cpp` 为 `cd2427580a45d943b0dbaa688dd6b0f2941365af08f69bcb7b1ea8cbc7cb398a`，与清单一致。
- queue11 的 `console.log` 为 `780ced6060b0efd0d40b98dd2763d9bc71bbf079dfe58fffcf8d8f11bf4b7688`，`install.log` 为 `b27f2c316ed5673734517a1ed8710bf47cc6bf1a34127ffbb155327fd3fe8758`，`result.json` 为 `6e32d41d4c74ee60240f910498f25d9ce699f1b2d0220a6ae6f2bb74a21c4ea8`，`timing.json` 为 `95f46f6eecae33fe4790002d6ebb374166eb258dcde581bae70e8bc55dd42a7c`。
- queue12 的 `console.log` 为 `d7bb30c9549c538aeafda8b73e9ec495ddb3694e671f04091f5de6928fe23ed0`，`install.log` 为 `bb30938a334f850c86929a9a37c698f67342b553987cc76011de82f8c310a4d8`，`result.json` 为 `dd35625205799c3383734ece19b7dbbc26091c6510e36a3b2e5cce8dd1c0555b`，`timing.json` 为 `d1975878d9799242193e149f05ce8054662fc0486ef82f28fc533c2fadc226b1`。
- queue13 的 `console.log` 为 `f40a633706fe4f28c1012ce2307c9e3f466216aa4b2615e4fea752e0278e6c30`，`install.log` 为 `8034e4b2a0bb57cc5c38fd57b4e56595d6fdff025a0d6db0450f112b509774a1`，`result.json` 为 `50d5085a6cf12ed821f8f37efbf7ca7176c4d2ebe2e70507fd74a9a97a799c13`，`timing.json` 为 `36065eb7c3549b2c736a8eb0a6291e836b4f455ef64c48046a27ee7e583920f3`。
- queue10 的 `console.log` 为 `209caa63015d55d2dc1422cc1f091005a4b143e06daa5dbc65955772c66c6650`，`timing.json` 为 `9d07503caf3d00121a67c83a941d67f6a007cc577a7baa88ba4b9b0b11b566fc`。
- queue15、queue16、queue17 共用镜像 `gfx-budget03-debug-hil.img`，SHA-256 为 `a7052e2c6db696bfa36e0cb398be02fc72de96c3f9ff1a77f9172fcafe557493`。`.local/images/gfx-budget03/gfx-budget03.manifest.json` 的 SHA-256 为 `cf1819a33256e7e04da56dad0ea443251fcd26943522c9d67934155d04bcba04`，镜像看门狗参数为 300 秒，三个任务的 `watchdog` 均为 300 秒，任务记录的 `seconds` 均为 480 秒。
- 新增三轮的原始文件大小、行数与 SHA-256 保存在 `queue15-17-evidence.json`。

## 时间线与任务结果
- queue11 任务持续 `238.073` 秒，早于任务配置的 `480` 秒看门狗，恢复标记为 `returned`。`boot.log` 中没有 `reboot` 请求。
- queue11 最后一条 `[c3-gui]` 样本为 `t=195`，发生在启动后 `219.152` 秒。最后事件到设备返回 fastboot 间隔 `18.921` 秒，期间没有新的主机时间戳事件。控制台没有 panic、data abort、assert 或看门狗到期记录。
- queue11 的 `readback` 区间为 `0` 至 `1575552000`。本段从 `0` 起连续确认 `772,276,224` 字节（`736.500` MiB），共 24 次 `checked`，用时 `98.364` 秒，末次确认位于启动后 `216.670` 秒。
- queue11 末次 `checked` 之后设备继续输出 `2.482` 秒，距返回 fastboot `21.403` 秒。`install.log` 以主机 `recv_record` 超时和 `TimeoutError` 结束。
- queue12 任务持续 `228.203` 秒，早于任务配置的 `480` 秒看门狗，恢复标记为 `returned`。`boot.log` 中没有 `reboot` 请求。
- queue12 最后一条 `[c3-gui]` 样本为 `t=186`，发生在启动后 `210.118` 秒。最后事件到设备返回 fastboot 间隔 `18.085` 秒，期间没有新的主机时间戳事件。控制台没有 panic、data abort、assert 或看门狗到期记录。
- queue12 的 `readback` 区间为 `772276224` 至 `1575552000`。本段从 `772276224` 起连续确认 `704,905,216` 字节（`672.250` MiB），共 22 次 `checked`，用时 `107.053` 秒，末次确认位于启动后 `205.979` 秒。
- queue12 末次 `checked` 之后设备继续输出 `4.139` 秒，距返回 fastboot `22.224` 秒。`install.log` 以主机 `recv_record` 超时和 `TimeoutError` 结束。
- queue13 开始时抽样 `6,225,920` 字节，上传尾段 `1,575,783,076` 字节完成后再次抽样 `12,386,304` 字节，两次合计 `18,612,224` 字节（`17.75` MiB）。随后系统以 `0xe8008019` 拒绝签名并返回 `installed=0`。
- queue13 最后事件是 `[c3-gui] watchdog deadline reached`，发生在启动后 `504.134` 秒，设备在 `531.393` 秒返回，恢复标记为 `watchdog`。
- queue10 的 `install` 没有 `install.log`，仅有 4 条 USB 请求。续采会话在 `resumed_ns` 后 `330.451` 秒返回，设备已持续运行到 `[c3-gui] t=480` 和看门狗到期记录。完整启动记录位于外层目录。
- queue15 任务持续 `218.871` 秒，早于 300 秒看门狗，恢复标记为 `returned`。最后一条 `[c3-gui]` 样本为 `t=189`，最后主机事件位于启动后 `213.146` 秒，到设备返回间隔 `5.725` 秒。控制台没有看门狗到期记录、panic 标记或主机 `reboot` 请求。
- queue15 的 `texture-residency` 请求声明 `timeout=80`，失败记录为 USB CDC 的 `OSError: CDC response timed out`。`retries.jsonl` 记录重试发生在启动后 `112.301` 秒，距离前一条 `klog` 请求结束 `40.016` 秒。该任务共记录 6 条成功 USB 请求，最后的 `window-end textures` 成功，没有生成纹理结果或 `.elishperf` 产物。
- queue16 任务持续 `351.424` 秒，恢复标记为 `watchdog`。阶段 `gpu-reports` 在 `0.00023` 秒内因 `FileNotFoundError` 失败，错误调用记录显示旧版 `scenarios.py` 将 `None` 传给 `runpy.run_path`。主机只完成 2 条 USB `ping`，没有执行设备任务。控制台在启动后 `324.144` 秒出现看门狗到期记录，设备在 `351.424` 秒正常归还。
- queue17 任务持续 `351.259` 秒，恢复标记为 `watchdog`。`texture-residency` 的 TCP 调用以 `OSError: TCP connection closed prematurely` 失败，`retries.jsonl` 记录发生在启动后 `125.274` 秒，距离前一条 `klog` 结束 `0.761` 秒。随后记录的 USB `ping` 与 `window-end textures` 均成功，共 25 条成功请求均为 USB。控制台在启动后 `324.183` 秒出现看门狗到期记录，设备在 `351.259` 秒正常归还。

## 末次无线计数与调试服务状态
- queue11 的 packets in 为 `35,875`，out 为 `719,243`，方向为 `device_to_host`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `0`。
- queue11 的 buffers live 为 `8,109`，peak 为 `8,208`，dma-alloc 为 `9,063`，failed 为 `0`。DMA used 为 `51,674,048`，peak 为 `51,913,024`，上限 `67,108,864`，failures 为 `0`。`a frame was dropped (queue full)` 记录 1 次，位于 `t=192` 与 `t=195` 之间。
- queue12 的 packets in 为 `37,956`，out 为 `661,505`，方向为 `device_to_host`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `0`。
- queue12 的 buffers live 为 `7,898`，peak 为 `7,898`，dma-alloc 为 `7,898`，failed 为 `0`。DMA used 为 `51,161,408`，peak 为 `51,161,408`，上限 `67,108,864`，failures 为 `0`。`a frame was dropped (queue full)` 记录为无。
- queue13 的 packets in 为 `1,498,047`，out 为 `48,120`，方向为 `host_to_device`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `4,485`。
- queue13 的 buffers live 为 `8,068`，peak 为 `8,068`，dma-alloc 为 `8,068`，failed 为 `0`。DMA used 为 `51,228,864`，peak 为 `51,228,864`，上限 `67,108,864`，failures 为 `0`。`a frame was dropped (queue full)` 记录为无。
- queue10 的 packets in 为 `1,463,193`，out 为 `27,902`，方向为 `host_to_device`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `4`。
- queue10 的 buffers live 为 `8,096`，peak 为 `8,096`，dma-alloc 为 `8,096`，failed 为 `0`。DMA used 为 `51,153,600`，peak 为 `51,153,600`，上限 `67,108,864`，failures 为 `0`。`a frame was dropped (queue full)` 记录为无。
- queue15 的 packets in 为 `1,878`，out 为 `2,071`，方向为 `balanced`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `0`。buffers live 与 peak 均为 `7,740`，dma-alloc 为 `7,740`，failed 为 `0`。stage 6 DMA used 与 peak 均为 `50,780,096`，上限 `67,108,864`，failures 为 `0`。`queue full` 与 `receive queue full` 均未出现。控制台顺序记录 `/dev/elish_dbg` 打开 `pid=58`、`pid=158`，两个 `adrenoprobed` 进程快照均为 PID 158，USB 调试代际由 4 变化为 6 和 7。
- queue16 的 packets in 为 `4,812`，out 为 `3,787`，方向为 `balanced`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `0`。buffers live 与 peak 均为 `7,841`，dma-alloc 为 `7,841`，failed 为 `0`。stage 6 DMA used 与 peak 均为 `50,993,216`，上限 `67,108,864`，failures 为 `0`。`queue full` 与 `receive queue full` 均未出现。调试服务打开记录只有 `pid=58`，两个进程快照均为 PID 58。
- queue17 的 packets in 为 `3,519`，out 为 `3,368`，方向为 `balanced`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped 为 `0`。buffers live 与 peak 均为 `7,768`，dma-alloc 为 `7,768`，failed 为 `0`。stage 6 DMA used 与 peak 均为 `50,893,632`，上限 `67,108,864`，failures 为 `0`。`queue full` 与 `receive queue full` 均未出现。控制台顺序记录 `/dev/elish_dbg` 打开 `pid=58`、`pid=336`，`adrenoprobed` 进程快照从 `t=60` 的 PID 58 变为 `t=150` 的 PID 336，USB 调试代际由 4 变化为 6。

## 源码与运行脚本核对
- 精确编译的 `T970WifiNet.cpp` 已包含异步 BPF 复制与延迟释放，`tap_queue` 通过 `thread_call_enter(gTapCall)` 调度 `tap_drain`。
- 精确编译的 `T970WifiNet.cpp` 已按每个 mbuf 的实际剩余容量复制接收帧，不存在整帧长度写入首个 mbuf 的跨边界复制路径。
- `T970WifiNet.cpp` 中所有 `nw_wifi_tx_packet()` 失败都会打印 `wifi-net: a frame was dropped (queue full)`。该日志无法区分 256 项队列满、512 KiB 字节上限、链路状态变化、参数错误与内存分配失败。
- 本镜像未编译 `Ath12kWifi` 源码。另行核对的 `Ath12kWifi` 工作区 `28de7b91d7a8` 中，`nw_mainline.c`、`nw_netdev.c`、`nw_net.c` 与 `lx_rt.c` 的工作项调度有 64 项和 2 ms 截止，缓冲池包含失败统计，静态路径没有确认与本次时刻对应的必然死循环或锁循环。
- 后续参考 `gts7xlwifi` `88b34f97100a` 与 `Ath12kWifi` 分支 `origin/fix/wifi-wake-reconnect` `f087c7ddac07` 含共享缓冲元数据移至堆对象、扫描通道与休眠网络年龄处理。相关源码未编译进本镜像，静态核对没有找到可直接证明本次停机的修复。
- 当前 `scripts/elish-hil/device.py` 的 SHA-256 为 `85d7d072105eb4ae627db25476eb23e75c1c818ab3eae870cad6244c57b0b4cd`，与 queue15、queue17 任务记录的脚本摘要一致。它的 `transmit` 只把 `deadline` 传给 TCP 分支，USB 分支调用 `self.usb.responses(seq,wire)`，没有传入调用方截止时间。
- queue15 的失败调用记录落在 `elish_dbg.py:672` 的串口 `responses` 路径。当前该路径的 `responses(sequence,arguments)` 使用 `command_timeout(arguments)`，未知命令默认返回 `40.0` 秒。源码缺陷与实测 `40.016` 秒超时一致，请求声明的 `80` 秒未用于 USB 等待。
- queue16 记录的 `scenarios.py` 摘要与当前工作树摘要不同。现有日志只能证明历史运行版本的 `gpu-reports` 分支把 `None` 当作脚本路径传入 `runpy.run_path`，本报告不据此判断当前脚本状态。

## 已证实的可靠性与归因边界
- queue11、queue12、queue15 三次提前返回已经由主机时间线、返回 fastboot 的设备身份和缺少看门狗到期记录共同证实。queue11 和 queue12 在持续 Wi-Fi 设备发包期间返回，queue15 的无线收发近乎均衡且没有出现发送队列满。queue15 的大流量 Wi-Fi 设备发包没有出现，提前返回仍然发生，因此三次事件缺少共同的大流量 Wi-Fi 设备发包条件，现有日志也未建立该条件与复位之间的必要关系。
- queue11 和 queue12 的末次无线采样没有驱动错误、缓冲分配失败、输入停顿或 DMA failures。queue11 的 1 次 `queue full` 没有在 queue12、queue15 出现。原始 `console.log` 在最后带主机时间戳的事件后仍有少量末尾状态行，主机 `recv_record` 超时发生在末次时间戳事件之后。现有证据没有 APSS reset reason register 原始读数，也没有保留设备退出时的完整内核记录，因此锁、循环、供电、硬件看门狗或其他复位源均未被证实，不能把推测写成底层根因。
- queue15 的 USB 控制路径存在已证实的客户端缺陷。调用方给 `texture-residency` 传入 80 秒超时，实际 USB 等待在第 40.016 秒结束。该失败来自主机控制工具忽略调用截止时间，设备在失败后仍继续输出到 `t=189`。修复位置属于 `scripts/elish-hil/` 与调试客户端，当前报告目录未修改这些脚本。
- queue15 与 queue17 均在同一启动周期出现了 `adrenoprobed` 调试服务进程号更换。queue17 进一步证实了更换窗口内的 TCP 控制会话中断，`texture-residency` 在 `125.274` 秒收到 TCP 提前关闭。随后 USB 命令恢复成功，系统运行到 300 秒看门狗并正常归还。调试服务更换和控制连接中断是已证实的控制面问题，现有日志不能证明其替换原因。`queue17-textures` 内已有 `.ips` 文件的时间早于本轮启动，不能用来解释本轮 PID 58 到 336 的变化。
- queue16 的失败是主机场景分发把 `None` 当作脚本路径。设备没有执行目标任务，也没有在 300 秒前提前返回。该轮属于历史控制工具失败，不能计入设备可靠性故障。
- queue10、queue13、queue16、queue17 均按流程运行到看门狗截止并由看门狗归还。queue13 在完成大文件上传递增段后进入系统并收到安装签名拒绝，失败发生在签名验证，传输和进入安装服务均已完成。queue10 是续采会话且没有 EDB2 安装回传日志，不能作为 EDB2 回传对照。
- queue15 的提前返回与 EDB2 大文件回传、Wi-Fi 高发送量均不在同一场景，且使用与 queue11、queue12 不同的镜像。现有证据支持把它记录为新的整机提前返回样本，不能证明它和 queue11、queue12 共享同一个底层复位原因。

## 复核方式
运行 `python3 -B sprints/20261215/transfer-reliability/verify_queue15_17.py` 可复算 queue15、queue16、queue17 的时间线、请求、错误、末次无线计数与脚本摘要，并生成 `queue15-17-evidence.json`。程序只读取原始记录、`gfx-budget03` 清单及本机脚本，只写该 JSON，所有断言通过时退出码为 0，重复运行得到相同内容。queue10 至 queue13 的原始摘要保留在 `evidence.json`，旧脚本 `scripts/wsl/performance/wifi/analyze_transfer.py` 只覆盖该基线。

# Elish v4 音频修复与 SMB5 遥测验证

## 补丁

| 文件 | 修改范围 | SHA-256 |
| --- | --- | --- |
| [audio-async-amp-apr-fix.patch](audio-async-amp-apr-fix.patch) | `package/T970Audio.cpp` | `f0aee04d9e82da6c6b42d9595dadc94de71951ee886d9b31bce996c433ced0ff` |
| [battery-smb5-diag.patch](battery-smb5-diag.patch) | `package/ButtonProbe.cpp`、`package/ElishBattery.cpp` | `16d7c7d282b3692de07ecc0b15feec9e1926232272a87bd064dcb62bd07ce9f6` |

## 音频

- APR 队列生产者与消费者使用同一把 `IOLock` 保护 `gCount`。消费者持锁检查队列并登记等待，生产者持锁入队并发出通知。`gUp` 采用同样的锁和独立的等待事件。APR 继续按入队顺序处理，起停命令继续消费控制回执。
- 内核工作线程 `t970-amp` 采用 `kernel_thread_start` 的默认调度方式。播放线程将最新音量和本轮第 100 个回执的状态采样交给它。待处理音量只保留一份最新目标。工作线程逐路缓存成功写入的音量，失败通道最多尝试四次，每次重试安排在至少 25 ms 后。新目标可立即进入处理。`AMP_DIG_VOL` 的音量更新只改动位 `13:3`，沿用 0.5 ms 软过渡。
- 启动播放前应用当前音量。停止播放或切换诊断设置时，暂停工作线程并等待已经开始的操作完成。停止时同步保留功放状态采样。诊断设置改变后，重新同步每路音量缓存。
- 关机通过同一个原子状态关闭新 I2C 事务入口，并在取得总线独占权后执行静音、功放和升压关闭。若约 5 ms 后仍有事务持有总线，记录 `t970_audio_halt` 位 `0x20000` 和超时日志，随后由平台关机流程继续执行。

## SMB5

`elish_power_spmi_read` 的只读白名单增加 Type-C `0x215` 与 MISC `0x216`。电池线程在每次原有的 10 秒采样轮中先更新电池属性，再按同一轮次编号记录以下 39 个寄存器。

| 外设 | PPID | 寄存器地址（十六进制） |
| --- | --- | --- |
| CHGR | `0x210` | `1006 1007 100B 100D 1042 1043` |
| DCDC | `0x211` | `1106 1107 1108 110A 110B` |
| USBIN | `0x213` | `1307 1308 1309 1310 1340 1342 1362 1363 1365 1366 1370 1380 1381 1384` |
| Type-C | `0x215` | `1506 1507 1508 1509 150B 150D` |
| MISC | `0x216` | `1607 1608 1609 160A 1610 1651 1653 1661` |

每个外设输出一行，`raw` 依照表中的顺序为每个寄存器打印两个十六进制字符。某次读取失败时，`failed` 标记该寄存器，`uncollected` 标记该外设余下的寄存器。掩码从最低位开始对应表中顺序，缺失的 `raw` 字节显示为 `00`。下一外设继续读取。

## 离线验证

独立 Git 副本 `work/replay` 固定在 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。两份补丁分别及组合通过 `git apply --check`，分别通过 `git apply --check --index`。实际应用后通过 `git diff --check`，三个文件逐字节匹配实施副本。原构建机 `wt-b2-persist` 的分支为 `feat/b2-daily-persist`，HEAD 为同一提交，前后状态均干净。[应用检查](work/evidence/patch-check.log) · [原工作树检查](work/evidence/original.after)

在原构建机的 WSL 中沿用 v4 构建脚本和 `IOPlatformExpert.cpo.json` 编译记录。目标 Clang 为 `/opt/unixnu-linux/llvm/bin/clang-24`，版本 `24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`。源码通过标准输入传入，目标文件通过标准输出返回。编译启用 `-Wall -Wextra -Werror`，沿用 v4 验证的警告抑制选项。编译记录 SHA-256 为 `ea64090c41c38ea3f44f93c002b2215c1bdd5582df66e705df5c5e9f9dd7e6a5`，构建脚本 SHA-256 为 `2fa1f4f85aac6eed4e68a703e71ce1efaf91fe9e4568779ffc8a23cd0dfb87cf`。[编译命令](work/evidence/patched/T970Audio.json) · [复现脚本](work/verify-compile.py)

| 文件 | 错误 | 警告 | 新增未定义符号 | 未定义符号总数（原版 → 补丁） | 导出符号 |
| --- | ---: | ---: | ---: | ---: | --- |
| `T970Audio.cpp` | 0 | 0 | 0 | 59 → 56 | 23 个，集合一致 |
| `ButtonProbe.cpp` | 0 | 0 | 0 | 17 → 17 | 7 个，集合一致 |
| `ElishBattery.cpp` | 0 | 0 | 0 | 216 → 216 | 19 个，集合一致 |

六次编译均返回 `0`，Clang 标准错误输出均为 0 字节，产物均为 arm64 Mach-O 对象。`T970Audio.o` 移除了 `_IOSimpleLockAlloc`、`_lck_spin_lock`、`_lck_spin_unlock` 三个引用。[音频符号比较](work/evidence/T970Audio.symbol-diff.json) · [按钮符号比较](work/evidence/ButtonProbe.symbol-diff.json) · [电池符号比较](work/evidence/ElishBattery.symbol-diff.json)

| 对象 | 原版 SHA-256 | 补丁版 SHA-256 |
| --- | --- | --- |
| `T970Audio.o` | `67316b3e128c8dec8fa3bd6a5f2e722b6c8130c31aa1c4560acfab8ef0c539a8` | `b02f672f998eafd81a95d6678d9f995071757869d30874a4d0da78b3b86e83bb` |
| `ButtonProbe.o` | `d216f672e392dd0653a4dd3b04979ef59f4676e8ee9fa4d8cbc5ae28fa26f753` | `ac7c0946dacad9032ec42ac8dc1fce8c07d9c25f8d11817bc34975821130aadc` |
| `ElishBattery.o` | `7995005aa042159923d0e4cad56977efdc2f1cec4a13dc83b8a6fe35fd9b2e0f` | `216846f46951ca9531e596636a8208a99c69ba5c17c89e88b0bcae78d3ea0ee8` |

实际播放、关机和 SMB5 读数属于平板运行验证，本次仅执行离线检查和对象编译。

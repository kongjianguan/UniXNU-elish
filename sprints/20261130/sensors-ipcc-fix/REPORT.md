# Elish ADSP 与 SLPI 共享资源修复

补丁为 [sensors-ipcc-shared-irq.patch](sensors-ipcc-shared-irq.patch)，SHA-256 为 `ee99b8267344bf2397eabc6d58a5b3ec4154b99a6f77d294ddb6232187ade03f`。补丁以 Run 3 已整合的板级源码为基线。该基线从 `wt-b2-persist` 的 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 构建，已应用 `sensors-merge`、`sensors-cb6-guard`、`sensors-build-dedup`、`release-recipe-consumers` 和同一轮的其余板级补丁。独立副本通过正向应用检查、实际应用、反向检查和源码字节比较。 [基线校验清单摘要](evidence/run3-source-manifest.sha256) · [补丁应用记录](evidence/patch-application.txt)

Run 3 串口在第 116 至 119 行记录 ADSP 完成 PAS 启动、SMP2P 握手与音频 APR 连接，在第 126 行记录传感器初始化停于 `StDoorbells`，返回 `-536870203`。Run 3 中两个驱动分别尝试注册同一个 SPI 229，对应 GIC INTID 261。 [Run 3 串口](../hil-run3-gfx-sensors/run-output/usb-live.log#L116)

## 实现

| 完整接收 ID | 信号 | 分发目标 |
| --- | --- | --- |
| `0x00000000` | AOP QMP | 唤醒等待 AOSS 确认的线程 |
| `0x00030000` | LPASS GLINK | 记录 ADSP GLINK 事件并唤醒 ADSP 线程 |
| `0x00030002` | LPASS SMP2P | 记录 ADSP SMP2P 事件并唤醒 ADSP 线程 |
| `0x00040000` | SLPI GLINK | 唤醒传感器线程，读取 GLINK 和 SMP2P 状态 |
| `0x00040002` | SLPI SMP2P | 唤醒传感器线程，读取 GLINK 和 SMP2P 状态 |

- **IPCC。** `ElishDspShared.cpp` 管理 `0x00408000` 的 APPS 寄存器和唯一的 GIC 注册。初始化保留 `CONFIG` 的其他位，清除 `CLEAR_ON_RECV_RD`，并先屏蔽五个可能由固件启用的信号。逐项发布回调后，才向 `RECV_ENABLE` 写入完整 ID。中断处理循环读取 `RECV_ID`，用原始完整 ID 写 `RECV_CLEAR`，然后分发，直到读到 `0xffffffff`。未登记的 ID 也显式清除。ADSP 与 SLPI 的中断计数各自记录收到的门铃数。
- **AOSS QMP。** ADSP 和 SLPI 共用物理地址 `0x0c300000` 的映射、一个 `QcomQmp` 状态实例和一把线程锁。线程锁覆盖链路握手、写入请求、发送门铃与确认。两个 DSP 分别发送自己的 `load_state`。等待线程先登记等待，再复查邮箱，避免漏掉并发抵达的确认。发送超时保留未确认的请求，后续调用须等到上一条请求的邮箱长度清零才可写入，防止迟到的确认清除下一条请求。
- **RPMh。** `ElishRpmh.cpp` 在现有 RPMh 线程锁下保存 ADSP 与 SLPI 各自的 `lcx.lvl` 和 `lmx.lvl` 请求，对每条轨写入两个请求的最大值。两次写入均成功后才更新记录。写入失败时尝试恢复两条轨此前的聚合值，恢复失败时记录返回码。交接时只释放提出交接的客户端请求，成功后记录交接完成。
- **SMEM。** 两个 DSP 的分配入口共用一把 APPS 线程锁。持有线程锁时访问 `0x01f43000` 的 TCSR 硬件锁，取得 owner `1` 后才分配，先释放硬件锁再释放线程锁。硬件锁等待有上限。ADSP 和 SLPI 继续访问各自的 SMEM 分区。

共享代码由 `scripts/build-elish-audio.py` 编入 `libElishAudio.a`。传感器对象使用该库中的共享符号。补丁涉及四个 C++ 源文件、公共头文件和音频归档配方。

## WSL 编译与链接

验证目录为 Laptop-Misaka WSL 的 `/tmp/elish-sensors-ipcc-20261130.URtbqL`。补丁应用到 `source/`，然后将该源码副本、Run 3 构建树和两棵原始工作树在独立挂载空间中设为只读。对象文件、依赖文件、归档和链接结果写入 `output/`。构建前后的源码清单一致。 [挂载和执行记录](evidence/verification.log) · [源码清单](evidence/source.sha256)

编译器为 `Clang 24.0.0git`，LLVM 提交 `58c46bae21181fb4240cf964461bea738d96d50e`，目标为 `arm64-apple-ios17.0`。四个对象复用 Run 3 的 `IOPlatformExpert.cpo.json` 和原归档构建器的 `compile_command()`。保留 Run 3 的头文件、编译选项及 `-Werror`，将记录中的路径映射到 Run 3 实际构建树与独立源码和输出目录。原始 C++ 配方 SHA-256 为 `ea64090c41c38ea3f44f93c002b2215c1bdd5582df66e705df5c5e9f9dd7e6a5`。

| 对象 | 退出码 | 错误 | 警告 | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| [ElishDspShared.o](evidence/ElishDspShared.command.txt) | 0 | 0 | 0 | `ec0f71ddb805066b789b7ca92fb02fdb8e6af11eae0f8a1f18e3322f541cf5fe` |
| [ElishRpmh.o](evidence/ElishRpmh.command.txt) | 0 | 0 | 0 | `491cc71f87045ce6ef2a01bb292b5ad4491fd8c7b8f5ef5b4b293b80405d2d87` |
| [T970Adsp.o](evidence/T970Adsp.command.txt) | 0 | 0 | 0 | `cb3ad39e57322b52225f42953e2de230f69c1ad1b70e50fe61adb86d5f8c0e65` |
| [T970Sensors.o](evidence/T970Sensors.command.txt) | 0 | 0 | 0 | `00741dd79b87a357a87f7562733c74353e40762470f2b4b2583eb5555465f517` |

局部重建只替换 `libElishAudio.a` 和 `libNativeLegacyDisplay.late.a` 副本中的受影响成员，再用 Run 3 其余已编译对象和真实依赖执行 XNU 重链接。两份归档各自通过更新成员唯一性检查。重链接使用 Run 3 的链接记录，保留归档加载方式。`ld64` 使用 `-Z` 关闭宿主机默认搜索路径，省略不存在的 `fakeroot` 平台库目录，并以 `-fatal_warnings` 执行。 [编译器展开的链接命令](evidence/relink/clang-driver.txt) · [实际链接命令](evidence/relink/command.txt)

链接退出码为 `0`，错误和警告均为 `0`，重复定义为 `0`，`llvm-nm -u` 输出为零字节。Mach-O 头显示 `ARM64 EXECUTE NOUNDEFS PIE`。六个共享入口与两个 DSP 启动入口各有一个定义。重链接产物 SHA-256 为 `51a7f01f39568916a2bf0c60ea36c2b4bd0dff969ea249e1e1c5281b38bf983d`，保存在 WSL 的 `output/relink/mach.development.bcm2837.sensors-link-check`。 [链接日志](evidence/relink/link.log) · [未定义符号输出](evidence/relink/undefined.txt) · [Mach-O 头](evidence/relink/macho-header.txt) · [已定义入口](evidence/relink/defined.txt)

`wt-b2-persist` 与 `UniXNU` 的 HEAD、Git 状态、暂存差异和未暂存差异的构建前后记录逐字节一致。`wt-b2-persist` 处于干净状态。`UniXNU` 原有未暂存差异的 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`。 [构建前记录](evidence/worktrees-before.txt) · [构建后记录](evidence/worktrees-after.txt)

复验脚本和每个对象的完整命令随报告交付。`verify-run3.sh` 从独立 `input/` 读取改动文件，与 Run 3 原始覆盖层生成补丁并检查，再调用编译和链接脚本。改动文件可由交付补丁在 Run 3 覆盖层副本上应用得到。 [隔离验证脚本](evidence/verify-run3.sh) · [编译脚本](evidence/compile-run3.py) · [链接脚本](evidence/relink-run3.py)

本次验收范围为离线编译和链接。IPCC 门铃分发、AOSS 确认、RPMh 交接以及音频与传感器并行运行仍待平板实机验证。

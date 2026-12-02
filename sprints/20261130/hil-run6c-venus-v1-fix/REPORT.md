# Elish Run 6c · Venus V1

2026 年 11 月 30 日。在 WSL 的 `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-06c` 中重建内核并打包。候选镜像为 203,497,472 字节。[候选镜像](review-input/images/elish-v2-b2-persist-v4-sprint-hil-06c-hil.img)

| 产物 | SHA-256 |
| --- | --- |
| Run 6c 候选镜像 | `aba5fac9e513cf09d0f3ce61bfc43eda4a444ab0d7c0245a85a366af0954d110` |
| Run 5b 基线镜像 | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6c `kernel.macho` | `40331473a7dfcf4b3418d3a986c26f313521ac5a3444badf8fe6b62032cf5832` |
| Run 6c 发布配方 | `2850c5fe874aa21cfa45b41b4d1345df9218a9520e69d9fbc87c0179dd2cace9` |
| Run 6b 源镜像 | `16cbb90bbcc7e06fc52a9c3e238771dbb8cf448a729a3987e250713153dc7f04` |

## 修复和链接证据

- **B02**。旧版 RPMh 请求最多各读取一次 TCS1 的 `STATUS` 和 `IRQ_STATUS`，随后启动独立的 20 ms 预算。TCS1 仍有同地址请求在执行时，旧版路径拒绝该地址。其余地址可以使用 TCS0。TCS1 的有时限恢复仅由 Venus 发起。链接后的 `writeLocked` 在 `0xfffffff00c0c0d10` 调用 `ProbeVenusSlotIdle`，随后在 `0xfffffff00c0c0d1c` 读取请求起始时间。[RPMh 源码](review-input/source/package/T970Rpmh.inc) · [反汇编](linked-b02-b05.asm)
- **B05**。在 `awaitingReply=false` 时开放 INTID 206，让处理程序确认空闲期间收到的通知。准备命令时保持生产者索引原值。持 `irqLock` 复查队列及 VIDC 状态、登记等待状态，然后发布索引并写门铃。回调入口读取 `CMD.read` 和 `MSG.write`，只解析当时已发布的回复。释放队列内存要求 INTID 206 已解除注册。Mach-O 在 `0xfffffff00c0d4b0c` 和 `0xfffffff00c0d4b10` 读取队列，随后在 `0xfffffff00c0d4b28` 加锁。发送路径在 `0xfffffff00c0d516c` 登记等待，在 `0xfffffff00c0d560c` 发布索引，在 `0xfffffff00c0d5624` 写门铃。[中断源码](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp) · [HFI 源码](review-input/source/drivers/ElishVenus/ElishVenusProto.cpp) · [反汇编](linked-b02-b05.asm)
- Run 6c 补丁涉及四个源文件。比较了 Run 6b 与 Run 6c 的 19 个编译对象，其中 `ElishRpmh.o`、`ElishVenusPlatform.o` 和 `ElishVenusProto.o` 的字节有变化。两份镜像的 FAT 清单只有 `kernel.macho` 的哈希不同。沿用 Run 6b 已核验的 DarwinBoot 和固件传输内容。[补丁](review-input/run6b-to-run6c.diff) · [FAT 清单](review-input/images/fat-inventory.json) · [固件回执](review-input/images/transport-receipt.json)

## 审查

| 关卡 | 结果 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`，522 项检查，包括 12 项内核符号检查。[日志](stage1.log) · [JSON](review-input/images/preflight/report.json) |
| Stage 2 | `BLOCK (1 BLOCKs)`。全新只读 `auto/gpt-6.2-sol` 会话以 `ultra` 推理强度审计了本表对应的镜像。B01、B02、B03、B04、B06 均通过。B05 仍为阻塞项。[独立裁决](stage2-verdict.md) · [审计日志](stage2.log) |

B05 剩余问题在回调取样与确认中断之间。旧回调可以在进入时记录旧队列位置，等待 `irqLock` 时遇到固件提交新回复。它取得锁后可以确认新的 VIDC 电平，再依据旧队列位置拒绝该回复。如果固件未重新触发中断，工作线程将等到超时。现有的离线证据只提供共享电平状态与队列位置，缺少记录每次通知对应哪条命令的硬件或协议证据。[独立裁决](stage2-verdict.md#b05--intid-206-can-acknowledge-a-reply-it-cannot-credit)

从 Mac 上的候选镜像重新提取并核对了内核及固件。WSL 审查包的文件哈希在传输后逐项通过验证。[镜像回读](local-packed-proof.json) · [审查包 SHA-256](review-packet.sha256)

## 隔离

- 构建前后，`wt-b2-persist` 的 HEAD 均为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树状态为空。
- UniXNU 核心的未暂存 diff SHA-256 始终为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存 diff 为空。[保护记录](stage1.log) · [WSL 最终回读](final-wsl-check.log)
- 本轮只执行离线构建、打包和审查。平板访问、Fastboot 调用和 `run_win_hil.ps1` 调用均为零。实际 TCS1 寄存器故障恢复和 HFI 中断时序仍属于真机观测。

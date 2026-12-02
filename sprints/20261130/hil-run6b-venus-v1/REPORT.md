# Elish Run 6b · Venus V1

2026 年 11 月 30 日。候选镜像在 WSL 的 `build/sprint-hil-06b` 中构建，大小为 203,497,472 字节。

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-06b/candidate/images/elish-v2-b2-persist-v4-sprint-hil-06b-hil.img
```

| 产物 | SHA-256 |
| --- | --- |
| Run 6b 镜像 | `16cbb90bbcc7e06fc52a9c3e238771dbb8cf448a729a3987e250713153dc7f04` |
| Run 5b 基线镜像 | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6b `kernel.macho` | `d0dc804505d5f3ad3cb883509286b3c35e68c60323ca4c9d37e7e031b9d284b3` |
| Run 6b 发布配方 | `56d6dfb4ec3bd4b1d1652f7f44f26abd131240a693ff6f20011fb9b53de81108` |
| Venus 修订补丁 | `bf9d6fe17ab4206a1b387f133927abdca8c75fdfd79a7ecbe3630619dcdae96b` |

[镜像副本](review-input/images/elish-v2-b2-persist-v4-sprint-hil-06b-hil.img) · [修订补丁](inputs/venus-stage-a-probe-v2.patch) · [打包脚本](pack-run6.py) · [构建日志](final-build.log)

## 审查

| 关卡 | 裁决 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`，519 项检查。运行了全部 8 项 Run 5b 内核符号检查和 4 项 Venus 新增内核符号检查。[报告](review-input/images/preflight/report.md) · [JSON](review-input/images/preflight/report.json) |
| Stage 2 | 只读独立会话已启动。[裁决](stage2-verdict.md) |

## B01–B06

| 项目 | 修复 |
| --- | --- |
| B01 | RPMh 读取发送 `0x108`。`WRITE` 位 16 为零，保留 bit 8 响应请求，且读取请求不写入 `CMD_DATA`。ARC 和 BCM 从 APPS DRV2 读取同一投票方的值。BCM 记录并回读 `VALID` 和原始投票字段。[传输](review-input/source/package/T970Rpmh.inc) · [电源](review-input/source/drivers/ElishVenus/ElishVenusPower.cpp) · [硬件依据](review-input/stock-evidence/rpmh-and-videocc-references.md) |
| B02 | Venus 使用已核对空闲的 ACTIVE TCS1。超时后用新的时间预算收割完成状态并恢复槽位。仍未完成时只隔离自有的 TCS1，清除共享软件占用状态，由后续请求在证明完成后收割。ADSP 和 SLPI 可继续选择 TCS0，同地址的重叠操作会被拒绝。[源码](review-input/source/package/T970Rpmh.inc) |
| B03 | 在 VideoCC、SMMU、RPMh 和 PAS 操作前确认 INTID 206 无软件和硬件占用，注册保持屏蔽，并验证 Group 1、level、优先级 `0xa0`、禁用状态和启动核心的 `IROUTER`。检查 VideoCC 两个域的占用状态后才安装 SMMU 路由并投票。[探针入口](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp) · [GIC](review-input/objects/run6/ArmCpu.cpp) |
| B04 | 退场逐项处理总线、PAS、GIC、SMMU 和电源。SMMU 安装失败时在同一把锁内恢复两条 SMR、S2CR 和上下文。恢复失败时，Audio、Wi-Fi、蓝牙和 SLPI 的共享分配器会避开仍被预留的槽位和上下文银行。GCC AXI、VideoCC reset 和根时钟按保存字段有界重试。DMA 释放要求总线空闲、PAS 停机及路由恢复均已验证。[清理](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp) · [SMMU](review-input/source/drivers/ElishVenus/ElishVenusDma.cpp) · [共享分配器](review-input/source/package/ElishAppsSmmu.h) · [reset](review-input/source/drivers/ElishVenus/ElishVenusPower.cpp) |
| B05 | 每条命令先屏蔽并排空 INTID 206，直到完成 doorbell 及 GIC、VIDC 和消息队列的回读才重新开放。回调要求交付晚于 doorbell、固件已消费该命令，并在该次 INTID 206 交付中读取匹配回复。截止时间依据交付和处理时间，工作线程晚醒时仍可读取有效回执。[HFI 事务](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp) |
| B06 | 保留 Run 5b 有序符号列表并追加四个 Venus 条目。`_t970_sensors_start`、`_elish_haptics_start`、`elish_slpi_dma_start(ElishSlpiDma*)`、`elish_apps_smmu_lock()` 均在最终 Mach-O 上通过 Stage 1。[配方](review-input/release-recipe.toml) · [Stage 1 JSON](review-input/images/preflight/report.json) |

## 镜像回读

- DarwinBoot 使用 Run 5b 原始构建输入重编译，记录 Venus 专用保留区 `[0x86e00000, 0x87300000)`。引导装载器使用最终 EFI 内存图核验区间，内核逐页检查是否由 XNU 管理。BootShim、DTB 和 FD 内另外 111 个模块逐字节匹配。Audio DMA 起始地址为 `0x87300000`。[装载器日志](loader-build.log) · [固件回读](review-input/images/transport-receipt.json)
- FAT 和 addon 直接从两份镜像回读。保留原有 79 个 addon 文件的顺序、权限和内容，其中有 44 个 SLPI 资产及已签名 Metal 模块。J120 WebKit.GPU 的两个策略为 512/512 MiB，信任缓存、Data 种子及 11 项文本修正匹配 Run 5b。13 个 Venus 固件文件以 `0444` 打包。引导参数共 56 项和 963 字节，唯一本轮新增项为末尾的 `elish-venus-probe=1`。[镜像回读](local-packed-proof.json) · [FAT 清单](review-input/images/fat-inventory.json)
- 构建前后 `wt-b2-persist` 的 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树状态为空。UniXNU 核心未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空。构建写入限于 06b。平板访问、Fastboot 调用和 Windows 暂存写入均为零。[WSL 最终读取](final-wsl-check.log) · [只读挂载记录](stage1.log)
- EFI 实机内存图、共享控制器故障恢复、PAS 起停和每条 HFI 命令的中断交付仍待真机观察。HFI 在重新开放中断之前看到挂起通知或队列变化时会结束探测，实际设备的响应时序需要真机记录。

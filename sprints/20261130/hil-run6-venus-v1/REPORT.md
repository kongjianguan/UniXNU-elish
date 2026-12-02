# HIL Run 6 · V1 Venus 离线审查

2026 年 11 月 30 日。Xiaomi Pad 5 Pro，iPadOS 17.7.11（21H461）。候选镜像由 Run 5b 隔离构建，大小为 203,497,472 字节。

```text
/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/sprint-hil-06/candidate/images/elish-v2-b2-persist-v4-sprint-hil-06-hil.img
```

| 产物 | SHA-256 |
| --- | --- |
| Run 6 候选镜像 | `c4a16013630075ce8faeed18e2b0e8f4bb9848f665553afe790e10792c65aa74` |
| Run 5b 基线镜像 | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6 `kernel.macho` | `07f46998db7e6206c33695c5a3604310dd78c6f04e7ae0a34f3867423ae0dd46` |
| Run 6 发布配方 | `68553a873ee5104a5f97f03320f37edb816e6ef0c3365b3f348f2b91e964db74` |
| Run 5b `kernel.macho` | `938d8ca8eb38c5e3048eb307bfec7c2e1cd53de7b4c2aa389e1ea81dcb72af74` |
| Run 5b 发布配方 | `793bb7f744b613ba8e93ae94a64a05c8f6e02d58b8a454191c95bdeab4321d21` |
| Venus 补丁 | `b294947595811548f578b2a5deea4793423c6f27d46956f16d69fae99edb44d8` |

[本机镜像副本](review-input/images/elish-v2-b2-persist-v4-sprint-hil-06-hil.img) · [WSL 最终复核](final-wsl-check.log) · [发布配方](review-input/release-recipe.toml)

## 审查

| 关卡 | 裁决 |
| --- | --- |
| Stage 1 | `PASS (0 blocks)`，518 项检查。隔离副本中的 `verify-release-invariants.py` 增加 Venus 固件条目数量、权限、长度和哈希核验。发布配方保留 Run 5b 的内核符号规则。候选镜像与构建收据以只读方式挂载。 [报告](review-input/images/preflight/report.md) · [执行日志](final-stage1.log) |
| Stage 2 | `BLOCK (5 BLOCKs)`。全新的 `auto/gpt-6.2-sol` 会话使用 `ultra`、只读沙箱和临时会话。审查前后复核了审查包的 1,232 个文件。裁决中的镜像、基线、内核和配方哈希均与 WSL 和本机副本一致。 [独立裁决](stage2-verdict.md) · [执行日志](stage2.log) · [哈希复核](stage2-check.log) |

## Stage 2 阻断项

1. **B01 硬件占用确认太晚。** 探针在确认 VideoCC 和现有 Venus 使用者之前，已写入 APPS SMMU 路由、RPMh 请求和接口时钟。INTID 206 的占用检查也晚于 PAS 启动和 VIDC 中断寄存器操作。 [探针入口](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp#L241) · [供电路径](review-input/source/drivers/ElishVenus/ElishVenusPower.cpp#L158) · [中断注册](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp#L169)
2. **B02 RPMh 无法证实恢复了原有请求。** TCS 响应未经验证是否代表 APPS 的原始投票，BCM 的 `VALID` 位也在保存和回读时被屏蔽。读取分支发送 `0x10008`，保留第 16 位的写入标志。初始请求超时还可能留下待完成事务，导致后续 ADSP 和 SLPI 写入被拒绝。 [RPMh 保存与恢复](review-input/source/drivers/ElishVenus/ElishVenusPower.cpp#L62) · [TCS 请求编码](review-input/source/package/T970Rpmh.inc#L337) · [请求与超时状态](review-input/source/package/T970Rpmh.inc#L376)
3. **B03 复位解除失败可能仍打印回收成功。** 停机恢复清单遗漏 AXI0 和 MVS0C 的复位位。 [复位路径](review-input/source/drivers/ElishVenus/ElishVenusPower.cpp#L48) · [恢复路径](review-input/source/drivers/ElishVenus/ElishVenusPower.cpp#L207)
4. **B04 局部停机失败会跳过其他资源回收。** GIC 注销失败可以跳过 SMMU、时钟和供电恢复。第一条 SMMU 路由读回失败也可以跳过第二条路由和 context bank 的恢复。 [停机路径](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp#L204) · [SMMU 恢复](review-input/source/drivers/ElishVenus/ElishVenusDma.cpp#L198)
5. **B05 HFI 可能接受无关中断或超时回复。** IRQ 计数增加无法与单条请求关联，成功判定也先于 300 ms 截止检查。 [HFI 交换](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp#L103)

五项阻断均涉及指定 SHA-256 的 Venus 补丁。候选镜像保留供离线复核，真机启动资格为阻断。

## 镜像证据

- WSL 在 `unshare -Urnm --propagation private` 下应用原始 Venus 补丁、构建和打包。内核强定义包含 `elish_venus_probe_start`、`armcpu_spi_attach_scoped` 和 `armcpu_spi_detach_scoped`。Mach-O 未定义符号为零，生效的 `kern_exec.c` 在 addon 安装后调用 Venus 入口。五项受控指纹随链接地址变化，关联的 `bsd_init.o`、`ElishUfs.late.o` 和 `T970WifiNet.late.o` 在两轮中逐字节相同。 [补丁应用](review-input/patch-application.log) · [链接证据](review-input/linked-evidence.log) · [反汇编](review-input/images/disassembly)
- 直接读取两份镜像的 FAT 与 addon。原有 79 个 addon 文件的顺序、权限和内容逐项一致，包含 44 个 SLPI 资产与签名 Metal 模块。J120 WebKit.GPU 的 `XPCService` 和 `Daemon` 均为 512/512 MiB。13 个 Venus 文件以 `0444` 打入 `firmware/venus/`，逐项匹配原厂清单和发布配方。信任缓存、Data 种子和 11 项文本修正逐字节一致。引导参数仅在末尾增加 `elish-venus-probe=1`，共 56 项、963 字节，距离配方上限 1,000 字节还有 37 字节。 [镜像回读](local-packed-proof.json) · [FAT 文件清单](review-input/images/fat-inventory.json) · [原始文本字节](review-input/donor-fixup-bytes.json)
- ADT 新增 `elish-venus-carveout=0`，并将 `[0x86e00000, 0x87300000)` 加入保留区清单。该区间完全位于 EFI 的 PIL Reserved 区间 `[0x86200000, 0x92700000)`，与 UEFI FD、UEFI Stack 及从 `0x87300000` 开始的 Audio DMA 区间无交集。DarwinBoot 使用当前 `ExitBootServices` 尝试的内存图检查保留区的类型、覆盖率和 XNU 窗口，XNU 在接触硬件前逐页检查是否由 `pmap` 管理。实际 EFI 描述符和 `pmap` 回读有待真机记录。 [UEFI 内存布局](review-input/loader/source/MemoryMapLib.c#L20) · [DarwinBoot 核验](review-input/loader/source/DarwinBoot.c#L703) · [XNU 核验](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp#L45)
- DarwinBoot 由 Run 5b 原始 EFI 构建输入编译，只应用 Venus 保留区补丁。原始 EFI 可执行文件与 Run 5b 镜像内提取件逐字节相同。原始 `ElishHilWatchdog.h`、`ElishHilEntry.S` 和其余链接对象保持原样。Android 传输中的 BootShim、DTB 及 FD 内其余 111 个模块逐字节一致。 [DarwinBoot 构建](review-input/loader-build.log) · [原始输入收据](review-input/loader/firmware-report.json) · [镜像传输回读](review-input/images/transport-receipt.json)

`wt-b2-persist` 的 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作树状态为空。UniXNU 核心未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空。平板访问、Fastboot 调用与 Windows 暂存目录写入均为零。PAS 验签与停机、INTID 206、HFI 回复、固件版本及 Audio、GPU、UFS、USB 真机回归仍需实测。 [工作树与镜像复核](final-wsl-check.log)

# Elish Venus Stage A 实施报告

日期为 2026 年 11 月 30 日。基线为 Run 3 `wt-b2-persist` 的冻结构建 overlay，设备工作树 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`。Run 3 中保留的 304 个跟踪文件逐项通过 `source.sha256`。新增代码、构建输出和验证副本位于 LAPTOP-MISAKA 的 WSL `/tmp/venus-stage-a.VRu9AyvK`。 [冻结源码散列](evidence/source.sha256) · [原工作树前后记录](evidence/before.txt) · [结束记录](evidence/after.txt)

补丁为 [venus-stage-a-probe.patch](venus-stage-a-probe.patch)，SHA-256 为 `b294947595811548f578b2a5deea4793423c6f27d46956f16d69fae99edb44d8`。在另一个冻结树副本执行 `git apply --check` 和完整应用，应用后的文件内容与编译输入逐项一致。 [散列凭据](evidence/patch.sha256) · [变更文件](evidence/patch-files.txt)

## VPOWER

- `elish_venus_probe_start` 从 addon 安装后的内核入口调用。启动参数的字符串值必须恰好是 `1`。参数缺失或取值不匹配时直接返回，位于工作线程创建、文件读取、MMIO、时钟、SMMU 和 PAS 操作之前。默认板级配方省略该参数。 [入口反汇编](evidence/gate-disassembly.txt)
- 板级配置把 `[0x86e00000, 0x87300000)` 加入 `darwinboot-memory-outside-kept`。DarwinBoot 在每次 `ExitBootServices` 尝试前用同一份 EFI 内存图核对 5 MiB 每页的 `EfiReservedMemoryType`，同时排除重复描述和 XNU 启动窗口重叠。校验成功后才写入 `/chosen/elish-venus-carveout = 1`。XNU 再按自己的页大小对整个区间调用 `pmap_valid_page`。 [原厂资源与内存归属](../venus-hw-decode/REPORT.md#mmio内存时钟和电源)
- 在 `elish_smmu::Guard` 内验证 IDR、扫描有效 SMR 的掩码，领取两个空槽和同一个空闲 context bank。读取 `ID2` 选择地址宽度。`ArmSmmu4K` 为 IOVA `0x25800000` 建立完整的 3 MiB 映射，共 768 个 4 KiB 页。页表与队列分别分配，队列使用 Normal Non-Cacheable 属性。先验证上下文及 TLB，再提交 S2CR，最后置位 `0x2100` 和 `0x2500` 对应的有效 SMR。清理时逐项恢复快照，并报告探针开始时已存在的路由是否变化。 [APPS SMMU 占用证据](../venus-hw-decode/REPORT.md#smmu-银行和-sid)
- 在公用 RPMh 锁保护下读取 APPS DRV2 的 MMCX、MX 和互连票值，保留已有较高请求并逐项核验回读。经过 GCC Video AHB、VideoCC AHB/XO、MVS0C GDSC、AXI0/MVS0C reset、AXI0 和 MVS0C 时钟、MVS0 GDSC 和 MVS0 时钟进入 VIDC。Stage A 使用 VideoCC 的 19.2 MHz XO 父时钟，不编程 PLL。结束时按相反方向恢复自有寄存器位和 DRV2 原值。 [板级时钟与时序](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#videocc-gcc-gdsc-and-resets)
- 先把原厂分段读取到内核私有缓冲区并校验大小和 SHA-256，再用 `QcomMdt` 验证重定位范围、逐段区间及签名元数据。PAS 9 依次执行 `INIT_IMAGE`、`MEM_SETUP`、段加载与 BSS 清零、`AUTH_AND_RESET`。元数据缓冲区固定在 SCM 可访问的 32 位物理范围内，调用前清理缓存。每个 PAS 调用分别记录传输码和安全世界返回值。 [原厂 ELF 程序头](evidence/firmware-elf.txt)

## VHFI

- 独立工作线程初始化 192 字节队列头、三个 819200 字节队列和 4096 字节 SFR。以字为单位验证环形队列索引，以字节为单位核对包长、已发布数据量和环绕边界。`CTRL_INIT` 等待有上限。 `SYS_INIT` 成功后才请求 image-version，分别等待 `SYS_INIT_DONE` 和 `SYS_PROPERTY_INFO`。 [HFI 寄存器与队列布局](../../venus-hwdec/VENUS_HWDEC_BLUEPRINT.md#venus-hfi-6xx-bring-up)
- SPI `174` 以 level 模式注册为 GIC INTID `206`。主中断处理函数确认 IRIS2 中断并记录计数，实际回复由工作线程读取。每个请求都要求在 300 ms 内取得对应的 HFI 回复和新的硬件 IRQ。中断看门狗或单次探针达到 32 个中断时屏蔽线路。 `SYS_PROPERTY_INFO` 沿用 ABI 补丁的 128 字节版本字段边界，检查属性数、属性 ID、可打印字符及原厂版本 `VIDEO.VPU.1.0-00099-PROD-1`。 [ABI 参考补丁](../dag-next-venus-periph/venus-d5500-abi.patch)
- 退场时屏蔽 HFI 和 GIC，等待 IRIS2 的 NoC 与调试桥静止应答，调用 PAS `SHUTDOWN`。SPI 注销等待 GIC active 位清除并恢复原配置。然后撤销两条 SMR，同步上下文 TLB，恢复银行和 S2CR，归还 DMA、时钟、GDSC 和供电。无法证实 DMA 静止、PAS 停机或 SMMU/TLB 恢复时，探针隔离相关资源并终止，避免把可能仍被设备访问的页面归还给分配器。

## 固件清单

原始输入为 WSL `/home/misaka/workspace/unixnu-elish-build/build/venus-firmware-audit.cGgIyWyc/` 中的拆分镜像，由原厂 `modem.img` 的 `/image/venus.*` 提取。镜像 SHA-256 为 `b9f9774b76f3ed134946444bc7d8db3566e89fca22601525d2e980f58b5cf085`。发布脚本的 `--venus-firmware` 选项验证固件后以 `0444` 打入 `firmware/venus/`。复读真实 Run 3 addon 的 77 个原条目和 13 个固件文件，并逐项比较内容、模式与摘要。 [提取记录](../venus-hw-decode/evidence/stock-venus.txt) · [打包回读结果](evidence/addon-replay.json)

| `firmware/venus/` 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `venus.mdt` | 8,220 | `2071cea28950b6b5621154fd43756b989b57ba38cffb3951f7dbd2c02413b130` |
| `venus.b00` | 692 | `7db9c355f1c3d68172223fd8005933cb251827540d795d7d5fd90aca30bbd2d3` |
| `venus.b01` | 7,528 | `b2aaf63e1a2765d22d9e7f2053787ee3f0db897eebb71a868c547dd3ac343642` |
| `venus.b02` | 300 | `f2525d1c67539ab9f040a5f319f677f9dc6fea9cc18e4ea20ca1117c5aff391e` |
| `venus.b03` | 20 | `5c810efcddb8df1e523c99097d5609a278f722e56b7ce575e5ba1f04726e22f4` |
| `venus.b04` | 20 | `256daa02632b4e3fc8b3d469a5b8fe89f8aca35b37911a24b66e786e24fca942` |
| `venus.b05` | 20 | `7a1b9d5dff73c70276f9b18b6440f9a8d674b446ece36dc3f44dead3da04e5a8` |
| `venus.b06` | 20 | `c047e67c4b16a8630345deae029a22c3b245c35df5485e7e172b23a2380a6bd9` |
| `venus.b07` | 24 | `1881c2584c0e18865c5f1575905251e46795a98a1cbacb78a5ad4b8448cdfbbc` |
| `venus.b08` | 16 | `17b5bbea81099abafc9cf970586f97ee4d198e01dd80a7d63ef129f6407cc808` |
| `venus.b09` | 884,512 | `7d2a1b29c522989aa45a9e37fd8a0538d8cdfe1f4448f0469dfb8ed7cdba3cb9` |
| `venus.b10` | 41,360 | `8760ab0897f050be2a3f690eb89a489088d3082b2ee7ace0280f1dfcc3a5df44` |
| `venus.b19` | 32 | `43b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424` |

## 构建与验证

| 验证 | 结果 |
| --- | --- |
| WSL Clang 24 | `24.0.0git`，提交 `58c46bae21181fb4240cf964461bea738d96d50e`。沿用 Run 3 的 `IOPlatformExpert.cpo.json` 和 `kern_exec.o.json`，使用 `-Werror`，单独抑制旧头文件和旧代码上触发的诊断，完整参数见 `evidence/*.command.json`。5 个 Venus 对象、`ElishRpmh.o`、`ArmCpu.o`、`kern_exec.o` 共 8 个 ARM64 Mach-O 对象，0 错误，0 警告，反汇编无 DIT。 |
| 归档与局部链接 | 生成 `libElishVenus.a` 并重新归档 `ArmCpu.o`，原 ArmCpu 对外符号全部保留。局部 Mach-O 链接带入 Run 3 的 QcomMdt、固件读取、RPMh 和 ArmSmmu4K 实际对象。9 个指定符号为强定义，639 个内核引用逐个在冻结的 Run 3 kernel 中核实。 |
| DarwinBoot | 使用 Run 3 留存的 CLANGPDB 配方生成 LLVM bitcode 并链接为 ARM64 EFI 驱动，替换合格 FD 内的 DarwinBoot，另 111 个模块逐字节一致。单独使用 Clang 24 关闭 LTO，并验证产物为 ARM64 COFF。 |
| 工作树保护 | `wt-b2-persist`、`UniXNU` 的 HEAD、工作树状态、暂存和未暂存差异摘要在前后记录一致。 |

[编译日志](evidence/clang24-build.log) · [对象和链接摘要](evidence/objects.json) · [链接符号](evidence/linked-symbols.txt) · [UEFI 对象校验](evidence/darwinboot-objects.txt) · [UEFI Clang 24 编译记录](evidence/darwinboot-clang24.log) · [FD 替换回执](evidence/firmware-report.json)

同一 WSL 验证目录可用 `bash /tmp/venus-stage-a.VRu9AyvK/run-verification.sh` 重跑目标编译、局部链接、固件回读和工作树对照。 [验证入口](work/run-verification.sh) · [编译入口](work/build-wsl.sh) · [符号与固件验证](work/verify-wsl.py) · [UEFI Clang 24 重放](work/check-uefi24.py)

本轮到达离线构建验收。最终 EFI 启动描述符、实际电源和时钟读回、PAS 验签、INTID 206、HFI 回复、停机回读，以及 Audio/GPU/UFS/USB 回归均需 V1 真机证据。本轮接触平板和调用 `fastboot` 的次数均为零。

# Track 3b (`gpuv3`) 真机实测与 `LocalVar` 根因报告

- **日期**：2026-12-21（05:08–05:33，进入黎明光照窗口，`draws_med = 207`）
- **运行**：`win73g3exp01`（`gfx-win73-gpuv3-exp-01`，`05d2cfd4...`，commit `9fe0c5f`）
- **安全与硬件状态**：`0` GPU/SMMU 故障、`0` 复位、`0` 崩溃，设备已安全回退 `fastboot`（`551038f4`）；**注意**：`115.png` 捕获到 iOS 系统弹窗 **「电池电量不足（仅剩 10%）」**（触发 36.2s 动画暂停），**已暂停一切后续 HIL 真机测试直至平板补电**。

## 1. 实测数据摘要（`win73g3exp01`，黎明 `draws_med = 207`）

- **画质复核**：`077.png`（黎明光照登录门）像素级清晰，无任何阴影/着色/UV 伪影。
- **关键 Pass 变化**（相对 `cpuv2` / `gpuv2`）：
  - **P13**（`1638×1024`，`Hidden/Internal-DeferredShading` + 天空 + 高度雾）：着色器哈希首次变动（`6541b7c5 → 3a56a6fb`），**耗时 `5473 → 5299 µs (-174 µs)`**，**`full: 190.46M → 185.06M (-5.40M)`**，**`alu: 19.63M → 19.32M`**。
  - **P09**（`819×512 4×MSAA`，黎明 `64 draws`）：`half = 144.32M` vs `full = 140.45M`（约 50% FP16 化）。
  - **P04 / P15 / P17 / P25**：着色器哈希仍未变动（`aca17156` / `9e417857` / `d8088b7d` / `a8f38e53`）。

## 2. 源码 + 真实 SPIR-V 反汇编根因定位（反盲试分析）

反汇编本机真实 `metal2vulkan` 产物 `.local/win-draw-work/trusted-01/manual/rp_default.frag.spv` 并核对 `structurize/promote.rs:1-19` 与 `lower/emit.rs:18-23` 证实：

- `metal2vulkan` 的结构化器**不为 `if/else` 合流与循环发出 `OpPhi`**，而是全部降级为 **`StorageClass::Function` 局部变量（`LocalVar`）+ 多处 `OpStore`/`OpLoad`**；`promote_single_store` 仅提升单写变量，因此所有 `if/else` 合流与循环在 `TypedModule` 中均表现为对 `LocalVar` 的 `OpStore`。
- `gpuv2`/`gpuv3` 中 `Inst::Store` 将所有非 `GlobalKind::Io` 颜色输出的写入（包括所有 `LocalVar` 写入）无条件钉死在 FP32，导致 **P04、P13、P15、P17、P25 中任何经过 `if/else` 的着色链路全部被反向污染回 FP32**。

## 3. 补电后下一步计划（Track 4）

1. **修复 `relax_frag.rs` 对 `Function` `LocalVar` 的数据流传播**（跟踪 `ptr_local: Vec<Option<VarId>>`，仅当某 `OpLoad(LocalVar)` 被真实高精度汇点钉死时才反向钉死写入该 `LocalVar` 的 `OpStore`，解锁 P13/P04/P09/P15/P17/P25 全部 `if/else` 分支内着色 ALU 的 FP16 化）。
2. **并行排查 CPU 编码墙（`encode_user = 18.31 ms/f`）**：定位 `workerPC` 中占活跃采样 10.9% 的 `k.madvise/a`（系统 `malloc` 大块释放）与跨帧 `Carried` 引起的 `restate_again`（`345k` 次）。
3. **如 GPU 经 `gpuv4` 后仍高于 `16.67 ms`**：利用本机已核实的 C: 盘 Mesa Turnip 交叉编译链（`mesa-85fda3.tar.gz` + `clang-20` + `ld64.lld-20` + `iPhoneOS17.5.sdk`，不占 WSL `build` 配额）推进 Pass 14 GMEM 与 Pass 26 UBWC 扫描输出优化。

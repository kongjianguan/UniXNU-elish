# Mesa A650 上游同步报告

基线为 `85fda3b36405bcaea8bffc64aa4f2651dc90770d`，官方 `main` 最新读取于 `3f9fcadebc37ff573dea8afbb32a29303db6aecb`，共 11091 个提交。Freedreno 路径涉及 886 个提交，NIR 路径涉及 551 个提交。本轮生成 29 个可按顺序独立应用的补丁，目标硬件按 `freedreno_devices.py` 确认为 `a6xx_gen3`，具备 early preamble、16 位存储与 LRZ 方向跟踪。

## 补丁范围

- `0001` 至 `0005` 覆盖 A650 固件编号、TPL1 ECO、GRAS mode、D32S8 EARLY_Z_LATE_Z 挂起和模板测试切换。`0005` 已按旧 `GPUProps` 结构手工回移植。
- `0006` 至 `0010` 覆盖 NIR invocation 展开挂起、IR3 `fmadz` 编译失败、错误浮点饱和、9 位常量偏移回绕和纹理缓冲边界比较。
- `0011` 至 `0014` 补齐描述符分配失败释放、错误码区分和 UAF 前置提交，并修复池重置后的 64 字节对齐。`0014` 的上下文已按基线结构适配。
- `0015` 至 `0019` 覆盖共享常量失效顺序、不可行 GMEM 布局、分块级别计算、跳转同步标志和未合并寄存器文件边界。`0019` 仅移植核心 `ir3_ra.c`。
- `0020` 至 `0021` 手工适配绑定描述符失效序列与寄存器读取前 WFI，保留 A650 命中路径。
- `0022` 至 `0025` 覆盖 A6xx 变换反馈计数器缩放、空片元着色器动态偏移、LRZ 清空 WFI 以及 `VPC_RAST_STREAM_CNTL` 寄存器定义。`0025` 同步修改 Freedreno Gallium 调用点。
- `0026` 至 `0029` 覆盖屏障工作组寄存器预算、`DOUBLE_ONLY` 单位修正、跨块 kill 调度与 `bary.f` DAG 顺序。`0026` 与 `0029` 已按基线 IR3 接口和 DAG 实现适配。

## 已有本地补丁核对

- 已被上游吸收或覆盖：`turnip-cs-oom-backport.patch` 对应 `584a0997c8e4e93cfd517abe7db41c369642460a`，另有 `c140fdd2d163bc3cefc29dd3f457c3a131fd1bc0` 修复命令流重置。`turnip-empty-scissor.patch` 对应 `91a36b060e966e2a1f3957c95d3184b33b03b901`。`turnip-graphics-cache-feedback.patch` 对应 `f098090d6202c532eea5f47b33a6d82312b2cd2b`，本地额外 `cache_hit &&` 条件仍需主代理判断。`ir3-darwin-build-id.patch` 对应 `cd5f847eca27b2fcca6e736835230616652e987cf`。
- 可在上游主线直接应用的旧补丁为 `freedreno-tools-nir.patch`、`ir3-fragment-consts-leave-pipeline-space.patch` 和 `turnip-shaders-shared-across-pipeline-caches.patch`。Darwin KMD、设备重启、内存交换及其他私有功能补丁因上下文和稀疏树文件差异呈现冲突，需要主代理按实际集成树重新生成。
- 详细逐补丁结果保留在 `.local/upstream/mesa/analysis/existing-main-sequence.json`、`existing-main-individual.json` 与 `existing-baseline-individual.json`。

## 实际验证

- `verify_mesa_patches.py` 从一个包含 21 个目标文件的独立副本出发，按逆序逐个撤销 29 个补丁并记录 29 个成功结果，再按正序逐个应用 29 个补丁并记录 29 个成功结果。往返后全部文件与 `work-baseline` 暂存树逐字节一致。
- `git -C .local/upstream/mesa/work-baseline diff --cached --check` 返回 0。`work-baseline` 的 21 个修改文件均已暂存，未暂存改动为空。
- 本轮未执行 Mesa 编译、着色器运行或设备测试。Mac 配额处于 WARN，编译与真机验收由主代理完成。

## 剩余缺口

- 尚未移植的高优先候选包括 fp32 `udiv` 校正链 `fa252c1c96636f48aee1ade0865383abb43bdeb1` 与 `6259aefccde52a233347e24ef31e816dbe208497`、early preamble 可推测性链 `f98021ee0c63afa0fde02b504652bd12dc6a8593` 至 `cd6564aba7dfda24e14506eb75e31b8091b55083`，以及 LRZ 系列修复。这些改动涉及较大状态传递，需要在主集成树中完成编译和 A650 设备验证。
- 本轮没有修改共享入口、主仓 Git 状态、设备或 USB，没有执行删除和 `/tmp` 写入。

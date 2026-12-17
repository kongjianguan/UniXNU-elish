# 模块 04 CPU-IRQ-CLOCK 采集实现

本目录提供可直接纳入目标 XNU 和 ArmCpu 的 CPU 调度、定时器中断采集实现，以及对应的真机端到端请求、日志复算工具和离线状态记录。当前已经完成补丁实际应用、目标内核指令核对与头文件独立编译检查。XNU 统一构建与真机采集由主工程负责人执行。

## 文件

- `cpu_irq_probe.h` 是采集实现。普通线程从 `ci_arm()` 开启单次窗口，在窗口结束后等待排空并调用 `ci_finish()` 输出 28 条 `[ci-*]` 记录。
- `patches/xnu-cpu-irq.patch` 向 XNU 加入采集头文件，并在 `sched_prim.c`、`machine_routines.c` 的三个真实入口接线。
- `patches/armcpu-cpu-irq.patch` 只修改 `ArmCpu.cpp`。它必须在 `elish-venus-armcpu-spi.patch` 之后应用。
- `patches/display-worker.patch` 是专用采集镜像的可选启动挂点，在 `native_legacy_display_late_probe()` 中启动一个普通内核线程。
- `instrument.py` 使用本机源码快照重新生成三份补丁。默认输入为已核对摘要的本地快照，不会修改共享入口文件。
- `verify.py` 在受控目录内独占取得磁盘预检，实际应用补丁，核对 `perf-k46` 内核指令，并独立编译采集头文件的 C 与 C++ 翻译单元。它不链接内核，也不操作设备。
- `measure.py` 只解析真实串口中的 `[ci-*]` 记录并复算计数、百分位和时钟误差。
- `exercise.py` 提供 `exercise(request, directory)`，使用现有 HIL 请求执行 350 秒真实前台、触控、截图和进程枚举负载。
- `e2e-request.json` 描述统一真机队列所需的请求参数、产物和硬件安全边界。
- `STATUS.json` 记录当前交付、验证结果、共享入口接入项和未完成实测指标。
- `verified.json` 是 `verify.py --write` 生成的离线核验回执。

## 采集范围

1. `ml_set_decrementer()` 在写入 `CNTV_TVAL_EL0` 前后读取 `CNTVCT_EL0`，写入后读取 `CNTV_CVAL_EL0`。它只统计截止时间落在 `[begin, end)` 的编程记录，并按每核 `programmed = matched + cancelled + overdue + uncertain + pending` 核对。
2. `ArmCpu::interrupt()` 在 INTID 27 分支第一条语句调用 `ci_ppi27(logicalId)`。它读取 `CNTVCT_EL0`、`CNTV_CVAL_EL0` 和 `CNTV_CTL_EL0`，检查同核待处理截止时间、已到期状态以及 `ENABLE=1, IMASK=0, ISTATUS=1`。延迟为 `CNTVCT - CNTV_CVAL`，包含屏蔽、GIC 排队和到达采集点的开销。
3. `thread_dispatch()` 在计算既有 `latency = last_dispatch - last_made_runnable_time` 后调用 `ci_dispatch()`。采样对象是两端均位于窗口内且调度时有效 QoS 为 `THREAD_QOS_USER_INTERACTIVE` 的线程。另记录各核调度数、空闲线程切出数、`machine_idle()` 返回数及调度时间戳倒退数。
4. 19.2 MHz 下延迟直方图按 1 微秒桶上取整。交互就绪等待的末桶为 5001，PPI 27 的末桶为 2001。P99 取累计样本达到 99% 的首桶，样本为零时保持缺测。
5. 仅覆盖 ARM 虚拟定时器的 PPI 27。SGI、触控、GPU、存储和其他 SPI 不在本统计范围。比较器记录不能独立证明硬件产生的中断总数，因此 `lost_interrupts` 保持 `null`，需要另取硬件源端产生计数。

## 低开销与硬件保护

- 未开启或窗口结束后，调度、空闲返回、定时器编程和 PPI 27 路径只执行一次原子状态读取。
- 窗口内按核心使用独立的缓存行数据结构。中断路径只读取寄存器和更新本核计数，不获取锁，不分配内存，不输出日志。
- 汇总和串口输出只发生在 `IOSleep(371000)` 之后的普通内核线程。`ci_finish()` 通过每核 `writers` 计数等待在途更新退出。
- 实现不写 `CNTV_CTL_EL0`、`CNTV_TVAL_EL0`、`CNTV_CVAL_EL0` 或其他硬件控制寄存器，不触碰 GPU、PMU、频率、温控、电源和看门狗逻辑。
- 本模块没有修改 `ElishPerformance.h`、`PerformanceCPU.inc`、`PerformanceGPU.inc`、`PerformanceDisplay.inc` 和 `PerformanceDriver.inc`。既有 GPU 运行时采样和硬件保护保持原路径。

## 目标 XNU 接入

以下修改由主工程负责人完成。当前工作区没有改动这些共享入口。

1. `scripts/build-performance-kernel.sh` 第 29 行目前使用 `performance/*`。新增子目录后，`shasum` 会把目录当作文件而失败。将输入摘要行改为同时枚举子目录中的普通文件，例如：

```bash
(cd "$inputs" && { shasum -a 256 -- *.py *.sh *.patch; find performance -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256; }) >"$out/inputs.sha256"
```

2. `scripts/wsl/verify-elish-source.sh` 需要登记两个会被重写的文件并应用新增补丁。`replaced` 列表加入 `package/LegacyDisplayProbe.cpp` 和 `scripts/build-elish-venus.py`。在 `git apply "$inputs/elish-performance.patch"` 之后按需执行：

```bash
patch -s -p1 --batch --fuzz=0 --forward < "$inputs/performance/cpu-irq/patches/display-worker.patch"
patch -s -p1 --batch --fuzz=0 --forward < "$inputs/performance/cpu-irq/patches/build-elish-venus.patch"
```

在安装 `elish-managed-ram.patch` 并追加到 `patches/xnu/series` 之后，执行：

```bash
install -m 0644 "$inputs/performance/cpu-irq/patches/xnu-cpu-irq.patch" patches/xnu/elish-cpu-irq.patch
printf '%s\n' elish-cpu-irq.patch >>patches/xnu/series
install -m 0644 "$inputs/performance/cpu-irq/patches/armcpu-cpu-irq.patch" patches/components/armcpu-cpu-irq.patch
```

把 `patches/xnu/elish-cpu-irq.patch` 和 `patches/components/armcpu-cpu-irq.patch` 加入 `added`，确保它们会复制到设备源码并纳入 `performance-inputs.sha256`。`xnu-cpu-irq.patch` 必须排在 `elish-managed-ram.patch` 之后，因为本模块基线已经包含内存补丁对 `machine_routines.c` 的修改。

3. `scripts/build-elish-venus.py` 在 `elish-venus-armcpu-spi.patch` 成功应用之后应用 ArmCpu 采集差异：

```python
subprocess.run([
    "patch", "--batch", "--fuzz=0", "--forward", "-p1", "-i",
    DEVICE / "patches/components/armcpu-cpu-irq.patch",
], cwd=OUT, check=True)
```

该脚本在发布配方中具有固定摘要，修改后需要由构建负责人同步更新配方中的 `build-venus` 摘要以及输入清单。也可以把同一差异并入现有的 ArmCpu SPI 补丁，然后保持原脚本摘要。

4. 自动采集仅用于专用采集镜像。`patches/display-worker.patch` 在 `native_legacy_display_late_probe()` 中启动线程，延后 60 秒进入 310 秒窗口，窗口结束后等待 1 秒再汇总。若统一构建改由受控内核请求驱动，可省略该挂点，由授权入口在普通线程调用 `ci_arm()`，并在窗口结束后轮询 `ci_finish()`。不得在中断上下文调用这两个控制函数。

## 真机验证入口

`exercise.py` 对外提供以下入口，可由现有 HIL 会话加载后调用。

```python
import runpy
runpy.run_path('scripts/wsl/performance/cpu-irq/exercise.py')['exercise'](request, directory)
```

它只使用现有请求命令，依次执行 `ping`、`storage-info`、打开设置、周期滑动、`ps`、截图、AX 树和 `ax close`，在 350 秒内为八核提供负载并留出进入空闲后再唤醒的间隔。结果写入 `directory/cpu-irq-exercise.json`。真实结果需要同时保存 `boot.log`、`console.log` 和 `requests.jsonl`。

真机返回后，在仓库根目录执行复算。旧的 `ui48-flow/console.log` 不含 `[ci-*]` 记录，脚本会明确报告缺少 PPI 27 采集记录。

```bash
.local/elish-display/.pixvenv/bin/python -B sprints/20261215/cpu-irq-clock/recompute.py .local/gfx-hil/<run>/console.log
```

需要更新正式采集统计时加 `--write`，结果写入 `sprints/20261215/cpu-irq-clock/collection-results.json`。再次执行相同的复算命令会逐字节比较已有结果。

## 离线核验

```bash
.local/elish-display/.pixvenv/bin/python -B scripts/wsl/performance/cpu-irq/instrument.py
.local/elish-display/.pixvenv/bin/python -B scripts/wsl/performance/cpu-irq/verify.py
```

`verify.py` 已在受控目录内完成独占磁盘预检。它核对目标 `perf-k46` 的 `_ml_set_decrementer` 写入点、`ArmCpu::interrupt` 的 INTID 27 分支、`rtclock_intr` 调用，以及 `_native_legacy_display_late_probe` 到 `_elish_cpufreq_start` 的实时初始化调用，并把补丁实际应用到本地快照。磁盘检查实时执行，回执只记录允许判定，避免余量在告警阈值附近变化时破坏可复现比较。独立编译检查使用 Apple clang 针对 `arm64-apple-darwin` 生成真实对象文件，确认 C 与 C++ 均导出 `_ci_before_set`、`_ci_after_set`、`_ci_ppi27`、`_ci_dispatch`、`_ci_idle_return`、`_ci_arm`、`_ci_finish`。该检查不链接 XNU，不能替代统一内核构建。

## 实测仍缺的指标

- 310 秒窗口内八核负载与空闲后唤醒的实机计数。
- 交互 QoS 就绪等待 P99 与 PPI 27 分派延迟 P99 的实机日志。
- 与硬件源端独立产生计数逐项配对的 `lost_interrupts`。
- 与外部参考时钟比较的同步误差。
- 正式节点中的服务存活、必需服务清单和图形服务自然异常退出后的恢复证据，这些沿用既有 `sprints/20261215/cpu-irq-clock/verify.py` 数据范围。

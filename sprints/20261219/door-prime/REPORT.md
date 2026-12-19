# 三簇调度：原神编码线程软绑定 Prime 簇离线验证

日期：2026-12-19。起始提交：C 盘工作副本 `9a21f05a2ef5b0a577bb62c1da12a954de1f3067`（`main`）。
目标仍是原神 7.3.0（1277）极高画质 60 FPS、连续 300 秒的验收；本节点只处理 P0-3 的
`native-metal-encode` 线程调度，不修改画质、分辨率、采样、温控档位或全局默认调度策略。

## 1. 候选改动

- 补丁：`scripts/wsl/patches/elish-encode-prime.patch`
  - SHA-256：`c43ca054cda120f1d7a3a173b20c0cc130e3d5f4c273cbfac7c5c8b5d10f85f8`
- 目标：`bsd/kern/proc_info.c`。在 `PROC_SELFSET_THREADNAME` 完成
  `bsd_setthreadname` 后调用静态辅助函数 `elish_prefer_encode_prime`。
- 编译门槛：仅 `DEVELOPMENT && defined(__arm64__) && CONFIG_CLUTCH &&
  !CONFIG_SCHED_EDGE_OPT_OUT && __AMP__ && defined(ARM64_BOARD_CONFIG_BCM2837)`。
  BSD 编译单元未导出 `<kern/sched.h>`，且 `THREAD_BOUND_CLUSTER_NONE` 在
  `MACH_KERNEL_PRIVATE` 内不可见；因此显式包含 `<machine/smp.h>` 取得 `__AMP__`，
  包含 `<kern/sched_prim.h>`、`<mach/thread_policy.h>`、`<pexpert/pexpert.h>`，
  并用等值的 `UINT32_MAX` 表示未绑定哨兵。
- 运行门槛（全部满足才尝试，一次失败不重试）：
  - 线程名为 `native-metal-encode`；
  - 启动参数 `elish-encode-prime=1`；
  - `ml_get_cluster_count() == 3`、`ml_get_die_cluster_id(2) == 2`；
  - 拓扑为 3 簇 / 8 核，簇 2 为单核 `CLUSTER_TYPE_P`、`cpu_mask == 0x80`；
  - 当前线程尚未绑定、请求 QoS 为 `THREAD_QOS_USER_INTERACTIVE`（6）；
  - 进程名 `Yuanshen`、代码签名身份 `com.miHoYo.Yuanshen`、20 字节 CDHash 为
    `605cdd3fd07936e6081c6148242c0ed4cf670bb0`。
- 实际动作：`thread_bind_cluster_id(self, 2, THREAD_BIND_SOFT | THREAD_BIND_ELIGIBLE_ONLY)`，
  即只做软绑定且受目标处理器集资格检查约束；不改时钟、频率、热量保护或全局调度默认值。

## 2. CDHash 身份核实

原 IPA（`D:\workspace\git_repo\UniXNU-elish\.local\yuanshen_7.3.0.ipa`，3,375,861,666 字节）
中 `Payload/Yuanshen.app/Yuanshen` 的代码签名 CDHash 为
`1a25d4ef2e56524e041fbad51de4d80d190b93f3`（SHA-1 槽）和
`c0b5d432cad33b0984c6b333ea7018de507f530b`（SHA-256 槽），不是设备上实际运行的已更新实例。
只读证据 `D:\workspace\git_repo\UniXNU-elish\.local\gfx-hil\update73b\Yuanshen.json`
与 `.local/gfx-work/yuanshen/readmain73.log` 记录：已安装更新实例
`sha256=e54a827e92806f1414ff1f5dd9d77ad8167280cee398d5fd7b892ed237f0d6c6`，
`version=7.3.0`、`build=1277`、`identifier=com.miHoYo.Yuanshen`、`executable=Yuanshen`、
`cdhash=605cdd3fd07936e6081c6148242c0ed4cf670bb0`，代码页读回验证通过。
因此候选只匹配当前设备上的 7.3.0 实例；普通未重签 IPA 不会被误绑。

## 3. 离线编译与静态验证

复现命令（WSL Ubuntu / misaka，C 盘工作副本，不由脚本写 D 盘）：

```bash
export TMPDIR="$PWD/.local/win-draw-work"
export GIT_OPTIONAL_LOCKS=0
python3.12 -B sprints/20261219/door-prime/replay.py
```

`replay.py` 持有 C/D 两仓 `scripts/elish_disk.py` 只读 `flock`，先测量并保留
C+D 12 GiB、VHDX 与宿主 6 GiB 预留，然后使用 `proc_info.o.json` 中真实的
BCM2837 `clang-24` 参数分别编译原始源和补丁源，不写 WSL `build`，运行结束后复核
WSL `build` 字节数不变。

本次有效运行（阶段目录 `.local/win-draw-work/prime-l6eo04vu`）：

| 项目 | 结果 |
|---|---|
| `offset.o` | 234,112 字节，SHA-256 `3097b2aa16ad96996912b8f8857cfa3017bf434e7a66f19e992eea00a6d5f01d`，与既有 `proc_info.o` 逐字节一致 |
| `prime.o` | 240,872 字节，SHA-256 `de67860372fb25c540e68c834269443d0a1f0b1828b3c539fc14c69dfb82f99d` |
| 补丁源 | 102,739 字节，SHA-256 `7cec98f7ee5ebb1d31644a6e027edece1361a995c11d59b40a05ddc6a675e602` |
| `prime.asm` | 196,506 字节，SHA-256 `9c9fd697c911a779a1e814024329b8d09f5b327548a55b344ae9028db956b1b3` |
| 主机测试 | `21 host cases passed, including rejected soft bind without retry` |
| 编译器 | `/opt/unixnu-linux/llvm/bin/clang-24`，SHA-256 `24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887` |
| WSL `build` | 调用前后均为 17,159,522,366 字节；`--wsl-check` 通过 |

ARM64 反汇编与符号检查：

- 新增导入符号：`_PE_parse_boot_argn`、`_csproc_get_identity`、`_memcmp`、
  `_ml_get_cluster_count`、`_ml_get_die_cluster_id`、`_ml_get_topology_info`、
  `_proc_getcdhash`、`_proc_selfname`、`_strcmp`、`_thread_bind_cluster_id`、
  `_thread_bound_cluster_id`、`_thread_get_requested_qos`。其中 8 个外部函数在既有
  WSL 内核对象中均能找到全局 `T` 定义。
- `_elish_prefer_encode_prime` 位于 `0x4a90`–`0x4c70`；`_proc_setcontrol` 位于
  `0x1604`–`0x17a4`。唯一的 `bl _elish_prefer_encode_prime` 在 `0x1744`，晚于
  `0x1738` 的 `bl _bsd_setthreadname`。
- 唯一的 `bl _thread_bind_cluster_id` 在辅助函数内 `0x4c30`；前序指令设置
  `w1=0x2`（簇 2）、`w2=0x6`（`THREAD_BIND_SOFT | THREAD_BIND_ELIGIBLE_ONLY`）。
- 拓扑比较在反汇编中核对为簇类型 `#0x2`（`CLUSTER_TYPE_P`）、单核、掩码 `0x80`；
  QoS 比较为 `#0x6`；CDHash 比较长度为 `0x14`（20 字节）；名称与启动参数字符串
  均嵌入对象。
- 21 组主机用例覆盖成功分支、软绑定返回失败且不重试，以及启动参数、簇数量、
  die/簇标识、拓扑 NULL、已绑定、QoS、进程名、身份、CDHash、拓扑字段、线程名等
  拒绝分支。

## 4. 整核接入、双镜像与离线复核

- `05732e4a0079e605c0269d206af2f2be7ce5715e` 将 `elish-encode-prime` 接入
  `scripts/build-bangdream-metal.sh`、`build-performance-kernel.sh`、
  `build-venus-hil.sh`、`scripts/wsl/debug-hil-build.sh` 和
  `scripts/wsl/verify-elish-source.sh`，并以 `replay.py`、`test.c` 保留单编译单元
  对照和 21 组主机分支测试。
- 整核产物 `.local/images/p0prime1219b/kernel.macho` 为 127,741,952 字节，SHA-256
  `21db9bd563711011a78010d62e61459bb0d047e3644531df877c7a5c35f663e5`；
  `p0prime1219b.xnu.json` 记录 83 份 XNU 补丁和 `common_order_matches=true`，
  manifest 记录 55 项启动参数、`args_delta=["elish-encode-prime=1"]` 及镜像
  SHA-256 `58ea20b1663413687af9dad765036089b53cbdf886536aeab04195377f2ad652`
  （199,307,264 字节）。该内核构建目录不含 Stage 1 配方/报告，故本次仅把它作为
  内核输入重新封装为可独立复核的 Stage 1 镜像对。
- `drivers/AdrenoMetal/bridge/performance_payload.py` 增加 `args_delta` 语法、
  启动参数合并与清单一致性校验，改为优先使用 `llvm-nm-20` 检查内核采样符号，并在
  临时目录从本机 FairPlay 源、补丁和脚本重建 `adrenoprobed`，校验
  `fairplay_client`、`fairplay_inputs_sha256` 及全部 5 个 FairPlay 输入摘要。
  `drivers/AdrenoMetal/bridge/build-display.py` 同步把内核 `args_delta` 写入镜像
  manifest 并要求实验启动参数中唯一出现，供后续整机组装使用。
- `pack.py` 以已验证的 `p2-v11` 基线（镜像 SHA-256
  `ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42`）和
  `gfx-win73-offset-03` 用户态/图形供体（镜像 SHA-256
  `4bb86d2cc4a96f23dc77c664870cc5fabef3f313f75208e4d865b06eeef8f318`）构造
  R45 900 秒看门狗对照对。每份镜像均重新生成并校验 `release-recipe.toml`、
  `report.json`、`build-receipt.json`、`invariants-receipt.json` 和 manifest，
  507 项受控输入，`verify_release_invariants` 均为 `PASS (0 blocks)`，
  `inspect_image` 均确认 `watchdog_seconds=900`。

| 镜像 | 大小（字节） | SHA-256 | 启动参数数 | `args_delta` | 输入数 |
|---|---:|---|---:|---|---:|
| `gfx-win73-prime-ctl-01-debug-hil.img` | 199,303,168 | `0771d0e619a6f9af93972e833036259a442ec179394461ab01fe9f0fdc861205` | 56 | `[]` | 507 |
| `gfx-win73-prime-exp-01-debug-hil.img` | 199,303,168 | `2f63b56823e1d6272bcf29a62beee696a0d47b72ef23574badb6d571f328bab0` | 57 | `["elish-encode-prime=1"]` | 507 |

- 两镜像内核均为 `21db9bd5...`；相对 `p2-v11` 基线变化 4 个载荷（内核、配置、
  GPU addon、trustcache）。相对 offset 供体，对照镜像仅替换内核；实验镜像相对
  对照镜像仅改变 `EFI/UniXNU/unixnu.toml`，即只追加唯一的
  `elish-encode-prime=1`，内核、addon、trustcache、分辨率、采样、画质和看门狗参数
  完全一致。
- `python3.12 -B sprints/20261219/door-prime/test_args.py -v`：6/6 PASS；
  `pack.py --dry-run --series 01` 与 `--write --series 01` 得到同一对 SHA，随后
  `pack.py --verify --series 01` 返回 `PASS pair`。
- 本轮只读 WSL 预留复核：
  `python3.12 -B scripts/elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build`
  返回 `status=OK, allowed=true, used=17159578020, limit=21474836480,
  stop=17179869184, peak=4294967296, deficit=0, pressure=false`。此前报告的约
  170.65 MiB 缺口在当前实际读数下不存在；本轮未删除或移动任何数据。C+D
  `check_space` 通过（打包后 combined 30,518,596,608 字节，可用约 179 GB）。
- 超过 20,000,000 字节的本机产物及用途如下；均在 C 盘被忽略目录，未提交，也不含
  在源码清单中：
  - `.local/images/p0prime1219b/p0prime1219b-debug-hil.img`（199,307,264 字节）：
    整核阶段产物，作为本次 Stage 1 封装的内核来源；由固定源码和工具链重新构建。
  - `.local/images/p0prime1219b/kernel.macho`（127,741,952 字节）：同一整核构建的
    内核 Mach-O，可由内核构建脚本重建。
  - `.local/images/gfx-win73-prime-ctl-01/gfx-win73-prime-ctl-01-debug-hil.img`
    （199,303,168 字节）：对照镜像，由 `pack.py --write --series 01` 重建。
  - `.local/images/gfx-win73-prime-exp-01/gfx-win73-prime-exp-01-debug-hil.img`
    （199,303,168 字节）：实验镜像，由同一命令重建。
  - 历史 `p2-v11`、`gfx-win73-offset-03` 供体镜像未复制、未移动、未修改。

## 5. 限制与待完成项

- 已对控制镜像执行一次真机临时启动尝试（`win73primectl02`），但被昼夜动态壁纸下
  过严的锁屏像素比对提前中止，未获得有效开门窗口或性能读数；识别修复见 §6。
  目前仍没有 d2 负载、编码 CPU、GPU、帧率、1% Low、温控档位、截图画质或故障计数
  的新读数，不能冒充 300 秒稳定 60 FPS 验收。
- 软绑定的实际收益依赖调度器在目标簇不可用或热约束时如何回退；即使调用成功，
  也不保证 `native-metal-encode` 会提升到预期频率。必须用同温控档位对照实测，
  若 GPU 或编码 CPU 降幅小于 2 ms 则按止损规则回退。
- C 工作副本还存在其它会话的未提交改动（如 `door-fp16`、`door-trace/analyze.py`）；
  本轮未覆盖、未暂存、未提交这些文件。未执行 `fastboot flash`、未写 D 盘、未删除
  历史数据或输出凭据。

## 6. 首次真机尝试与动态壁纸识别修复

- 2026-12-19 11:22–11:36 使用干净 worktree 在提交 `9cbb7c1` 上启动
  `win73primectl02` 控制镜像
  `gfx-win73-prime-ctl-01-debug-hil.img`（SHA-256
  `0771d0e619a6f9af93972e833036259a442ec179394461ab01fe9f0fdc861205`）。
  这是受控 900 秒看门狗临时 `fastboot boot`，未写分区。`run-meta.txt` 记录
  `serial=551038f4`、`port=COM5`、`elapsed_sec=960`、`fastboot_back=True`；
  设备自动返回 fastboot。串口统计 GPU/SMMU 故障、重启、VM 失败均为 0，见
  `.local/gfx-hil/win73primectl02/result.json`。
- 该次在 `yuanshen.py::wait_screen(lock)` 超时失败，原因为
  `door-confirm.py` 将锁屏与参考 `door73at/048.png` 在 `y=210..640` 做固定 RGB
  RMSE（阈值 0.055）。参考为夜间 00:26，本次为白天 11:23 的动态壁纸，
  `033.png` 的实测 RMSE 为 `0.15981`；时间数字变化也进一步放大误差。锁屏本身
  显示正常（`031/033/069.png`），并非内核、显示或 SpringBoard 卡死。
- 修复 `scripts/elish-hil/door-confirm.py`：锁屏改为底部固定提示二值掩码
  Dice ≥ 0.9 且顶栏时钟/日期亮色墨迹数量在 1800–8000、包围盒位于真实锁屏几何；
  桌面改为图标区 `y=212..640` 的梯度边缘召回率 ≥ 0.8 且余弦相似度 ≥ 0.75；
  开门阶段原有三处亮色掩码判据保持不变。`scripts/wsl/test-windows.py` 增加
  `test_dynamic_wallpaper_lock_and_desktop_recognition`，与原有门动画测试一起
  2/2 PASS。
- 真实图像复核：7 个历史场次的锁屏与桌面样本全部通过（14/14）；本次白天锁屏
  `031.png`、`033.png`、`069.png` 的 `lock` 均为 True，而 `desktop`/`door` 均为
  False。历史桌面边缘召回率 0.9981–1.0、余弦 0.9952–1.0，负例最高仅
  0.1850/0.1472；锁屏底部提示 Dice 为 0.9762–0.9954。
- 原始证据保存在主副本 `.local/gfx-hil/win73primectl02/`（81 个文件，
  8,941,242 字节，单文件最大 686,115 字节；含 `failure.log`、`console.log`、
  `result.json` 和截图），Windows 侧记录在
  `C:\hil-runs\win73primectl02\b3b33cb1047442e58d5c1ac0777e3973\`
  （`run-meta.txt` 与 `usb-live.log`）。两次失败/中止场次自动生成的脚手架已移入
  `.local/win-draw-work/failed-live-upstream/` 保留；本轮无新增超过 20,000,000
  字节文件。修复后重新以新场次执行控制组与实验组临时启动验证。

## 7. R45 串口尾部排空修复与 `p0tail1219b` 对照镜像对

- `win73primectl03` 真机自动返回 fastboot，但串口在 `t=900` 的
  `[c3-gpu-fault]` 行中途结束，缺少 `[c3-gui] watchdog deadline reached` 尾部。
  根因是 R45 到期路径先关闭 USB 日志并在 40 ms 后停止 CDC，主机 50 ms 级轮询
  可能尚未读完环形缓冲。修复保持画质、分辨率、采样、温控、启动参数和看门狗
  900 秒时限不变，仅在 `drivers/ElishUfs/ElishUfs.cpp` 到期日志之后：
  1. 在 `armed` 时先写 `kWatchdogReset=1` 并 `IOSleep(5000)`；
  2. 最多 100 次、每次 2 ms 等待 `gUsbLogDrained`；
  3. 写 `gUsbLogStop=1`、等待 40 ms，再执行原有 bark/bite/reset 路径。
- 修改后摘要：
  - `scripts/wsl/patches/elish-performance.patch`：
    `0739223df5fc123ccaf754fa6de98c3adc8295479b1d7559675c06f7b315fd91`
  - 应用 R45 前 `ElishUfs.cpp`：
    `75228990edafdadef301d94e33137ebad8ecd64f67f2f68982def31c295ec431`
  - 应用 R45 后 `ElishUfs.cpp`：
    `2f091e18c1b45baa38508635f4a3ddb95fe55a3e7401aa5624fbc0ed8556d4f1`
  - R45 补丁未改，仍为
    `6bb831b742c8404fb279633b3085efe18c5ea909929041fb43215f937f303401`。
  同步更新 `scripts/wsl/verify-elish-source.sh`、`scripts/wsl/debug-hil-build.sh`
  与 `scripts/wsl/elish_watchdog.py` 的源摘要绑定。
- 使用 `UNIXNU_ENCODE_PRIME=1` 完成 `p0tail1219b` 整核构建：
  - `kernel.macho`：127,741,952 字节，SHA-256
    `5e289123ed8e476b30653b7f6f335283cf509ea15024f624de9d6082a49abc01`
  - `p0tail1219b-debug-hil.img`：199,307,264 字节，SHA-256
    `1ca00366265e8cb1855b8953f2f813c7fab3985e074e7ad0208f585b770f2d50`
  - manifest SHA-256 `e4452ab3beebeba5ab07b54060015bd9ffcb1f61e4e2181198b7f2ec34d7dcb5`；
    xnu 输入回执 SHA-256
    `83e918f9777c91ce4dd3868700edf02ace19837497dd4439b9de903ff3e189fa`，
    含 83 份补丁且 `common_order_matches=true`、`verify-xnu-inputs.py` 通过。
- 构建日志中内核断言通过（含 `[elish-encode-prime]`、FairPlay 符号），镜像断言
  通过。脚本最终返回非零仅因尾步 `verify-elish-source.sh` 内
  `elish_disk.py --wsl-check` 在新镜像仍在 WSL 时正确给出 `allowed=false`：
  `used=17,358,987,800 B`、4 GiB 峰值预留缺口 `179,118,616 B`。先把镜像和全部
  `p0tail1219b` 产物归档至 C 盘忽略目录并核对 SHA-256 一致，再只移除 WSL 中这份
  已有同内容 C 盘副本的新镜像；随后源清单逐行 `cmp` 通过，WSL 读数为
  `used=17,159,680,536 B, allowed=true, deficit=0`。未删除历史或受保护数据。
- ARM64 定点反汇编确认：`elishGuiProbeWorker`（`0xfffffff00c05b734`）在
  `0xfffffff00c05c704` 生成 `mov w0, #0x1388` 并调用 `_IOSleep`（5000 ms），
  其前有看门狗 reset 字段写入与 `dsb sy`；循环 100 次、每次 2 ms 等待的计数与
  `_IOSleep` 位于 `0xc05c70c`–`0xc05c724`，之后有 `gUsbLogStop` 写入及
  `mov w0, #0x28` 的 `_IOSleep`（40 ms）。
- `sprints/20261219/door-prime/pack.py` 参数化 `--profile prime|tail`，保持旧
  `prime` 默认行为；`tail` 绑定 `p0tail1219b` 与
  `gfx-win73-tail-ctl-01`/`gfx-win73-tail-exp-01`，并只额外允许本轮 3 个已同步
  摘要的配方输入变化。`--dry-run`、`--write` 与 `--verify` 均通过：

| 镜像 | 大小（字节） | SHA-256 | 相对对照差异 |
|---|---:|---|---|
| `gfx-win73-tail-ctl-01-debug-hil.img` | 199,303,168 | `4e965a3f4397604863d62b602a115b5fc12e1912bf4f35b4e34b08f2414073db` | 基准 |
| `gfx-win73-tail-exp-01-debug-hil.img` | 199,303,168 | `86bbc0467e947d4d0804165989a221029eb2d303f8c3f565d2c8bc8aa7ad6eab` | 仅 `EFI/UniXNU/unixnu.toml` 追加 `elish-encode-prime=1` |

  每份配方 507 项输入、`PASS (0 blocks)`，两镜像内核相同；相对 offset 供体只差
  内核、配置、addon 与 trustcache，相对 baseline `p2-v11` 诊断记录完整。
- 回归测试：`sprints/20261219/door-prime/test_args.py -v` 6/6 PASS；
  `scripts/wsl/test-windows.py` 15/15 PASS。两份镜像及 `p0tail1219b` 镜像、
  内核为本轮新增大件（均位于 C 盘忽略目录，未提交）。
- `pack.py --profile tail --write --series 02` 以提交
  `f824c18561935f6861bde357b8362c7363a7c66a` 生成了 `gfx-win73-tail-ctl-02` 与
  `gfx-win73-tail-exp-02`，两份镜像 SHA-256 与上表 `01` 相同，但 manifest 记录
  的是实际使用提交 `f824c18`；后续真机统一使用 `02` 系列。残留的 `01` 系列
  仅为提交前试打包产物，不删除、不覆盖，也不作为真机回执绑定对象。

## 8. R45 串口尾部修复真机验证与在途一帧判据

- `win73tailctl01` 因未同时运行独立画面识别器而识别超时，只保留为流程诊断；
  修正后以 `win73tailctl02`、`gfx-win73-tail-ctl-02`
  （镜像 SHA-256 `4e965a3f4397604863d62b602a115b5fc12e1912bf4f35b4e34b08f2414073db`）
  完成受控 R45 900 秒真机临时 `fastboot boot`。串口收到完整
  `[c3-gui] watchdog deadline reached` 尾部，Windows `run-meta.txt` 与
  `timing.json` 确认 `elapsed_sec=960`、`fastboot_back=True`，设备自动回到同一
  `551038f4`、`elish`、`18d1:d00d`。未写分区，未使用 `-nodog.img`。
- 控制场次离线复算与原始设备证据保留在 C 盘干净工作副本
  `.local/gfx-hil/win73tailctl02/`。原神 7.3.0 (1277)，PID 352；开门后设备窗口
  `301.629177` 秒、连续完成 `7748` 帧、平均 `25.687 FPS`，1% / 0.1% Low 为
  `16.937 / 11.991` FPS，合成 `7748` 次，面板 120 Hz；21 张定时截图均不同，
  无动画中断，最长无完成帧间隔 `112.780 ms`。GPU 均值 `29.754569 ms`，调度均值
  `13.147878 ms`，GPU/重启/图形内存拒绝/新增崩溃报告均为 0。
- 同一场次的解码与派生 profile 保存在 C 盘忽略目录
  `.local/win-draw-work/trace73-02/win73tailctl02-profile.json`（7,059 条，SHA-256
  `b3f0c3fe9d772b25229c232c3e1bc15bbe5f057d563a01b9a05e1254c23333df`）。
  编码线程全窗 CPU 均值 `27.501 ms/帧`；温控档 5 抽样为 `27.581 ms/帧`。剔除
  探针和硬件计数器后 72 个完整帧的第 4 / 9 / 13 步中位耗时分别为
  `4.4495 / 6.7620 / 5.6650 ms`，三步合计 `16.8765 ms`；扣除分箱后的合计
  `15.9610 ms`，扣除最慢一步后其余步骤及间隙跨度中位 `20.9575 ms`。该结果是
  本轮控制基线，不是 60 FPS 达标结果。
- 旧 `elish-run-metrics.py` 把最终完成数 `accepted` 与 `retired` 的相等作为硬
  条件，而 900 秒窗口结束时允许存在 1 帧在途请求（`accepted - retired = 1`）。
  修复改为要求 `[c3-boot] retires == [c3-gui] retired`，且
  `0 <= accepted - retired <= 1`；新增 `test_metrics.py` 覆盖 0/1 在途通过及
  -1/2 在途拒绝、boot 计数不一致拒绝，3/3 PASS。使用修复后的脚本离线复算
  `win73tailctl02/console.log` 得到 `errors=[]`、全部 GPU 故障字段为 0；原始
  `result.json` 保留当时的 `failed` 状态，不重写原始证据。
- 回归结果：`python3.12 -B scripts/validate-dag.py`、`test_metrics.py` 和
  `scripts/test-gates.py`（49/49）通过。尚待用同批
  `gfx-win73-tail-exp-02`（仅追加启动参数 `elish-encode-prime=1`）进行一次独立
  900 秒受控采样，比较编码 CPU、GPU、FPS、1% Low、温控档位与截图一致性。

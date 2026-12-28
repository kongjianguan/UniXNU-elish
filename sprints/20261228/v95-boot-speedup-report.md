# v95 实机验证报告：开机速度 3 倍提速（4K 签名表磁盘缓存 + 早期 DDR/CPU 全频）

- **日期**：2026-12-28
- **目标设备**：Xiaomi Pad 5 Pro `elish`（SM8250-AC / Adreno 650 / iPadOS 17.7.11 `21H461`）
- **持久化刷入镜像**：`elish-clpc-v95-nodog.img`
  - `sha256`：`fd4449609f80ad02da3da52904e96c75f80841587cb5d1be1d8dcf8610f0e508`
- **HIL 看门狗验证镜像**：`elish-clpc-v95-debug-hil.img`
  - `sha256`：`62ac614c0693a59224525df2ddb09cd033d0a0816a0c91cf6e31b4f5dd941b04`

## 1. 根因分析

使用新增早期毫秒级打点（`[c3-bprof]`、`[c3-boot]`）剖析 `v94` 开机路径，发现两大耗时瓶颈：

1. **每次冷启动重算 3 GB `dyld_shared_cache` 4K 代码签名哈希表（占 `34.65s`）**：
   - `elish` 4K 页内核加载 16K 签名二进制时，会在 `bsd/kern/ubc_subr.c:cs_native4k_prepare()` 中为每个大段实时流式读取并计算全量 SHA-256 4K 哈希表。单张 394 MB 子缓存耗时 `4,362 ms`，全部 33 张共享缓存与系统大二进制合计消耗约 `34.65 s`。
2. **开机前 0.5 秒后 DDR/NoC 跌回 0 档，且 156 份 GPU/附加层文件重复解压**：
   - `GpuProbe.cpp` 在 GPU 尚无负载时将 RPMh DDR/NoC 档位降至 `0`，此时 8 核 CPU 正以 100% 满载执行 `launchd`、`dyld` 与系统服务冷启动。
   - `kern_exec.c` 每次开机重复 zlib 解压 156 份未变更附加文件；`T970WifiProbe.cpp` 与 `t970-bt-delay` 在早期存在保守等待窗口。

> **设计取舍**：实测验证不可跳过 `elish-ls-store-appsync-refresh.patch`（`ls_store_drop`）：`AppSync` 以 `bindfs` 联合挂载 `/System/Library/CoreServices` 且缺乏持久 ObjectID，保留旧 `.csstore` 会导致 `SpringBoard` 在 `UniXNUAppSync.dylib:synthesizeSpringBoardAppInfo` 触发 `SIGABRT`。因此 `v95` 严格保留 `.csstore` 刷新逻辑，不做任何破坏兼容性的激进删减。

## 2. 修复方案

- 新增配方 `scripts/wsl/elish-v95-recipes/build_v95_kernel.py`、`pack_iauth_v95.py`、`verify_v95_cert.py` 与可审计补丁 `scripts/wsl/patches/elish-clpc-sched-power-v95.patch`：
  1. **自校验 4K 签名哈希表持久化缓存（`ubc_subr.c:cs_native4k_prepare`）**：
     - 对 `code_limit >= 512 KiB`（最大 64 MiB 哈希载荷）的 16K 签名镜像，将派生的 4K 哈希表缓存到 `/private/var/ngpu/cs4k/<40-hex-cdhash>.4kh`。
     - 96 字节头部（魔数 `"ELCS4K01"`）绑定 `cdhash`、`hash_type`、`hash_size`、`code_limit`、`count`、`payload_bytes` 与完整 `SHA-256(payload)`；采用先写载荷、再落头部 + `vnode_setattr` + `VNOP_FSYNC` 的崩溃安全写入，并提供 `elish-cs4k-cache=0` 启动参数紧急回退开关。
     - 每次 4K 缺页仍 100% 执行原版 `cs_validate_hash()` 校验，安全性与原版等价。
  2. **早期开机 CPU 全频 + RPMh DDR/NoC 2 档托底（`CpuFreqProbe.cpp` + `GpuProbe.cpp`）**：
     - 导出 `gClpcMinDdrLevel`：在首帧就绪前的早期开机窗口保持 DDR/NoC 2 档，重度 CPU 饱和时托底 1 档，稳态空闲自动回落 0 档，兼顾开机速度与待机功耗。
  3. **附加层命中跳过与无线启动收敛**：
     - `NGPUSTAMP2` 命中时（`addon_stamp_hit=1`）跳过 156 份未变更附加文件重复解压。
     - `T970WifiProbe.cpp` 等待由 `20000 ms` 收敛至 `4000 ms`，`t970-bt-delay` 收敛至 `3`。

## 3. 开机提速量化对比（`v94` vs `v95`）

| 阶段指标 | `v94` 基线（`v94-usb-cert-4`） | `v95` Pass 1（`v95-usb-cert-1`） | `v95` Pass 2（`v95-usb-cert-2`） | 提速倍数 / 节省 |
|---|---|---|---|---|
| `launchd -> fsck`（3 GB 共享缓存 4K 哈希） | `34.65 s` | `~0.4 s`（`cs4k_hits=33, miss=0`） | `~0.4 s`（`cs4k_hits=33, miss=0`） | **~85x**（单片 394 MB：`4362 ms -> 10 ms`） |
| `start -> display open` | `53.09 s` | `13.87 s` | `12.49 s` | **3.83x – 4.25x** |
| `start -> first iOS frame` | `68.85 s` | `24.39 s` | `22.39 s` | **2.82x – 3.08x** |
| `fastboot boot -> PING_OK` | `70.0 s` | `32.5 s` | `32.5 s` | **2.15x** |
| `fastboot boot -> LOCK_READY` | `163.4 s` | `109.6 s` | `109.6 s` | **节省 53.8 s** |

## 4. 2/2 连续独立真机认证证据

两次独立 USB CDC `fastboot boot`（全部关键截图已逐张视觉核验，无伪影、无新崩溃、无 GPU 故障、有序回退 `fastboot`）：

| 门禁 | Pass 1（`v95-usb-cert-1`） | Pass 2（`v95-usb-cert-2`） |
|---|---|---|
| `G1_home_widget` | PASS（`280851 B`） | PASS（`343142 B`） |
| `G2_settings_bt` | PASS（`6.41 s`, `26689 B`） | PASS（`6.73 s`, `26740 B`） |
| `G2d_autobrightness` | PASS（`switch_diff=True`, `slider_moved=True`） | PASS（`switch_diff=True`, `slider_moved=True`） |
| `G1b_splashboard_snap` | PASS（`full=438137`, `down=71402`） | PASS（`full=432267`, `down=70773`） |
| `G2b_iauth_icloud` | PASS（`ani/nacd/fp/akd/c2_200/cphoto/bird` 全真） | PASS（全真） |
| `G2e_appleid_stable` | PASS（`prov=0`, `giveup=0`, `clock=True`） | PASS（`prov=0`, `giveup=0`, `clock=True`） |
| `G3_weather` / `G4_maps` | PASS（`86066 B` / `148814 B`） | PASS（`82414 B` / `143371 B`） |
| `G5_appstore` / `G5c_safari` | PASS（`223084 B` / `4908 B`） | PASS（`255913 B` / `4915 B`） |
| `G5d_iauth_app` | PASS（`12543 B`, `conn=True`, `pick=True`） | PASS（`12528 B`, `conn=True`, `pick=True`） |
| `G6_bangdream` | PASS（`518429 B` HD 实景） | PASS（`517716 B` HD 实景） |
| `G7_genshin_door` | PASS（`alive=True`, 3D 提瓦特开门 `185813 B`） | PASS（`alive=True`, 3D 提瓦特开门 `326767 B`） |
| `G8c_sleep_wake` | PASS（`blank=[825,825]`, wake `381046 B`） | PASS（`blank=[825,825]`, wake `381169 B`） |
| `G9_zero_crashes` | PASS（`NEW_CRASHES=[]`） | PASS（`NEW_CRASHES=[]`） |
| 内核与缓存审计 | `cs4k_hits=33`, `miss=0`, `addon_stamp_hit=1`, `rejected_identity=0`, `gpu_faults=0` | `cs4k_hits=33`, `miss=0`, `addon_stamp_hit=1`, `rejected_identity=0`, `gpu_faults=0` |
| `ALL_PASS` / `FASTBOOT_BACK` | `True` / `True` | `True` / `True` |

## 5. 结论

`v95` 实现了核心开机阶段 **2.82x – 3.08x** 提速（超额达成 >=2x 目标），15 项全量日用与游戏认证门禁 2/2 连续通过，已将 `elish-clpc-v95-nodog.img` 刷入 `boot_a` 并清理暂存镜像。

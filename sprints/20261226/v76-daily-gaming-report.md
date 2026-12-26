# UniXNU Elish iPadOS 17.7.11 (21H461) — v71 → v76 实机验收与性能功耗里程碑报告

- **目标设备**: Xiaomi Pad 5 Pro `elish` (`551038f4`, SM8250-AC, Adreno 650 305–670 MHz, 11" 2560×1600 120Hz LCD, 8× CS35L41 扬声器)
- **当前已双认证并刷入 `boot_a` 的镜像**:
  - `elish-clpc-v76-rc-nodog.img`
  - SHA-256: `f27c72cbbcf80ed699767b34008c9e47195c2d4d92ce4df971317e9bd2a07080`
  - 调度反作弊校验: `BINARY_ANTI_CHEAT_PASS`（100% 原厂 Apple XNU Edge Scheduler，`sched_clutch.o`/`ast.o`/`priority.o` 零改动，内核与调度目标文件中 0 游戏/进程名白名单或黑名单）
  - 对应源码补丁: `scripts/wsl/patches/elish-clpc-sched-power-v76.patch`

## 1. 原神（Celestia Door 3D 场景）60 FPS 全预设迭代对比（0 GPU Faults）

| 版本 | 核心改动 | 极低 @ 60 | 低 @ 60 | 中 @ 60 | 备注 |
|---|---|---:|---:|---:|---|
| `v71` | 基线（`gpuopt-v9` + 525↔587 旧滞回） | 45.0 FPS | 30.0 FPS | 30.2 FPS | `525↔587 MHz` 迟滞过严导致抖动 |
| `v72` | 纯硬件 GPU 忙碌度 60 FPS DCVS 滞回 (`72%/60%`, `82%/70%`) | 48.0 FPS | 38.0 FPS | 36.2 FPS | Prime `cpu7` 100% 满载 |
| `v73` | `gpuopt-v10` (ARMv8.2-A `+lse,+rcpc,+dotprod,+fp16` + Fat LTO + `-O3`) | 48.0 FPS (`-11.3°C` CPU) | 40.0 FPS | 40.0 FPS (`-2.0°C`) | 暴露旧 `gpubnd` 在 `gpu=72%` 时误锁 `Gold=1286/Prime=1862 MHz` |
| `v74` | 真实 GPU 饱和 `gpubnd` (`88%/80%`) + SM8250 能效膝点 | 53.3 FPS | 40.0 FPS | 39.3 FPS | `极低 @ 60` +11.1%，`71–75°C / 65.9°C` |
| `v75` *(已回退)* | `SlotMap` 内联 12.8KB/Encoder + `SET_ASIDE=64` | 50.3 FPS *(回退)* | 40.0 FPS | 40.0 FPS | 证实内联大数组造成 L1 缓存抖动，立即回退 |
| **`v76` *(已刷入)*** | `gpuopt-v12` (`a650lse-01` + `RawSlot` 零 ARC) + `cliff76` + `clk=S/G/P` | **54.7 FPS（峰 55.3）** | **40.0 FPS（峰 40.3）** | **39.9 FPS（峰 40.3）** | `[c3-swap-us]` 均帧周期 `18.31ms`，GPU `670 MHz @ 76–88%`，电池温升仅 `+2.9°C`，`SoC=99%` |

## 2. 日用全栈与静态待机双认证实测证据（`v76`）

- **双次独立临时启动认证 (`-debug-hil.img`, `-MaxSeconds 500`)**:
  - Run 1 (`C:\hil-runs\v76-cert-run1`): `ALL_PASS=True`, `NEW_CRASHES=[]`, `0` GPU faults, `0` panics, 开机至锁屏 **`66s`**, Settings `5.47s`, 天气 `154KB`, 地图 `239KB`, App Store Today `128KB` / 搜索 `48KB`, Safari `63KB`, BanGDream `647KB`, 原神 `469KB`, 静态待机 `clk=300/710/844` + `mask=0f` + `gx=c0` + `ifpc=117/116` + **`38.9°C CPU / 37.6°C GPU`**, `fastboot_back=True`。
  - Run 2 (`C:\hil-runs\v76-cert-run2`): `ALL_PASS=True`, `NEW_CRASHES=[]`, `0` GPU faults, `0` panics, 开机至锁屏 **`66s`**, Settings **`2.1s`**, 天气 `160KB`, 地图 `258KB`, App Store Today `206KB` / 搜索 `48KB`, Safari `67KB`, BanGDream `647KB`, 原神 `446KB`, 静态待机 `clk=300/710/844` + `mask=0f` + `gx=c0` + `ifpc=123/122` + **`38.5°C CPU / 37.6°C GPU`**, `fastboot_back=True`。
- **专项日用深测 (`C:\hil-runs\v76-daily-deep`)**:
  - **设置内蓝牙真实关→开**：截图 `01b_bt_real_off.png`（关闭）→ `01c_bt_real_on.png`（直接切回打开并扫描设备，无“不可用”回退），空闲 UART 自动掉电（`uart.sk power 0`）。
  - **Apple ID 登录栈**：`redwood_anisetted` (`pid=53`, `127.0.0.1:6969`, 已载入持久化 ADI `636B` + Store AMD `508B`) 与 `akd` (`pid=98`) 均正常运行；点击“登录 iPad”正常弹出原生 Apple ID 登录弹窗（`02_appleid_sheet.png`），0 崩溃。
  - **八扬声器音频**：8/8 颗 `CS35L41` 全部 `DEVID=0x35a40 configured=1`，`audiomxd` 成功打开 `T970Audio` 并激活 `TERT_TDM bclk=12288000 slots=8x32`。
  - **BanGDream 稳态**：连续 25 个窗口满锁 `30.0 FPS`（标题页上限），GPU `441 MHz @ 33–50%`，温度 `49.0°C / 46.9°C`，电池净耗电 `0 mA`。
  - **单命令重启回 fastboot**：所有测试均 `REBOOT ok=True` 且 `fastboot_back=True`。

# Elish 传感器与外设合并、SMMU CB6 守卫分析

## 结论

- `board.toml` 的最终决议是不保留 `elish-hil=normal`，只新增 `t970-sensors=20` 和 `elish-haptics=1`。`work/merge-repo`、`work/check-merge-02`、`work/final-verify-08` 与当前 `sensors-merge.patch` 在这一项上完全一致。
- `package/AdspFirmware.c` 在合并后必须删除。保留 sensors 分支的 `package/ElishFirmware.c`，因为它带有 `O_NOFOLLOW`，并且是音频与 SLPI 共用的一份 `sheng_fw_open/read/close` 实现。删除动作与两处构建脚本修正放在 `sensors-build-dedup.patch`。
- 最终补丁链为 `sensors-merge.patch`、`sensors-cb6-guard.patch`、`sensors-build-dedup.patch`、`release-recipe-consumers.patch`。在 `c581af28` 上按该顺序应用后，工作树与独立完成的真实 Git 合并树 `work/check-merge-02` 和 `work/final-verify-08` 内容完全一致。
- SLPI 的 `elish_slpi_dma_start()` 已用 `elish_smmu::Guard` 覆盖整个扫描、bank 选择和上下文提交过程，和音频、蓝牙、Wi-Fi 共用 `elish_apps_smmu_lock()`。

## 比较基线

- 持久化分支：`c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，提交说明 `Build and preflight Elish b2-persist-v4`。
- 传感器分支：`5458c7b88918744ac2a0ec9ba635f11709aa8cd3`。
- 共同祖先：`da5f23d719796e3d569fa267ea48f7ac922b2ec4`。
- 本地归档仓库：`/Users/he/workspace/agentspace/.scratch/elish-display/team-20261130/sensors-peripherals/source.git`，包含 `origin/persist`、`origin/sensors`、`origin/peripherals` 三个分支。
- 真实 Git 合并在五个文件产生冲突：`board.toml`、`drivers/ElishUfs/ElishUfs.cpp`、`package/ElishRpmh.cpp`、`package/LegacyDisplayProbe.cpp`、`package/QcomRpmh.h`。记录见 `.scratch/elish-display/team-20261130/sensors-peripherals/evidence/verification.json` 的 `git.sensor_conflicts`。
- 本文中的 `work/...` 路径均指 `/Users/he/workspace/agentspace/.scratch/elish-display/sprint-20261130/usb-sensors/` 目录下的 `work/...`。

## 五个冲突逐项

### board.toml

- 持久化分支 `c581af28` 已经删掉 `elish-hil=normal`，只保留 `elish-hil-run=b2da7a0000000004`。
- 传感器分支 `5458c7b8` 从共同祖先 `da5f23d7` 继承了 `elish-hil=normal`，还带有自己的 `elish-hil-run=b250000000000009`。
- `release-recipe.toml:132` 把 `elish-hil` 列入 `boot_args.forbidden`，原因写明为 `Host HIL label with no linked device-side consumer`。`scripts/verify-b2-persist.py:19-21` 的 `FORBIDDEN` 集合也包含 `elish-hil`。发布校验会拒绝这个参数。
- 最终决议：采用持久化分支的删除结果，只新增 `t970-sensors=20` 和 `elish-haptics=1`。合并后的 `board.toml` 有 53 个 `payload.kernel_args` 元素，没有重复键，文件大小 6566 字节，`elish-hil=` 前缀不存在。

### drivers/ElishUfs/ElishUfs.cpp

- 持久化分支包含持久化存储、音频、电源、按键、霍尔、背光、电池等初始化，并引入 `PersistentStore.h`。
- 传感器分支基于旧基线，只多出 `elish_haptics_start()` 的声明和调用。直接采用传感器版本会回退大量持久化功能，直接采用持久化版本会丢失振动器。
- 最终决议：保留持久化分支全文，在 `extern "C" void elish_battery_init(void);` 之后加入 `extern "C" void elish_haptics_start(void);`，并在 `elish_touch_start_thread();` 之后调用 `elish_haptics_start();`。合并后位置为 `drivers/ElishUfs/ElishUfs.cpp:35` 和 `drivers/ElishUfs/ElishUfs.cpp:1775`。

### package/ElishRpmh.cpp

- 这是 add/add 冲突。持久化分支新增了 `ElishAppsSmmu.h` 引用、`rpmhLock` 与 `appsSmmuLock` 两个 `IOLock *`，用原子比较交换实现 `getLock()`，并导出 `elish_apps_smmu_lock()`；`t970_rpmh_lock()` 和 `t970_rpmh_unlock()` 都改用 `IOLock`。
- 传感器分支只有 `uint32_t rpmhBusy` 全局忙标志，用 `IOSleep(1)` 轮询实现 RPMh 互斥，没有 `elish_apps_smmu_lock()`。它无法为 SMMU 分配器提供共享锁。
- 最终决议：完整采用持久化分支。`elish_smmu::Guard` 依赖 `elish_apps_smmu_lock()`，见 `package/ElishRpmh.cpp:112-115`。传感器的 RPMh 调用接口 `t970_rpmh_write()` 保持不变，传感器功能没有减少。

### package/LegacyDisplayProbe.cpp

- 持久化分支在 `native_legacy_display_late_probe()` 开头调用 `t970_bluetooth_start()`。
- 传感器分支基于旧基线，把这一行替换成 `t970_sensors_start()`，并放在 `native_touch_probe()` 之后，因此直接合并会丢掉蓝牙启动。
- 最终决议：同时保留两个声明和两个调用。`t970_bluetooth_start()` 保持持久化分支的位置，`t970_sensors_start()` 放在 `native_touch_probe()` 之后，维持传感器分支验证过的启动顺序。合并后位置为 `package/LegacyDisplayProbe.cpp:535` 和 `package/LegacyDisplayProbe.cpp:616`。

### package/QcomRpmh.h

- 这是 add/add 冲突。持久化分支在头文件里声明 `t970_rpmh_lock()`、`t970_rpmh_unlock()`、`t970_rpmh_write()`。传感器分支删除了这三行声明，改由各个源文件自行写 `extern`。
- 最终决议：采用持久化分支的头文件。保留公共声明与现有调用方式兼容，传感器侧源文件自带的声明仍然可以正常使用。

## AdspFirmware.c 与 ElishFirmware.c

- `package/AdspFirmware.c` 和 `package/ElishFirmware.c` 都定义了 `sheng_fw_open()`、`sheng_fw_read()`、`sheng_fw_close()` 三个全局符号。两个文件同时参与链接会产生重复符号。归档的静态库全量链接已经出现过 42 个重复符号，`sheng_fw_*` 在其中，见 `.scratch/elish-display/team-20261130/sensors-peripherals/evidence/archive-link.log` 和 `.scratch/elish-display/team-20261130/sensors-peripherals/REPORT.md`。
- `ElishFirmware.c` 是传感器分支对 `AdspFirmware.c` 的替代实现，打开文件时使用 `FREAD | O_NOFOLLOW`，避免跟随符号链接。它同时服务音频固件与 SLPI 固件读取。
- 最终决议：删除 `package/AdspFirmware.c`，只保留 `package/ElishFirmware.c`。
- 构建脚本同步修正：
  - `scripts/build-elish-audio.py:21` 从 `AdspFirmware.c` 改为 `ElishFirmware.c`，`ElishRpmh.cpp` 仍在第 28 行编入 `libElishAudio.a`，因此 `elish_apps_smmu_lock()` 只有这一份定义。
  - `scripts/build-gop-legacy-display.py:381-387` 不再重复编译 `QcomGlink.c`、`QcomMdt.c`、`QcomQmp.c`、`QcomRpmh.c`、`QcomSmem.c`、`QcomSmp2p.c`、`ElishRpmh.cpp`、`ElishFirmware.c`。这些对象由 `libElishAudio.a` 提供，内核链接时使用 `-force_load`。`T970Ssc.c` 仍留在该脚本中编译。
- 这些修正放在 `sensors-build-dedup.patch`，共三个文件：删除 `package/AdspFirmware.c`、修改 `scripts/build-elish-audio.py`、修改 `scripts/build-gop-legacy-display.py`。

## CB6 争用现状证据

- `.scratch/elish-display/mac-hil/runs/b2-sensors/live-09/usb-live.log:120`：SLPI 调查记录 `ID0=0x4c017e57 ID1=0x6000004a ID2=0x00005111 slot7 SMR=0x00000000 S2CR=0x000200ff CB6 SCTLR=0x106 TCR2=0x38071 FSR=0x0`。
- `.scratch/elish-display/mac-hil/runs/b2-sensors/live-09/usb-live.log:121`：候选路由 `SID=0x541 slot=7 bank=6`。
- `.scratch/elish-display/mac-hil/runs/b2-sensors/live-09/usb-live.log:122`：上下文提交并读回 `SID=0x541 slot=7 bank=6 SMR=0x80000541 S2CR=0x6 CBAR=0x1f300 CBA2R=0x1`。
- `.scratch/elish-display/mac-hil/runs/b2-sensors/live-09/usb-live.log:124`：`attach reply SID=0x541 CB=6 FSR=0x400`。故障掩码为 `0xc00001fe`，`0x400` 不在掩码内，因此这一位不构成故障判定。
- `.scratch/elish-display/mac-hil/runs/b2-sensors/live-09/usb-live.log:125`：全局 `GFSR=0x0`。
- `.scratch/elish-display/mac-hil/runs/b2-sensors/live-09/usb-live.log:2612-2613`：陀螺仪和加速度计第 6750 个样本，`status=3 HID=1`，说明 SLPI 数据路径持续工作。
- `.scratch/elish-display/mac-hil/runs/b2-persist/v4-hil-01/usb-live.log:104`：音频 `DMA pa=0x87300000 size=0x80000 sid=0x1801 smr=0x80001801 s2cr=0x6`，`S2CR=0x6` 表示 bank 6。
- `.scratch/elish-display/mac-hil/runs/b2-persist/v4-hil-01/usb-live.log:208`：蓝牙路由 `smmu route 70803 (3 new bank; slot<<8 bank<<16)`，解码为 slot 8、bank 7。
- `.scratch/elish-display/mac-hil/runs/b2-persist/v4-hil-01/usb-live.log:269-272`：Wi-Fi 使用 `CB 8`，SMR 槽 9 和 10，分别对应 SID `0x1c01` 和 `0x1c00`。
- 这些记录说明 SLPI、音频、蓝牙、Wi-Fi 共用同一个 apps SMMU。SLPI 的 bank 扫描与提交如果没有和音频、蓝牙、Wi-Fi 的分配器串行化，两个执行流可能同时选中同一个空 bank，或者同时写同一个空槽。

## Guard 改造设计

- 持久化分支已经提供 `package/ElishAppsSmmu.h`。其中 `IOLock *elish_apps_smmu_lock();` 在第 9 行声明，`elish_smmu::Guard` 在第 21-28 行定义：构造函数调用 `IOLockLock()`，析构函数调用 `IOLockUnlock()`，拷贝构造和赋值被删除。
- `package/ElishRpmh.cpp:26-36` 的 `getLock()` 使用原子比较交换，保证并发首次调用只分配一把 `IOLock`；分配失败直接 `panic()`。`package/ElishRpmh.cpp:112-115` 返回 `appsSmmuLock`。
- 现有的 Guard 使用位置包括 `package/T970Audio.cpp:505` 和 `package/T970Audio.cpp:562`、`package/T970Bluetooth.cpp:351`、`package/T970WifiStack.cpp:389`。SLPI 加入同一把锁以后，四类设备的 SMMU bank 与 SMR 槽扫描全部串行化。
- `sensors-cb6-guard.patch` 在 `package/ElishSlpiDma.cpp:3` 增加 `#include "ElishAppsSmmu.h"`，在 `elish_slpi_dma_start()` 的空指针检查之后、`gDma.ready` 快速返回之前加入 `elish_smmu::Guard guard;`，位置为第 185 行。函数内所有路径都在 Guard 作用域内，包括快速返回、`gMap` 已存在检查、寄存器映射、几何参数检查、SMR/S2CR 扫描、候选 bank 检查、上下文表分配、上下文寄存器读写、回滚和最终成功提交。
- 并发占用处理：`gDma.ready` 的判断和写入在同一把锁内完成，两个并发调用不会同时完成初始化。bank 扫描和 `write32(s2cr, bank)`、`write32(smr, kValid | sid)` 的提交也都在同一临界区内。
- 失败清理处理：原有 `fail()` 闭包会恢复 `SMR`、`S2CR`、上下文寄存器和 `SCTLR`，并在回滚读回校验通过后释放 `gMemory`、清空 `gDma`。Guard 析构函数保证所有提前返回和失败路径都会释放 `IOLock`。如果回滚读回校验失败，代码会保留缓冲区并返回 `true`，这是原先就有的保守行为，Guard 仍然会解锁。
- 日志与统计兼容：补丁没有修改任何 `elish_ramoops_log()` 文本、计数变量或返回值含义。
- 递归检查：`elish_slpi_dma_start()` 的唯一调用点是 `package/T970FastRpc.cpp:363`，调用时没有持有 Guard；其他 Guard 使用位置不会进入 SLPI DMA 初始化。因此不存在同一线程重复获取同一把 `IOLock` 的路径。

## 补丁清单与应用顺序

- `sensors-merge.patch`：相对 `c581af28` 的完整合并结果，共 24 个文件。包含传感器分支的全部新增文件、`HidInputProbe.cpp` 和 `elish-launchd-policy.patch` 的改动，以及五个冲突文件的最终内容。该补丁不包含 Guard 改动，也不删除 `AdspFirmware.c`，不包含构建去重改动。
- `sensors-conflict-resolution.patch`：只包含有实际文本变化的三个冲突文件（`board.toml`、`drivers/ElishUfs/ElishUfs.cpp`、`package/LegacyDisplayProbe.cpp`）。`package/ElishRpmh.cpp` 和 `package/QcomRpmh.h` 采用持久化分支原文，相对 `c581af28` 的差异为零，因此不在补丁里出现。
- `sensors-cb6-guard.patch`：在 `5458c7b8` 的 `package/ElishSlpiDma.cpp` 上加入 `elish_smmu::Guard`，同时加入 `ElishAppsSmmu.h` 引用。
- `sensors-build-dedup.patch`：删除 `package/AdspFirmware.c`，修改 `scripts/build-elish-audio.py` 与 `scripts/build-gop-legacy-display.py`。
- `release-recipe-consumers.patch`：在 `release-recipe.toml` 的 `[boot_args.consumer]` 登记 `t970-sensors` 和 `elish-haptics`，消除发布规则中的未登记启动参数错误。

当前补丁文件的 SHA-256：

- `sensors-merge.patch`：`cb90dd4c54f045c0c3e60e31a5820f7e4595351a26f835bdccddb3a853ce0352`。
- `sensors-conflict-resolution.patch`：`d9c737dd0135bd20dafe4174c23b5ce125c234625fcf50f93ee2623352d40e90`。
- `sensors-cb6-guard.patch`：`b118f885fe4a834c01dce477e40e256853e56d58b49ae2ef575ce59cab13f742`。
- `sensors-build-dedup.patch`：`8fa1353f00d1bf9da29ff1ede78cfc430c59ba610dcd377f2e676c4f9c5e7325`。
- `release-recipe-consumers.patch`：`2aa25ea7964b05d88bb765f055cc54fcf537058111f0665a7c8a7be0d911dea9`。

干净基线上的应用顺序：

1. 检出 `c581af28`。
2. 应用 `sensors-merge.patch`。
3. 应用 `sensors-cb6-guard.patch`。
4. 应用 `sensors-build-dedup.patch`。
5. 应用 `release-recipe-consumers.patch`。

真实 Git 合并流程：

1. 检出 `c581af28`，执行 `git merge origin/sensors`。
2. 对五个冲突文件执行 `git checkout --ours`，再执行 `git add`。
3. 应用 `sensors-conflict-resolution.patch`。
4. 应用 `sensors-cb6-guard.patch`。
5. 应用 `sensors-build-dedup.patch`。
6. 应用 `release-recipe-consumers.patch`。

两条流程产生的工作树内容相同，均与 `work/check-merge-02` 和 `work/final-verify-08` 一致。

## 验证命令与真实结果

- 在 `work/final-verify-08`（从 `source.git` 的持久化分支检出 `c581af28`）依次应用 `sensors-merge.patch`、`sensors-cb6-guard.patch`、`sensors-build-dedup.patch`、`release-recipe-consumers.patch` 成功。
- `diff -rq work/final-verify-08 work/merge-repo --exclude=.git --exclude=__pycache__` 没有输出，退出码 0。
- `python3 -m py_compile scripts/build-elish-audio.py scripts/build-gop-legacy-display.py` 返回 `PY_COMPILE_OK`，退出码 0。
- `python3 work/verify_recipe_contracts.py work/final-verify-08` 输出 `PASS args=53 contracts=53`。
- `python3` 读取合并后的 `board.toml`，输出 `args 53 bytes 6566 dups 0`，并确认 `t970-sensors=20` 存在、`elish-haptics=1` 存在、`elish-hil=` 不存在。
- `grep` 扫描全部 `.cpp`、`.c`、`.h`、`.toml`、`.py` 文件，未发现 `<<<<<<<`、`=======`、`>>>>>>>` 冲突标记。
- 远程只读语法检查（使用 `wt-b2-persist` 的编译参数，源文件为合并结果）：
  - `drivers/ElishUfs/ElishUfs.cpp` 返回 0，stderr 有 538 条警告，0 条错误。
  - `package/LegacyDisplayProbe.cpp` 返回 0，stderr 有 282 条警告，0 条错误。
- `package/ElishSlpiDma.cpp` 使用远程 arm64 编译记录编译为 Mach-O 对象，产物 `work/ElishSlpiDma.final.o`，SHA-256 为 `c5e987949ad9cb20dec78d2ce531cc5254ff4871d1a7039a5cc2f37da303ed9d`。`nm` 显示 `__Z20elish_slpi_dma_startP12ElishSlpiDma` 为外部定义，`__Z20elish_apps_smmu_lockv`、`_lck_mtx_lock`、`_lck_mtx_unlock` 为外部引用。
- 使用 `ld -r -arch arm64 -o work/guard-link-check-2.o work/ElishSlpiDma.final.o work/symbol-check/audio/ElishRpmh.o` 做局部链接，退出码 0。`nm` 显示 `elish_apps_smmu_lock` 只有一份定义（`__TEXT,__text external __Z20elish_apps_smmu_lockv`），未解析符号只剩内核与 IOKit 提供的符号，包括 `_lck_mtx_lock`、`_lck_mtx_unlock`、`_IOLockAlloc`、`_IOLockFree` 等。

## 验证边界与剩余风险

- 没有完成完整内核构建、完整内核链接和实机启动验证。当前证据覆盖源码合并、补丁应用、脚本语法、两个冲突文件的远程只读语法检查、`ElishSlpiDma.cpp` 独立对象编译与局部 `ld -r` 链接。
- `release-recipe-consumers.patch` 已经把 `t970-sensors` 和 `elish-haptics` 登记到 `[boot_args.consumer]`。合并后的 `board.toml` 有 53 个启动参数，发布契约检查输出 `PASS args=53 contracts=53`。
- SLPI、音频、蓝牙、Wi-Fi 同时工作的运行时行为还没有实机验证。Guard 只能保证分配阶段的扫描与提交串行化，不能证明四个设备在持续 DMA 阶段不会出现其他资源冲突。
- `elish_slpi_dma_start()` 在完成 `gMap` 映射后遇到几何参数不合法、DMA 分配失败或没有可用 bank 时会直接返回 `false`，后续调用会因为 `gMap` 已存在而继续返回 `false`。这是传感器分支原有的映射生命周期行为，本次 Guard 补丁没有改变它；如果后续需要支持失败后重试，需要另行设计映射释放流程。
- `ElishRpmh.cpp` 采用持久化版本后，`getLock()` 在首次并发调用时依赖原子比较交换分配锁；如果 `IOLockAlloc()` 失败会直接 `panic()`，这与持久化分支原来的错误处理一致。

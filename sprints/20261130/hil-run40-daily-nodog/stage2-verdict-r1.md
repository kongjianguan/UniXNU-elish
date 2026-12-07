VERDICT: BLOCK (3 BLOCKs)

**BLOCK 1: 候选镜像与关键载荷缺失，无法完成二进制独立核验**
- 审计工作区 `images/` 中不存在两个候选 `.img`，仓库范围内也未找到 `elish-v2-b2-persist-v4-sprint-hil-40*`。当前只有 `evidence/wsl-sha256-manifest.txt`、两份 preflight、构建回执和打包回执中的声明值：
  - `elish-v2-b2-persist-v4-sprint-hil-40-daily-debug-hil.img`：`e420ed02a9b61168d1ad2cb53bcac0f11a06a903ded351764d8c837e1b0eb8a6`
  - `elish-v2-b2-persist-v4-sprint-hil-40-daily-nodog.img`：`f06c6e34a6947bfe6ee7738db2e4d411bb8726665cf88bfd019f0ee89ad9b541`
- 镜像缺失导致以下项目均无法直接核验：两个 ESP 的逐字节等价关系、镜像内实际 boot-args、`kernel.macho.gpuaddon`、`kernel.macho.trustcache`、`kernel.macho.adt`、`scratch-data.img`、trustcache 与 CDHash 的对应关系，以及镜像内 `adrenoprobed`、`NativeAdrenoMetal` 的实际文件集合。
- `images/fat-inventory.json` 声称配对 ESP 只有 `EFI/UniXNU/unixnu.toml` 不同，这项声明同样只能检查文本记录，无法用镜像复核。
- `signed/NativeAdrenoMetal.bundle` 当前只有可执行文件；`images/addon-receipt.json` 记录的 `gpu-build.json`、`_CodeSignature/CodeResources`、`Info.plist` 等 bundle 内容不在工作区，无法确认打包进镜像后的完整 bundle 与回执一致。
- 两份 preflight 的 `PASS (0 blocks)` 只能证明声明哈希之间自洽，不能替代对候选镜像本体的检查。

**BLOCK 2: 内核对象来源与声明的补丁集不一致**
- `inputs/kernel-hotdebug-fast.patch:1034` 定义 `ELISH_DEBUG_RX_BYTES` 为 `4096U`，`:1035` 定义 `ELISH_DEBUG_TX_BYTES` 为 `24U * 1024U`。
- 实际 `images/kernel.macho` 中，`_elish_debug_device_start` 在 `0xbd8e4e8` 装入 `0x80000`，即 `512 KiB`，随后传给 `_kalloc_ext`；`_elish_debug_write` 在 `0xbd92b08` 用 `0x40000`，即 `256 KiB`，做边界比较。这对应缓存源码 `elish_debug_device.inc` 的 `512 KiB` ring 和 `256 KiB` write max，而不是上述补丁的 `24 KiB`。
- `build-run40-kernel.py:40` 固定复用 `objects/kern_exec.o` 的 SHA-256 `22ebe43f8f959b741469a9b88c7af5083ef358dbc7e862b2ed3de3521c93e268`；`:107` 与 `:117` 只是把 Run 27 的 `kern_exec.o` 替换成这个预构建对象，没有从声明的补丁重新编译。`images/build-receipt-debug-hil.json` 和 `evidence/kernel-build-receipt.json` 都记录了这个对象。
- `inputs/qcom-dwc3-chain-pipeline.patch:29` 使用 `ELISH_USB_TX_RING_SIZE`，但 `inputs/` 中没有定义该宏的头文件；定义只出现在缓存目录的 `QcomDwc3.h:13`。
- 结论：`images/release-recipe.toml` 列出的内核补丁集不能生成当前受审内核。若按配方重新构建，`24 KiB` 的内核栈数组还会超过该平台常见的内核栈容量，存在构建结果与发布对象不一致的风险。

**BLOCK 3: Safari 补丁清单重复定义同一符号，补丁链无法按清单复现**
- `inputs/safari-bridge-wait-submitted.patch:159` 与 `inputs/safari-bridge-host-policy.patch:62` 在相同文件 `drivers/AdrenoMetal/bridge/NativeMetalObjects.rs` 中添加同名的 `pub extern "C" fn nmb_command_buffer_wait_submitted`；两个补丁还在 `NativeMetalObjects.h` 中添加同名声明。
- `images/release-recipe.toml:417` 与 `:419` 同时列出这两个补丁。按清单顺序应用第二个补丁会发生上下文冲突或重复定义；实际二进制 `nm -gU` 只有一个 `_nmb_command_buffer_wait_submitted` 符号。
- 这说明至少一个补丁块被丢弃，或者最终源码经过了清单外的手工去重。无论哪种情况，发布输入都无法复现最终二进制。

**WARNINGs / Observations**
- `inputs/pmap-batch-wimg-flush.patch:23` 在 `!APPLE_ARM64_ARCH_FAMILY && !XNU_MONITOR` 下新增逐页 flush 循环。候选内核的实测路径直接逐页调用 `_flush_dcache`，没有基线中的 `_disable_preemption`、`_get_preemption_level`、`_CleanPoC_DcacheRegion_internal`、`_enable_preemption`，并新增了无效物理页的 `panic` 路径。`inputs/pmap-batch-wimg-flush.patch:13` 的 WTHRU 子条件使用 `||`，对任意 `wimg_bits_new` 都为真，所有 WTHRU 迁移都会触发 flush pass。当前没有运行证据证明缓存一致性或抢占行为安全。
- `inputs/safari-render-server-checked.patch:8` 将 render server 策略从 `0`（InPlaceWrites）改为 `1`（InPlace），客户端保持 `2`（Shadow）；`safari-host-page-shadow.patch:8` 中通过 `/private/var/ngpu/debug/host-page-in-place-writes` 开关的路径被移除。这项策略变化没有对应的运行验证。
- 休眠行为在源码层面成立：`inputs/adrenoprobed-hotdebug.patch` 的 `enabled()` 只在 `kern.bootargs` 中出现精确的 `elish-debug=1` 时返回真；`elish_debug_device.inc:254` 的 `elish_debug_device_start()` 只在 `PE_parse_boot_argn("elish-debug") == 1` 时分配 ring 并注册 `/dev/elish_dbg`。`images/unixnu-nodog.toml:16` 明确为 `elish-debug=0`，因此源码层面热调试服务应保持休眠；adrenoprobed 主程序仍会执行一次 GPU 探针。候选镜像缺失，无法验证运行态确实没有设备节点、没有调试服务进程。
- 在这批补丁中未发现新增持久 Data 分区写入路径；`data-persist=2` 在两个配置中相同。受保护源码树的记录在 Stage 1、构建、打包前后保持一致。这些结论来自源码与记录检查，实际镜像内的写入行为仍因镜像缺失无法确认。
- `evidence/disassembly/*.diff` 中的 launchd、mount、UFS、union 和 Wi-Fi 差异目前只表现为地址重定位与偏移变化，未发现 launchd 逻辑变化；但无法据此确认镜像内实际启动项是否又被其他载荷覆盖。

**Verified Integrity Checks**
- 基线镜像本体已直接核验，SHA-256 为 `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`；基线内核本体已核验，SHA-256 为 `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09`。
- `images/kernel.macho` 本体已核验，SHA-256 为 `168497dab55f9ece43f4860862a523b43bab6e15664808da9226c923e171c5ec`，与 `images/kernel-fingerprints.json`、`evidence/kernel-build-receipt.json`、`images/build-receipt-*.json` 中的候选内核记录一致。该文件本体与候选镜像内 ESP 条目是否一致仍无法确认。
- `images/release-recipe.toml` 本体已核验，SHA-256 为 `7f6ca75bbc32f56b4c57e34df4dce8094cc61306c266fd73272f8e5c97fe812f`。
- 两份构建回执、加装包回执、打包回执和内核构建回执的本体哈希均与记录一致，见下表。
- `signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 的本体 SHA-256 与 CDHash 已核验：`bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f`，CDHash `fbc86af0192f79fc99b39a7aea9dcba09b7da9c1`。`signed/adrenoprobed` 的本体 SHA-256 为 `5c6df77086e4299f215798c06e8169a96739d5c19e5d283c56a3a685027ab65d`，CDHash 为 `f60d7fc24f5fab553142bee2bee4960b0b98ea06`。两个 CDHash 与 `images/addon-receipt.json` 的候选记录一致；`adrenoprobed` 的 codesign 校验与权限项检查通过。
- `images/unixnu-debug-hil.toml` 与 `images/unixnu-nodog.toml` 的 boot-args 逐 token 比较只有两处差异：`elish-gui-probe-seconds=600` 改为 `0`，`elish-debug=1` 改为 `0`。nodog 配置中确实同时存在 `elish-gui-probe-seconds=0` 和 `elish-debug=0`。
- `evidence/objdump/kernel_undefined_symbols.txt` 为空；`evidence/objdump/kernel_key_symbols.txt` 中存在 `_pmap_batch_set_cache_attributes_internal`。候选内核的 `_pmap_batch_set_cache_attributes_internal` 包含对 `_flush_dcache` 的调用，未发现非 Apple 的 `_pmap_sync_page_attributes_phys` 调用。
- `evidence/protected-*.txt` 的 Stage 1、构建、打包前后记录全部保持：HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`、状态 `clean`、core diff `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`、core staged `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。
- 两份 preflight 的 Markdown 均为 `PASS (0 blocks)`，JSON 中 `verdict` 为 `PASS`、`blocks` 为 `0`；它们与声明哈希一致，但不覆盖 BLOCK 2 和 BLOCK 3 的补丁来源问题。

| 对象 | 实际 SHA-256 或声明值 | 核验状态 |
|---|---|---|
| debug 候选镜像 | `e420ed02a9b61168d1ad2cb53bcac0f11a06a903ded351764d8c837e1b0eb8a6` | 文件缺失，未独立验证 |
| nodog 候选镜像 | `f06c6e34a6947bfe6ee7738db2e4d411bb8726665cf88bfd019f0ee89ad9b541` | 文件缺失，未独立验证 |
| 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` | 已核验 |
| 基线内核 | `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09` | 已核验 |
| `images/kernel.macho` | `168497dab55f9ece43f4860862a523b43bab6e15664808da9226c923e171c5ec` | 已核验 |
| `images/kernel.macho.gpuaddon` | `acbb06f569b56e094f97e242a1b8595c7a2191d83333d3601ef03c7db574d957` | 声明值，文件缺失 |
| `images/kernel.macho.trustcache` | `4cad51099d6edae01b2de6e571901d80ee5a0be0079c2c8054d26fdaf1674fa7` | 声明值，文件缺失 |
| `images/release-recipe.toml` | `7f6ca75bbc32f56b4c57e34df4dce8094cc61306c266fd73272f8e5c97fe812f` | 已核验 |
| `images/build-receipt-debug-hil.json` | `13b0a3484ad57d58ab6a276a60e252717db78eb1645c1c6c03e7fb063b8776c2` | 已核验 |
| `images/build-receipt-nodog.json` | `12d15ef908aee03c1bf7934b09a55a2dc8dd0eb80764baa6325866fd00e92896` | 已核验 |
| `images/addon-receipt.json` | `ceb355c14b98f3bba41e32bfe03c30037f03996cc0c075b20eff621c88b146e2` | 已核验 |
| `images/pack-receipt.json` | `f870d12704fde2a78815a59eb13c6a9cc231a6c0cb363d4f78a04be96d556884` | 已核验 |
| `evidence/kernel-build-receipt.json` | `836c1cc25dcfd3df7266b36d530735307da1cd95fd62a54ecbac3f4f92c748f7` | 已核验 |
| `signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | `bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f` | 已核验，CDHash `fbc86af0192f79fc99b39a7aea9dcba09b7da9c1` |
| `signed/adrenoprobed` | `5c6df77086e4299f215798c06e8169a96739d5c19e5d283c56a3a685027ab65d` | 已核验，CDHash `f60d7fc24f5fab553142bee2bee4960b0b98ea06` |
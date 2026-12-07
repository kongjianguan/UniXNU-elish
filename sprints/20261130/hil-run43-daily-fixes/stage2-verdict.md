**检查结论**
- `VERDICT: PASS (0 BLOCKs)`

**清单与镜像**
- `shasum -a 256 -c sha256-manifest.txt` 返回 0；288 条记录全部通过；目录内只有 `sha256-manifest.txt` 自身没有列入清单。
- 两个镜像都是 199,307,264 字节，小于 boot_a 的 201,326,592 字节（`images/board.toml` 的 `size_mib = 192`），余量为 2,019,328 字节。
- 两个镜像的 Android boot header 都是版本 1、页大小 4096、header 大小 1,648、kernel_size 2,170,247、kernel_addr 32,768、ramdisk_size 197,132,288、ramdisk_addr 16,777,216、tags_addr 31,457,280。镜像布局为 4,096 + 2,174,976 + 197,132,288。
- darwinboot 区域的 SHA-256 为 `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58`，与 pack receipt 一致。ESP 区域的 SHA-256 分别为 `ba9d8329522ff5b287a8baaac50d07b2282958bdc5b453f77df8be244bd1a672` 以及 `1f3a40e4c97fc66e00d27a091d8b8940a18a655a00fd86436e050f6f002ff19b`，与 pack receipt 一致。两个镜像的 SHA-256 与清单、build receipt、pack receipt 全部一致。

**ESP 文件级差异**
- FAT32 参数：每扇区 512 字节、每簇 4 个扇区、保留 32 个扇区、两个 FAT、每个 FAT 750 个扇区、根目录簇 2、总扇区 385,024、数据簇 95,873、卷标 `ELISHESP`。
- 两个镜像的目录树相同，共 6 个文件：`Payloads/kernel.macho` 127,508,480 字节、`Payloads/kernel.macho.adt` 17,608 字节、`Payloads/kernel.macho.gpuaddon` 34,946,000 字节、`Payloads/kernel.macho.trustcache` 61,904 字节、`Payloads/scratch-data.img` 1,118,368 字节、`unixnu.toml` 分别为 1,332 以及 1,330 字节。除 `unixnu.toml` 外，起始簇与长度完全一致。
- 从镜像按簇读取的文件哈希与 `images/` 下的文件一致：kernel `210341c4...`、adt `807f23d7...`、gpuaddon `f6f8d06e...`、trustcache `afdb93b3...`。嵌入的 `unixnu.toml` 与 `images/unixnu-debug-hil.toml`、`images/unixnu-nodog.toml` 的 SHA-256 分别一致：`e99b7c92...` 以及 `e441af92...`。
- 逐字节比较两个镜像，共 664 个字节不同，范围为：文件偏移 576-595（boot id 的 20 字节 SHA1）；2,959,375-2,968,884（目录项时间戳以及 `unixnu.toml` 内容）；199,307,217-253（最后一个簇内的空闲区）。目录项差异全部落在 32 字节条目的偏移 15 和 23，也就是创建时间与写入时间的高字节，没有触及名称、属性、起始簇以及长度。
- `unixnu.toml` 位于簇 6，起始偏移 2,967,552；两个镜像只在文件长度范围内的内容不同。文件内容层面的差异只有 `EFI/UniXNU/unixnu.toml`。
- boot_args：debug-hil 为 57 个 token、971 字节；nodog 为 57 个 token、969 字节；只有 `elish-usb-log`、`elish-gui-probe-seconds`、`elish-debug` 三个 token 不同（1/600/1 对 0/0/0）。全部小于 1,000 字节。

**信任缓存与 Mach-O**
- `images/kernel.macho.trustcache` 为 61,904 字节，按 24 字节记录解析共 2,570 条。两个 CDHash 各出现一次：`adrenoprobed` 位于 61,712，`NativeAdrenoMetal` 位于 61,736，类型字段都是 2。
- `codesign --verify --deep --strict` 对 `signed/NativeAdrenoMetal.bundle` 通过；`codesign --verify --strict` 对 `signed/adrenoprobed` 通过。`signed/metal.cdhash` 以及 `signed/adrenoprobed.cdhash` 与 codesign 输出的 CDHash 一致，并且与 `images/pack-receipt.json` 的对应值一致。
- preflight 的 11 个 `target.trust.*` CDHash 全部能在 trustcache 中找到。
- `images/kernel.macho` 以及 `signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 中指令 `0xD503295F`（DIT）的出现次数都是 0。
- `images/kernel.macho` 的 `nm -u` 结果为 0；Mach header flags 为 `0x00200001`（NOUNDEFS、PIE）；25 个 load command、5,856 字节。
- `evidence/objdump/kernel_key_symbols.txt` 的 17 个符号全部存在。recipe 中 kernel 的 28 个 required string、NativeAdrenoMetal 的 12 个 required string 全部存在；NativeAdrenoMetal 的 5 个 forbidden string 全部不存在。

**五个补丁**
- 五个 patch 都能在 `sources/` 上反向应用，`git apply --check -R` 全部返回 0。`sources/` 中 11 个相关源文件的 SHA-256 与 `evidence/kernel-build-receipt.json` 一致。
- recipe 与 build receipt 的 kernel patch 数量都是 132，metal patch 数量都是 20，没有缺失或者多出的 patch。五个输入的 SHA-256 与 recipe、receipt 记录一致；`signed/NativeAdrenoMetal.bundle/gpu-build.json` 的 `metal_patch_sha256` 为 `633992f6...`，与输入一致。
- native display：`gBlankSwapActive` 是文件内静态符号 `__ZL16gBlankSwapActive`，`nm` 类型为 `b`，没有全局导出。类偏移 `0x9c6` 以及 `0x9c7` 仍然是 `sleepRequested` 以及 `blankAttempted`，没有新增成员。
- native display 的反汇编证据：`unblankFromSwap` 在 `0xfffffff00c089020` 检查该标志以及 `sleepRequested`，清零后调用 `elish_backlight_set_blank(false)`；`kickSwapQueue` 的 blank 路径在 `0xc087d2c` 写入标志，在 `0xc087d3c` 调用 `elish_backlight_set_blank(true)`；`latchFired` 在 `0xc08b9c0` 执行同样的 unblank；`finishGpuSwap` 在 `0xc088ef8` 以及 `0xc088f58` 调用 unblank；CPU 拷贝路径的调用在 `0xc08822c`；`stop` 在 `0xc086f98` 检查 `0x9c7` 以及 `0xa88`，随后调用 `elish_backlight_set_blank(false)`。
- GPU sandbox：`_is_io_registry_entry_get_property` 以及 `_is_io_registry_entry_get_property_bytes` 调用 `native_sandbox_grant_get_property`；`_ipc_kobject_server` 在 `0xb8f618c` 调用 `_native_kobj_map_grant`；`_native_kobj_map_grant` 以 `0xb2f` 为基准检查 msgh_id 2863/2864，查询 IOConnect 后调用 `_native_adreno_connect_granted`。`GpuProbe` 设置 `NativeSandboxGrantProcess=*` 以及 `NativeSandboxGrantDenyProcess=mediaserverd`。
- USB：`_elish_usb_cdc_configured` 位于 `0xfffffff00c0c2610`；`_usb_cdc_tx_inflight` 在 `0xc0c25fc` 以及 `0xc0c2604` 使用 `ldar`；`startController` 使用 `IOSleep(50)`（`mov w0,#0x32`，`0xc0c0b4c`）；`restartController` 的上限为 5000（`mov w9,#0x1388`，`0xc0c2bb8`）；`[usb-restore]` 字符串存在。
- backlight：`_elish_backlight_set_blank` 的 blank 路径先调用 `writeBrightness(0)`，再调用 `writeEnable(targetEnable)`；unblank 路径先调用 `writeEnable`，再调用 `writeBrightness(gCurrentBrightness)`。`elish_power_i2c_write` 的常量掩码 `0x130`（`0xc0cbd88`）允许寄存器 4、5、8，地址必须为 `0x11`。
- metal：NativeAdrenoMetal 的 SHA-256 从 run26 的 `5a13bee5...` 变为 `80b0fd71...`，CDHash 从 `430b46ea...` 变为 `4f2a873a...`。`sources/translator/.../tests/buffer_texture.rs` 新增了 framebuffer_only 行距用例，`gpu-build.json` 固定了对应的 patch 哈希。

**报告一致性**
- 两份 preflight 各有 713 项检查，全部为 PASS。逐项比较只有 6 项不同：`boot_args.bytes`、`boot_args.elish-usb-log`、`boot_args.elish-gui-probe-seconds`、`boot_args.elish-debug`、`baseline.semantic_diff` 的 changes 数量、`target.image_integrity`。其余 707 项相同。

**不构成阻断的发现**
- 空闲区残留：最后一个簇 95,874 的 FAT 项为 0，说明它属于空闲区。199,307,217-253 处两个镜像不同，内容形如 `0x7ffd...` 以及 `0x7fff...` 的进程地址。它不影响文件以及启动，但是会让镜像在逐字节层面不可复现，并且把构建主机的地址残留在镜像中。建议在打包时清零未使用的尾部。
- FAT 时间戳不同：两个镜像分别构建，根目录、EFI、UniXNU、Payloads 目录项的创建时间以及写入时间高字节不同。这是元数据差异，不属于文件内容差异。
- blank 失败路径：`gBlankSwapActive` 在 `elish_backlight_set_blank(true)` 返回 false 时仍然置位。随后 `setDisplaySleep(true)` 把它转换成 `blankAttempted`，`blankAfterTransfer()` 因为 `blankAttempted` 已经置位而不再重试硬件熄灭。正常路径不受影响；I2C 连续失败时会少一次休眠熄灭重试。
- 安全面扩大：`NativeSandboxGrantProcess=*` 让所有进程都能打开 AGX 加速器，配合 map grant 可以映射 GPU 内存；`mediaserverd` 被单独拒绝。这个行为是补丁的设计目标，运行时影响没有在设备上验证。
- MIG 消息号 2863/2864 没有从二进制中独立解码到 routine 名称；已经确认编译后的调用点以及 AGX 类型检查存在。

**没有验证的范围**
- 目录内没有设备启动、HIL 运行、真实背光、按键、USB 拔插、Metal drawable 的运行日志；以上结论来自静态检查以及二进制证据。
- 11 个 dyld shared cache 文本修补需要对应的 cache 文件才能独立复核；preflight 的 donor/packed 记录全部为 PASS。
- trustcache 采用版本 7 容器，已经核对 CDHash 以及记录布局；加载器对该容器的运行时接受情况没有在本目录内验证。
- `rtc-sync` 以及 `wifi-prefs-summary` 的 launchd 作业没有 `matching_jobs` 检查；其余作业有 `matching_jobs=1`。
- run26 基线镜像不在本目录，`baseline.semantic_diff` 只能对照 preflight 记录复核。

VERDICT: PASS (0 BLOCKs)
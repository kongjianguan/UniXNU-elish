# `elish` Upstream SM8250 Migration & Stage v7 GPU Blueprint (Action B1 Phase 1)

Date: 2026-11-27  
Target Device: Xiaomi Pad 5 Pro 11-inch Wi-Fi (`elish`, SM8250-AC / Snapdragon 870, 6 GB RAM)  
Target OS: iPadOS 17.7.11 (`21H461`, `iPad7,1` / `j120ap`)  
Local Staging Root (`Laptop-Misaka` WSL2): `/home/misaka/workspace/unixnu-elish-build/`

## 1. Inspected Upstream & Reference Repositories

All three upstream SM8250 reference repositories were shallow-cloned (`--depth 1`) under `/home/misaka/workspace/unixnu-elish-build/refs/` and inspected read-only alongside the existing `UniXNU` tree:

| Repository / Tree | Local Path (`Laptop-Misaka`) | Head Commit | Role in `elish` Migration |
| :--- | :--- | :--- | :--- |
| `UniXNU/UniXNU` (local tree) | `UniXNU/` | `8542980` (`docs: refresh device records`) | Format-2 build driver (`scripts/unixnu/`), OS profile `ipados-17.7.11-21H461`, `AdrenoMetal` (`c9ebd2f`), `GopFramebuffer` (`b0d812d`), `ArmCpu` (`5f37026`), `AdrenoFirmware` (`20ad3d7`), `AdrenoPM4` (`282606b`), `ArmSmmu4K` (`83969cd`) |
| `FFT-infra/UniXNU-sm8250-common` | `refs/UniXNU-sm8250-common/` | `a67a9bf` (`chore: bring the parked USB nodes onto main`) | Shared SM8250 SoC layer: `dts/sm8250.dtsi`, `configs/sm8250.config`, SMP patches (`native-smp-secondary.patch`, `native-smp-type-clusters.patch`), `kits/Sm8250Platform/{A650Gmu*,A650GmuPower*,A650GmuRegions*}` |
| `rui12366B/UniXNU-gts7xlwifi` | `refs/UniXNU-gts7xlwifi/` | `88b34f9` (`gts7xlwifi: move to upstream UniXNU main; Bluetooth, S Pen, USB, 6.7 GB`) | Primary production SM8250 reference: `drivers/Adreno650`, `dpu-scanout=2` (`DpuWindow.h`), `21H461` sRGB/BGRA8 `text_fixups`, `Turnip` BO retire-safe patch, `NativeSandboxGrantEntitlement`, `CpuFreqProbe.cpp` (EPSS DVFS + TSENS), 4+3+1 clusters, `QcomDwc3`, `QCA6390` Wi-Fi/BT, `CS35L41` audio |
| `xVanTuring/UniXNU-pipa` | `refs/UniXNU-pipa/` | `cdb3d62` (`drivers: AdrenoMetal 2ff4be9, its bridge patches stacked on upstream's`) | Xiaomi SM8250 tablet sibling (`0x06050002` Adreno 650v3, `NVT-ts-spi` on QUP0 SE4 `0x990000` / TLMM GPIO 39, `GpuProbe.cpp` modes 1..12, `CP_APRIV_CNTL`, `pipa-metal-withhold=apple-families`) |

---

## 2. Build-System Architecture: Upstream Format 2 vs Current `stage_c_unified`

### 2.1 Upstream `UniXNU` Format 2 + `sm8250-common` + Device Repo
`UniXNU` (`scripts/unixnu/cli.py`, `config.py`, `feeds.py`, `kernel.py`, `devicetree.py`, `payload.py`) uses a three-layer composition model configured via `unixnu.local.toml` (or `-D <device_repo>`):

1. **Core Repo (`UniXNU/`)**: Owns `profiles/arch/arm64`, `profiles/os/ipados-17.7.11-21H461`, upstream components (`components.toml`), external Apple/EDK2 references (`feeds.toml`), and the `unixnu` orchestrator (`defconfig`, `fetch`, `tree`, `build kernel|package|firmware|payload`, `bootimg`).
2. **SoC Repo (`UniXNU-sm8250-common/`)**: Referenced from the board's `feeds.toml` (`kind = "soc"`, `name = "sm8250"`). Supplies:
   - `soc.toml` (`schema_version = 2`, `name = "sm8250"`)
   - `dts/sm8250.dtsi` (CPU nodes `cpu0..cpu7`, `gic@17a00000`, `ufshc@1d84000`, `ufsphy@1d87000`, `gpu@3d00000`, `gmu@3d6a000`, `gpu_smmu@3da0000`, `usb@a600000`, `usb-device@a600000`, `geniqup@9c0000`)
   - `configs/sm8250.config`
   - `patches/xnu/series` (`native-smp-secondary.patch`, `native-smp-type-clusters.patch`)
   - `kits/Sm8250Platform/` (`A650Gmu.c`, `A650GmuPower.c`, `A650GmuRegions.c`)
3. **Device Repo (`UniXNU-elish/`, structured like `UniXNU-gts7xlwifi` / `UniXNU-pipa`)**:
   - `board.toml` (`schema_version = 2`): declares `[board]` (`soc_source = "sm8250"`, `os_profile = "ipados-17.7.11-21H461"`, `kit = "elish"`), `[components]`, `[kernel]` (`defconfig`, `config_fragments`, `patch_series`, `archives`, `[kernel.prelink]`), `[device_tree]` (`source = "device:dts/elish.dts"`, `include_dirs = ["soc:dts"]`), `[ipsw]`, `[firmware]`, `[payload]` (`kernel_args`, `text_fixups`), `[payload.adt]`, and `[adt.*]`.
   - `feeds.toml`: pins `sm8250-common` and local/vendored driver overrides (`Adreno650`, `ElishUfs`, `NovatekNT36523`, etc.).
   - `configs/elish_defconfig`: full `CONFIG_XNU_*` settings (with `CONFIG_XNU_BUILD_ARCHIVES=y`).
   - `dts/elish.dts`: includes `"sm8250.dtsi"`, sets memory span, `reserved-memory`, `cluster-type`/`die-cluster-id`, and enables board peripherals (`status = "okay"`).
   - `package/`: board probes (`GpuProbe.cpp`, `LegacyDisplayProbe.cpp`, `CpuFreqProbe.cpp`, `HidInputProbe.cpp`, `KeyStoreProbe.cpp`, `ShengPlatformPower.cpp`, generated `GpuFirmwareA650.c`).
   - `scripts/`: archive builders invoked by `[kernel].archives` (e.g., `build-adreno650.py`, `build-gop-legacy-display.py`, `gen-gpu-firmware-a650.py`).
   - Note on `scripts/unixnu/tree.py`: the device `package/` directory is linked into `out/<board>/tree/kits/<kit>/` (e.g. `kits/elish/`), while `UniXNU/package/` stays at `tree/package/`. Builders locate board probes via `ROOT.glob('kits/*/<File>.cpp')`.

### 2.2 Current `elish` Tree vs Upstream Target
Currently in `/home/misaka/workspace/unixnu-elish-build/UniXNU`:
- `out/elish/.config` is still a **Format 1 / Stage 1** scaffold (`CONFIG_XNU_SHENG_PMGR=n`, `NATIVE_UFS=n`, `NATIVE_ADRENO=n`, `NATIVE_LEGACY_DISPLAY=n`), and `out/elish/tree/board.toml` is missing.
- `scripts/build-unified-kernel.py` and `scripts/package-elish-full-ipados.py` bypass `unixnu build` and manually compile/patch XNU objects (`bsd_init.c`, `pe_init.c`, `pe_kprintf.c`, `prng_random.c`), force-load four standalone `.a` archives (`libNovatekNT36523.a`, `libQcomDwc3.a`, `node19` `libNativeLegacyDisplay.late.a`, `libElishUfs.a`), copy a static reference `kernel.macho.adt`, and pack `ELISHESP`.
- **Why migrate to Format 2**: `Adreno650`, `AdrenoMetal`, `dpu-scanout=2`, `4+3+1` clusters, `EPSS DVFS`, `text_fixups`, and `NativeSandboxGrantEntitlement` rely on coordinated `patch_series`, `[kernel].archives` (`build-adreno650.py`, `build-gop-legacy-display.py`), `devicetree.py` ADT generation, and `payload.py` (`text_fixups` + `gpu_addon` + `owner_trust_cache`). Continuing with ad-hoc object patching in `build-unified-kernel.py` would require reimplementing `unixnu`'s build pipeline by hand and diverges from `sm8250-common` and `gts7xlwifi`/`pipa`.

---

## 3. Exact Gap Inventory for `elish`

### 3.1 Already Working / Extracted on `elish`
| Subsystem | Current `elish` Asset / Evidence | Notes for Reuse in Format 2 |
| :--- | :--- | :--- |
| UEFI & Boot Image | `Mu-elish` (`SILICIUM_UEFI.fd` 3.0 MiB, `MemoryMapLib.c` 42 descriptors audited, header v1 / 2048B page, `cont_splash_region@9c000000` + `0x2300000`, `1600x2560` GOP) | Keep `Mu-elish` UEFI; configure `[firmware]` / `bootimg` to match `elish` DTB & header v1 |
| Native UFS Storage | `UniXNU/drivers/ElishUfs/` (`ElishUfs.cpp`, `GccUfs.h`, `SmmuTakeover.h`, `RootTransportLayout.h`, `WholeUserdataDisk.h`, `WholeUserdataRoot.h`) | Already uses SM8250 constants (`0x01d84000`, `0x01d87000`, `0x00177000`, `kUfsStreams={0x0e0, 0x4e0}`, `UFS_SMMU_FIRMWARE_BYPASS=1`). Needs `DpuWindow.h` (for `dpu-scanout=2`) and clean hook via `[kernel].archives` instead of raw `bsd-init-elish.patch` |
| Touch Controller | `UniXNU/drivers/NovatekNT36523/` + `UniXNU/drivers/QcomGeniSpi/` + `scripts/build-elish-touch.py` | Targets `1600x2560`, 10 contacts, QUP SE4 `0x990000`, TLMM GPIO 39. Wire into `ShengHidInput` + `LegacyDisplayProbe.cpp` (`HidInputProbe.cpp`) |
| USB CDC-ACM Log | `UniXNU/drivers/UsbCdcAcm/QcomDwc3.cpp` | Live CDC-ACM console on DWC3 `0xa600000`. Keep as fallback / parallel debug option (`QcomXnuUsbDebug` or `UsbCdcAcm`); later stage can switch `0xa600000` to `gts7xlwifi`'s `drivers/QcomDwc3` (Apple USB stack) |
| CPU Display Path | `GopFramebuffer` (`NativeLegacyDisplay` + `NativeGOPPresenter`) | Already proven in `node19` / unified build; upgrade to `UniXNU` `b0d812d` (`dpu-scanout=2` + `NativeGOPWire.h` XR10/sRGB support) |
| A650v3 Firmware | `/home/misaka/workspace/unixnu-elish-build/firmware-a650/` (`a650_sqe.fw` 31632B, `a650_gmu.bin` 41548B, `a650_zap.elf` 13964B + `.mdt`/`.b00..b02`) | Ready for `gen-gpu-firmware-a650.py` -> `package/GpuFirmwareA650.c` (verify `a650_sqe.fw` microcode version, see Section 6) |
| Future Audio / Wi-Fi FW | `SYT_elish_OS2.0.211.0_15_601c1.zip` (`adsp.mdt`/`.b00..b18`, `qca6390/amss20.bin`, `Data.msc`) | Matches `gts7xlwifi` QCA6390 (`ath11k`) and ADSP + `CS35L41` architecture for post-GPU stages |

### 3.2 Gaps to Wire from `sm8250-common`, `gts7xlwifi`, and `pipa`
| Subsystem | Gap in `elish` | Exact Upstream / Reference Source |
| :--- | :--- | :--- |
| Format-2 Board Scaffold | Missing `board.toml`, `feeds.toml`, `configs/elish_defconfig`, `dts/elish.dts`, `scripts/make-elish-adt.py` | Model on `refs/UniXNU-gts7xlwifi/{board.toml,feeds.toml,configs/gts7xlwifi_defconfig,dts/gts7xlwifi.dts}` + `refs/UniXNU-sm8250-common/` |
| `UniXNU` Core Carries | Check/port `gts7xlwifi` host patches onto `UniXNU` `8542980` | `refs/UniXNU-gts7xlwifi/docs/host-patches/unixnu-main/0001..0003`: `/filesystems/DoNotUseSEP` in `devicetree.py`, `STORAGE_DATA_VOLUME` guard in `payload.py`, `turnip-darwin-bo-retire-safe.patch`, `macho-self-bind-weak-imports.py` classic bind fallback, `cluster-type`/`die-cluster-id` in `devicetree.py` |
| A650 GMU & Power Layer | No GMU cold start, CX/GPUCC bringup, or AOP cmd-db parser yet | `refs/UniXNU-sm8250-common/kits/Sm8250Platform/{A650Gmu.{c,h},A650GmuPower.{c,h},A650GmuRegions.{c,h}}` (use directly instead of `gts7xlwifi`'s older `kits/pipa/` copy) |
| A650 Kernel GPU Driver | `UniXNU` only has `drivers/Adreno740`; `NATIVE_ADRENO` is `n` | Vendor `refs/UniXNU-gts7xlwifi/drivers/Adreno650/` + `kits/{ArmSmmu4K,AdrenoFirmware,AdrenoPM4}` + `package/GpuProbe.cpp` + `scripts/build-adreno650.py` |
| `AdrenoMetal` & `Turnip` | Not built/packaged into `gpu.addon` + `owner_trust_cache` for `elish` | `UniXNU/drivers/AdrenoMetal` (`c9ebd2f`) + `gts7xlwifi` `docs/host-patches/adreno-metal-main/0001..0002` (`scanout_xr`, fresh shader cache dir) + `turnip-darwin-bo-retire-safe.patch` + `NativeMetalWithhold=apple-families` + `t970-sandbox-grant-entitlement.patch` |
| Direct Scanout & sRGB/BGRA8 | CPU copy to `0x9c000000` only; no `DpuWindow` or `21H461` format fixups | `UniXNU/drivers/GopFramebuffer` (`b0d812d`, already has `dpu-scanout=2`) + `gts7xlwifi/drivers/ShengUfs/DpuWindow.h` (SMMU streams `0x820`/`0x821`) + `gts7xlwifi` `board.toml` 12 `text_fixups` + `artwork-display-gamut="sRGB"` + `display-scale=2` |
| SMP 4+3+1 & EPSS DVFS | Single-cluster / static freq; no TSENS thermal throttle | `sm8250-common` `native-smp-secondary.patch` + `native-smp-type-clusters.patch` + `gts7xlwifi/patches/xnu/t970-three-clusters.patch` + `package/CpuFreqProbe.cpp` (with TSENS `0xc263000`/`0xc265000` throttle) |
| Keys & Battery | No `IOPMPowerSource` battery driver or PMIC keys HID | Keys: `pipa/package/Buttons.c` / `gts7xlwifi/package/ButtonProbe.cpp`; Battery: **must write `elish`-specific I2C/SPMI driver** for TI `bq27z561` + `qpnp-smb5` (see Section 6) |

---

## 4. Verified `elish` Hardware Parameter Table

All `elish` values below were verified directly against `/home/misaka/workspace/unixnu-elish-build/elish-active.dts` and cross-checked with `sm8250.dtsi`, `pipa`, and `gts7xlwifi`.

| Parameter | `elish` Verified Value (`elish-active.dts`) | `pipa` / `gts7xlwifi` Comparison | Notes / Action |
| :--- | :--- | :--- | :--- |
| SoC / MSM ID | `qcom,msm-id = <0x164 0x20001>` (`chip_id = "0x164"`, SM8250-AC) | `gts7xlwifi`: `0x164`; `pipa` ADT: `207` | Use `chip_id = "0x164"` (or target ADT match) |
| DRAM Banks | Bank 1: `0x80000000 + 0x3cc00000` (972 MiB, ends `0xbcc00000`)<br>Bank 2: `0xc0000000 + 0x140000000` (5 GiB, ends `0x200000000`) | `gts7xlwifi`: 8 GB (`0x80000000..0x280000000`)<br>`pipa`: 16 GB (3 banks up to `0xa00000000`) | Total ~5.95 GiB; `[payload].dram_size = "0x180000000"`, `t970-dram-end = 0x200000000` |
| `owned_memory_size` | Must fit UEFI contiguous conventional run in Bank 2 (`0xc0000000..0x200000000`) or `0xd0000000..0x100000000` | `pipa`: `0x170000000` (5.75 GiB)<br>`gts7xlwifi`: `0x28000000` (640 MiB) + `dram-extend` + `dram-holes` + `memory-outside` | Audit `Mu-elish` `MemoryMapLib.c` free spans; if >= 4 GiB contiguous free in Bank 2, use `0x100000000` (4 GiB) first, else adopt `t970-dram-extend` + `t970-dram-holes` |
| Reserved Memory (Critical) | `cmd-db`: `0x80860000 + 0x20000` (`no-map`)<br>`smem`: `0x80900000 + 0x200000` (`no-map`)<br>`pil_gpu_region`: `0x8681a000 + 0x2000` (`no-map`)<br>`cont_splash_region`: `0x9c000000 + 0x2300000`<br>`disp_rdump_region`: `0xb0400000 + 0x1000000` (`no-map`) | `gts7xlwifi`: `cmd-db` `0x80860000`, `cont_splash` `0x9c000000+0x2300000`, `zap` `0x9031a000`<br>`pipa`: `pil_gpu_region` `0x8681a000`, `cont_splash` `0x9c000000+0x2300000` | Exact `cmd-db` (`0x80860000`) and `pil_gpu_region` (`0x8681a000`) match `pipa` and `A650GmuPower.h`! Note `MemoryMapLib.c` reserves `0x9c000000+0x2400000` for Display |
| GPU Core (`qcom,kgsl-3d0@3d00000`) | `qcom,chipid = <0x06050002>` (**Adreno 650v3**)<br>`kgsl_3d0_reg_memory`: `0x03d00000 + 0x40000`<br>`cx_dbgc`: `0x03d61000 + 0x800`<br>`rscc`: `0x03de0000 + 0x10000`<br>`isense_cntl`: `0x03d8b000 + 0x2000`<br>`qdss_gfx`: `0x06900000 + 0x80000` | Identical to `pipa` (`0x06050002`) and `sm8250.dtsi` (`0x03d00000`, `0x03d61000`, `0x03de0000`) | `A650_GPU_BASE_*` in `sm8250-common/kits/Sm8250Platform/A650GmuPower.h` matches 1:1 |
| GPU UBWC / Bank Bit | `qcom,highest-bank-bit = <16>` (`0x10`)<br>`qcom,min-access-length = <32>` (`0x20`)<br>`qcom,ubwc-mode = <4>` | `pipa` / `gts7xlwifi`: `highest-bank-bit = 16`, GMEM 1.125 MiB | Keep `highest-bank-bit = 16` in `NativeAdrenoCpInit` / `hw_init` |
| GMU & PDC (`qcom,gmu@3d6a000`) | `kgsl_gmu_reg`: `0x03d6a000 + 0x30000`<br>`kgsl_gmu_pdc_cfg`: `0x0b290000 + 0x10000`<br>`kgsl_gmu_pdc_seq`: `0x0b490000 + 0x10000`<br>`mbox`: AOP `<0x02 0x00>` | Identical to `sm8250.dtsi` & `A650Gmu.h` | Works unmodified with `A650Gmu.c` |
| GPU / GMU IRQs | `kgsl_3d0_irq`: SPI `300` (`0x12c`, level-high)<br>`kgsl_hfi_irq`: SPI `304` (`0x130`, level-high)<br>`kgsl_gmu_irq`: SPI `305` (`0x131`, level-high) | Identical to `sm8250.dtsi` (`<0 300 4>`, `<0 304 4>`, `<0 305 4>`) | Route through `ArmCpu` |
| GPU SMMU (`0x03da0000`) | `gfx3d_user`: `<0x182 0x00 0x401>`, `qcom,gpu-offset = <0xa8000>`<br>`gfx3d_secure`: `<0x182 0x02 0x400>`<br>`gmu_user`: `<0x182 0x04 0x400>`<br>`gmu_kernel`: `<0x182 0x05 0x400>` | Identical to `pipa` & `gts7xlwifi`: GMU bank 1 (streams `5`, `0x405`), GPU bank 0 (streams `0`, `1`, `0x400`, `0x401`) | Requires `ArmSmmu4K` accepting `0x000203ff` fault S2CRs (present in `gts7xlwifi`/`pipa` `ArmSmmu4K`) |
| Panel Geometry | Dual-DSI video (`k81_42_02_0a` / `35_02_0b` CPHY or `l81a_42_04_0a` DPHY), `800x2560` x 2 = **`1600x2560`**, 120 Hz (`0x78`), TE GPIO `66`, Reset GPIO `75` | `gts7xlwifi`: `2800x1752` (`display-scale=2`)<br>`pipa`: `1800x2880` (`display-scale=2`) | `display-scale = 2` (`800x1280` points), `artwork-display-gamut = "sRGB"`, `vsync = 60` (or `120`), `DpuWindow` streams `0x820`/`0x821` |
| Touch (`novatek,NVT-ts-spi`) | QUPv3 wrapper 0 SE4 `spi@990000` (size `0x4000`), IRQ SPI `605` (`0x25d`), max `19.2 MHz` (`0x124f800`), IRQ TLMM GPIO `39` (`0x27`), makers `0x42`/`0x08`/`0x35` (`novatek_nt36523_k81a_fw01/02.bin`) | `pipa`: `NVT-ts-spi` on `spi@990000`, TLMM GPIO `39`, `1800x2880` | Keep `elish`'s working `NovatekNT36523` (`1600x2560`) and bridge into `ShengHidInput` |
| CPU Topology & EPSS | `cpu0..3` (`0..0x300`, A55, domain 0)<br>`cpu4..6` (`0x400..0x600`, A77, domain 1)<br>`cpu7` (`0x700`, A77 Prime, domain 2)<br>EPSS: `0x18591000`, `0x18592000`, `0x18593000` (`0x1000` each)<br>TSENS: `0x0c263000`, `0x0c265000` | Identical to `gts7xlwifi` (`kDomainBase = {0x18591000, 0x18592000, 0x18593000}`, `kDomainCpus = {4, 3, 1}`, TSENS `0xc263000`/`0xc265000`) | Reuse `gts7xlwifi` `t970-three-clusters.patch` + `CpuFreqProbe.cpp` directly |
| USB (`ssusb@a600000`) | Primary `dwc3@a600000` (size `0xd93c`, `dr_mode="drd"`, `high-speed`, IRQ `133`); Secondary host `ssusb@a800000` | Identical primary `0x0a600000` to `sm8250.dtsi` & `gts7xlwifi` | Keep `UsbCdcAcm` (`0xa600000`) for early GPU bringup logs; later switch to `gts7xlwifi` `drivers/QcomDwc3` (`usb-complex,s5l8900x` + `usb-device,t7000`) |
| Battery / Charging | Dual-cell TI `bq27z561_master@55` + `bq27z561_slave@55` (I2C) + `qcom,qpnp-smb5` (`fg-gen4` disabled!) + `xiaomi,usbpd-pm` + `bq25970`/`ln8000` | `gts7xlwifi`: `MAX77705` (I2C)<br>`pipa`: `PM8150B` `qpnp,fg` gen4 (SPMI) | **Do not copy `pipa` `NativeBattery.cpp` (`qpnp-fg-gen4` is `disabled` in `elish-active.dts`) or `gts7xlwifi` `MAX77705`**; write `ElishBattery` over GENI I2C for `bq27z561` |
| Future Wi-Fi / Audio | `qca6390`: `wlan-en` GPIO 20, `bt-en` GPIO 21, `sw-ctrl` GPIO 124, PCIe RC 0; Audio: `CS35L41` (GPIO 112/113) | Matches `gts7xlwifi` (`ath11k` + `CS35L41`) | Out of scope for Stage v7; unblocked post-GPU |

---

## 5. Minimal Staged Implementation Milestones

### Step B1.1: Clean Upstream Format-2 `elish` Board Skeleton (CPU Lock Screen + Touch + USB Log)
**Goal**: Replace ad-hoc `build-unified-kernel.py` / Format-1 scaffold with a clean `UniXNU-elish` Format-2 device repo built via `./unixnu` against `UniXNU` (`8542980`) + `sm8250-common` (`a67a9bf`), matching current baseline functionality.
- **Files to create/wire**:
  - `board.toml` (`schema_version = 2`, `soc_source = "sm8250"`, `os_profile = "ipados-17.7.11-21H461"`, `kit = "elish"`).
  - `feeds.toml` (pin `UniXNU-sm8250-common` `a67a9bf`; local `ElishUfs`, `NovatekNT36523`, `GopFramebuffer`, `ShengHidInput`).
  - `configs/elish_defconfig` (model on `gts7xlwifi_defconfig` without `Adreno`/`Wifi`/`Dwc3` initially: `NATIVE_UFS=y`, `NATIVE_LEGACY_DISPLAY=y`, `SHENG_PMGR=y`, `BUILD_ARCHIVES=y`, `CRYPTO_BOOTSTRAP="prelinked"`).
  - `dts/elish.dts` (`/include/ "sm8250.dtsi"`, memory span `0x80000000..0x200000000`, `cont_splash_region@9c000000`, `&ufs`, `&ufsphy`).
  - `package/{LegacyDisplayProbe.cpp,HidInputProbe.cpp,KeyStoreProbe.cpp,ShengPlatformPower.cpp}` + `scripts/build-gop-legacy-display.py` (port `NovatekNT36523` -> `ShengHidInput` and `UsbCdcAcm` into `[kernel].archives`).
  - Verify `UniXNU` core patches from `gts7xlwifi/docs/host-patches/unixnu-main/0001..0003` (`devicetree.py` `filesystems` + `cluster-ids`, `payload.py` `STORAGE_DATA_VOLUME`) and `t970-ufs-data-mount.patch` (or keep RAM Data seed initially via `NATIVE_RAM_BLOCK=y` as `pipa` does, then switch to UFS Data partition).
- **Exit Criteria**: `./unixnu build kernel` + `./unixnu build payload` + `./unixnu bootimg` succeeds cleanly; tablet boots to iPadOS 17.7.11 Lock Screen with CPU presentation, live Novatek touch input, and live `UsbCdcAcm` kernel log.

### Step B1.2: `A650GmuPower` + `A650Gmu` + `Adreno650` Kernel/GMU Bring-Up (Modes 1..10)
**Goal**: Bring up CX/GMU clocks, GMU cold start + HFI, GX power, `Adreno650` SMMU/ring/SQE/zap shader, and SPI 300 GPU interrupt, verified stage-by-stage via live USB CDC-ACM log.
- **Files to wire**:
  - Generate `package/GpuFirmwareA650.c` from `/home/misaka/workspace/unixnu-elish-build/firmware-a650/{a650_gmu.bin,a650_sqe.fw,a650_zap.elf}` via `scripts/gen-gpu-firmware-a650.py`.
  - Vendor `drivers/Adreno650/` from `refs/UniXNU-gts7xlwifi/drivers/Adreno650/` (and `kits/{ArmSmmu4K,AdrenoFirmware,AdrenoPM4}` if `ArmSmmu4K` needs the `0x000203ff` fault S2CR patch — check diff against `UniXNU/kits/ArmSmmu4K` `83969cd`).
  - Consume `refs/UniXNU-sm8250-common/kits/Sm8250Platform/{A650Gmu.{c,h},A650GmuPower.{c,h},A650GmuRegions.{c,h}}` directly in `scripts/build-adreno650.py` (produces `build/adreno740/libAdreno740.a` because `build-xnu-4k-baseline.sh` hardcodes that archive path when `CONFIG_XNU_NATIVE_ADRENO=y`).
  - Port `package/GpuProbe.cpp` (adapted from `gts7xlwifi`/`pipa` to use `A650GmuPower.h` + `A650GmuRegions.h` and `elish` reserved zap address `0x8681a000`, identical to `pipa`!).
- **Staged Verification (`pipa-gpu=<mode>` over USB CDC-ACM)**:
  - `pipa-gpu=1..3`: GCC AHB enable, `gpu_cx_gdsc` on, GPU SMMU global space 0 readable (no streams mapped).
  - `pipa-gpu=5..6`: Command DB `0x80860000` parsed (`gfx.lvl`, `mx.lvl`, `cx.lvl`, `SH0`/`MC0`/`ACV`/`CN0`), GMU clocks at 200 MHz.
  - `pipa-gpu=7`: GMU SMMU bank 1 (streams `5`, `0x405`), `A650GmuBuildRegions` + `A650GmuColdStart` (16 blocks + 4 HFI startup acks).
  - `pipa-gpu=8..9`: `A650GmuPowerGx` (`GX_BW_PERF_VOTE` + OOB `GPU_SET`), GPU SMMU bank 0 (streams `0, 1, 0x400, 0x401`), `hw_init` (with `CP_APRIV_CNTL`), `a650_sqe.fw` load, ring 0 `CP_ME_INIT` + `CP_MEM_WRITE` marker `0xA6500C0D` readback.
  - `pipa-gpu=10`: `a650_zap.elf` PAS 13 load into `0x8681a000` + `CP_SET_SECURE_MODE(0)` + SPI 300 fence interrupt.

### Step B1.3: `AdrenoMetal` + `Turnip` + `GopFramebuffer` `dpu-scanout=2` + sRGB/BGRA8
**Goal**: Hardware-accelerated SpringBoard / BackBoardD UI compositing, zero-copy DPU direct scanout (`dpu-scanout=2`), and clean sRGB/BGRA8 output without XR10 striping or GMEM faults.
- **Files to wire**:
  - Enable `pipa-gpu=12` (`NativeAdrenoAccelerator.cpp` linked with `scripts/data/ioaccelerator-base-abi.json` and `__mod_init_func` deferred).
  - Build `AdrenoMetal` (`UniXNU/drivers/AdrenoMetal` `c9ebd2f` + `gts7xlwifi` `adreno-metal-main` host patches: `scanout_xr` if needed, isolated shader cache dir `/Library/Caches/org.unixnu.metal.elish`), Mesa `Turnip` (`patches/mesa/turnip-darwin-bo-retire-safe.patch`), and `adrenoprobed` into `gpu.addon` (plus `owner_trust_cache` via `make-owner-trust-bundle.py`, or embed `gpu.addon` via `T970GpuAddon.S` + `t970-gpu-addon-embedded.patch`).
  - Apply `t970-sandbox-grant-entitlement.patch` so `GpuProbe.cpp` sets both `NativeSandboxGrantProcess` (`backboardd,iconservicesagent,Preferences,CollectionsPoster,MobileNotes`) and `NativeSandboxGrantEntitlement` (`com.apple.security.ts.opengl-or-metal,com.apple.posterkit.provider`).
  - Apply `21H461` sRGB/BGRA8 display policy from `gts7xlwifi/board.toml`: 12 `text_fixups` (verify offsets against the same `21H461` SystemOS cryptex `044-76034-038.dmg`), `artwork-display-gamut = "sRGB"`, `display-scale = 2`, `NativeMetalWithhold = "apple-families"`.
  - Wire `DpuWindow.h` (streams `0x820`/`0x821`, `bootIova = 0x9c000000`) into `ElishUfs` and enable `dpu-scanout=2`, `fb-gpu=1`, `gpu-addon=1`, `wallpaper-freeze=1`.
- **Exit Criteria**: Turnip self-test passes; BackBoardD composites Lock Screen and Home Screen via Metal/Turnip; `native_legacy_formats` shows `BGRA`/`&BGA` without `RGhA`/`b3a8` stripes; `dpu-scanout=2` flips compositor surfaces directly.

### Step B1.4: EPSS DVFS + 4+3+1 Clusters + `elish` Battery
**Goal**: Full 8-core heterogeneous scheduling, load-driven DVFS with thermal protection, and real battery reporting (`IOPMPowerSource`).
- **Files to wire**:
  - `dts/elish.dts`: add `unixnu,cluster-type` (`E`/`P`) and `unixnu,die-cluster-id` (`0` for `cpu0..3`, `1` for `cpu4..6`, `2` for `cpu7`) matching `elish-active.dts`.
  - Apply `sm8250-common` `native-smp-secondary.patch` + `native-smp-type-clusters.patch`, followed by `gts7xlwifi/patches/xnu/t970-three-clusters.patch`.
  - Configure `armcpu-spi-ipi=1`, `armcpu-self-ipi=1`, and probe safe non-secure SPI base for `armcpu-spi-ipi-base` (confirm `elish` TZ/XPU does not mark top SPIs secure as Samsung T970 did for `1008..1015`).
  - Wire `gts7xlwifi/package/CpuFreqProbe.cpp` (`kDomainBase = {0x18591000, 0x18592000, 0x18593000}`, `kDomainCpus = {4, 3, 1}`, TSENS `0x0c263000`/`0x0c265000` thermal throttle) with `cpufreq=4`, `cpufreq-cap=2000`.
  - Implement `ElishBattery` (`IOPMPowerSource`) reading TI `bq27z561_master`/`slave` (`0x55`) over GENI I2C and/or `qcom,qpnp-smb5` over SPMI (plus `ButtonProbe` for PM8150 keys).

---

## 6. Verified Risks & Pitfalls from Cloned Reference Repos

1. **`a650_sqe.fw` Microcode Version (`pipa` README)**:
   - `pipa` found that stock vendor `a650_sqe.fw` was version `0x093` (which Linux `a6xx` rejects; requires `>= 0x095` for security fixes) and used `linux-firmware`'s `qcom/a650_sqe.fw` (`0x112`). Check the extracted `/home/misaka/workspace/unixnu-elish-build/firmware-a650/a650_sqe.fw` version before `pipa-gpu=9`; if `< 0x095` or GMEM/CP faults occur, test upstream `linux-firmware` `a650_sqe.fw`.
2. **`a650_gmu.bin` Declared Region Overlap (`sm8250-common/kits/Sm8250Platform/A650GmuRegions.h`)**:
   - `a650_gmu.bin` declares overlapping region lengths (`0x10004000 + 0x3fe0 = 0x10007fe0` > `0x10007fdc`). `AdrenoFirmwarePlanGmu` rejects overlaps; `elish` MUST call `A650GmuBuildRegions()` from `sm8250-common` rather than feeding raw declarations.
3. **`CP_APRIV_CNTL` Mandatory (`pipa` README & `drivers/Adreno650/NativeAdrenoCpInit.cpp`)**:
   - Without `CP_APRIV_CNTL`, every UCHE read from shaders/textures triggers `UCHE_OOB_ACCESS` and black screens (even when 2D fills succeed). Ensure `NativeAdrenoCpInit` enables `APRIV` as in `gts7xlwifi`/`pipa`.
4. **Turnip Freed-BO Race Under Concurrent Submit (`gts7xlwifi` `patches/mesa/turnip-darwin-bo-retire-safe.patch`)**:
   - Without `t970-bo-safe=1`, freeing a BO while `darwin_queue_submit` dropped `submit_mutex` during semaphore wait caused `CP_HW_ERROR` storms / IB2 faults on SM8250. Carry this Mesa patch into `elish`'s Turnip build.
5. **`XR10` (`b3a8`) Striping & `sRGB` Display Policy (`gts7xlwifi/board.toml`)**:
   - Without the 12 `21H461-srgb-bgra8-1` `text_fixups` and `artwork-display-gamut = "sRGB"`, Core Animation/RenderBox promotes layers to `RGB10A8_2P_XR10` (`b3a8`), causing horizontal x-stripes on non-Apple display pipelines.
6. **Core Animation Blur Bottleneck (`pipa` / `gts7xlwifi` `GpuProbe.cpp`)**:
   - Reporting Apple GPU families caused Core Animation to use an Apple-only blur path (95 ms/frame on App Library vs 2 ms with `NativeMetalWithhold = "apple-families"`). Keep `apple-families` withheld by default.
7. **GMEM Rounded-Corner Artifact (`pipa` README)**:
   - `pipa` observed diagonal / `4x4` block holes on widget platter rounded corners under GMEM autotuning (`pipa-turnip-debug=nocb`), which disappeared under `sysmem,nocb` (at lower FPS: ~38 vs 40-54 fps). Keep `pipa-turnip-debug` tunable via boot-args for A/B triage on `elish`.
8. **`ArmSmmu4K` Fault S2CR (`0x000203ff`) & `pil_gpu_region` Above/Below 4 GiB (`pipa` README)**:
   - SM8250 GPU SMMU free slots read `S2CR = 0x000203ff`; `UniXNU` `ArmSmmu4K` must permit this (verify `UniXNU/kits/ArmSmmu4K` `83969cd` vs `gts7xlwifi/kits/ArmSmmu4K`).
   - TrustZone `PAS 13` zap load uses `pil_gpu_region@8681a000`; `pipa` confirmed TrustZone accepts zap ELF metadata located above 4 GiB when XNU's `owned_memory_size` sits in Bank 2 (`>= 0x100000000`).
9. **UEFI Memory Map & `TZBSP_ERR_FATAL_NOC_ERROR` (`gts7xlwifi/docs/ram-outside-window.md`)**:
   - On SM8250, touching an XPU/QHEE-protected region triggers an immediate TrustZone `TZBSP_ERR_FATAL_NOC_ERROR` warm reset rather than a synchronous data abort. Never let `owned_memory_size`, `t970-dram-extend`, or `memory-outside` overlap any `no-map` `reserved-memory` node (`0x80000000..0x9e300000` carveouts, `0xb0400000`, UEFI heap) or `cont_splash_region`.
   - Also note `pipa` discovered `osfmk/arm64/start.s` has a 14-page L2 bootstrap table pool (enough for ~5.75 GiB, overflows at 7.75 GiB unless patched); `elish` has 6 GB total RAM, so a `<= 4 GiB` contiguous window fits within the default pool, while `> 4 GiB` (`dram-extend` / `memory-outside`) needs `t970-dram-holes` / `MemoryMapLib` hole auditing.
10. **Thermal Reset Under 8-Core Full Clocks (`gts7xlwifi/package/CpuFreqProbe.cpp`)**:
    - Running all 8 SM8250 cores at top non-turbo EPSS clocks caused `84-86 C` thermal reset within 60 s on `gts7xlwifi`. Include `CpuFreqProbe.cpp`'s TSENS (`0x0c263000`/`0x0c265000`) step-down (`kWarmC=72`, `kHotC=80`) from day one of multi-core / EPSS testing.
11. **GIC Secure SPI Range & DarwinBoot Command-Line Limit (`gts7xlwifi/board.toml`)**:
    - `gts7xlwifi` hit silent secondary-core stalls because Samsung TZ marked SPIs `1008..1015` Group 0 secure; `armcpu-spi-ipi-base=544` solved it. Keep `armcpu-spi-ipi-base` configurable for `elish`.
    - DarwinBoot caps kernel `args` at ~1000-1023 bytes; keep default `GpuProbe` flags (`670 MHz`, `apple-families` withhold) in code rather than spending command-line bytes.
12. **`elish` Battery Hardware Divergence**:
    - `elish-active.dts` marks `qpnp,fg` `status = "disabled"` and uses dual TI `bq27z561` I2C fuel gauges + `qcom,qpnp-smb5`. Do not blindly compile `pipa/package/NativeBattery.cpp` or `gts7xlwifi/package/T970Battery.cpp` (`MAX77705`).

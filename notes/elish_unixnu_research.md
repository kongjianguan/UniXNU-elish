# Xiaomi Pad 5 Pro (`elish`) UniXNU iPadOS 17.7.11 Ecosystem Research Notes

Updated: 2026-11-27

## Hardware Profile (`elish`, serial `551038f4`)
- SoC: Qualcomm SM8250-AC (Snapdragon 870), 8 cores (4 Silver + 3 Gold + 1 Prime)
- GPU: Adreno 650 (A650v3)
- Panel: CSOT Dual-DSI `1600x2560`, GOP framebuffer `0x9C000000`
- Touch: Novatek NT36523 over GENI SPI (`novatek_nt36523_k81a_fw01.bin`, SHA-256 `33d2e0a9...`)
- Wi-Fi / BT: Qualcomm QCA6390 (`qca6390-pmu`, PCIe Wi-Fi + UART Bluetooth per Linux `sm8250-xiaomi-elish-common.dtsi`)
- PMIC: PM8150 / PM8150B / PM8150L / PM8008
- Donor OS: iPadOS 17.7.11 (`21H461` / `iPad7,1`), XNU `10063.141.1`

## Phase 1 Verified Baseline (2026-11-27)
- Image: `normal-96f8dcbc6ceb3ccb.img` (SHA-256 `d53e67eb5d6a49844cfd89ae8093704ab00e9ea350d7745020ed6407532a683c`, RAM-only, 0 partition writes).
- Live interactive UI verified on physical panel: Lock Screen -> swipe unlock -> Home Screen -> Safari -> tap (`validation=586, accepted=586, copied=585, retired=586, rejected=0`, peak 3s FPS `17.33 fps` CPU-only, `seq=2630`, `hid_rep=1315` 1:1 zero drops).
- Key fixes that unlocked Phase 1: `offline-legacy-unit-scale=2` (Apple Logo), `umi`-parity 5-job isolation in `kern_exec.c` (`watchdogd`, `identityservicesd`, `locationd`, `CommCenter`, `bluetoothd`, keeping `chronod` enabled) + `-apfs_shared_datavolume` (unblocked `SpringBoard -> chronod -> ActivityKit`), removing `touch-split=1` (eliminated `AppleUserHIDEventDriver` DriverKit stall so kernel `IOHIDEventDriver` attached).

## High-Value Upstream & Sibling SM8250 Repositories
1. **`rui12366B/UniXNU-gts7xlwifi`** (Samsung Galaxy Tab S7+ / SM-T970, **SM8250 + Adreno 650 + QCA6390 + iPadOS 17.7.11**):
   - GPU: `drivers/Adreno650` + `AdrenoMetal` (`metal2vulkan` -> Mesa Turnip) + DPU direct scanout + sRGB/BGRA8 policy (`artwork-display-gamut = sRGB`) + `t970-sandbox-grant-entitlement.patch` (`NativeSandboxGrantProcess` for app GPU access).
   - CPU/RAM: 4+3+1 clusters (`t970-three-clusters.patch`), EPSS DVFS (`cpufreq=4`, `CpuFreqProbe.cpp`), ~6.7 GiB RAM (`t970-dram-extend`, `t970-memory-outside.patch`).
   - Wi-Fi (QCA6390): Linux `ath11k` port (`T970Ath11k.c`, `ath11k-compat/`, `MhiBoot`, `T970WifiNet.cpp`, `T970WifiStack.cpp`) + `wpa_supplicant` -> WPA2, signal bars, Safari web browsing (`no-lc=1`).
   - Bluetooth (QCA6390): `T970Bluetooth.cpp` (3 Mbaud UART + replacement `BlueTool` + patched `bluetoothd`), plus upstream `UniXNU/QcaBluetooth` (`btqca.c` over GENI UART -> `UART.SK`).
   - Audio: ADSP loader (`QcomGlink`/`Smem`/`Smp2p`/`Qmp`/`Mdt`) + APR -> AFE/ADM/ASM + PRI TDM + CoreAudio HAL (`T970Audio.cpp`, `hal/`).
   - USB: `drivers/QcomDwc3` (`t970-usb=5`) -> Mac `usbmuxd`/`lockdownd`/Finder recognize device as iPad.
   - Battery/Shutdown: `IOPMPowerSource` (`T970Battery.cpp`) + PSCI failsafe shutdown.
2. **`xVanTuring/UniXNU-pipa`** (Xiaomi Pad 6, **SM8250-AC + Adreno 650v3 + Novatek SPI Touch**):
   - Adreno 650v3 + AdrenoMetal (~7.5 ms GPU frame time, ~35 fps App Library), 5.75 GiB contiguous RAM, power/volume wake keys.
3. **`FFT-infra/UniXNU-sm8250-common`**:
   - Reusable `kits/Sm8250Platform/`: `A650Gmu.{c,h}`, `A650GmuRegions.{c,h}`, `A650GmuPower.{c,h}` (Linux 6.6 `a6xx_gmu.c` based, host-tested).
4. **Local Upstream `UniXNU` Already Present**:
   - `drivers/AdrenoMetal` (50 files locally in `.scratch/elish-display/remote-src/UniXNU/drivers/AdrenoMetal/`)
   - `drivers/GopFramebuffer` (`dpu-scanout=2`, `vsync=<Hz>`, `fb-gpu=1`)
   - `scripts/dual_sys/partition.py` (non-destructive F2FS `userdata` shrink -> `unixnu` partition in TWRP).

## App / Rhythm Game Sideloading Notes
- Official App Store / Apple ID / FairPlay do not work on UniXNU.
- Path to install and play rhythm games: decrypted `.ipa` + custom XNU trustcache/codesign policy (or `QcomDwc3` `usbmuxd` dev-signed sideload) + persistent Data volume + `NativeSandboxGrantProcess` GPU sandbox entitlement + ADSP/USB-C low-latency audio + 10-finger NT36523 touch tuning.

# Xiaomi Pad 5 Pro (`elish`) Adreno 650 GPU Stage v7 Readiness Spec

Generated: 2026-11-27
Device: Xiaomi Pad 5 Pro Wi-Fi (`elish`, SM8250-AC / Snapdragon 870, serial `551038f4`)

## 1. Extracted Proprietary GPU Firmware (from own ROM `elish_XiaomiPad5Pro_ColorOS15.0.0.801_mytiantian.zip` -> `vendor_a` EROFS)

Stored on `Laptop-Misaka` under `/home/misaka/workspace/unixnu-elish-build/firmware-a650/`:

| File | Size (bytes) | SHA-256 |
| :--- | ---: | :--- |
| `a650_sqe.fw` | 31632 | `b4c27420fd6a5c6b511b254cc0fad8cdd40eea38ceb3418f895a1084f4460487` |
| `a650_gmu.bin` | 41548 | `df79fa8482fcc7587bb239b9c9e2b24bce4729893b990fe3f82b30da8175b01c` |
| `a650_zap.elf` | 13964 | `8bc1fa86614f51fc6b58b01ab8317b538f7d031508d35cbf64e28c054af4cc6a` |
| `a650_zap.mdt` | 6860 | `95892a00b4b85c861ae8533f77b9299949c2a9f2642c0739b681e338db2edafb` |
| `a650_zap.b00` | 148 | `ec9b9d5a67456384809624b14a00d15d36297e5f2e75728504cd872bc95e0947` |
| `a650_zap.b01` | 6712 | `066dae326d97fffc2b9c057961fe890bec98bd544a68ec7be2291b67c1289d9e` |
| `a650_zap.b02` | 1676 | `a415e5452fa8f597670a6e51010e97bfabca7d20fbce8044caed64d9d5873113` |

Bonus findings from `SYT_elish_OS2.0.211.0_15_601c1.zip` (`firmware-update/modem.img`, FAT filesystem):
- ADSP audio firmware present: `::/image/adsp.mdt`, `adsp.b00..b18`, `adspr.jsn`, `adspua.jsn`
- QCA6390 Wi-Fi firmware present: `::/image/qca6390/amss20.bin`, `Data.msc`

## 2. Verified `elish-active.dts` Hardware Register & IRQ Map

Source: `/home/misaka/workspace/unixnu-elish-build/elish-active.dts` (1,560,097 bytes)

### GPU Core (`qcom,kgsl-3d0@3d00000`)
- `qcom,chipid`: `0x06050002` (**Adreno 650v3**, identical chip ID to Xiaomi Pad 6 `pipa`)
- `reg`:
  - `kgsl_3d0_reg_memory`: `0x03d00000`, size `0x40000`
  - `cx_dbgc`: `0x03d61000`, size `0x800`
  - `rscc`: `0x03de0000`, size `0x10000`
  - `isense_cntl`: `0x03d8b000`, size `0x2000`
  - `qdss_gfx`: `0x06900000`, size `0x80000`
- `interrupts`: SPI `0x12c` (`300`, level-high) — `kgsl_3d0_irq`
- Geometry / UBWC parameters:
  - `qcom,highest-bank-bit = <0x10>` (16)
  - `qcom,min-access-length = <0x20>` (32)
  - `qcom,ubwc-mode = <0x04>`

### GMU (`qcom,gmu@3d6a000`)
- `reg`:
  - `kgsl_gmu_reg`: `0x03d6a000`, size `0x30000`
  - `kgsl_gmu_pdc_cfg`: `0x0b290000`, size `0x10000`
  - `kgsl_gmu_pdc_seq`: `0x0b490000`, size `0x10000`
- `interrupts`:
  - `kgsl_hfi_irq`: SPI `0x130` (`304`, level-high)
  - `kgsl_gmu_irq`: SPI `0x131` (`305`, level-high)
- SMMU Context Banks:
  - `gfx3d_user`: `iommus = <0x182 0x00 0x401>`, `qcom,gpu-offset = <0xa8000>`
  - `gfx3d_secure`: `iommus = <0x182 0x02 0x400>`
  - `gmu_user`: `iommus = <0x182 0x04 0x400>`
  - `gmu_kernel`: `iommus = <0x182 0x05 0x400>`
- AOP mailbox: `mboxes = <0x02 0x00>` (`mbox-names = "aop"`)

### Bonus Future-Stage Hardware Confirmations from `elish-active.dts`
- **Wi-Fi / BT (`qcom,cnss-qca6390@b0000000`)**:
  - `wlan-en-gpio = <0x65 0x14 0x00>` (TLMM GPIO 20)
  - `qcom,bt-en-gpio = <0x65 0x15 0x00>` (TLMM GPIO 21)
  - `qcom,sw-ctrl-gpio = <0x65 0x7c 0x00>` (TLMM GPIO 124)
  - `qcom,wlan-rc-num = <0x00>` (PCIe RC 0)
- **Speaker Amps**: Cirrus Logic **`CS35L41`** (`cs35l41_int_speaker` GPIO 113, `cs35l41_int_speaker_rcv` GPIO 112) — same amplifier family as `gts7xlwifi`!

## 3. Direct Parity with `sm8250-common`, `UniXNU-gts7xlwifi`, and `UniXNU-pipa`

- **Exact Register Match**: `elish`'s `0x03d00000` (GPU), `0x03d6a000` (GMU), `0x0b290000` (PDC cfg), `0x0b490000` (PDC seq), `0x03de0000` (RSCC), and SPIs `300/304/305` are standard SM8250 (kona) addresses matching `FFT-infra/UniXNU-sm8250-common` (`kits/Sm8250Platform/A650Gmu*` + `A650GmuPower*`) and `rui12366B/UniXNU-gts7xlwifi` (`drivers/Adreno650`).
- **Stage v7 Integration Sequence**:
  1. Generate `GpuFirmwareA650.c` from `/home/misaka/workspace/unixnu-elish-build/firmware-a650/{a650_sqe.fw,a650_gmu.bin}`.
  2. Integrate `A650GmuPower` + `A650Gmu` (from `sm8250-common`) and `drivers/Adreno650` (from `gts7xlwifi` / `pipa`), testing step-by-step via live USB CDC-ACM log (`A650GpuCommandDbParse` -> `A650GpuBringup` -> `A650GmuClocksEnable` -> GMU cold start + HFI -> first ringbuffer submit).
  3. Enable `AdrenoMetal` (`metal2vulkan` -> Mesa Turnip) + sRGB/BGRA8 display policy + `GopFramebuffer` DPU direct scanout (`dpu-scanout=2`).

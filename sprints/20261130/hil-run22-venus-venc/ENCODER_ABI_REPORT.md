# SM8250 Venus IRIS2 Hardware Video Encoder & iPadOS 17.7.11 (`21H461`) `AppleAVE2` Bridge — ABI & Offline Verification Report (Run 22)

> **Verification Scope**: Strictly offline architecture, implementation, Clang 24 kernel compilation, full deterministic XNU `MH_NOUNDEFS` kernel link, and ASan/UBSan/LSan adversarial host verification. No live hardware (`551038f4`) was flashed or probed in this run; live silicon validation (`elish-venus-enc-probe=1` and `elish-ave=1`) awaits the next HIL cycle.

---

## 1. Ground-Truth Baseline & Isolation

- **Live-Silicon Verified Baseline**: Run 15e `drivers/ElishVenus/` (`VIDEO.VPU.1.0-00099-PROD-1`, SMMU `CB=7/8`, 3-cycle bit-exact H.264 + HEVC hardware decode PASS, 144/144 frames `match=1`, clean teardown `idle=1 PAS=1 GIC=1 SMMU=1 power=1`).
- **Linux HFI 6xx Reference**: Linux v6.12 `drivers/media/platform/qcom/venus/hfi_plat_bufs_v6.c`, `hfi_cmds.{c,h}`, `hfi_msgs.{c,h}`, `hfi_helper.h`, and `helpers.c`.
- **iPadOS 17.7.11 (`21H461`) Reference**: `AppleAVE2` (`v760.31.1`, `AppleAVE2Driver` / `AppleAVE2UserClient`, extracted from `21H461` `AppleAVE2.macho` and userspace `H264H9` / `H9` encoders).
- **Protected-Tree Immutability Proof**: `logs/protected-scoped-before.txt` and `logs/protected-scoped-after.txt` (`1,775,606` bytes each, covering `wt-b2-persist`, `UniXNU`, `sprint-venus-v3-rebase`, Run 15e recipes/kernels, Run 11i kernel, and Run 6/15e provider archives) are **byte-identical** (`SHA-256: adca39c62eb36941e3194c0dd682728f7e2a6197ba39332c2a0c2dd6e8930d5b`).

---

## 2. SM8250 HFI 6xx IRIS2 Encoder Buffer Sizing (`ElishVenusEncBuffers.h`)

All buffer calculations use overflow-checked 64-bit arithmetic (`UINT32_MAX` sentinel rejection on overflow, odd dimensions, zero dimensions, or geometry beyond `4096x2304`) with 256-byte DMA alignment and 4096-byte page alignment.

### 2.1 Formula Provenance vs Linux v6.12 `hfi_plat_bufs_v6.c`

| Buffer / Parameter | HFI Workspace Type | Formula & Alignment Summary |
| --- | --- | --- |
| `input` (NV12 linear) | Port `1` (`HFI_BUFFER_INPUT`) | `stride = ALIGN(w, 128)`, `yRows = ALIGN(h, 32)`, `uvRows = ALIGN(h/2, 16)`, `ALIGN(stride * yRows + stride * uvRows + 4096 + 8192, 4096)` |
| `output` (Annex-B bitstream) | Port `2` (`HFI_BUFFER_OUTPUT`) | `mbs = ALIGN(w, 32) * ALIGN(h, 32) / 256`; base `3*w*h` scaled (`<<1` if `< 720p`, `>>2` if `<= 4K`, `>>3` above), `x2` if `rateControlOff`, `x5/4`, `ALIGN(..., 4096)` |
| `persist` | Type `4` (`INTERNAL_PERSIST`) | Fixed `204,800` bytes (`kPersist`) |
| `persist1` | Type `5` (`INTERNAL_PERSIST_1`) | `0` bytes (omitted from `SET_BUFFERS` / `RELEASE_BUFFERS`) |
| `scratch` (BIN/SAO) | Type `6` (`INTERNAL_SCRATCH`) | `workMode == 2`: `buffers = 3`, `bitbin = output * 17 / 10`; `workMode == 1`: `buffers = 1`, `bitbin = ALIGN(w, lcu) * ALIGN(h, lcu) * 3`; split across `kNumVppPipes = 4` + SAO bin + `512` |
| `scratch1` (COMV / NON_COMV / LINE) | Type `7` (`INTERNAL_SCRATCH_1`) | Full 29-term HFI 6xx IRIS2 line/ctrl/FE/recon/colMV/colRC/frameRC/LCU/SDE/VPSS/SE-stats/override/IR/slice-info summation (`lcu = 16` for H.264, `lcu = 32` for HEVC, `kNumRef = 1`, `kNumVppPipes = 4`) |
| `scratch2` (DPB recon UBWC) | Type `8` (`INTERNAL_SCRATCH_2`) | `(((ALIGN(h, 32) + ALIGN(h/2, 32)) * ALIGN(w, 128)) + 2 * ALIGN(ALIGN(ceil(w/32), 64) * ALIGN(ceil(h/8), 16), 4096)) * (kNumRef + 3) + 4096` |

- `encoderBufferRequirements()` matches Linux `hfi_plat_bufs_v6.c` worst-case defaults (`rateControlOff = true`, `workMode = 2`).
- `encoderSessionBufferRequirements()` applies active VBR-CFR session sizing (`rateControlOff = false`, `workMode = encoderWorkMode(w, h)`, where `workMode = 1` for `<= 3,600` MBs (`<= 720p`) and `2` above `720p`).

### 2.2 Exact Verified Byte Table Across Benchmark Resolutions

All values below are verified byte-for-byte in `tests/elish_venus_encoder_test.cpp` (`PASS Linux v6.12 buffer reference: 2 codecs x 5 resolutions x 10 fields`):

| Codec | Resolution | NV12 Stride | Input (B) | Default Output (`rcOff=1`) | Default Scratch (`wm=2`) | Session Output (`rcOff=0`) | Session Scratch (`wm`) | Scratch1 (B) | Scratch2 (B) | Persist (B) | Guarded 4+4+WS Session Arena | Fits 32 MiB Arena |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| H.264 | `320x192` | `384` | `122,880` | `921,600` | `9,465,344` | `462,848` | `390,656` (`wm=1`) | `1,378,784` | `479,232` | `204,800` | `4,841,536` (`4.62 MiB`) | Yes |
| H.264 | `640x360` | `640` | `380,928` | `3,457,024` | `35,466,752` | `1,728,512` | `1,481,216` (`wm=1`) | `2,979,536` | `1,511,424` | `204,800` | `14,659,648` (`13.98 MiB`) | Yes |
| H.264 | `1280x720` | `1,280` | `1,425,408` | `1,728,512` | `18,380,288` | `864,256` | `5,778,944` (`wm=1`) | `9,186,720` | `5,804,032` | `204,800` | `30,175,296` (`28.78 MiB`) | Yes |
| H.264 | `1920x1080` | `1,920` | `3,145,728` | `3,891,200` | `41,325,056` | `1,945,600` | `21,479,936` (`wm=2`) | `19,661,952` | `12,636,160` | `204,800` | `74,395,712` (`70.95 MiB`) | Rejects cleanly before DMA |
| H.264 | `3840x2160` | `3,840` | `12,546,048` | `15,552,512` | `165,009,920` | `7,778,304` | `85,712,384` (`wm=2`) | `19,066,784` | `50,434,048` | `204,800` | `236,761,152` (`225.79 MiB`) | Rejects cleanly before DMA |
| HEVC | `320x192` | `384` | `122,880` | `921,600` | `9,465,344` | `462,848` | `390,656` (`wm=1`) | `966,568` | `479,232` | `204,800` | `4,431,936` (`4.23 MiB`) | Yes |
| HEVC | `640x360` | `640` | `380,928` | `3,457,024` | `35,466,752` | `1,728,512` | `1,542,656` (`wm=1`) | `1,434,592` | `1,511,424` | `204,800` | `13,176,896` (`12.57 MiB`) | Yes |
| HEVC | `1280x720` | `1,280` | `1,425,408` | `1,728,512` | `18,380,288` | `864,256` | `5,901,824` (`wm=1`) | `3,113,680` | `5,804,032` | `204,800` | `24,227,904` (`23.11 MiB`) | Yes |
| HEVC | `1920x1080` | `1,920` | `3,145,728` | `3,891,200` | `41,325,056` | `1,945,600` | `21,479,936` (`wm=2`) | `5,824,528` | `12,636,160` | `204,800` | `60,559,424` (`57.75 MiB`) | Rejects cleanly before DMA |
| HEVC | `3840x2160` | `3,840` | `12,546,048` | `15,552,512` | `165,009,920` | `7,778,304` | `85,712,384` (`wm=2`) | `6,139,264` | `50,434,048` | `204,800` | `223,830,080` (`213.46 MiB`) | Rejects cleanly before DMA |

> **Arena Cap Note**: `ElishVenusEncoder::open()` strictly enforces `end <= arena_.size && end <= kAvcArenaBytes` (`32 MiB`) and verifies IOVA alignment (`4096`-byte aligned, `iova + size <= 0xe0000000`) **before** touching DMA memory or sending any HFI command. Every allocated input slot (4), output slot (4), and internal workspace (`persist`, `scratch`, `scratch1`, `scratch2`) is bracketed by 64-byte `0xa5` DMA guard zones verified on every enqueue, completion, and teardown.

---

## 3. HFI 6xx Encoder Wire Protocol & State Machine (`ElishVenusEncoder.{h,cpp}`)

### 3.1 Session Init & Property Sequence

1. `HFI_CMD_SYS_SESSION_INIT` (`0x10007`, 5 words): `session_type = 1` (`HFI_SESSION_TYPE_ENC`), `codec = 0x2` (H.264) or `0x10` (HEVC), monotonic session token starting above `0x80000000`.
2. On `SESSION_INIT_DONE` (`0x20006`), `configure()` emits `HFI_CMD_SESSION_SET_PROPERTY` (`0x11001`) in exact IRIS2 order:
   - `FRAME_SIZE` (`0x1001`): port `1` (input `w, h`) and port `2` (output `w, h`)
   - `UNCOMPRESSED_FORMAT_SELECT` (`0x1003`): port `1`, `NV12` (`2`)
   - `UNCOMPRESSED_PLANE_ACTUAL_CONSTRAINTS_INFO` (`0x201002`): port `1`, 2 planes (`Y`: strideAlign `128`, maxStride `8192`, scanlineAlign `32`, maxBuf `256`; `UV`: strideAlign `128`, maxStride `8192`, scanlineAlign `16`, maxBuf `256`)
   - `FRAME_RATE` (`0x2001`): port `1`, `fps << 16` (Q16.16)
   - `PROFILE_LEVEL_CURRENT` (`0x1005`): H.264 High (`4`) / L4.0 (`0x800`); HEVC Main (`1`) / L4.0 (`0x20`)
   - `TARGET_BITRATE` (`0x2006001`): `{bitrate, 0}`
   - `BITRATE_MODE` (`0x2005004`): `VBR_CFR` (`0x1000003`)
   - `INTRA_PERIOD` (`0x2006003`): `{gop - 1, 0}`, `MAX_B_FRAMES` (`0x2005020`): `{0}`, `IDR_PERIOD` (`0x2006002`): `{1}`
   - `ENTROPY_CONTROL` (`0x2005002`, H.264 only): CABAC (`2`), model `1`
   - `NAL_STREAM_FORMAT_SELECT` (`0x100b`): Annex-B start codes (`1`)
   - `SEQ_HEADER_MODE` (`0x2006008`): inline sequence header (`1`)
   - `WORK_MODE` (`0x1015`): `encoderWorkMode(w, h)` (`1` for `<= 720p`, `2` above)
   - `WORK_ROUTE` (`0x1017`): `4` VPP pipes; `CORES` (`0x2002`): `1`
   - `BUFFER_COUNT_ACTUAL` (`0x201001`): 4 input slots, 4 output slots
   - `BUFFER_SIZE_ACTUAL` (`0x20100c`): `input_[0].span.size`, `output_[0].span.size`
3. Workspace binding via `HFI_CMD_SESSION_SET_BUFFERS` (`0x11002`, 9 words) for non-zero workspaces (`4, 6, 7, 8`), followed by `LOAD_RESOURCES` (`0x211001`) -> `START` (`0x211002`) -> pre-queueing 4 `FTB` (`0x211005`) slots with unique monotonic tags.

### 3.2 Data Path, Teardown, and Fault Containment

- **State Machine**: `closed -> initializing -> loading -> starting -> running -> draining -> drained -> flushing -> flushed -> stopping -> releasing -> unbinding -> ending -> closed`, plus `aborting` and `quarantined`.
- **Packet Wire Hardening**:
  - `EBD` (`0x221007`): requires `count >= 9`, zero firmware error, exact input-slot tag + IOVA echo match, zero `extradata` word, bounded `offset/filledLen`, intact `0xa5` guard bytes.
  - `FBD` (`0x221008`): requires `count >= 18`, zero firmware error, exact output-slot tag + IOVA echo match, zero `extradata` word, bounded `offset/capacity/bytes`, rejection of `DATA_CORRUPT` (`0x8`) / `DROP_FRAME` (`0x20000000`), strict FIFO PTS validation against submitted frame queue (with `kEncCodecConfig` `0x80` handled cleanly), and intact guard bytes.
  - `RELEASE_BUFFERS_DONE` (`0x22100c`): sequentially unbinds each non-zero workspace (`4, 6, 7, 8`) and validates completion before `SESSION_END` (`0x10008`).
- **Timeouts & Quarantine**: `kControlUs = 1,000,000 us`, `kFrameTimeoutUs = 3,000,000 us`. Any protocol mismatch, firmware error, or timeout issues `SESSION_ABORT` (`0x210001`); DMA guard corruption or abort timeout permanently transitions the instance into `EncState::quarantined` so corrupted DMA memory is never silently reused.

---

## 4. Deterministic NV12 Probe, Annex-B Validator & Hardware Loopback (`ElishVenusEncProbe.{h,cpp}` + `ElishVenusPlatform.cpp`)

- **Boot-Arg Gate**: `elish-venus-enc-probe=1` (mutually exclusive with `elish-d5500=1`, `elish-venus-probe=1..3`, and `elish-ave=1`).
- **Deterministic Pattern Generator**: 16 animated NV12 frames (`320x192`, `stride=384`, `yRows=192`, `uvRows=96`, `110,592 B/frame`, total `1,769,472 B`, golden XOR `CRC32 = 0f3490ac`).
- **Annex-B Structural Validator (`validateEncodedAccessUnit`)**:
  - Bounded strictly to `filledLength <= allocLength`; parses 3-byte and 4-byte start codes; checks forbidden-zero bit, valid H.264 NAL types (`1, 5..12`) and HEVC 2-byte NAL header (`layer == 0`, `temporalPlusOne != 0`, types `0, 1, 19, 20, 32..40`), keyframe sequence-header pairing, monotonic PTS, and CRC32 computation.
- **Integer-Only Loopback Metric Engine (`-mgeneral-regs-only`)**:
  - Zero floating-point / NEON instructions (zero `DIT`, kernel-safe).
  - Computes per-plane `SAD`, `MSE (milli)`, and fixed-point Q24 `integerLog2Q24` `PSNR (centi-dB)`.
  - Pass gate: `PSNR >= 28.00 dB` (exact rational MSE ceiling `255^2 / 10^(28/10) = 103057679839783 / 1000000000000`) AND average per-sample `SAD <= 12` on both Y and UV planes.
- **Hardware Loopback Integration (`ElishVenusPlatform.cpp`)**:
  - Encodes 16 animated NV12 frames at `320x192` via `ElishVenusEncoder` (H.264 and HEVC), validates each Annex-B AU, feeds the resulting bitstream straight back into the live-verified Run 15e `ElishVenusSession` hardware decoder, and verifies all 16 decoded NV12 frames against the regenerated reference pattern via `compareNv12Loopback()`.

---

## 5. iPadOS 17.7.11 (`21H461`) `AppleAVE2` Bridge (`ElishAveAbi.h`, `ElishAveService.{h,cpp}`)

### 5.1 Verified `21H461` `AppleAVE2` (`760.31.1`) Contract

- **Module / Classes**: `AppleAVE2`, `AppleAVE2Driver` (provider class `AppleARMIODevice`, `IONameMatch = "ave2"`), `AppleAVE2UserClient`.
- **Publication Gate**: `elish-ave=1` (sole C entry `ElishAveService()`, atomic single-publish guard, mutually exclusive with `elish-d5500=1`, `elish-venus-probe=1..3`, and `elish-venus-enc-probe=1`).
- **Exact 16-Entry `externalMethod` Shape Table (`kMethodShapes`)**:

| Selector | Name | Scalar In | Struct In (Bytes) | Scalar Out | Struct Out (Bytes) | Input Descriptor Allowed |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| `0` | `open` | `0` | `0x408` | `0` | `0x08` | Yes |
| `1` | `close` | `0` | `0x018` | `0` | `0x04` | No |
| `2` | `setCallback` | `0` | `0x028` | `0` | `0x04` | No |
| `3` | `prepare` | `0` | `0x416a8` | `0` | `0x04` | Yes |
| `4` | `start` | `0` | `0x416a8` | `0` | `0x04` | Yes |
| `5` | `stop` | `0` | `0x018` | `0` | `0x04` | No |
| `6` | `process` | `0` | `0x018` | `0` | `0x04` | No |
| `7` | `complete` | `0` | `0x020` | `0` | `0x04` | No |
| `8` | `reset` | `0` | `0x018` | `0` | `0x04` | No |
| `9..15` | (reserved) | `0` | `0` | `0` | `0` | No |

- **Verified `OpenInput` / `OpenOutput` Offsets** (from `21H461` `H264H9` and `H9` userspace encoders):
  - `OpenInput`: `0x00..0x0f` opaque prefix, `0x10` `codec` (`0 = H.264`, `1 = HEVC`), `0x14` `surfaceId`, `0x18..0x33f` `deviceWrapper` (`0x328` bytes), `0x340..0x407` opaque tail (`0xc8` bytes).
  - `OpenOutput`: `0x00` `deviceId`, `0x04` `contextValue`.
- **Fail-Closed Safety Boundary**:
  - `AppleAVE2Driver::newUserClient()` currently returns `kIOReturnNotPermitted` until the `21H461` entitlement / `FIG` client-type check is proven.
  - `AppleAVE2UserClient::externalMethod()` enforces exact selector bounds, caller task ownership (`owner_ == current_task()`), exact `MethodShape` + descriptor rules, and returns `kIOReturnUnsupported` before interpreting the unverified `0x416a8` `prepare`/`start` payload — preventing any guessed struct layout from reaching the hardware encoder backend.
- **NV12 `IOSurface` Validation & Zero-Copy Boundary (`validateNv12Surface` / `zeroCopyLayout`)**:
  - Accepts `420v` (`0x34323076`) and `420f` (`0x34323066`), `planeCount == 2`, even dimensions up to `4096x2304`, `descriptorBytes <= 64 MiB`, overflow-checked non-overlapping plane bounds.
  - Qualifies for zero-copy Venus DMA only when `planes[0]` starts at offset `0` with `stride = ALIGN(w, 128)`, `yRows = ALIGN(h, 32)` and `planes[1]` starts at `stride * yRows` with `stride = ALIGN(w, 128)`, `uvRows = ALIGN(h/2, 16)`; all other valid NV12 surfaces cleanly fall back to the backend's bounce-copy path.

---

## 6. Offline Build, Full Kernel Link & Adversarial Sanitizer Verification

### 6.1 Clang 24 Kernel Build & Deterministic Full XNU Link (WSL)

- **Compiler**: `/opt/unixnu-linux/llvm/bin/clang-24` (`--target=arm64-apple-ios17.0 -mkernel -fapple-kext -O2 -Werror -mgeneral-regs-only -fsanitize=signed-integer-overflow`).
- **11 ARM64 Mach-O Objects** (`logs/clang24-build.log`, `logs/objects.json`):
  - `ElishVenusPlatform.o`, `ElishVenusProto.o`, `ElishVenusDma.o`, `ElishVenusFirmware.o`, `ElishVenusPower.o`, `ElishVenusSession.o`, `ElishVenusEncoder.o`, `ElishVenusEncProbe.o`, `ElishD5500Service.o`, `ElishD5500UserClient.o`, `ElishAveService.o`.
  - **Result**: **0 errors, 0 warnings, 0 ARM64 `DIT` instructions** (`dit_failures: []`).
- **Archive**: `libElishVenus.a` (`SHA-256: 3e94522b186d1d9f2a3d0d39e0a3c5b2649c6cb7bbf7f3902c62964ad8251545`).
- **Symbol Resolution (`logs/symbol-resolution.tsv`, `logs/objects.json`)**:
  - `duplicate_strong_symbols: 0`, `provider_duplicate_strong_symbols: 0`, `undefined_15: 0`, `undefined_11i: 0`, `provider_context_undefined_15: 0`, `provider_context_undefined_11i: 0`.
- **Full XNU Kernel Link (`logs/full-kernel-link.log`, `logs/full-kernel-prelink.log`)**:
  - Note on standalone `-bundle_loader`: static `kernel.macho` does not export dynamic Mach-O bundle-loader symbols (`ld64.lld-20 -bundle -bundle_loader kernel.macho` returns `1`, logged transparently in `logs/bundle-link.log` and `logs/objects.json`).
  - Therefore, full authoritative XNU kernel linking (`-force_load libElishVenus.a -Z -fatal_warnings`) + prelinking was executed end-to-end:
    - Raw unstripped kernel (`mach.development.bcm2837.unstripped.noctf`): `MH_MAGIC_64 ARM64 EXECUTE NOUNDEFS PIE`, `raw_undefined_symbols = 0`, `raw_dit = false`, `SHA-256: 4fbe2bdcb61ac72d678ac206aad8b2396b7e5a034de3db928c6cd372aee95bf5`.
    - Prelinked final kernel (`kernel.macho`): `MH_MAGIC_64 ARM64 EXECUTE NOUNDEFS PIE`, `undefined_symbols = 0`, `dit = false`, `SHA-256: 2ec0c3d6500fa0bae902ae279f68f611c80ad18070758c0958d29cc740bad989`.
- **Deterministic Rebuild Check**: `logs/rebuild-hashes-before.txt` vs `logs/rebuild-hashes-after.txt` are **100% byte-identical** across all 11 `.o` objects, `libElishVenus.a`, Run 6 overlay archives, raw kernel, and final `kernel.macho`.

### 6.2 Patch Integrity Verification (`logs/patch-verification.log`)

- `venus-hw-encoder-v1.patch` (`148,367` bytes, `SHA-256: e5a57a809719b7cb7e49b63f71d4a6bf1e5b9ca6bfdcdd1d7f3400bd36a2d2ca`) covers 12 files cleanly on top of Run 15e `drivers/ElishVenus/`:
  - `git apply --check --whitespace=error`: PASS
  - `git apply` + `diff -qr` against production source tree: PASS
  - `git apply --reverse --check`: PASS

### 6.3 Full ASan + UBSan + LSan Adversarial & Regression Results

- **Linux WSL Full Suite (`logs/host-asan-ubsan.log`)** — ASan + UBSan + LeakSanitizer:
  - Deterministic NV12 generator: `16` frames (`1,769,472` bytes, `CRC32=0f3490ac`) — PASS.
  - Linux v6.12 buffer reference (`2 codecs x 5 resolutions x 10 fields`), VBR-CFR session sizing, `workMode=1` (`<= 720p`), geometry overflow rejection, and 32 MiB guarded arena boundary — PASS.
  - `AppleAVE2` ABI shapes, selectors, caller authorization, NV12 surface validation, and zero-copy boundary — PASS.
  - Real `ffmpeg` `libx264` & `libx265` Annex-B structural validation (`16 AUs, 35 NAL units, 1 keyframe, 15 inter frames` each) — PASS.
  - `compareNv12Loopback`:
    - AVC: `16/16` PASS (`SAD Y=2,677,581 UV=1,185,461`, min PSNR `Y=33.76 dB`, `UV=35.31 dB`).
    - HEVC: `16/16` PASS (`SAD Y=1,525,519 UV=807,206`, min PSNR `Y=39.48 dB`, `UV=38.43 dB`).
  - Annex-B adversarial corpus: **4,096 malformed cases rejected** — PASS.
  - Live-state HFI `consume()` fuzzing: **4,096 mutations rejected** (`1,024` each `EBD`, `FBD`, `EVENT`, `UNBIND`, heap arena reuse retained) — PASS.
  - Mock-firmware 16-frame AVC & HEVC HFI transcripts (`4+4` slots, unique FTB tags, FBD tag/address/PTS, EBD echo, workspace types `4/6/7/8`, VBR-CFR, work mode 1, clean teardown) + error/abort/guard-corruption quarantine tests — PASS.
  - All Run 15e regressions (`D5500AbiTests`, `D5500 bridge`, `elish-venus-avc-session` AVC 3x24, HEVC 3x24, B-frames + dynamic resize `0x1000004`/`0x1000003`, Main10 rejection, Round 10 & Stage 2 r2 regressions, FFmpeg unpacked YUV SHA-256 verification) — PASS.
- **macOS Standalone Suite (`logs/host-asan-ubsan-macos.log`)** — Apple Clang 21 ASan + UBSan:
  - All encoder, Annex-B (`libx264` min PSNR `Y=33.70 dB / UV=35.29 dB`, `libx265` min PSNR `Y=39.48 dB / UV=38.62 dB`), 4,096 Annex-B fuzz, 4,096 HFI live-state fuzz, mock-firmware transcripts, and `AppleAVE2` ABI tests — PASS (Linux-only `memfd`/`eventfd` Run 15e harness explicitly skipped on macOS and fully covered in the WSL log).

---

## 7. Next Steps for Live Silicon (HIL Run 22b)

1. Stage the verified prelinked `kernel.macho` (`SHA-256: 2ec0c3d6500fa0bae902ae279f68f611c80ad18070758c0958d29cc740bad989`) in a dedicated HIL run with boot-arg `elish-venus-enc-probe=1` to capture live SM8250 IRIS2 H.264 + HEVC hardware encode -> decode loopback PSNR/SAD and clean teardown (`idle=1 PAS=1 GIC=1 SMMU=1 power=1`).
2. Reverse-engineer the `21H461` `AppleAVE2` `0x416a8` `prepare`/`start` struct layout and `FIG` client-type / entitlement check before lifting the fail-closed gates in `AppleAVE2Driver::newUserClient()` and `AppleAVE2UserClient::externalMethod()`.
3. When promoting beyond `720p` (`1080p`/`4K` `workMode=2`), allocate a dedicated SMMU encoder carveout (`>= 80 MiB` for 1080p, `>= 240 MiB` for 4K) or map user `IOSurface` planes directly into `CB=7/8` rather than sharing the 32 MiB probe arena.

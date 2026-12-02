# Venus V2HEVC + V3 Bridge Offline Rebase onto Run 11g (`hil-run11g-venus-v2-avc`)

- **Date:** 2026-12-01
- **Mode:** Strictly offline (zero tablet access, zero `fastboot`, zero `run_win_hil.ps1`, zero interaction with `551038f4`, `hil.lock`, or `sprint-hil-11h`)
- **Rebased Patch:** `venus-hevc-v3-rebased-11g.patch` (SHA-256: `845c8a523244f8aae2fa7f263efd772a2a07b822a0056f99ace4caa61b053f0c`)
- **Baseline:** `hil-run11g-venus-v2-avc/review-input/source/drivers/ElishVenus/` (Run 6j SCM remote-state/48-bit/GIC/VideoCC/SMMU + Run 11b–11g HFI 6xx live-verified fixes)
- **WSL Isolated Build Dir:** `/home/misaka/workspace/unixnu-elish-build/build/sprint-venus-v3-rebase`

## Rebase Summary & Propagated Run 11b–11g HFI 6xx Fixes

1. **`drivers/ElishVenus/ElishVenusSession.{h,cpp}`**
   - Rebased V2HEVC (`Codec::hevc = 0x2000`, 8-px aligned geometry/crop, Main profile `kProfileLevel`, `kOutputOrder` display/decode, B-frame monotonic PTS validation, dynamic resolution change via `kSequenceChanged`/`kPropertyChanged` with retired DMA slot tracking) and V3 Bridge (`decodeOrder`, `AvcFrame::referenceIova`, `holdsOutputReference()`) cleanly onto Run 11g.
   - Propagated all Run 11b–11g HFI 6xx fixes to **both AVC and HEVC**:
     - Host-computed HFI 6xx buffer requirements matching Linux v6.12 `hfi_plat_bufs_v6.c` (SM8250 IRIS2) for both H.264 (`h264dScratchSize`, `h264dScratch1Size`, `h264dPersist1Size`) and H.265 (`h265dScratchSize`, `h265dScratch1Size`, `h265dPersist1Size`).
     - Zero `GET_PROPERTY(BUFFER_REQUIREMENTS = 0x202001)` calls anywhere (neither initial open nor dynamic resize).
     - `kCores = 0x2002`, `kWorkMode = mbs <= 3600 ? 1u : 2u`, `kWorkRoute = 4`, `kMultiStream` (`kDpb=0`, `kOutput2=1`).
     - No `kSizeMinimum` (`0x20100c`) sent for `kInput` (`type=1`).
     - No `SCRATCH_2` (`kLine`, `type=8`) allocated or registered via `SET_BUFFERS`; only `kPersist1` (5), `kBin` (6), and `kComv` (7) are registered.
     - Safe arena high-water reclamation past retired DPB/OUTPUT2 slots after scratch unbinding during dynamic resolution change, keeping `320x180 -> 448x256` resize within the 32 MiB arena (`23,717,184` bytes used).
2. **`drivers/ElishVenus/ElishVenusPlatform.cpp`**
   - Preserved all Run 6j + Run 11b–11g live-verified platform logic: `setRemoteState(true/false)`, 48-bit DMA mask (`metadata.allocate(kMetadataBytes, 48)`), 7-arg `armcpu_spi_attach_scoped` + `armcpu_spi_quiesce_scoped`, `IOSimpleLock` IRQ handling, `power.validateIdle()`, `configureSystemProperties()` (`DEBUG_CONFIG` + `CODEC_POWER_PLANE_CTRL`), and `dumpFirmwareDiagnostics()` (`Hfi::receiveDebug` + SFR).
   - Merged V2HEVC `elish-venus-probe=3` (3x alternating AVC + HEVC 24-frame cycles) and V3 Bridge resident `elish-d5500=1` backend (`openResident`, `decodeResident`, `closeResident`, `installSurfaceProvider`) using the same 48-bit metadata, `setRemoteState`, GIC scoped attach/unmask, `validateIdle`, and `configureSystemProperties` path.
3. **V3 Bridge / D5500 Files & Build Script**
   - Added `D5500Stream.h`, `ElishD5500Abi.h`, `ElishD5500Bridge.h`, `ElishD5500Service.{h,cpp}`, `ElishD5500UserClient.{h,cpp}`, and `drivers/ElishVenus/tests/D5500AbiTests.cpp`.
   - Updated `scripts/build-elish-venus.py` to compile `ElishVenusSession`, `ElishD5500Service`, and `ElishD5500UserClient`.
   - Updated `tests/elish-venus-avc-session.cpp` to assert all HFI 6xx wire invariants on every outbound packet (no `0x202001`, no `kSizeMinimum` on `kInput`, no `type=8` `SET_BUFFERS`, `kCores=0x2002`, `kWorkMode=1`, `kWorkRoute=4`) across V2AVC, V2HEVC, B-frames/resize, and V3 Bridge tests.

## Verification Results (WSL `sprint-venus-v3-rebase`)

### 1. Patch Application
- `git apply --check --whitespace=error` & `git apply --whitespace=error` on isolated copy of `sprint-hil-11g/source`: **PASS** (17 files changed, +3381/-240, 0 whitespace errors).

### 2. Clang 24 Cross-Compile (`-Werror -mgeneral-regs-only`) & `ld64.lld-20` Partial Link
- Compiler: `/opt/unixnu-linux/llvm/bin/clang-24` (`24.0.0git`, commit `58c46bae21181fb4240cf964461bea738d96d50e`, SHA-256 `24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887`).
- All 8 ARM64 Mach-O objects: **0 errors, 0 warnings, 0 DIT**:

| Object / Artifact | SHA-256 |
| --- | --- |
| `ElishD5500Service.o` | `4e71bb5b891c1bd0ee6ec97e463533777d005e7fa73ce7e0cb8e4075ffdcc539` |
| `ElishD5500UserClient.o` | `745baaa0564532ab9202d6ba862c999186fdfb4af60ee8d9a1930695deca1d75` |
| `ElishVenusDma.o` | `f0023ef0019c9b2c42cda1f62367335e73e9f6ee506e531f9e78f821948ba09b` |
| `ElishVenusFirmware.o` | `18742741ea5556bce1be5635942f9ccbb6620cbc8271c27cdcf8033d34c91229` |
| `ElishVenusPlatform.o` | `0304007f0d2dfb4f982508b344f9701ff355c87abcb09e7fc264d1fa8c2fa1a6` |
| `ElishVenusPower.o` | `c5345b72d8d3d32690725732882d3c063319db8168c03e53433a3435f6c4fad5` |
| `ElishVenusProto.o` | `c05c274fdcc943fbb4400fdd5cd64207ac5029f41c21280e0ddefffadc19d44f` |
| `ElishVenusSession.o` | `f56b2641811c6cce8369bc3ace8adb4df6080d89de28bb904bb172e9412469c0` |
| `libElishVenus.a` | `bd5f067babc68be00f2dadaab1690186f674764c4e7093a8d6aaf54709f51a91` |
| `venus-hevc-v3-link.macho` | `7bfaa02b31fc6774a5c69793fb4be72f71ce5c76c830cbbd98ec673c96ef3b83` |

- `ld64.lld-20 -bundle -fatal_warnings`: **PASS** — 6 required strong symbols verified, **336** resolved imports against Run 11g `kernel.macho`, **0 missing**, **0 DIT**.

### 3. ASan + UBSan Host Unit Tests (`clang++-20`, `halt_on_error=1`)
- **D5500 V3 Bridge**: PASS (boot-arg gate, owner/ID check, NV12 bounds, `memfd`/`mmap`/`mlock`/`eventfd` real mapped buffers, EBD/FBD/reference release ordering, result ring visibility, completion, close).
- **V2AVC 3x sessions**: PASS (24 frames/session, ETB/EBD `25/25`, FTB/FBD `18/18,42/42`, EOS=1, arena=`13,742,912`, 24 timestamps & FFmpeg frame SHA-256 match).
- **V2AVC + V2HEVC 3x alternating cycles (6 sessions)**: PASS (HEVC sessions 2/4/6 arena=`15,948,096`, 24 timestamps & FFmpeg frame SHA-256 match).
- **HEVC B-frames + Dynamic Resolution Change (`320x180 -> 448x256`)**: PASS on both `0x1000004` (`PropertyChanged`) and `0x1000003` (`SequenceChanged`), scratch rebinding (`kBin`/`kComv`), retired DMA tracking, retained boundary input, EOS, arena=`23,717,184`, 12+12 timestamps & FFmpeg frame SHA-256 match.
- **Negative & Fault Cases**: PASS (HEVC Main10 rejection + `ABORT_DONE`, backwards display PTS rejection, control timeout/stale reply/reopen, 4-slot input backpressure, ETB/abort timeout quarantine, DMA guard corruption).
- **D5500 ABI Tests (`D5500AbiTests.cpp`)**: PASS (selectors 0–7 shapes, caller permission & cross-process policy, exit cleanup, result ring bounds/overlap/wrap/guard/async argument order).

## Protected Trees Verification
- Verified clean BEFORE and AFTER (`cmp evidence/before.txt evidence/after.txt` = 0):
  - `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist`: `HEAD=c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, `git status --porcelain` empty, diff/staged empty (`e3b0c442...`).
  - `/home/misaka/workspace/unixnu-elish-build/UniXNU`: `HEAD=8542980d02b4d2cc5c32ee3542de1760b2562aac`, `git diff --binary | sha256sum` = `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, staged diff empty (`e3b0c442...`).

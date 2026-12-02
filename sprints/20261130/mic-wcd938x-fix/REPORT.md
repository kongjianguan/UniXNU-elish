# Run 12 WCD938x ADC1 Board Setup Failure — Root Cause & Offline Fix

## Failure Observed (Run 12 `usb-live.log`)

Lines 457–461 of `hil-run12-mic-periph-live/run-output/usb-live.log`:

```text
457:[c3-audio] CS35L41 TRL bus=2 addr=0x43 reset_gpio=144 reset=1 DEVID=0x35a40 configured=1 stage=0x808b2
458:[c3-audio-mic] WCD938x ADC1 board setup failed
459:[c3-audio-mic] input qualification failed
460:[c3-audio] periods=480 lead=14400 dma_slots=4 host_hz=19200000
461:[c3-audio] T970Audio IOService published
```

No `[c3-audio-mic] APR opcode=... rc=...` line was emitted before line 458, confirming APR HW votes (`AFE_HW_BLOCK_MACRO` / `AFE_HW_BLOCK_DCODEC`) and TX AFE clocks (`0x30c` / `0x30d`, 19.2 MHz) returned 0, and failure occurred inside `configureMicBoard()` in `package/T970MicBoard.inc`.

## Root Causes Identified

1. **Primary — WCD938x Reset Pin (SM8250 TLMM SOUTH GPIO 32) muxed to unconnected `FUNC_SEL = 2` instead of `FUNC_SEL = 0` (GPIO):**
   - `T970MicBoard.inc` wrote `micRegSet(m.reset, 0, 0x3ff, (1u << 9) | (7u << 6) | (2u << 2))` because stock `elish-active.dts` (`wcd938x_reset_active` / `wcd938x_reset_sleep`) carries `function = "func2"`.
   - Per `pinctrl-sm8250.c` line 1154 (`[32] = PINGROUP(32, SOUTH, qup12, _, atest, ...)`), `func2` on GPIO 32 is `_` (unconnected). Writing `FUNC_SEL = 2` into `TLMM_GPIO32_CTL[5:2]` disconnects `TLMM_GPIO32_IN_OUT` (offset `+4`, bit 1) from the pad, so the LOW→HIGH reset toggle never reached WCD938x `RESET_N` (unlike all 8 CS35L41 resets in `T970Audio.cpp` line 522, which use `FUNC_SEL = 0`).

2. **Secondary (Guaranteed failure on bank switch) — Wrong `SWRS_SCP_FRAME_CTRL_BANK(b)` address in `enableWcdPdmPort()`:**
   - `T970MicBoard.inc` sent the SoundWire bank-switch broadcast to `0x60 + b` (`0x61` for Bank 1) instead of `SWRS_SCP_FRAME_CTRL_BANK(b) = 0x60 + 0x10 * b` (`0x70` for Bank 1, per `swrm_registers.h` line 244 and `swr-mstr-ctrl.c` line 1043).
   - Because the initial active bank is `0` (`b = 1` on `n = 0`), the broadcast hit `0x61` instead of `0x70`, so the SoundWire bank switch never occurred and `swrWait(0x104c, 1, b, 10000)` always timed out.

3. **Additional SoundWire v1.5.1 / WCD938x Init Mismatches, Duplex Playback Safety & Diagnostics:**
   - Added `SWRS_SCP_HOST_CLK_DIV2_CTL_BANK(b)` (`0xE0 + 0x10 * b` = `1`) broadcast before bank switch (`elish-active.dts` `tx_swr_master` does not set `qcom,disable-div2-clk-switch`, matching `swr-mstr-ctrl.c` line 1418).
   - Matched `swrm_master_init()` (`swr-mstr-ctrl.c` lines 2477–2517): set `SWRM_COMP_CFG_ADDR` (`0x04`) to `0x02` (IRQ pulse) before `0x03`, clear `SWRM_INTERRUPT_CLEAR` (`0x208`), enable `SWRM_INTERRUPT_MASK_ADDR` (`0x204 = 0x1ffff`) while keeping CPU IRQ disabled (`0x210 = 0`), and set bit 31 (`0x80000000`) in `SWRM_CMD_FIFO_CFG_ADDR` (`0x314`) for `SWRM_VERSION_1_5_1`.
   - Split `WCD938X_SLEEP_CTL` (`0x3103`) `0x0e` and `0x80` updates to match `wcd938x_init_reg()` lines 219–220, bumped `saved[48]`, and kept `IODelay(25)` post-reset and 50 ms `findWcdTx()` enumeration poll.
   - Added `micSleep(unsigned ms)` helper that services `nextAnswer()` / `handleWriteDone()` / `captureDone()` / `pumpOutput()` in 1 ms steps whenever `gRunning` is true so `startCapture()` waits never starve active duplex playback.
   - Added step-level failure diagnostics (`step=1..8 detail=0x...`) to `[c3-audio-mic] WCD938x ADC1 board setup failed`.

## Patch & Verification

- **Patch:** `mic-wcd938x-fix.patch` (applies cleanly forward & reverse on Run 10b `package/T970MicBoard.inc`, included by `package/T970Audio.cpp`)
- **Patch SHA-256:** `fa90fa8abca557d59d80698d2fd33654e76898c9c58afd864dcb233b9fe28192`
- **Patched `T970MicBoard.inc` SHA-256:** `b37232d765f506bb40bab90cf0432023300919517c52bc513cf3fc59de638f95`
- **Compile Check (isolated WSL `/home/misaka/workspace/unixnu-elish-build/build/sprint-mic-wcd938x-fix`):**
  - Compiler: `clang version 24.0.0git (58c46bae21181fb4240cf964461bea738d96d50e)`
  - Flags verified: `-Werror -mgeneral-regs-only` (relocated Run 10b `T970Audio.json` recipe)
  - Result: **0 errors, 0 warnings, 0 DIT instructions**, ARM64 Mach-O `OBJECT`
  - `T970Audio.o` SHA-256: `aa9e0c009636f0e92313103557bb05cd4c15d684b2f37e0454284c80dd640d7a`
- **Protected Trees (verified identical before & after):**
  - `wt-b2-persist`: `HEAD=c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, `git status --porcelain` empty
  - `UniXNU`: `diff` SHA-256 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, staged diff empty (`e3b0c442...`)

## Live Acceptance Criteria (Next HIL Run)

1. Boot with `t970-audio=32 t970-audio-mic=1` logs `[c3-audio-mic] verified capture periods; input ready` (and zero `[c3-audio-mic] WCD938x ADC1 board setup failed` or `input qualification failed` lines).
2. If any board setup step fails, `[c3-audio-mic] WCD938x ADC1 board setup failed step=<1..8> detail=0x<hex>` pinpoints the exact failing stage/register.
3. CoreAudio `audiomxd` maps `T970AudioMemoryInput` read-only and enumerates `T970AudioMicrophone` alongside `T970AudioDevice`, with non-constant live PCM capture frames and clean start/stop/duplex playback.

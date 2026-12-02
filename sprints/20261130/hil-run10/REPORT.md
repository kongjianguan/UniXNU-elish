# UniXNU Elish HIL Run 10

WSL working directory `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-10`

| Gate | Result | Evidence |
|---|---|---|
| Stage 1 | **PASS (0 blocks)** | [Stage 1 log](stage1.log) · [598 checks](review-input/preflight/report.json) |
| Stage 2 | **BLOCK (5 BLOCKs)** | [Independent verdict](stage2-verdict.md) · [Session log](stage2.log) · [Sandbox check](stage2-sandbox.log) |

| Artifact | SHA-256 |
|---|---|
| [Run 10 candidate](review-input/images/elish-v2-b2-persist-v4-sprint-hil-10-hil.img) | `b8d1762825d3674a641c3074fb4445a3477a6d9a6c7b124d073a001bab0dd59a` |
| [Run 9b baseline](review-input/images/elish-v2-b2-persist-v4-sprint-hil-09b-hil.img) | `49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db` |
| [Embedded kernel Mach-O](review-input/images/kernel.macho) | `2e4914c8039314f8c7a926048169cb3084d6ecad9e1754ce05fe28ced17b7489` |
| [Release recipe](review-input/release-recipe.toml) | `2fb808b5b1e84279e7f4b9edd52094dafa30747403f12f10c0ecccb53d9baee6` |

The fresh read-only `auto/gpt-6.2-sol` audit ran at `ultra` and found three default-path blockers. The speaker HAL dropped a buffer-size check and the host-clock repair on playback restart. Changed empty touch reports can trigger GPIO 39 interrupt masking. The audit also found two capture blockers. Late service publication can hide the microphone until speaker playback starts, and steady capture advances the timestamp discontinuity seed every 10 ms. The candidate with the supplied patches is blocked at Stage 2. [Release blockers](stage2-verdict.md#release-blockers)

The two supplied patch files matched their original SHA-256 pins. Git applied the peripheral patch's `ButtonProbe.cpp` change to its original Run 8 blob and merged the result with Run 9b RTC changes. Git applied the board change to Run 9b's release configuration. [Source replay](review-input/evidence/source-replay.log) · [Candidate diff](review-input/run9b-to-candidate.diff)

Clang 24 rebuilt 19 kernel objects and the ARM64 iOS 17 HAL with `-Werror`. The build recorded zero errors, warnings and DIT instructions. The raw and prelinked Mach-O files both have `NOUNDEFS` and zero undefined symbols. Five function fingerprints were updated after reviewing the relinked instructions and branches. [Build log](review-input/kernel.log) · [Link receipt](review-input/evidence/kernel-link.json) · [Fingerprint evidence](review-input/evidence/fingerprint-control-flow.log)

The 964-byte default boot arguments match Run 9b, with `t970-audio-mic` absent. The packed ADT sets `/chosen/elish-peripherals` to `0`. Native strict signature verification passed for the rebuilt HAL and the retained signed components. Trustcache replaced HAL CDHash `b0b2442712f318503d6d6251f65973c877fdef8a` with `1fa98af1f56dd35e033b5295a4c5d419744a2e93` and retained the other 2,566 CDHashes across the seven modules. [Packed image checks](mac-packed-proof.json) · [Native signatures](mac-packed-signature.log)

The WSL and macOS packet copies matched all 2,287 SHA-256 checksums. `wt-b2-persist` was clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The protected UniXNU diff matched its pin and the staged diff was empty. Tablet access, `fastboot` and `run_win_hil.ps1` invocations each totaled zero. [Packet manifest](review-input.wsl.sha256) · [Protected input evidence](review-input/evidence/protected-verify-after.txt)

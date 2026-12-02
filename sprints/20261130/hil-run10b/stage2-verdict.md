PASS (0 BLOCKs)

| Artifact | Independently computed SHA-256 |
|---|---|
| Run 10b image | `d72345563873f0901abd21ec3cdb2c53492c05620f0511fb86d3728839f497ac` |
| Run 9b baseline image | `49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db` |
| Kernel Mach-O embedded in Run 10b | `7d3f96c1f0f202cb4b016870e09f37e40f2cab575ff10ccdc298f08000f3f5f2` |
| Run 10b `release-recipe.toml` | `47039fa0b2f2153114a008a6d335860dd18026d3aa82ad451a236b19adaf6339` |

## Offline findings

- The packed HAL checks for eight bytes before either `UInt32` store for `kAudioDevicePropertyPreferredChannelsForStereo`. Its `StartIO` calls `setHostClock` before the kernel start request on every first-user start, including playback restart on an existing connection.
- Late microphone discovery has a path independent of speaker IO. The kernel qualifies capture and sets `T970AudioInputReady` before `registerService`. HAL `Initialize` registers and drains the first-match iterator to arm it. `serviceMatched` connects under `gLock`, checks the ready bit and the read-only input mapping, and releases the lock before notifying CoreAudio that the device list changed. The list and UID lookup then expose `T970AudioMicrophone`. The HAL publishes the control page and input mapping with release stores and reads them with acquire loads.
- Ordinary 480-frame completions advance `in_seq` without changing the input timestamp seed. A successful first start or restart advances the HAL’s session seed. Ring overruns and capture stops caused by a fault, timeout, or suspension of requested capture increment `in_overruns` before the writer publishes an even sequence. `GetZeroTimeStamp` retries if the sequence is odd or changes while it reads the anchor and counter. Playback retains `1 + out_seq / 2 + gZeroSeed[0]`.
- `elishTouchRefresh` returns `kElishTouchNoFrame` for valid idle reports, even when the raw report bytes change. A contact release still publishes the empty frame, and a changed pen packet still notifies when pen input is enabled. The GPIO 39 worker counts a potentially missed IRQ only when a safety read returns zero, so idle reports no longer advance that count.
- The regenerated three-file delta matched `run10-to-candidate.diff` and the recipe-pinned `stage2-fixes.patch` byte for byte. The recorded Clang 24 commands match the Run 10 commands after path substitution, with `-Werror` on both kernel objects and the HAL. The two replacement archive members match the standalone objects and the linked code. All other members and the 1,006-entry link filelist match. This was retrospective build verification using the packet’s commands, debug metadata, and binaries. The Clang 24 executable and SDK were outside the packet.
- Both kernel Mach-Os have `NOUNDEFS`, zero undefined symbols, and zero DIT encodings across their executable segments, including the packed kernel’s prelinked code. All ten normalized fingerprints match Run 10 and the recipe. The five fingerprint differences from Run 9b already existed in Run 10. The relocated instructions preserve their branch structure and named call targets.
- Compared with Run 10, the packed FAT changes only `kernel.macho`, `kernel.macho.gpuaddon`, and `kernel.macho.trustcache`. The ADT, 964-byte boot argument string, and Data seed match byte for byte. DarwinBoot and the Android v1 transport match apart from the recalculated image ID. The default keeps playback enabled with `t970-audio=32`, omits `t970-audio-mic`, and sets `/chosen/elish-peripherals` to `0`.
- Native `codesign --verify --strict` passed on the bundle whose three files matched the packed addon byte for byte. Of its 82 entries, only the HAL executable changed. Run 10’s trustcache replaces exactly `1fa98af1f56dd35e033b5295a4c5d419744a2e93` with `52ef2cdac91b14675284ad314efd5d59d042387d`, preserving the entry metadata and the other 2,566 CDHashes.
- The bound Stage 1 report matches the image and recipe hashes, and its 16 semantic changes agree with the packed Run 9b comparison. `tools/inspect-run10.py` passed the additional comparison, including the `/chosen/elish-peripherals = 0` addition relative to Run 9b. [Stage 1 report](/Users/he/workspace/agentspace/.scratch/elish-display/sprint-20261130/hil-run10b/review-input/preflight/report.md)

## Hardware-only observations

Live CoreAudio notification delivery, the measured 19.2 MHz clock after playback restart, capture behavior across restart and suspension, and GPIO 39 and pen behavior remain unmeasured for this candidate.
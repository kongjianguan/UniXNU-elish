# Run 26 gfx and Wi-Fi build, Round 3

December 3, 2026. Xiaomi Pad 5 Pro (`elish`), SM8250-AC, Adreno 650v3, QCA6390, iPadOS 17.7.11 (`21H461`).

`verify-release-invariants.py` exited `0` against Run 25a, the image-bound receipt, and the four pinned `21H461` donor subcaches. Both reports record `PASS (0 blocks)` across 659 checks. The candidate is ready for independent Stage 2 review. Hardware validation is pending.

## Metal refusal diagnostics

The signed render and tile refusal paths call the format collectors at `0x68e38` and `0x6a224`. Each visits attachments `0–7`, skips zero formats and places every original `index=pixelFormat` pair before the diagnostic reason. `GpuTraceProblem` sends up to four 88-byte chunks. COM12 uses markers of at most 63 bytes and keeps each pair within a marker. Texture descriptors and pipelines pass formats `550–555` directly to the bridge. The iOS binary has zero `_dup2` imports. `evidence/round3/metal-pipeline-problems.asm` records the signed call sites and attachment loops.

## Ramoops and COM12

- `_elish_wifi_trace_ifflags` makes one exclusive store attempt at `0xfffffff00bb73794`. It calls `_elish_ramoops_enqueue` at `0xfffffff00bb737f0`. The 64-slot queue holds 63 records and drops submissions on contention or when full.
- `_PE_init_kprintf` maps `0xb0000000` for `0x200000` bytes at `0xfffffff00c20358c`. The early console and BSD share that mapping. The console callback and `ramoopsWriteLine` both call `_elish_ramoops_append` at `0xfffffff00c0233f0`. One atomic acquisition guards the ring data and both header stores. The failure branches return immediately. When UART initialization fails, `PE_kputc` uses this bounded ramoops callback.
- The COM12 mirror makes one acquisition attempt on its USB buffer. The USB worker copies and consumes a chunk under the lock, then transmits outside it. It keeps the pending bytes across partial sends. The linked sender and writer are in `evidence/round3/`.

## Persistent Data cleanup

Before installing the addon, the kernel starts at the verified writable APFS Data root. The two relative `vnode_lookupat` calls use `VNODE_LOOKUP_NOFOLLOW | VNODE_LOOKUP_NOCROSSMOUNT`. Both `ngpu` and `daemons` must be real directories on that exact mount. A directory covering another mount is rejected. `unlink1` receives the daemon directory vnode, the sole basename `com.apple.iomfb_fdr_loader.plist`, and `VNODE_REMOVE_NOFOLLOW_ANY`. A missing component or plist succeeds. The directory references are released before returning, and the caller releases its Data root on both success and error. `evidence/round3/_native_gpu_addon_prepare-round3.asm` and the linked `_unlink1` and `_unlinkat_internal` disassembly record the lookup, deletion and status paths.

The installer checks the Metal executable and `CodeResources` by size, mode and byte readback. The Extensions mount verifies both retained backing vnodes before the LaunchDaemons mount. The 81-entry addon supplies `org.blu-sharky.adrenoprobed`. The lower LaunchDaemons layer and the signed launchd cache supply the stock FDR loader.

## Build and integrity

- The build reused the assigned WSL directory. Clang 24 rebuilt `if.o`, `pe_kprintf.o`, `kern_exec.o` and `ElishUfs.o`. The link replaced the `ElishUfs.late.o` member of `libShengUfs.a` and verified 1,024 frozen inputs against the Run 9b manifest. Five objects and two archives matched their Round 2 receipt. The compiler commands and object hashes are in `evidence/kernel-commands/` and `evidence/kernel-build-receipt.json`.
- Metal and the kernel passed checks for zero warnings, zero DIT instructions and zero unresolved imports. macOS verified the arm64 ad-hoc signature for `org.blu-sharky.NativeAdrenoMetal` with 4,096-byte pages, iOS deployment 17.0 and SDK 17.5. All 436 Metal imports name their providers. The trustcache carries Metal CDHash `430b46ea233b9d93928c048a046b25867760784c`.
- Six of the ten controlled kernel functions differ from Run 25a. `evidence/disassembly/` contains their assembly and normalized diffs. `inputs/reviewed-fingerprints.json` binds the review of BoPublish selector 19, UFS persistent bounds, Wi-Fi operation 12, launchd mount order, addon preparation and the read-only union to the candidate kernel.
- FAT readback verified the kernel, GPU addon and trustcache payloads. The image-bound receipt and Stage 1 report verify the boot arguments, ADT, donor fixups, transport and persistent Data seed. `evidence/semantic-diff.json` records the 19 changes from Run 25a.

| Artifact | SHA-256 |
| --- | --- |
| `elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| Run 25a `elish-v2-b2-persist-v4-sprint-hil-25-als-hil.img` | `eb2d4fe042129a2003c50b95be9e20b6974f2a00a30fc2f72e2d6d227469033b` |
| `kernel.macho` | `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09` |
| Signed `NativeAdrenoMetal` | `5a13bee5c99fb5ffd368ea0c95ea4366532a2dd48ca268ebd2f0d26262ab0ab4` |
| `NativeAdrenoMetal.bundle/gpu-build.json` | `e04d455dc921fa92e2bb1fe2f7b264fb93da278a586aef80afd3182db30828b6` |
| `NativeAdrenoMetal.bundle/_CodeSignature/CodeResources` | `d668cf7c8ba49da7011b4788a81b5b308f24386453437b209e7d62b1306e8836` |
| `kernel.macho.gpuaddon` | `04ad7fa0822b1e3207828c382e0d640a638a12637b646dad8022a2f8def2503d` |
| `kernel.macho.trustcache` | `9e621d6f77ccfd5063887ef8cca8f4d496411e71f9be39675a3320f4e530c170` |
| `release-recipe.toml` | `1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768` |
| `build-receipt.json` | `49411c7e0bc98b8ac073148781fa82a8dfea74b076a72fb295ffb990e24e5b71` |

## Protected inputs and storage

| Check | Before and after |
| --- | --- |
| `wt-b2-persist` HEAD | `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` |
| `wt-b2-persist` status | Clean |
| `UniXNU` unstaged binary diff SHA-256 | `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` |
| `UniXNU` staged binary diff SHA-256 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

| Storage | Before Round 3 | After review collection | Limit |
| --- | ---: | ---: | ---: |
| WSL `build/` allocated bytes | 13,389,238,272 | 13,392,220,160 | 15 GiB |
| Windows `C:` VHDX allocated bytes | 184,952,750,080 | 184,780,587,008 | 220 GiB |

Windows allocation was measured with `GetCompressedFileSizeW`. Round 3 performed zero writes to `D:` and zero tablet boots.

## Stage 2 files

- WSL `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-26-gfx-wifi/review-input/`
- Mac `/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run26-gfx-wifi/review-input/`

`SHA256SUMS` covers both images, the signed bundle, Stage 1 reports, the semantic diff, the recipe and receipt, disassembly, patch replay evidence, frozen link inventory, compiler commands and packaging tools. The attachment diagnostics, Ramoops writer, FDR lookup and storage measurements are under `evidence/round3/`.

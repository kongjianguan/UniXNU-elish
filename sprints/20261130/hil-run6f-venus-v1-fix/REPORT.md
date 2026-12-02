# UniXNU Elish Run 6f

The ARM64 kernel and 203,497,472-byte candidate image were rebuilt in WSL under `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-06f`. The build used the verified Run 6e source and Run 5b release baseline. [Kernel build log](review-input/kernel-build.log) · [Candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-06f-hil.img)

| Artifact | SHA-256 |
|---|---|
| Run 6f candidate image | `68cac48d56d2f93a3a1d538270ea57e2a283c8c6c9959e9d5379d5a0fc0e4006` |
| Run 5b baseline image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6f `kernel.macho` | `db56bd69378821f4bda856d3ecc4851b94d92d999af1c3ed86776a9c7696a9da` |
| Run 6f `release-recipe.toml` | `2e712dd825ed64bf3afe2c0ed77cd0de670406f144bab9ca2a96b042a496002e` |

## B05

The Venus worker binds to the boot CPU and calls `thread_block(THREAD_CONTINUE_NULL)` before probe allocation. The worker wrapper clears the binding after the probe body returns, covering success and every early return. The IOKit build uses XNU's `PERCPU_GET_MASTER(processor)` accessor and a local C-linkage declaration matching the scheduler-private `thread_bind` prototype. The linked worker calls `_thread_bind` at `0xfffffff00c0d3ed4`, `_thread_block` at `0xfffffff00c0d3edc`, and `_thread_bind(NULL)` at `0xfffffff00c0d4094`. [Source diff](review-input/run6e-to-run6f.diff) · [Linked disassembly](review-input/linked-b05.asm)

INTID 206 targets that same CPU. `exchange()` masks local interrupts while holding `irqLock`, stores `probe.notified` at `0xfffffff00c0d5184`, and rings the doorbell at `0xfffffff00c0d5634`. The `dsb sy` at `0xfffffff00c0d5638` completes before the worker restores IRQ state at `0xfffffff00c0d51a0`. An interrupt can become pending in that interval, and its callback runs after IRQ restoration. [GIC routing source](review-input/objects/run6/ArmCpu.cpp) · [Independent B05 analysis](stage2-verdict.md#software-checks)

Clang 24 compiled the Venus archive with `-Werror`, zero errors, and zero warnings. The full link emitted the same three warnings as Run 6e, covering one unused Clang link flag and two missing linker search paths. [Compiler diagnostics](compile-diagnostics.log)

`ElishVenusPlatform.cpp` is the sole source change across 320 manifest entries. `ElishVenusPlatform.o` is the sole change across the 19 compared objects. The executable-byte delta is confined to the linked worker. The packed FAT inventory differs only in `kernel.macho`, the firmware transport matches Run 6e byte for byte, and all ten controlled kernel fingerprints match Run 6e. [Object comparison](review-input/object-delta-6e-to-6f.log) · [FAT inventory](review-input/images/fat-inventory.json) · [Kernel fingerprints](review-input/images/kernel-fingerprints.json)

## Release gates

| Gate | Result |
|---|---|
| Stage 1 | `PASS (0 blocks)` across 531 checks. [Stage 1 log](stage1.log) · [Invariant report](review-input/images/preflight/report.md) |
| Stage 2 | `PASS (0 BLOCKs)` from a fresh read-only `codex exec` audit using `auto/gpt-6.2-sol` at `ultra` effort. [Independent verdict](stage2-verdict.md) · [Audit transcript](stage2.log) |

## Isolation and verification

The build used a private mount namespace with writable copies under `build/sprint-hil-06f` and read-only mounts for protected inputs. Final WSL readback confirmed `wt-b2-persist` clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`, the UniXNU unstaged diff SHA-256 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and an empty UniXNU staged diff. All 1,341 review packet hashes verified on WSL and macOS. [Final WSL readback](final-wsl-check.log) · [Review packet manifest](review-input.sha256)

Hardware verification remains pending. Tablet accesses, `fastboot` invocations, and `run_win_hil.ps1` invocations totaled zero.

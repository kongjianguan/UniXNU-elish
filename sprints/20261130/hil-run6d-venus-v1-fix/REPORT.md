# UniXNU Elish Run 6d

The ARM64 kernel and 203,497,472-byte image were rebuilt in WSL at `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-06d` from the verified Run 6c candidate `aba5fac9e513cf09d0f3ce61bfc43eda4a444ab0d7c0245a85a366af0954d110`. [Build log](build.log) · [Candidate image](review-input/images/elish-v2-b2-persist-v4-sprint-hil-06d-hil.img)

| Artifact | SHA-256 |
| --- | --- |
| Run 6d candidate image | `19f0a0d0b6399fe4d920febd464acc25091c4c62304ff3eba99cb2f47f096323` |
| Run 5b baseline image | `349ed5cbef253fde39a22b881666fac9d495bded31a49a540f3311923f376cfd` |
| Run 6d kernel Mach-O | `00a7ec0994a2b0eec8ea06c95d0edb0c1ef8e18a484d8b2b0989327249df6161` |
| Run 6d release recipe | `9e936724e8111c5a53b0eda88ff381a57bc68285cfb31b895f21aef2b77ecee8` |

## B05

`onInterrupt()` records the arrival time at entry and acquires `irqLock` before checking readiness or reading VIDC and HFI state. When an exchange is awaiting a reply and the callback arrived before `notified`, the callback unlocks and returns without acknowledging VIDC, incrementing the delivery count, or consuming a packet. The eligible path reads VIDC status, `CMD.read`, and `MSG.write` in the same critical section as the acknowledgement. The parser receives the captured `MSG.write` bound. [B05 patch](review-input/run6c-to-run6d.diff) · [Source](review-input/source/drivers/ElishVenus/ElishVenusPlatform.cpp)

`exchange()` rechecks the command and message queues and VIDC status under `irqLock`. It arms the reply while INTID 206 is enabled, publishes the command index, and rings the doorbell. It records `notified` after the doorbell completion barrier and before releasing the lock. This places callbacks that entered before publication on the branch that leaves VIDC asserted. [Linked disassembly](linked-b05.asm)

One source file changed from Run 6c. Among the 19 inspected compiled objects, only `ElishVenusPlatform.o` changed. All ten protected function fingerprints matched Run 6c. Only `kernel.macho` changed in the packed FAT inventory, and the firmware transport matched Run 6c byte for byte. [Object comparison](review-input/object-delta-6c-to-6d.log) · [Fingerprints](review-input/images/kernel-fingerprints.json) · [Packed image readback](local-packed-proof.json)

## Release gates

| Gate | Result |
| --- | --- |
| Stage 1 | `PASS (0 blocks)` across 525 checks. [Log](stage1.log) · [JSON](review-input/images/preflight/report.json) |

## Isolation

The build ran in a private mount namespace with the protected inputs mounted read-only and the Run 6d output mounted writable. `wt-b2-persist` remained clean at `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`. The UniXNU unstaged diff SHA-256 remained `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`, and the staged diff was empty. All 207 WSL transfer hashes verified on the Mac. [Final WSL readback](final-wsl-check.log) · [Transfer verification](transfer-check.log) · [Review packet hashes](review-packet.sha256)

All work was offline. Tablet accesses and invocations of `fastboot` and `run_win_hil.ps1` were zero. Physical interrupt redelivery and firmware timing remain hardware observations.

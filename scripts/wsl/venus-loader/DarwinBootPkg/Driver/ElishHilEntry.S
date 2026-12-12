// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <AsmMacroLib.h>

.p2align 3
ASM_FUNC(ElishHilEntryStart)
  msr daifset, #15
  ldr x9, 1f
  mov w10, #49
  strb w10, [x9]
  dsb sy
  movz x9, #0x4
  movk x9, #0x17c1, lsl #16
  mov w10, #1
  str w10, [x9]
  dsb sy
  ldr x9, 2f
  cbz x9, 3f
  br x9
3:
  b .

.p2align 3
.global ASM_PFX(ElishHilEntryMarker)
ASM_PFX(ElishHilEntryMarker):
1:
  .quad 0
.global ASM_PFX(ElishHilEntryTargetAddr)
ASM_PFX(ElishHilEntryTargetAddr):
2:
  .quad 0
.global ASM_PFX(ElishHilEntryEnd)
ASM_PFX(ElishHilEntryEnd):

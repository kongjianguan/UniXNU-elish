// SPDX-License-Identifier: BSD-2-Clause-Patent
#ifndef ELISH_HIL_WATCHDOG_H
#define ELISH_HIL_WATCHDOG_H

// elish 实机设备树中的 APSS 看门狗。计数频率来自 elish-r-oss 的 watchdog_v2。
#define ELISH_WDT_BASE        0x17C10000U
#define ELISH_WDT_RESET       (ELISH_WDT_BASE + 0x04U)
#define ELISH_WDT_ENABLE      (ELISH_WDT_BASE + 0x08U)
#define ELISH_WDT_STATUS      (ELISH_WDT_BASE + 0x0CU)
#define ELISH_WDT_BARK        (ELISH_WDT_BASE + 0x10U)
#define ELISH_WDT_BITE        (ELISH_WDT_BASE + 0x14U)
#define ELISH_WDT_TICKS       (25U * 32765U)
#define ELISH_WDT_COUNT(Value) (((Value) >> 1) & 0xFFFFFU)

extern CONST UINT8 ElishHilEntryStart[];
extern CONST UINT8 ElishHilEntryMarker[];
extern CONST UINT8 ElishHilEntryTargetAddr[];
extern CONST UINT8 ElishHilEntryEnd[];

EFI_STATUS EFIAPI ElishHilPrepareFastboot (VOID);
UINTN EFIAPI ElishHilReserveEntryMarker (VOID);

STATIC
VOID
ElishHilLog (CONST CHAR8 *Message)
{
  RamLogWrite ((CONST UINT8 *)Message, AsciiStrLen (Message));
}

STATIC
EFI_STATUS
ElishHilInstallTrampoline (UINTN *EntryAddress, BOOLEAN Hang)
{
  EFI_PHYSICAL_ADDRESS Trampoline = 0;
  EFI_STATUS           Status;
  UINT8                *Stub;
  UINTN                StubSize;
  UINTN                MarkerOffset;
  UINTN                TargetOffset;
  UINTN                Off;

  StubSize = (UINTN)ElishHilEntryEnd - (UINTN)ElishHilEntryStart;
  if (StubSize == 0 || StubSize > EFI_PAGE_SIZE) {
    return EFI_UNSUPPORTED;
  }

  Status = gBS->AllocatePages (AllocateAnyPages, EfiBootServicesCode, 1, &Trampoline);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Stub = (UINT8 *)(UINTN)Trampoline;
  ZeroMem (Stub, EFI_PAGE_SIZE);
  CopyMem (Stub, ElishHilEntryStart, StubSize);

  MarkerOffset = (UINTN)ElishHilEntryMarker - (UINTN)ElishHilEntryStart;
  TargetOffset = (UINTN)ElishHilEntryTargetAddr - (UINTN)ElishHilEntryStart;
  WriteUnaligned64 ((UINT64 *)(Stub + MarkerOffset), ElishHilReserveEntryMarker ());
  WriteUnaligned64 ((UINT64 *)(Stub + TargetOffset), Hang ? 0ULL : (UINT64)(*EntryAddress));

  for (Off = 0; Off < StubSize; Off += 64) {
    UINTN Addr = (UINTN)(Stub + Off);
    __asm__ __volatile__ ("dc civac, %0" :: "r"(Addr) : "memory");
  }
  __asm__ __volatile__ ("dsb sy; ic iallu; dsb sy; isb" ::: "memory");

  *EntryAddress = (UINTN)Trampoline;
  return EFI_SUCCESS;
}

STATIC
EFI_STATUS
ElishHilPrepare (CONST CHAR8 *CommandLine, UINTN *EntryAddress)
{
  CHAR8  Record[192];
  UINT32 Start;
  UINT32 End;
  UINT32 Enable;
  UINT32 Bark;
  UINT32 Bite;
  CONST CHAR8 *Mode;
  CONST CHAR8 *Token;
  UINTN TokenSize;
  BOOLEAN Hang;
  EFI_STATUS Status;

  Mode = AsciiStrStr (CommandLine, "elish-hil=");
  if (Mode == NULL) {
    return EFI_SUCCESS;
  }

  Hang = AsciiStrnCmp (Mode, "elish-hil=hang ", 15) == 0;
  if (!Hang && AsciiStrnCmp (Mode, "elish-hil=normal ", 17) != 0) {
    return EFI_INVALID_PARAMETER;
  }
  Token = AsciiStrStr (Mode, " elish-hil-run=");
  if (Token == NULL) {
    return EFI_INVALID_PARAMETER;
  }
  Token += AsciiStrLen (" elish-hil-run=");
  for (TokenSize = 0; TokenSize < 16; TokenSize++) {
    CHAR8 Digit = Token[TokenSize];
    if (!((Digit >= '0' && Digit <= '9') || (Digit >= 'a' && Digit <= 'f'))) {
      return EFI_INVALID_PARAMETER;
    }
  }
  if (Token[TokenSize] != '\0' && Token[TokenSize] != ' ') {
    return EFI_INVALID_PARAMETER;
  }

  Status = ElishHilPrepareFastboot ();
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Status = ElishHilInstallTrampoline (EntryAddress, Hang);
  if (EFI_ERROR (Status)) {
    ElishHilLog ("elish-hil trampoline allocation failed\n");
    return Status;
  }

  MmioWrite32 (ELISH_WDT_ENABLE, 0);
  MmioWrite32 (ELISH_WDT_RESET, 1);
  MmioWrite32 (ELISH_WDT_BARK, ELISH_WDT_TICKS);
  MmioWrite32 (ELISH_WDT_BITE, ELISH_WDT_TICKS);
  MmioWrite32 (ELISH_WDT_ENABLE, 1);
  MmioWrite32 (ELISH_WDT_RESET, 1);
  Enable = MmioRead32 (ELISH_WDT_ENABLE);
  Bark = MmioRead32 (ELISH_WDT_BARK);
  Bite = MmioRead32 (ELISH_WDT_BITE);
  Start = ELISH_WDT_COUNT (MmioRead32 (ELISH_WDT_STATUS));
  MicroSecondDelay (10000);
  End = ELISH_WDT_COUNT (MmioRead32 (ELISH_WDT_STATUS));
  AsciiSPrint (Record, sizeof (Record),
    "elish-hil run=%.16a mode=%a enable=%u bark=%u bite=%u counter=%u..%u\n",
    Token, Hang ? "hang" : "normal", Enable, Bark, Bite, Start, End);
  ElishHilLog (Record);
  DEBUG ((DEBUG_ERROR, "%a", Record));

  if (Enable != 1 || Bark != ELISH_WDT_TICKS || Bite != ELISH_WDT_TICKS || End <= Start) {
    MmioWrite32 (ELISH_WDT_ENABLE, 0);
    ElishHilLog ("elish-hil watchdog readback failed\n");
    return EFI_DEVICE_ERROR;
  }

  if (Hang) {
    ElishHilLog ("elish-hil fault=entry-spin\n");
  }

  ElishHilLog ("elish-hil stage=handoff\n");
  MmioWrite32 (ELISH_WDT_RESET, 1);
  return EFI_SUCCESS;
}

#endif

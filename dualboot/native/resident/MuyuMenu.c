// SPDX-License-Identifier: MIT
// The RAM image has no slot-writing code or persistent configuration.
#include "Internal.h"
#include <Protocol/AbsolutePointer.h>
#include "MuyuArt.h"
#include "MuyuFastboot.h"

#define W 1600
#define H 1068
#define LEFT 280
#define TOP 140
#define STEP_MS 50
#define BACKGROUND 0x10141D

typedef struct {
  UINTN Width, Height, X, Y;
  UINT32 *Canvas;
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
} SCREEN;

STATIC CONST UINT32 *CONST Timers[] = {
  Status0, Timer1, Timer2, Timer3, Timer4, Timer5, Timer6, Timer7,
  Timer8, Timer9, Timer10, Timer11, Timer12, Timer13, Timer14, Timer15
};
STATIC BOOLEAN FastbootConfirmed, ActionError;
STATIC MUYU_BUTTONS *Buttons;
STATIC UINT32 AtPrompt;
CONST CHAR8 *MuyuStage;
STATIC CHAR8 Detail[48], Check[48];

EFI_STATUS
MuyuFastboot (VOID)
{
  MuyuStage = "Fastboot";
  if (!FastbootConfirmed) return EFI_ACCESS_DENIED;
  FastbootConfirmed = FALSE;
  if (!MuyuHeld (Buttons, AtPrompt)) return EFI_ABORTED;
  // Same cold reset as Restart. The user keeps volume down held for ABL.
  gRT->ResetSystem (EfiResetCold, EFI_SUCCESS, 0, NULL);
  return EFI_DEVICE_ERROR;
}

VOID
MuyuReturned (UNIXNU_ENTRY *Entry, EFI_STATUS Status)
{
  VOID *Buffer = NULL;
  UINTN Size = 0;
  ActionError = Entry->Type == UniXNUEntryAction;
  Check[0] = 0;
  AsciiSPrint (Detail, sizeof (Detail), "%a: %r (%x)", MuyuStage, Status, (UINT32)Status);
  if (Entry->Type == UniXNUEntryLinux && Entry->Path != NULL && EFI_ERROR (Status)) {
    EFI_STATUS Read = UniXNUReadFile (Entry->Volume, Entry->Path, &Buffer, &Size);
    AsciiSPrint (Check, sizeof (Check), "Read: %r / %u", Read, (UINT32)Size);
    if (Buffer != NULL) FreePool (Buffer);
  }
  UniXNULog ("muyu: %a %a", Detail, Check);
}

STATIC VOID
Line (SCREEN *S, UINTN Y, CONST CHAR8 *Text)
{
  // Keep the two lines aligned. Leave the original left edge for short errors.
  // The 1040px strip has room for 37 glyphs with 444px left for the prompt.
  UINTN Length = AsciiStrLen (Text);
  UINTN Columns = MAX (AsciiStrLen (Detail), AsciiStrLen (Check));
  Columns = MIN (37, MAX (31, Columns));
  UINTN Start = LEFT + 540 - (Columns - 31) * 16;
  for (UINTN I = 0; I < 37 && I < Length; I++) {
    // Keep the status code or byte count visible even for very long messages.
    UINT8 C = (UINT8)Text[I];
    if (Length > 37 && I >= 19) {
      C = I < 22 ? '.' : (UINT8)Text[Length - (37 - I)];
    }
    CONST UINT8 *Glyph = gCaFontGlyphs[C >= 32 && C <= 126 ? C - 32 : '?' - 32];
    for (UINTN Row = 0; Row < UNIXNU_GLYPH_HEIGHT; Row++) {
      for (UINTN Col = 0; Col < UNIXNU_GLYPH_WIDTH; Col++) {
        if ((Glyph[Row] & (0x80 >> Col)) == 0) continue;
        UINT32 *P = S->Canvas + (Y + Row * 2) * W + Start + I * 16 + Col * 2;
        P[0] = P[1] = P[W] = P[W + 1] = 0xF4C28D;
      }
    }
  }
}

STATIC VOID
Stamp (SCREEN *S, CONST UINT32 *Art, UINTN X, UINTN Y)
{
  UINTN Width = *Art++, Height = *Art++;
  UINTN Remaining = 0;
  UINT32 Color = 0;
  for (UINTN Row = 0; Row < Height; Row++) {
    UINT32 *Dst = S->Canvas + (Y + Row) * W + X;
    for (UINTN Col = 0; Col < Width; Col++) {
      if (Remaining == 0) {
        UINT32 Word = *Art++;
        Remaining = Word >> 24;
        Color = Word & 0xFFFFFF;
      }
      *Dst++ = Color;
      Remaining--;
    }
  }
}

STATIC BOOLEAN
Show (SCREEN *S, UINTN Selected, CONST UINT32 *Status)
{
  Stamp (S, Header, LEFT, TOP);
  Stamp (S, Selected == 0 ? LinuxFocus : LinuxCard, LEFT, TOP + 211);
  Stamp (S, Selected == 4 ? GkiFocus : GkiCard, LEFT, TOP + 390);
  Stamp (S, Status, LEFT, TOP + 563);
  Stamp (S, Selected == 1 ? RestartFocus : RestartCard, LEFT, TOP + 661);
  Stamp (S, Selected == 2 ? PowerFocus : PowerCard, LEFT + 265, TOP + 661);
  Stamp (S, Status == Status4 ? HoldHint : Hint, LEFT, TOP + 788);
  Stamp (S, Selected == 3 ? FastbootFocus : FastbootCard, LEFT + 530, TOP + 661);
  Line (S, TOP + 564, Detail);
  Line (S, TOP + 603, Check);
  // Scale in strips, with bounded memory even on the native 3200 x 2136 panel.
  UINT32 *Strip = S->Canvas + W * H;
  for (UINTN Row = 0; Row < S->Height; Row += 32) {
    UINTN Rows = MIN (S->Height - Row, 32);
    for (UINTN I = 0; I < Rows; I++) {
      UINT32 *Src = S->Canvas + ((Row + I) * H / S->Height) * W;
      for (UINTN Col = 0; Col < S->Width; Col++) {
        Strip[I * S->Width + Col] = Src[Col * W / S->Width];
      }
    }
    if (EFI_ERROR (S->Gop->Blt (S->Gop, (VOID *)Strip, EfiBltBufferToVideo,
                                0, 0, S->X, S->Y + Row, S->Width, Rows, 0))) {
      return FALSE;
    }
  }
  return TRUE;
}

STATIC INTN
Tap (SCREEN *S, EFI_ABSOLUTE_POINTER_PROTOCOL *Touch, BOOLEAN *Held)
{
  EFI_ABSOLUTE_POINTER_STATE Pt;
  if (Touch == NULL || Touch->Mode == NULL ||
      EFI_ERROR (Touch->GetState (Touch, &Pt))) {
    return -1;
  }
  if ((Pt.ActiveButtons & EFI_ABSP_TouchActive) == 0) {
    *Held = FALSE;
    return -1;
  }
  if (*Held) {
    return -1;
  }
  *Held = TRUE;
  EFI_ABSOLUTE_POINTER_MODE *M = Touch->Mode;
  if (M->AbsoluteMaxX <= M->AbsoluteMinX || M->AbsoluteMaxY <= M->AbsoluteMinY ||
      Pt.CurrentX < M->AbsoluteMinX || Pt.CurrentX > M->AbsoluteMaxX ||
      Pt.CurrentY < M->AbsoluteMinY || Pt.CurrentY > M->AbsoluteMaxY ||
      M->AbsoluteMaxX > MAX_UINT32 || M->AbsoluteMaxY > MAX_UINT32) {
    return -1;
  }
  UINTN X = (Pt.CurrentX - M->AbsoluteMinX) * S->Gop->Mode->Info->HorizontalResolution /
            (M->AbsoluteMaxX - M->AbsoluteMinX);
  UINTN Y = (Pt.CurrentY - M->AbsoluteMinY) * S->Gop->Mode->Info->VerticalResolution /
            (M->AbsoluteMaxY - M->AbsoluteMinY);
  if (X < S->X || Y < S->Y || X >= S->X + S->Width || Y >= S->Y + S->Height) {
    return -1;
  }
  X = (X - S->X) * W / S->Width;
  Y = (Y - S->Y) * H / S->Height;
  if (Y >= TOP + 211 && Y < TOP + 367 && X >= LEFT && X < LEFT + 1040) return 0;
  if (Y >= TOP + 661 && Y < TOP + 743) {
    if (X >= LEFT && X < LEFT + 243) return 1;
    if (X >= LEFT + 265 && X < LEFT + 508) return 2;
    if (X >= LEFT + 530 && X < LEFT + 1040) return 3;
  }
  return -1;
}

// A different TOML must not silently reassign the display's action indices.
STATIC BOOLEAN
ValidMenu (UNIXNU_CONFIG *C)
{
  return C->EntryCount == 5 &&
    C->Entries[4].Type == UniXNUEntryLinux && C->Entries[4].Path != NULL &&
    C->Entries[4].Id && AsciiStrCmp (C->Entries[4].Id, "nativeA48") == 0 &&
    C->Entries[4].Volume == C->Entries[0].Volume &&
    C->Entries[0].Args == NULL && C->Entries[4].Args == NULL &&
    C->Entries[0].Initrd == NULL && C->Entries[4].Initrd == NULL &&
    C->Entries[0].Confirm == NULL && C->Entries[4].Confirm == NULL &&
    C->Entries[0].Dtb && C->Entries[4].Dtb &&
    StrCmp (C->Entries[4].Dtb, C->Entries[0].Dtb) == 0 &&
    StrCmp (C->Entries[4].Path, L"\\EFI\\muyu\\Image") == 0 &&
    C->Entries[0].Path && StrCmp (C->Entries[0].Path, C->Entries[4].Path) == 0 && C->DefaultIndex == 0 && C->Timeout == 15 &&
    C->Entries[0].Type == UniXNUEntryLinux && C->Entries[0].Path != NULL &&
    C->Entries[0].Dtb != NULL && C->Entries[0].Id != NULL &&
    AsciiStrCmp (C->Entries[0].Id, "omarchy") == 0 &&
    C->Entries[1].Type == UniXNUEntryAction && C->Entries[1].Action == UniXNUActionReset &&
    C->Entries[2].Type == UniXNUEntryAction && C->Entries[2].Action == UniXNUActionShutdown &&
    C->Entries[3].Type == UniXNUEntryAction && C->Entries[3].Action == UniXNUActionFastboot;
}

UINTN
MuyuMenu (UNIXNU_UI *Ui, UNIXNU_CONFIG *C, BOOLEAN Countdown)
{
  STATIC CONST UINTN Next[] = { 4, 2, 3, 0, 1 };
  STATIC CONST UINTN Prev[] = { 3, 4, 1, 2, 0 };
  SCREEN S = { 0 };
  UINT32 Bg = BACKGROUND;
  UINTN Selected = 0, Wait, Tick;
  BOOLEAN Confirm = FALSE, Held = FALSE;
  EFI_ABSOLUTE_POINTER_PROTOCOL *Touch = NULL;
  EFI_EVENT Timer;
  EFI_GUID ButtonsGuid = MUYU_BUTTONS_GUID;

  FastbootConfirmed = FALSE;
  Buttons = NULL;
  if (!ValidMenu (C) || Ui->Mode != UniXNUUiGraphics || !Ui->Gop ||
      Ui->Width < 640 || Ui->Height < 460 || Ui->Width > 8192 || Ui->Height > 8192) {
    return MAX_UINTN; // UniXNU text/fallback menu
  }
  S.Gop = Ui->Gop;
  S.Width = MIN ((UINTN)Ui->Width, (UINTN)Ui->Height * W / H);
  S.Height = S.Width * H / W;
  S.X = (Ui->Width - S.Width) / 2;
  S.Y = (Ui->Height - S.Height) / 2;
  S.Canvas = AllocatePool ((W * H + 32 * S.Width) * sizeof (UINT32));
  if (S.Canvas == NULL) return MAX_UINTN;
  SetMem32 (S.Canvas, W * H * sizeof (UINT32), Bg);
  S.Gop->Blt (S.Gop, (VOID *)&Bg, EfiBltVideoFill, 0, 0, 0, 0, Ui->Width, Ui->Height, 0);
  gBS->LocateProtocol (&gEfiAbsolutePointerProtocolGuid, NULL, (VOID **)&Touch);
  gBS->LocateProtocol (&ButtonsGuid, NULL, (VOID **)&Buttons);
  Wait = Countdown ? (UINTN)C->Timeout : 0;
  UniXNULog ("muyu: picker %ux%u timeout %u", Ui->Width, Ui->Height, (UINT32)Wait);
  if (!Show (&S, Selected, Countdown ? Timers[Wait] : (ActionError ? Status6 : Status2)) ||
      EFI_ERROR (gBS->CreateEvent (EVT_TIMER, TPL_CALLBACK, NULL, NULL, &Timer))) {
    FreePool (S.Canvas);
    return MAX_UINTN;
  }
  if (EFI_ERROR (gBS->SetTimer (Timer, TimerPeriodic, STEP_MS * 10000))) {
    gBS->CloseEvent (Timer);
    FreePool (S.Canvas);
    return MAX_UINTN;
  }
  Tick = 0;
  for (;;) {
    UINTN Index;
    EFI_INPUT_KEY Key = { 0 };
    if (EFI_ERROR (gBS->WaitForEvent (1, &Timer, &Index))) {
      Selected = MAX_UINTN;
      break;
    }
    INTN Pick = Tap (&S, Touch, &Held);
    if (gST->ConIn != NULL && EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
      ZeroMem (&Key, sizeof (Key));
    }
    if (Confirm && Selected == 3) {
      // Ignore the volume driver's down repeats. A new physical hold after
      // release is required. Enter, up, Esc or tapping another item cancels.
      if (Key.ScanCode == SCAN_UP || Key.ScanCode == SCAN_ESC ||
          Key.UnicodeChar == L'k' || Key.UnicodeChar == CHAR_CARRIAGE_RETURN ||
          Key.UnicodeChar == CHAR_LINEFEED || (Pick >= 0 && Pick != 3)) {
        Confirm = FALSE;
        Show (&S, Selected, Status0);
        UniXNULog ("muyu: cancel fastboot");
      } else if (MuyuHeld (Buttons, AtPrompt)) {
        break;
      }
      continue;
    }
    if (Key.ScanCode == SCAN_UP || Key.ScanCode == SCAN_DOWN ||
        Key.UnicodeChar == L'k' || Key.UnicodeChar == L'j' || Key.ScanCode == SCAN_ESC) {
      Wait = 0;
      Detail[0] = Check[0] = 0;
      if (Confirm && Selected == 4) {
        Selected = 0;
        UniXNULog ("muyu: cancel hyperos");
      } else if (!Confirm) {
        Selected = Key.ScanCode == SCAN_ESC ? 0 :
          ((Key.ScanCode == SCAN_UP || Key.UnicodeChar == L'k') ? Prev[Selected] : Next[Selected]);
      }
      Confirm = FALSE;
      Show (&S, Selected, Status0);
      UniXNULog ("muyu: selected %u", (UINT32)Selected);
    } else if (Pick >= 0 || Key.UnicodeChar == CHAR_CARRIAGE_RETURN ||
               Key.UnicodeChar == CHAR_LINEFEED) {
      Wait = 0;
      if (Pick >= 0 && (UINTN)Pick != Selected) {
        Confirm = FALSE;
        Selected = (UINTN)Pick;
      }
      if (Selected == 0 || Confirm) break;
      if (Selected == 3) AtPrompt = Buttons ? Buttons->Released : 0;
      Confirm = Show (&S, Selected, Selected == 3 ? Status4 : (Selected == 4 ? GkiConfirm : Status3));
      if (!Confirm) continue;
      UniXNULog ("muyu: confirm %u", (UINT32)Selected);
    } else if (Wait > 0 && ++Tick == 1000 / STEP_MS) {
      Tick = 0;
      if (--Wait == 0) break;
      Show (&S, Selected, Timers[Wait]);
    }
  }
  gBS->CloseEvent (Timer);
  if (Selected == 4 && (!Confirm || !Show (&S, 4, GkiStart))) Selected = MAX_UINTN;
  if (Selected == 0) Show (&S, Selected, Status1);
  if (Selected == 3 && Confirm) {
    FastbootConfirmed = Show (&S, Selected, Status5);
  }
  FreePool (S.Canvas);
  UniXNULog ("muyu: start %u", (UINT32)Selected);
  return Selected;
}

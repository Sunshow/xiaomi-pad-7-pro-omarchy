"""Apply the RAM / 05 diagnostic overlay to a disposable copy of RAM / 04."""
# SPDX-License-Identifier: MIT
from pathlib import Path


def change(file, *edits):
    p = Path(file)
    src = p.with_name(p.name + ".ram04")
    if not src.exists():
        src.write_bytes(p.read_bytes())
    text = src.read_text()
    for before, after in edits:
        if text.count(before) != 1:
            raise ValueError(file + " unexpected context " + before)
        text = text.replace(before, after)
    p.write_text(text)


change("MuyuBoot.S", (".text\n", '.section .text.entry,"ax"\n.global start\n'),
       ("payload:\n", ".extern payload\n"), ("safe:\n", """safe:
    // Run the reader on a stack inside this kernel image, before either copy.
    mov     x19, x0
    mov     x20, sp
    mov     x21, x1
    mov     x22, x3
    mov     x23, x4
    mov     sp, x1
    mov     x1, x2
    ldr     x2, [x1, #16]
    mov     x3, x4
    bl      diagnose
    mov     sp, x20
    mov     x0, x19
    mov     x1, x21
    mov     x3, x22
    mov     x4, x23
"""))
change("art.py", ('"RAM   /   04"', '"RAM   /   05"'))
change("MuyuMenu.c", ("STATIC CHAR8 Detail[48]", """STATIC CHAR8 State[40], Slots[40];

STATIC VOID
ReadReport (EFI_HANDLE Volume)
{
  VOID *Data = NULL;
  UINTN Size = 0;
  AsciiSPrint (State, sizeof (State), "FDT ?   RD ?   MAP ??");
  Slots[0] = 0;
  EFI_STATUS Status = UniXNUReadFile (Volume, L"\\\\EFI\\\\muyu\\\\diag.bin", &Data, &Size);
  if (!EFI_ERROR (Status) && Size == 16 && Data != NULL &&
      CompareMem (Data, "MUYU05__", 8) == 0 && CompareMem ((UINT8 *)Data + 8, "PENDING!", 8) != 0) {
    UINT8 *R = (UINT8 *)Data + 8;
    AsciiSPrint (State, sizeof (State), "FDT %c   RD %c %uM   MAP %02x", R[0], R[1], R[7], R[6]);
    AsciiSPrint (Slots, sizeof (Slots), "DT %c   CMD %c   CFG %c   ALL %c", R[2], R[3], R[4], R[5]);
  }
  if (Data != NULL) FreePool (Data);
  UniXNULog ("muyu: report %a | %a", State, Slots);
}

STATIC CHAR8 Detail[48]"""),
       ("  Stamp (S, Header, LEFT, TOP);", """  Stamp (S, Header, LEFT, TOP);
  Line (S, TOP + 80, State);
  Line (S, TOP + 120, Slots);"""),
       ("  S.Gop = Ui->Gop;", """  ReadReport (C->Entries[0].Volume);
  S.Gop = Ui->Gop;"""))
change("pack.py", ('FILES = {"unixnu.toml":', 'FILES = {"diag.bin": "muyu/diag.bin", "unixnu.toml":'),
       ("    stub = Path(", """    Path("diag.bin").write_bytes(b"MUYU05__PENDING!")
    stub = Path("""),
       ('        size = len(stub)', '''        marker = b"MUYU05__PENDING!"
        first = payload.index(marker)
        require(payload.count(marker) == 1 and first < MB and first % 512 == 0, "report sector")
        print("report sector", first // 512)
        size = len(stub)'''))
change("build.sh", ("clang --target=aarch64-linux-gnu -c MuyuBoot.S -o MuyuBoot.o\nllvm-objcopy -O binary --only-section=.text MuyuBoot.o MuyuBoot.bin",
                    "bash link.sh"))

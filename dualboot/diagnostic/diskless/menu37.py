# SPDX-License-Identifier: MIT
"""Build a temporary five-entry menu on an isolated, pinned RAM / 04 source copy."""
from pathlib import Path
from hashlib import sha256
import subprocess
import sys

def pinned(name, pin):
    p = Path(name)
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest() != pin:
        raise ValueError(name)
    return p.read_text()


def change(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old, new)


if (not Path("/.dockerenv").exists() or Path.cwd().name != "dual" or
    not Path.cwd().parent.name.startswith("bundle-m37.") or Path("/tmp") not in Path.cwd().parents
    or Path("project").resolve() != Path.cwd()/"project"):
    raise SystemExit("isolated build directory required")
lib = Path("project/UniXNUPkg/Library/UniXNULib")
main = pinned(lib/"Main.c","19835965bb21e17178dcfda1b208ea4c0af1150e9308ce743546e5627bcf476c")
menu = pinned(lib/"MuyuMenu.c","c14d2812e9525202c4e287310b932ffee92260475c7cd8ee4815ee017fc2b41d")
cfg = pinned("unixnu.toml","aa3894dfe41f168154576a1e70591b2f689ea052772e4449bba95ef6905019ac")
art = pinned("art.py","552afa426c5f06e3557bd9ac08bfb1e4b7bc0b3b97daa08aee331d805353b008")
pinned("fit-errors.patch","41e0ea867a6aec9397a94349a7f41b266aadaea7e01f9115a8916ed79a0eca39")
path = Path("project/Platforms/Xiaomi/muyuPkg/Library/MemoryMapLib/MemoryMapLib.c")
mapping = pinned(path,"915772fb8ab764bfad603e5788e36e61081449e6ae1ae16b45a9f2dd2e500288")
mapping = change(mapping,
    '  {"DXE_Heap",            0xB1000000, 0x17000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},',
    '''  {"MuyuLow",             0xB1000000, 0x05000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},
  {"MuyuOriginal",        0xB6000000, 0x02000000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},
  {"DXE_Heap",            0xB8000000, 0x10000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,   WRITE_BACK_XN},''')
path.write_text(mapping)
art = art[:art.index('\nasset("", 1040, 156)\n')] + '''
for active in [False, True]:
    col = "#a7cdff"
    asset("", 1040, 156)
    pen.rounded_rectangle((0, 0, 1039, 155), radius=25, fill="#182e4c" if active else PAPER,
                          outline=col if active else EDGE, width=3)
    pen.rounded_rectangle((36, 34, 124, 122), radius=21, fill=col)
    pen.ellipse((55, 53, 105, 103), outline=DARK, width=5)
    pen.arc((45, 68, 115, 88), 175, 365, DARK, width=4)
    draw("原厂内核测试", (158, 53), 38, INK, True)
    draw("不载入 HyperOS，测试后自动重启", (159, 105), 24, col if active else SUB)
    draw("仅内存", (939, 78), 23, col if active else SUB, anchor="rm")
    pen.line([(970, 64), (984, 78), (970, 92)], col if active else EDGE, width=4)
    save("GkiFocus" if active else "GkiCard")
asset("", 1040, 80)
draw("再按电源键测试，音量键取消", (0, 37), 26, "#a7cdff")
save("GkiConfirm")
asset("", 1040, 80)
draw("正在检查启动条件…", (0, 37), 26, "#a7cdff")
save("GkiStart")
''' + art[art.index("for title, shutdown"):]
art = change(art, "RAM   /   04", "RAM   /   37")
art = change(art, "启动失败，请用音量键选择重启", "启动失败，请重新选择")
Path("art37.py").write_text(art)
subprocess.run([sys.executable,"-IB","art37.py"],check=True)
(lib/"MuyuArt.h").write_bytes(Path("MuyuArt.h").read_bytes())
# Never take options from TOML. Only a confirmed fifth selection sets the
# private flag on the one boot copy. Both entries use the same verified app.
Path("ram37.toml").write_text(cfg+'''
[[entry]]
id = "diskless37"
title = "GKI RAM test"
type = "linux"
path = "/EFI/muyu/Image"
dtb = "/EFI/muyu/muyu.dtb"
''')
main = change(main, "    Index  = UniXNUMenuRun (&Ui, &Config, Countdown);", """
    extern UINTN MuyuMenu (UNIXNU_UI *, UNIXNU_CONFIG *, BOOLEAN);
    Index = MuyuMenu (&Ui, &Config, Countdown);
    if (Index >= Config.EntryCount) return EFI_UNSUPPORTED;""")
main = change(main, "    BootCopy = *Entry;",'''    BootCopy = *Entry;
    if (Index == 4) BootCopy.Args = L"muyu.diskless37";''')
menu = change(menu,"Stamp (S, AndroidLocked,", "Stamp (S, Selected == 4 ? GkiFocus : GkiCard,")
menu = change(menu,"C->EntryCount == 4",r'''C->EntryCount == 5 &&
    C->Entries[4].Type == UniXNUEntryLinux && C->Entries[4].Path != NULL &&
    C->Entries[4].Id && AsciiStrCmp (C->Entries[4].Id, "diskless37") == 0 &&
    C->Entries[4].Volume == C->Entries[0].Volume &&
    C->Entries[0].Args == NULL && C->Entries[4].Args == NULL &&
    C->Entries[0].Initrd == NULL && C->Entries[4].Initrd == NULL &&
    C->Entries[0].Confirm == NULL && C->Entries[4].Confirm == NULL &&
    C->Entries[0].Dtb && C->Entries[4].Dtb &&
    StrCmp (C->Entries[4].Dtb, C->Entries[0].Dtb) == 0 &&
    StrCmp (C->Entries[4].Path, L"\\EFI\\muyu\\Image") == 0 &&
    C->Entries[0].Path && StrCmp (C->Entries[0].Path, C->Entries[4].Path) == 0''')
menu = change(menu,"  SCREEN S = { 0 };",'''  STATIC CONST UINTN Next[] = { 4, 2, 3, 0, 1 };
  STATIC CONST UINTN Prev[] = { 3, 4, 1, 2, 0 };
  SCREEN S = { 0 };''')
menu = change(menu,"      if (!Confirm) {",'''      if (Confirm && Selected == 4) {
        Selected = 0;
        UniXNULog ("muyu: cancel diskless");
      } else if (!Confirm) {''')
menu = change(menu,"(Selected + ((Key.ScanCode == SCAN_UP || Key.UnicodeChar == L'k') ? 3 : 1)) % 4",
              "((Key.ScanCode == SCAN_UP || Key.UnicodeChar == L'k') ? Prev[Selected] : Next[Selected])")
menu = change(menu,"Selected == 3 ? Status4 : Status3",
              "Selected == 3 ? Status4 : (Selected == 4 ? GkiConfirm : Status3)")
menu = change(menu,"  if (Selected == 0) Show",'''  if (Selected == 4 && (!Confirm || !Show (&S, 4, GkiStart))) Selected = MAX_UINTN;
  if (Selected == 0) Show''')
# No touch target for this diagnostic. Clear stale error text when moving off a failure.
menu = change(menu,"      Wait = 0;\n      if (Confirm && Selected == 4)", """      Wait = 0;
      Detail[0] = Check[0] = 0;
      if (Confirm && Selected == 4)""")
(lib/"Main.c").write_text(main)
(lib/"MuyuMenu.c").write_text(menu)
with open("fit-errors.patch","rb") as f:
    subprocess.run(["patch","-F","0","-p1"],cwd=lib,stdin=f,check=True)
for p in [path, lib/"Main.c", lib/"MuyuMenu.c", lib/"MuyuArt.h", Path("ram37.toml")]:
    print(sha256(p.read_bytes()).hexdigest(),p)

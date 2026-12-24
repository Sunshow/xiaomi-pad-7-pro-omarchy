# SPDX-License-Identifier: MIT
"""QEMU only. Extend a private RAM / 04 source copy with the diskless GKI test."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys


def read(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest or path.is_symlink():
        raise ValueError(path)
    return data.decode()


def once(data, marker, new):
    if data.count(marker) != 1:
        raise ValueError(marker)
    return data.replace(marker, new)


def make_art():
    art = read(Path("art.py"), "552afa426c5f06e3557bd9ac08bfb1e4b7bc0b3b97daa08aee331d805353b008")
    start = art.index('\nasset("", 1040, 156)\n')
    end = art.index('for title, shutdown', start)
    art = art[:start] + '''
for active in [False, True]:
    blue = "#a7cdff"
    asset("", 1040, 156)
    pen.rounded_rectangle((0, 0, 1039, 155), radius=25, fill="#182e4c" if active else PAPER,
                          outline=blue if active else EDGE, width=3)
    pen.rounded_rectangle((36, 34, 124, 122), radius=21, fill=blue)
    pen.ellipse((55, 53, 105, 103), outline=DARK, width=5)
    pen.arc((45, 68, 115, 88), 175, 365, DARK, width=4)
    draw("Android", (158, 53), 38, INK, True)
    draw("原厂内核   /   模拟 A 槽", (159, 105), 24, blue if active else SUB)
    draw("仅测试", (939, 78), 23, blue if active else SUB, anchor="rm")
    pen.line([(970, 64), (984, 78), (970, 92)], blue if active else EDGE, width=4)
    save("GkiFocus" if active else "GkiCard")
asset("", 1040, 80)
draw("再按电源键启动测试，音量键取消", (0, 37), 26, "#a7cdff")
save("GkiConfirm")
asset("", 1040, 80)
draw("正在启动 Android 测试内核…", (0, 37), 26, "#a7cdff")
save("GkiStart")
''' + art[end:]
    art = once(art, "RAM   /   04", "QEMU   /   01")
    art = once(art, "Arch Linux ARM   /   B 槽", "Arch Linux ARM   /   模拟 B 槽")
    art = once(art, "进入 Fastboot 请在重启时按住音量下键", "虚拟机测试   ·   不连接平板存储")
    art = once(art, "启动失败，请用音量键选择重启", "启动失败，请重新选择")
    art = once(art, "MUYU    /    UniXNU", "UniXNU    /    虚拟机")
    Path("lab_art.py").write_text(art)
    subprocess.run([sys.executable, "-IB", "lab_art.py"], check=True)


def apply():
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents and Path("project").resolve().parent == Path.cwd()):
        raise SystemExit("isolated copy required")
    lib = Path("project/UniXNUPkg/Library/UniXNULib")
    if lib.resolve() != Path.cwd()/lib:
        raise ValueError(lib)
    main = read(lib/"Main.c", "19835965bb21e17178dcfda1b208ea4c0af1150e9308ce743546e5627bcf476c")
    menu = read(lib/"MuyuMenu.c", "c14d2812e9525202c4e287310b932ffee92260475c7cd8ee4815ee017fc2b41d")
    cfg = read(Path("unixnu.toml"), "aa3894dfe41f168154576a1e70591b2f689ea052772e4449bba95ef6905019ac")
    make_art()
    Path("lab.toml").write_text(cfg + '''
[[entry]]
id = "gki-lab"
title = "Android GKI (QEMU only)"
type = "linux"
path = "/EFI/muyu/Lab.efi"
dtb = "/EFI/muyu/muyu.dtb"
''')
    # No fallback text picker for an unintended configuration or missing panel.
    main = once(main, '  gBS->SetWatchdogTimer (0, 0, 0, NULL);\n  UniXNULogInit ();', '''
  if (gST->FirmwareVendor == NULL ||
      StrCmp (gST->FirmwareVendor, L"Ubuntu distribution of EDK II") != 0)
    return EFI_UNSUPPORTED;
  gBS->SetWatchdogTimer (0, 0, 0, NULL);
  UniXNULogInit ();''')
    main = once(main, '    Index  = UniXNUMenuRun (&Ui, &Config, Countdown);', '''
    extern UINTN MuyuMenu (UNIXNU_UI *, UNIXNU_CONFIG *, BOOLEAN);
    Index = MuyuMenu (&Ui, &Config, Countdown);
    if (Index >= Config.EntryCount) return EFI_UNSUPPORTED;''')
    menu = once(menu, "Stamp (S, AndroidLocked,", "Stamp (S, Selected == 4 ? GkiFocus : GkiCard,")
    menu = once(menu, "  if (Y >= TOP + 661", """  if (Y >= TOP + 390 && Y < TOP + 546 && X >= LEFT && X < LEFT + 1040) return 4;
  if (Y >= TOP + 661""")
    menu = once(menu, "C->EntryCount == 4", """C->EntryCount == 5 &&
    C->Entries[4].Type == UniXNUEntryLinux && C->Entries[4].Path != NULL &&
    C->Entries[4].Dtb != NULL && C->Entries[4].Id != NULL &&
    AsciiStrCmp (C->Entries[4].Id, "gki-lab") == 0 &&
    C->Entries[4].Volume == C->Entries[0].Volume &&
    StrCmp (C->Entries[4].Path, L"\\\\EFI\\\\muyu\\\\Lab.efi") == 0 &&
    C->Entries[0].Path != NULL && StrCmp (C->Entries[0].Path, L"\\\\EFI\\\\muyu\\\\Image") == 0""")
    menu = once(menu, "  SCREEN S = { 0 };", """  STATIC CONST UINTN Next[] = { 4, 2, 3, 0, 1 };
  STATIC CONST UINTN Prev[] = { 3, 4, 1, 2, 0 };
  SCREEN S = { 0 };""")
    menu = once(menu, "      if (!Confirm) {", """      if (Confirm && Selected == 4) {
        Selected = 0;
        UniXNULog ("muyu: cancel gki");
      } else if (!Confirm) {""")
    menu = once(menu, "(Selected + ((Key.ScanCode == SCAN_UP || Key.UnicodeChar == L'k') ? 3 : 1)) % 4",
                "((Key.ScanCode == SCAN_UP || Key.UnicodeChar == L'k') ? Prev[Selected] : Next[Selected])")
    menu = once(menu, "Selected == 3 ? Status4 : Status3",
                "Selected == 3 ? Status4 : (Selected == 4 ? GkiConfirm : Status3)")
    menu = once(menu, "  if (Selected == 0) Show", """  if (Selected == 4 && (!Confirm || !Show (&S, 4, GkiStart))) Selected = MAX_UINTN;
  if (Selected == 0) Show""")
    (lib/"MuyuArt.h").write_bytes(Path("MuyuArt.h").read_bytes())
    (lib/"Main.c").write_text(main)
    (lib/"MuyuMenu.c").write_text(menu)


if __name__ == "__main__":
    apply()

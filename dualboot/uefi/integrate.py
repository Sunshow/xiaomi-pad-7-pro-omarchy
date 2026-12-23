"""Integrate the menu into an isolated copy of the pinned muyuPkg and UniXNUPkg."""
import re
from pathlib import Path
import shutil

root = Path("/project")
pkg = root / "Platforms/Xiaomi/muyuPkg"
uni = root / "UniXNUPkg"
lib = uni / "Library/UniXNULib"
keys = root / "Platforms/Xiaomi/shengPkg/Drivers/ShengKeyInputDxe"


def edit(path, transform):
    backup = path.with_name(path.name + ".original")
    if not backup.exists():
        shutil.copyfile(path, backup)
    path.write_text(transform(backup.read_text()))


def change(text, before, after):
    if text.count(before) != 1:
        raise ValueError("unexpected upstream context: " + before)
    return text.replace(before, after)


components = [
    "UniXNUPkg/Application/UniXNU/UniXNU.inf",
    "UniXNUPkg/Driver/UniXNUDxe/UniXNUDxe.inf",
    "UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf",
    "shengPkg/Drivers/ShengKeyInputDxe/ShengKeyInputDxe.inf",
]


def platform(s):
    s = change(s, "0xA760D000", "0xB060D000")
    return s + "\n" + "".join("  " + item + "\n" for item in components) + """
[LibraryClasses]
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf
  FdtLib|MdePkg/Library/BaseFdtLib/BaseFdtLib.inf

[LibraryClasses.common.SEC]
  DebugLib|MdePkg/Library/BaseDebugLibSerialPort/BaseDebugLibSerialPort.inf
"""


def volume(s):
    s = change(s, "  !include Include/RAW.inc", "\n".join("  INF " + item for item in components))
    return "".join(line for line in s.splitlines(True) if not any(
        x in line for x in ("RamManagerDxe", "IortDtDxe", "QcomPkg/Extra.fdf.inc", "SmBiosTableDxe")))


def drivers(s):
    # No UFS, vendor binaries, external storage, USB mass storage or firmware updates.
    return "".join(line for line in s.splitlines(True) if not any(
        x in line for x in ("Binaries/", "UsbMassStorageDxe", "IortDtDxe", "CapsuleRuntimeDxe")))


def memory(s):
    # 0xa7000000..0xa73fffff belongs to Linux ramoops. Relocate the FD, stack,
    # auxiliary regions and heap. Keep clear of the observed 0xa8000000 kernel.
    s = re.sub(r"0xA7([0-9A-F]{6})", r"0xB0\1", s)
    s = change(s, "0xA8000000, 0x1BA00000", "0xB1000000, 0x17000000")
    s = change(s, '  {"Display_Demura"', '''  {"MuyuPayload",         0xC8000000, 0x04000000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},
  {"Display_Demura"''')
    regions = [(int(a, 16), int(b, 16), name) for name, a, b in
               re.findall(r'\{"([^"]+)",\s*(0x[0-9A-F]+), (0x[0-9A-F]+)', s)]
    ram = sorted(x for x in regions if x[0] >= 0x80000000)
    for (base, size, name), (next_base, _, other) in zip(ram, ram[1:]):
        if base + size > next_base:
            raise ValueError("overlap: " + name + "/" + other)
    if (0xB0100000, 0x300000, "UEFI_FD") not in ram:
        raise ValueError("FD mismatch")
    return s


def ramdisk(s):
    # A single raw read-only FAT. Keep the upstream BlockIo range checks and
    # write protection. Remove the compressed path and fallback to the ABL DTB.
    s = s[:s.index("// Mu-Silicium SEC")] + s[s.index("#define RAM_BLOCK_SIZE"):]
    s = s[:s.index("STATIC EFI_DECOMPRESS_PROTOCOL")] + s[s.index("STATIC\nEFI_STATUS\nEFIAPI\nRamBlockReset"):]
    s = s[:s.index("  if (mDecompress != NULL)")] + """  CopyMem (Buffer, mRamBase + Lba * RAM_BLOCK_SIZE, BufferSize);
  return EFI_SUCCESS;
}

""" + s[s.index("STATIC\nEFI_STATUS\nEFIAPI\nRamBlockWrite"):]
    entry = s[s.index("EFI_STATUS\nEFIAPI\nUniXNURamDiskDxeEntry ("):s.index("  EFI_HOB_GUID_TYPE  *Hob;")]
    prefix = s[:s.index("STATIC\nVOID\nPublishInitrd")]
    install = s[s.index("  mMedia.MediaId"):s.index('  DEBUG ((DEBUG_ERROR, "UNIXNURAMDISK: initrd block device')]
    return prefix + entry + """  CONST UINT64 *Mailbox = (CONST UINT64 *)(UINTN)0xB00FF000ULL;
  EFI_STATUS Status;
  EFI_HANDLE Handle;
  if (Mailbox[0] != 0x314B44524E584E55ULL || Mailbox[1] != 0xC8000000ULL ||
      Mailbox[2] != 0x3CD0000ULL) return EFI_NOT_FOUND;
  mRamBase = (UINT8 *)(UINTN)Mailbox[1];
  if (ReadUnaligned16 ((UINT16 *)(mRamBase + 510)) != 0xAA55 ||
      ReadUnaligned32 ((UINT32 *)(mRamBase + 32)) != Mailbox[2] / RAM_BLOCK_SIZE ||
      CompareMem (mRamBase + 54, "FAT16   ", 8) != 0) return EFI_VOLUME_CORRUPTED;
""" + change(install, "mLogicalBytes / RAM_BLOCK_SIZE", "Mailbox[2] / RAM_BLOCK_SIZE") + """  return Status;
}
"""


def boot(s):
    # The tablet has no serial console in this image. Preserve the failed
    # operation and status until the next selection, without retrying the boot.
    for marker, label in [
        ("  Status = UniXNUPrepareDeviceTree", "DTB"),
        ("  Path = UniXNUResolveImagePath", "Path"),
        ("  Status = gBS->LoadImage", "LoadImage"),
        ("  Status       = gBS->StartImage", "StartImage"),
    ]:
        s = change(s, marker, '  MuyuStage = "' + label + '";\n' + marker)
    return change(s, "    case UniXNUActionReset:", """    case UniXNUActionFastboot:
      return MuyuFastboot ();
    case UniXNUActionReset:""")


def buttons(s):
    # Observe the existing key samples. No new MMIO and no reboot-reason write.
    s = change(s, "#define POLL_MS         20", """#include "MuyuFastboot.h"
#define POLL_MS MUYU_POLL_MS
STATIC EFI_GUID mButtonsGuid = MUYU_BUTTONS_GUID;
STATIC MUYU_BUTTONS mButtons;""")
    s = change(s, "    if (++mFailures", "    MuyuSample (&mButtons, 0, 0);\n    if (++mFailures")
    s = change(s, "  mFailures = 0;", """  MuyuSample (&mButtons, Pressed == 0, Pressed == SK_KEY_VOLDOWN);
  mFailures = 0;""")
    return change(s, "                    &mInput,", """                    &mInput,
                    &mButtonsGuid,
                    &mButtons,""")


def main(s):
    marker = "    Status = UniXNUBootEntry (ImageHandle, &Config, &BootCopy);"
    return change(s, marker, '''    MuyuStage = "Entry";
''' + marker + '''
    MuyuReturned (&BootCopy, Status);''')


def menu(s):
    start = s.index("UniXNUMenuRun (")
    pos = s.index("\n{", start) + 2
    return (s[:pos] + """
  extern UINTN MuyuMenu (UNIXNU_UI *, UNIXNU_CONFIG *, BOOLEAN);
  UINTN Result = MuyuMenu (Ui, Config, Countdown);
  if (Result != MAX_UINTN) return Result;
""" + s[pos:])


edit(pkg / "muyu.dsc", platform)
edit(pkg / "muyu.fdf", volume)
for name in ("APRIORI.inc", "DXE.inc"):
    edit(pkg / "Include" / name, drivers)
edit(pkg / "Library/MemoryMapLib/MemoryMapLib.c", memory)
edit(uni / "Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.c", ramdisk)
edit(lib / "Config.c", lambda s: change(s, '    if (AsciiStrCmp (Action, "reset") == 0) {', '''
    if (AsciiStrCmp (Action, "fastboot") == 0) {
      Entry->Action = UniXNUActionFastboot;
    } else if (AsciiStrCmp (Action, "reset") == 0) {'''))
edit(lib / "Internal.h", lambda s: change(s, "  UniXNUActionTools\n",
     "  UniXNUActionTools,\n  UniXNUActionFastboot\n") + """
extern CONST CHAR8 *MuyuStage;
EFI_STATUS MuyuFastboot (VOID);
VOID MuyuReturned (UNIXNU_ENTRY *Entry, EFI_STATUS Status);
""")
edit(lib / "Boot.c", boot)
edit(lib / "Main.c", main)
edit(lib / "Menu.c", menu)
edit(keys / "ShengKeyInputDxe.c", buttons)
shutil.copyfile("MuyuFastboot.h", keys / "MuyuFastboot.h")
edit(lib / "UniXNULib.inf", lambda s: change(change(s, "  Menu.c\n", "  Menu.c\n  MuyuMenu.c\n"),
     "[Protocols]", "[Protocols]\n  gEfiAbsolutePointerProtocolGuid ## SOMETIMES_CONSUMES"))
for name in ("MuyuMenu.c", "MuyuArt.h", "MuyuFastboot.h"):
    shutil.copyfile(name, lib / name)

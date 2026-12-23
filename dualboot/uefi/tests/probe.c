// SPDX-License-Identifier: MIT
// QEMU only. Check the device tree passed by the actual UniXNU Linux loader.
#include <Uefi.h>
#include <Guid/Fdt.h>

EFI_STATUS EFIAPI Probe (EFI_HANDLE Image, EFI_SYSTEM_TABLE *ST)
{
  EFI_GUID Guid = FDT_TABLE_GUID;
  for (UINTN I = 0; I < ST->NumberOfTableEntries; I++) {
    EFI_CONFIGURATION_TABLE *T = ST->ConfigurationTable + I;
    UINTN J;
    for (J = 0; J < sizeof (Guid); J++) {
      if (((UINT8 *)&T->VendorGuid)[J] != ((UINT8 *)&Guid)[J]) break;
    }
    if (J != sizeof (Guid)) continue;
    UINT8 *P = T->VendorTable;
    if (!P || P[0] != 0xd0 || P[1] != 0x0d || P[2] != 0xfe || P[3] != 0xed) break;
    UINT32 Size = (UINT32)P[4]<<24 | (UINT32)P[5]<<16 | (UINT32)P[6]<<8 | P[7];
    CONST CHAR8 Name[] = "xiaomi,muyu";
    for (UINT32 Off = 40; Off + sizeof(Name) <= Size && Off < 100000; Off++) {
      for (J = 0; J < sizeof(Name) && P[Off + J] == Name[J]; J++) {}
      if (J == sizeof(Name)) return EFI_SUCCESS;
    }
  }
  return EFI_COMPROMISED_DATA;
}

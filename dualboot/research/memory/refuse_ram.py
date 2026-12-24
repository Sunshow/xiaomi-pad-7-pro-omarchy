# SPDX-License-Identifier: MIT
"""Virtual-only failures before the arm64 handoff. Never call ExitBootServices here."""
from pathlib import Path
import subprocess
import sys

from efi_ram import AUDIT, compile_lab, inputs
from recovery import digest, once

BLOCK = {"busy-image": "VM_KERNEL", "busy-rd": "VM_SYSTEM", "busy-tree": "VM_FDT"}
CASES = (*BLOCK, "image-crc", "bad-pair", "short-map")
CLEAN = r'''    if (rc != EXPECTED || !fixture_matches()) unsafe_return();
    const UINT64 place[] = {VM_KERNEL, VM_SYSTEM, VM_FDT};
    const UINTN need[] = {VM_SPAN >> 12, EFI_SIZE_TO_PAGES(VM_N), 512};
    for (UINTN i = 0; i < 3; ++i) {
        EFI_PHYSICAL_ADDRESS slot = place[i];
        if (EFI_ERROR(bs->AllocatePages(AllocateAddress, EfiLoaderData, need[i], &slot)) ||
            slot != place[i]) unsafe_return();
    }
    for (UINTN i = 0; i < 3; ++i)
        if (EFI_ERROR(bs->FreePages(place[i], need[i]))) unsafe_return();
    note("vm-map: LABEL, input B intact and all three ranges reclaimed\r\n");
'''
AFTER = r'''            wait("vm: native reservations released")
            wait("vm-map: LABEL, input B intact and all three ranges reclaimed")
            wait("vm: scratch released")
            wait("muyu: StartImage:")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            linux()
            data = serial.read_bytes()
            require(b"vm: arm64 Image handoff" not in data and b"MUYU-STAGE" not in data and
                    b"Kernel panic" not in data and data.count(b"muyu: picker ") == 2, "unexpected takeover")
            print("PASS LABEL before exit -> menu -> #M23 /init")
'''


def build(label):
    if label not in CASES:
        raise ValueError(label)
    out, _, _ = inputs(label)
    src = Path("vm-memory/native-full/dual")
    for f, pin in [("synthetic.c", "25a94e2421923a1ff3454681c40215f169d7cd60137e92f2a8f09e18a002a367"),
                   ("run.py", "65dc9c3bce3bf34194a73ae89cfc80f41461d3ea0762eb3d11dc693fac295820"),
                   ("virt.dtb", AUDIT["virt.dtb"])]:
        if digest(src/f) != pin:
            raise ValueError(f)
    code = (src/"synthetic.c").read_text()
    # End the lab before ownership transfer, even if a test doesn't fail as
    # expected. Retain the actual GetMemoryMap call and rollback routine.
    a = code.index("    rc = bs->ExitBootServices(")
    b = code.index("static EFI_STATUS launch", a)
    code = code[:a] + "    (void)self;\n    return EFI_ABORTED;\n}\n\n" + code[b:]
    a = code.index("    if (!st->ConIn")
    b = code.index("    rc = finish(self);", a)
    code = code[:a] + "    (void)st;\n" + code[b:]
    before = after = ""
    expected = "EFI_COMPROMISED_DATA"
    if label in BLOCK:
        expected = "EFI_NOT_FOUND"
        before = f'''    EFI_PHYSICAL_ADDRESS block = {BLOCK[label]};
    if (EFI_ERROR(bs->AllocatePages(AllocateAddress, EfiLoaderData, 1, &block))) unsafe_return();
'''
        after = "    if (EFI_ERROR(bs->FreePages(block, 1))) unsafe_return();\n"
    elif label == "image-crc":
        hook = "    bs->CopyMem((VOID *)VM_KERNEL, (VOID *)raw, VM_SIZE);"
        code = once(code, hook, hook+"\n    ((UINT8 *)VM_KERNEL)[VM_SIZE-1] ^= 1;")
    elif label == "bad-pair":
        code = once(code, "original, VM_N, VM_SYSTEM)", "original, VM_N-1, VM_SYSTEM)")
    elif label == "short-map":
        expected = "EFI_BUFFER_TOO_SMALL"
        code = once(code, "UINTN size = sizeof(memory_map), key", "UINTN size = 1, key")
    call = "    rc = launch(st, self, child);\n"
    code = once(code, call, before+call+after+CLEAN.replace("EXPECTED", expected).replace("LABEL", label))
    if "bs->ExitBootServices(" in code:
        raise ValueError("handoff")
    (out/"synthetic.c").write_text(code)
    compile_lab(out)
    script = once((src/"run.py").read_text(), "571664305400f0ffe970c7bc0aa1685281ccb1595cc9160590c2384816a10fb9",
                  digest(out/"synthetic.efi"))
    a = script.index('            wait("vm: separate A input')
    b = script.index("        finally:", a)
    (out/"run.py").write_text(script[:a]+AFTER.replace("LABEL", label)+script[b:])
    return out


if __name__ == "__main__":
    name, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(name), check=True, timeout=105)

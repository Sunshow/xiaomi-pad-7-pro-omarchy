# SPDX-License-Identifier: MIT
"""Replay the six original aborts plus copy damage in the 5 GiB VM."""
import ast
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys

from menu import check, once, pin, compile_app


def cases():
    source = pin(Path("refuse_ram.py"), "386370fe0e21d04edcfee3d5733d7bb524b20df5b4f8e86dfc88a18d08b5cf95")
    # Reuse the original test data without importing the older build dependencies.
    values = {row.targets[0].id: ast.literal_eval(row.value) for row in ast.parse(source).body
              if isinstance(row, ast.Assign) and row.targets[0].id in ("BLOCK", "CLEAN", "AFTER")}
    return values["BLOCK"], values["CLEAN"], values["AFTER"]


def build_case(label):
    check(Path.cwd().name == "stage26" and Path.cwd().parent.name == "test30" and
          Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents, "VM only")
    block, clean, finish = cases()
    check(label in (*block, "image-crc", "short-map", "bad-pair", "bad-copy"), "case")
    src = Path("../menu/busy30/dual")
    code = pin(src/"synthetic.c", "3c2caef32e4f208a6a1cce2d7fdd5116e416b7669905d6c7198cf59800899186").decode()
    script = pin(src/"run.py", "434bfbdd17bc92e6a3c0d01065664848127cfa5cf8e56d8887e30978ba5cab07").decode()
    for name, digest in [
        ("record.h", "2143dc7a9a8d217cc8ec9e75b0f8d1dbc36c2ba7b1611b51ad8635f32967ba19"),
        ("prepare.py", "04dc86a23ae5579319956cdc89cf6eea3f250aeba016d7aaeb1c39c0b9b60b1b"),
        ("virt.dtb", "01133aab7de5094156f8e1ed2458b29fd3042ceabc0d3c6700094ae495170ed8"),
        ("initrd", "2d01cd997bab6817c43d96d83c3be8385bde28d1abdcf1ec87bcc19359e66913"),
    ]:
        pin(src/name, digest)
    wd = Path("../menu")/("guard-"+label)/"dual"
    shutil.copytree(src, wd, ignore=shutil.ignore_patterns("result"))
    a = code.index("    rc = bs->ExitBootServices(")
    b = code.index("static EFI_STATUS launch", a)
    code = code[:a]+"    (void)self;\n    return EFI_ABORTED;\n}\n\n"+code[b:]
    a = code.index("    if (!st->ConIn")
    b = code.index("    rc = finish(self);", a)
    code = code[:a]+"    (void)st;\n"+code[b:]
    before = after = ""
    expected = "EFI_COMPROMISED_DATA"
    if label in block:
        expected = "EFI_NOT_FOUND"
        before = f"""    EFI_PHYSICAL_ADDRESS block = {block[label]};
    if (EFI_ERROR(bs->AllocatePages(AllocateAddress, EfiLoaderData, 1, &block))) unsafe_return();
"""
        after = "    if (EFI_ERROR(bs->FreePages(block, 1))) unsafe_return();\n"
    elif label == "short-map":
        expected = "EFI_BUFFER_TOO_SMALL"
        code = once(code, "UINTN size = sizeof(memory_map), key", "UINTN size = 1, key")
    elif label == "bad-pair":
        code = once(code, "original, VM_N, VM_SYSTEM)", "original, VM_N-1, VM_SYSTEM)")
    elif label == "bad-copy":
        loc = "        EFI_ERROR(bs->CalculateCrc32(target, VM_N, &crc))"
        code = once(code, loc, "        ((void)(target[VM_N-21] ^= 1), FALSE) ||\n"+loc)
    else:
        loc = "    bs->CopyMem((VOID *)VM_KERNEL, (VOID *)raw, VM_SIZE);"
        code = once(code, loc, loc+"\n    ((UINT8 *)VM_KERNEL)[VM_SIZE-1] ^= 1;")
    call = "    rc = launch(st, self, child);\n"
    code = once(code, call, before+call+after+clean.replace("LABEL", label).replace("EXPECTED", expected))
    check("bs->ExitBootServices(" not in code and "vm: arm64 Image handoff" not in code, "handoff")
    (wd/"synthetic.c").write_text(code)
    compile_app(wd)
    script = once(script, "6cf39b603a581a54af73d9eafcaa695ccc140233e6c6c7b3210b298020cfa2a8",
                  sha256((wd/"synthetic.efi").read_bytes()).hexdigest())
    a = script.index('            wait("vm: separate A input')
    b = script.index("        finally:", a)
    tail = finish.replace("LABEL", label).replace("#M23", "#M30")
    (wd/"guard.py").write_text(script[:a]+tail+script[b:])
    return wd


if __name__ == "__main__":
    case, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "guard.py", "android", "result"],
                   cwd=build_case(case), check=True, timeout=100)

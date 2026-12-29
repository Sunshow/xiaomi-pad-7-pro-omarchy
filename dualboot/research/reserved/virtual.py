# SPDX-License-Identifier: MIT
"""Exercise the copy on the QEMU-only EFI path. No access to a real disk."""
import ast
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zlib

from fixtures import BASE, PARENT, check, edit, pair


def pin(path, digest):
    data = Path(path).read_bytes()
    check(sha256(data).hexdigest() == digest, path)
    return data


def once(text, old, new):
    check(text.count(old) == 1, (old, text.count(old)))
    return text.replace(old, new)


def replace_region(text, first, end, value):
    i = text.index(first)
    j = text.index(end, i)
    return text[:i] + value + text[j:]


def link(wd):
    objs = sorted(Path("dt-lib").glob("*.o"))
    objs.extend(Path(name+".o") for name in ("protect", "zero", "fdt_rw"))
    # Clang encodes the build time in IMAGE_FILE_HEADER.TimeDateStamp.
    # Ignore that one field for the build check. Never alter the linked inputs.
    sums = []
    for path in objs:
        raw = path.read_bytes()
        check(raw[:2] == b"\x64\xaa" and len(raw) >= 20, "ARM64 COFF")
        body = raw[:4]+bytes(4)+raw[8:]
        sums.append(f"{sha256(body).hexdigest()}  {path}\n")
    check(sha256("".join(sums).encode()).hexdigest() ==
          "b0698dce205352180cb9f0267cd3a2a67f51f92128a4d1d16a79e51d3374220a", "libfdt objects")
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], cwd=wd, check=True)
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab",
                    "/opt:ref", "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi",
                    "synthetic.obj", *[p.resolve() for p in objs]], cwd=wd, check=True)


VERIFY = '''            from fixtures import verify
            packed_size = int.from_bytes(snapshot(alt,8)[4:8],"big")
            require(len(ref) < packed_size <= 0x200000 and dt == 0xb68b0000, "guarded size or source")
            modified = snapshot(alt, packed_size)
            print("QMP added guard, before/after", len(ref), packed_size, "nodes, props, width", *verify(ref, modified))
            whole = bytearray(0x2000000)
            whole[dt-0xb6000000:dt-0xb6000000+len(ref)] = ref
            whole[src-0xb6000000:src-0xb6000000+n] = original
            require(snapshot(0xb6000000,len(whole)) == whole, "32 MiB before entry")
            print("PASS full B window before handoff, A bootconfig, complete target tree")
'''

GUEST = '''            wait("MUYU-LAB guest restart", 6)
            wait("Restarting system", 8)
            require(b"MUYU-LAB reboot returned" not in serial.read_bytes(), "guest reboot failure")
            print("PASS guest reboot after 12 allocations")
'''

EARLY = '''            command("stop")
            data = serial.read_bytes()
            require(b"Run /init as init process" not in data and b"MUYU-STAGE" not in data, "late reset")
            require(snapshot(0xb6000000,len(whole)) == whole, "32 MiB before interrupt")
            trace_at = (wd/"trace").stat().st_size
            print("PASS bootconfig reached, B intact at early interruption")
            command("system_reset")
            command("cont")
'''


def failure(code, script, case):
    # No EFI exit is permitted even if the expected rejection is missed.
    code = replace_region(code, "    rc = bs->ExitBootServices(", "static EFI_STATUS launch",
                          "    (void)self;\n    return EFI_ABORTED;\n}\n\n")
    code = replace_region(code, "    if (!st->ConIn", "    rc = finish(self);", "    (void)st;\n")
    if case == "capacity":
        code = once(code, "sizeof(virtual_tree), 0x200000,", "sizeof(virtual_tree), sizeof(virtual_tree),")
    if case == "post-copy":
        readback = "        EFI_ERROR(bs->CalculateCrc32(handoff,"
        code = once(code, readback, "        ((void)(handoff[77] ^= 1), FALSE) ||\n"+readback)
    data = pin("stage26/refuse_ram.py", "386370fe0e21d04edcfee3d5733d7bb524b20df5b4f8e86dfc88a18d08b5cf95")
    parts = {r.targets[0].id: ast.literal_eval(r.value) for r in ast.parse(data).body
             if isinstance(r, ast.Assign) and r.targets[0].id in ("CLEAN", "AFTER")}
    clean = parts["CLEAN"].replace("LABEL", case).replace("EXPECTED", "EFI_COMPROMISED_DATA")
    finish = parts["AFTER"].replace("LABEL", case).replace("#M23", "#M30")
    marker = "    rc = launch(st, self, child);\n"
    code = once(code, marker, marker+clean)
    line = "        if (EFI_ERROR(bs->FreePages(address[claimed], pages[claimed]))) unsafe_return();"
    code = once(code, line, """        const volatile UINT64 *p = (const volatile UINT64 *)address[claimed];
        for (UINTN j = 0; j < EFI_PAGES_TO_SIZE(pages[claimed])/8; ++j)
            if (p[j]) unsafe_return();
"""+line)
    check("bs->ExitBootServices(" not in code and "vm: arm64 Image handoff" not in code, "unexpected exit")
    script = replace_region(script, '            wait("vm: target verified', "        finally:", finish)
    return code, script


def success(script, case):
    script = replace_region(script, "            expected = ref", "            raw_image = ", VERIFY)
    script = once(script, "(alt,len(ref))", "(alt,0x200000)")
    script = once(script, "(alt,alt+len(ref))", "(alt,alt+0x200000)")
    script = once(script, "(dst,dst+n)", "(dst,dst+0x154e000)")
    script = once(script, '            require(snapshot(src, n)==original, "original after PID 1")',
                  '            require(snapshot(0xb6000000,len(whole)) == whole, "32 MiB after PID 1")')
    script = once(script, "            ranges = re.findall", '''            require(data.count(
                b"0x00000000b6000000..0x00000000b7ffffff ( 32768 KB ) nomap non-reusable original@b6000000"
            ) == 1, "no-map not used by guest")
            ranges = re.findall''')
    if case == "guest":
        script = replace_region(script, '            command("stop")\n            require(snapshot(0xb6000000,len(whole))',
                                "            require(data.count(\n", "")
        script = replace_region(script, '            print("PASS 12 allocations',
                                '            wait("muyu: picker 3200x2136 timeout 15", 35)', GUEST)
        check("system_reset" not in script, "guest path must use guest reboot")
    if case == "early":
        script = replace_region(script, '            wait("MUYU-LAB cfgA=',
                                '            wait("muyu: picker 3200x2136 timeout 15", 35)', EARLY)
        script = once(script, 'print("PASS native-protect", suffix,', 'print("PASS early",')
    return script


def build(case):
    check(Path("/.dockerenv").is_file() and Path.cwd().name == "guard31" and
          Path("/tmp") in Path.cwd().parents, "isolated VM only")
    check(case in ("reset", "guest", "early", "collision", "capacity", "wrong-pair", "post-copy"), "case")
    for name, digest in [
        ("source/record.h", "2143dc7a9a8d217cc8ec9e75b0f8d1dbc36c2ba7b1611b51ad8635f32967ba19"),
        ("source/prepare.py", "04dc86a23ae5579319956cdc89cf6eea3f250aeba016d7aaeb1c39c0b9b60b1b"),
        ("source/initrd", "2d01cd997bab6817c43d96d83c3be8385bde28d1abdcf1ec87bcc19359e66913"),
        ("stage26/geometry.json", "51e94b8f36cd499a6e4956735e1d717c8ea78688ca4a2eba09b110c6717db12e"),
        ("references.py", "d7251cb513a68474dfc0a2d32d915a0132dee17b279d56b73fedbb9a0f35e8f5"),
    ]:
        pin(name, digest)
    wd = Path("menu")/case/"dual"
    script = pin("source/run.py", "434bfbdd17bc92e6a3c0d01065664848127cfa5cf8e56d8887e30978ba5cab07").decode()
    code = pin("source/synthetic.c", "3c2caef32e4f208a6a1cce2d7fdd5116e416b7669905d6c7198cf59800899186").decode()
    tree = pin("host/virt-base.dtb", BASE)
    shutil.copytree("source", wd, ignore=shutil.ignore_patterns("result", "synthetic.obj", "synthetic.efi"))
    for file in ("references.py", "fixtures.py"):
        shutil.copyfile(file, wd/file)
    if case == "guest":
        code = pin("guest/synthetic.c", "02f907b3e6ba98f566f24cefcabfeab67540cf8745390174b893311e9625c534").decode()
        (wd/"initrd").write_bytes(pin("guest/initrd", "3a5753bd878e9cc82f2824e252f50bf6c7d799236a444ec9f6aac44fe3774a3f"))
        script = once(script, "474070", "474238")
        tree = pair(tree, 4)
    if case == "collision":
        tree = edit(tree, PARENT+"/conflict@b7000000", "reg", 0, 0xb7000000, 0, 4096)
    if case == "wrong-pair":
        tree = edit(tree, "/chosen", "linux,initrd-start", 0, 0xb6ab2000)
    (wd/"virt.dtb").write_bytes(tree)
    code, num = re.subn(r"static const UINT8 virtual_tree\[\] = \{[0-9, ]+\};",
                        "static const UINT8 virtual_tree[] = {"+",".join(map(str,tree))+"};", code)
    check(num == 1, "tree not replaced")
    msg = "vm: target verified, only two address values in DT copy replaced"
    new = "vm: target verified, guard inserted in separate DT"
    code = once(code, msg, new)
    script = once(script, msg, new)
    code = once(code, "extern int retarget_pair(", "extern int protect_pair(")
    code = once(code, "static UINT8 *original;", """static UINT8 *original;
#define VM_INPUT_TREE ((UINT8 *)0xb68b0000ULL)
_Static_assert(sizeof(virtual_tree) <= 0x200000, "tree before ramdisk");""")
    code = once(code, "!retarget_pair(lab_tree,", "!protect_pair(VM_INPUT_TREE,")
    code = once(code, "(UINTN)lab_tree, (UINTN)handoff,", "(UINTN)VM_INPUT_TREE, (UINTN)handoff,")
    code = once(code, "        !original || EFI_ERROR", """        !original || !mc_equal(VM_INPUT_TREE, lab_tree, sizeof(virtual_tree)) ||
        EFI_ERROR""")
    check(code.count("bs->SetMem(original, VM_N, 0);") == 2, "fixture lifetime")
    code = code.replace("bs->SetMem(original, VM_N, 0);", "bs->SetMem((VOID *)addr, 0x2000000, 0);")
    code = once(code, "    bs->CopyMem(original, lab_rd, 115);",
                "    bs->CopyMem(VM_INPUT_TREE, lab_tree, sizeof(virtual_tree));\n    bs->CopyMem(original, lab_rd, 115);")
    code = once(code, "VM_FDT + sizeof(virtual_tree)", "VM_FDT + 0x200000")
    # Separate Linux libfdt build supplies a reference CRC over the entire packed target.
    if case not in ("collision", "wrong-pair"):
        ref = subprocess.run(["./check"], input=tree, check=True, stdout=subprocess.PIPE).stdout
        check(len(tree) < len(ref) < 0x200000, "offline reference")
        marker = "        !fixture_matches()) {"
        code = once(code, marker, f"        EFI_ERROR(bs->CalculateCrc32(handoff, {len(ref)}, &crc)) || "
                    f"crc != {zlib.crc32(ref)}U ||\n"+marker)
    if case in ("reset", "guest", "early"):
        script = success(script, case)
    else:
        code, script = failure(code, script, case)
    (wd/"synthetic.c").write_text(code)
    link(wd)
    digest = sha256((wd/"synthetic.efi").read_bytes()).hexdigest()
    print("EFI", case, digest, "source DT", len(tree))
    script = once(script, "6cf39b603a581a54af73d9eafcaa695ccc140233e6c6c7b3210b298020cfa2a8", digest)
    (wd/"run.py").write_text(script)
    return wd


if __name__ == "__main__":
    label, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(label), check=True, timeout=145)

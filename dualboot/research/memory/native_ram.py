# SPDX-License-Identifier: MIT
"""QEMU virt only. Exercise the stock arm64 Image with a synthetic device tree."""
from pathlib import Path
import subprocess
import sys

from efi_ram import AUDIT, RESERVE, compile_lab, inputs, update
from qmp import STOP
from recovery import digest, once

RAW = "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1"


def build(label):
    if label not in ("native-full", "native-gap", "native-el1", "native-protect"):
        raise ValueError(label)
    out, code, script = inputs(label)
    if digest(Path("stage26/gki.raw")) != RAW:
        raise ValueError("missing original Image")
    gap = label == "native-gap"
    if label in ("native-el1", "native-protect"):
        dt = out/"virt.dtb"
        subprocess.run(["/usr/bin/fdtput", "-t", "s", dt, "/psci", "method", "hvc"], check=True)
        subprocess.run(["/usr/bin/fdtput", "-d", dt, "/intc@8000000", "interrupts"], check=True)
        if label == "native-protect":
            path = "/reserved-memory/original@b6000000"
            subprocess.run(["/usr/bin/fdtput", "-c", dt, path], check=True)
            subprocess.run(["/usr/bin/fdtput", "-t", "x", dt, path, "reg",
                            "0", "b6000000", "0", "2000000"], check=True)
            subprocess.run(["/usr/bin/fdtput", dt, path, "no-map"], check=True)
        script = once(script, "virtualization=on", "virtualization=off")
        for name, pin in [
            ("virt-el1.dtb", "f9cd16afe2d3541ba00038ba7d306d6d29cfab034203db4956f7a2027c88a8ba"),
            ("loader-el1.efi", "0b6e0df2a6cf70a56dfd7bafe9207fcef8eff4fd35bd134dbb78a77af74447e1"),
        ]:
            src = Path("../test23")/name
            if digest(src) != pin:
                raise ValueError("EL1 fixture")
            (out/name).write_bytes(src.read_bytes())
            script = once(script, name.replace("el1", "el2"), name)
            script = once(script, "check(PINS)", f'check({{"{name}": "{pin}"}})\ncheck(PINS)')
    code = update(code, out/"virt.dtb", gap, False)
    code = once(code, "The Android kernel is NEVER started.", "Unmodified Image, synthetic test PID 1.")
    # Keep the pinned decompressor. Move ownership of the checked raw buffer
    # to attempt() instead of passing it to the EFI image loader.
    a = code.index("    status = bs->LoadImage(")
    b = code.index("done:\n", a)
    code = code[:a] + "    (void)parent;\n    *image = data;\n    data = NULL;\n" + code[b:]
    code = once(code, "static _Alignas(8) UINT8 handoff[sizeof(virtual_tree)];",
                "#define handoff ((UINT8 *)0xba000000ULL)")
    code = once(code, "    bs->SetMem(handoff, sizeof(handoff), 0);\n", "")
    a = code.index("static VOID *find_tree(")
    b = code.index("static VOID unsafe_return(", a)
    code = code[:a]+code[b:]
    a = code.index("// SPDX-License-Identifier: MIT", code.index("static VOID unsafe_return("))
    b = code.index("EFI_STATUS EFIAPI Lab(", a)
    inc = once(Path("native.inc").read_text(), "    // VM_PAUSE", STOP.replace("(UINTN)addr", "VM_SYSTEM"))
    code = code[:a] + inc + code[b:]
    kind = "EfiLoaderData" if gap else "EfiReservedMemoryType"
    reserve = once(RESERVE, "launch(st, child)", "launch(st, self, child)").replace("CLAIM_TYPE", kind)
    reserve = once(reserve, "        return EFI_OUT_OF_RESOURCES;", """    {
        bs->SetMem(child, VM_SIZE, 0);
        if (EFI_ERROR(bs->FreePool(child))) unsafe_return();
        return EFI_OUT_OF_RESOURCES;
    }""")
    reserve = once(reserve, "    return rc;", """    bs->SetMem(child, VM_SIZE, 0);
    if (EFI_ERROR(bs->FreePool(child))) unsafe_return();
    return rc;""")
    code = once(code, "    return launch(st, child);", reserve)
    if any(s in code for s in ("bs->LoadImage(", "bs->StartImage(", "bs->InstallConfigurationTable(")):
        raise ValueError("unexpected publication")
    (out/"synthetic.c").write_text(code)
    compile_lab(out)
    script = once(script, AUDIT["synthetic.efi"], digest(out/"synthetic.efi"))
    script = once(script, '            command("cont")\n            keycode', '''            raw_image = Path("../../../stage26/gki.raw").read_bytes()
            require(hashlib.sha256(raw_image).hexdigest() == "RAW_PIN", "original kernel")
            require(dst == 0xb8000000 and alt == 0xba000000, "virtual placement")
            require(snapshot(0xb2000000, 0x22d0000) == raw_image.ljust(0x22d0000, bytes(1)), "kernel bytes")
            print("QMP verified arm64 Image and zero extension", len(raw_image), 0x22d0000)
            command("cont")
            keycode'''.replace("RAW_PIN", RAW))
    a = script.index('            wait("vm: start GKI")')
    b = script.index('            wait("Load bootconfig:', a)
    script = script[:a] + '            wait("vm: arm64 Image handoff")\n' + script[b:]
    script = once(script, '            print("OBSERVED direct", suffix)', r'''            require(b"vm-map: claimed 1 GiB at 0x50000000 as KIND" in data, "claim")
            require(b"EFI stub:" not in data and b"efi: EFI v" not in data, "unexpected EFI")
            avail, total = re.findall(rb"Memory: (\d+)K/(\d+)K available", data)[0]
            print("OBSERVED LABEL", suffix, "available, total KiB", int(avail), int(total))
            require(int(total) == VM_TOTAL, "native memory")'''.replace(
        "LABEL", label).replace("KIND", kind).replace("VM_TOTAL", str((2 if gap else 3) << 20)))
    script = script.replace("vm: start GKI", "vm: arm64 Image handoff")
    (out/"run.py").write_text(once(script, "PASS audit8", "PASS "+label))
    return out


if __name__ == "__main__":
    name, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(name), check=True, timeout=145)

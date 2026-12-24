# SPDX-License-Identifier: MIT
"""QEMU only. Test an isolated A input copy with a fixed synthetic B fixture."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from prepare import PINS, check
from modes import once, digest, SERIAL

# Allow only this exact virtual tree and this one artificial input record.
# No tablet parameters, native Android services or physical block devices.
ARGS = (SERIAL + " init=/init bootconfig lab.pad=").ljust(1436, "z")
BODY = ('androidboot.hardware=qcom\nandroidboot.slot_suffix=_b\n'
        "androidboot.force_normal_boot='0'\nandroidboot.boot_devices=lab-bus\n"
        "androidboot.bootdevice=lab-one\n")


def footer(text):
    raw = text.encode().ljust(865, b"\n")
    if len(raw) != 865:
        raise ValueError("fixture")
    return raw + struct.pack("<II", 865, sum(raw)) + b"#BOOTCONFIG\n"


def constant(name, data):
    return "static const UINT8 " + name + "[] = {" + ",".join(map(str, data)) + "};\n"


def tree_copy(wd, name, args, dt_slot=False):
    p = wd/name
    shutil.copyfile("virt-el2.dtb", p)
    subprocess.run(["/usr/bin/fdtput", "-t", "s", p, "/chosen", "bootargs", args], check=True)
    if dt_slot:
        subprocess.run(["/usr/bin/fdtput", "-p", "-t", "s", p, "/firmware/android",
                        "slot_suffix", "_b"], check=True)
    return p.read_bytes()


def app(out, tree, fixture):
    old = Path("lab.c").read_text()
    old = once(old, r'.incbin \"virt.dtb\"\n.text', r'.incbin \"virt.dtb\"\nlab_tree_end:\n.text')
    old = once(old, '    static CHAR16 args[] = L"'+SERIAL+'";', "")
    old = once(old, "loaded->LoadOptions = args;", "loaded->LoadOptions = NULL;")
    old = once(old, "loaded->LoadOptionsSize = sizeof(args);", "loaded->LoadOptionsSize = 0;")
    old = once(old, '    note("vm: begin GKI', r'''    if (!fixture_matches()) {
        note("vm: nonmatching fixture refused\r\n");
        return EFI_COMPROMISED_DATA;
    }
    note("vm: B fixture verified\r\n");
    note("vm: begin GKI''')
    # Only the separate buffer provided by QEMU's GKI loader gets the A record.
    old = once(old, "\n    *size = n;", r'''
    if (n != 22337604 || !fixture_matches()) return EFI_COMPROMISED_DATA;
    for (UINTN i=0; i<sizeof(virtual_a); i++)
        ((UINT8 *)dest)[n-sizeof(virtual_a)+i] = virtual_a[i];
    if (!fixture_matches()) return EFI_COMPROMISED_DATA;
    note("vm: separate A input, B fixture preserved\r\n");
    *size = n;''')
    a = footer(BODY.replace("_b\n", "_a\n"))
    if len(a) != 885 or sum(x != y for x, y in zip(fixture, a)) != 2:
        raise ValueError("expected slot letter and additive checksum only")
    model = constant("virtual_tree", tree) + constant("virtual_b", fixture) + constant("virtual_a", a)
    model += '''
extern UINT8 lab_tree_end[];
static BOOLEAN fixture_matches(VOID) {
    const UINTN source_size = (UINTN)lab_end - (UINTN)lab_rd;
    if (source_size < sizeof(virtual_b) || (UINTN)lab_tree_end-(UINTN)lab_tree != sizeof(virtual_tree))
        return FALSE;
    for (UINTN i=0; i<sizeof(virtual_tree); i++)
        if (lab_tree[i] != virtual_tree[i]) return FALSE;
    for (UINTN i=0; i<sizeof(virtual_b); i++)
        if (lab_rd[source_size-sizeof(virtual_b)+i] != virtual_b[i]) return FALSE;
    return TRUE;
}
'''
    (out/"lab.c").write_text(once(old, "static EFI_STATUS EFIAPI provide(", model+"static EFI_STATUS EFIAPI provide("))


def prepare(case):
    check(PINS)
    check({"stage26/lab-init": "79718b35aac8a0698862dfa28e9eed65cd3d779b3c4c71a6462d966bf4e0fca7",
           "prepare.py": "ab258a75c96140aa69042248c1e489a926669ea94df1fbe2ad0e47b9b013439e",
           "exercise.py": "013a5c74bda3485bd4cf9d22d0fc94b2847475ce6a509728d6f227c382c05123",
           "modes.py": "6b3f4f93802b4bbe67b2615f02c18562937f51c09e4ee4ec4897e8dcc9fcc31e",
           "/usr/bin/fdtput": "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f"})
    out = Path("vm-stage")/case/"dual"
    out.mkdir(parents=True)
    for f in PINS:
        if not Path(f).is_absolute() and f not in ("virt-el2.dtb", "lab.c", "lab-init"):
            shutil.copyfile(f, out/f)
    shutil.copyfile("stage26/lab-init", out/"lab-init")
    good = tree_copy(out, "reference.dtb", ARGS)
    args = ARGS
    if case == "cmd":
        args = ARGS[:-len(" androidboot.slot_suffix=_b")] + " androidboot.slot_suffix=_b"
    tree_copy(out, "virt-el2.dtb", args, case == "dt")
    extra = {"charge": "androidboot.mode=charger\n", "duplicate": "androidboot.slot_suffix=_b\n"}.get(case, "")
    app(out, good, footer(BODY))
    builder = Path("prepare.py").read_text()
    for name in ("lab-init", "lab.c", "virt-el2.dtb"):
        builder = once(builder, PINS[name], digest(out/name))
    builder = once(builder, "    data = inputs()", '''    data = inputs()+archive([
        (d, 0o40755, b"", 0, 0) for d in ["lib", "lib/modules", "first_stage_ramdisk"]
    ]+[(f, 0o100400, b"", 0, 0) for f in
       ["lib/modules/modules.load", "lib/modules/modules.load.recovery", "first_stage_ramdisk/fstab.qcom"]])''')
    builder = once(builder, "    footer = cfg +", "    cfg = " + repr(footer(BODY+extra)[:-20]) +
                   "\n    footer = cfg +")
    (out/"prepare.py").write_text(builder)
    subprocess.run([sys.executable, "-Bu", "prepare.py"], check=True, cwd=out)
    if (out/"initrd").read_bytes()[-885:] != footer(BODY+extra):
        raise ValueError("record")
    return out


def run(case, out):
    program = once(Path("exercise.py").read_text(),
                   "24748ee6b2981a0ab4bc500d72b96eb36f56278ebfb4f4bbfc3eee1307a3a779",
                   digest(out/"synthetic.efi"))
    program = once(program, '"-no-reboot",', '')
    program = once(program, '                pc = start_pc', '                f.seek(trace_at)\n                pc = start_pc')
    a = program.index('            if case == "android":\n                for text in [')
    b = program.index("        finally:", a)
    accept = '''            wait("vm: B fixture verified")
            wait("vm: start GKI")
            wait("vm: separate A input, B fixture preserved")
            wait("Load bootconfig: 865 bytes", 16)
            wait("MUYU-STAGE force=0 initRecovery=0 fsRecovery=0 mode=0 modules=modules.load fstab=Q "
                 "cfg=a early=a later=a current=a active=b sources=1", 18)
            wait("MUYU-LAB cfgA=1 cfgB=0 cmdA=0 cmdB=0 normal=0 vendor=1")
            trace_at = (wd/"trace").stat().st_size
            command("system_reset")
            wait("muyu: picker 3200x2136 timeout 15", 35)
            start = time.monotonic()
            frame("again")
            wait("muyu: start 0", 24)
            require(time.monotonic()-start >= 14.7, "second timer")
'''
    reject = '''            wait("vm: nonmatching fixture refused")
            wait("muyu: StartImage: Compromised Data")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            require(b"vm: begin GKI" not in serial.read_bytes(), "GKI load attempted")
'''
    common = '''            linux()
            data = serial.read_bytes()
            require(data.count(b"muyu: start 4") == 1 and data.count(b"muyu: start 0") == 1
                    and data.count(b"muyu: picker") == 2 and b"Kernel panic" not in data
                    and data.count(b"vm: start GKI") == ACCEPTED, "unexpected menu flow")
            print("PASS LABEL -> menu -> #M23 /init")
'''
    program = program[:a] + (accept if case=="ok" else reject) + common.replace(
        "ACCEPTED", str(int(case=="ok"))).replace("LABEL", case) + program[b:]
    (out/"run.py").write_text(program)
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"], check=True, cwd=out, timeout=120)


if __name__ == "__main__":
    case, = sys.argv[1:]
    if case not in ("ok", "cmd", "dt", "duplicate", "charge"):
        raise ValueError("fixed virtual test cases only")
    run(case, prepare(case))

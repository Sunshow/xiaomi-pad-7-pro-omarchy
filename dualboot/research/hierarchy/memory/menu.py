# SPDX-License-Identifier: MIT
"""Integrate fixed M30-shaped records with the QEMU-only native-protect test."""
import json
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zlib


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(path, expected):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == expected, path)
    return data


def once(src, a, b):
    check(src.count(a) == 1, (a, src.count(a)))
    return src.replace(a, b)


def inputs(guest=False):
    ref = Path("../menu-ref")
    for name, digest in [
        ("synthetic.c", "c199bfa65b17fe6a5b1e98a70950e16573625599ade742c7e2fec8a307a1a4fb"),
        ("record.h", "e00fc78fabee862184a51151c16b04818dd2dc8dbaa6aeb1efcb45d63976613a"),
        ("run.py", "62b5499fc108104e89616f39c3eb66518b4460e18a327609ac53e4eb2cbb8d86"),
        ("prepare.py", "9e573c81d069c3bae6117a45dfeccdc67afe51418b39d2d324d39cb779b7bcdc"),
        ("virt.dtb", "436f4c1e9b0e2440cd6c377d95ab54f604b6e94e2db1879b0d91df0475ad9cca"),
    ]:
        pin(ref/name, digest)
    pin(Path("geometry.py"), "f262f809ba6b2d6054bf7600f86a233ab8aecec52c2cf612af3b6354d83d2d10")
    pin(Path("lab-init"), "75f927dc619bea22ef1baf7d40e82d80fd5645eaac5d1e82dcdca97adde466c6")
    import geometry
    for file, digest in geometry.PINS.items():
        pin(Path(file), digest)
    import diskless
    rows = [(p, 0o40755, b"", 0, 0) for p in [
        "lib", "lib/modules", "first_stage_ramdisk", "system", "system/bin", "sbin"]]
    rows += [(p, 0o100400, b"", 0, 0) for p in [
        "lib/modules/modules.load", "lib/modules/modules.load.recovery", "first_stage_ramdisk/fstab.qcom"]]
    if guest:
        test = pin(Path("guest-init"), "7f913e695ec80d1368f4eaa926827f6a0d7fac3f7f94e54c7ca88728c0ef4fd3")
        vendor = diskless.archive([("lab-vendor", 0o100400, b"diskless\n", 0, 0)])
        generic = diskless.archive([("dev", 0o40755, b"", 0, 0), ("proc", 0o40555, b"", 0, 0),
                                    ("dev/console", 0o20600, b"", 5, 1), ("init", 0o100755, test, 0, 0)])
        header = vendor + generic + diskless.archive(rows)
    else:
        header = diskless.inputs() + diskless.archive(rows)
    check(len(header) < 2307770 and len(diskless.archive([
          ("lab-vendor", 0o100400, b"diskless\n", 0, 0)])) == 115, "archives")
    b, a = (rd[-885:] for rd in geometry.archives(("qcom",)))
    check(sha256(b).hexdigest() == "86bc9f6a6b322414c6e8b317a7fa18afef5cea73e484f16705b052265449b585" and
          sha256(a).hexdigest() == "664c45d16734c484b5c6b424887596905cfc8f24ba0afb0debedeb4b4c20b302",
          "only exact synthetic records are supported")
    expanded = header[:115].ljust(20026575, b"\0") + header[115:].ljust(2307770+2374, b"\0")
    check(len(expanded) == 22336719, "prefix")
    return header, expanded, b, a


def set_tree(path, pressure):
    def setprop(node, prop, *nums):
        subprocess.run(["/usr/bin/fdtput", "-p", "-t", "x", path, node, prop,
                        *(f"{v:x}" for v in nums)], check=True)

    def pair(v):
        return v >> 32, v & 0xffffffff

    setprop("/memory@40000000", "reg", 0, 0x40000000, 1, 0x40000000)
    if pressure:
        screen = 0xe3940000
        # The virtual display also reserves a page for its exit event.
        after_screen = screen + 0x1b00000 + 4096
        for base, end in ((0xba200000, screen), (after_screen, 0x100000000)):
            node = f"/reserved-memory/busy@{base:x}"
            setprop(node, "reg", *pair(base), *pair(end-base))
            setprop(node, "no-map")
    for i, (n, align, lo, length, nomap, reuse, cma) in enumerate(json.loads(Path("geometry.json").read_text())):
        node = f"/reserved-memory/test{i:02d}"
        setprop(node, "size", *pair(n))
        if align > 1:
            setprop(node, "alignment", *pair(align))
        setprop(node, "alloc-ranges", *pair(lo), *pair(length))
        if nomap:
            setprop(node, "no-map")
        if reuse:
            setprop(node, "reusable")
            subprocess.run(["/usr/bin/fdtput", "-t", "s", path, node, "compatible", "shared-dma-pool"],
                           check=True)
        if cma:
            setprop(node, "linux,cma-default")


def compile_app(out):
    lib = Path("../dt-lib")
    sums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(lib.glob("*.o")))
    check(sha256(sums.encode()).hexdigest() ==
          "a4aef6e98d68fae70da0049cc1fa4f361d37fedb282900754b9c6abe3035629f", "libfdt objects")
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], check=True, cwd=out)
    objects = ["detach", "retarget", "fdt", "fdt_check", "fdt_ro", "fdt_wip", "runtime", "extra"]
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                    "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj",
                    *[str((lib/(name+".o")).resolve()) for name in objects]], check=True, cwd=out)


def linux_version(out, script, version):
    from linux_vm import VERSIONS
    old = "0b6e0df2a6cf70a56dfd7bafe9207fcef8eff4fd35bd134dbb78a77af74447e1"
    app = {"23": "2cfdca8682fb47ca645d338896954287a300dea08c4188b2497220bc38758d2e",
           "30": "f2ffaf832c0198b7eed71de806323fcf091f8fc1b497d1614c50058f58eb984a"}[version]
    src = Path("../linux" + version)
    pin(out/"loader-el1.efi", old)
    (out/"loader-el1.efi").write_bytes(pin(src/"loader-el1.efi", app))
    script = once(script, old, app)
    if version == "30":
        image = VERSIONS["30"]["Image"]
        (out/"Image").write_bytes(pin(src/"Image", image))
        prep = out/"prepare.py"
        prep.write_text(once(prep.read_text(), VERSIONS["23"]["Image"], image))
        script = once(script, "from verify_handoff import start_pc, EFI, START",
                      "from verify_handoff import start_pc, EFI\nSTART = 0x1c82e18")
        script = script.replace("M23", "M30")
        # muyu_layout is __initdata. Inspect while owned by the kernel,
        # after its report and before free_initmem releases these pages.
        loop = "        for loc, n in ["
        script = once(script, loop, """        prefix = snapshot(pa+0x1d58040, 192)
        cleared = False
""" + loop)
        script = once(script, '            if b"Run /init as init process" in buf:',
                      """            if b"M30 view=" in buf and not cleared:
                command("stop")
                report = snapshot(pa+0x1d58040, 2048)
                require(report[:192] == prefix and report[192:] == bytes(1856), "report or scratch")
                print("PASS #M30 retained 192 B, cleared 1856 B at report")
                cleared = True
                command("cont")
            if b"Run /init as init process" in buf:
                require(cleared, "clear not verified before init")
                print("init pages still hold report:", snapshot(pa+0x1d58040, 192) == prefix)""")
    script = once(script, '        require(0x40000000 <= pa', '        print("Linux PA", hex(pa))\n        require(0x40000000 <= pa')
    return once(script, '            require(b"Kernel panic" not in buf, "panic")',
                """            if b"Kernel panic" in buf:
                (out/"panic.log").write_bytes(buf.replace(bytes(1), b"\\n"))
                raise ValueError("Linux panic")""")


def build(label, version, case=""):
    check(Path("/.dockerenv").is_file() and Path.cwd().name == "stage26" and
          Path.cwd().parent.name == "test30" and Path("/tmp") in Path.cwd().parents, "isolated VM only")
    check(label in ("plain", "busy"), "mode")
    check(version in ("23", "30"), "Linux version")
    check(case in ("", "guest", "early"), "restart case")
    header, expanded, b, a = inputs(guest=case == "guest")
    out = Path("../menu")/(label+version+case)/"dual"
    shutil.copytree("../menu-ref", out)
    (out/"initrd").write_bytes(header+b)
    tree = out/"virt.dtb"
    set_tree(tree, label == "busy")
    # Both menu entries must describe the same 5 GiB machine. With a 3 GiB
    # Linux DT, UEFI can place #M23 above the end of the direct mapping.
    linux = out/"virt-el1.dtb"
    before = "f9cd16afe2d3541ba00038ba7d306d6d29cfab034203db4956f7a2027c88a8ba"
    after = "96a3f1b4727efab0a0ce13dc2531df5a75ad2233e5df4c228381634225664377"
    pin(linux, before)
    subprocess.run(["/usr/bin/fdtput", "-t", "x", linux, "/memory@40000000", "reg",
                    "0", "40000000", "1", "40000000"], check=True)
    pin(linux, after)
    text = (out/"record.h").read_text()
    off = b.index(b"androidboot.slot_suffix=_b\n") + len(b"androidboot.slot_suffix=_")
    # Only the two artificial records are accepted, including their trailer.
    # The pre-existing mc_trial still builds the independent A buffer.
    text = text[:text.index("static int mc_space")] + """
static unsigned mc_scan(const unsigned char *p, unsigned n, unsigned char slot, unsigned *pos)
{
    static const unsigned char from[MC_TOTAL] = {FROM_BYTES};
    static const unsigned char to[MC_TOTAL] = {TO_BYTES};
    if (n != MC_TOTAL || (slot != 'a' && slot != 'b') ||
        !mc_equal(p, slot == 'b' ? from : to, MC_TOTAL) || p[LAB_OFF] != slot)
        return MC_INPUT;
    *pos = LAB_OFF;
    return MC_OK;
}

""".replace("FROM_BYTES", ",".join(map(str, b))).replace("TO_BYTES", ",".join(map(str, a))).replace(
        "LAB_OFF", str(off)) + text[text.index("static unsigned mc_trial"):]
    (out/"record.h").write_text(text)
    code = (out/"synthetic.c").read_text()
    code, n = re.subn(r"static const UINT8 virtual_tree\[\] = \{[0-9,]+\};",
                      "static const UINT8 virtual_tree[] = {" + ",".join(map(str, tree.read_bytes())) + "};", code)
    check(n == 1 and code.count("473417") == 3, "source layout")
    code = code.replace("473417", str(len(header+b)))
    code = once(code, "555358581U", str(zlib.crc32(expanded+b))+"U")
    code = once(code, "2095683190U", str(zlib.crc32(expanded+a))+"U")
    (out/"synthetic.c").write_text(code)
    compile_app(out)
    script = (out/"run.py").read_text()
    for old, new in [
        ("56f2b9f483b842cef0eba73aca29cec71c017b3da6b13a400942b89aa2e792f1",
         sha256((out/"synthetic.efi").read_bytes()).hexdigest()),
        (before, after),
        ('"-m", "3072"', '"-m", "5120"'),
        ("len(raw) == 473417", f"len(raw) == {len(header+b)}"),
        ("<= 0x100000000-0x3e30000", "<= 0x180000000-0x3e30000"),
        ("spans[-1][1] <= 0x100000000", "spans[-1][1] <= 0x180000000"),
        ("int(total) == 3145728", "int(total) == 5242880"),
        ('            command("system_reset")', r'''            require(b"fstab=Q " in line, "default file unexpectedly selected")
            command("stop")
            require(snapshot(src, n)==original, "original after PID 1")
            command("cont")
            ranges = re.findall(rb"OF: reserved mem: (0x[0-9a-f]+)\.\.(0x[0-9a-f]+) [^\r\n]+ test(\d\d)[\r\n]", data)
            require(len(ranges)==12 and len({k for _,_,k in ranges})==12, "dynamic requests")
            specs = json.loads(Path("../../../stage26/geometry.json").read_text())
            checked = []
            for lo,hi,num in ranges:
                first, limit = int(lo,16), int(hi,16)+1
                length, align, low, size = specs[int(num)][:4]
                require(length == limit-first and first % align == 0 and
                        low <= first < limit <= low+size, "size, alignment or bounds")
                require(all(limit <= x or first >= y for x,y in checked), "dynamic ranges overlap")
                checked.append((first, limit))
                for start,end in [(0xb6000000,0xb8000000), (dst,dst+n), (alt,alt+len(ref)),
                                  (0xb2000000,0xb42d0000), (FB,FB+0x1b01000)]:
                    require(int(lo,16) >= end or int(hi,16) < start, "allocation overlaps payload")
            for fault in (b"Kernel panic", b"WARNING: CPU", b"OVERLAP DETECTED", b"unpacking failed"):
                require(fault not in data, str(fault))
            print("PASS 12 allocations avoided all live payloads, original B preserved through PID 1")
            command("system_reset")'''),
    ]:
        script = once(script, old, new)
    (out/"run.py").write_text(linux_version(out, script, version))
    return out


if __name__ == "__main__":
    name, version = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build(name, version), check=True, timeout=140)

# SPDX-License-Identifier: MIT
"""Private QEMU test. No Android init, module loader, real disk or device outputs.

Use a pinned virtual board, real vendor archive, inert generic archive and a
fixed simulated suffix record. Negative controls cannot exit boot services.
"""
from hashlib import sha256
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zlib


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def read(name, digest):
    path = Path(name)
    require(path.is_file() and not path.is_symlink(), name)
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, name)
    return raw


def numbers(data):
    return ",".join(map(str, data))


def guest():
    from virtual import once
    src = read("stage26/guest.cc", "f95033a46aded2c212a39da6446401fc1158424b6f19aaffe31a35f280042d89").decode()
    fstab = read("mapping26/first-stage.fstab", "c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f")
    modules = read("stage26/modules.load", "f44b96970b444174734dd4bb08f86e915d9e7c9fd7eca7e57b4cc5ff341cbffd")
    # Compare reference files with the files actually selected by the GKI guest.
    compare = r"""
    static const unsigned char want_table[] = {TABLE_BYTES};
    static const unsigned char want_list[] = {LIST_BYTES};
    char data[16384];
    assert(regular && !InRecovery() && !IsRecoveryMode() && int(mode) == 0);
    assert(modules == "modules.load" && !ForceNormalBoot(cmd, cfg));
    assert(get_file(path.c_str(), data, sizeof(data)) && strlen(data) == sizeof(want_table));
    assert(!memcmp(data, want_table, sizeof(want_table)));
    assert(get_file(("/lib/modules/" + modules).c_str(), data, sizeof(data)));
    assert(strlen(data) == sizeof(want_list) && !memcmp(data, want_list, sizeof(want_list)));
    assert(access("/lab-vendor", F_OK) != 0 && access("/lib/modules/modules.load.charger", F_OK) != 0);
    dprintf(1, "MUYU-FILES fstab=%zu modules=%zu equal=1\n", sizeof(want_table), sizeof(want_list));
"""
    anchor = "    assert(regular || recovery || path.empty());"
    src = once(src, anchor, anchor+compare.replace("TABLE_BYTES", numbers(fstab)).replace("LIST_BYTES", numbers(modules)))
    Path("guest32.cc").write_text(src)
    subprocess.run(["g++", "-std=c++17", "-Os", "-Wall", "-Wextra", "-Werror", "-static", "-s",
                    "guest32.cc", "-o", "guest32"], check=True)
    return Path("guest32").read_bytes()


def record(prefix, slot, extra=None):
    rows = [b"slot_suffix=_" + slot, b"force_normal_boot=0", b"fstab_suffix=default",
            b"bootdevice=1d84000.ufshc", b"boot_devices=soc/1d84000.ufshc", b"hardware.sku=lab"]
    if extra is not None:
        rows.append(extra)
    rows += [f"fixture{i}=1".encode() for i in range(23-len(rows))]
    value = prefix+b"".join(b"androidboot."+r+b"\n" for r in rows)
    require(len(value) <= 864 and value.count(b"\n") == 29, "XBC shape")
    value = value.ljust(864, b"\n")+b"\0"
    return value+struct.pack("<II", 865, sum(value))+b"#BOOTCONFIG\n"


def make_inputs():
    import diskless
    vendor = read("vendor.data", "a69f3b1fdbbc555686adf47f6537408dea026f5c2cc752388ebb345b046dcd72")
    require(len(vendor) == 20026575+205, "vendor sections")
    pid = guest()
    generic = diskless.archive([("dev", 0o40755, b"", 0, 0), ("proc", 0o40555, b"", 0, 0),
                                ("dev/console", 0o20600, b"", 5, 1), ("init", 0o100755, pid, 0, 0)])
    require(len(generic) < 2307770, "generic test archive")
    fixed = vendor[:-205]+generic.ljust(2307770+2374, bytes(1))
    require(len(fixed) == 22336719, "layout")
    print("PID 1", sha256(pid).hexdigest(), "vendor", len(vendor)-205, "test initrd", len(generic))
    return fixed, vendor[-205:]


REFUSED = '''            wait("vm: refused before load")
            wait("vm: scratch released")
            wait("muyu: StartImage:")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            linux()
            data = serial.read_bytes()
            require(all(s not in data for s in (b"vm: begin GKI", b"vm: arm64 Image handoff",
                    b"MUYU-STAGE", b"Kernel panic")) and data.count(b"muyu: picker ") == 2, "takeover")
            print("PASS refused before load -> menu -> #M30 /init")
'''

CASES = {"ordinary": None, "charger": b"mode=charger", "recovery": b"mode=recovery",
         "duplicate": b"slot_suffix=_b", "cmdline": None}


def build(case, fixed, prefix):
    from virtual import link, once, replace_region
    code = read("sample/synthetic.c", "3203076c95ac053f7585e5d0cf8451074155aa8973e70cbbcb64e21ba3e65ad8").decode()
    script = read("sample/run.py", "1af1c66c43cbd5580f154d0ddb001d12c33ad59da9c737da7bc3f25e74e80615").decode()
    header = read("sample/record.h", "2143dc7a9a8d217cc8ec9e75b0f8d1dbc36c2ba7b1611b51ad8635f32967ba19").decode()
    tree = read("sample/virt.dtb", "496329e75edbe398caa6e3026a5a1bb16274fb579dd7998bb5b5c9657a217f70")
    wd = Path("menu")/case/"dual"
    shutil.copytree("sample", wd, ignore=shutil.ignore_patterns("result", "synthetic.obj", "synthetic.efi"))
    source = record(prefix, b"b")
    target = record(prefix, b"a")
    where = source.index(b"slot_suffix=_b\n")+len(b"slot_suffix=_")
    require(source[where] == 98 and target[where] == 97, "slot byte")
    header = replace_region(header, "    static const unsigned char from[", "    if (n != MC_TOTAL",
                            "    static const unsigned char from[MC_TOTAL] = {"+numbers(source)+"};\n"
                            "    static const unsigned char to[MC_TOTAL] = {"+numbers(target)+"};\n")
    require(header.count("221") >= 2, "sample location")
    header = once(once(header, "p[221]", f"p[{where}]"), "*pos = 221;", f"*pos = {where};")
    (wd/"record.h").write_text(header)
    payload = fixed + record(prefix, b"b", CASES[case])
    (wd/"initrd").write_bytes(payload)
    if case == "cmdline":
        # Vary the supplied tree only, keep the compiled comparison unchanged.
        field = b"androidboot.slot_suffix=_b "
        bad = once(tree, b"lab.pad="+b"z"*(len(field)-8), field)
        require(len(bad) == len(tree), "bootargs test size")
        (wd/"virt.dtb").write_bytes(bad)
    code = once(code, "1036134559U", str(zlib.crc32(payload))+"U")
    code = once(code, "552120156U", str(zlib.crc32(fixed+target))+"U")
    require(code.count("474070") == 3, "source size references")
    code = code.replace("474070", str(len(payload)))
    code = replace_region(code, "    bs->CopyMem(original, lab_rd, 115);", "#ifdef VM_DIRTY",
                          "    bs->CopyMem(original, lab_rd, VM_N);\n")
    script = once(script, '("data", DISK_SIZE, files)', '("data", 96 << 20, files)')
    if case != "ordinary":
        code = replace_region(code, "    rc = bs->ExitBootServices(", "static EFI_STATUS launch",
                              "    (void)self;\n    return EFI_ABORTED;\n}\n\n")
        require("bs->ExitBootServices(" not in code, "unexpected exit")
        script = replace_region(script, '            wait("vm: B fixture verified")', "        finally:", REFUSED)
    else:
        script = once(script, "len(raw) == 474070", "len(raw) == n")
        script = replace_region(script, "            original = bytearray(n)", "            require(snapshot(src,n)",
                                "            original = bytearray(raw)\n")
        script = once(script, '            print(line.decode())', '''            print(line.decode())
            require(line == b"MUYU-STAGE force=0 initRecovery=0 fsRecovery=0 mode=0 modules=modules.load "
                            b"fstab=Q cfg=a early=a later=a current=a active=b sources=1", "mode and slots")
            require(data.count(b"MUYU-FILES fstab=12215 modules=1941 equal=1") == 1, "archive check")
            print("PASS vendor fstab and ordinary module list byte-for-byte")''')
    (wd/"synthetic.c").write_text(code)
    link(wd)
    digest = sha256((wd/"synthetic.efi").read_bytes()).hexdigest()
    script = once(script, "2986751783a975673e8846d11651ec8fd493841d442404bd4e05e3ba058d1a37", digest)
    (wd/"run.py").write_text(script)
    print("QEMU", case, digest)
    return wd


if __name__ == "__main__":
    require(Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents
            and Path.cwd().name == "vendor32", "disposable QEMU lab only")
    read("diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
    read("virtual.py", "19e3ef8a30db455cb9af3d1e11d0f314efa611990ca76fabb1f0fd398dfec5e0")
    read("fixtures.py", "0681fa057d2517451183955011c9c40f375aaaa297aa691c626e454eac65c8ee")
    read("references.py", "d7251cb513a68474dfc0a2d32d915a0132dee17b279d56b73fedbb9a0f35e8f5")
    read("stage26/geometry.json", "51e94b8f36cd499a6e4956735e1d717c8ea78688ca4a2eba09b110c6717db12e")
    cases = sys.argv[1:] or list(CASES)
    require(set(cases) <= set(CASES) and len(set(cases)) == len(cases), "case")
    common = make_inputs()
    for name in cases:
        subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                       cwd=build(name, *common), check=True, timeout=160)

# SPDX-License-Identifier: MIT
"""Verify GKI -> picker -> mainline via the virtual 4 MiB ramoops region."""
from hashlib import sha256
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zlib

from vendor32 import read, require, numbers, record

P = Path("menu/prefilled/dual")
TOOL = "/project/Mu_Basecore/BaseTools/Source/C/bin/TianoCompress"


def run(*args, **kw):
    return subprocess.run(args, check=True, timeout=40, **kw)


def ram_tree(path, kind):
    node = "/reserved-memory/ramoops@a7000000"
    run("fdtput", "-c", path, node)
    run("fdtput", "-ts", path, node, "compatible", "ramoops")
    for key, cells in [("reg", [0, 0xa7000000, 0, 0x400000]), ("console-size", [0x200000]),
                       ("pmsg-size", [0x200000]), ("mem-type", [kind])]:
        run("fdtput", "-tx", path, node, key, *[f"{v:x}" for v in cells])
    return path.read_bytes()


def compile_init(wd, source, command, tag):
    import diskless
    run(command, "-Wall", "-Wextra", "-Werror", "-static", "-Os", "-s",
        '-DRUN_ID="'+tag+'"', source, "-o", "pid", cwd=wd)
    init = (wd/"pid").read_bytes()
    rows = [(d, 0o40755, b"", 0, 0) for d in ("dev", "proc", "sys", "pstore")]
    return diskless.archive(rows + [("dev/console", 0o20600, b"", 5, 1), ("dev/kmsg", 0o20600, b"", 1, 11),
                                    ("init", 0o100755, init, 0, 0)])


def receiver(wd, tag):
    from virtual import once
    # Work on a private copy only. Keep offsets fixed with zero-filled space.
    image = read(P/"Image", "326e59999e71f51a821ed297f50a9d6e6589a0ca40e82ae0c1c9d7c26874eb8b")
    old = read("../lab/muyu.dtb", "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466")
    cpio = read("../k32/usr/initramfs_inc_data", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba")
    read(P/"virt-el1.dtb", "96a3f1b4727efab0a0ce13dc2531df5a75ad2233e5df4c228381634225664377")
    shutil.copyfile(P/"virt-el1.dtb", wd/"rx.dtb")
    dt = ram_tree(wd/"rx.dtb", 0)
    test = compile_init(wd, "pmsg32.c", "gcc", tag)
    require(len(dt)<len(old) and len(test)<len(cpio), "receiver size")
    image = once(once(image, old, dt.ljust(len(old), b"\0")), cpio, test.ljust(len(cpio), b"\0"))
    (wd/"Image").write_bytes(image)
    run(TOOL, "-e", "--uefi", "-o", "linux.z", "Image", cwd=wd)
    run(TOOL, "-d", "--uefi", "-o", "check-image", "linux.z", cwd=wd)
    require((wd/"check-image").read_bytes() == image, "roundtrip")
    z = (wd/"linux.z").read_bytes()
    loader = read("../lab/loader.c", "65fbc20b43652f3f376fe760da94a1e9ff6adb9b4005455962c10695d7598b72")
    (wd/"rx.c").write_bytes(once(loader, b"0x1d59040U", b"0x1d58040U"))
    inc = "/project/Mu_Basecore/MdePkg/Include"
    run("clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
        "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64", f"-DPACK_SIZE={len(z)}U",
        f"-DPACK_CRC={zlib.crc32(z)}U", f"-DRAW_CRC={zlib.crc32(image)}U", "-c", "rx.c", "-o", "rx.obj", cwd=wd)
    run("lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Launch", "/opt:ref",
        "/timestamp:0", "/nodefaultlib", "/out:loader-el1.efi", "rx.obj", cwd=wd)
    inputs = read(P/"prepare.py", "04dc86a23ae5579319956cdc89cf6eea3f250aeba016d7aaeb1c39c0b9b60b1b")
    (wd/"prepare.py").write_bytes(once(inputs, b"326e59999e71f51a821ed297f50a9d6e6589a0ca40e82ae0c1c9d7c26874eb8b",
                                     sha256(image).hexdigest().encode()))
    print("receiver Image", sha256(image).hexdigest(), "Linux test", len(test), "DT", len(dt))


def sender(wd):
    from virtual import once
    guest = read("guest32.cc", "fa102ce79ef8225e22a726b9700075c62653787ad61e745518463f9d3b4f1905").decode()
    guest = once(guest, "int main(void)", '#define SENDER\n#include "pmsg32.c"\nint main(void)')
    guest = once(guest, "\t\tstage();", r'''        stage();
        assert(prop && !strcmp(prop, "_a") && attempts == 1);
        int result = note_result();
        dprintf(1, "MUYU QEMU sender status=%d\n", result);
        assert(!result);''')
    (wd/"tx.cc").write_text(guest)
    data = compile_init(wd, "tx.cc", "g++", "20261228")
    require(len(data) < 2307770, "sender size")
    vendor = read("vendor.data", "a69f3b1fdbbc555686adf47f6537408dea026f5c2cc752388ebb345b046dcd72")
    block = vendor[:-205]+data.ljust(2307770+2374, b"\0")
    source, target = (block+record(vendor[-205:], slot) for slot in (b"b", b"a"))
    (wd/"initrd").write_bytes(source)
    return zlib.crc32(source), zlib.crc32(target)


def test(label):
    from virtual import link, once
    require(label in ("match", "stale"), "case")
    code = read(P/"synthetic.c", "251c293120e3ef0b580c17a4766bdacd0925fc45ae0ff99fa2778fd140c5904a").decode()
    script = read(P/"run.py", "7da436d3aa59cbd413651c88e56cdab86982b6e55bc1b405eab73385367cef85").decode()
    read(P/"record.h", "edc0b0b8940ac1c98c6dd2c86550585261a48838e38590fefed9e70eab4dcd49")
    old = read(P/"virt.dtb", "496329e75edbe398caa6e3026a5a1bb16274fb579dd7998bb5b5c9657a217f70")
    wd = Path("menu")/label/"dual"
    shutil.copytree(P, wd, ignore=shutil.ignore_patterns("result", "synthetic.obj", "synthetic.efi"))
    shutil.copyfile("pmsg32.c", wd/"pmsg32.c")
    receiver(wd, "20261228" if label=="match" else "20261229")
    a, b = sender(wd)
    tree = ram_tree(wd/"virt.dtb", 2)
    handoff = subprocess.run(["./check"], input=tree, check=True, capture_output=True).stdout
    require(len(handoff) == len(tree)+68, "ramoops tree")
    code = once(code, numbers(old), numbers(tree))
    code = once(code, "455544945U", f"{a}U")
    code = once(code, "1267937964U", f"{b}U")
    code = once(code, "handoff, 10532, &crc)) || crc != 466286871U",
                f"handoff, {len(handoff)}, &crc)) || crc != {zlib.crc32(handoff)}U")
    (wd/"synthetic.c").write_text(code)
    link(wd)
    for name, before in [("synthetic.efi", "ad9817a76634bcad0fc60ec7e85f60207215dcec4b65325adb349df86c209cab"),
                         ("loader-el1.efi", "f2ffaf832c0198b7eed71de806323fcf091f8fc1b497d1614c50058f58eb984a")]:
        script = once(script, before, sha256((wd/name).read_bytes()).hexdigest())
    script = once(script, '            if b"Run /init as init process" in buf:',
                  '''            if b"MUYU QEMU return status=" in buf:
                require(b"Run /init as init process" in buf, "Linux PID 1")
                status, = re.findall(rb"MUYU QEMU return status=([0-9]+)", buf)
                print("Linux readback", status.decode())
                require(status == b"EXPECT", "unexpected pmsg status")'''.replace("EXPECT", "0" if label=="match" else "5"))
    script = once(script, '            command("system_reset")', '''            require(b"MUYU QEMU sender status=0" in data, "no writer")
            mark = b"MUYU QEMU 32 20261228 fstab=Q a/a/a/b"
            require(mark in snapshot(0xa7200000, 128), "no mark in pmsg region")
            print("GKI placed one test message in reserved RAM")
            command("system_reset")''')
    script = once(script, '            frame("again")', '''            frame("again")
            require(mark in snapshot(0xa7200000, 128), "mark lost on reset")
            print("Message still present at picker")''')
    script = once(script, "for start,end in [(0xb6000000,", "for start,end in [(0xa7000000,0xa7400000),(0xb6000000,")
    (wd/"run.py").write_text(script)
    print("QEMU", label, "GKI tree bytes", len(tree), "guarded", len(handoff))
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"], cwd=wd, check=True, timeout=160)


if __name__ == "__main__":
    require(Path("/.dockerenv").is_file() and Path("/tmp") in Path.cwd().parents
            and Path.cwd().name == "vendor32", "isolated QEMU lab only")
    read("pmsg32.c", "218499a6352eece978e9a9e7cb51bebc20b6e61cde958613518da0052301d5b3")
    read("check", "ef4d55c4835f7898333b9756ad84974487b4ac6751c72e45daf4dc12a5e93f6b")
    read(TOOL, "a1f38cdba08e9de7f63b7907d676ddb3fa7855238b629635804e02b8388cfc3d")
    for name in sys.argv[1:] or ("match", "stale"):
        test(name)

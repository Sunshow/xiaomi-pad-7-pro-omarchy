# SPDX-License-Identifier: MIT
"""Run the stock IBootControl v1 service in a diskless, isolated QEMU guest."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def require(ok, why):
    if not ok:
        raise ValueError(why)


def pin(path, digest):
    p = Path(path)
    require(p.is_file() and not p.is_symlink() and sha256(p.read_bytes()).hexdigest() == digest, path)
    return p


def files(client, tmp):
    for name, digest in [
        ("service.sha256", "38141779ade10abb6fca72014c147ba28ede45d648ee04c702bd3f815e39d3fd"),
        ("guest.c", "37fb134f8ebbc5433fc99e05b2f52d32fcdf679c428f8316016bf4f3039a0687"),
        ("reader.c", "54089ecf3d7400f4ecb30d4052b41583f5a4a63d74993c6b4ebd25df3142c91c"),
        ("directory.h", "699688149e290d87dc2efa69ca34a9a022076c7f9ae23bb078552213693ea1b1"),
        ("fixture.py", "cf6b926d9d291d1e317ed4d3ab6843a39de1de35a771ffc74359dbcb58ac87c4"),
        ("cases.py", "229fa4176ea1a8b74a6f97572ddd8c75eeab2964681633bd9b02bf47695a4e32"),
        ("../probe/diskless.py", "8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5"),
    ]:
        pin(client / name, digest)
    sys.path.extend([str(client), str(client.parent / "probe")])
    sys.path.insert(0, str(Path.cwd()))
    from layout import labels, model
    from cases import area
    from fixture import CASES, table
    from diskless import archive

    spec = pin("IBootControl.aidl", "b94e0de5aa02b9733513311e018a0a89f4951d0b746c64ec8686d75b7491d70d")
    methods = [s.strip() for s in spec.read_text().splitlines() if s.startswith("  ") and s.endswith(");")]
    require(methods[8] == "void setActiveBootSlot(in int slot);", "Binder dispatch number")
    reader = (client / "reader.c").read_text()
    for mark, value in [
        ("static int reader(", '#include "transaction.h"\nstatic int reader('),
        ("    AIBinder_decStrong(b);", "    trial(b,current,next,sa,sb,merge);\n    AIBinder_decStrong(b);"),
    ]:
        require(reader.count(mark) == 1, "unexpected test client source")
        reader = reader.replace(mark, value)
    (tmp / "client.c").write_text(reader)
    # Synthetic fixtures only. Includes the two retry counts seen in the field.
    CASES["ready"] = (0x77, 0x72, "a/3/0")
    CASES["complete"] = (0x72, 0x77, "b/3/0")
    samples = {"query": "ready", "sealed": "ready", "target_b": "ready",
               "historical": "other", "already_b": "complete",
               "wide_ro": None, "wide": None, "wide_alias": None}
    names = labels()
    require(len(names) == 59 and names[10] == "boot_a" and names[38] == "boot_b", "test labels")
    (tmp / "names.inc").write_text("".join('"' + n + '",\n' for n in names))
    (tmp / "samples.inc").write_text("".join(
        '{"%s","_a",1,1,0,0,""},\n' % key for key in samples))
    dirs = ("dev dev/block dev/block/bootdevice dev/block/bootdevice/by-name proc sys system "
            "system/bin system/lib64 samples vendor vendor/etc vendor/bin vendor/bin/hw labfs etc")
    rows = [(d, 0o40755, b"", 0, 0) for d in dirs.split()]
    for name, major, minor in [("console", 5, 1), ("null", 1, 3), ("urandom", 1, 9), ("zero", 1, 5)]:
        rows.append(("dev/" + name, 0o20666, b"", major, minor))
    rows.extend(("samples/" + n, 0o100400, table(k)[0] if k else model(), 0, 0) for n, k in samples.items())
    rows.extend(("samples/" + n, 0o100444, n.encode(), 0, 0) for n in ("observe", "request"))
    rows.extend([("samples/prop_a", 0o100444, area("_a", True), 0, 0),
                 ("vendor/etc/fstab.muyu-lab", 0o100444,
                  b"/dev/block/bootdevice/by-name/misc /misc emmc defaults defaults\n", 0, 0)])
    for line in (client / "service.sha256").read_text().splitlines():
        digest, path = line.split()
        require(re.fullmatch(r"service/[a-zA-Z0-9._+@-]+", path), "unexpected staged path")
        dep = pin(client / path, digest)
        name = {"linker64": "system/bin/", "android.hardware.boot-service.qti": "vendor/bin/hw/"}
        rows.append((name.get(dep.name, "system/lib64/") + dep.name, 0o100755, dep.read_bytes(), 0, 0))
    flags = ["-Wall", "-Wextra", "-Werror", "-O2"]
    subprocess.run(["/usr/bin/clang-18", "--target=aarch64-linux-android35", "-fuse-ld=lld-18",
                    "-ffreestanding", "-nostdlib", "-fpie", "-pie", *flags, "-I.",
                    "-Wl,-dynamic-linker,/system/bin/linker64,-z,now,-z,relro,--no-undefined",
                    "-L" + str(client / "service"), tmp / "client.c", "-lbinder_ndk", "-lc",
                    "-o", tmp / "reader"], check=True, timeout=25)
    subprocess.run(["/usr/bin/gcc", "-std=gnu11", *flags, "-ffunction-sections", "-Wl,--gc-sections",
                    "-static", "-DTEST_BINDER", "-I" + str(tmp), "-I" + str(client),
                    "ram.c", "-lz", "-o", tmp / "guest"], check=True, timeout=25)
    rows.extend([("init", 0o100755, (tmp / "guest").read_bytes(), 0, 0),
                 ("system/bin/reader", 0o100755, (tmp / "reader").read_bytes(), 0, 0)])
    require(len(rows) == len({row[0] for row in rows}), "duplicate archive files")
    (tmp / "initrd").write_bytes(archive(rows))
    for name in ("guest", "reader", "initrd"):
        print(name, sha256((tmp / name).read_bytes()).hexdigest(), flush=True)


def main(root, name):
    os.umask(0o077)
    os.environ["PATH"] = "/usr/bin:/bin"
    lab = Path.cwd()
    require(lab == Path(__file__).resolve().parent and
            re.fullmatch(r"/tmp/m15-placement\.\w+/bundle-m46\.\w+", str(lab)) and
            root.resolve() == root and root.parent == lab.parent and re.fullmatch(r"bundle-m43\.\w+", root.name)
            and Path("/.dockerenv").is_file() and len(Path("/proc/net/route").read_text().splitlines()) == 1
            and not any(p.is_block_device() for p in Path("/dev").rglob("*")), "offline laboratory only")
    require(re.fullmatch("return[0-9]+", name) and not Path(name + ".log").exists(), "new result only")
    for tool, digest in [
        ("gcc", "12e0b13fbf7cdf59370787d592b893331513482b1b4dd8a860f5bd96c9cd4cad"),
        ("clang-18", "6d99f6207153b8b2063ace5d2a6177debaf6a6b6f31649e03afac07b98ba0b4d"),
        ("ld.lld-18", "f8835e48488195c65fb3dcb946053284ddf6b1369922893785209a9073c4e57b"),
        ("lz4", "81182486af7f01a69c2b704ce974ee843952eaa344fa75503c92e80bd9eed419"),
        ("qemu-system-aarch64", "819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2"),
    ]:
        pin((Path("/usr/bin") / tool).resolve(), digest)
    kernel = pin(root / "verified/gki.raw", "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1")
    with TemporaryDirectory(dir=lab) as directory:
        tmp = Path(directory)
        files(root / "client", tmp)
        from review import check_vm
        args = ["/usr/bin/qemu-system-aarch64", "-no-user-config", "-nodefaults", "-machine",
                "virt,accel=tcg,gic-version=3,virtualization=on", "-cpu", "cortex-a710", "-smp", "2",
                "-net", "none", "-display", "none", "-monitor", "none", "-serial", "file:serial",
                "-m", "2048", "-no-reboot", "-kernel", kernel, "-initrd", "initrd", "-append",
                "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=4 init=/init panic=1 muyu.synthetic_only=1"]
        try:
            subprocess.run(args, cwd=tmp, stdin=subprocess.DEVNULL, check=True, timeout=90)
        finally:
            if (tmp / "serial").is_file():
                data = (tmp / "serial").read_bytes()
                with open(name + ".log", "xb") as dest:
                    dest.write(data)
                text = data.decode(errors="replace").replace("\r", "")
                print(text[-5400:])
                print(name, sha256(data).hexdigest())
        check_vm(text)
        print("Reproduced both clean and partial failures on synthetic devices.")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])

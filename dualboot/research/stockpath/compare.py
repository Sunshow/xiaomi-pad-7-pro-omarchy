# SPDX-License-Identifier: MIT
"""Compare unchanged release files and saved Linux inputs with stock libavb.

Run only in the offline build container. The seven slots in this fixture have
the A names expected by the existing strict test adapter. It is not a model
of the unlocked firmware. Never emit boot data or a reusable disk.
"""
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys

BLOCK = 4096
BASE = {
    # (first 4 KiB block in the existing synthetic test layout, SHA-256)
    "boot_a": (256, "b25b2e9917a13b7eec38025e24963d858e222f16faee676e284bf0d57ca56976"),
    "dtbo_a": (24832, "13318c09ac93d9596a9b6a7d45c0288b2d8b630a56676b19c89ebf32c27dcb6a"),
    "init_boot_a": (30976, "36013d30ee63f765d06903e29beadb8d3c440fed6d649bdc4c84f529c39731a4"),
    "recovery_a": (33024, "943f797e7a7d2063bf0bc103195e391283d84cc402c4785626c532dd0acf03ea"),
    "vbmeta_a": (58624, "6824f6704280a4a37376067a605d05791467f7272c5cc308062d6ce3067d5e77"),
    "vbmeta_system_a": (58880, "f67a3ad2c2d5f09e23ed4a453647d1ffd04241efda17753449530c6409983ad9"),
    "vendor_boot_a": (59136, "d5ea9cc44cf037bbf436a76260732d2dc47f48d37c6e1dd20f1e17ed571e97d8"),
}
OTHER = {
    "init_boot_a_kernelsu_current": ("init_boot_a", "0eef2dd40920c6a1f136639c8886ee35c026845184d4c94dc8208a27a5769b8b"),
    "vbmeta_b": ("vbmeta_a", "9700d7779b0dca5054ec7b6cab3e22c235ce281b335e737e8221c88fa07af025"),
    "boot_b": ("boot_a", "1cc350c0ea3101738507cd6f99f9b56f645751faf741727192eeabefdd61b471"),
    "ram45": ("boot_a", "d78775cd60a7a97f869d7c7444fd90687a13a3d6553e5f7b29e8c8bafe169d44"),
    "vendor_boot_b": ("vendor_boot_a", "bf06c9aa55fd4a6be78600e1f05c7885e798a9b4b88e128f0b65f374a82b08d0"),
}
TOOLS = {"verify": "7a641495b77761b5faf5bd63be70cff467af78bc5efc4a83ac671b96f63a5497",
         "verify-san": "b35b531223fb34d935a0077e021d9699dba36042b1b300747986f164f588f322"}


def require(ok):
    if not ok:
        raise ValueError("Unexpected laboratory input or result")


def regular(p):
    require(p.is_file() and not p.is_symlink())


def measure(p, digest):
    regular(p)
    require(p.stat().st_size <= 100 << 20)
    with p.open("rb") as f:
        h = sha256()
        for buf in iter(lambda: f.read(1 << 20), b""):
            h.update(buf)
    require(h.hexdigest() == digest)


def fixture(fd, root, changes):
    require(len(changes) == len({OTHER[k][0] for k in changes}))
    names = {OTHER[k][0]: k for k in changes}
    layout = root / "test-1/guest.raw"
    regular(layout)
    with layout.open("rb") as f:
        head = f.read(6 * BLOCK)
    require(sha256(head).hexdigest() == "4b38f1dc7a5ab5be52eab9f1b57f339f911e01207961c43f4c68163fefe75c88")
    os.ftruncate(fd, 2854656 * BLOCK)
    require(os.pwrite(fd, head, 0) == len(head))
    ends = [start for start, _ in BASE.values()][1:] + [83712]
    for (name, (start, pin)), end in zip(BASE.items(), ends, strict=True):
        if name in names:
            source = Path(names[name] + ".img")
            pin = OTHER[names[name]][1]
        else:
            source = root / "verified" / (name + ".img")
        regular(source)
        require(source.stat().st_size <= (end - start) * BLOCK)
        pos, h = start * BLOCK, sha256()
        with source.open("rb") as stream:
            for buf in iter(lambda: stream.read(1 << 20), b""):
                h.update(buf)
                require(pos + len(buf) <= end * BLOCK)
                if buf.count(0) != len(buf):
                    require(os.pwrite(fd, buf, pos) == len(buf))
                pos += len(buf)
        require(h.hexdigest() == pin)
    seals = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW
    fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
    require(fcntl.fcntl(fd, fcntl.F_GET_SEALS) == seals)


def run(root, changes):
    fd = os.memfd_create("release-comparison", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        fixture(fd, root, changes)
        results = []
        for tool, pin in TOOLS.items():
            path = root / "build-local" / tool
            measure(path, pin)
            with open(f"/proc/self/fd/{fd}", "rb") as stream:
                r = subprocess.run([path, "stock"], stdin=stream, capture_output=True, timeout=40)
            rows = r.stderr.decode("ascii").splitlines()
            status, = [v[4:] for v in rows if v.startswith("AVB ")]
            require(not any("Sanitizer" in v or "runtime error" in v for v in rows))
            if changes:
                expected = "ERROR_INVALID_METADATA" if changes in (("boot_b",), ("ram45",)) else "ERROR_VERIFICATION"
                require(r.returncode == 1 and not r.stdout and status == expected)
            else:
                require(r.returncode == 0 and r.stdout and status == "OK")
                require(rows[-1] == "verified metadata=4 payloads=5 floors=4 bytes=12928")
            errors = [s.partition("ERROR: ")[2] for s in rows if "ERROR: " in s]
            results.append((status, errors))
        require(results[0] == results[1])
        if "vbmeta_b" in changes:
            require(any(s.endswith("HASH_MISMATCH") for s in results[0][1]))
        elif changes in (("ram45",), ("boot_b",)):
            require("Footer magic is incorrect." in results[0][1])
        elif changes:
            partition = OTHER[changes[0]][0]
            require(results[0][1] == [partition + ": Hash of data does not match digest in descriptor."])
        print("+".join(changes) or "factory", *results[0], flush=True)
    finally:
        os.close(fd)


def main(root):
    require(Path("/.dockerenv").is_file() and Path("/proc/net/route").read_text().count("\n") == 1)
    require(re.fullmatch(r"/tmp/m15-placement\.\w+/bundle-m46\.\w+", str(Path.cwd())))
    require(root.resolve() == root and root.parent.parent == Path.cwd().parent and
            re.fullmatch(r"bundle-m43\.\w+", root.parent.name) and root.name == "verified")
    require(not any(p.is_block_device() for p in Path("/dev").rglob("*")))
    for changes in [(), *((k,) for k in OTHER), ("vbmeta_b", "boot_b", "vendor_boot_b"),
                    ("vbmeta_b", "ram45", "vendor_boot_b")]:
        run(root, changes)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

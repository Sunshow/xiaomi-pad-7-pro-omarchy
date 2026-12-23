"""Make and re-read the muyu RAM-only Android boot v4 candidate in /test."""
import hashlib
from pathlib import Path
import os
import struct
import subprocess
import tempfile
import tomllib

MB = 1 << 20
PAGE = 4096
DISK_SIZE = 0x3cd0000
HDR = struct.Struct("<8s9I1536sI")
FIXED = {
    "Image": "6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935",
    "muyu.dtb": "66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466",
}
FILES = {"unixnu.toml": "UniXNU/unixnu.toml", "Image": "muyu/Image", "muyu.dtb": "muyu/muyu.dtb"}


def require(condition, description):
    if not condition:
        raise ValueError(description)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(*args):
    subprocess.run(args, check=True)


def padded(data):
    return data + bytes(-len(data) % PAGE)


def make_disk(disk, files, size):
    with disk.open("xb") as f:
        f.truncate(size)
    run("mkfs.fat", "--invariant", "-F", "16", "-n", "MUYU", disk)
    dirs = sorted({Path(v).parent.as_posix() for v in files.values()})
    run("mmd", "-i", disk, "::/EFI", *["::/EFI/" + d for d in dirs])
    for src, dst in files.items():
        run("mcopy", "-i", disk, src, "::/EFI/" + dst)
    run("fsck.fat", "-n", disk)


def verify_disk(disk, files):
    with tempfile.TemporaryDirectory() as tmp:
        for src, dst in files.items():
            check = Path(tmp) / Path(src).name
            run("mcopy", "-i", disk, "::/EFI/" + dst, check)
            require(digest(check) == digest(src), dst)
            print("readback", dst, digest(src))


def verify_volume():
    fv = Path("/project/Build/muyuPkg/RELEASE_CLANGPDB/FV")
    refs = {r[0].upper(): r[1] for line in (fv / "Guid.xref").read_text().splitlines()
            if len(r := line.split()) >= 2}
    modules = [refs[line.split()[1].upper()] for line in (fv / "FVMAIN.Fv.txt").read_text().splitlines()
               if line.startswith("0x")]
    allowed = Path("volume.txt").read_text().split()
    require(sorted(modules) == sorted(allowed), "unexpected firmware contents: " + str(modules))
    require(digest(fv / "SILICIUM_UEFI.fd") == digest("SILICIUM_UEFI.fd"), "stale FD")
    print("firmware", " ".join(modules))


def build():
    # mtools records directory-entry times. Use the tested RAM / 04 build
    # time in UTC so re-packaging the same inputs gives the exact same file.
    os.environ.update(SOURCE_DATE_EPOCH="1797986544", TZ="UTC")
    for name, expected in FIXED.items():
        require(digest(name) == expected, "wrong input: " + name)
    verify_volume()
    cfg = tomllib.loads(Path("unixnu.toml").read_text())
    require(cfg["boot"] == dict(default="omarchy", timeout=15, fallback_timeout=15, rotate=0),
            "boot policy")
    entries = cfg["entry"]
    require([(e["id"], e["type"], e.get("action")) for e in entries] == [
        ("omarchy", "linux", None), ("reset", "action", "reset"), ("shutdown", "action", "shutdown"),
        ("fastboot", "action", "fastboot")
    ], "menu")
    require(entries[0]["path"] == "/EFI/muyu/Image" and entries[0]["dtb"] == "/EFI/muyu/muyu.dtb",
            "linux entry")
    stub = Path("MuyuBoot.bin").read_bytes()
    fd = Path("SILICIUM_UEFI.fd").read_bytes()
    dtb = Path("muyu.dtb").read_bytes()
    require(stub[56:60] == b"ARM\x64" and len(stub) % 16 == 0 and not any(stub[16:24]), "stub")
    require(len(fd) == 3 * MB and fd[40:44] == b"_FVH", "firmware")
    require(struct.unpack_from(">II", dtb) == (0xd00dfeed, len(dtb)), "dtb")
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        disk, check = Path(tmp) / "disk", Path(tmp) / "check"
        make_disk(disk, FILES, DISK_SIZE)
        payload = disk.read_bytes()
        require(len(payload) == DISK_SIZE and payload[510:512] == b"\x55\xaa" and
                struct.unpack_from("<I", payload, 32)[0] * 512 == DISK_SIZE and
                payload[54:62] == b"FAT16   ", "FAT16 geometry")
        size = len(stub) + len(fd) + len(payload)
        kernel = stub[:16] + struct.pack("<Q", size) + stub[24:] + fd + payload + dtb
        require(HDR.size == 1584, "header")
        header = HDR.pack(b"ANDROID!", len(kernel), 0, 469762474, HDR.size, 0, 0, 0, 0, 4, b"", 0)
        boot = padded(header) + padded(kernel)
        require(len(boot) < 64 * MB, "boot image too large")
        candidate = Path(tmp) / "muyu-menu-ram.img"
        candidate.write_bytes(boot)
        with candidate.open("rb") as f:
            require(f.read(PAGE) == padded(header), "header readback")
            data = f.read()
        end = struct.unpack_from("<Q", data, 16)[0]
        require(end == size and data[end:] == dtb + bytes(-len(kernel) % PAGE), "DTB readback")
        require(data[len(stub):len(stub) + len(fd)] == fd, "FD readback")
        check.write_bytes(data[len(stub) + len(fd):end])
        require(digest(disk) == digest(check), "FAT readback")
        verify_disk(check, FILES)
        print(f"stub={len(stub)} FD={len(fd)} disk={len(payload)} dtb={len(dtb)} total={len(boot)}")
        print(digest(candidate), candidate.name)
        os.replace(candidate, candidate.name)


if __name__ == "__main__":
    build()

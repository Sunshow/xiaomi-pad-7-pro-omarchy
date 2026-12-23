"""Forensic check of the historical RAM / 02 compressed image only."""
import ctypes as c
from pathlib import Path
import struct
import subprocess
import sys

root = Path("/project/Mu_Basecore/MdePkg")
subprocess.run(["gcc", "-O2", "-fPIC", "-shared", "-fshort-wchar", "-DMDEPKG_NDEBUG",
                "-fno-builtin", "-I" + str(root / "Include"), "-I" + str(root / "Include/AArch64"),
                str(root / "Library/BaseUefiDecompressLib/BaseUefiDecompressLib.c"),
                "tests/mu.c", "-o", "mu.so"], check=True)
lib = c.CDLL("./mu.so")
lib.UefiDecompressGetInfo.restype = lib.UefiDecompress.restype = c.c_uint64


def decode(chunk):
    dest = c.c_uint32()
    scratch = c.c_uint32()
    status = lib.UefiDecompressGetInfo(chunk, len(chunk), c.byref(dest), c.byref(scratch))
    if status or dest.value > 2**20 or scratch.value > 2**20:
        raise ValueError("GetInfo " + hex(status))
    buf = c.create_string_buffer(dest.value)
    status = lib.UefiDecompress(chunk, buf, c.create_string_buffer(scratch.value))
    if status:
        raise ValueError("Decompress " + hex(status))
    return buf.raw


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    # RAM / 02 used a different entry stub from the current raw image.
    start = 4096 + 336 + 3*1024*1024
    payload = image[start:]
    magic, total, size, num = struct.unpack_from("<8sQII", payload)
    assert magic == b"UNXNFAT1" and size == 1 << 20 and num == 72
    bad = []
    with open("mu.fat", "wb") as f:
        for i in range(num):
            offset, length = struct.unpack_from("<II", payload, 24 + 8*i)
            try:
                data = decode(payload[offset:offset+length])
                assert len(data) == size
                f.write(data)
            except ValueError as e:
                bad.append(i)
                print(i, hex(offset), length, e)
    print("Mu DXE", num, "chunks, failed", bad)
    sys.exit(bool(bad))

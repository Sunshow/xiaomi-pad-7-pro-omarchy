#!/usr/bin/env python3
"""Pack the tested 8 GiB muyu kernel as an unpadded Android v4 boot image.

Produces a new file only. No device access, partition operations or flashing.
Header layout: AOSP system/tools/mkbootimg/include/bootimg/bootimg.h.
"""
import argparse
import hashlib
import struct
from pathlib import Path

PAGE = 4096
OS_VERSION = 469762474  # Preserve the value from the tested v4 header.
CMDLINE = (b"root=PARTLABEL=linux rw rootwait console=tty0 loglevel=7 "
           b"ignore_loglevel clk_ignore_unused pd_ignore_unused initramfs_async=0")
DTB_NAME = "sm8635-xiaomi-muyu.dtb"
RAM = [(0xA1980000, 0x36680000), (0xE34B0000, 0x1C350000),
       (0x8C0000000, 0xC0000000), (0x980000000, 0x80000000)]


def pack(image, dtb):
    if image[56:60] != b"ARMd":
        raise ValueError("expected a raw arm64 Image")
    if len(dtb) < 40 or struct.unpack_from(">II", dtb) != (0xD00DFEED, len(dtb)):
        raise ValueError("invalid DTB header or size")
    if b"xiaomi,muyu\0" not in dtb or b"super-speed\0" not in dtb:
        raise ValueError("expected the muyu USB 3 device tree")
    if b"".join(struct.pack(">QQ", *bank) for bank in RAM) not in dtb:
        raise ValueError("expected the tested 8 GiB RAM layout")
    if image.count(dtb) != 1:
        raise ValueError("embedded DTB mismatch, rebuild setup.o and Image")
    payload = image + dtb
    padding = (-len(payload)) % PAGE
    if PAGE + len(payload) + padding >= 64 * 1024**2:
        raise ValueError("exceeds the tested boot image size limit")
    header = bytearray(PAGE)
    struct.pack_into("<8s4I", header, 0, b"ANDROID!", len(payload), 0, OS_VERSION, 1584)
    struct.pack_into("<I", header, 40, 4)
    header[44:44 + len(CMDLINE)] = CMDLINE
    return bytes(header) + payload + bytes(padding)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help=f"directory with Image and {DTB_NAME}")
    parser.add_argument("output", type=Path, help="new boot image file")
    args = parser.parse_args()
    try:
        data = pack((args.directory / "Image").read_bytes(),
                    (args.directory / DTB_NAME).read_bytes())
        with args.output.open("xb") as target:
            target.write(data)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(hashlib.sha256(data).hexdigest(), args.output, len(data), "bytes")


if __name__ == "__main__":
    main()

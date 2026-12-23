"""Run the real shim in QEMU with synthetic x0, DTB, and bootconfig inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import re
from pack import require, MB, DISK_SIZE

raw = Path("muyu-menu-ram.img").read_bytes()[4096:]
stub = Path("MuyuBoot.bin").read_bytes()
start = len(stub)
fd_end = start + 3*MB
data_end = fd_end + DISK_SIZE
disk = raw[fd_end:data_end]
marker = disk.index(b"MUYU05__PENDING!")
require(struct.unpack_from("<Q", raw, 16)[0] == data_end and
        raw[:16] + bytes(8) + raw[24:start] == stub, "entry")
require(disk.count(b"MUYU05__PENDING!") == 1, "unique report")
# Halt at FD entry to avoid any physical board I/O.
source = raw[:start] + bytes.fromhex("00000014") + raw[start+4:]
FD, FAT, BOX = 0xb0100000, 0xc8000000, 0xb00ff000


def tree(rd, length, args="", dt=None, reserved=0):
    android = "" if dt is None else 'firmware { android { slot_suffix = "' + dt + '"; }; };'
    props = "" if not rd else f"linux,initrd-start = <0 0x{rd:x}>; linux,initrd-end = <0 0x{rd+length:x}>;"
    mem = "" if not reserved else f"fixed@{reserved:x} {{ reg = <0 0x{reserved:x} 0 0x4000>; }};"
    dts = f"""/dts-v1/;
    / {{ #address-cells = <2>; #size-cells = <2>;
      chosen {{ bootargs = "{args}"; {props} }};
      reserved-memory {{ #address-cells = <2>; #size-cells = <2>; ranges; {mem} }};
      {android}
    }};"""
    return subprocess.run(["dtc", "-I", "dts", "-O", "dtb"], input=dts.encode(),
                          stdout=subprocess.PIPE, check=True).stdout


def trial(label, expected, *, x0=0xae000000, ram=0xac000000, size=22*MB, blob=None,
          suffix=b'"_b"', args="", dt=None, pad=0, bad=False, reserved=0,
          source_addr=0xa8000000, bad_disk=False, full=False):
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        wd = Path(name)
        img = source
        if bad_disk:
            i = fd_end + 510
            img = source[:i] + b"!" + source[i+1:]
        (wd / "image").write_bytes(img)
        (wd / "call").write_bytes(struct.pack("<4IQQ", 0x58000080, 0x580000a1,
                                             0xd61f0020, 0xd503201f, x0, source_addr))
        cmd = ["qemu-system-aarch64", "-M", "virt,accel=tcg", "-m", "3072", "-cpu", "cortex-a72",
               "-display", "none", "-net", "none", "-serial", "none", "-monitor", "stdio",
               "-device", f"loader,file=image,addr={source_addr:#x},force-raw=on",
               "-device", "loader,file=call,addr=0x90000000,force-raw=on,cpu-num=0"]
        if blob is None:
            blob = tree(ram, size, args, dt, reserved)
        if blob:
            (wd / "tree").write_bytes(blob)
            cmd.extend(["-device", f"loader,file=tree,addr={x0:#x},force-raw=on"])
        if ram and suffix:
            cfg = b'other="test"\nandroidboot.slot_suffix = ' + suffix + b'\n'
            footer = cfg + struct.pack("<II", len(cfg), sum(cfg) + bad) + b"#BOOTCONFIG\n" + bytes(pad)
            (wd / "tail").write_bytes(footer)
            cmd.extend(["-device", f"loader,file=tail,addr={ram+size-len(footer):#x},force-raw=on"])
        ops = ["stop", "info registers", f"pmemsave {BOX:#x} 24 box"]
        if expected:
            ops += [f"pmemsave {FAT+marker:#x} 16 report"]
            if full:
                ops += [f"pmemsave {FD:#x} {3*MB} fd", f"pmemsave {FAT:#x} {DISK_SIZE} disk"]
        with subprocess.Popen(cmd, cwd=wd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
            try:
                time.sleep(1.5)
                log = vm.communicate("\n".join(ops+["quit", ""]), timeout=20)[0]
            finally:
                if vm.poll() is None:
                    vm.kill()
        regs = re.search(r"PC=([0-9a-f]+)\s+X0?0=([0-9a-f]+)", log)
        require(regs and vm.returncode == 0, "registers")
        pc, actual = [int(v, 16) for v in regs.groups()]
        box = (wd / "box").read_bytes()
        if expected is None:
            require(source_addr <= pc < source_addr+start and not any(box), "guard")
        else:
            require(pc == FD and actual == x0, (label, hex(pc), hex(actual)))
            require(box == struct.pack("<8sQQ", b"UNXNRDK1", FAT, DISK_SIZE), "mailbox")
            report = (wd / "report").read_bytes()
            require(report == b"MUYU05__"+expected, (label, report, expected))
            if full:
                require((wd / "fd").read_bytes() == source[start:fd_end], "firmware copy")
                require((wd / "disk").read_bytes() == disk[:marker]+report+disk[marker+16:], "FAT copy")
        print("PASS", label, expected)


trial("padded B, exact FD and FAT copy", b"YY--BB\x00\x16", pad=3, full=True)
trial("three A sources", b"YYAAAA\x00\x16", args="androidboot.slot_suffix=_a", dt="_a", suffix=b"_a")
trial("conflict", b"YY-AB!\x00\x16", args="androidboot.slot_suffix=_a")
trial("bad checksum", b"YY--!!\x00\x16", bad=True)
trial("no trailer", b"YY----\x00\x16", suffix=None)
trial("no ramdisk", b"Y-----\x00\x00", ram=0)
trial("no x0", b"------\x00\x00", x0=0, ram=0, blob=b"")
trial("outside RAM", b"R-----\x00\x00", x0=0x10000000, ram=0, blob=b"")
trial("bad header", b"H-----\x00\x00", ram=0, blob=bytes(40))
trial("tree in mailbox", b"YY--BB\x01\x16", x0=BOX)
trial("initrd at FD", b"YY--BB\x02\x16", ram=FD)
trial("reserved conflict", b"YY--BB\x10\x16", reserved=FAT)
trial("source overlap", None, source_addr=0xb4000000, ram=0, blob=b"")
trial("bad FAT", None, bad_disk=True, ram=0, blob=b"")
if Path("base0.dtb").is_file():
    trial("A/B vendor tree without ABL changes", b"Y-----\x00\x00", ram=0,
          blob=Path("base0.dtb").read_bytes())

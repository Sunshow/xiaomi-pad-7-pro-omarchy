"""Run the real shim in QEMU with synthetic x0, DTB, and bootconfig inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import struct
import sys
import hashlib
import subprocess
import tempfile
import time
import re
from pack import require, MB, DISK_SIZE

raw = Path("muyu-menu-ram.img").read_bytes()[4096:]
stub = Path("MuyuBoot.bin").read_bytes()
cache_trial = sys.argv[1:] == ["--m18c"]
m18 = cache_trial or sys.argv[1:] == ["--m18"]
require(m18 or not sys.argv[1:], "usage: test_entry.py [--m18 | --m18c]")
if m18:
    if cache_trial:
        from pack_m18c import SHIM, TRIAL
    else:
        from pack_m18 import SHIM, TRIAL
    from span_m17 import PATH_OFFSET, checksum
    require(hashlib.sha256(stub).hexdigest() == SHIM, "M18 shim")
    require(hashlib.sha256(Path("muyu-menu-ram.img").read_bytes()).hexdigest() == TRIAL, "M18 input")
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
          source_addr=0xa8000000, bad_disk=False, full=False, anomaly=False, preload=False):
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        wd = Path(name)
        img = source
        if anomaly:
            require(m18 and full, "M18 guest control only")
            # Change a word only on the private, halted-before-FD guest.
            pos = fd_end + 0x26000 + 0x400180
            img = source[:pos] + bytes.fromhex("0000000300000004") + source[pos+8:]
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
        if preload:
            require(cache_trial and full, "preload only on cache test")
            # This tests physical memory bounds, not dirty cache semantics.
            for key, addr, value in (("before", FAT-4096, 0x6a), ("after", FAT+DISK_SIZE, 0xc7),
                                     ("overlay", FAT+0x420140, 0xa5)):
                (wd / key).write_bytes(bytes([value])*4096)
                cmd.extend(["-device", f"loader,file={key},addr={addr:#x},force-raw=on"])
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
        if preload:
            ops += [f"pmemsave {FAT-4096:#x} 4096 guard1", f"pmemsave {FAT+DISK_SIZE:#x} 4096 guard2"]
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
        if preload:
            require((wd / "guard1").read_bytes() == (wd / "before").read_bytes() and
                    (wd / "guard2").read_bytes() == (wd / "after").read_bytes(), "FAT guards")
        if expected is None:
            require(source_addr <= pc < source_addr+start and not any(box), "guard")
        else:
            require(pc == FD and actual == x0, (label, hex(pc), hex(actual)))
            require(box == struct.pack("<8sQQ", b"UNXNRDK1", FAT, DISK_SIZE), "mailbox")
            report = (wd / "report").read_bytes()
            require(report == b"MUYU05__"+expected, (label, report, expected))
            if full:
                require((wd / "fd").read_bytes() == source[start:fd_end], "firmware copy")
                expect = bytearray(img[fd_end:data_end])
                expect[marker:marker + 16] = report
                if m18:
                    pos = 0x26000 + PATH_OFFSET
                    block = (0x400180 - 0x3f8000) // 64 if anomaly else 0
                    sig = checksum(struct.unpack_from("<16I", expect, 0x26000 + 0x400180)) if anomaly else 0
                    require(expect[pos:pos+64] == bytes(64), "record reserve")
                    for i, address in enumerate((source_addr + fd_end, FAT)):
                        struct.pack_into("<QQIIII", expect, pos+i*32, address + 0x26000,
                                         sig, int(anomaly), block, block, 0x4d180000 + i)
                require((wd / "disk").read_bytes() == expect, "FAT copy")
                if m18:
                    # Export only the two observed records for the second
                    # QEMU test. No modified boot image leaves this guest.
                    filename = "path-alias.bin" if anomaly else "path-clean.bin"
                    if preload:
                        filename = "path-preload.bin"
                    with Path(filename).open("xb") as saved:
                        saved.write((wd / "disk").read_bytes()[pos:pos+64])
        print("PASS", label, expected)


trial("padded B, exact FD and FAT copy", b"YY--BB\x00\x16", pad=3, full=True)
if m18:
    trial("M18 alias before FAT copy", b"YY--BB\x00\x16", full=True, anomaly=True)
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

if cache_trial:
    trial("MAP 03, occupied destination and two boundary pages", b"YY--BB\x03\x15",
          x0=FAT+0x100000, ram=FAT+0x800000, size=21*MB, full=True, preload=True)

# SPDX-License-Identifier: MIT
"""Drive the picker through QMP in a disposable, network-free QEMU virt guest."""
from pathlib import Path
from hashlib import sha256
import json
import struct
import subprocess
import time

FB = 0xe3940000


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def run(wd, out, rd, dt, payload, tag, checked_pack):
    from handoff_m36 import kernel, start_pc, EFI, START
    select = tag.startswith(("select","measure","minimal"))
    damaged = tag.startswith(("bad","broken"))
    rehearsal = tag.startswith(("whole","mismatch"))
    invalid = tag.startswith("invalid")
    if damaged:
        disk = (wd / "data.fat").read_bytes()
        pack = checked_pack if checked_pack is not None else payload[:359022] + payload[-799:]
        check(disk.count(pack) == 1, "test pack")
        (wd / "data.fat").write_bytes(disk.replace(pack, pack[:-1]+bytes([pack[-1]^1])))
    serial = wd / "serial"
    args = ["/usr/bin/qemu-system-aarch64", "-no-user-config", "-M",
            "virt,accel=tcg,acpi=on,gic-version=3,virtualization=on",
            "-cpu", "cortex-a710", "-m", "3072", "-bios", EFI, "-net", "none",
            "-no-reboot", "-no-shutdown", "-display", "none", "-serial", "file:serial",
            "-monitor", "none", "-qmp", "stdio", "-device", "qemu-xhci", "-device", "usb-kbd",
            "-device", "loader,file=dt,addr=0xb68b0000,force-raw=on",
            "-device", "loader,file=rd,addr=0xb6ab1000,force-raw=on"]
    for name in ("boot", "data"):
        args += ["-drive", f"if=none,id={name},file={name}.fat,format=raw,readonly=on",
                 "-device", "virtio-blk-pci,drive="+name+(",bootindex=1" if name=="boot" else "")]
    if not select:
        args += ["-d","in_asm","-dfilter","0xffff800000000000..0xffffffffffffffff"]
    with (wd / "events").open("x") as f:
        for event in ("io_cmd","read","write","dsm","dsm_deallocate","copy","flush_ns","format_set"):
            print("pci_nvme_"+event, file=f)
    args += ["-drive", "file=guest.raw,format=raw,if=none,id=sim,snapshot=on",
             "-device", "nvme,drive=sim,serial=synthetic,logical_block_size=4096,physical_block_size=4096",
             "-trace", "events=events,file=nvme.log"]
    pos = 0

    def command(name, **params):
        vm.stdin.write(json.dumps(dict(execute=name,arguments=params))+"\n")
        vm.stdin.flush()
        while True:
            row = json.loads(vm.stdout.readline())
            if "event" not in row:
                check("return" in row, str(row))
                return row["return"]

    def snap(addr, n, virtual=False):
        if addr >= 1 << 63:
            addr -= 1 << 64
        command("memsave" if virtual else "pmemsave", val=addr, size=n, filename="snap")
        b = (wd/"snap").read_bytes()
        check(len(b)==n, "short snapshot")
        return b

    def wait(text, limit=20):
        nonlocal pos
        end = time.monotonic()+limit
        needle = text.encode()
        while vm.poll() is None and time.monotonic()<end:
            data = serial.read_bytes() if serial.exists() else b""
            where = data.find(needle,pos)
            if where >= 0:
                pos = where+len(needle)
                print("observed", text, flush=True)
                return
            if (b"Kernel panic" in data or b"Restarting system" in data or
                (select and b"muyu: StartImage:" in data)):
                break
            time.sleep(.1)
        raise ValueError("missing "+text)

    def key(name, event):
        command("human-monitor-command", **{"command-line":"sendkey "+name})
        wait("muyu: "+event)
        time.sleep(.2)

    def unchanged():
        check(snap(0xb68b0000,len(dt))==dt and snap(0xb6ab1000,len(rd))==rd and
              snap(0xb6001000,8)==struct.pack("<Q",0x51454d5552535631), "B source changed")
        print("PASS B archive, tree and guard intact")

    def default_linux():
        image = kernel("el2")
        stop = time.monotonic()+40
        pa = None
        while time.monotonic()<stop:
            time.sleep(.07)
            if pa is None:
                with (wd/"nvme.log").open("rb") as f:
                    pc = start_pc(f.read(4<<20), image[START:START+16], START)
                if not pc:
                    continue
                command("stop")
                base = pc-START
                pa = (base-int.from_bytes(snap(base+0x1bc3000,8,True),"little"))%(1<<64)
                check(0x40000000<=pa<=0x100000000-0x3e30000 and pa%0x200000==0, "base")
                for off,n in [(0x1734d08,218),(0x3c15f03,53),(0x1c70cac,84)]:
                    check(snap(pa+off,n)==image[off:off+n], "Linux identity")
                unchanged()
                command("cont")
            data = snap(pa+0x3c88128,1<<17)
            check(b"Kernel panic" not in data, "Linux panic")
            if b"Run /init as init process" in data:
                check(b"#M36 SMP" in data, "Linux banner")
                print("PASS Omarchy kernel #M36 reached /init")
                return
        raise ValueError("no Linux init")

    with subprocess.Popen(args,cwd=wd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as vm:
        try:
            check("QMP" in json.loads(vm.stdout.readline()),"QMP")
            command("qmp_capabilities")
            wait("config: 5 entries",35)
            wait("muyu: picker 3200x2136 timeout 15")
            start = time.monotonic()
            firmware = (wd/"nvme.log").read_bytes()
            check(firmware and firmware.endswith(b"\n"), "EFI trace")
            (out/"firmware").write_bytes(firmware)
            if select or damaged or invalid or rehearsal:
                key("down","selected 4")
                key("ret","confirm 4")
                check(snap(FB+0x1b00000,4)==bytes(4), "early exit")
                key("ret","start 4")
                if damaged or invalid or rehearsal:
                    wait("muyu: StartImage:")
                    if rehearsal:
                        wait("(4369)" if tag.startswith("mismatch") else "(4368)")
                    else:
                        wait("(432E)" if invalid else "(4305)")
                    wait("muyu: picker 3200x2136 timeout 0")
                    unchanged()
                    check(snap(FB+0x1b00000,4)==bytes(4), "premature transfer")
                    if rehearsal:
                        # The board source, private copy and scratch DT have separate extents.
                        # Read back the released regions before launching the Linux option.
                        command("stop")
                        for base,size in ((0xb2000000,0x22d0000),(0xb8000000,0x154e000),(0xba000000,0x200000)):
                            check(snap(base,size)==bytes(size),"dirty released pages at "+hex(base))
                        command("cont")
                        print("PASS zeroed GKI, private archive and scratch DT")
                    key("ret","start 0")
            else:
                wait("muyu: start 0",30)
                check(time.monotonic()-start>=14.7, "short timer")
            if select:
                wait("Linux version 6.1.75-android14",35)
                wait("Run /init as init process")
                command("stop")
                unchanged()
                command("cont")
                wait("init first stage completed!",100)
                wait("init second stage started!",125)
                if tag.startswith(("measure","minimal")):
                    wait("apexd-bootstrap: Activated 4 packages.",80)
                else:
                    wait("processing action (late-init)",240)
                    wait("... started service 'vendor.boot-qti' has pid",320)
                    wait("Check failed: bootcontrol_init()",65)
            else:
                default_linux()
            data = serial.read_bytes()
            check(data.count(b"muyu: start 0")==int(not select) and
                  data.count(b"muyu: start 4")==int(select or damaged or invalid or rehearsal) and
                  b"Kernel panic" not in data and b"Initramfs unpacking failed" not in data and
                  snap(FB+0x1b00000,4)==b"7SXE", "unexpected route")
            print("PASS",tag)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=15)
            for old,new in [("serial","serial"),("nvme.log","trace")]:
                if (wd/old).is_file():
                    content=(wd/old).read_bytes()
                    if new=="trace" and not select:
                        content=b"".join(line for line in content.splitlines(keepends=True)
                                         if line.startswith(b"pci_nvme_"))
                    with (out/new).open("xb") as f:
                        f.write(content)
                    print(new,len(content),sha256(content).hexdigest())
                    if old=="serial":
                        print("last",content.splitlines()[-5:])

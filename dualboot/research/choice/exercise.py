# SPDX-License-Identifier: MIT
"""Read-only QEMU menu test using two real kernels and synthetic root files."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from PIL import Image
from prepare import PINS, check
check(PINS)
check({"synthetic.efi": "24748ee6b2981a0ab4bc500d72b96eb36f56278ebfb4f4bbfc3eee1307a3a779",
       "virtual_panel.efi": "a7624c4612cfa57fbb1ba151dc7486d188dc9c280068b58e58c4fc8621701f09"})
from pack import DISK_SIZE, make_disk, require, verify_disk
from verify_handoff import start_pc, EFI, START

FB = 0xe3940000


def prepare(wd, case):
    files = {"lab.toml": "UniXNU/unixnu.toml", "virt-el2.dtb": "muyu/muyu.dtb",
             "loader-el2.efi": "muyu/Image", "synthetic.efi": "muyu/Lab.efi", "GKI.z": "muyu/GKI.z"}
    if case == "corrupt":
        data = bytearray(Path("GKI.z").read_bytes())
        data[-1] ^= 1
        (wd/"broken.z").write_bytes(data)
        files[str(wd/"broken.z")] = files.pop("GKI.z")
    elif case == "missing":
        del files["synthetic.efi"]
    elif case == "mismatch":
        cfg = Path("lab.toml").read_bytes().replace(b"/Lab.efi", b"/Image")
        (wd/"wrong.toml").write_bytes(cfg)
        files[str(wd/"wrong.toml")] = files.pop("lab.toml")
    for name, size, layout in [("boot", 24 << 20, {"virtual_panel.efi": "BOOT/BOOTAA64.EFI"}),
                               ("data", DISK_SIZE, files)]:
        make_disk(wd/(name+".fat"), layout, size)
        verify_disk(wd/(name+".fat"), layout)
    print(subprocess.check_output(["mdir", "-i", wd/"data.fat", "::/EFI/muyu"]).decode().splitlines()[-2])
    print("data sha256", hashlib.sha256((wd/"data.fat").read_bytes()).hexdigest())


def run(wd, out, case):
    args = ["qemu-system-aarch64", "-M", "virt,accel=tcg,gic-version=3,acpi=on,virtualization=on",
            "-cpu", "cortex-a710", "-m", "3072", "-bios", EFI, "-net", "none", "-no-reboot",
            "-display", "none", "-serial", "file:serial", "-monitor", "none", "-qmp", "stdio",
            "-device", "qemu-xhci", "-device", "usb-kbd", "-d", "in_asm", "-D", "trace",
            "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    for disk in ("boot", "data"):
        args += ["-drive", f"if=none,id={disk},file={disk}.fat,format=raw,readonly=on",
                 "-device", "virtio-blk-pci,drive="+disk]
    serial = wd/"serial"
    pos = 0

    def command(op, **kwargs):
        vm.stdin.write(json.dumps({"execute": op, "arguments": kwargs})+"\n")
        vm.stdin.flush()
        while True:
            reply = json.loads(vm.stdout.readline())
            if "event" not in reply:
                require("return" in reply, str(reply))
                return reply["return"]

    def snapshot(addr, n, virtual=False):
        if addr >= 1 << 63:
            addr -= 1 << 64
        command("memsave" if virtual else "pmemsave", val=addr, size=n, filename="snap")
        data = (wd/"snap").read_bytes()
        require(len(data) == n, "short QMP read")
        return data

    def frame(name):
        time.sleep(.45)
        data = snapshot(FB, 3200*2136*4)
        Image.frombytes("RGB", (3200, 2136), data, "raw", "BGRX").resize(
            (1440, 961), Image.Resampling.LANCZOS).save(out/(name+".png"))
        require(snapshot(FB+0x1b00000, 4) == bytes(4), "early exit")

    def wait(text, seconds=8):
        nonlocal pos
        deadline = time.monotonic()+seconds
        while vm.poll() is None and time.monotonic()<deadline:
            buf = serial.read_bytes() if serial.exists() else b""
            off = buf.find(text.encode(), pos)
            if off >= 0:
                pos = off+len(text)
                print("observed", text)
                return
            if b"Kernel panic" in buf:
                break
            time.sleep(.04)
        raise ValueError("missing "+text)

    def key(name, result):
        command("human-monitor-command", **{"command-line": "sendkey "+name})
        wait("muyu: "+result)
        time.sleep(.18)

    def linux():
        wait("boot: starting \\EFI\\muyu\\Image")
        raw = Path("Image").read_bytes()
        deadline = time.monotonic()+23
        while vm.poll() is None and time.monotonic()<deadline:
            time.sleep(.06)
            with (wd/"trace").open("rb") as f:
                pc = start_pc(f.read(4<<20), raw[START:START+16], START)
            if pc is not None:
                break
        else:
            raise ValueError("no start_kernel")
        command("stop")
        base = pc-START
        offset = int.from_bytes(snapshot(base+0x1bc3000, 8, True), "little")
        pa = (base-offset) % (1<<64)
        require(0x40000000 <= pa <= 0x100000000-0x3e30000 and pa % (2<<20)==0, "kernel mapping")
        for loc, n in [(0x1734d08, 218), (0x1c70cac, 84)]:
            require(snapshot(pa+loc, n) == raw[loc:loc+n], "banner/notes")
        command("cont")
        while vm.poll() is None and time.monotonic() < deadline:
            buf = snapshot(pa+0x3c88128, 1<<17)
            require(b"Kernel panic" not in buf, "panic")
            if b"Run /init as init process" in buf:
                require(b"M23 Linux src=" in buf, "version")
                print("confirmed #M23 banner, notes, /init")
                return
            time.sleep(.06)
        raise ValueError("no /init")

    with subprocess.Popen(args, cwd=wd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            require("QMP" in json.loads(vm.stdout.readline()), "QMP greeting")
            command("qmp_capabilities")
            wait("config: 5 entries", 25)
            if case == "mismatch":
                time.sleep(17)
                log = serial.read_bytes()
                require(b"muyu: picker" not in log and b"boot: starting" not in log and
                        snapshot(FB+0x1b00000,4)==bytes(4), "bad config ran")
                print("PASS mismatch")
                return
            wait("muyu: picker 3200x2136 timeout 15")
            start = time.monotonic()
            frame("default")
            if case == "default":
                wait("muyu: start 0", 24)
                require(time.monotonic()-start >= 14.7, "timer too short")
            else:
                if case == "navigation":
                    for keyname, target in [("up",3), ("up",2), ("up",1), ("up",4), ("up",0)]:
                        key(keyname, f"selected {target}")
                key("down", "selected 4")
                frame("android")
                key("ret", "confirm 4")
                frame("confirm")
                if case in ("cancel", "navigation"):
                    key("up", "cancel gki")
                    wait("muyu: selected 0")
                    if case == "cancel":
                        time.sleep(15.5)
                        require(b"muyu: start" not in serial.read_bytes(), "cancel restarted timer")
                    key("ret", "start 0")
                else:
                    key("ret", "start 4")
                    if case in ("corrupt", "missing"):
                        if case == "corrupt":
                            wait("lab: packed data rejected")
                        else:
                            wait("muyu: LoadImage: Not Found")
                        wait("muyu: picker 3200x2136 timeout 0")
                        frame("failed")
                        key("ret", "start 0")
            if case == "android":
                for text in ["boot: starting \\EFI\\muyu\\Lab.efi", "vm: start GKI", "vm: synthetic initrd supplied",
                             "Linux version 6.1.75-android14", "Load bootconfig: 865 bytes", "Run /init as init process",
                             "MUYU-LAB cfgA=1 cfgB=0 cmdA=0 cmdB=0 normal=0 vendor=1"]:
                    wait(text, 15)
            else:
                linux()
            log = serial.read_bytes()
            require(log.count(b"vm: start GKI") == int(case == "android") and
                    log.count(b"muyu: start 0") == int(case != "android") and
                    log.count(b"muyu: start 4") == int(case in ("android","missing","corrupt")) and
                    b"Kernel panic" not in log and b"Initramfs unpacking failed" not in log and
                    snapshot(FB+0x1b00000, 4) == b"7SXE", "wrong boot")
            print("PASS", case)
        finally:
            if vm.poll() is None:
                vm.terminate()
            vm.wait(timeout=10)
            if serial.exists():
                (out/"serial.log").write_bytes(serial.read_bytes().replace(b"\r", b""))


if __name__ == "__main__":
    case, folder = sys.argv[1:]
    require(case in ("default", "android", "cancel", "navigation", "missing", "corrupt", "mismatch"), "case")
    out = Path(folder)
    out.mkdir()
    with TemporaryDirectory() as d:
        prepare(Path(d), case)
        run(Path(d), out, case)

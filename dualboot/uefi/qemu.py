"""Exercise the built picker in a separate ARM64 VM, never with host storage."""
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time

from PIL import Image
from pack import FILES, make_disk, require, run


def probe():
    inc = "/project/Mu_Basecore/MdePkg/Include"
    run("clang", "--target=aarch64-windows-msvc", "-ffreestanding", "-fno-builtin", "-fshort-wchar",
        "-I" + inc, "-I" + inc + "/AArch64", "-c", "tests/probe.c", "-o", "probe.obj")
    run("lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Probe",
        "/nodefaultlib", "/out:probe.efi", "probe.obj")


def exercise(tmp, mode):
    disk, sock = tmp / "boot.fat", tmp / "mon"
    log = Path("qemu-" + mode + ".log")
    log.write_text("")
    files = dict(FILES)
    if mode == "missing":
        del files["Image"]
    elif mode != "linux":
        files["probe.efi"] = files.pop("Image")
    files["UniXNU.efi"] = "BOOT/BOOTAA64.EFI"
    make_disk(disk, files, (72 if mode == "linux" else 24) << 20)
    cmd = ["qemu-system-aarch64", "-machine", "virt,accel=tcg", "-cpu", "cortex-a72", "-m", "1024",
           "-bios", "/usr/share/qemu-efi-aarch64/QEMU_EFI.fd",
           "-device", "virtio-gpu-pci", "-device", "qemu-xhci", "-device", "usb-kbd",
           "-drive", f"if=none,id=boot,file={disk},format=raw,snapshot=on",
           "-device", "virtio-blk-pci,drive=boot", "-display", "none",
           "-serial", "file:" + str(log), "-monitor", f"unix:{sock},server=on,wait=off",
           "-net", "none", "-no-reboot"]
    trace = tmp / "insn"
    if mode == "linux":
        cmd += ["-d", "in_asm", "-D", str(trace),
                "-dfilter", "0xffff800000000000..0xffffffffffffffff"]
    proc = subprocess.Popen(cmd)
    pos = 0

    def wait(marker, timeout=18):
        nonlocal pos
        until = time.monotonic() + timeout
        while time.monotonic() < until and proc.poll() is None:
            data = log.read_text(errors="replace")
            at = data.find(marker, pos)
            if at >= 0:
                pos = at + len(marker)
                print("saw", marker)
                return
            time.sleep(0.05)
        raise RuntimeError("missing " + marker)

    def monitor(command=None):
        if command is not None:
            s.sendall((command + "\n").encode())
        data = b""
        while not data.endswith(b"(qemu) "):
            chunk = s.recv(8192)
            require(chunk, "monitor EOF")
            data += chunk

    def dump(name):
        time.sleep(0.35)
        monitor(f"screendump {tmp}/screen.ppm")
        with Image.open(tmp / "screen.ppm") as frame:
            frame.save(name + ".png")

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            wait("muyu: picker", 35)
            wait("timeout 15", 3)
            start = time.monotonic()
            s.settimeout(5)
            s.connect(str(sock))
            monitor()  # Consume only the initial prompt, no extra command.
            if mode == "keys":
                time.sleep(0.3)
                for key, result in [("down", "selected 1"), ("ret", "confirm 1"),
                                    ("up", "selected 1"), ("down", "selected 2"),
                                    ("ret", "confirm 2"), ("down", "selected 2"),
                                    ("down", "selected 3"), ("ret", "confirm 3"),
                                    ("down", None), ("ret", "cancel fastboot"),
                                    ("ret", "confirm 3"), ("up", "cancel fastboot"),
                                    ("down", "selected 0")]:
                    monitor("sendkey " + key)
                    if result is None:
                        time.sleep(1.3)
                        continue
                    wait("muyu: " + result, 5)
                    if result == "confirm 1":
                        dump("confirm")
                    if result == "confirm 3":
                        dump("fastboot")
                time.sleep(15.2)
                require("muyu: start" not in log.read_text(errors="replace"), "countdown not stopped")
                monitor("sendkey ret")
            elif mode == "timer":
                dump("preview")
            wait("muyu: start 0", 30)
            require(time.monotonic() - start >= 14.8, "timeout too short")
            if mode != "missing":
                wait("boot: starting")
            if mode == "linux":
                # #11 forces console=tty0. Check translated AArch64 instructions
                # at start_kernel (offset from #11 System.map), not serial output.
                offset = 0x1c80954
                image = Path("Image").read_bytes()
                want = int.from_bytes(image[offset:offset + 4], "little")
                for _ in range(60):
                    time.sleep(0.1)
                    data = trace.read_text(errors="replace")[:4*1024*1024]
                    hits = re.findall(r"0x([0-9a-f]{16}):\s+(?:OBJD-T: )?([0-9a-f]{8})", data)
                    addr = next((pc for pc, word in hits if int(pc, 16) % 0x200000 ==
                                 offset % 0x200000 and (int(word, 16) == want or
                                 int.from_bytes(bytes.fromhex(word), "little") == want)), None)
                    if addr:
                        print("start_kernel at", addr, hex(want))
                        break
                else:
                    print(data[:500], data[-350:])
                    raise RuntimeError("did not observe #11 start_kernel")
            else:
                if mode == "missing":
                    wait("muyu: LoadImage: Not Found (E) Read: Not Found / 0")
                    wait("menu: entry 0 returned Not Found")
                else:
                    wait("menu: entry 0 returned Success")
                wait("timeout 0")
                dump("missing" if mode == "missing" else "returned")
                time.sleep(15.3)
                require(log.read_text(errors="replace").count("muyu: start") == 1, "boot loop")
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)
        print(log.read_text(errors="replace")[-1900:])
    print("PASS", mode)


if __name__ == "__main__":
    mode = sys.argv[1]
    require(mode in ("keys", "timer", "linux", "missing"), "test name")
    if mode in ("keys", "timer"):
        probe()
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        exercise(Path(tmp), mode)

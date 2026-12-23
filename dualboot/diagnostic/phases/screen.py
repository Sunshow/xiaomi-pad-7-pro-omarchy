"""QEMU-only screen test. All physical addresses below belong to guest RAM."""
# SPDX-License-Identifier: MIT
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import time
from PIL import Image
from pack_m7 import M7
from marker import read_checked, require, IMAGE_SIZE

read_checked(Path("Image"), IMAGE_SIZE, M7)
subprocess.run(["clang", "--target=aarch64-linux-gnu", "-c", "screen.S", "-o", "screen.o"], check=True)
subprocess.run(["llvm-objcopy", "-O", "binary", "--only-section=.text",
                "screen.o", "screen.bin"], check=True)
with tempfile.TemporaryDirectory() as folder:
    wd = Path(folder)
    command = ["qemu-system-aarch64", "-machine", "virt,accel=tcg", "-m", "3072",
               "-cpu", "cortex-a72", "-display", "none", "-net", "none", "-serial", "none",
               "-monitor", "stdio", "-device", f"loader,file={Path('Image').absolute()},addr=0xa8000000,force-raw=on",
               "-device", f"loader,file={Path('screen.bin').absolute()},addr=0x90000000,force-raw=on,cpu-num=0"]
    ops = ["stop", "info registers"]
    for i in range(5):
        ops.append(f"pmemsave {0xd0000000 + i * 0x300000:#x} {960*680*4} card{i}")
    ops += ["pmemsave 0xe3940000 27340800 screen", "quit", ""]
    with subprocess.Popen(command, cwd=wd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            time.sleep(6)
            data = vm.communicate("\n".join(ops), timeout=24)[0]
        finally:
            if vm.poll() is None:
                vm.kill()
    reg = re.search(r"PC=([0-9a-f]+)\s+X0?0=([0-9a-f]+)", data)
    require(reg and not vm.returncode and int(reg[2], 16) == 0x4507, reg.groups() if reg else "VM stopped")
    print("PASS 5 incompatible modes rejected, no firmware calls at stages 2 or 5")
    preview = Image.new("RGB", (5*240,170))
    glyphs = ["04120404040414", "14170102040831", "30010114010130", "02061018310202", "31161630010130"]
    for i in range(5):
        pixels = (wd / f"card{i}").read_bytes()
        card = Image.frombytes("RGB", (960,680), pixels, "raw", "BGRX")
        lit = [card.getpixel((204+j*120,580)) == (101,231,194) for j in range(5)]
        require(lit == [j <= i for j in range(5)], "wrong progress")
        glyph = "".join(f"{sum(16>>x for x in range(5) if card.getpixel((352+64*x,104+64*y)) == (244,248,255)):02d}"
                        for y in range(7))
        require(glyph == glyphs[i], (i, glyph))
        preview.paste(card.resize((240,170)), (i*240,0))
        print("PASS step", i+1, hashlib.sha256(pixels).hexdigest())
    final = bytearray(3200*2136*4)
    for j in range(680):
        start = ((728+j)*3200+1120)*4
        final[start:start+3840] = pixels[j*3840:(j+1)*3840]
    require((wd/"screen").read_bytes() == final, "unexpected write outside card")
    print("PASS all other pixels intact")
    preview.save("cards.png")

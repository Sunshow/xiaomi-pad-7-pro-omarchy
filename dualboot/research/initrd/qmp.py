# SPDX-License-Identifier: MIT
"""Freeze QEMU before StartImage and compare all four synthetic spans."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
from refusal import PINS
from recovery import digest, once

PINS = {**PINS,
    "synthetic.c": "623994853e044cbb469e381cda007ba1baea3cfdaea33d1a467438642b343c92",
    "synthetic.efi": "fc5e3f71a730c8e4d2fb9f1174c55245668311d6e509a63279531281ff9147c1",
    "run.py": "1e9571d8c8b9df014d74a60861c5402f824f32086abd8be230ad1b25b8602c1f",
}

# Publish only synthetic virtual addresses. The keyboard event is sent by
# the QMP test process. This fragment is never included in a board build.
STOP = r'''    if (!st->ConIn || EFI_ERROR(st->ConIn->Reset(st->ConIn, FALSE))) {
        rc = EFI_DEVICE_ERROR;
        goto cleanup;
    }
    UINTN samples[] = {(UINTN)lab_tree, (UINTN)handoff, (UINTN)original, (UINTN)addr};
    for (UINTN j = 0; j < 4; ++j) {
        char hex[17];
        for (UINTN k = 0; k < 16; ++k)
            hex[15-k] = "0123456789abcdef"[(samples[j] >> (4*k)) & 15];
        hex[16] = 0;
        note("vm-qmp: sample ");
        note(hex);
        note("\r\n");
    }
    note("vm-qmp: paused before child\r\n");
    EFI_INPUT_KEY resume;
    UINTN index;
    if (EFI_ERROR(bs->WaitForEvent(1, &st->ConIn->WaitForKey, &index)) ||
        EFI_ERROR(st->ConIn->ReadKeyStroke(st->ConIn, &resume)) || resume.UnicodeChar != L' ') {
        rc = EFI_ABORTED;
        goto cleanup;
    }
'''

SAMPLE = r'''            wait("vm-qmp: paused before child")
            command("stop")
            from struct import pack
            data = serial.read_bytes()
            require(b"vm: start GKI" not in data, "start already happened")
            dt, alt, src, dst = [int(x, 16) for x in re.findall(rb"vm-qmp: sample ([a-f0-9]{16})", data)]
            raw = Path("initrd").read_bytes()
            ref = Path("virt.dtb").read_bytes()
            n = 22337604
            require(src == 0xb6ab1000 and dst % 4096 == 0 and len(raw) == 473417, "layout")
            spans = sorted((a, a+b) for a,b in ((dt,len(ref)),(alt,len(ref)),(src,n),(dst,n)))
            require(spans[0][0] >= 0x40000000 and spans[-1][1] <= 0x100000000 and
                    all(one[1] <= two[0] for one,two in zip(spans,spans[1:])), "range or overlap")
            original = bytearray(n)
            original[:115] = raw[:115]
            original[20026575:20026575+len(raw)-1000] = raw[115:-885]
            original[-885:] = raw[-885:]
            require(snapshot(src,n)==original, "original B")
            target = original[:]
            field = b"androidboot.slot_suffix=_b\n"
            offset = original.index(field, n-885) + len(field)-2
            target[offset] = ord("a")
            target[-16:-12] = pack("<I", sum(target[-885:-20]))
            require(snapshot(dst,n)==target, "new A")
            require(snapshot(dt,len(ref))==ref, "old DT")
            expected = ref
            for shift in (0,n):
                old = (src+shift).to_bytes(WIDTH, "big")
                new = (dst+shift).to_bytes(WIDTH, "big")
                require(expected.count(old)==1, "pointer not unique in fixture")
                expected = expected.replace(old, new)
            require(snapshot(alt,len(ref))==expected, "new DT")
            print("QMP match: source B, target A, original and destination trees, WIDTH-byte pair,", len(ref), n)
            command("cont")
            keycode = {"command-line": "sendkey spc"}
            command("human-monitor-command", **keycode)
'''


def build(width):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents and width in (4, 8)):
        raise ValueError("virtual tests only")
    src = Path("vm-route/direct/dual")
    for file, value in PINS.items():
        if digest(src/file) != value:
            raise ValueError(file)
    label = "audit"+str(width)
    out = Path("vm-route")/label/"dual"
    out.mkdir(parents=True)
    for path in src.iterdir():
        if path.is_file() and not path.name.startswith(("synthetic.", "run.")):
            shutil.copyfile(path, out/path.name)
    code = (src/"synthetic.c").read_text()
    if width == 4:
        dt = out/"virt.dtb"
        for key, addr in [("start", "b6ab1000"), ("end", "b7ffe844")]:
            subprocess.run(["/usr/bin/fdtput", "-t", "x", dt, "/chosen", "linux,initrd-"+key, addr],
                           check=True)
        code, n = re.subn(r"static const UINT8 virtual_tree\[\] = \{[0-9,]+\};",
                          "static const UINT8 virtual_tree[] = {" + ",".join(map(str, dt.read_bytes())) + "};", code)
        if n != 1:
            raise ValueError("reference")
    # Reserve exactly the full synthetic original window, as in the map experiment.
    code = once(code, "EFI_PHYSICAL_ADDRESS addr = 0xb6ab1000;", "EFI_PHYSICAL_ADDRESS addr = 0xb6000000;")
    code = once(code, "EFI_SIZE_TO_PAGES(VM_N), &addr)) || addr != 0xb6ab1000)",
                "8192, &addr)) || addr != 0xb6000000)")
    code = once(code, "original = (UINT8 *)(UINTN)addr;", "original = (UINT8 *)(UINTN)(addr + 0xab1000);")
    code = once(code, "bs->FreePages(addr, EFI_SIZE_TO_PAGES(VM_N)))) return EFI_DEVICE_ERROR;",
                "bs->FreePages(addr, 8192))) return EFI_DEVICE_ERROR;")
    marker = r'    note("vm: start GKI\r\n");'
    code = once(code, marker, STOP+marker)
    (out/"synthetic.c").write_text(code)
    inc = "/project/Mu_Basecore/MdePkg/Include"
    subprocess.run(["clang", "--target=aarch64-windows-msvc", "-Oz", "-Wall", "-Wextra", "-Werror",
                    "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-I"+inc, "-I"+inc+"/AArch64",
                    "-c", "synthetic.c", "-o", "synthetic.obj"], check=True, cwd=out)
    objects = ["detach", "retarget", "fdt", "fdt_check", "fdt_ro", "fdt_wip", "runtime", "extra"]
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:Lab", "/opt:ref",
                    "/timestamp:0", "/nodefaultlib", "/out:synthetic.efi", "synthetic.obj",
                    *[str(Path("dt-lib", name+".o").resolve()) for name in objects]], check=True, cwd=out)
    script = once((src/"run.py").read_text(), PINS["synthetic.efi"], digest(out/"synthetic.efi"))
    anchor = '            wait("vm: start GKI")'
    script = once(script, anchor, SAMPLE.replace("WIDTH", str(width))+anchor)
    (out/"run.py").write_text(script.replace("PASS direct", "PASS "+label))
    return out


if __name__ == "__main__":
    case, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=build({"audit4": 4, "audit8": 8}[case]), check=True, timeout=135)

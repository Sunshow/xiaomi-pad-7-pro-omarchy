# SPDX-License-Identifier: MIT
"""Run only named synthetic inputs in the existing networkless QEMU lab."""
from pathlib import Path
import shutil
import subprocess
import sys
import zlib
from recovery import digest, once, TAGS
from vectors import BASE, ALT, ORDER, SLOT, footer

GOOD = {"base": BASE, "spaces": ALT, "order": ORDER, "abort": ORDER}
BAD = {"duplicate": BASE + SLOT, "array": BASE.replace("_b\n", "_b,_a\n"),
       "comment": BASE.replace("_b\n", "_b # other\n"), "mode": BASE + "androidboot.mode=charger\n",
       "recovery": BASE + "androidboot.mode=recovery\n", "dt": BASE, "cmd": BASE,
       "gap": BASE, "sum": BASE}
NORMAL = ("819c45fe959f183ee16f91773df14c2aff25a6eb8037e997795b450a85b7da71",
          "13652a9b4acc8f883f4c631c226ebe3b17e841b490b609c0ac4c2d7cc25ceb96",
          "2e7998a9cbe64339ee118f40e6e633805bc46289af644420a64b46e970f631db")
ABORT = ("0ee5382f2f512cb4c530bfcedac54f2a8c5cefd5967d344781e5019e1c42692f",
         "a879c3e399e665f6c03445da38673bedebfb0943ff7c03ade094b787846927c0",
         "84d4a33054e2aa59b3e5f6284ab287e846ce97c8b77c74321bfe1cf7fae1381a")


def create(label):
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "dual" and
            Path("/tmp") in Path.cwd().parents):
        raise ValueError("isolated lab only")
    text = {**GOOD, **BAD}[label]
    abort = label == "abort"
    src = Path("vm-unwind") / ("abort" if abort else "normal") / "dual"
    pins = dict(TAGS)
    pins["synthetic.c"], pins["run.py"], pins["synthetic.efi"] = ABORT if abort else NORMAL
    if abort:
        pins["returning.efi"] = "f2b43475bef368698758b17b03a7a48d07f1ab766ebc983b27a2083d3cb0d210"
    for name, want in pins.items():
        if digest(src/name) != want:
            raise ValueError(name)
    out = Path("vm-copy") / label / "dual"
    out.mkdir(parents=True)
    for path in src.iterdir():
        if path.is_file() and not path.name.startswith(("synthetic.", "run.", "repeat.", "initrd")):
            shutil.copyfile(path, out/path.name)
    shutil.copyfile("record.h", out/"record.h")
    raw = (src/"initrd").read_bytes()
    if raw[-885:] != footer(BASE) or len(raw) != 473417:
        raise ValueError("original fixture")
    block = bytearray(raw[:-885] + footer(text))
    if label == "sum":
        block[-16] ^= 1
    (out/"initrd").write_bytes(block)
    buf = bytearray(22337604)
    buf[:115], buf[20026575:20026575+len(block)-1000], buf[-885:] = block[:115], block[115:-885], block[-885:]
    if label == "gap":
        buf[-886] = 1
    if label in ("dt", "cmd"):
        # Whole tree and embedded command line must match the exact, clean virtual tree.
        dt = out/"virt.dtb"
        if digest(Path("/usr/bin/fdtput")) != "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f":
            raise ValueError("fdtput")
        prop = (["/firmware/android", "slot_suffix", "_b"] if label == "dt"
                else ["/chosen", "bootargs", "init=/init bootconfig androidboot.slot_suffix=_b"])
        subprocess.run(["/usr/bin/fdtput", "-p", "-t", "s", dt, *prop], check=True)
    code = (src/"synthetic.c").read_text()
    start, end = code.index("static const UINT8 virtual_b[]"), code.index("static EFI_LOAD_FILE2_PROTOCOL loader =")
    macros = f"#define VM_CRC {zlib.crc32(buf)}U\n" + ("#define VM_DIRTY\n" if label == "gap" else "")
    code = code[:start] + macros + Path("provide.inc").read_text() + code[end:]
    a = code.index("    EFI_GUID io = EFI_SERIAL_IO_PROTOCOL_GUID")
    b = code.index("    if (!st->FirmwareVendor)", a)
    c = code.index("    if (!fixture_matches()) {", b)
    d = code.index('    note("vm: begin GKI', c)
    code = (code[:a] + "    EFI_GUID io = EFI_SERIAL_IO_PROTOCOL_GUID;\n" + code[b:c] +
            "    return assemble(self, st);\n}\nstatic EFI_STATUS attempt(EFI_HANDLE self, EFI_SYSTEM_TABLE *st) {\n" +
            code[a:b].replace("io = EFI_SERIAL_IO_PROTOCOL_GUID, ", "") + code[d:])
    if "virtual_a" in code or "virtual_b" in code:
        raise ValueError("fixed record")
    (out/"synthetic.c").write_text(code)
    subprocess.run([sys.executable, "-B", "-c", "from prepare import check,PINS,compile_app;"
                    "check(PINS);compile_app('synthetic','Lab')"], cwd=out, check=True)
    script = once((src/"run.py").read_text(), pins["synthetic.efi"], digest(out/"synthetic.efi"))
    if label in BAD:
        a = script.index('            wait("vm: B fixture verified")')
        b = script.index("        finally:", a)
        script = script[:a] + '''            wait("vm: refused before load")
            wait("vm: scratch released")
            wait("muyu: StartImage: Compromised Data")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            linux()
            data = serial.read_bytes()
            require(b"vm: begin GKI" not in data and b"vm: tree installed" not in data and
                    data.count(b"muyu: start 0") == 1 and data.count(b"muyu: picker") == 2, "unexpected load")
            print("PASS rejected LABEL -> menu -> #M23 /init")
'''.replace("LABEL", label) + script[b:]
    else:
        script = once(script, '            linux()\n', '''            linux()
            require(serial.read_bytes().count(b"vm: 22336719 prefix bytes equal") == 1, "copy check")
''')
        if abort:
            script = once(script, '            wait("muyu: StartImage: Aborted")',
                          '            wait("vm: scratch released")\n            wait("muyu: StartImage: Aborted")')
        else:
            script = once(script, "PASS ok ->", "PASS "+label+" ->")
    (out/"run.py").write_text(script)
    return out


if __name__ == "__main__":
    case, = sys.argv[1:]
    subprocess.run([sys.executable, "-Bu", "run.py", "android", "result"],
                   cwd=create(case), check=True, timeout=135)

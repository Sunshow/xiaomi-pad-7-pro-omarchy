# SPDX-License-Identifier: MIT
"""QEMU only. Exercise the return from a child before ExitBootServices."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys

TAGS = {
    "prepare.py": "9e573c81d069c3bae6117a45dfeccdc67afe51418b39d2d324d39cb779b7bcdc",
    "run.py": "a9c043a90da3d860c4b6a369bc4903b740fa127edd13e267ba45514d8fcc47be",
    "initrd": "90ade54ba454856613d6186794edfcba6cb786db82a9c840e4e52bedece6b827",
    "virt.dtb": "6795a063f9c08e053c7339f5ce2abf5cbc295ca596cd29f298ab33cbcaeef1d0",
    "synthetic.c": "fac2478b790fe827a048bd7dc6f59a90593249e4927ad31e50957a2c813fc953",
    "virtual_panel.efi": "a7624c4612cfa57fbb1ba151dc7486d188dc9c280068b58e58c4fc8621701f09",
}
CASES = ("normal", "loaded", "tree", "registered", "abort", "returned")


def digest(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError(path)
    return sha256(path.read_bytes()).hexdigest()


def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old, new)


def build(case):
    phase = CASES.index(case)
    if not (Path("/.dockerenv").is_file() and Path.cwd().name=="dual" and
            Path("/tmp") in Path.cwd().parents):
        raise ValueError("isolated virtual tests only")
    src = Path("vm-stage/ok/dual")
    for name, pin in TAGS.items():
        if digest(src/name)!=pin:
            raise ValueError(name)
    out = Path("vm-unwind")/case/"dual"
    out.mkdir(parents=True)
    for path in src.iterdir():
        if path.is_file() and path.name not in {"synthetic.efi","synthetic.obj","run.py","synthetic.c"}:
            shutil.copyfile(path, out/path.name)
    def compile_app(app, entry):
        code = ("from prepare import check,PINS,compile_app;check(PINS);"
                f"compile_app({app!r},{entry!r})")
        subprocess.run([sys.executable,"-B","-c",code],check=True,cwd=out)

    injection = f"#define FAULT {phase}\n" + Path("unwind.inc").read_text()
    code = (src/"synthetic.c").read_text()
    # Remove only the final launch block of the previous virtual test.
    code = code[:code.index("    if (EFI_ERROR(bs->HandleProtocol(child, &li,")]
    code += "    return launch(st, child);\n}\n"
    for old in ("    EFI_GUID dp = EFI_DEVICE_PATH_PROTOCOL_GUID, lf = EFI_LOAD_FILE2_PROTOCOL_GUID;",
                "    EFI_GUID fdt = FDT_TABLE_GUID;", ", dev = NULL"):
        code = once(code, old, "")
    if phase >= 4:
        rc = "EFI_SUCCESS" if phase==5 else "EFI_ABORTED"
        (out/"returning.c").write_text("#define RETURN_CODE "+rc+"\n"+Path("returning.c").read_text())
        compile_app("returning","Returning")
        injection += r'''
__asm__(".section .rdata,\"dr\"\n.balign 16\nchild_start:\n.incbin \"returning.efi\"\nchild_end:\n.text");
extern UINT8 child_start[], child_end[];
'''
        code = once(code,"    rc = load(self, root,",'''    if (FAULT >= 4)
        rc = bs->LoadImage(FALSE, self, NULL, child_start, (UINTN)child_end-(UINTN)child_start, &child);
    else
        rc = load(self, root,''')
    code = once(code, "EFI_STATUS EFIAPI Lab(", injection+"\nEFI_STATUS EFIAPI Lab(")
    (out/"synthetic.c").write_text(code)
    compile_app("synthetic","Lab")
    app = digest(out/"synthetic.efi")
    script = once((src/"run.py").read_text(),
                  "aeecd70c215f8f6cc8255872c7eb1903bee5a95414ad19a9ec7645ca1e136aef", app)
    if phase:
        a = script.index('            wait("vm: B fixture verified")')
        b = script.index("        finally:", a)
        after = '''            wait("vm: restored prior tree, protocols and child detached")
            wait("muyu: StartImage: Aborted")
            wait("muyu: picker 3200x2136 timeout 0")
            frame("failed")
            trace_at = 0
            key("ret", "start 0")
            linux()
            messages = serial.read_bytes()
            for k,v in EXPECTED.items():
                require(messages.count(k.encode())==v, k)
            print("PASS recovery LABEL -> menu -> #M23 /init")
'''
        counts = {"vm: B fixture verified":1, "vm: start GKI":0, "vm: failed to detach":0,
                  "vm: tree installed":int(phase>=2), "vm: ramdisk registered":int(phase>=3),
                  "vm: child received":int(phase>=4), "vm: separate A input":int(phase>=4),
                  "vm: success without takeover":int(phase==5),
                  "muyu: start 4":1, "muyu: start 0":1, "muyu: picker ":2}
        script = script[:a]+after.replace("EXPECTED",repr(counts)).replace("LABEL",case)+script[b:]
    (out/"run.py").write_text(script)
    return out


if __name__=="__main__":
    label, = sys.argv[1:]
    folder = build(label)
    subprocess.run([sys.executable,"-Bu","run.py","android","result"],cwd=folder,timeout=130,check=True)

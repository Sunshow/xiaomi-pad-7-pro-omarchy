# SPDX-License-Identifier: MIT
"""QEMU-only: assert that pre-existing firmware resources survive the aborted test."""
from pathlib import Path
import shutil
import subprocess
import sys
from recovery import once, digest

name, = sys.argv[1:]
src = Path("vm-unwind/abort/dual")
if (name not in ("present","busy") or Path.cwd().name != "dual" or
        not Path("/.dockerenv").is_file() or Path("/tmp") not in Path.cwd().parents or
        digest(src/"run.py")!="a879c3e399e665f6c03445da38673bedebfb0943ff7c03ade094b787846927c0" or
        digest(src/"synthetic.efi")!="84d4a33054e2aa59b3e5f6284ab287e846ce97c8b77c74321bfe1cf7fae1381a"):
    raise ValueError("requires verified virtual test")
out = Path("vm-unwind")/name/"dual"
out.mkdir(parents=True)
for f in src.iterdir():
    if f.is_file() and f.name not in ("synthetic.obj","synthetic.efi","run.py","synthetic.c"):
        shutil.copyfile(f,out/f.name)
code = (src/"synthetic.c").read_text()
# Allocate a distinct synthetic tree and test removal of only our own protocols.
wrapped = r'''    EFI_GUID id = FDT_TABLE_GUID, lf2 = EFI_LOAD_FILE2_PROTOCOL_GUID;
    VOID *saved = find_tree(st,&id), *fake = NULL;
    UINTN bytes = (UINTN)lab_tree_end-(UINTN)lab_tree;
    EFI_HANDLE existing = NULL;
    UINTN seen = 0;
    if (EFI_ERROR(bs->AllocatePool(EfiLoaderData, bytes, &fake))) unsafe_return();
    bs->CopyMem(fake, lab_tree, bytes);
    if (EFI_ERROR(bs->InstallConfigurationTable(&id, fake))) unsafe_return();
    if (BUSY && EFI_ERROR(bs->InstallProtocolInterface(&existing, &lf2, EFI_NATIVE_INTERFACE, &loader)))
        unsafe_return();
    rc = launch(st, child);
    if (find_tree(st,&id) != fake || (BUSY && rc != EFI_ALREADY_STARTED) ||
        (!BUSY && rc != EFI_ABORTED)) unsafe_return();
    for (UINTN i=0;i<bytes;++i) if (((UINT8*)fake)[i]!=lab_tree[i]) unsafe_return();
    if (BUSY && (EFI_ERROR(count_handles(&lf2, existing, &seen)) || seen!=1 ||
                 EFI_ERROR(bs->UninstallProtocolInterface(existing,&lf2,&loader)))) unsafe_return();
    if (EFI_ERROR(bs->InstallConfigurationTable(&id,saved)) || find_tree(st,&id)!=saved)
        unsafe_return();
    bs->FreePool(fake);
    note("vm: preexisting resources preserved\r\n");
    return EFI_ABORTED;'''.replace("BUSY",str(int(name=="busy")))
code = once(code, "    return launch(st, child);", wrapped)
(out/"synthetic.c").write_text(code)
subprocess.run([sys.executable, "-B", "-c",
                'from prepare import check,PINS,compile_app;check(PINS);compile_app("synthetic","Lab")'],
               check=True,cwd=out)
run = once((src/"run.py").read_text(),
           digest(src/"synthetic.efi"),digest(out/"synthetic.efi"))
run = once(run,'            wait("muyu: StartImage: Aborted")',
           '            wait("vm: preexisting resources preserved")\n            wait("muyu: StartImage: Aborted")')
if name=="busy":
    for k in ["tree installed","ramdisk registered","child received","separate A input"]:
        run=once(run, f"'vm: {k}': 1", f"'vm: {k}': 0")
    run=once(run,'                require(messages.count(k.encode())==v, k)',
             '                require(messages.count(k.encode())==v, k)\n            require(b"vm: start test child" not in messages,"busy protocol was ignored")')
(out/"run.py").write_text(once(run,"PASS recovery abort","PASS recovery "+name))
subprocess.run([sys.executable,"-Bu","run.py","android","result"],check=True,cwd=out,timeout=120)

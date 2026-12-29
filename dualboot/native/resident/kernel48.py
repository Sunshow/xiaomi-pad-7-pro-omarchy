# SPDX-License-Identifier: GPL-2.0-only
"""Apply the request handler to a disposable, pinned #M36 Linux source copy."""
from hashlib import sha256
from pathlib import Path

def edit(path, pin, changes):
    path = Path(path)
    src = path.read_bytes()
    if sha256(src).hexdigest() != pin or path.is_symlink():
        raise ValueError(path)
    s = src.decode()
    for a,b in changes:
        if s.count(a) != 1:
            raise ValueError((str(path),a))
        s = s.replace(a,b)
    path.write_text(s)
    print(path,sha256(path.read_bytes()).hexdigest())


if not Path("/.dockerenv").exists() or not Path.cwd().name.startswith("menu48."):
    raise SystemExit("isolated builder only")
edit("init/main.c","b699fa5f412e256de6230e30e32abafdbc5495a88624b837e3774940fb3255bf",[
    ("u64 muyu_layout[256]", """/* Authored only by this boot's menu, separate from the EFI observations. */
u64 muyu_native_request[3] __initdata __aligned(64) = { 0x473459554d55594dULL };
u64 muyu_layout[256]"""),
    ("\tmuyu_parse_report();",r"""	muyu_parse_report();
	if (READ_ONCE(muyu_native_request[0]) == 0x473459554d55594dULL &&
	    READ_ONCE(muyu_native_request[1]) == 0x4134374543494f48ULL &&
	    READ_ONCE(muyu_native_request[2]) == ~0x4134374543494f48ULL) {
		ramdisk_execute_command = "/muyu-a";
		pr_info("M48 choice=HyperOS via stock A\n");
	} else {
		pr_info("M48 choice=Omarchy\n");
	}
	memzero_explicit(muyu_native_request, sizeof(muyu_native_request));""")])
edit("init/Makefile","5fd4f26e9041f1136afed66b073368248c32a16c5b4410ef9d2872e99aa3ade5",
     [("KBUILD_BUILD_VERSION := M36","KBUILD_BUILD_VERSION := M48")])

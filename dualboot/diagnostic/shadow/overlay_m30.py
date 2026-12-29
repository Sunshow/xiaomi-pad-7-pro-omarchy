# SPDX-License-Identifier: GPL-2.0-only
"""Observe policy inputs and dynamic reservations. Never start another kernel."""
from hashlib import sha256
from pathlib import Path

SRC = Path(__file__).resolve().parent


def pinned(name, digest):
    data = Path(name).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(name)
    return data


def swap(text, a, b, count=1):
    if text.count(a) != count:
        raise ValueError((a, text.count(a)))
    return text.replace(a, b)


def probe():
    src = pinned(SRC/"view.h", "1b690ba7ccd6a7b88977f225d10fc6f38b1ac5a4b9eada5f59c7ee7f07b8dad8").decode()
    survey = pinned(SRC/"attribute.h", "63d0800ee936cf1359e9f97bd2952f49d9f1867472f8310cfda3eaf8cb6103a2").decode()
    text = swap(src, "candidate, status;", "candidate, status, sandbox;")
    text = swap(text, "struct mv_report after = {0};",
                "struct mv_report after = { .sandbox = r->sandbox };")
    text = swap(text, "            static const char * const reserved[]",
                """            if (r->sandbox && mx_literal(part, val))
                continue;
            static const char * const reserved[]""")
    return src, survey + "\n" + text


def build():
    if not (Path("/.dockerenv").is_file() and Path.cwd().name == "k30" and
            Path("/tmp") in Path.cwd().parents and SRC == Path.cwd().parent/"src"):
        raise ValueError("fresh isolated kernel copy required")
    arm = Path("drivers/firmware/efi/libstub/arm64.c")
    main = Path("init/main.c")
    make = Path("init/Makefile")
    for name, digest in [
        ("drivers/firmware/efi/libstub/fdt.c", "cb246b7bdb518bb6c670b0879b6df52af9894db2867a8047c00f7c110ff76eda"),
        ("arch/arm64/boot/Image", "476bd75d0155c69d7a790e00fb6501bcc0e030e9907156a80536699a8279f61c"),
        ("System.map", "004d6437136f5fc5797ad6508668433fa1cd8e2c845169b260cda90fd6375d69"),
        (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
        ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
    ]:
        pinned(name, digest)
    a = pinned(arm, "36c64884ca4047a205c5653a339e46d79d6164ca6a56ac145b883ac9724d862a").decode()
    m = pinned(main, "29a78e4139e0eb9fccddaceb4611ed11506f6fac8d818840b5d68815f0c614be").decode()
    mk = pinned(make, "e76d77890ae9a50aa1f8b8a239aa44fc804027bf87a01e0952014d27c6f492a9").decode()
    extra = pinned(SRC/"dynamic30.h", "27bc01cc873a69a8099c667a1e167984c3bcfbf584f394f529b4938aae3ff63f").decode()
    a = swap(a, "static void mw_tree(", extra + "\nstatic void mw_tree(")
    a = swap(a, "                wanted += mw_read64(p);",
             "                md_request(tree, node, mw_read64(p), a + 137);\n                wanted += mw_read64(p);")
    old, new = probe()
    m = swap(m, old, new)
    m = swap(m, 'pr_info("M29 ', 'pr_info("M30 ', 13)
    m = swap(m, "u64 regions[8];", """u64 regions[8], req[6];
    struct mx_result x = { .status = 0xff };
    struct mv_report sandbox = { .status = 0xff, .sandbox = 1 };

    /* The EFI reader temporarily used 48 bytes of the second scratch area. */
    memcpy(req, tmp, sizeof(req));
    memzero_explicit(tmp, 888);""")
    marker = "r.status = mv_compare(src, MC_TOTAL, tmp, MC_TOTAL, &r);"
    m = swap(m, marker, marker + """
        memzero_explicit(tmp, 888);
        mx_survey(src, &x);
        if (r.status == MV_SOURCE && !x.status && x.matched && !x.arrays &&
            !(x.nested & ~(1U << 8)) && !(x.seen & ~(0x706U | x.matched)))
            sandbox.status = mv_compare(src, MC_TOTAL, tmp, MC_TOTAL, &sandbox);""")
    marker = 'pr_info("M30 ranges'
    m = swap(m, marker, r'''pr_info("M30 sources status=%02x rows=%u seen=%04x nested=%04x known=%04x arrays=%04x storage=%02x kinds=%016llx\n",
        x.status, x.rows, x.seen, x.nested, x.matched, x.arrays, x.alias, x.kinds);
    pr_info("M30 sandbox=%02x pair=%05x/%05x\n",
        sandbox.status, sandbox.original, sandbox.candidate);
    pr_info("M30 dynamic-ranges counts=%016llx flags=%016llx free=%llx hits=%016llx align=%llx largest=%llx\n",
        req[0], req[1], req[2], req[3], req[4], req[5]);
    ''' + marker)
    mk = swap(mk, "KBUILD_BUILD_VERSION := M29", "KBUILD_BUILD_VERSION := M30")
    arm.write_text(a)
    main.write_text(m)
    make.write_text(mk)


if __name__ == "__main__":
    build()

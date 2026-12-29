# SPDX-License-Identifier: GPL-2.0-only
"""Linux-only combined-copy report and previous-console detection."""
from hashlib import sha256
from pathlib import Path

if not (Path("/.dockerenv").is_file() and Path.cwd().name == "k33" and
        Path("/tmp") in Path.cwd().parents and Path(__file__).resolve().parent == Path.cwd().parent/"src"):
    raise SystemExit("isolated k33 tree required")
main, mk, ram = map(Path, ["init/main.c", "init/Makefile", "fs/pstore/ram.c"])
for path, digest in [
    ("arch/arm64/boot/Image", "ce219caaaa0fd8c29db7e5be84895a446051ec25bd658c48665d06d48d8f1ff5"),
    ("System.map", "2aed40bcfc48b0152c6fccde2e55f8a37ced89cb76adb47a54626453a84a452d"),
    (main, "fc1b5648bd023bb21165a195ec3794aa189f17be0ddf3f7f4212299ba073b947"),
    (mk, "fe5f4ad2ee9c52e0d1d5af735b261f2bfc1e45c5aac013477f27136ef4024c7a"),
    (ram, "989ebf2d3715d92ad49ed7f224071919ea0019b7ba7af409f3f8049aaf41bcac"),
    ("drivers/firmware/efi/libstub/arm64.c", "063268779594cfb6d3aebd3a2ad54fcb6b7d0daecdab77faa9307cf5e5108c8c"),
    ("drivers/firmware/efi/libstub/fdt.c", "cb246b7bdb518bb6c670b0879b6df52af9894db2867a8047c00f7c110ff76eda"),
    (".config", "720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4"),
    ("/input/stock.cpio.xz", "61147c75e87511d0e8e401798ef8fd4f3acf10c513833442411fcb3d5e8ffaba"),
]:
    if sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise ValueError(path)


def one(s, key, text):
    if s.count(key) != 1:
        raise ValueError(key)
    return s.replace(key, text)


s = main.read_text()
if s.count('pr_info("M32 ') != 18:
    raise ValueError("report layout")
s = one(s, "pair32 = a[148];", "pair32 = a[148];\n\tu64 cfg33 = a[149], cmd33 = a[150], rd33 = a[151];")
s = one(s, 'pr_info("M32 guard=', r'''pr_info("M33 check=%016llx args=%016llx copy=%016llx\n", cfg33, cmd33, rd33);
	pr_info("M32 guard=''').replace('pr_info("M32 ', 'pr_info("M33 ')
# Use only the previous kernel's existing console snapshot. No new persistence
# mechanism, pmsg traffic, address access, log extraction or per-device data.
k = "static int ramoops_probe(struct platform_device *pdev)"
r = one(ram.read_text(), k, r'''static unsigned int previous_m32(const char *p, size_t n)
{
	static const char * const match[] = {
		" #M32 SMP PREEMPT_DYNAMIC ",
		"M32 guard=000000000001ffff treecopy=00000000000ef60f",
		"M32 probe=00000000007fffff geometry=0fff",
	};
	unsigned int mask = 1;
	size_t i, j = 0;

	if (!p || !n || n > 0x200000)
		return 0;
	for (i = 0; i < n && j < ARRAY_SIZE(match); ++i) {
		size_t len;
		if (p[i] != match[j][0])
			continue;
		len = strlen(match[j]);
		if (len <= n - i && !memcmp(p + i, match[j], len)) {
			mask |= 2U << j;
			++j;
		}
	}
	return mask;
}

''' + k)
k = 'err = ramoops_init_prz("pmsg",'
r = one(r, k, r'''if (cxt->cprz && cxt->phys_addr == 0xa7000000 &&
	    cxt->size == 0x400000 && cxt->console_size == 0x200000 &&
	    cxt->pmsg_size == 0x200000) {
		const char *old = persistent_ram_old(cxt->cprz);
		size_t count = persistent_ram_old_size(cxt->cprz);

		pr_info("M33 old_console=%02x\n", previous_m32(old, count));
	}

	''' + k)
v = one(mk.read_text(), "KBUILD_BUILD_VERSION := M32", "KBUILD_BUILD_VERSION := M33")
for p, text in [(main, s), (ram, r), (mk, v)]:
    p.write_text(text)
    print(p, sha256(p.read_bytes()).hexdigest())

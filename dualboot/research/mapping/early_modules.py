# SPDX-License-Identifier: MIT
"""Read-only module/version audit for the pinned muyu 107 boot backups.

Run from the private workspace. No mounts, firmware execution or device I/O.
The only subprocess decompresses a single pinned vendor ramdisk on stdin.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned(path, digest):
    p = Path(path)
    require(p.is_file() and not p.is_symlink(), "expected a regular backup")
    buf = p.read_bytes()
    require(sha256(buf).hexdigest() == digest, f"unrecognized input {path}")
    return buf


def inputs():
    a = Path("inputs/slot_a")
    b = Path("inputs/slot_b")
    boot = pinned(a / "boot_a.img", "b25b2e9917a13b7eec38025e24963d858e222f16faee676e284bf0d57ca56976")
    kernel = boot[4096:4096+struct.unpack_from("<I", boot, 8)[0]]
    require(sha256(kernel).hexdigest() == "276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1",
            "GKI version")
    va = pinned(a / "vendor_boot_a.img", "d5ea9cc44cf037bbf436a76260732d2dc47f48d37c6e1dd20f1e17ed571e97d8")
    vb = pinned(b / "vendor_boot_b.img", "bf06c9aa55fd4a6be78600e1f05c7885e798a9b4b88e128f0b65f374a82b08d0")
    require(va[:4096] == vb[:4096] and va[:8] == b"VNDRBOOT" and
            struct.unpack_from("<II", va, 8) == (4, 4096), "vendor header")
    size, = struct.unpack_from("<I", va, 24)
    require(size == 20026575 and va[4096:4096+size] == vb[4096:4096+size], "vendor archive")
    decoder = Path("/opt/homebrew/bin/lz4").resolve(strict=True)
    pinned(decoder, "4b11f9d10b32aa4ee0eaad19e376a48e33adbd9811b992bc98a1b3f1895291e9")
    flat = subprocess.run([decoder, "-dcq"], input=va[4096:4096+size],
                          check=True, capture_output=True, timeout=10).stdout
    require(sha256(flat).hexdigest() == "fab50ad846763e05ba8dd9c495eb97e28d8c9c835f137a98bb3f337115a31e4e",
            "vendor newc")
    return kernel, flat


def module_files(data):
    files = {}
    pos = 0
    while pos + 110 <= len(data):
        require(data[pos:pos+6] == b"070701", "newc header")
        length = int(data[pos+54:pos+62], 16)
        size = int(data[pos+94:pos+102], 16)
        end = pos + 110 + size
        start = (end+3) & ~3
        require(0 < size <= 4096 and start+length <= len(data) and data[end-1] == 0, "newc size")
        name = data[pos+110:end-1].decode("ascii").removeprefix("./")
        if name == "TRAILER!!!":
            require(not length and not any(data[start:]), "unexpected archive tail")
            return files
        if name.startswith("lib/modules/"):
            tag = name[12:]
            require(tag and "/" not in tag and tag not in files, "module archive entry")
            files[tag] = data[start:start+length]
        pos = (start+length+3) & ~3
    raise ValueError("missing newc trailer")


def sections(body):
    require(body[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", body, 16) == (1, 183),
            "expected a relocatable AArch64 object")
    base, = struct.unpack_from("<Q", body, 40)
    stride, count, table = struct.unpack_from("<3H", body, 58)
    require(stride == 64 and 0 < table < count and base+stride*count <= len(body), "section headers")

    def record(idx):
        header = base + idx*stride
        name, kind = struct.unpack_from("<II", body, header)
        off, size = struct.unpack_from("<QQ", body, header+24)
        require(kind == 8 or off+size <= len(body), "section bounds")
        return name, body[off:off+size] if kind != 8 else b""

    names = record(table)[1]
    for i in range(count):
        start, payload = record(i)
        yield names[start:names.index(b"\0", start)], payload


def exports(records):
    sections_by_name = dict(records)
    strings = sections_by_name[b".strtab"]
    checksums, names = {}, {}
    for pos, _, _, index, offset, _ in struct.iter_unpack("<IBBHQQ", sections_by_name[b".symtab"]):
        name = strings[pos:strings.index(b"\0", pos)]
        if name.startswith(b"__crc_"):
            section, data = records[index]
            require(section in (b"__kcrctab", b"__kcrctab_gpl") and offset % 4 == 0, "version table")
            checksums[name[6:]] = (section[9:], offset//4, struct.unpack_from("<I", data, offset)[0])
        elif name.startswith(b"__ksymtab_"):
            section, data = records[index]
            require(section in (b"__ksymtab", b"__ksymtab_gpl") and offset % 12 == 0, "export table")
            names[name[10:]] = (section[9:], offset//12)
    require(names == {sym: row[:2] for sym, row in checksums.items()}, "export and version order")
    require(len(checksums)*4 == sum(len(sections_by_name.get(n, b""))
                                   for n in (b"__kcrctab", b"__kcrctab_gpl")), "export count")
    return {name: row[2] for name, row in checksums.items()}


def builtin(image):
    # Specific to this pinned arm64 Image. Two consecutive sorted PREL32
    # export tables, then a 32-bit version per symbol in the same order.
    require(sys.byteorder == "little", "host byte order")
    rx = re.compile(rb"[A-Za-z_][A-Za-z_0-9]{0,150}\0")
    strings = {m.start(): m[0][:-1] for m in rx.finditer(image)}
    words = memoryview(image).cast("i")
    positions = {i for i, v in enumerate(words) if i*4+v in strings}
    starts = [i for i in positions if i-3 not in positions and
              all(j in positions for j in range(i, i+3*128, 3))]
    require(len(starts) == 1, "ambiguous export tables")
    i = starts[0]
    names = []
    while i in positions:
        names.append(strings[i*4+words[i]])
        i += 3
    breaks = [j for j in range(1, len(names)) if names[j-1] >= names[j]]
    require(len(names) == len(set(names)) == 7535 and breaks == [3055], "GKI export order")
    return dict(zip(names, struct.unpack_from("<7535I", image, i*4-4)))


def key(name):
    return name.removeprefix("/lib/modules/").removesuffix(".ko").replace("-", "_")


def closure(graph, seeds):
    seen = set()

    def visit(name, trail=frozenset()):
        require(name not in trail, "cyclic dependency")
        require(name in graph, "missing module")
        if name not in seen:
            for dep in graph[name]:
                visit(dep, trail | {name})
            seen.add(name)

    for n in seeds:
        visit(n)
    return seen


def read_modules(files):
    normal = [key(n) for n in files["modules.load"].decode("ascii").splitlines()]
    require(len(normal) == len(set(normal)) == 125 and normal[89] == "ufs_qcom", "normal startup list")
    blocked = {key(s.split()[1]) for s in files["modules.blocklist"].decode("ascii").splitlines()
               if s.startswith("blocklist ")}
    require(not blocked.intersection(normal), "blocked early module")
    depfile = {}
    for row in files["modules.dep"].decode("ascii").splitlines():
        tag, values = row.split(":")
        require(key(tag) not in depfile and all(x.startswith("/lib/modules/") and x[13:] in files
                for x in [tag, *values.split()]), "module dependency path")
        depfile[key(tag)] = {key(x) for x in values.split()}
    require(len(depfile) == 347, "modules.dep size")
    objects = {key(k): v for k, v in files.items() if k.endswith(".ko")}
    require(len(objects) == 347 and set(objects) == set(depfile), "module inventory")
    graph, requests, provided = {}, {}, {}
    for name in normal:
        records = list(sections(objects[name]))
        sc = dict(records)
        info = sc[b".modinfo"].split(b"\0")
        require(info.count(b"name="+name.encode("ascii")) == 1, "name disagreement")
        deps, = [x[8:].decode("ascii") for x in info if x.startswith(b"depends=")]
        graph[name] = {key(n) for n in deps.split(",") if n}
        versions = sc[b"__versions"]
        requests[name] = {sym.split(b"\0")[0]: crc for crc, sym in struct.iter_unpack("<Q56s", versions)}
        require(versions and len(requests[name])*64 == len(versions), "import versions")
        provided[name] = exports(records)
    for name in normal:
        require(closure(graph, [name]) == closure(depfile, [name]), "dependency lists disagree")
    return graph, requests, provided


def check_group(group, graph, requests, provided, kernel):
    providers = {sym: (None, crc) for sym, crc in kernel.items()}
    for name in group:
        for sym, crc in provided[name].items():
            require(sym not in providers, "multiple providers")
            providers[sym] = (name, crc)
    counts = Counter()
    distinct = set()
    for name in group:
        allowed = closure(graph, [name]) - {name}
        require(allowed <= group, "dependency missing from group")
        for sym, crc in requests[name].items():
            require(sym in providers, "no provider")
            source, actual = providers[sym]
            require(source is None or source in allowed, "undeclared dependency")
            require(crc == actual, "version mismatch")
            counts["kernel" if source is None else "modules"] += 1
            distinct.add(sym)
    return len(group), len(distinct), counts["kernel"], counts["modules"]


def check_trees(files, folder):
    # Use this project's parser, and only the four pinned reference trees.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "diagnostic/staging"))
    from references import KNOWN, properties
    hc = "/soc/ufshc@1d84000"
    phy = "/soc/ufsphy_mem@1d80000"
    aliases = {}
    normal = files["modules.load"].decode("ascii").splitlines()
    for name, blob in files.items():
        if name.endswith(".ko"):
            for tag in dict(sections(blob))[b".modinfo"].split(b"\0"):
                if tag.startswith(b"alias=of:N*T*C"):
                    aliases.setdefault(tag, set()).add(name)
    require(len(KNOWN) == 4, "reference count")
    for idx, digest in enumerate(KNOWN):
        raw = pinned(folder / f"merged{idx}.dtb", digest)
        nodes = {hc: {}, phy: {}}
        for path, name, value in properties(raw):
            if path in nodes:
                require(name not in nodes[path], "duplicate property")
                nodes[path][name] = value
        require(nodes[hc]["phys"] == nodes[phy]["phandle"] and len(nodes[hc]["phys"]) == 4
                and nodes[phy]["#phy-cells"] == bytes(4), "UFS PHY link")
        for path, pos, filename in [(phy, 12, "phy-qcom-ufs-qmp-v4-pineapple.ko"), (hc, 90, "ufs_qcom.ko")]:
            node = nodes[path]
            require(node["status"] in (b"ok\0", b"okay\0"), "inactive storage node")
            compatible = node["compatible"]
            require(compatible.endswith(b"\0") and compatible.count(b"\0") == 1, "compatible")
            alias = b"alias=of:N*T*C" + compatible[:-1]
            require(aliases.get(alias) == {filename} and normal[pos-1] == filename, "driver mismatch")
    print("PASS four reference trees, unique UFS controller and PHY, both on normal list")


def tests():
    g = {"disk": {"bus"}, "bus": set()}
    imports = {"disk": {b"a": 3}, "bus": {b"b": 4}}
    exports = {"disk": {}, "bus": {b"a": 3}}
    kernel = {b"b": 4}
    require(check_group(set(g), g, imports, exports, kernel) == (2, 2, 1, 1), "positive control")
    for reason, group, edges, builtin_symbols in [
        ("no provider", set(g), g, {}),
        ("multiple providers", set(g), g, {b"a": 3, b"b": 4}),
        ("version mismatch", set(g), g, {b"b": 5}),
        ("dependency missing from group", {"disk"}, g, kernel),
        ("undeclared dependency", set(g), dict(g, disk=set()), kernel),
        ("cyclic dependency", set(g), dict(g, bus={"disk"}), kernel),
    ]:
        try:
            check_group(group, edges, imports, exports, builtin_symbols)
        except ValueError as exc:
            require(str(exc) == reason, "wrong rejection")
        else:
            raise ValueError(f"accepted {reason}")
    print("PASS synthetic pair, six negative controls")


def main():
    tests()
    if sys.argv[1:] == ["--test"]:
        return
    require(len(sys.argv) == 1 or (len(sys.argv) == 3 and sys.argv[1] == "--trees"),
            "expected --test, --trees DIRECTORY or no arguments")
    image, archive = inputs()
    files = module_files(archive)
    if len(sys.argv) == 3:
        check_trees(files, Path(sys.argv[2]))
    graph, requests, provided = read_modules(files)
    kernel = builtin(image)
    for label, group, expected in [
        ("UFS", closure(graph, ["ufs_qcom"]), (27, 782, 1560, 89)),
        ("normal", set(graph), (125, 2126, 5669, 591)),
    ]:
        stats = check_group(group, graph, requests, provided, kernel)
        require(stats == expected, "unexpected coverage")
        print(f"PASS {label} modules={stats[0]} symbols={stats[1]} from_GKI={stats[2]} from_modules={stats[3]}")


if __name__ == "__main__":
    main()

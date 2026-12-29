# SPDX-License-Identifier: MIT
"""Rebuild only the embedded QEMU DT for the two virtual Linux return paths."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

COMMON = {
    "pack.py": "7b87efb05ab31fc90be369af495de9146710689f85ef8a852a4cf7e2d354e41e",
    "pack_m19.py": "1951f759a7af40373f3140bc5761e21a2d646f303ee72cf104f98e872df70cc4",
    "pack_m20.py": "3cad0f523b0794d1cfd73524ef12775d09c2ba940a66752f239f528e830f7f0e",
    "pack_m21.py": "e98180d3001984ea93f5811a093a244cf1fcafe379f3f77ee1432fd420f468db",
    "loader.c": "65fbc20b43652f3f376fe760da94a1e9ff6adb9b4005455962c10695d7598b72",
    "inplace-el1.dtb": "ab67cc3069fa132490f70d6214be0e5033ab5937ff103811ff7664cff5b3358a",
    "/usr/bin/fdtput": "bd712844d309ce60557a024ce5781a5e83c7291e7fc9e34df94740a32295637f",
}
VERSIONS = {
    "23": {
        "Image": "e31e23fbce46f9c3841ffeeb180313751f2a111119d88b4d8581069972e1be41",
        "compress.py": "0394111e86190b44b81266025de1cc8cc11098517f5d4c5197b2217a0c237461",
        "wrap.py": "37966ceea01750ee9c44555920cb4aa2d2cbab7edb115a5579169465b5e7f2f6",
    },
    "30": {
        "Image": "326e59999e71f51a821ed297f50a9d6e6589a0ca40e82ae0c1c9d7c26874eb8b",
        "compress30.py": "f64c5b26f83bc98ceff407a6317f6997d6c5e72648a94ea974f8c71afc355244",
        "wrap30.py": "db7b65eaf09a1654bfee999cb0dc8de8cc529a52db459057e596e7a4e923f00f",
    },
}
EL1 = "ef7d1888f89429d7acddf3494209c9b1e14876df4513f72f273d0738c9245c95"


def make(version):
    wd = Path.cwd()
    if not (version in VERSIONS and wd.name == "linux"+version and wd.parent.name == "test30"
            and Path("/.dockerenv").exists() and Path("/tmp") in wd.parents):
        raise ValueError("isolated return-path test only")
    for name, digest in {**COMMON, **VERSIONS[version]}.items():
        if Path(name).is_symlink() or sha256(Path(name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    if version == "23":
        import compress as codec
        import wrap as loader
    else:
        import compress30 as codec
        import wrap30 as loader
    tree = Path("inplace-el1.dtb")
    original = tree.read_bytes()
    subprocess.run(["/usr/bin/fdtput", "-t", "x", tree, "/memory@40000000", "reg",
                    "0", "40000000", "1", "40000000"], check=True)
    final = tree.read_bytes()
    expected = original[:563]+bytes([1, 0x40])+original[565:]
    if sha256(final).hexdigest() != EL1 or final != expected:
        raise ValueError("unexpected change in QEMU DT")
    codec.DT["el1"] = EL1
    codec.compress("el1")
    payload = Path("linux-el1.z").read_bytes()
    loader.VECTORS["el1"] = (len(payload), sha256(payload).hexdigest())
    with Path("loader-el1.efi").open("xb") as handle:
        handle.write(loader.wrap("el1"))


if __name__ == "__main__":
    make(*sys.argv[1:])

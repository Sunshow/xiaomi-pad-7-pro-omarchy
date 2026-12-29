# SPDX-License-Identifier: MIT
"""Pinned #M38 FAT and RAM package, using the #M36 reference image."""
from menu38 import original,change
from efi38 import update,emit
def package():
    disk=update(original("disk37.py","e338aa423c0d2e32960e80c31c5e2c61e6e464194691b3c635b43479d6ab9d7d"))
    for old,new in [
        ("55552512","57488384"),("55538688","57474048"),
        ("2fa7157b2d6412f3c4d5cba6299c8be30ffd9efca5dd9d37dbd7a4f56d7e5c6c","889edee901675d011d2a40e901ead349393e1d0bd2ac07e8720b9aa3020d0092"),
        ("a669b512a365dcfa5809402b580d5c816ae9d9e791f300f6049596bea058f754","3e77b73b0ea45ddd5a859e6f1a91ee8115d4f4c65c27cd18698359ef00bb962e"),
        ("0x34fa600","0x36d3000"),
        ("a5a51ec4e50deee6c5ebb5854b49c724975ccdaa0b5386b456cf937c5558a0dc","9c7ef0cc09debc55536c5b3a795fe6500b970a8fe07bc0592ab5fd583db4fb1c"),
        ("c6000897bcc69208d1007ef32a4a4f5eb386058da2a05756731c51425d7f346a","db42fb841b88f07e1c78804e8c68dace3e06297cde37e3e554eb902502925045"),
        ("c320ceaae3ffd6885c25d7acadb0de9a0556a35a9625ff37332807ef28ccd46d","86011a3f4c8c7ea3d1e6016e4f76b5c744df6e708db7c2998b0873679478a49e"),
        ("4881fddac98685d1c0834c5b3856d52c3fcc0aba1437161ce5f558af61944598","a777de61e568a3e6e7373ebe4b0fe9fa8571b36852507d6d29d02f75491dd46e"),
        ("0580d8851fd428473b5e8e13e85fa41522be26ec5bbc68e55aa9e5d503f699b1","bb496f7034d86fcd6a2b58140324cd456d10b5df5f155c6df4a8e5aa0fba66bf")]:
        disk=change(disk,old,new)
    return disk.replace("ram37","ram38").replace('"37.fat"','"38.fat"')
if __name__=="__main__":
    emit("disk38.py",package())
    entry=update(original("entry37.py","768ebca64c5a3adb43cd67472520a2040fc302e80fd7f9559da99562182d1a87"))
    emit("entry38.py",entry.replace("ram37.img","ram38.img").replace("entry37.","entry38.").replace("tablet37.fat","tablet38.fat"))
    model=update(original("model37.py","5730f2d45a14bbbeb8f54783cd1488e3c08cf00a7e0b432acdf413b372627b09"))
    emit("model38.py",change(model.replace("../diskless","../probe").replace('Path("model37")','Path("model38")'),
        "ce86afd1290458d84d4a58e6133b7c1f54f9bd1118a5212763d000e4c3575578","2101f2aff5328fd61be47a36784c214b9126242108e6e550594822aba9426054"))

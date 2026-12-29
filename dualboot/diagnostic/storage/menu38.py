# SPDX-License-Identifier: MIT
"""Generate the five-entry M38 menu from the exact reviewed M37 sources."""
from pathlib import Path
from hashlib import sha256

def original(name,pin):
    p=Path(__file__).resolve().parent.parent/"diskless"/name
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=pin:
        raise ValueError(name)
    return p.read_text()

def change(s,key,value):
    if s.count(key)!=1: raise ValueError(key)
    return s.replace(key,value)

if __name__=="__main__":
    src=original("menu37.py","0c9388f29fff1483824adc1c0d3b72d6b803cd43d8a9fe7589ec297d19ef2a88")
    src=src.replace("bundle-m37.","bundle-m38.").replace("art37.py","art38.py")
    src=src.replace("ram37.toml","ram38.toml").replace("diskless37","storage38")
    for a,b in [("RAM   /   37","RAM   /   38"),("原厂内核测试","存储读取测试"),
        ("不载入 HyperOS，测试后自动重启","加载原厂驱动，测试后自动重启"),
        ("仅内存","实验"),("GKI RAM test","UFS read test"),("cancel diskless","cancel storage")]:
        src=change(src,a,b)
    run=original("firmware37.sh","3a3a480fa3e279c5f1889987dd6e89eb14a1a8c328f44348ff59f43b02e0aa98")
    run=run.replace("bundle-m37.","bundle-m38.").replace("menu37.py","menu.py").replace("volume37","volume38")
    for name,s in [("menu.py",src),("firmware38.sh",run)]:
        with Path(name).open("x") as dst:dst.write(s)

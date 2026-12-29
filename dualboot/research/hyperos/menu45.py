# SPDX-License-Identifier: MIT
"""Build an explicit, separate manual HyperOS entry from the RAM/44 UI.
This generator only edits an isolated build tree. No device access.
"""
from hashlib import sha256
from pathlib import Path
import re

def check(value,name):
    if not value:
        raise ValueError(name)

def source(path,digest):
    p=Path(path)
    check(p.resolve()==Path.cwd()/p and p.is_file(),path)
    text=p.read_bytes()
    check(sha256(text).hexdigest()==digest,path)
    return text.decode()

def change(s,a,b):
    check(s.count(a)==1,a)
    return s.replace(a,b)

def emit(path,text,mode='x'):
    with open(path,mode) as f:
        f.write(text)
    print(sha256(text.encode()).hexdigest(),path)

def safe():
    check(Path('/.dockerenv').is_file() and
          re.fullmatch(r'/tmp/m15-placement\.[a-zA-Z0-9]+/bundle-m45\.[a-zA-Z0-9]+',str(Path.cwd()))
          and len(Path('/proc/net/route').read_text().splitlines())==1
          and not any(Path('/dev').glob('sd*')) and not any(Path('/dev').glob('nvme*')),
          'isolated build only')

if __name__=="__main__":
    safe()
    art=source("dual/art44.py","cde74f008a62448c4b0d98eab85544ae0523c1a3abff57d9f85582f2f3b61c21")
    for a,b in [("安卓签名检查","HyperOS"),("只读验证签名和系统卷，完成后重启","Android 15  /  A 槽  ·  本次启动"),
                ("再按电源键测试，音量键取消","再按电源键启动，音量键取消"),("RAM   /   44","RAM   /   45")]:
        art=change(art,a,b)
    emit("dual/art45.py",art)
    firmware=source("dual/firmware44.sh","0b60dfdbc9ef3aab085dbb32b5f8fcdfc6e684a6a6fb7937f1ff6308d35af85b")
    emit("dual/firmware45.sh",change(change(firmware,"art44.py","art45.py"),"bundle-m44.","bundle-m45."))
    config=source("lab/ram43.toml","aaa84b54d2054a74b607c3551be11f21b9eb2e513616c0f4deb97049c7b9ab92")
    config=change(change(config,'id = "storage43"','id = "hyperos45"'),'Android integrity check','HyperOS')
    check(config.count('default = "omarchy"')==1 and config.count('timeout = 15')==2,"timeout")
    emit("lab/ram45.toml",config)
    lib=Path("dual/project/UniXNUPkg/Library/UniXNULib")
    main=source(lib/"Main.c","41435166ae2203b58fc2ee21391e9431797a206729edb1a065c19a67d04c09d7")
    menu=source(lib/"MuyuMenu.c","95654ef305b0bc9485b814b8a394629840867e51147749166eed60b0572f6d6e")
    # The previous diagnostic must never acquire this new dispatch route.
    main=change(main,'if (Index == 4) BootCopy.Args = L"muyu.storage43";',
                'if (Index == 4) BootCopy.Args = L"muyu.hyperos45";')
    menu=change(menu,'"storage43"','"hyperos45"')
    menu=change(menu,'cancel storage','cancel hyperos')
    check('if (Selected == 4 && (!Confirm || !Show (&S, 4, GkiStart))) Selected = MAX_UINTN;' in menu
          and 'Selected = 0, Wait' in menu,'manual confirmation')
    emit(lib/"Main.c",main,'w')
    emit(lib/"MuyuMenu.c",menu,'w')

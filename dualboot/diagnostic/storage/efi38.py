# SPDX-License-Identifier: MIT
"""Use the M37 loader and allocation model. Leave both already-enabled UFS
nodes unchanged. The lab and board applications continue to be disjoint.
"""
from pathlib import Path
from hashlib import sha256
from menu38 import original,change
def emit(name,s):
    with Path(name).open("x") as out:out.write(s)
    print(name,sha256(s.encode()).hexdigest())

RD="ccd7a4ec1e943ed8ec6d76ffa98186e311f041ff1ca71a5a9b7240b904ce202b"
OLD="7c2a57ca370f3c9883cab0446d11ae62b4fb638dd53a419306f7a1366632dc69"
def update(s):
    return (s.replace("bundle-m37.","bundle-m38.").replace("LAB37","LAB38")
        .replace("view37.lz4","storage.lz4").replace("460519","2396607")
        .replace("0x60dfcb75","0xbe74417e").replace(OLD,RD)
        .replace("diskless37","storage38").replace("muyu.diskless=37","muyu.storage=38")
        .replace("target37","target38").replace("launch37","launch38").replace("app37","app38")
        .replace("prepare37","prepare38").replace("disk37","disk38"))
def target():
    s=update(original("target37.c","980b6850f11f359fe495154ea13f6721566b82733950d7f7d005815700b3cdbc"))
    for k,v in [
        ("Build the only permissible diskless pair.","Keep UFS and PHY enabled on this specific storage test."),
        ('    static const char disabled[]="disabled";\n',""),
        ('        !put34(scratch,HC34,"status",disabled,sizeof(disabled)) ||\n',""),
        ('        !put34(scratch,PHY34,"status",disabled,sizeof(disabled)) ||\n',""),
        ("policy34(dt)!=0xbf","policy34(dt)!=0xff"),
        ('!value32(dt,host,"status","disabled") || !value32(dt,phy,"status","disabled")',
         '!enabled32(dt,host) || !enabled32(dt,phy) || hardware32(dt)!=0x7ff')]:
        s=change(s,k,v)
    return s
if __name__=="__main__":
    emit("target38.c",target())
    launch=update(original("launch37.h","4a59ee31ab8820168470acfa45ec2c23d5b51ca89651ddaa03481bcadcd0b7c0"))
    emit("launch38.h",launch.replace("0x3700U","0x3800U").replace("diskless diagnostic","storage diagnostic"))
    emit("build38.py",update(original("build37.py","af559cb4a0f9d6858b982554e7e8999f739d24f4132913c2bad3c268d06587c6")))

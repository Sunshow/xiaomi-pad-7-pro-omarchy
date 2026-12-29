# SPDX-License-Identifier: MIT
"""Add first-stage and post-mount checks to an unmodified M41 source copy."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).absolute().parent))
from prepare import emit, sub, check, read

check()
read("coexist.inc","647dd99a57b73a680fcd612487d1da0b3a983c1f22e0928473b5534bafeede75")
read("volumes.h","c95ec5498802e8ac8c616ee92bd728a5de575e9359787f3bcec995deae6b58ff")
read("device.h","b1c0a1bb681e31d3d676fc6ae201ea6ec2a2ddf3d473e6a89468e88aee07b42f")
read("reference.inc","5f9d2f14dc9a92dea2a126f86cbe5ab0c67253cf191dc0bcecf181e7dce4da64")
read("heads.inc","f786e5eb4b9cea62544a82feb36a65e4dc6ab8a5765aa48b69b54945e091b118")
read("files.inc","7ecf450122ede49483b8e0c1b11cb3eecd6b42e8d8b23a0f9c212ba8576bda2c")
s=read("readback.h","2253e838d96515305e50b4525f4619153861374082ef532d4cb0424df4bd642f")
s=sub(s,"tables=0,flags=0;","tables=0,flags=0; unsigned char a=0,b=0;")
s=sub(s,"match|=1;","{ out.a=attr; match|=1; }")
s=sub(s,"match|=2;","{ out.b=attr; match|=2; }")
emit("readback42.h",s)
s=read("panel41.h","f22a42ffadfe2ea3977d8f5cecd924a790e18f819b27aea0d7c074064b7b108c")
s=sub(s,"    unsigned values","    const auto &p=selection::progress;\n    unsigned values")
s=sub(s,"f.bsg,r.position,r.alias,detail40,pages,r.which,err",
      "p.early,p.logical,p.late,p.current,p.next,p.ok,p.files")
s=sub(s,"r.lp,r.maps,r.rows,r.edges,r.cross,r.ro,r.mounts,r.names,r.unmounted,r.removed,r.cleanup,r.post",
      "p.parts,p.mounted,p.unmounted,p.released,p.checks,r.maps,r.names,r.cleanup|p.cleanup,r.post,detail40,p.detail,err")
emit("panel42.h",s)
t=read("integrate.h","4bad2ac1b7fe1eccc4da037727efaa8aab92ab87c3332dcff1de75de0b2f8126")
t=sub(t,"    volumes::Group audit;\n","")
t=sub(t,"    auto guard=[&](unsigned i) {",'''    const char *names[8];
    for(unsigned i=0;i<8;i++) names[i]=volumes::plan[i].name;
    const auto &facts=returncheck::facts;
    if (unsigned c=selection::before(facts.a,facts.b,names)) return c;
    volumes::Group audit;
    unsigned path_code=0;
    auto guard=[&](unsigned i) {''')
t=sub(t,"        return !layout(sys,maj,min) && makedev(maj,min)==parent &&\n               safe_log() && panel(181+i);",
      """        if (layout(sys,maj,min) || makedev(maj,min)!=parent || !safe_log() || !panel(181+i))
            return false;
        if (i==8) {
            path_code=selection::mounted(sys,audit.unit[0].target,audit.unit[4].target);
            if (path_code || !safe_log() || !audit.holders(base42,8)) return false;
        }
        return true;""".replace("base42","part"))
t=sub(t,"    if (volumes::result.sys_error)","""    if (code==570 && path_code) code=path_code;
    if (!code && (selection::progress.checks!=7 || selection::progress.cleanup ||
        selection::progress.files!=12)) code=686;
    if (volumes::result.sys_error)""")
emit("integrate42.h",t)
q=read("probe41.cc","63d3188bef06a887cf33b001fc967fb83992c92df012cd11110431f6768325d6")
q=sub(q,'#include "readback.h"','#include "readback42.h"\n#include "selection.h"')
q=sub(q,'#include "panel41.h"','#include "panel42.h"')
q=sub(q,'#include "integrate.h"','#include "physical.h"\n#include "integrate42.h"')
q=sub(q,"STORAGE41","STORAGE42")
emit("probe42.cc",q)
q=read("compile41.py","b89a6cba1f2df9ddbbf1bd4999c9ca36233f92f430f909aa03d31f8768f55510")
for a,b in [("M41","M42"),("bundle-m41.","bundle-m42."),("storage=41","storage=42"),
            ('"probe41.cc"','"probe42.cc","selection.cc"'),
            ("7fb6c2596104d03129bdec74af6c78125014a165a626772653ad1f2f70cd2c06",
             "1cd9bf0506ce22beed924a406a55b2287d68fbe4ed8e7a3860eff2ec6544a4a8"),
            ('rd=archive(rows)','''rows.append(("first_stage_ramdisk",0o40755,b"",0,0))
rows.append(("first_stage_ramdisk/fstab.qcom",0o100400,checked("first-stage.fstab",
             "c869b5b794f0cd1bb907a2798919a50a1ccb5b5e31e112b486ae548ee4c8c15f"),0,0))
rd=archive(rows)''')]:
    q=sub(q,a,b)
emit("compile42.py",q)

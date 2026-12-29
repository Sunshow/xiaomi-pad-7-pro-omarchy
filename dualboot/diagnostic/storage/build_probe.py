# SPDX-License-Identifier: MIT
"""Local-only compiler for the M38 initramfs. Never run or install its contents."""
from pathlib import Path
import base64,hashlib,json,re,subprocess,sys,zlib

def require(ok,why):
    if not ok: raise ValueError(why)
def checked(p,pin):
    p=Path(p)
    require(not p.is_symlink() and p.is_file(),p)
    b=p.read_bytes()
    require(hashlib.sha256(b).hexdigest()==pin,p)
    return b
def once(s,k,v):
    require(s.count(k)==1,k)
    return s.replace(k,v)

root=Path.cwd()
require(Path("/.dockerenv").exists() and root.name=="probe" and
        root.parent.name.startswith("bundle-m38.") and Path("/tmp") in root.parents,"private lab")
checked("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
sys.path.insert(0,str(root))
from diskless import archive
strip=checked("strip.bin","23eab2336f6dd9d90310f7c817b5c880f9e6166e11786d1198c1c3413fcc45e1")
atlas=checked("atlas.bin","e953dad0ee9483eb9170bddf9692522834a5faa2ac3248836045da6b3ebd9270")
items=checked("modules/list","e97f8079ce13b8070e75ef6837035aa7552edfea35c3c5d69d9583c879540023")
pages=json.loads(checked("pages.json","235304ad2ac15221b2b4a5938fce21b1d14ddf3de298d62b44a7d2e368b9e01e"))
require(len(pages)==8 and all(k.endswith("_a") for k in pages),"A samples")
seen=set()
samples=[]
for group in pages.values():
    for k,v in group["pages"].items():
        off=int(k)
        b=base64.b64decode(v,validate=True)
        require(1048576<=off<=11274289152-4096 and off%4096==0 and off not in seen and len(b)==4096,k)
        seen.add(off)
        samples.append((off,zlib.crc32(b)))
require(len(seen)==30,"sample count")
table=["constexpr struct Sample {off_t offset; unsigned sum;} samples[]={"]
table.extend("{%dLL,%dU},"%row for row in sorted(samples))
table+=["};","constexpr struct Item {const char *name; off_t bytes; unsigned sum;} ordered[]={"]
rows=[(s,0o40755,b"",0,0) for s in ("dev","proc","sys","probe")]
modules=set()
for line in items.decode().splitlines():
    name,ref=line.split()
    require(re.fullmatch("[a-z0-9_]+",name) and name not in ("ufs_ffu","qcom_reboot_reason") and
            name not in modules,name)
    data=checked("modules/"+name+".ko",ref)
    modules.add(name)
    table.append('{"%s",%d,%dU},'%(name,len(data),zlib.crc32(data)))
    rows.append(("probe/"+name+".ko",0o100400,data,0,0))
require(len(modules)==46 and sum(len(r[2]) for r in rows)==4932960,"module count")
Path("plan.h").write_text("\n".join(table+["};",""]))
base=checked("view37.cc","ebaf7e2e38b5849fc8cf2519a8fa43c1ab7dabbe119c9e70061be23283f9ec76").decode()
base=base[:base.index("int main()")].replace('#include "strip37.cc"','')
base=once(base,"Self-contained diskless diagnostic. No Android service or module loader.",
          "Common preflight from RAM / 37. No automatic loader or Android service.")
base=once(base,'!strstr(cmd,"muyu.diskless=37 ")','!tagged(cmd)')
base=once(base,"static bool inputs()",r'''static bool tagged(const char *cmd) {
    const char *tag=strstr(cmd,"muyu.");
    return tag && (tag==cmd || tag[-1]==' ') && !strncmp(tag,"muyu.storage=38 ",16) &&
           !strstr(tag+1,"muyu.") && !strstr(cmd,"module_blacklist=") && !strstr(cmd,"initcall_blacklist=");
}
static bool inputs()''')
code=checked("strip37.cc","348f165b9dcd06ed7994a10965963c277b966d3005688213e4df6f1fb1b50ce4").decode()
code=code.replace("diskless archive","storage archive")
for node in ("ufshc@1d84000","ufsphy_mem@1d80000"):
    key='DT34 "/soc/'+node+'/status"'
    code=once(code,'!EXACT34('+key+',"disabled\\0")',
              '(!EXACT34('+key+',"okay\\0") && !EXACT34('+key+',"ok\\0"))')
# Retain the same checked descriptor. The only writable device is the volatile
# viewport opened before any module registration, unlinked immediately.
code=once(code,"static int stripe34(bool eligible) {",'''static int viewport=-1;
static int stripe34(bool eligible) {''')
code=once(code,"    return (!close(fd) && ok) ? 0 : 13;",'''    if (!ok) { close(fd); return 13; }
    viewport=fd;
    return 0;''')
Path("preflight.h").write_text(base+code)
subprocess.run(["g++","-std=c++20","-Wall","-Wextra","-Werror","-Os","-static","-s",
                "probe.cc","-lz","-o","init"],check=True,timeout=40)
init=Path("init").read_bytes()
rows += [("strip",0o100400,strip,0,0),("atlas",0o100400,atlas,0,0),
         ("dev/console",0o20600,b"",5,1),("init",0o100755,init,0,0)]
rd=archive(rows)
require(len(rd)<6<<20,"FAT budget")
Path("storage.lz4").write_bytes(rd)
for name in ("plan.h","preflight.h","init","storage.lz4"):
    data=Path(name).read_bytes()
    print(name,len(data),hashlib.sha256(data).hexdigest(),hex(zlib.crc32(data)))

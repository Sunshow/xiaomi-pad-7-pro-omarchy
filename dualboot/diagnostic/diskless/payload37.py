# SPDX-License-Identifier: MIT
"""Build a single-purpose PID 1 and its screen in a private, unmounted lab."""
from pathlib import Path
from hashlib import sha256
from zlib import crc32
import subprocess, sys

def read(path, pin):
    p = Path(path)
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest() != pin:
        raise ValueError(path)
    return p.read_text()


def change(src, before, after):
    if src.count(before)!=1:
        raise ValueError(before)
    return src.replace(before,after)


if (not Path("/.dockerenv").is_file() or Path.cwd().name!="diskless" or
    not Path.cwd().parent.name.startswith("bundle-m37.") or Path("/tmp") not in Path.cwd().parents):
    raise SystemExit("private lab required")
read("diskless.py","8953db37a4bd5b4290de7faefc992a11405c3f228645a763a2af3805c641d0c5")
sys.path.insert(0,str(Path.cwd()))
import diskless
strip = read("strip.cc","66b152d85a564c3b49dbe98a482031dc252b979a68fd1b764ad2804410e26b0a")
strip = strip[:strip.index("// Virtual")] + """// For this one diskless archive only. Restrict all output to the RAM
// viewport after checking its DT, driver, physical bounds and device number.
""" + strip[strip.index("#include"):]
i, j = strip.index("    if (!EXACT34(DT34"), strip.index("    if (!EXACT34(SPLASH34")
strip = strip[:i]+r'''    if (!EXACT34(DT34 "/model","Qualcomm Technologies, Inc. Muyu based on SM8635\0") ||
        !EXACT34(DT34 "/compatible","qcom,cliffs-mtp\0qcom,cliffs\0qcom,mtp\0") ||
        !EXACT34(DT34 "/qcom,msm-id",
                 "\0\0\x02\x82\0\x01\0\0\0\0\x02\x78\0\x01\0\0"
                 "\0\0\x02\x83\0\x01\0\0\0\0\x02\x66\0\x01\0\0") ||
        !EXACT34(DT34 "/qcom,board-id","\0\0\0\x08\0\0\0\0") ||
        !EXACT34(DT34 "/soc/ufshc@1d84000/status","disabled\0") ||
        !EXACT34(DT34 "/soc/ufsphy_mem@1d80000/status","disabled\0") ||
        !EXACT34(DT34 "/reserved-memory/original@b6000000/no-map","") ||
        !EXACT34(DT34 "/reserved-memory/original@b6000000/reg",
                 "\0\0\0\0\xb6\0\0\0\0\0\0\0\x02\0\0\0")) return 4;
''' + strip[j:]
# An exclusive, non-followable node in the private initramfs. The only
# permitted major:minor must ALSO resolve back to this exact RAM namespace.
strip = change(strip,'    constexpr size_t bytes',r'''    struct stat node, backend;
    if (stat(BLOCK34,&node) || stat("/sys/dev/block/259:0",&backend) ||
        node.st_dev!=backend.st_dev || node.st_ino!=backend.st_ino) return 8;
    constexpr size_t bytes''')
main = read("view36.cc","9980f4849b93548d948ecded41d75d7ce8c9f33ae44e337d944bb41d8acf9e0a")
main = main[:main.index("// Diskless")] + "// Self-contained diskless diagnostic. No Android service or module loader.\n"+main[main.index("#include"):]
main = main.replace('strip.cc','strip37.cc').replace("DISKLESS36","DISKLESS37").replace("sleep(4)","sleep(6)")
main = change(main, 'strstr(cmd,"androidboot.")', '(!strstr(cmd,"muyu.diskless=37 ") || !strstr(cmd,"bootconfig ")) || strstr(cmd,"androidboot.")')
main = change(main, '    if (!rc) sleep(6);', '    if (!rc) sleep(6);  // Let the user read the on-screen result.')
art = read("panel36.py","726d980e942870c78611a0bae346906c4dc36f8b77bb87e1b9e81676900b2aa5")
art = art.replace("A  36","A  37").replace("原厂内核测试完成","原厂内核已运行").replace("未启动 HyperOS，检测结束后自动重启","未启动 HyperOS，6 秒后自动重启")
for path, data in [("strip37.cc",strip),("view37.cc",main),("panel37.py",art)]:
    with Path(path).open("x") as f: f.write(data)
subprocess.run([sys.executable,"-IB","panel37.py"],check=True)
subprocess.run(["g++","-std=c++17","-Os","-static","-s","-Wall","-Werror","-Wextra","view37.cc","-o","init"],check=True)
rows = [(p,0o40755,b"",0,0) for p in ("sys","dev","proc")]
data = diskless.archive(rows+[("dev/console",0o20600,b"",5,1),
    ("strip",0o100400,Path("strip.bin").read_bytes(),0,0),
    ("init",0o100755,Path("init").read_bytes(),0,0)])
with Path("view37.lz4").open("xb") as f: f.write(data)
for name in ("view37.cc","strip37.cc","init","strip.bin","view37.lz4"):
    p=Path(name).read_bytes()
    print(name,len(p),sha256(p).hexdigest(),hex(crc32(p)))

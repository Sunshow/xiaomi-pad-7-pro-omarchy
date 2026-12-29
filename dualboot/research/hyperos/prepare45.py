# SPDX-License-Identifier: MIT
"""Generate the two different launch targets. Local pinned lab only."""
from pathlib import Path
from hashlib import sha256
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from menu45 import safe, check, source, change, emit

LAB_DIGEST = "48e30320681eb7179a1e8d4e2f6288906aebe611957bde48f06a019ae44948f1"
def between(text, left, right, replacement=""):
    check(text.count(left)==text.count(right)==1, (left,right))
    i,j=text.index(left),text.index(right)
    check(i<j,left)
    return text[:i]+replacement+text[j:]

def create():
    for name,pin in [
        ("src/measure.py","0080df64cd25ef3c0a6bca472f565c1fe4249d70576cddf9558f2bf4b36b0df2"),
        ("src/measure.c","8eeabe00b73642615fbc04b3011389f32b6260c079ef3fb04eaf4122a8c53354"),
        ("src/sysdeps.c","6a8680d0d19e5a93b327062ba54b204c1e9741bd25aaf2de7963ffed23f6dcc4"),
        ("lab/chain44.inc","e1d4100691cd91322c0ffd685b405a4e7ece9d69250e2fe1a093f384ad556087"),
        ("lab/base37.inc","e855e1e50b47c0177fc4d4552c242d62b3098003839f441227e811c215ba4f5d")]:
        source(name,pin)
    original=source("lab/check44.c","29b23a0c350845e1ad8faaa524d7380b377a4f2e640fb257c3dc0106bef3d331")
    code=between(original,"// Keep UFS","#include \"base37.inc\"",
                 "// Only the scratch DT and the detached copy may be edited.\n")
    code=between(code,"#define INIT37","static int muyu37",
                 '_Static_assert(sizeof(signed44)==12928,"signed metadata");\n\n')
    code=between(code,"static const char args37","int prepare43",'''// Preserve the original command line, UFS, splash and every other
// property except the two initrd addresses and the original-data guard.
static int sealed45(const void *dt, const void *scratch)
{
    if (fdt_totalsize(scratch)>MAXTREE || fdt_check_full(scratch,fdt_totalsize(scratch)) ||
        !equal32(dt,scratch) || !muyu37(scratch) || !fit37(scratch) ||
        screen34(scratch)!=0x5f || policy34(scratch)!=255) return 0;
    int g=fdt_path_offset(scratch,"/reserved-memory/" GUARD);
    return g>=0 && extent34(scratch,g,0xb6000000,0x2000000) && empty34(scratch,g,"no-map");
}

''')
    code=between(code,"    static const uint8_t region","    // Check and discard")
    code=between(code,"    if (fdt_open_into","    unsigned pos, confirm;",
                 "    if (!sealed45(dt,scratch)) return 5;\n")
    code=between(code,"// SPDX-License-Identifier: MIT\n// Body of prepare43","    enum { ADDED")
    code=change(code,"NEW_START>INIT37 && ADDED<2374",
                "NEW_START>=20026575U+2307770U && ADDED<2374")
    code=change(code,"int prepare43(","int prepare45(")
    code=code[:code.index("    // No Android init,")]+'''    // Includes both complete archives and all unused padding.
    if (memcmp(dst,rd,NEW_START) || !sealed45(dt,scratch)) return 8;
    return 0;
}
'''
    check(all(x not in code for x in ["pmem-region","INIT37","init37","args37","storage.lz4",
          "fdt_setprop","put34(","memset(dst","clk_ignore","pd_ignore","muyu.storage"]),"old diagnostic")
    emit("lab/check45.c",code)

    # The simulator has no call or assembly to exit firmware into GKI.
    launch=source("lab/launch43.h","6749e4cecb2c350c2fe7c09211b3304c6324ea134e8ae3f2ac8bc2549f82d971")
    for a,b in [
        ("storage diagnostic","HyperOS entry"),
        ("muyu.storage43","muyu.hyperos45"),("storage43(","hyperos45("),("int prepare43(","int prepare45("),("code=prepare43(","code=prepare45("),
        ("extern const UINT8 init37[];\n",""),
        ('#include "jump37.inc"','''#if defined(LAB43) == defined(TABLET45)
#error Select exactly one target
#elif defined(TABLET45)
#include "jump37.inc"
#else
extern int check_full_copy(const UINT8 *,UINTN);
#endif'''),
        ("static EFI_STATUS exit37(","#ifdef TABLET45\nstatic EFI_STATUS exit37("),
        ("static EFI_STATUS hyperos45(","#endif\nstatic EFI_STATUS hyperos45("),
        ("        !crc31(bs,init37,2594630U,0x6f4a817fU) ||\n",""),
        ("        !crc31(bs,(VOID *)VM31_END,2594630U,0x6f4a817fU)) goto done;",
         """        !crc31(bs,(VOID *)VM31_END,20026575U,0x458cb6d8U) ||
        !crc31(bs,(VOID *)(VM31_END+20026575U),2307770U,0xf686d27fU)) goto done;"""),
        ("    status=exit37(bs,self);",'''#ifdef TABLET45
    status=exit37(bs,self);
#else
    (void)self;
    status=REPORT_ERR(check_full_copy((const UINT8 *)VM31_END,VM31_RD) ? 0x68 : 0x69);
#endif''')]:
        launch=change(launch,a,b)
    emit("lab/launch45.h",launch)
    witness='''// SPDX-License-Identifier: MIT
#if !defined(LAB43) || defined(TABLET45)
#error QEMU only
#endif
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "libavb/avb_sha.h"
int check_full_copy(const uint8_t *in, size_t size) {
    static const uint8_t expected[32]={DIGEST};
    if (size!=22337604) return 0;
    _Alignas(16) AvbSHA256Ctx ctx;
    avb_sha256_init(&ctx);
    avb_sha256_update(&ctx,in,size);
    return !memcmp(avb_sha256_final(&ctx),expected,32);
}
'''.replace("DIGEST",",".join(map(str,bytes.fromhex(LAB_DIGEST))))
    emit("lab/witness45.c",witness)
    build=source("lab/build44.py","bb08d399a1ed27d135cd339ef40467833d0921373c85b19575e85152caa86296")
    build=between(build,'rd=pinned("storage.lz4"', 'gki=pinned("GKI.z"')
    build=build.replace("app43","app45").replace("check44","check45")
    for a,b in [
        ("bundle-m44.","bundle-m45."),("launch43.h","launch45.h"),("storage43(","hyperos45("),
        ("muyu.storage43","muyu.hyperos45"),("EMPTY,gki,z,rd,","EMPTY,gki,z,"),
        ("len(rd)==2594630 and zlib.crc32(rd)==0x6f4a817f and ",""),
        ('("storage.lz4","GKI.z",','("GKI.z",'),
        ('flags=[] if label','flags=["-DTABLET45=1"] if label'),
        ('    from measure import compiler,pin','    from measure import compiler,pin,FLAGS'),
        ('        crc=[', '''        if label=="machine":
            witness=str(Path("witness45.c").resolve())
            subprocess.run(common+flags+lib+["-std=c11",*FLAGS,witness],cwd=wd,check=True)
            avb.append("witness45.o")
        crc=['''),
        ('    require(data.index(EMPTY)%8==0 and (b"ttyAMA0" in data)==(label=="machine"),"identity")',
         '''    require(data.index(EMPTY)%8==0,"alignment")
    require(data.count(bytes.fromhex("'''+LAB_DIGEST+'''"))==int(label=="machine"),"lab witness")
    require(not any(x in data for x in (b"muyu.storage=", b"storage.lz4",
            "muyu.storage43".encode("utf-16-le"),Path("storage.lz4").read_bytes())), "diagnostic")'''),
        ('placement=text(', '''# No writable diagnostic framebuffer helper in either target.
helpers=helpers[:helpers.index("static int put34(")]+helpers[helpers.index("static int empty34("):]
placement=text(''')]:
        build=change(build,a,b)
    pins={"launch45.h":launch, "check45.c":code, "witness45.c":witness}
    build=change(build,'display=text(',''.join(
        f'pinned("{name}","{sha256(data.encode()).hexdigest()}")\n' for name,data in pins.items())+
        'pinned("chain44.inc","e1d4100691cd91322c0ffd685b405a4e7ece9d69250e2fe1a093f384ad556087")\n'
        'display=text(')
    emit("lab/build45.py",build)

if __name__=="__main__":
    safe()
    create()

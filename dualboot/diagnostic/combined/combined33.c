// SPDX-License-Identifier: MIT
// Only on a private, fully owned disposable pair. Never install this tree or
// expose the modified data to a loader. The caller erases all owned pages.
#include "inspect32.c"
#include "profile33.h"

_Static_assert(NBYTES == FRONT33 + TAIL33, "known size");
_Static_assert(FRONT33 == 20026575U + 2307770U + 2374U, "known components");

static int clean33(input33 a, input33 b, unsigned slot)
{
    if (!slot || slot >= CFG33-1 || a[slot]!='b' || b[slot]!='a' ||
        le33(b+CFG33+4)+1 != le33(a+CFG33+4)) return 0;
    return !memcmp(a,b,slot) && !memcmp(a+slot+1,b+slot+1,CFG33+3-slot) &&
           !memcmp(a+CFG33+8,b+CFG33+8,12) && le33(b+CFG33+4)==sum33(b);
}

void combined33(const void *tree, unsigned n, void *scratch, unsigned cap,
                input33 rd, unsigned char *dst, unsigned len, unsigned parts,
                word33 out[7])
{
    if (!tree || !scratch || !rd || !dst || len!=NBYTES || cap!=MAXTREE ||
        n!=0xef5cb || !disjoint33((word33)tree,n,(word33)scratch,cap) ||
        !disjoint33((word33)tree,n,(word33)rd,len) ||
        !disjoint33((word33)scratch,cap,(word33)rd,len) ||
        !disjoint33((word33)tree,n,(word33)dst,len) ||
        !disjoint33((word33)scratch,cap,(word33)dst,len) ||
        !disjoint33((word33)rd,len,(word33)dst,len)) return;
    inspect32(tree,n,scratch,cap,out);
    unsigned off=0, verify=0;
    input33 a=rd+FRONT33;
    unsigned char *b=dst+FRONT33;
    out[4]=cfg33(a,TAIL33,'b',&off);
    if (out[0]&1) {
        int chosen=fdt_path_offset(tree,"/chosen");
        int size;
        if (chosen>=0 && count(tree,chosen,"bootargs")==1) {
            input33 p=fdt_getprop(tree,chosen,"bootargs",&size);
            if (p && size>0) out[5]=args33(p,(unsigned)size);
        }
    }
    word33 flags=parts&7;
    if (!memcmp(rd,dst,len)) flags |= 8;
    unsigned gap=0;
    for (unsigned i=FRONT33-2374; i<FRONT33; ++i) gap |= rd[i];
    if (!gap) flags |= 16;
    if (out[0]==0xffff && out[2]==0x7ff && out[3]==0xf88) flags |= 32;
    out[6]=flags;
    if (flags!=63 || out[4]!=0x7ff || out[5]!=7 || off<205 ||
        off>=CFG33-1 || a[off]!='b') return;
    b[off]='a';
    unsigned sum=sum33(b);
    for (unsigned j=0;j<4;++j) b[CFG33+4+j]=(unsigned char)(sum>>(8*j));
    out[6] |= 64;
    if (cfg33(b,TAIL33,'a',&verify)==0x7ff && verify==off) out[6] |= 128;
    if (clean33(a,b,off) && !memcmp(rd,dst,FRONT33)) out[6] |= 256;
    if (equal32(tree,scratch) && hardware32(scratch)==0x7ff &&
        pointers32(tree,fdt_path_offset(tree,"/chosen"))==0xf88) out[6] |= 512;
    // Restore the scratch copy for the existing #M32 CRC comparison.
    memcpy(b,a,TAIL33);
    if (!memcmp(rd,dst,len)) out[6] |= 1024;
}

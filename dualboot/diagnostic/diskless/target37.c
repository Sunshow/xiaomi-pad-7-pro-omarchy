// SPDX-License-Identifier: MIT
// Build the only permissible diskless pair. This unit cannot call firmware.
// base37.inc contains the pinned read-only helpers from the #M36 rehearsal.
#include "base37.inc"

#define INIT37 460519U
__asm__(".section .rdata,\"dr\"\n.balign 16\n.globl init37\ninit37:\n"
        ".incbin \"view37.lz4\"\nend_init37:\n.text");
extern const uint8_t init37[], end_init37[];

static int muyu37(const void *dt)
{
    word33 v[18]={0};
    identity36(dt,v);
    // This exact sequence was measured at the bootloader output in #M36.
    // The last three properties must be absent, not ignored if present.
    return v[14]==0x0f000f0f && v[15]==0x08202531;
}

static int fit37(const void *dt)
{
    const uint64_t spans[][2] = {
        {0xb2000000, 0xb42d0000}, {0xb6000000, 0xb8000000},
        {0xb8000000, 0xb954e000}, {0xba000000, 0xba200000}
    };
    int node, ram=-1, n;
    fdt_for_each_subnode(node,dt,0) {
        if (!value32(dt,node,"device_type","memory")) continue;
        if (ram>=0) return 0;
        ram=node;
    }
    if (node!=-FDT_ERR_NOTFOUND || ram<0 || count(dt,ram,"reg")!=1) return 0;
    const uint8_t *p=fdt_getprop(dt,ram,"reg",&n);
    if (!p || n<=0 || n%16 || n>1024) return 0;
    unsigned complete=0;
    uint64_t total=0;
    for (int k=0;k<n;k+=16) {
        uint64_t a=load_be(p+k,8), len=load_be(p+k+8,8);
        if (!len) continue;
        if (len>UINT64_MAX-a || len>UINT64_MAX-total) return 0;
        total+=len;
        for (int j=0;j<k;j+=16) {
            uint64_t b=load_be(p+j,8), size=load_be(p+j+8,8);
            if (size && a<b+size && b<a+len) return 0;
        }
        for (int i=0;i<4;i++)
            if (a<=spans[i][0] && a+len>=spans[i][1]) complete|=1U<<i;
    }
    if (complete!=15) return 0;
#ifdef LAB37
    return total==0xc0000000 && coverage35(dt)==0x2b000101010100a3ULL;
#else
    return total==0x1e379d800ULL && coverage35(dt)==0x2b000101110100a3ULL;
#endif
}

static const char args37[]="muyu.diskless=37 bootconfig init=/init panic=8 "
#ifdef LAB37
    "console=ttyAMA0 earlycon=pl011,0x09000000 loglevel=7 "
#endif
    "clk_ignore_unused pd_ignore_unused regulator_ignore_unused";

static int sealed37(const void *dt)
{
    int host=fdt_path_offset(dt,HC34), phy=fdt_path_offset(dt,PHY34);
    int v=fdt_path_offset(dt,"/" VIEW34), splash=fdt_path_offset(dt,PANEL34);
    int guard=fdt_path_offset(dt,"/reserved-memory/" GUARD);
    int chosen=fdt_path_offset(dt,"/chosen");
    if (fdt_totalsize(dt)>MAXTREE || fdt_check_full(dt,fdt_totalsize(dt)) ||
        !muyu37(dt) || !fit37(dt) || policy34(dt)!=0xbf ||
        !value32(dt,host,"status","disabled") || !value32(dt,phy,"status","disabled") ||
        !extent34(dt,splash,BASE34,END34-BASE34) || !empty34(dt,splash,"no-map") ||
        !extent34(dt,v,0xe4200000,0x800000) || !value32(dt,v,"compatible","pmem-region") ||
        !empty34(dt,v,"volatile") || !empty34(dt,guard,"no-map") ||
        !extent34(dt,guard,0xb6000000,0x2000000) || !value32(dt,chosen,"bootargs",args37)) return 0;
    for (int i=0;i<2;i++) {
        const char *key=i?"linux,initrd-end":"linux,initrd-start";
        int width;
        const uint8_t *p=fdt_getprop(dt,chosen,key,&width);
        if (!p || width!=8 || count(dt,chosen,key)!=1 || load_be(p,8)!=TARGET+(i?NBYTES:0)) return 0;
    }
    return 1;
}

int prepare37(const void *dt,void *scratch,input33 rd,unsigned char *dst)
{
    word33 out[18]={0};
    static const uint8_t region[16]={0,0,0,0,0xe4,0x20,0,0,0,0,0,0,0,0x80,0,0};
    static const char disabled[]="disabled";
    if ((uintptr_t)end_init37-(uintptr_t)init37!=INIT37) return 1;
    // Check and discard the previous suffix rehearsal. The protected scratch
    // tree and the byte-identical B copy each remain private to this call.
    combined33(dt,0xef5cb,scratch,MAXTREE,rd,dst,NBYTES,7,out);
    if (out[0]!=0xffff || out[2]!=0x7ff || out[3]!=0xf88 ||
        out[4]!=2047 || out[5]!=7 || out[6]!=2047) return 2;
    if (!muyu37(dt)) return 3;
    if (!fit37(dt) || screen34(dt)!=0x5f || policy34(dt)!=255) return 4;
    if (fdt_open_into(scratch,scratch,MAXTREE) ||
        !put34(scratch,HC34,"status",disabled,sizeof(disabled)) ||
        !put34(scratch,PHY34,"status",disabled,sizeof(disabled)) ||
        !put34(scratch,PANEL34,"no-map","",0) ||
        !put34(scratch,"/chosen","bootargs",args37,sizeof(args37)) ||
        fdt_add_subnode(scratch,0,VIEW34)<0 ||
        !put34(scratch,"/" VIEW34,"volatile","",0) ||
        !put34(scratch,"/" VIEW34,"reg",region,sizeof(region)) ||
        !put34(scratch,"/" VIEW34,"compatible","pmem-region",sizeof("pmem-region")) ||
        fdt_pack(scratch) || !sealed37(scratch)) return 5;
    unsigned pos, confirm;
    input33 a=rd+FRONT33;
    unsigned char *b=dst+FRONT33;
    if (cfg33(a,TAIL33,'b',&pos)!=2047 || pos<205 || pos>=CFG33-1 || a[pos]!='b') return 6;
    b[pos]='a';
    unsigned sum=sum33(b);
    for (unsigned i=0;i<4;i++) b[CFG33+4+i]=(uint8_t)(sum>>(8*i));
    if (cfg33(b,TAIL33,'a',&confirm)!=2047 || pos!=confirm || !clean33(a,b,pos)) return 7;
    // Replace BOTH vendor and generic archives, including their padding.
    memset(dst,0,FRONT33);
    memcpy(dst,init37,INIT37);
    volatile const uint8_t *check=dst;
    unsigned diff=0;
    for (unsigned i=0;i<FRONT33;i++) diff|=check[i]^(i<INIT37?init37[i]:0);
    if (diff || !clean33(a,b,pos) || !sealed37(scratch)) return 8;
    return 0;
}

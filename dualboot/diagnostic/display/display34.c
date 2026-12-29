// SPDX-License-Identifier: MIT
// Read the incoming blob and change only the scratch copy made by #M33.
// No entry point, address dereference, driver, disk or feedback device access.
#include "combined33.c"

#define PANEL34 "/reserved-memory/splash_region"
#define HC34 "/soc/ufshc@1d84000"
#define PHY34 "/soc/ufsphy_mem@1d80000"
#define BASE34 0xe3940000ULL
#define END34 0xe6440000ULL
#define VIEW34 "pmem@e4200000"
#define PSCI34 "/soc/psci"
static int extent34(const void *dt,int node,uint64_t start,uint64_t size)
{
    if (node<0 || count(dt,node,"reg")!=1) return 0;
    int n;
    const uint8_t *p=fdt_getprop(dt,node,"reg",&n);
    return p && n==16 && load_be(p,8)==start && load_be(p+8,8)==size;
}

static int contains34(const void *dt,int node,uint64_t begin,uint64_t end,int overlap)
{
    if (node<0 || count(dt,node,"reg")!=1) return 0;
    int n, found=0;
    const uint8_t *p=fdt_getprop(dt,node,"reg",&n);
    if (!p || n<=0 || n%16) return 0;
    while (n) {
        uint64_t base=load_be(p,8), size=load_be(p+8,8);
        if (size>UINT64_MAX-base || (!size && base)) return 0;
        if (overlap) {
            if (begin<base+size && end>base) return 0;
        } else if (begin>=base && end<=base+size) ++found;
        n-=16;
        p+=16;
    }
    return overlap || found==1;
}

static word33 screen34(const void *dt)
{
    int root=parent(dt), node=fdt_path_offset(dt,PANEL34), i;
    if (root<0 || node<0) return 0;
    word33 bits=1;
    if (extent34(dt,node,BASE34,END34-BASE34)) bits|=2;
    if (value32(dt,node,"label","cont_splash_region")) bits|=4;
    if (!count(dt,node,"no-map") && !count(dt,node,"reusable") &&
        !count(dt,node,"compatible") && !count(dt,node,"status") &&
        !count(dt,node,"size") && fdt_first_subnode(dt,node)==-FDT_ERR_NOTFOUND) bits|=8;
    unsigned matches=0;
    fdt_for_each_subnode(i,dt,root) {
        if (i==node) continue;
        if (count(dt,i,"reg") && !contains34(dt,i,BASE34,END34,1)) break;
    }
    if (i==-FDT_ERR_NOTFOUND) bits|=16;
    fdt_for_each_subnode(i,dt,0)
        if (value32(dt,i,"device_type","memory") && contains34(dt,i,BASE34,END34,0)) ++matches;
    if (i==-FDT_ERR_NOTFOUND && matches==1) bits|=32;
    if (fdt_node_offset_by_compatible(dt,-1,"pmem-region")==-FDT_ERR_NOTFOUND &&
        fdt_node_offset_by_compatible(dt,-1,"pmem-region-v2")==-FDT_ERR_NOTFOUND &&
        fdt_subnode_offset(dt,0,VIEW34)==-FDT_ERR_NOTFOUND) bits|=64;
    if (value32(dt,0,"compatible","qcom,cliffs")) bits|=128;
    return bits;
}

static word33 policy34(const void *dt)
{
    int psci=fdt_path_offset(dt,PSCI34), chosen=fdt_path_offset(dt,"/chosen");
    word33 bits=0;
    if (value32(dt,psci,"compatible","arm,psci-1.0")) bits|=1;
    if (value32(dt,psci,"method","smc")) bits|=2;
    if (psci>=0 && (!count(dt,psci,"status") || enabled32(dt,psci))) bits|=4;
    if (fdt_path_offset(dt,"/firmware/android")==-FDT_ERR_NOTFOUND) bits|=8;
    if (chosen>=0 && !count(dt,chosen,"linux,uefi-system-table") &&
        !count(dt,chosen,"linux,uefi-mmap-start") && !count(dt,chosen,"linux,uefi-mmap-size") &&
        !count(dt,chosen,"linux,uefi-mmap-desc-size") && !count(dt,chosen,"linux,uefi-mmap-desc-ver"))
        bits|=16;
    if (chosen>=0 && !count(dt,chosen,"linux,usable-memory-range") &&
        !count(dt,chosen,"linux,elfcorehdr") && !count(dt,chosen,"linux,booted-from-kexec"))
        bits|=32;
    if (hardware32(dt)==0x7ff) bits|=64;
    int node=fdt_path_offset(dt,"/reserved-memory/ramoops_region");
    if (extent34(dt,node,0xa7000000,0x400000) &&
        value32(dt,node,"compatible","ramoops")) bits|=128;
    return bits;
}

static int put34(void *dt,const char *path,const char *key,const void *p,int bytes)
{
    int n=fdt_path_offset(dt,path);
    return n>=0 && !fdt_setprop(dt,n,key,p,bytes);
}

static int empty34(const void *dt,int node,const char *key)
{
    int n;
    return node>=0 && count(dt,node,key)==1 && fdt_getprop(dt,node,key,&n) && !n;
}

// This is an inert rehearsal. Keep the original kernel sample as data only.
// Empty the entire vendor + generic portion in the private copy. Simulate a
// fixed size inert generic with a test pattern (no executable /init).
void display34(const void *dt,unsigned n,void *scratch,unsigned cap,
               input33 rd,unsigned char *dst,unsigned len,unsigned parts,word33 out[10])
{
    combined33(dt,n,scratch,cap,rd,dst,len,parts,out);
    if (!(out[0]&1)) return;
    out[7]=screen34(dt);
    out[8]=policy34(dt);
    if (out[0]!=0xffff || out[6]!=2047 || out[7]!=255 || out[8]!=255) return;
    word33 *m=out+9;
    *m=1;
    static const uint8_t region[16]={0,0,0,0,0xe4,0x20,0,0,0,0,0,0,0,0x80,0,0};
    static const char disabled[]="disabled";
    if (fdt_open_into(scratch,scratch,cap) ||
        !put34(scratch,HC34,"status",disabled,sizeof(disabled)) ||
        !put34(scratch,PHY34,"status",disabled,sizeof(disabled))) return;
    *m|=2;
    if (!put34(scratch,PANEL34,"no-map","",0) ||
        fdt_add_subnode(scratch,0,VIEW34)<0 ||
        !put34(scratch,"/" VIEW34,"volatile","",0) ||
        !put34(scratch,"/" VIEW34,"reg",region,sizeof(region)) ||
        !put34(scratch,"/" VIEW34,"compatible","pmem-region",sizeof("pmem-region")) ||
        fdt_pack(scratch) || fdt_totalsize(scratch)>cap ||
        fdt_check_full(scratch,fdt_totalsize(scratch))) return;
    *m|=4;
    int v=fdt_path_offset(scratch,"/" VIEW34), host=fdt_path_offset(scratch,HC34);
    int phy=fdt_path_offset(scratch,PHY34), panel=fdt_path_offset(scratch,PANEL34);
    int chosen=fdt_path_offset(scratch,"/chosen"), guard=fdt_path_offset(scratch,"/reserved-memory/" GUARD);
    if (!value32(scratch,host,"status",disabled) || !value32(scratch,phy,"status",disabled) ||
        !extent34(scratch,panel,BASE34,END34-BASE34) || !empty34(scratch,panel,"no-map") ||
        !extent34(scratch,v,0xe4200000,0x800000) || !value32(scratch,v,"compatible","pmem-region") ||
        !empty34(scratch,v,"volatile") || !empty34(scratch,guard,"no-map") ||
        !extent34(scratch,guard,0xb6000000,0x2000000) || chosen<0) return;
    *m|=8;
    for (unsigned i=0;i<2;++i) {
        const char *key=i ? "linux,initrd-end":"linux,initrd-start";
        int width;
        const uint8_t *p=fdt_getprop(scratch,chosen,key,&width);
        if (!p || count(scratch,chosen,key)!=1 || width!=8 ||
            load_be(p,8)!=TARGET+(i?NBYTES:0)) return;
    }
    *m|=16;
    input33 a=rd+FRONT33;
    unsigned char *b=dst+FRONT33;
    unsigned off,other;
    if (cfg33(a,TAIL33,'b',&off)!=2047 || off<205 || off>=CFG33-1) return;
    b[off]='a';
    unsigned sum=sum33(b);
    for (unsigned i=0;i<4;++i) b[CFG33+4+i]=(uint8_t)(sum>>(8*i));
    if (cfg33(b,TAIL33,'a',&other)==2047 && off==other && clean33(a,b,off)) {
        *m|=32;
        volatile uint8_t *sample=dst;
        for (unsigned i=0;i<FRONT33;++i) sample[i]=i<579744?0x5a:0;
        unsigned mismatch=0;
        for (unsigned i=0;i<FRONT33;++i) mismatch|=sample[i]^(i<579744?0x5a:0);
        if (!mismatch && clean33(a,b,off)) *m|=64;
    }
    memcpy(dst,rd,len);
    if (!memcmp(dst,rd,len)) *m|=128;
}

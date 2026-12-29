// SPDX-License-Identifier: MIT
// Emulator only. Retain the original generic archive from the synthetic
// B source. The prevalidated per-run test pack contains QEMU drivers and
// AVB output for this virtual disk. No physical build or default dispatch.
#ifndef LAB43
#error This branch requires the isolated virtual machine
#endif
    enum { V=20026575, G=2307770, P=359022, EXTRA=2374, TRAILER=799 };
    _Static_assert(INIT37==P+TRAILER,"private pack size");
    _Static_assert(P+G+EXTRA+TRAILER < NBYTES,"space");
    const uint64_t size=P+G+EXTRA+TRAILER;
    const uint8_t *tail=init37+P;
    if (le33(tail+779)!=779 || memcmp(tail+787,"#BOOTCONFIG\n",12)) return 8;
    unsigned s=0;
    for (unsigned i=0;i<779;++i) s+=tail[i];
    if (s!=le33(tail+783)) return 8;
    if (fdt_path_offset(dt,"/pcie@10000000")<0 ||
        !value32(dt,fdt_path_offset(dt,"/pcie@10000000"),"compatible","pci-host-ecam-generic") ||
        !value32(dt,fdt_path_offset(dt,"/pcie@10000000"),"status","disabled"))
        return 9;
    if (fdt_open_into(scratch,scratch,MAXTREE) ||
        !put34(scratch,"/pcie@10000000","status","okay",5)) return 10;
    uint8_t end[8];
    for (unsigned j=0;j<8;j++) end[7-j]=(uint8_t)((TARGET+size)>>(8*j));
    if (!put34(scratch,"/chosen","linux,initrd-end",end,8) ||
        fdt_pack(scratch) || fdt_check_full(scratch,fdt_totalsize(scratch))) return 11;
    int chosen=fdt_path_offset(scratch,"/chosen"),n;
    const uint8_t *at=fdt_getprop(scratch,chosen,"linux,initrd-end",&n);
    if (!at || n!=8 || memcmp(at,end,8) ||
        !value32(scratch,chosen,"bootargs",args37) ||
        !value32(scratch,fdt_path_offset(scratch,"/pcie@10000000"),"status","okay") ||
        !extent34(scratch,fdt_path_offset(scratch,"/reserved-memory/" GUARD),0xb6000000,0x2000000))
        return 12;
    memset(dst,0,NBYTES);
    memcpy(dst,init37,P);
    memcpy(dst+P,rd+V,G);
    memcpy(dst+P+G+EXTRA,tail,TRAILER);
    if (memcmp(dst,init37,P) || memcmp(dst+P,rd+V,G) ||
        memcmp(dst+P+G+EXTRA,tail,TRAILER)) return 13;
    return 0;
}

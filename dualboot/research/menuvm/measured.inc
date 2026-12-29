// SPDX-License-Identifier: MIT
// Emulator only. Use the generic archive from the B fixture byte for byte.
// Retain the QEMU driver subset and the other signed-boot arguments supplied
// by the full verification of this particular temporary disk.
#ifndef LAB43
#error Virtual fixture only
#endif
    enum { V=20026575, G=2307770, P=359022, EXTRA=2374, TRAILER=799 };
    _Static_assert(INIT37==P+590+33+12928,"private pack size");
    _Static_assert(P+G+EXTRA+TRAILER < NBYTES,"space");
    const uint64_t size=P+G+EXTRA+TRAILER;
    uint8_t tail[TRAILER]={0};
    const uint8_t *cfg=init37+P;
    memcpy(tail,cfg,590);
    memcpy(tail+746,cfg+590,33);
    extern int measure44(const uint8_t *,size_t,const uint8_t *,size_t,
                         const uint8_t *,size_t,uint8_t *,size_t);
    extern void reset44(void);
    reset44();
    int measured=measure44((const uint8_t *)(uintptr_t)0xb2000000,35817984,rd,NBYTES,
                            cfg+623,12928,tail+590,156);
    reset44();
    if (measured) return 14;
    unsigned s=0;
    for (unsigned i=0;i<779;i++) s+=tail[i];
    for (unsigned i=0;i<4;i++) {
        tail[779+i]=(uint8_t)(779U>>(i*8));
        tail[783+i]=(uint8_t)(s>>(i*8));
    }
    memcpy(tail+787,"#BOOTCONFIG\n",12);
    if (le33(tail+779)!=779 || le33(tail+783)!=s) return 8;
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

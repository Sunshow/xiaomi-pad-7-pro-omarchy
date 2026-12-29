// SPDX-License-Identifier: MIT
// Body of prepare43 after validation of the complete original, scratch tree
// and isolated slot edit. The ONLY destination archive is the diagnostic.
    enum { ADDED=157, BODY=CFG33+ADDED, NEW_START=FRONT33-ADDED };
    _Static_assert(NEW_START>INIT37 && ADDED<2374,"padding");
    _Static_assert(NEW_START+BODY+20==NBYTES,"layout");

    // The previous parser has already enforced the line grammar, uniqueness,
    // slot suffix, controllers, and excluded recovery and charging modes.
    // Require the observed unlocked orange state. Never supply a replacement.
    unsigned orange=0;
    for (unsigned k=0;k<CFG33-1;k++) {
        if (!starts33(a+k,CFG33-1-k,"androidboot.")) continue;
        if (starts33(a+k,CFG33-1-k,"androidboot.vbmeta") ||
            starts33(a+k,CFG33-1-k,"androidboot.veritymode")) return 9;
        if (starts33(a+k,CFG33-1-k,"androidboot.verifiedbootstate")) {
            k+=sizeof("androidboot.verifiedbootstate")-1;
            while (k<CFG33-1 && blank33(a[k])) k++;
            if (k>=CFG33-1 || a[k++]!='=') return 9;
            while (k<CFG33-1 && blank33(a[k])) k++;
            if (!starts33(a+k,CFG33-1-k,"orange")) return 9;
            k+=6;
            while (k<CFG33-1 && blank33(a[k])) k++;
            if (k<CFG33-1 && a[k]!='\n') return 9;
            orange++;
        }
    }
    if (orange!=1) return 9;
    uint8_t extra[156];
    extern int measure44(const uint8_t *,size_t,const uint8_t *,size_t,
                         const uint8_t *,size_t,uint8_t *,size_t);
    extern void reset44(void);
    reset44();
    int code44=measure44((const uint8_t *)(uintptr_t)0xb2000000,35817984,rd,NBYTES,
                         signed44, sizeof(signed44),extra,sizeof(extra));
    reset44();
    if (code44) return 14;

    uint8_t *next=dst+NEW_START;
    memmove(next,b,CFG33-1);
    next[CFG33-1]='\n';
    memcpy(next+CFG33,extra,sizeof(extra));
    next[BODY-1]=0;
    unsigned total=0;
    for (unsigned i=0;i<BODY;i++) total+=next[i];
    for (unsigned i=0;i<4;i++) {
        next[BODY+i]=(uint8_t)(BODY>>(8*i));
        next[BODY+4+i]=(uint8_t)(total>>(8*i));
    }
    memcpy(next+BODY+8,"#BOOTCONFIG\n",12);
    if (memcmp(next,a,pos) || next[pos]!='a' ||
        memcmp(next+pos+1,a+pos+1,CFG33-pos-2) ||
        next[CFG33-1]!='\n' || memcmp(next+CFG33,extra,sizeof(extra)) ||
        next[BODY-1] || le33(next+BODY)!=BODY || le33(next+BODY+4)!=total ||
        memcmp(next+BODY+8,"#BOOTCONFIG\n",12)) return 10;

    // No Android init, factory initrd, persistent writes or disk interface.
    memset(dst,0,NEW_START);
    memcpy(dst,init37,INIT37);
    volatile const uint8_t *check=dst;
    unsigned diff=0;
    for (unsigned i=0;i<NEW_START;i++) diff|=check[i]^(i<INIT37?init37[i]:0);
    if (diff || !sealed37(scratch)) return 8;
    return 0;
}

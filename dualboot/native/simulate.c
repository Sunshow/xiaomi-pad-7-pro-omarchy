// SPDX-License-Identifier: MIT
// Host harness. No block, USB or filesystem operations.
#ifdef NDEBUG
#error "Assertions are required for the simulator"
#endif
#define WITH_COMMIT 1
#include "transaction.h"
#include <assert.h>
#include <stdio.h>

enum failure { FINE, READ, BEFORE, MID, AFTER, DROP, EXTRA, WRONG_LUN, DENY_SAVE, NO_ACK,
               NO_SWITCH, LOST_QUERY, ROLLBACK_ERROR, SILENT_CONTROLLER, CORRUPT, FUTURE, BEFORE_SAVE, AFTER_SAVE, BAD_BACKUP };
static int lun;
static unsigned writes, fault, prefix=109, saved, requests;
static enum failure failure;
static struct snapshot disk;
static const struct snapshot *src,*dst;
static void healthy(void) {
    const unsigned begin[]={0,3,6,10};
    for (unsigned i=0;i<4;i+=2) {
        unsigned size=(3+i/2)*BLOCK;
        bool valid=false;
        for (unsigned c=i;c<i+2;c++) {
            unsigned first=begin[c];
            valid |= !memcmp(disk.data[first],src->data[first],size) ||
                     !memcmp(disk.data[first],dst->data[first],size);
        }
        assert(valid);
    }
}
static int selected(void) { return lun; }
static bool read_all(struct snapshot *out) {
    if (failure==READ && writes==fault) return false;
    *out=disk;
    return true;
}
static bool save_verified(const struct snapshot *s) {
    assert(!writes && !memcmp(s,&disk,sizeof disk));
    saved++;
    if (failure==AFTER_SAVE) disk.data[13][45]^=1;
    if (failure==BAD_BACKUP) lun=0;
    return failure!=DENY_SAVE;
}
static bool write_block(unsigned i,const uint8_t *data) {
    assert(allowed(i) && lun==(src==&ref_a?1:2));
    ++writes;
    if (failure==ROLLBACK_ERROR && writes==fault+1) return false;
    enum failure f=writes==fault?failure:FINE;
    if (f==BEFORE) return false;
    if (f==DROP) return true;
    if (f==MID) {
        memcpy(disk.data[i],data,prefix);
        healthy();
        return false;
    }
    memcpy(disk.data[i],data,BLOCK);
    healthy();
    if (f==CORRUPT) disk.data[i][95]^=0x73;
    if (f==FUTURE) disk.data[8][57]^=0xcd;
    if (f==WRONG_LUN) lun=0;
    if (f==EXTRA) disk.data[2][84]^=1;
    return f!=AFTER && f!=ROLLBACK_ERROR;
}
static bool move_to(int target) {
    assert(writes==STEPS && lun!=target && !memcmp(&disk,dst,sizeof disk));
    assert(++requests==1);
    if (failure==NO_SWITCH) return false;
    if (failure==SILENT_CONTROLLER) return true;
    lun=failure==LOST_QUERY?0:target;
    return failure!=NO_ACK;
}
static unsigned count;
static void test(int target,enum failure mode,unsigned n,int expect) {
    src=target==2?&ref_a:&ref_b; dst=target==2?&ref_b:&ref_a;
    disk=*src; lun=3-target; failure=mode; fault=n; writes=0;
    saved=requests=0;
    if (mode==BEFORE_SAVE) lun=0;
    int rc=transition(target);
    assert(saved==(mode!=BEFORE_SAVE));
    assert(rc==expect);
    if (mode==BEFORE_SAVE || mode==AFTER_SAVE || mode==BAD_BACKUP) {
        assert(rc==REFUSED && writes==0 && requests==0);
    } else if (rc==APPLIED || rc==CONFIRMED_BY_READ) {
        assert(lun==target && !memcmp(&disk,dst,sizeof disk) && writes==10);
    } else if (rc==REFUSED || rc==RESTORED) {
        assert(lun==3-target && !memcmp(&disk,src,sizeof disk));
        if (rc==REFUSED) assert(!writes);
    } else if (mode==EXTRA || mode==WRONG_LUN || mode==READ || mode==CORRUPT || mode==FUTURE) assert(writes==n);
    ++count;
}
// A reproducible non-GPT fixture. Exercise page edges, interior changes,
// mirrored entries and independent headers without any device data.
static void fixture(void) {
    const unsigned mirror[PAGES]={0,1,2,3,1,2,6,7,8,9,10,7,8,9};
    for (unsigned page=0; page<PAGES; ++page) {
        unsigned pattern=mirror[page];
        for (unsigned j=0; j<BLOCK; ++j) {
            uint8_t v=(uint8_t)(j*17u+pattern);
            ref_a.data[page][j]=ref_b.data[page][j]=v;
            if (allowed(page) && (j==0 || j==BLOCK-1 || (j+pattern)%31==0))
                ref_b.data[page][j]^=0x55;
        }
    }
}
int main(void) {
    fixture();
    assert(layout_ok());
    for (int t=1;t<=2;t++) {
        test(t,BEFORE_SAVE,0,REFUSED);
        test(t,AFTER_SAVE,0,REFUSED);
        test(t,BAD_BACKUP,0,REFUSED);
        test(t,FINE,0,APPLIED);
        test(t,DENY_SAVE,0,REFUSED);
        test(t,NO_SWITCH,0,RESTORED);
        test(t,NO_ACK,0,CONFIRMED_BY_READ);
        test(t,LOST_QUERY,0,UNKNOWN);
        test(t,SILENT_CONTROLLER,0,UNKNOWN);
        for (unsigned i=1;i<=STEPS;i++) {
            for (int f=BEFORE; f<=DROP; f++) test(t,f,i,RESTORED);
            unsigned index=order[i-1];
            // All distinct partial results including the first/last differing byte.
            for(unsigned k=0;k<BLOCK;k++) if(src->data[index][k]!=dst->data[index][k]) {
                prefix=k;
                test(t,MID,i,RESTORED);
                prefix=k+1;
                test(t,MID,i,RESTORED);
            }
            prefix=109;
            test(t,CORRUPT,i,UNKNOWN);
            test(t,FUTURE,i,UNKNOWN);
            test(t,EXTRA,i,UNKNOWN);
            test(t,WRONG_LUN,i,UNKNOWN);
            test(t,READ,i,UNKNOWN);
            test(t,ROLLBACK_ERROR,i,UNKNOWN);
        }
        for (unsigned j=0;j<PAGES;j++) {
            disk=*src; writes=0; failure=FINE; lun=3-t;
            disk.data[j][71]^=1;
            assert(transition(t)==REFUSED && !writes);
            ++count;
        }
    }
    printf("PASS %u simulated cases in both directions, 10 page boundaries each\n",count);
}

// SPDX-License-Identifier: MIT
// Host-only fixture. No device paths. First-stage and after-mount comparisons.
#include <cstdio>
#include <cassert>
#include <cstring>
#include <cstdint>
#include "readback.h"
struct Record {
    unsigned char *buf;
    const Copy &copy;
    int interrupt;
    bool read_at(void *p,size_t size,uint64_t pos) {
        int which=pos==copy.header?1:pos==copy.entries?2:0;
        if (!which || interrupt==which || size!=(which==1?4096:copy.bytes-4096)) return false;
        memcpy(p,buf+(which-1)*4096,size);
        return true;
    }
};
int main() {
    using namespace returncheck;
    unsigned char data[57344];
    assert(fread(data,1,sizeof(data),stdin)==sizeof(data) && fgetc(stdin)==EOF);
    Facts ok;
    size_t n=0;
    unsigned rejected=0;
    for (const auto &c:copies) {
        Record src{data+n,c,0};
        assert(compare_copy(src,c,ok));
        Facts negative;
        for (unsigned off=0;off<c.bytes;off+=4096) {
            data[n+off]^=1;
            assert(!compare_copy(src,c,negative));
            data[n+off]^=1;
            ++rejected;
        }
        for(int k=1;k<=2;k++) {
            src.interrupt=k;
            assert(!compare_copy(src,c,negative));
            ++rejected;
        }
        assert(!negative.flags && !negative.tables);
        n+=c.bytes;
    }
    assert(n==sizeof(data) && ok.tables==4 && ok.flags==3 && rejected==22);
    printf("PASS matched=%u flags=%u faults=%u\n",ok.tables,ok.flags,rejected);
}

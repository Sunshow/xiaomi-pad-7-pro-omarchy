// SPDX-License-Identifier: MIT
// Pure, bounded GPT interpretation for this test. No device access here.
// Only report a result when both headers and the two entry arrays agree.
#pragma once
#include <cstdint>
#include <cstring>
#include <zlib.h>

namespace boot_query {
constexpr unsigned block_size=4096, count=96, stride=128;
struct Copy {
    unsigned char header[block_size], entries[stride*count];
};
static_assert(sizeof(Copy)==4*block_size);
struct State {
    char active;
    unsigned successful, unbootable;
    bool operator==(const State&) const = default;
};
inline constexpr State invalid{'?',0,0};

inline uint32_t u32(const unsigned char *p) {
    return uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24);
}
inline uint64_t u64(const unsigned char *p) {
    return u32(p)|(uint64_t(u32(p+4))<<32);
}
inline bool zero(const unsigned char *p,unsigned n) {
    for (unsigned i=0;i<n;++i) if (p[i]) return false;
    return true;
}
inline bool header(const unsigned char *h,uint64_t last,bool backup) {
    unsigned char bytes[92];
    memcpy(bytes,h,sizeof(bytes));
    memset(bytes+16,0,4);
    return !memcmp(h,"EFI PART",8) && u32(h+8)==65536 && u32(h+12)==92 &&
        crc32(0,bytes,sizeof(bytes))==u32(h+16) && !u32(h+20) &&
        u64(h+24)==(backup?last:1) && u64(h+32)==(backup?1:last) &&
        u64(h+40)>=5 && u64(h+48)<last-6 && u64(h+48)>=u64(h+40) &&
        !zero(h+56,16) && u64(h+72)==(backup?last-6:2) &&
        u32(h+80)==count && u32(h+84)==stride;
}
inline State parse(const Copy &a,const Copy &b,uint64_t last) {
    if ((last!=4095 && last!=499711) || !header(a.header,last,false) ||
        !header(b.header,last,true) || memcmp(a.header+40,b.header+40,32) ||
        memcmp(a.entries,b.entries,sizeof(a.entries)) ||
        crc32(0,a.entries,sizeof(a.entries))!=u32(a.header+88) ||
        u32(a.header+88)!=u32(b.header+88)) return invalid;
    unsigned found=0, active=0, success=0, bad=0;
    for (unsigned i=0;i<count;++i) {
        auto p=a.entries+i*stride;
        if (zero(p,16)) continue;
        uint64_t first=u64(p+32),end=u64(p+40);
        if (first>end || first<u64(a.header+40) || end>u64(a.header+48) ||
            zero(p+16,16)) return invalid;
        for (unsigned j=0;j<i;++j) {
            auto q=a.entries+j*stride;
            if (zero(q,16)) continue;
            if (!memcmp(q+16,p+16,16) ||
                (u64(q+32)<=end && u64(q+40)>=first)) return invalid;
        }
        for (unsigned slot=0;slot<2;++slot) {
            const char16_t *name=slot?u"boot_b":u"boot_a";
            if (memcmp(p+56,name,12)) continue;
            if (!zero(p+68,60) || (found&(1u<<slot))) return invalid;
            unsigned bit=1u<<slot;
            found|=bit;
            if (p[54]&4) active|=bit;
            if (p[54]&64) success|=bit;
            if (p[54]&128) bad|=bit;
        }
    }
    if (found!=3 || (active!=1 && active!=2) || (bad&(active|success))) return invalid;
    return {active==1?'a':'b',success,bad};
}
} // namespace boot_query

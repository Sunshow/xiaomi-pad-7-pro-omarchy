// SPDX-License-Identifier: MIT
// File comparison only. The four reference digests are generated locally.
// No changes to the device, no code to write a table or change boot slots.
#pragma once
#include <openssl/sha.h>
#include "layout.h"
namespace returncheck {
struct Facts { unsigned labels=0,bsg=0,tables=0,flags=0; };
inline Facts facts;
static_assert(sizeof(copies)/sizeof(*copies)==4 && sizeof(labels)/sizeof(*labels)==122);

template<class Reader> bool compare_copy(Reader &r,const Copy &c,Facts &out) {
    alignas(4096) unsigned char bytes[16384]{};
    if ((c.lun!=0 && c.lun!=4) || c.bytes!=(c.lun?16384U:12288U) ||
        (c.header&4095) || (c.entries&4095) ||
        c.header>c.length-4096 || c.entries>c.length-(c.bytes-4096) ||
        !r.read_at(bytes,4096,c.header) ||
        !r.read_at(bytes+4096,c.bytes-4096,c.entries)) return false;
    SHA256_CTX hash;
    unsigned char digest[32];
    if (!SHA256_Init(&hash) || !SHA256_Update(&hash,bytes,c.bytes) ||
        !SHA256_Final(digest,&hash) || memcmp(digest,c.digest,32)) return false;
    // The digest binds the partition labels, offsets, header, CRC and entries.
    if (c.lun==4) {
        unsigned match=0;
        for (const auto &entry:labels) {
            if (entry.lun!=4) continue;
            if (!entry.index || entry.index>96) return false;
            const unsigned char attr=bytes[4096+128*(entry.index-1)+54];
            if (!strcmp(entry.name,"boot_a") && attr==0x72) match|=1;
            if (!strcmp(entry.name,"boot_b") && attr==0x67) match|=2;
        }
        if (match!=3) return false;
        out.flags|=c.header==4096?1:2;
    }
    ++out.tables;
    return true;
}
} // namespace returncheck

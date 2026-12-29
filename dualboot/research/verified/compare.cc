// SPDX-License-Identifier: MIT
// Unit-level comparison only. No kernel, disk or boot interface.
#include "origin.h"
#include <openssl/sha.h>
#include <cassert>
#include <cstdio>
#include <iostream>
#include <iterator>
using namespace origin;
#include "match.inc"

static bool fingerprint(string_view value, string_view expected) {
    unsigned char digest[SHA256_DIGEST_LENGTH];
    if (!SHA256(reinterpret_cast<const unsigned char*>(value.data()),value.size(),digest)) return false;
    const char hex[]="0123456789abcdef";
    std::string out;
    for (auto byte:digest) { out+=hex[byte>>4]; out+=hex[byte&15]; }
    return out==expected;
}

int main() {
    std::string cfg(std::istreambuf_iterator<char>(std::cin), {});
    assert(cfg.size()<=4094);
    auto run=[](string_view text) {
        // Nine logical inputs to a synthetic platform, not a hardware check.
        return parse(text,"init=/init",false,"4010000000.pcie",9,stock,fingerprint);
    };
    auto observed=run(cfg);
    assert(observed.refusal()==0 && observed.size==1 && observed.alg==1 && observed.digest==1);
    assert((observed.mode&5)==5 && observed.conflict==0);
    std::string blank=cfg;
    for (auto key:{"size","hash_alg","digest"}) {
        auto start=cfg.find(std::string("androidboot.vbmeta.")+key+" = \"");
        auto end=cfg.find('\n',start);
        assert(start!=cfg.npos && end!=cfg.npos);
        auto row=cfg.substr(start,end-start+1);
        blank.erase(blank.find(row),row.size());
        auto probe=cfg;
        probe.erase(start,row.size());
        assert(run(probe).refusal()==733);
        assert(run(cfg+row).refusal()==731);
        probe=cfg;
        probe[end-2]=probe[end-2]=='0'?'1':'0';
        assert(run(probe).refusal()==734);
    }
    assert(run(blank).refusal()==733);
    puts("PASS libavb result matches independent M43 reference; 4 missing, 3 duplicate, 3 differing fields refused");
}

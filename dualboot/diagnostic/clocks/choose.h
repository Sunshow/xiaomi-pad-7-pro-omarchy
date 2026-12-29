// SPDX-License-Identifier: MIT
// No diagnostic overrides. No extra module if the specific resource is
// already available, another test failed, or the UFS link is up.
constexpr bool need_clock(unsigned stage,unsigned status,unsigned storage,unsigned deps,
                          unsigned available,unsigned clocks,unsigned voters,unsigned paths) {
    if ((stage!=1 && stage!=2) || status!=411 || storage!=1 || (deps&0xc0)!=0x40 ||
        (paths&3)==3 || clocks>127) return false;
    unsigned bits=stage==1?10:20;
    unsigned votes=stage==1?28:2;
    return (available&bits)==bits && !(clocks&bits) && (voters&votes)!=votes;
}
static_assert(need_clock(1,411,1,111,127,97,33,4));
static_assert(need_clock(2,411,1,111,127,107,61,4));
static_assert(!need_clock(1,410,0,0,0,0,0,0));
static_assert(!need_clock(1,411,1,111,127,97,33,7));
static_assert(!need_clock(2,411,1,111,127,97,35,4));
static_assert(!need_clock(2,411,1,111,127,101,33,4));
static_assert(!need_clock(2,411,1,111,0,97,33,4));
static_assert(!need_clock(1,411,1,47,127,97,33,4));
static_assert(!need_clock(1,411,3,111,127,97,33,4));
static_assert(!need_clock(2,443,255,255,127,97,33,4));

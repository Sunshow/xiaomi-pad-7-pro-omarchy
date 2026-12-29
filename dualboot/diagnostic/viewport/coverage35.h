// SPDX-License-Identifier: MIT
// Bounded, descriptive checks of the original FDT. Never map the addresses.
static word33 identity35(const void *dt)
{
    int n;
    word33 bits = 0;
    if (value32(dt, 0, "compatible", "qcom,cliffsp")) bits |= 1;
    if (value32(dt, 0, "compatible", "qcom,cliffs")) bits |= 2;
    if (value32(dt, 0, "model", "Qualcomm Technologies, Inc. CliffsP SoC")) bits |= 4;
    const uint8_t *ids = fdt_getprop(dt, 0, "qcom,msm-id", &n);
    if (ids && n == 8 && count(dt, 0, "qcom,msm-id") == 1) {
        bits |= 8;
        if (load_be(ids, 4) == 0x282) bits |= 16;
        if (load_be(ids+4, 4) == 0x10000) bits |= 32;
    }
    const uint8_t *board = fdt_getprop(dt, 0, "qcom,board-id", &n);
    if (board && n == 8 && count(dt, 0, "qcom,board-id") == 1 &&
        !load_be(board, 8)) bits |= 64;
    if (!fdt_node_check_compatible(dt, 0, "qcom,cliffsp")) bits |= 128;
    return bits;
}

struct section35 { uint64_t low, high; };

// Include even discontiguous RAM banks, exclude disabled nodes. Do not let a
// second intersecting row, a gap or overflow look like continuous coverage.
// Two zero cells of a blank range may describe an unused slot.
static word33 coverage35(const void *dt)
{
    struct section35 rows[64];
    unsigned nodes=0, seen=0, blank=0, used=0, before=0, after=0, zero=0;
    int node;
    if (!cells(dt,0,"#address-cells") || !cells(dt,0,"#size-cells")) return 0;
    word33 bits=1;
    fdt_for_each_subnode(node,dt,0) {
        if (!value32(dt,node,"device_type","memory")) continue;
        if (count(dt,node,"status") && !enabled32(dt,node)) return bits | 0x100;
        if (count(dt,node,"reg")!=1 || ++nodes>64) return bits | 0x200;
        int n;
        const uint8_t *reg=fdt_getprop(dt,node,"reg",&n);
        if (!reg || n<=0 || n%16 || n>64*16) return bits | 0x400;
        for (int i=0; i<n; i+=16) {
            uint64_t a=load_be(reg+i,8), size=load_be(reg+i+8,8);
            if (++seen>64 || size>UINT64_MAX-a) return bits | 0x800;
            if (!size) { ++blank; if (a) ++zero; continue; }
            uint64_t end=a+size;
            if (end==BASE34) ++before;
            if (a==END34) ++after;
            if (end<=BASE34 || a>=END34) continue;
            unsigned k=used++;
            while (k && a<rows[k-1].low) { rows[k]=rows[k-1]; --k; }
            rows[k].low=a;
            rows[k].high=end;
        }
    }
    if (!nodes || node!=-FDT_ERR_NOTFOUND) return bits | 0x1000;
    bits |= 2;
    if (before==1) bits|=4;
    if (after==1) bits|=8;
    if (!used && before==1 && after==1) bits|=16;
    uint64_t next=BASE34, covered=0;
    for (unsigned k=0; k<used; ++k) {
        uint64_t a=rows[k].low<BASE34 ? BASE34:rows[k].low;
        uint64_t b=rows[k].high>END34 ? END34:rows[k].high;
        if (a<next) bits|=0x2000;
        if (a>next) bits|=0x4000;
        if (b>next) {
            covered+=b-(a>next?a:next);
            next=b;
        }
    }
    if (used && next==END34 && !(bits&0x6000)) bits|=32;
    if (!used) bits|=64;
    if (zero) bits|=128;
    return bits | (word33)nodes<<16 | (word33)(seen-blank)<<24 |
           (word33)blank<<32 | (word33)used<<40 | (covered>>12)<<48;
}

// This selects a test on disposable scratch bytes only. The result is not
// boot authorization. Continue reporting #M34's two original comparisons.
static int survey35(const void *dt, word33 *out)
{
    out[10]=identity35(dt);
    out[11]=coverage35(dt);
    word33 id=out[10], shape=out[11]&65535;
    word33 flags=1;
    if ((id & 0xbb)==0xb9) flags|=2;   // exactly cliffsp, 0x282, 0x10000
    if ((shape & 3)==3 && !(shape&0xff00) && (shape&48)) flags|=4;
    if ((out[7]&0x5f)==0x5f) flags|=8;
    if (out[8]==255) flags|=16;
    if (out[0]==0xffff && out[6]==2047) flags|=32;
    out[13]=flags;
    return flags==63;
}
